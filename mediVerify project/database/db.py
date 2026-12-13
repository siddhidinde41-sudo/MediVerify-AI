"""Small SQLite connection helpers used throughout the application."""

import sqlite3
from contextlib import contextmanager

from config import DATABASE_PATH


@contextmanager
def get_db_connection():
    """Yield a row-aware SQLite connection and always close it."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def row_to_dict(row):
    """Convert a SQLite row to a JSON-friendly dictionary."""
    return dict(row) if row is not None else None
