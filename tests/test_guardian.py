import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import alerts
import guardian
from database import database

NOW = datetime(2026, 12, 25, 6, 0)
CASE = alerts.Case("12566", "NDLS", date(2026, 12, 25))  # leaves at 12:45
LEG = {"train": "12394", "name": "Sampoorna Kranti", "from_name": "Delhi", "to_name": "Kanpur", "leave": "17:30", "arrive": "22:00"}


def journey(**changes):
    return {"id": 1, "email": "asha@example.com", "train": "12566", "station": "NDLS", "day": "2026-12-25", "destination": "CNB",
            "be_there_by": None, "told_delay": None, "told_cancelled": 0, "told_soon": 0, **changes}


@pytest.fixture
def teams(monkeypatch):
    """Replace both AI teams. `teams` records which were called, and with what."""
    called = []

    def solve(*details):
        called.append(("solve", details))
        yield {"explanation": "Its coaches are late.", "advice": "Check 12565."}

    def plan(*details):
        called.append(("plan", details))
        yield {"choice": {"legs": [LEG], "arrival": "On time.", "cost": "", "problems": []}, "reason": "It is the next train."}

    monkeypatch.setattr(guardian, "solve", solve)
    monkeypatch.setattr(guardian, "plan", plan)
    monkeypatch.setattr(guardian.time, "sleep", lambda seconds: None)
    return called


@pytest.mark.parametrize("changes, delay, cancelled, expected", [
    ({}, 10, False, []),
    ({}, 40, False, ["reason"]),
    ({}, 200, False, ["reason", "plan", "refund"]),
    ({}, 0, True, ["plan", "refund"]),
    ({"destination": None}, 0, True, ["refund"]),
    ({"be_there_by": "2026-12-26T12:00"}, 40, False, ["reason"]),
    ({"be_there_by": "2026-12-25T19:00"}, 40, False, ["reason", "plan"]),
])
def test_the_right_teams_are_called(teams, changes, delay, cancelled, expected):
    assert list(guardian.advise(journey(**changes), CASE, delay, cancelled, [], NOW)) == expected


def test_no_team_is_called_twice(teams):
    assert guardian.advise(journey(), CASE, 200, False, ["news", "reason", "plan", "refund"], NOW) == {}
    assert teams == []


def test_the_new_plan_leaves_out_this_train_and_keeps_the_time_limit(teams):
    guardian.advise(journey(be_there_by="2026-12-25T19:00"), CASE, 0, True, [], NOW)
    assert teams == [("plan", ("NDLS", "CNB", date(2026, 12, 25), "I must be there by 2026-12-25T19:00.", "12566", NOW))]


def test_it_tries_the_next_day_when_no_train_is_left(teams, monkeypatch):
    days = []
    monkeypatch.setattr(guardian, "plan", lambda start, end, day, *rest: days.append(day.day) or [{"error": "None."}])
    assert "none was found" in guardian.advise(journey(), CASE, 0, True, [], NOW)["plan"]
    assert days == [25, 26]


def test_a_failing_team_does_not_stop_the_other(teams, monkeypatch):
    def broken(*_):
        raise guardian.requests.ConnectionError
    monkeypatch.setattr(guardian, "solve", broken)
    assert list(guardian.advise(journey(), CASE, 200, False, [], NOW)) == ["plan", "refund"]


def test_news_goes_out_before_any_team_is_asked(teams, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_FILE", str(tmp_path / "test.db"))
    order = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text: order.append(subject.split(": ")[1]))
    monkeypatch.setattr(guardian, "plan", lambda *_: order.append("team") or [{"error": "None."}])
    notice = {"train": "12566", "day": "2026-12-25", "kind": "CANCELLED", "text": "Train is Cancelled"}
    monkeypatch.setattr(alerts, "railway_notices", lambda: [{**notice, "day": "2026-12-24", "kind": "DIVERTED"}, notice])
    with database() as db:
        db.execute("INSERT INTO users VALUES (1, 'g', 'asha@example.com', 'Asha')")
        db.execute("INSERT INTO alerts (id, user_id, train, station, day, next_check, destination) VALUES (1, 1, '12566', 'NDLS', '2026-12-25', ?, 'CNB')",
                   [NOW.isoformat()])
    alerts.check_all(NOW)
    assert order == ["CANCELLED", "team", "team", "what you can do now"]
    with database() as db:
        assert [e["kind"] for e in db.execute("SELECT kind FROM events")] == ["news", "plan", "refund"]


def test_an_older_database_is_brought_up_to_date(monkeypatch, tmp_path):
    file = tmp_path / "old.db"
    monkeypatch.setenv("DATABASE_FILE", str(file))
    old = sqlite3.connect(file)
    old.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY, train TEXT)")
    old.execute("INSERT INTO alerts VALUES (7, '12566')")
    old.commit()
    old.close()
    with database() as db:
        assert dict(db.execute("SELECT * FROM alerts").fetchone()) == {"id": 7, "train": "12566", "destination": None, "be_there_by": None}
