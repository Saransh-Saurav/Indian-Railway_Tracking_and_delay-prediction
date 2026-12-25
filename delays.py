"""Delay forecasts. build_data.py makes data/stops.json and train_delay_model.py makes the model."""
import json
from pathlib import Path

import joblib

FOLDER = Path(__file__).parent
MODEL_FILE = FOLDER / "model" / "delay_model.joblib"
# {train: {station: [stop number, usual delay, bad-day delay, % over 30 min late, past runs, [usual delay Mon..Sun]]}}
STOPS = json.loads((FOLDER / "data" / "stops.json").read_text(encoding="utf-8"))


def features(number, total, history, day):
    """The model's inputs. Training and the app both use this, so they can never differ."""
    usual, bad, late, _, weekdays = history
    return [usual, bad, late, weekdays[day.weekday()], number, total, day.weekday(), day.month]


MODEL = joblib.load(MODEL_FILE) if MODEL_FILE.exists() else None  # missing only before the first training


def delay_status(minutes):
    for limit, status, color in ((5, "On Time", "green"), (30, "Slightly Delayed", "orange"), (90, "Moderately Delayed", "amber")):
        if minutes <= limit:
            return status, color
    return "Highly Delayed", "red"


def forecast(train_no, station, day):
    """The model's prediction for this date, or None without enough history."""
    number, *history = STOPS.get(train_no, {}).get(station, [0])
    if not history:
        return None
    predicted = MODEL.predict([features(number, len(STOPS[train_no]), history, day)])[0]
    usual, bad, late, runs, _ = history
    return {
        "mode": "forecast", "predicted_delay": max(0, round(predicted)), "usual_delay": usual, "bad_day": bad,
        "late_chance": late, "result_label": "ML Forecast", "value_label": "Predicted Delay",
        "source_note": f"Learned from past delays, including {runs} runs of this train here (Feb 2025 to Feb 2026).",
    }


def live_delay(payload, station):
    """Delay at this station from a live status reply, or the train's current delay."""
    data = payload.get("data", payload)
    stop = next((s for s in data.get("route", []) if s.get("stationCode") == station), {})
    values = (stop.get("delayArrival"), stop.get("delayDeparture"), data.get("delayMinutes"))
    delay = next((v for v in values if v is not None), None)
    if delay is None:
        return None
    return {
        "mode": "live", "predicted_delay": delay, "result_label": "Live Today", "value_label": "Latest Delay",
        "source_note": "From today's live running status.",
    }
