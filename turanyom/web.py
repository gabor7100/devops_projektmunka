import io
import json
import os
import time
from uuid import uuid4

import psycopg
from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_file, url_for
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from . import db
from .gpx import MAX_BYTES
from .logging import event

REQUESTS = Counter("turanyom_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("turanyom_http_request_duration_seconds", "HTTP request duration", ["route"],
                    buckets=(.01, .05, .1, .25, .5, 1, 2, 5))


def create_app(database_url=None, initialize=True):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=MAX_BYTES + 64 * 1024, MAX_FORM_PARTS=10,
                      DATABASE_URL=database_url or os.environ["DATABASE_URL"])
    if initialize:
        db.init_db(app.config["DATABASE_URL"])

    def database():
        return app.config["DATABASE_URL"]

    def lookup(track_id):
        row = db.get_track(track_id, database())
        if row is None:
            abort(404, "Nem található ilyen feltöltés.")
        return db.public(row)

    def upload():
        file = request.files.get("file")
        if file is None or not file.filename or not file.filename.lower().endswith(".gpx"):
            abort(400, "Válassz egy .gpx kiterjesztésű fájlt.")
        content = file.read(MAX_BYTES + 1)
        if not content:
            abort(400, "A feltöltött fájl üres.")
        if len(content) > MAX_BYTES:
            abort(413, "A fájl legfeljebb 2 MiB lehet.")
        track_id = db.create_track(secure_filename(file.filename)[:150] or "utvonal.gpx", content, database())
        event("upload_accepted", job_id=track_id, bytes=len(content), request_id=g.request_id)
        return track_id

    @app.before_request
    def start_request():
        g.started = time.monotonic()
        g.request_id = str(uuid4())

    @app.after_request
    def finish_request(response):
        route = request.url_rule.rule if request.url_rule else "unmatched"
        elapsed = time.monotonic() - g.started
        response.headers["X-Request-ID"] = g.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
        response.headers["Referrer-Policy"] = "no-referrer"
        if route not in ("/healthz", "/readyz", "/metrics", "/static/<path:filename>"):
            REQUESTS.labels(request.method, route, str(response.status_code)).inc()
            LATENCY.labels(route).observe(elapsed)
            event("http_request", request_id=g.request_id, route=route, status=response.status_code,
                  duration_ms=round(elapsed * 1000, 2))
        return response

    @app.errorhandler(HTTPException)
    def request_error(exc):
        message = "A fájl vagy kérés túl nagy (maximum 2 MiB GPX)." if exc.code == 413 else exc.description
        if request.path.startswith("/api/"):
            return jsonify(error=message), exc.code
        return render_template("error.html", message=message), exc.code

    @app.errorhandler(psycopg.Error)
    def database_error(exc):
        event("database_unavailable", error_type=type(exc).__name__, request_id=g.request_id)
        if request.path.startswith("/api/") or request.path == "/readyz":
            return jsonify(error="Az adatbázis átmenetileg nem elérhető."), 503
        return render_template("error.html", message="Az adatbázis átmenetileg nem elérhető. Próbáld újra később."), 503

    @app.get("/")
    def home():
        return render_template("index.html", tracks=[db.public(x) for x in db.list_tracks(database())])

    @app.post("/upload")
    def web_upload():
        return redirect(url_for("detail", track_id=upload()), code=303)

    @app.get("/tracks/<uuid:track_id>")
    def detail(track_id):
        return render_template("detail.html", track=lookup(track_id))

    @app.post("/api/tracks")
    def api_upload():
        track_id = upload()
        return jsonify(id=track_id, status="queued", url=f"/api/tracks/{track_id}"), 202

    @app.get("/api/tracks")
    def api_list():
        return jsonify(tracks=[db.public(x) for x in db.list_tracks(database())])

    @app.get("/api/tracks/<uuid:track_id>")
    def api_detail(track_id):
        return jsonify(lookup(track_id))

    @app.get("/api/tracks/<uuid:track_id>/result")
    def download(track_id):
        track = lookup(track_id)
        if track["status"] != "done":
            abort(409, "Ehhez a feltöltéshez még nincs kész eredmény.")
        data = json.dumps(track, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        return send_file(io.BytesIO(data), mimetype="application/json", as_attachment=True,
                         download_name=f"turanyom-{track_id}.json")

    @app.get("/healthz")
    def health():
        return jsonify(status="alive", version=os.getenv("APP_VERSION", "0.1.0"))

    @app.get("/readyz")
    def ready():
        with db.connect(database()) as conn:
            conn.execute("SELECT id FROM tracks LIMIT 0")
        return jsonify(status="ready")

    @app.get("/metrics")
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    return app
