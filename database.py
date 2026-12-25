"""The users and their alerts: in one SQLite file, or online in Turso, which is SQLite reached over the web."""
import os
import sqlite3
from contextlib import contextmanager
from functools import cache
from pathlib import Path

import requests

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


class Rows(list):
    """The answer of Turso, used like the answer of sqlite3."""
    def __init__(self, result):
        names = [column["name"] for column in result["cols"]]
        super().__init__(dict(zip(names, map(from_turso, row))) for row in result["rows"])
        self.rowcount = result["affected_row_count"]

    def fetchall(self):
        return self

    def fetchone(self):
        return self[0] if self else None


def from_turso(cell):
    return int(cell["value"]) if cell["type"] == "integer" else cell.get("value")  # numbers travel as text


def to_turso(value):
    if value is None:
        return {"type": "null"}
    return {"type": "integer", "value": str(int(value))} if isinstance(value, int) else {"type": "text", "value": value}


class Turso:
    """Every query is one web request, and is saved at once."""
    def execute(self, sql, values=()):
        steps = [{"sql": "PRAGMA foreign_keys = ON"}, {"sql": sql, "args": [to_turso(v) for v in values]}]
        reply = requests.post(
            os.environ["TURSO_DATABASE_URL"].replace("libsql://", "https://") + "/v2/pipeline", timeout=15,
            headers={"Authorization": f"Bearer {os.getenv('TURSO_AUTH_TOKEN')}"},
            json={"requests": [{"type": "execute", "stmt": step} for step in steps] + [{"type": "close"}]})
        reply.raise_for_status()
        answer = reply.json()["results"][1]
        if answer["type"] == "error":
            raise sqlite3.DatabaseError(answer["error"]["message"])
        return Rows(answer["response"]["result"])


@cache
def turso():
    """Makes the tables on first use."""
    link = Turso()
    for table in TABLES.split(";")[:-1]:
        link.execute(table)
    return link


@contextmanager
def database():
    """The file saves the changes at the end, or undoes all of them if something fails."""
    if os.getenv("TURSO_DATABASE_URL"):
        yield turso()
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
