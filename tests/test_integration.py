"""Kizarolag kulon, *_test nevu adatbazison futtathato. Minden teszt torli a teszttablat."""
import io
import multiprocessing
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from turanyom import db
from turanyom.gpx import MAX_BYTES, summarize
from turanyom.web import create_app
from turanyom.worker import process_one

pytestmark = pytest.mark.integration
SAMPLES = Path(__file__).resolve().parents[1] / "samples"


@pytest.fixture
def database():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL nincs beallitva; integracios teszt nem futott.")
    with db.connect(url) as conn:
        assert conn.info.dbname.endswith("_test"), "Hasznalj kulon *_test adatbazist!"
    db.init_db(url)
    with db.connect(url) as conn:
        conn.execute("TRUNCATE tracks")
    return url


@pytest.fixture
def client(database):
    app = create_app(database)
    app.config["TESTING"] = True
    return app.test_client()


def upload(client, filename="tura.gpx"):
    response = client.post("/api/tracks", data={"file": (io.BytesIO((SAMPLES / filename).read_bytes()), filename)})
    assert response.status_code == 202
    return response.json["id"]


def test_upload_process_download_and_ui(database, client):
    track_id = upload(client)
    assert client.get(f"/api/tracks/{track_id}").json["status"] == "queued"
    assert client.get(f"/api/tracks/{track_id}/result").status_code == 409
    assert process_one(database)
    response = client.get(f"/api/tracks/{track_id}")
    assert response.json["status"] == "done"
    assert response.json["result"]["elevation_gain_m"] == 50
    assert "content" not in response.json
    download = client.get(f"/api/tracks/{track_id}/result")
    assert download.status_code == 200
    assert "attachment" in download.headers["Content-Disposition"]
    page = client.get(f"/tracks/{track_id}")
    assert "Mintatúra" in page.get_data(as_text=True)
    assert client.get("/").status_code == 200
    assert not process_one(database)  # a befejezett feladat nem kerul sorra ujra


def test_bad_file_fails_then_corrected_upload_succeeds(database, client):
    invalid_id = upload(client, "hibas.gpx")
    assert process_one(database)
    bad = client.get(f"/api/tracks/{invalid_id}").json
    assert bad["status"] == "failed"
    assert "koordináta" in bad["error"]
    good_id = upload(client)
    assert process_one(database)
    assert client.get(f"/api/tracks/{good_id}").json["status"] == "done"
    assert client.get(f"/api/tracks/{invalid_id}").json["status"] == "failed"


def test_repeated_delivery_does_not_change_finished_result(database, client):
    track_id = upload(client)
    process_one(database)
    before = client.get(f"/api/tracks/{track_id}").json
    assert not process_one(database)
    assert client.get(f"/api/tracks/{track_id}").json == before


def _hold_job_until_killed(url, ready):
    def analyzer(_):
        ready.set()
        threading.Event().wait(45)
        raise RuntimeError("A teszt nem allitotta le idoben a gyerekfolyamatot.")
    process_one(url, analyzer=analyzer)


def test_worker_death_keeps_same_job_and_file(database, client):
    track_id = upload(client)
    before = client.get(f"/api/tracks/{track_id}").json
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    process = ctx.Process(target=_hold_job_until_killed, args=(database, ready))
    process.start()
    try:
        assert ready.wait(10), "A worker nem vette fel a feladatot."
        process.kill()
        process.join(timeout=5)
        assert not process.is_alive()
    finally:
        if process.is_alive():
            process.kill()
            process.join(timeout=5)
    assert client.get(f"/api/tracks/{track_id}").json["status"] == "queued"
    assert process_one(database)
    after = client.get(f"/api/tracks/{track_id}").json
    assert after["status"] == "done"
    assert after["id"] == before["id"]
    assert after["sha256"] == before["sha256"]


def test_two_workers_take_different_jobs(database, client):
    first, second = upload(client), upload(client)
    locked, release = threading.Event(), threading.Event()
    def slow_analyzer(data):
        locked.set()
        assert release.wait(5)
        return summarize(data)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(process_one, database, slow_analyzer)
        try:
            assert locked.wait(5)
            assert process_one(database)
            assert client.get(f"/api/tracks/{first}").json["status"] == "queued"
            assert client.get(f"/api/tracks/{second}").json["status"] == "done"
        finally:
            release.set()
        assert running.result(timeout=5)
    assert client.get(f"/api/tracks/{first}").json["status"] == "done"


def test_upload_limits_and_validation(client):
    assert client.post("/api/tracks").status_code == 400
    assert client.post("/api/tracks", data={"file": (io.BytesIO(b""), "x.gpx")}).status_code == 400
    assert client.post("/api/tracks", data={"file": (io.BytesIO(b"xx"), "x.txt")}).status_code == 400
    assert client.post("/api/tracks", data={"file": (io.BytesIO(b"x" * (MAX_BYTES + 1)), "x.gpx")}).status_code == 413


def test_health_and_metrics(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    assert client.get("/metrics").status_code == 200
    assert client.get("/api/tracks/not-a-uuid").status_code == 404
