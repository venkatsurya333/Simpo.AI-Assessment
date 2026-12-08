"""SQLite connection management, transaction locking, and schema initialization."""

from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "dispatch_router.db"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
SEED_PATH = PROJECT_ROOT / "sql" / "seed.sql"


def get_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the active SQLite database file path."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("SIMPO_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Create a configured SQLite connection with explicit transaction control."""
    resolved_path = get_db_path(db_path)
    conn = sqlite3.connect(
        str(resolved_path),
        timeout=30.0,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


@contextmanager
def immediate_transaction(
    conn: sqlite3.Connection,
    max_retries: int = 5,
    retry_delay_sec: float = 0.02,
) -> Iterator[sqlite3.Connection]:
    """Acquire a SQLite BEGIN IMMEDIATE write lock and commit or roll back atomically."""
    attempt = 0
    while True:
        try:
            conn.execute("BEGIN IMMEDIATE;")
            break
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_retries:
                attempt += 1
                time.sleep(retry_delay_sec * attempt)
                continue
            raise

    try:
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        try:
            conn.execute("ROLLBACK;")
        except sqlite3.Error:
            pass
        raise


def init_db(db_path: str | Path | None = None) -> Path:
    """Initialize SQLite schema and idempotently seed mock technicians and ZIP centroids."""
    resolved_path = get_db_path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    conn = get_connection(resolved_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)

        tech_count = conn.execute("SELECT COUNT(*) FROM technicians;").fetchone()[0]
        if tech_count == 0:
            seed_sql = SEED_PATH.read_text(encoding="utf-8")
            conn.executescript(seed_sql)
    finally:
        conn.close()

    return resolved_path
