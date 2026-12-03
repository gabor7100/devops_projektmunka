"""Egy feladat eredménye atomikusan válik láthatóvá.

A SELECT FOR UPDATE SKIP LOCKED több worker mellett is különböző feladatot választ.
Összeomláskor a tranzakció visszagördül: a feladat queued állapotban marad.
"""
import os
import signal
import threading
import time

import psycopg
from psycopg.types.json import Jsonb
from prometheus_client import Counter, Histogram, start_http_server

from . import db
from .gpx import InvalidGPX, summarize
from .logging import event

JOBS = Counter("turanyom_jobs_total", "Committed processing outcomes", ["status"])
DURATION = Histogram("turanyom_job_duration_seconds", "GPX analysis duration", buckets=(.01, .05, .1, .5, 1, 5))


def process_one(url=None, analyzer=summarize):
    started = time.monotonic()
    with db.connect(url) as conn:
        job = conn.execute("SELECT id, content FROM tracks WHERE status = 'queued' "
                           "ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1").fetchone()
        if job is None:
            return False
        event("job_started", job_id=str(job["id"]))
        try:
            result = analyzer(bytes(job["content"]))
            status, error = "done", None
        except InvalidGPX as exc:
            result, status, error = None, "failed", str(exc)
        conn.execute("UPDATE tracks SET status = %s, result = %s, error = %s, finished_at = now() WHERE id = %s",
                     (status, Jsonb(result) if result is not None else None, error, job["id"]))
    # Csak sikeres COMMIT után jelentünk befejezett feladatot.
    JOBS.labels(status).inc()
    DURATION.observe(time.monotonic() - started)
    event("job_finished", job_id=str(job["id"]), status=status)
    return True


def main():
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    db.init_db()
    start_http_server(int(os.getenv("WORKER_METRICS_PORT", "9091")))
    event("worker_started")
    while not stop.is_set():
        try:
            if not process_one():
                stop.wait(1)
        except psycopg.Error as exc:
            # Ne kerüljön a kapcsolat URL-je/jelszava a naplóba.
            event("worker_database_unavailable", error_type=type(exc).__name__)
            stop.wait(3)
        except Exception as exc:
            event("worker_internal_error", error_type=type(exc).__name__)
            # A tranzakció rollbackje megőrzi a feladatot. A hibát láthatóan jelezzük.
            stop.wait(3)
    event("worker_stopped")


if __name__ == "__main__":
    main()
