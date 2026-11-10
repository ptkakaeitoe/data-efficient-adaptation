"""SQLite job history shared by the API and isolated worker processes."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

from backend.settings import RUNTIME


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(RUNTIME / "jobs.sqlite3", timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, kind TEXT, name TEXT, status TEXT,
            created_at TEXT, updated_at TEXT, config TEXT, progress REAL DEFAULT 0,
            message TEXT DEFAULT '', metrics TEXT DEFAULT '[]', result TEXT DEFAULT '{}',
            error TEXT, pid INTEGER, cancel_requested INTEGER DEFAULT 0
        )""")
        with db:
            yield db
    finally:
        db.close()


def decode(row):
    if row is None:
        return None
    item = dict(row)
    for key in ("config", "metrics", "result"):
        item[key] = json.loads(item[key])
    return item


def create(kind, name, config):
    identifier = uuid4().hex
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM jobs WHERE kind=? AND status IN ('queued','running')", (kind,)).fetchone():
            raise ValueError(f"A {kind} job is already active. Wait for it or cancel it first.")
        db.execute("INSERT INTO jobs (id,kind,name,status,created_at,updated_at,config) VALUES (?,?,?,?,?,?,?)",
                   (identifier, kind, name, "queued", now(), now(), json.dumps(config)))
    return get(identifier)


def get(identifier):
    with connection() as db:
        return decode(db.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone())


def all_jobs():
    with connection() as db:
        return [decode(row) for row in db.execute("""SELECT * FROM jobs
            ORDER BY CASE WHEN status IN ('queued','running') THEN 0 ELSE 1 END, created_at DESC LIMIT 100""")]


def update(identifier, **fields):
    allowed = {"status", "progress", "message", "metrics", "result", "error", "pid", "cancel_requested"}
    if not fields.keys() <= allowed:
        raise ValueError("Unknown job field")
    fields["updated_at"] = now()
    for key in ("config", "metrics", "result"):
        if key in fields:
            fields[key] = json.dumps(fields[key])
    with connection() as db:
        db.execute(f"UPDATE jobs SET {','.join(key + '=?' for key in fields)} WHERE id=?", (*fields.values(), identifier))


def log_path(identifier):
    # IDs come from the store, never directly from a filesystem path supplied by a client.
    return RUNTIME / f"{identifier}.log"
