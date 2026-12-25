"""Our railway tools for AI apps such as Claude, through the Model Context Protocol (MCP).

An AI app starts this file and asks which tools it has. Each function below is one tool: its name, type hints and
description are all the AI sees. PNR numbers, accounts and emails are left out on purpose, because they are personal.
"""
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Literal

import requests
from dotenv import load_dotenv
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

import sources
from delays import forecast
from detective import live, solve
from railmap import TIMETABLE
from search import STATIONS, TRAINS, search
from trip import plan

load_dotenv(Path(__file__).parent / ".env")
server = MCPServer("Indian Railways", instructions=(
    "Unofficial data about Indian trains. Stations are given as codes such as NDLS, so use find first when you only have a name. "
    "Days are days in India, and today is used when you leave the day out. Fares and seats are unofficial: tell people to check IRCTC."))


def now():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).replace(tzinfo=None)


def tool(function):
    """Adds the function to the server. Every tool only reads, and explains a failure in plain words."""
    @wraps(function)
    def safe(*args, **details):
        try:
            return function(*args, **details)
        except (requests.RequestException, KeyError, StopIteration) as problem:
            busy = getattr(getattr(problem, "response", None), "status_code", None) == 429
            raise ToolError("The free limit of the railway service is used up for now. Try again in a minute." if busy
                            else "The railway service has no answer for this. Check the train number, station codes and day.") from None
    return server.tool(annotations=ToolAnnotations(readOnlyHint=True))(safe)


def team_answer(steps):
    """The last step of an AI team is its answer. The steps before it show how the team got there."""
    *work, answer = steps
    if "error" in answer:
        raise ToolError(answer["error"])
    return {"answer": answer, "how": [f"{step['agent']}: {step['text']}" for step in work]}


@tool
def find(name: str) -> dict:
    """Find the code of a station or the number of a train from its name."""
    return {"stations": search(STATIONS, name, 5), "trains": search(TRAINS, name, 5)}


@tool
def trains_between(start: str, end: str, day: date | None = None) -> list[dict]:
    """Direct trains between two station codes, with the delay our machine-learning model expects on arrival."""
    return [{"train": t["train"]["number"], "name": t["train"]["name"], "leaves": f"{t['from']['departure']} from {t['from']['name']}",
             "arrives": f"{t['to']['arrival']} at {t['to']['name']}", "minutes": t["duration"],
             "expected_delay": t["forecast"] and t["forecast"]["predicted_delay"]}
            for t in sources.trains_on(start.upper(), end.upper(), (day or now().date()).isoformat())["data"]["trains"]]


@tool
def live_status(train: str, start_day: date | None = None) -> dict:
    """Where a train is now, how late it is, and its next stops. start_day is the day it left its first station."""
    run = live(train, start_day or now().date())
    coming = [s for s in run["stops"] if s["status"] != "passed"]
    return {"where": f"{run['locationStatus']} {run['currentLocation']}", "delay_minutes": run["currentDelayMin"], "updated": run["lastUpdated"],
            "next_stops": [{"station": s["stationName"], "arrives": s["arrives"], "delay_minutes": s["delayMin"]} for s in coming[:5]]}


@tool
def station_board(station: str, hours: Literal[2, 4, 8] = 2) -> list[dict]:
    """Trains at a station in the next hours, with expected times, delays and platforms."""
    return [{"train": t["trainNo"], "name": t["trainName"], "platform": (t.get("platform") or {}).get("number"),
             **{side: {"expected": t[side].get("actualOrEstimated"), "delay_minutes": t[side].get("delayMinutes")}
                for side in ("arrival", "departure") if t.get(side)}}
            for t in sources.irctc_get(f"/live/station/{station.upper()}", hours=hours)["trains"]]


@tool
def delay_forecast(train: str, station: str, day: date | None = None) -> dict:
    """How late a train will probably be at a station on a day, from a model trained on a year of past delays."""
    found = forecast(train, station.upper(), day or now().date())
    if not found:
        raise ToolError("There are too few past records of this train at this station.")
    return {key: found[key] for key in ("predicted_delay", "usual_delay", "bad_day", "late_chance")}


@tool
def fares_and_seats(train: str, start: str, end: str, day: date | None = None, travel_class: str = "") -> dict:
    """Fares of every class. Give a travel_class such as SL, 3A or 2A to also get its seats on that day and later days."""
    start, end = start.upper(), end.upper()
    reply = {"fares": {f["class"]: f["totalFare"] for f in sources.fares(train, start, end)}}
    if travel_class:
        reply["seats"] = {s["date"]: s["status"] for s in sources.seats(train, start, end, travel_class.upper(), day or now().date())[:7]}
    return reply


@tool
def official_notices(train: str = "", kind: Literal["CANCELLED", "PARTIALLY_CANCELLED", "DIVERTED", "RESCHEDULED", ""] = "") -> list[dict]:
    """Official notices about cancelled, diverted and rescheduled trains. Give a train number, a kind, or both."""
    if not train and not kind:
        raise ToolError("Give a train number or a kind: the full list has hundreds of notices.")
    return [n for n in sources.railway_notices() if train in ("", n["train"]) and kind in ("", n["kind"])]


@tool
def why_late(train: str, station: str, day: date | None = None) -> dict:
    """Send a team of AI agents to find out whether a train will leave a station late, and why. Today and tomorrow only. Takes up to a minute."""
    station, day = station.upper(), day or now().date()
    if station not in [stop[0] for stop in TIMETABLE.get(train, [])]:
        raise ToolError(f"Train {train} does not stop at {station} in our timetable.")
    if not now().date() <= day <= now().date() + timedelta(days=1):
        raise ToolError("This needs live clues, so it works for today and tomorrow only.")
    return team_answer(solve(train, station, day, now()))


@tool
def plan_trip(start: str, end: str, day: date | None = None, need: str = "") -> dict:
    """Send a team of AI agents to choose the best train and a backup. need is what matters to the passenger in their own words,
    such as 'exam at 10 am on Monday, old mother, at most 2000 rupees'. Leave out names. Takes up to a minute."""
    return team_answer(plan(start.upper(), end.upper(), day or now().date(), need[:300], "", now()))


if __name__ == "__main__":
    server.run()  # talks to the AI app through standard input and output
