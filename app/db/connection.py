"""
Database connection management.

Single source of truth: SQLite in WAL mode with foreign keys ON and busy_timeout=5000.
Short-lived per-request connection using Flask's `g`.
"""
import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path
from flask import g, current_app

from app import config as cfg

logger = logging.getLogger(__name__)


class DictRow(dict):
    """
    Enhanced dictionary-like row for SQLite.
    Supports:
    - row['column']
    - row[0] (integer column index)
    - row.get('column', default)
    - dict(row)
    - row.keys(), row.values(), row.items()
    """
    def __init__(self, cursor, row):
        fields = [col[0] for col in cursor.description]
        super().__init__(zip(fields, row))
        self._raw = row

    def __getitem__(self, item):
        if isinstance(item, int):
            return self._raw[item]
        return super().__getitem__(item)


def get_db() -> sqlite3.Connection:
    """Return per-request SQLite connection with WAL, FK, and busy_timeout."""
    if "db" not in g:
        db_path = cfg.DATABASE_PATH
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(db_path),
            timeout=5.0,
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        conn.row_factory = DictRow
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        g.db = conn
    return g.db


def close_db(e=None):
    """Teardown handler to close connection cleanly."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def apply_schema(db_path: Path = None):
    """
    Apply schema.sql on first start or when resetting.
    Checks schema_version table.
    """
    db_path = db_path or cfg.DATABASE_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path = Path(__file__).parent / "schema.sql"

    conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_version'"
        )
        if cur.fetchone() is None:
            logger.info("Initializing database schema from schema.sql")
            sql = schema_path.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.commit()
    finally:
        conn.close()


def init_app(app):
    """Register teardown and apply schema at app startup."""
    apply_schema(cfg.DATABASE_PATH)
    app.teardown_appcontext(close_db)


# ----------------------------------------------------------------------------
# Parameterised SQL Execution Helpers
# ----------------------------------------------------------------------------

def execute(sql: str, params=()):
    """Execute statement with parameters."""
    return get_db().execute(sql, params)


def fetchone(sql: str, params=()):
    """Fetch single row matching query."""
    return get_db().execute(sql, params).fetchone()


def fetchall(sql: str, params=()):
    """Fetch all rows matching query."""
    return get_db().execute(sql, params).fetchall()


def insert(sql: str, params=()) -> int:
    """Execute INSERT with parameters and return lastrowid."""
    cur = get_db().execute(sql, params)
    get_db().commit()
    return cur.lastrowid


def commit():
    """Commit current transaction."""
    get_db().commit()


@contextmanager
def transaction():
    """Context manager for explicit transaction with automatic rollback on error."""
    db = get_db()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
