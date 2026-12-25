import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import accounts
import alerts
import app as web
import database

NOW = datetime(2026, 12, 25, 6, 0)  # 12566 is planned to leave NDLS at 12:45


def fake_turso():
    """Answers web requests in the format of Turso, from a database in memory."""
    link = sqlite3.connect(":memory:", isolation_level=None)

    def cell(value):
        return {"type": "null"} if value is None else {"type": "integer", "value": str(value)} if isinstance(value, int) else {"type": "text", "value": value}

    def post(url, json, headers, timeout):
        assert url == "https://test.turso.io/v2/pipeline" and headers == {"Authorization": "Bearer token"}
        results = []
        for step in json["requests"][:-1]:
            values = [int(a["value"]) if a["type"] == "integer" else a.get("value") for a in step["stmt"].get("args", [])]
            try:
                done = link.execute(step["stmt"]["sql"], values)
                rows = [[cell(v) for v in row] for row in done.fetchall()]
                results.append({"type": "ok", "response": {"result": {
                    "cols": [{"name": c[0]} for c in done.description or []], "rows": rows, "affected_row_count": max(done.rowcount, 0)}}})
            except sqlite3.Error as problem:
                results.append({"type": "error", "error": {"message": str(problem)}})
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"results": results})
    return post


@pytest.fixture(autouse=True, params=["file", "online"])
def private_copy(request, monkeypatch, tmp_path):
    """An empty database of both kinds, no real emails, and a fixed time."""
    monkeypatch.setenv("DATABASE_FILE", str(tmp_path / "test.db"))
    monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
    if request.param == "online":
        monkeypatch.setenv("TURSO_DATABASE_URL", "libsql://test.turso.io")
        monkeypatch.setenv("TURSO_AUTH_TOKEN", "token")
        monkeypatch.setattr(database, "requests", SimpleNamespace(post=fake_turso()))
        database.turso.cache_clear()
    monkeypatch.setitem(web.app.config, "SECRET_KEY", "test")
    monkeypatch.setitem(web.app.config, "SESSION_COOKIE_SECURE", False)
    monkeypatch.setattr(accounts, "now_in_india", lambda: NOW)
    monkeypatch.setattr(accounts, "mail_ready", lambda: True)
    monkeypatch.setattr(alerts, "advise", lambda *details: {})  # the Guardian has its own tests


def visitor(google_id=None):
    """A browser. With a google_id, it signs in the way Google would send it back."""
    browser = web.app.test_client()
    if google_id:
        person = {"sub": google_id, "email": f"{google_id}@example.com", "name": google_id}
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(accounts.oauth.google, "authorize_access_token", lambda: {"userinfo": person})
            assert browser.get("/auth/callback").status_code == 302
    return browser


def add(browser, **changes):
    return browser.post("/api/alerts", json={"train": "12566", "station": "NDLS", "date": "2026-12-25", **changes})


def test_alerts_need_a_sign_in():
    assert visitor().get("/api/alerts").status_code == 401
    assert add(visitor()).status_code == 401


def test_a_return_without_the_secret_state_is_refused(monkeypatch):
    reply = visitor().get("/auth/callback?code=stolen&state=guess")
    assert reply.location == "/?login=failed"


def test_a_changed_cookie_does_not_sign_anyone_in():
    browser = visitor("asha")
    cookie = browser.get_cookie("session").value
    browser.set_cookie("session", cookie[:-4] + "AAAA")
    assert browser.get("/api/me").json["user"] is None


def test_signing_in_twice_keeps_one_account():
    add(visitor("asha"))
    assert len(visitor("asha").get("/api/alerts").json) == 1


def test_users_cannot_see_or_delete_the_alerts_of_others():
    asha, ravi = visitor("asha"), visitor("ravi")
    add(asha)
    number = asha.get("/api/alerts").json[0]["id"]
    assert ravi.get("/api/alerts").json == []
    assert ravi.delete(f"/api/alerts/{number}").status_code == 404
    assert asha.delete(f"/api/alerts/{number}").status_code == 204


