"""Sign in with Google, and the alerts of the signed-in user.

Authentication = who are you?          Google checks the password and tells us the answer.
Authorization  = what may you do?      Every query below also asks for the user's own id.
"""
import hmac
import os
from datetime import timedelta

from authlib.integrations.base_client import OAuthError
from authlib.integrations.flask_client import OAuth
from flask import Blueprint, jsonify, redirect, request, session, url_for

from alerts import check_all, first_check, mail_ready, now_in_india
from database import database
from detective import Case
from railmap import TIMETABLE

MAX_ALERTS = 10
accounts = Blueprint("accounts", __name__)
oauth = OAuth()


def add_accounts(app):
    app.secret_key = os.getenv("SECRET_KEY")  # signs the session cookie, so nobody can change it
    app.config.update(
        GOOGLE_CLIENT_ID=os.getenv("GOOGLE_CLIENT_ID"), GOOGLE_CLIENT_SECRET=os.getenv("GOOGLE_CLIENT_SECRET"),
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        SESSION_COOKIE_SAMESITE="Lax",  # other websites cannot act in the user's name
        SESSION_COOKIE_SECURE=os.getenv("FLASK_ENV") != "development",  # HTTPS only, except while developing
    )
    oauth.init_app(app)
    oauth.register("google", server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
                   client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"})
    app.register_blueprint(accounts)


def login_ready():
    needed = ["SECRET_KEY", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]
    if os.getenv("VERCEL"):  # it cannot save files, so the users need the online database
        needed.append("POSTGRES_URL")
    return all(os.getenv(name) for name in needed)


def current_user():
    if "user_id" not in session:
        return None
    with database() as db:
        return db.execute("SELECT * FROM users WHERE id = ?", [session["user_id"]]).fetchone()


# ---- Authentication ----

@accounts.route("/login")
def login():
    """Step 1: send the visitor to Google, with a secret "state" to recognise them when they return."""
    if not login_ready():
        return redirect("/?login=not-ready")
    local = request.host.startswith(("localhost", "127.0.0.1"))
    return oauth.google.authorize_redirect(url_for("accounts.callback", _external=True, _scheme="http" if local else "https"))


@accounts.route("/auth/callback")
def callback():
    """Step 2: Google sends the visitor back with a one-time code, which we swap for their identity."""
    try:
        person = oauth.google.authorize_access_token()["userinfo"]
    except OAuthError:  # they pressed Cancel, or the "state" did not match
        return redirect("/?login=failed")
    with database() as db:
        user = db.execute(
            "INSERT INTO users (google_id, email, name) VALUES (?, ?, ?) "
            "ON CONFLICT (google_id) DO UPDATE SET email = excluded.email, name = excluded.name RETURNING id",
            [person["sub"], person["email"], person.get("name", "Traveller")]).fetchone()
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]  # Step 3: remember them with a signed cookie
    return redirect("/")


@accounts.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return "", 204


@accounts.route("/api/me", methods=["GET", "DELETE"])
def me():
    user = current_user()
    if request.method == "DELETE" and user:
        with database() as db:
            db.execute("DELETE FROM users WHERE id = ?", [user["id"]])  # their alerts go too
        session.clear()
        return "", 204
    return jsonify({"user": user and {"name": user["name"], "email": user["email"]}, "emails_ready": mail_ready()})


# ---- Authorization: a user sees and deletes only their own alerts ----

@accounts.before_request
def alerts_need_login():
    if request.path.startswith("/api/alerts") and not current_user():
        return jsonify({"error": "Please sign in first."}), 401


@accounts.route("/api/alerts")
def list_alerts():
    with database() as db:
        rows = db.execute("SELECT id, train, station, day, destination, be_there_by FROM alerts WHERE user_id = ? ORDER BY day", [session["user_id"]]).fetchall()
        return jsonify([{**row, "events": [dict(e) for e in db.execute(
            "SELECT time, kind, text FROM events WHERE alert_id = ? ORDER BY rowid DESC", [row["id"]])]} for row in rows])


@accounts.route("/api/alerts", methods=["POST"])
def add_alert():
    if not mail_ready():
        return jsonify({"error": "This server cannot send emails yet, so the alert was not saved."}), 503
    wanted = request.get_json()
    if not isinstance(wanted, dict):
        return jsonify({"error": "The journey is not valid."}), 400
    train, station, destination = (str(wanted.get(name) or "") for name in ("train", "station", "destination"))
    now = now_in_india()
    try:
        day = now.fromisoformat(str(wanted.get("date", ""))).date()
        limit = now.fromisoformat(wanted["be_there_by"]).replace(tzinfo=None).isoformat() if wanted.get("be_there_by") else None
    except (ValueError, TypeError):
        return jsonify({"error": "The date is not valid."}), 400
    stops = [stop[0] for stop in TIMETABLE.get(train, [])]
    if station not in stops:
        return jsonify({"error": "This train does not stop there in our timetable."}), 400
    if destination and destination not in stops[stops.index(station) + 1:]:
        return jsonify({"error": "This train does not go there from your station."}), 400
    if limit and not destination:
        return jsonify({"error": "Please also choose where you get off."}), 400
    if not now.date() <= day <= now.date() + timedelta(days=120):
        return jsonify({"error": "Please choose a day in the next 120 days."}), 400
    case = Case(train, station, day)
    if limit and limit <= case.planned.isoformat():
        return jsonify({"error": "You must be there before the train leaves. Please choose a later time."}), 400
    check = max(now, first_check(case))
    with database() as db:
        count = db.execute("SELECT COUNT(*) AS total FROM alerts WHERE user_id = ? AND NOT (train = ? AND station = ? AND day = ?)",
                           [session["user_id"], train, station, day.isoformat()]).fetchone()["total"]  # changing an old alert is always allowed
        if count >= MAX_ALERTS:
            return jsonify({"error": f"You can have {MAX_ALERTS} alerts. Please delete one first."}), 400
        db.execute("INSERT INTO alerts (user_id, train, station, day, next_check, destination, be_there_by) VALUES (?, ?, ?, ?, ?, ?, ?) "
                   "ON CONFLICT (user_id, train, station, day) DO UPDATE SET destination = excluded.destination, be_there_by = excluded.be_there_by",
                   [session["user_id"], train, station, day.isoformat(), check.isoformat(), destination or None, limit])
    return jsonify({"first_email": check.isoformat()}), 201


@accounts.route("/api/alerts/<int(max=2147483647):number>", methods=["DELETE"])
def delete_alert(number):
    with database() as db:
        gone = db.execute("DELETE FROM alerts WHERE id = ? AND user_id = ?", [number, session["user_id"]]).rowcount
    return ("", 204) if gone else (jsonify({"error": "Alert not found."}), 404)


# ---- The alarm clock ----

@accounts.route("/api/check-alerts")
def check_alerts():
    """An online server sleeps between visits, so a timer service opens this address every few minutes."""
    secret = os.getenv("CRON_SECRET")
    if not secret or not hmac.compare_digest(request.headers.get("Authorization", "").encode(), f"Bearer {secret}".encode()):
        return jsonify({"error": "Only the timer may open this."}), 401
    return jsonify({"checked": check_all(now_in_india()) if mail_ready() else 0})
