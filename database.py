"""The users and their alerts: in one SQLite file on your computer, or online in PostgreSQL (Supabase)."""
import os
import sqlite3
from contextlib import contextmanager
from functools import cache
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


class Postgres:
    """Lets the queries of this project, written for SQLite, run on PostgreSQL."""
    def __init__(self, link):
        self.link = link

    def execute(self, sql, values=()):
        return self.link.execute(sql.replace("?", "%s"), values)


def connect():
    import psycopg  # needed only online
    from psycopg.rows import dict_row
    address = os.environ["POSTGRES_URL"].split("?")[0]  # the rest is for other programs
    # Supabase shares its connections between visitors, so it cannot remember "prepared" queries
    return psycopg.connect(address, sslmode=os.getenv("PGSSLMODE", "require"), connect_timeout=15, prepare_threshold=None, row_factory=dict_row)


@cache
def make_tables():
    """Once per start of the server."""
    with connect() as link:
        link.execute("SELECT pg_advisory_xact_lock(1)")  # two servers starting together take turns
        if link.execute("SELECT to_regclass('events') AS found").fetchone()["found"]:
            return
        link.execute(TABLES.replace("id INTEGER PRIMARY KEY", "id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY"))
        link.execute("ALTER TABLE events ADD COLUMN rowid INTEGER GENERATED ALWAYS AS IDENTITY")  # SQLite has this by itself
        for table in ("users", "alerts", "events"):
            link.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")  # closes Supabase's public web address for the table


@contextmanager
def database():
    """Saves the changes at the end, or undoes all of them if something fails."""
    if os.getenv("POSTGRES_URL"):
        make_tables()
        with connect() as link:
            yield Postgres(link)
        return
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
