"""
Settings repository.

Key-value store for system thresholds, session timeouts, and feature toggles.
Defaults are seeded in schema.sql.
"""
from . import connection as db


def get_value(key: str, default: str = None) -> str | None:
    """Get setting value as string."""
    row = db.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
    return row["value"] if row else default


def get_float(key: str, default: float = 0.0) -> float:
    """Get setting as float."""
    val = get_value(key)
    try:
        return float(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def get_int(key: str, default: int = 0) -> int:
    """Get setting as integer."""
    val = get_value(key)
    try:
        return int(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def get_bool(key: str, default: bool = False) -> bool:
    """Get setting as boolean (1/0, true/false)."""
    val = get_value(key)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def set_value(key: str, value: str):
    """Insert or update setting."""
    db.execute(
        """
        INSERT INTO settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, str(value))
    )
    db.commit()


def get_all() -> dict:
    """Return all settings as a dict."""
    rows = db.fetchall("SELECT key, value FROM settings")
    return {r["key"]: r["value"] for r in rows}
