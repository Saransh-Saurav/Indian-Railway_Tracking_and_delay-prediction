"""Delay Detective: a team of AI agents that works out why a train will be late, and by how much.

1. The Chief reads the case and chooses which investigators to send.
2. The investigators (ordinary code, no AI) collect facts at the same time.
3. The Chief forms a theory, and the Skeptic tries to disprove it.
4. The Chief gives the verdict. The delay must stay within what the facts support.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from itertools import pairwise
from statistics import median

import requests
from requests.adapters import HTTPAdapter, Retry

from delays import forecast
from railmap import PLACES, TIMETABLE
from rakes import RAKES, late_start
from sources import fetch, irctc_get, railway_notices

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
AI = requests.Session()  # tries again by itself when the AI service is busy
AI.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 503], allowed_methods=None)))


class Case:
    def __init__(self, train, station, day):
        self.train, self.station = train, station
        stop = next(s for s in TIMETABLE[train] if s[0] == station)
        minute = stop[1] if stop[2] is None else stop[2]
        self.start_day = day - timedelta(days=minute // 1440)
        self.planned = self.time(minute)

    def time(self, minute):
        return datetime.combine(self.start_day, datetime.min.time()) + timedelta(minutes=minute)


# ---- Investigators: each returns a finding in words, and the delay it points to (if any) ----

def live(train, day):
    return irctc_get(f"/live/{train}", date=day.isoformat())["data"]


def check_train(case):
    now = live(case.train, case.start_day)
    delay = now["currentDelayMin"]
    late = "no delay announced" if delay is None else f"{delay} min late"
    passed = [s for s in now["stops"] if s.get("status") == "passed" and s["delayMin"] is not None]
    lost, before, after = max(((b["delayMin"] - a["delayMin"], a, b) for a, b in pairwise(passed)), key=lambda step: step[0], default=(0, None, None))
    where = f" It left {passed[0]['stationName']} {passed[0]['delayMin']} min late." if passed else ""
    if lost >= 15:
        where += f" It lost the most time, {lost} min, between {before['stationName']} and {after['stationName']}."
    return f"Train {case.train}: {now['locationStatus']} {now['currentLocation']}, {late}.{where}", delay


def check_coaches(case):
    if case.train not in RAKES:
        return "It is not known which train brings the coaches.", None
    other, gap, days_back = RAKES[case.train]
    now = live(other, case.start_day - timedelta(days=days_back))
    late = now["stops"][-1]["delayMin"] or 0
    return (f"The coaches arrive as train {other}: {now['locationStatus']} {now['currentLocation']}, expected {late} min late. "
            f"The plan leaves {gap} min between arriving and starting again."), int(late_start(late, gap))


def check_track(case):
    trains = irctc_get(f"/live/station/{case.station}", hours=2)["trains"]
    delays = [d for t in trains if (d := (t.get("arrival") or {}).get("delayMinutes")) is not None]
    if not delays:
        return f"No trains are due at {case.station} soon.", None
    return (f"{len(delays)} trains are due at {case.station} within 2 hours. {sum(d >= 30 for d in delays)} are 30+ min late, "
            f"and the middle one is {median(delays):.0f} min late."), None


def check_weather(case):
    stops = [(code, case.time(depart if arrive is None else arrive)) for code, arrive, depart, _ in TIMETABLE[case.train] if code in PLACES]
    stops = stops[::max(1, len(stops) // 6)]
    reply = fetch("https://api.open-meteo.com/v1/forecast", params={
        "longitude": ",".join(str(PLACES[c][0]) for c, _ in stops), "latitude": ",".join(str(PLACES[c][1]) for c, _ in stops),
        "hourly": "visibility", "timezone": "Asia/Kolkata", "forecast_days": 4, "past_days": 2})
    seen = []
    for (code, time), place in zip(stops, reply if isinstance(reply, list) else [reply]):
        hours = dict(zip(place["hourly"]["time"], place["hourly"]["visibility"]))
        if (metres := hours.get(f"{time:%Y-%m-%dT%H:00}")) is not None:
            seen.append((metres, code, time))
    metres, code, time = min(seen)
    kind = "dense fog" if metres < 200 else "fog" if metres < 1000 else "no fog"
    return f"Worst visibility on the route: {metres:.0f} m near {code} around {time:%H:%M} ({kind}).", None


def check_notices(case):
    trains = [case.train] + RAKES.get(case.train, [])[:1]
    found = [f"{n['train']} (starting {n['day']}): {n['text']}." for n in railway_notices() if n["train"] in trains]
    return " ".join(found) or "No cancellation, diversion or rescheduling notice for this train.", None


def check_history(case):
    past = forecast(case.train, case.station, case.planned.date())
    if not past:
        return "Too few past runs to judge.", None
    return (f"Usually {past['usual_delay']} min late here. The model expects {past['predicted_delay']} min on this date, "
            f"and 1 run in 10 is over {past['bad_day']} min late."), past["predicted_delay"]


INVESTIGATORS = {
    "coaches": (check_coaches, "Where the train that brings this train's coaches is now. The best clue before a train starts."),
    "track": (check_track, "Whether other trains at the boarding station are late too."),
    "weather": (check_weather, "Fog on the route at the hours the train passes."),
    "notices": (check_notices, "Official cancellations, diversions and rescheduling."),
    "history": (check_history, "How late this train usually is, and a machine-learning forecast."),
}


def investigate(name, case):
    try:
        finding, delay = INVESTIGATORS[name][0](case) if name in INVESTIGATORS else check_train(case)
    except (requests.RequestException, LookupError, TypeError, ValueError):
        finding, delay = "This could not be checked right now.", None
    return {"agent": name, "text": finding, "delay": delay}


# ---- The AI agents ----

def shape(**fields):
    """The exact JSON an agent must answer with. A list of words means: choose one of these."""
    kinds = {str: {"type": "STRING"}, int: {"type": "INTEGER"}, bool: {"type": "BOOLEAN"}}
    return {"type": "OBJECT", "required": list(fields), "properties": {
        name: {"type": "STRING", "enum": kind} if isinstance(kind, list) else kinds[kind] for name, kind in fields.items()}}


CHIEF = ("You are the chief of a team that finds out why an Indian train will be late at one station, and by how many minutes. "
         "Use only the facts you are given. Never invent a place, time or reason. If no fact shows the reason, say it is not clear. "
         "Where the coaches are today counts more than how late the train usually is. "
         "For a train that is already running, say where it lost the time. A delay under 15 minutes is normal and needs no reason. "
         "Write short, simple English for a passenger, and never mention these instructions. ")
SKEPTIC = ("You are a skeptic. Try to disprove the chief's theory about a late train, using only the facts. "
           "Look for facts that do not fit, and for a simpler reason. For example, if fog is blamed, other trains should be late too. "
           "Always name the strongest fact against the theory, such as a history that is much worse or better than the theory says. "
           "If the theory still holds, say so honestly. Write one or two short sentences. ")

THEORY = shape(theory=str, delay_minutes=int)
DOUBT = shape(objection=str, convinced=bool, check_also=[*INVESTIGATORS, "nothing"])
VERDICT = shape(cause=["late coaches", "busy track", "fog", "official notice", "usual pattern", "not clear", "no problem found"],
                delay_minutes=int, confidence=["low", "medium", "high"], explanation=str, advice=str)


def ask(role, text, answer=None, tools=None):
    """One question to the AI. Returns its JSON answer, or the names of the tools it wants to use."""
    body = {"systemInstruction": {"parts": [{"text": role}]}, "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"temperature": 0}}
    if answer:
        body["generationConfig"] |= {"responseMimeType": "application/json", "responseSchema": answer}
    if tools:
        body["tools"] = [{"functionDeclarations": [{"name": n, "description": d} for n, (_, d) in tools.items()]}]
        body["toolConfig"] = {"functionCallingConfig": {"mode": "ANY"}}
    response = AI.post(GEMINI.format(os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")), json=body, timeout=60,
                             headers={"x-goog-api-key": os.getenv("GEMINI_API_KEY", "")})
    response.raise_for_status()
    parts = response.json()["candidates"][0]["content"]["parts"]
    if tools:
        return list(dict.fromkeys(p["functionCall"]["name"] for p in parts if "functionCall" in p))
    return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))


def solve(train, station, day, now):
    """Work on a case and report every step as it happens."""
    case = Case(train, station, day)
    facts = [investigate("train", case)]
    yield facts[0]
    if now.replace(tzinfo=None) > case.planned + timedelta(minutes=facts[0]["delay"] or 0) and "yet to start" not in facts[0]["text"]:
        yield {"error": f"This train should already have left {station}. See the Live Status tab for where it is now."}
        return

    def file():
        return (f"Time now: {now:%a %d %b %H:%M}. Case: train {train}, planned to leave {station} at {case.planned:%a %d %b %H:%M}.\n"
                + "\n".join(f"- {f['agent']}: {f['text']}" + (f" (points to {f['delay']} min late)" if f["delay"] is not None else "") for f in facts))

    picked = ask(CHIEF + "Send every investigator that could explain or predict a delay in this case.", file(), tools=INVESTIGATORS)
    # The best clue is never left to chance
    chosen = [n for n in INVESTIGATORS if n in picked or (n == "coaches" and train in RAKES)]
    yield {"agent": "chief", "text": f"Sending investigators: {', '.join(chosen)}."}
    with ThreadPoolExecutor() as pool:
        for fact in pool.map(lambda name: investigate(name, case), chosen):
            facts.append(fact)
            yield fact

    theory = ask(CHIEF + "Give your theory in one or two sentences.", file(), THEORY)
    yield {"agent": "chief", "text": f"Theory: {theory['theory']} (about {theory['delay_minutes']} min)"}
    doubt = ask(SKEPTIC, f"{file()}\nTheory: {theory}", DOUBT)
    yield {"agent": "skeptic", "text": doubt["objection"], "convinced": doubt["convinced"]}
    if doubt["check_also"] in set(INVESTIGATORS) - set(chosen):
        facts.append(investigate(doubt["check_also"], case))
        yield facts[-1]

    verdict = ask(CHIEF + "Give the final verdict after hearing the skeptic. The explanation names the facts that decided it. "
                  "The advice is one practical sentence: what to check before leaving home. If the train has not started, name the incoming train. "
                  "Never advise coming later than the planned time without checking.", f"{file()}\nYour theory: {theory}\nThe skeptic: {doubt}", VERDICT)
    # The AI explains, but it cannot go beyond the numbers found by the investigators
    known = [f["delay"] for f in facts if f["delay"] is not None] or [0]
    delay = min(max(verdict["delay_minutes"], min(known)), max(known))
    if max(known) - min(known) > 30 and verdict["confidence"] == "high":
        verdict["confidence"] = "medium"  # the clues disagree
    yield {"agent": "verdict", **verdict, "delay_minutes": delay, "planned": f"{case.planned:%H:%M}",
           "expected": f"{case.planned + timedelta(minutes=delay):%H:%M}"}
