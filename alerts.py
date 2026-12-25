"""Watches the trains people asked about, and emails them when something changes."""
import logging
import os
import smtplib
import time
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from threading import Thread

import requests

from database import database
from detective import Case, check_coaches, live
from guardian import advise
from railmap import TIMETABLE
from search import STATIONS, TRAINS
from sources import railway_notices

STATION_NAMES = {s["code"]: s["name"] for s in STATIONS}
TRAIN_NAMES = {t["code"]: t["name"] for t in TRAINS}


def now_in_india():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).replace(tzinfo=None)


def mail_ready():
    return bool(os.getenv("MAIL_ADDRESS") and os.getenv("MAIL_PASSWORD"))


def first_check(case):
    return case.planned - timedelta(hours=12)


def send_email(to, subject, text):
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = os.environ["MAIL_ADDRESS"], to, subject
    message.set_content(text)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(os.environ["MAIL_ADDRESS"], os.environ["MAIL_PASSWORD"])
        server.send_message(message)


def official_notice(case):
    """The railway's notice about this run: cancelled, diverted, partly cancelled or rescheduled."""
    return next((n for n in railway_notices() if n["train"] == case.train and n["day"] == case.start_day.isoformat()), None)


def delay_at_station(case):
    """(minutes late at the user's station, the reason if we know it)"""
    now = live(case.train, case.start_day)
    if now["currentDelayMin"] is None:  # not started yet, so look at the train that brings its coaches
        clue, late = check_coaches(case)
        return late or 0, clue if late else "The train has not started yet and no delay is announced."
    km = next(stop[3] for stop in TIMETABLE[case.train] if stop[0] == case.station)
    # The two services spell station names differently, so the stop is matched by its distance
    stop = min((s for s in now["stops"] if s["distanceKm"] is not None), key=lambda s: abs(s["distanceKm"] - km))
    return stop["delayMin"] or 0, f"The train has {now['locationStatus']} {now['currentLocation']}."


def news(alert, delay, cancelled, minutes_left):
    """The headline of the email to send now, or None when there is nothing new."""
    if cancelled:
        return None if alert["told_cancelled"] else "CANCELLED"
    late = f"{delay} min late" if delay > 0 else "on time"
    if minutes_left <= 45 and not alert["told_soon"]:
        return f"arriving soon, {late}"
    if alert["told_delay"] is None or abs(delay - alert["told_delay"]) >= 15:
        return f"now {late}" if alert["told_delay"] is not None else f"expected {late}"
    return None


def remember(alert, now, kind, text):
    """Keeps what the Guardian did, for the page and so that no team is called twice."""
    with database() as db:
        db.execute("INSERT INTO events VALUES (?, ?, ?, ?)", [alert["id"], now.isoformat(), kind, text])


def check(alert, now):
    case = Case(alert["train"], alert["station"], date.fromisoformat(alert["day"]))
    notice = official_notice(case)
    cancelled = bool(notice) and notice["kind"] == "CANCELLED"
    delay, reason = (alert["told_delay"] or 0, "The railway has cancelled this train.") if cancelled else delay_at_station(case)
    if notice and not cancelled:
        reason += f" Official notice: {notice['text']}."
    expected = case.planned + timedelta(minutes=delay)
    minutes_left = (expected - now).total_seconds() / 60
    if minutes_left < -30:
        with database() as db:
            db.execute("DELETE FROM alerts WHERE id = ?", [alert["id"]])  # the journey is over
        return
    headline = news(alert, delay, cancelled, minutes_left)
    if headline:
        train, place = f"{case.train} {TRAIN_NAMES.get(case.train, '')}", STATION_NAMES.get(case.station, case.station)
        times = f"Planned at {place}: {case.planned:%d %b, %H:%M}\n" + ("" if cancelled else f"Expected: {expected:%d %b, %H:%M}\n")
        send_email(alert["email"], f"{case.train} at {place}: {headline}",
                   f"{train}\n{times}\n{reason}\n\nThis is an estimate from unofficial data. Check the official status before you travel.\n"
                   "You asked for this alert in Indian Railway Tracker. Sign in there to delete it.")
        remember(alert, now, "news", f"{headline[0].upper()}{headline[1:]}. {reason}")
    with database() as db:
        db.execute("UPDATE alerts SET next_check = ?, told_cancelled = ?, told_soon = ?, told_delay = ? WHERE id = ?", [
            (now + timedelta(minutes=30 if minutes_left > 180 else 10)).isoformat(), int(cancelled),
            int(alert["told_soon"] or minutes_left <= 45), delay if headline else alert["told_delay"], alert["id"]])
        already = [event["kind"] for event in db.execute("SELECT kind FROM events WHERE alert_id = ?", [alert["id"]])]
    advice = headline and advise(alert, case, delay, cancelled, already, now)
    if advice:
        send_email(alert["email"], f"{case.train}: what you can do now", "\n\n".join(advice.values())
                   + "\n\nWritten with AI from unofficial data. Check IRCTC before you book, cancel or claim.")
        for kind, text in advice.items():
            remember(alert, now, kind, text)


def check_all(now):
    with database() as db:
        # Moved forward first, so no alert is checked twice at once, and a problem with one cannot repeat every minute.
        # Three at a time, because online a visit may last only 5 minutes
        due = db.execute("UPDATE alerts SET next_check = ? WHERE id IN (SELECT id FROM alerts WHERE next_check <= ? ORDER BY next_check LIMIT 3) AND next_check <= ? "
                         "RETURNING *, (SELECT email FROM users WHERE users.id = user_id) AS email",
                         [(now + timedelta(minutes=10)).isoformat(), now.isoformat(), now.isoformat()]).fetchall()
    for alert in due:
        try:
            check(alert, now)
        except (requests.RequestException, smtplib.SMTPException, OSError, LookupError, TypeError, ValueError) as problem:
            logging.warning("Alert %s was not checked: %r", alert["id"], problem)
        time.sleep(20 if len(due) > 1 else 0)  # the live data service allows 10 requests a minute
    return len(due)


def start_watching():
    """Looks for due alerts once a minute, for as long as the server runs."""
    def watch():
        while True:
            check_all(now_in_india())
            time.sleep(60)
    if mail_ready():
        Thread(target=watch, daemon=True).start()
