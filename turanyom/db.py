"""A GPX és a feladat ugyanabban az adatbázis-tranzakcióban tárolódik."""
import hashlib
import os
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    id uuid PRIMARY KEY,
    filename text NOT NULL,
    content bytea NOT NULL,
    sha256 text NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'done', 'failed')),
    result jsonb,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);
CREATE INDEX IF NOT EXISTS tracks_queue_idx ON tracks (created_at) WHERE status = 'queued';
"""
PUBLIC_FIELDS = "id, filename, sha256, status, result, error, created_at, finished_at"


def connect(url=None):
    return psycopg.connect(url or os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=3)


def init_db(url=None):
    with connect(url) as conn:
        # A web és a worker egyszerre is indulhat; az induló DDL-t sorba rendezzük.
        conn.execute("SELECT pg_advisory_xact_lock(740612)")
        conn.execute(SCHEMA)


def create_track(filename, content, url=None):
    track_id = str(uuid4())
    with connect(url) as conn:
        conn.execute("INSERT INTO tracks (id, filename, content, sha256) VALUES (%s, %s, %s, %s)",
                     (track_id, filename, content, hashlib.sha256(content).hexdigest()))
    return track_id


def get_track(track_id, url=None):
    with connect(url) as conn:
        return conn.execute(f"SELECT {PUBLIC_FIELDS} FROM tracks WHERE id = %s", (track_id,)).fetchone()


def list_tracks(url=None):
    with connect(url) as conn:
        return conn.execute(f"SELECT {PUBLIC_FIELDS} FROM tracks ORDER BY created_at DESC LIMIT 50").fetchall()


def public(row):
    result = dict(row)
    result["id"] = str(result["id"])
    for key in ("created_at", "finished_at"):
        if result.get(key):
            result[key] = result[key].isoformat()
    return result
