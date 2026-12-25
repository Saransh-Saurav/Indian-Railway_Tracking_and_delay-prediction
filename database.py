"""The users and their alerts, kept in one SQLite file."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, google_id TEXT UNIQUE NOT NULL, email TEXT NOT NULL, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
    train TEXT NOT NULL, station TEXT NOT NULL, day TEXT NOT NULL, next_check TEXT NOT NULL,
    told_delay INTEGER, told_cancelled INTEGER DEFAULT 0, told_soon INTEGER DEFAULT 0,
    destination TEXT, be_there_by TEXT,
    UNIQUE (user_id, train, station, day));
CREATE TABLE IF NOT EXISTS events (
    alert_id INTEGER NOT NULL REFERENCES alerts ON DELETE CASCADE, time TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL);
"""


@contextmanager
def database():
    """Saves the changes at the end, or undoes all of them if something fails."""
    link = sqlite3.connect(os.getenv("DATABASE_FILE") or Path(__file__).parent / "app.db")
    link.row_factory = sqlite3.Row
    link.execute("PRAGMA foreign_keys = ON")
    link.executescript(TABLES)
    if "destination" not in [column["name"] for column in link.execute("PRAGMA table_info(alerts)")]:  # a file made before the Guardian
        link.executescript("ALTER TABLE alerts ADD COLUMN destination TEXT; ALTER TABLE alerts ADD COLUMN be_there_by TEXT;")
    try:
        with link:
            yield link
    finally:
        link.close()