@pytest.mark.parametrize("changes", [{"station": "MAS"}, {"train": "1"}, {"date": "2026-12-24"}, {"date": "soon"},
                                     {"destination": "NDLS"}, {"destination": "MAS"}, {"be_there_by": "2026-12-26T10:00"},
                                     {"destination": "CNB", "be_there_by": "later"}])
def test_impossible_alerts_are_refused(changes):
    assert add(visitor("asha"), **changes).status_code == 400


def test_no_alert_is_promised_when_emails_cannot_be_sent(monkeypatch):
    monkeypatch.setattr(accounts, "mail_ready", lambda: False)
    asha = visitor("asha")
    assert asha.get("/api/me").json["emails_ready"] is False
    assert add(asha).status_code == 503


def test_deleting_the_account_deletes_everything():
    asha = visitor("asha")
    add(asha)
    assert asha.delete("/api/me").status_code == 204
    assert asha.get("/api/me").json["user"] is None
    with alerts.database() as db:
        assert db.execute("SELECT * FROM alerts").fetchall() == []


def test_emails_are_sent_only_for_news(monkeypatch):
    sent, now = [], {"delay": 0, "cancelled": False}
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text: sent.append(subject.split(": ")[1]))
    monkeypatch.setattr(alerts, "official_notice", lambda case: {"kind": "CANCELLED"} if now["cancelled"] else None)
    monkeypatch.setattr(alerts, "delay_at_station", lambda case: (now["delay"], ""))
    asha = visitor("asha")
    add(asha)

    def at(hour, minute, **changes):
        now.update(changes)
        alerts.check_all(NOW.replace(hour=hour, minute=minute))

    at(6, 0)
    at(6, 5, delay=60)  # too early: the next check is at 6:30
    at(6, 30)
    at(7, 0, delay=70)  # a small change is not news
    at(13, 15)
    at(13, 25)
    at(13, 35, cancelled=True)
    at(13, 45)
    assert sent == ["expected on time", "now 60 min late", "arriving soon, 70 min late", "CANCELLED"]
    at(14, 30, cancelled=False)
    assert asha.get("/api/alerts").json == []  # the journey is over


def test_delay_is_read_at_the_users_own_station(monkeypatch):
    stops = [{"distanceKm": km, "delayMin": late} for km, late in ((0, 9), (None, 13), (730, 6), (1171, 44))]
    monkeypatch.setattr(alerts, "live", lambda *a: {"currentDelayMin": 5, "locationStatus": "departed from", "currentLocation": "X", "stops": stops})
    day = NOW.date() + timedelta(days=1)
    assert alerts.delay_at_station(alerts.Case("12565", "CNB", day))[0] == 6
    assert alerts.delay_at_station(alerts.Case("12565", "NDLS", day))[0] == 44


def test_only_the_timer_can_start_a_check(monkeypatch):
    monkeypatch.setattr(accounts, "check_all", lambda now: 2)
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert visitor().get("/api/check-alerts", headers={"Authorization": "Bearer None"}).status_code == 401
    monkeypatch.setenv("CRON_SECRET", "right")
    assert visitor().get("/api/check-alerts", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert visitor().get("/api/check-alerts", headers={"Authorization": "Bearer right"}).json == {"checked": 2}


def test_google_returns_to_a_safe_address(monkeypatch):
    for name in ("SECRET_KEY", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setattr(accounts.oauth.google, "authorize_redirect", lambda address: address)
    assert visitor().get("/login", base_url="http://localhost:5000").text == "http://localhost:5000/auth/callback"
    assert visitor().get("/login", base_url="http://site.vercel.app").text == "https://site.vercel.app/auth/callback"
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
    assert visitor().get("/login").location == "/?login=not-ready"
