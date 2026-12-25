import json
import os
import requests
from datetime import date, datetime, timedelta, timezone
from threading import Lock

from cachetools import TLRUCache, TTLCache, cached
from flask import Flask, Response, jsonify, render_template, request, send_from_directory
from dotenv import load_dotenv

from accounts import add_accounts
from alerts import start_watching
from alternatives import alternatives
from delays import STOPS, delay_status, forecast, live_delay
from detective import solve
from railmap import TIMETABLE, route_line, trains_at, trains_now
from search import STATIONS, TRAINS, search
from sources import connections, fares, irctc_get, rail_get, railway_notices, seats, trains_on, vacant_berths
from trip import plan

STATION_NAMES = {s["code"]: s["name"] for s in STATIONS}
TRAINS_BY_CODE = {t["code"]: t for t in TRAINS}

load_dotenv()

app = Flask(__name__)
add_accounts(app)

RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "")
RAILAPI_KEY  = os.getenv("RAILAPI_KEY", "")

PNR_HOST  = "irctc-indian-railway-pnr-status.p.rapidapi.com"


def now_ist():
    """The time in India. Hosting servers usually run on UTC, which is 5.5 hours behind."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30)))


def today_ist():
    return now_ist().date()


def parse_day():
    """Return (day, None) or (None, error response)."""
    try:
        day = date.fromisoformat(request.args.get("date") or today_ist().isoformat())
    except ValueError:
        return None, (jsonify({"error": "The date is not valid."}), 400)
    if day < today_ist():
        return None, (jsonify({"error": "Please choose today or a later date."}), 400)
    return day, None


def keep_until(key, reply, now):
    """A finished run no longer changes, so it is kept for a day. A running train is kept for a minute."""
    finished = reply.get("data", {}).get("status") == "completed"
    return now + (86400 if finished else 60)


@cached(TLRUCache(maxsize=500, ttu=keep_until), lock=Lock())
def live_train(train_no, start_day=""):
    """Status of the current run, or of the run that started on `start_day`."""
    return rail_get(f"/trains/{train_no}/live" + (f"?date={start_day}" if start_day else ""))


@app.errorhandler(requests.RequestException)
def api_failed(error):
    status = error.response.status_code if error.response is not None else None
    message = {
        401: "The API key was rejected. Check your .env file.",
        404: "No data found. Please check the number or station.",
        422: "This train is not running on that day, or has not started yet.",
        429: "The API request limit is used up. Please try again later.",
    }.get(status, "The railway data service is not responding. Please try again.")
    return jsonify({"error": message}), 502


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/map")
def rail_map():
    return render_template("map.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/api/map/<any(stations, network, borders):name>")
def map_data(name):
    return send_from_directory("data", f"map_{name}.json", max_age=86400)


@cached(TTLCache(maxsize=1, ttl=10), lock=Lock())
def moving_trains():
    return trains_now(now_ist())


@app.route("/api/map/trains")
def map_trains():
    return jsonify(moving_trains())


@app.route("/api/search")
def search_all():
    """Trains and stations together. Trains come first when the query starts with a number."""
    query = request.args.get("q", "").strip()
    found = [search(TRAINS, query, 5), search(STATIONS, query, 5)]
    return jsonify(sum(found if query[:1].isdigit() else found[::-1], []))


@app.route("/api/trains/<number>/route")
def train_route(number):
    if number not in TIMETABLE:
        return jsonify({"error": "This train is not in our timetable."}), 404
    stops = [{"code": c, "name": STATION_NAMES.get(c, c), "arrive": arrive, "depart": depart, "km": km}
             for c, arrive, depart, km in TIMETABLE[number]]
    return jsonify({"number": number, "name": TRAINS_BY_CODE.get(number, {}).get("name", ""), "stops": stops,
                    "line": route_line([s["code"] for s in stops])})


@app.route("/api/stations/<code>/trains")
def station_trains(code):
    return jsonify([
        {"code": n, "name": TRAINS_BY_CODE.get(n, {}).get("name", ""), "route": TRAINS_BY_CODE.get(n, {}).get("route", ""), "time": time}
        for n, time in trains_at(code)
    ])


@app.route("/api/stations")
def stations():
    return jsonify(search(STATIONS, request.args.get("q", "")))


@app.route("/api/trains")
def trains():
    return jsonify(search(TRAINS, request.args.get("q", "")))


@app.route("/api/alternatives")
def alternative_routes():
    start, end = request.args.get("from", "").upper(), request.args.get("to", "").upper()
    return jsonify([
        {"from": {"code": a, "name": STATION_NAMES.get(a, a)}, "to": {"code": b, "name": STATION_NAMES.get(b, b)}, "trains": n}
        for a, b, n in alternatives(STOPS, start, end)
    ])


@app.route("/check")
def check_pnr():
    pnr = request.args.get("pnr", "").strip()
    if not pnr or not pnr.isdigit() or len(pnr) != 10:
        return jsonify({"error": "Invalid PNR number."}), 400
    if not RAPIDAPI_KEY:
        return jsonify({"error": "RAPIDAPI_KEY not configured."}), 500
    response = requests.get(
        f"https://{PNR_HOST}/getPNRStatus/{pnr}",
        headers={"x-rapidapi-key": RAPIDAPI_KEY, "x-rapidapi-host": PNR_HOST},
        timeout=10,
    )
    response.raise_for_status()
    return jsonify(response.json())


@app.route("/trains_between")
def trains_between():
    start = request.args.get("from", "").strip().upper()
    end = request.args.get("to", "").strip().upper()
    if not (start.isalnum() and end.isalnum()):
        return jsonify({"error": "Please choose both stations."}), 400
    day, error = parse_day()
    if error:
        return error
    if not RAILAPI_KEY:
        return jsonify({"error": "RAILAPI_KEY not configured."}), 500
    return jsonify(trains_on(start, end, day.isoformat()))


@app.route("/live_status")
def live_status():
    train_no = request.args.get("train", "").strip()
    if not train_no.isalnum():
        return jsonify({"error": "Please enter a train number."}), 400
    start_day = request.args.get("date", "")
    past_days = [(today_ist() - timedelta(days=n)).isoformat() for n in range(31)]
    if start_day and start_day not in past_days:
        return jsonify({"error": "Please choose a day in the last 30 days."}), 400
    if not RAILAPI_KEY:
        return jsonify({"error": "RAILAPI_KEY not configured."}), 500
    return jsonify(live_train(train_no, start_day))


@app.route("/api/notices")
def notices():
    return jsonify(railway_notices())


@app.route("/api/stations/<code>/board")
def station_board(code):
    hours = request.args.get("hours", "2")
    if not code.isalnum() or hours not in ("2", "4", "8"):
        return jsonify({"error": "Please choose a station and 2, 4 or 8 hours."}), 400
    return jsonify(irctc_get(f"/live/station/{code.upper()}", hours=int(hours))["trains"])


def trip_details():
    """(details, None) for the train, stations and class in the address, or (None, error)."""
    found = {name: request.args.get(name, "").upper() for name in ("train", "from", "to", "class") if name in request.args}
    if len({"from", "to"} & set(found)) < 2 or not all(value.isalnum() for value in found.values()):
        return None, (jsonify({"error": "Please choose both stations."}), 400)
    return found, None


@app.route("/api/fares")
def train_fares():
    trip, error = trip_details()
    return error or jsonify(fares(trip.get("train"), trip["from"], trip["to"]))


@app.route("/api/seats")
def train_seats():
    trip, error = trip_details()
    day, bad_day = parse_day()
    if error or bad_day:
        return error or bad_day
    return jsonify(seats(trip.get("train"), trip["from"], trip["to"], trip.get("class"), day))


@app.route("/api/connections")
def trips_with_changes():
    trip, error = trip_details()
    day, bad_day = parse_day()
    return error or bad_day or jsonify(connections(trip["from"], trip["to"], day.isoformat()))


@app.route("/api/chart")
def seat_chart():
    train, station = request.args.get("train", ""), request.args.get("station", "").upper()
    if not (train.isdigit() and station.isalnum()):
        return jsonify({"error": "Please choose a train and a station."}), 400
    day, error = parse_day()
    return error or jsonify(vacant_berths(train, station, day.isoformat()))


finished = TTLCache(maxsize=200, ttl=600)  # answers of the AI teams


def stream(team, *case):
    """Sends each step of an AI team as one line of JSON, as soon as it is known."""
    if not os.getenv("GEMINI_API_KEY"):
        return jsonify({"error": "GEMINI_API_KEY not configured."}), 500

    def steps():
        key, done = (team, *case), []
        try:
            for step in finished.get(key) or team(*case, now_ist()):
                done.append(step)
                yield json.dumps(step) + "\n"
            if "could not be checked" not in str(done):  # an incomplete answer is worth another try
                finished[key] = done
        except (requests.RequestException, LookupError, TypeError, ValueError) as problem:
            app.logger.warning("The AI team stopped: %r", problem)
            yield json.dumps({"error": "A service did not answer, or its free limit is used up. Please try again in a minute."}) + "\n"

    return Response(steps(), mimetype="application/x-ndjson")


@app.route("/api/trip")
def trip_team():
    trip, error = trip_details()
    day, bad_day = parse_day()
    return error or bad_day or stream(plan, trip["from"], trip["to"], day, request.args.get("need", "").strip()[:300], request.args.get("skip", ""))


@app.route("/api/detective")
def detective():
    train, station = request.args.get("train", "").zfill(5), request.args.get("station", "").upper()
    day, error = parse_day()
    if error:
        return error
    if station not in [stop[0] for stop in TIMETABLE.get(train, [])]:
        return jsonify({"error": f"Train {train} does not stop at {station} in our timetable."}), 404
    if day > today_ist() + timedelta(days=1):
        return jsonify({"error": "The detective needs live clues, so it works for today and tomorrow only."}), 400
    return stream(solve, train, station, day)


@app.route("/predict_delay")
def predict_delay():
    """Live delay for today when the train is running, otherwise the model's forecast."""
    train_no = request.args.get("train", "").strip().zfill(5)
    station = request.args.get("station", "").strip().upper()
    day, error = parse_day()
    if error:
        return error
    if station not in STOPS.get(train_no, {}):
        return jsonify({"error": f"Train {train_no} does not stop at {station} in our timetable."}), 404

    result = None
    if day == today_ist() and RAILAPI_KEY:
        try:
            result = live_delay(live_train(train_no), station)
        except requests.RequestException:
            pass  # not running yet, or the API is down: use the history instead
    result = result or forecast(train_no, station, day)
    if not result:
        return jsonify({"error": "There are too few past records for this train here."}), 404
    status, color = delay_status(result["predicted_delay"])
    return jsonify({**result, "train_no": train_no, "station": station, "status": status, "color": color,
                    "day_of_week": day.strftime("%A")})


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port  = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "production") == "development"
    if not debug or os.getenv("WERKZEUG_RUN_MAIN"):  # debug mode runs two copies, and only one may send emails
        start_watching()
    app.run(host="0.0.0.0", port=port, debug=debug)
