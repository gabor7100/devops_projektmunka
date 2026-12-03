"""HTTP-hatarok es HTML-kimenet adatbazis nelkul. A DB-t a kulon integracios teszt fedi."""
import io
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from turanyom import db
from turanyom.gpx import MAX_BYTES
from turanyom.web import create_app


@pytest.fixture
def client():
    app = create_app("postgresql://unused/unused_test", initialize=False)
    app.config["TESTING"] = True
    return app.test_client()


def test_upload_requires_file_and_gpx_extension(client):
    assert client.post("/api/tracks").status_code == 400
    assert client.post("/api/tracks", data={"file": (io.BytesIO(b"xx"), "file.txt")}).status_code == 400


def test_upload_size_limit_precedes_database(client):
    response = client.post("/api/tracks", data={"file": (io.BytesIO(b"x" * (MAX_BYTES + 1)), "file.gpx")})
    assert response.status_code == 413
    assert "error" in response.json


def test_upload_is_accepted_for_async_processing(client, monkeypatch):
    track_id, saved = str(uuid4()), []
    def create(filename, content, url):
        saved.append((filename, content))
        return track_id
    monkeypatch.setattr(db, "create_track", create)
    response = client.post("/api/tracks", data={"file": (io.BytesIO(b"test input"), "../../demo.gpx")})
    assert response.status_code == 202
    assert response.json["id"] == track_id
    assert response.json["status"] == "queued"
    assert saved == [("demo.gpx", b"test input")]


def test_route_name_is_escaped_in_html(client, monkeypatch):
    row = {"id": uuid4(), "filename": "demo.gpx", "status": "done", "sha256": "0" * 64,
           "created_at": datetime.now(timezone.utc), "finished_at": None, "error": None,
           "result": {"name": '<script>alert("test")</script>', "distance_km": 1,
                      "elevation_gain_m": None, "elevation_loss_m": None, "point_count": 2,
                      "segment_count": 1, "elevation_points": 0, "source": "track", "warnings": []}}
    monkeypatch.setattr(db, "get_track", lambda *_: row)
    response = client.get(f"/tracks/{row['id']}")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "Content-Security-Policy" in response.headers


def test_liveness_does_not_require_database(client):
    assert client.get("/healthz").json["status"] == "alive"
    assert client.get("/api/tracks/not-a-uuid").status_code == 404
