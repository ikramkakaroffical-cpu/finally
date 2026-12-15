"""SQLite connection handling, path resolution and schema initialization."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.db.seed import seed_defaults

# backend/app/db/connection.py -> parents[3] is the repo root (or /app in the container).
_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = str(_REPO_ROOT / "db" / "finally.db")
_SCHEMA_FILE = Path(__file__).with_name("schema.sql")
BUSY_TIMEOUT_MS = 5000


def get_db_path() -> str:
    """Return the DB path: env DB_PATH if set and non-empty, else <repo>/db/finally.db."""
    env = os.environ.get("DB_PATH", "").strip()
    return env or DEFAULT_DB_PATH


def _resolve(path: str | None) -> str:
    return path if path else get_db_path()


def _connect(path: str | None) -> sqlite3.Connection:
    """Open a connection in autocommit mode (isolation_level=None) with sane pragmas."""
    conn = sqlite3.connect(
        _resolve(path),
        timeout=BUSY_TIMEOUT_MS / 1000,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str | None = None) -> None:
    """Create the DB file's directory, the tables (if missing) and the default seed data.

    Safe to call any number of times.
    """
    db_path = _resolve(path)
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = _connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(_SCHEMA_FILE.read_text(encoding="utf-8"))
        conn.execute("BEGIN IMMEDIATE")
        try:
            seed_defaults(conn)
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


@contextmanager
def get_conn(path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield an autocommit connection (each write statement commits on its own)."""
    conn = _connect(path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a connection inside BEGIN IMMEDIATE; commit on success, roll back on any exception."""
    conn = _connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        else:
            conn.execute("COMMIT")
    finally:
        conn.close()
