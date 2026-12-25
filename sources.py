"""The outside services this app asks for live data."""
import os
from datetime import date, timedelta
from threading import Lock

import requests
from cachetools import TTLCache, cached

from delays import forecast


def fetch(url, **options):
    response = requests.get(url, timeout=25, **options)
    response.raise_for_status()
    return response.json()


def rail_get(endpoint):
    """RailRadar: 500 free requests a month."""
    return fetch(f"https://api.railradar.in/v1{endpoint}", headers={"Authorization": f"Bearer {os.getenv('RAILAPI_KEY')}"})


@cached(TTLCache(maxsize=500, ttl=60), lock=Lock())
def irctc_get(endpoint, **params):
    """irctc.dev, an unofficial service: 10 requests a minute."""
    return fetch(f"https://api.irctc.dev/api/v1{endpoint}", params=params, headers={"x-api-key": os.getenv("IRCTC_DEV_KEY")})


# Repeated requests are answered from memory, which saves the monthly API quota
@cached(TTLCache(maxsize=500, ttl=6 * 3600), lock=Lock())
def trains_on(start, end, day):
    """Direct trains, each with the delay we expect when it arrives."""
    reply = rail_get(f"/trains/between/{start}/{end}?date={day}")
    for t in reply["data"]["trains"]:
        arrival = date.fromisoformat(day) + timedelta(days=t["to"]["day"] - t["from"]["day"])
        t["forecast"] = forecast(t["train"]["number"], t["to"]["code"], arrival)
    return reply


@cached(TTLCache(maxsize=2000, ttl=86400), lock=Lock())
def fares(train, start, end):
    return irctc_get(f"/trains/{train}/fare", **{"from": start, "to": end, "class": "all"})["fares"]


@cached(TTLCache(maxsize=2000, ttl=600), lock=Lock())
def seats(train, start, end, travel_class, day):
    """Seats on this day and the next days the train runs."""
    return irctc_get(f"/trains/{train}/availability", **{"from": start, "to": end, "class": travel_class}, date=f"{day:%d-%m-%Y}")["availability"]


@cached(TTLCache(maxsize=1, ttl=3600), lock=Lock())
def railway_notices():
    """Every cancelled, diverted or rescheduled train, from the railway's official notices."""
    return [
        {"train": t["trainNumber"], "name": t["trainName"], "day": t["startDate"], "kind": t["primaryType"],
         "text": " ".join(dict.fromkeys(e["message"].strip("[] ") for e in t["exceptions"]))}
        for t in rail_get("/trains/exceptions")["data"]["trains"]
    ]


@cached(TTLCache(maxsize=500, ttl=6 * 3600), lock=Lock())
def connections(start, end, day):
    """Trips with one or two changes of train, best first."""
    response = requests.post("https://api.railradar.in/v1/journeys/plan", timeout=25,
                             headers={"Authorization": f"Bearer {os.getenv('RAILAPI_KEY')}"},
                             json={"stops": [start, end], "date": day, "minTransfers": 1, "maxTransfers": 2,
                                   "maxItineraries": 4, "maxWaitMinutes": 600})
    response.raise_for_status()
    return response.json()["data"]["segments"][0]["plan"]["itineraries"]


def vacant_berths(train, station, day):
    """Empty berths from the reservation chart, once the railway has prepared it."""
    chart = irctc_get(f"/trains/{train}/chart-vacant", boardingStation=station, date=day)
    status = chart.get("chartStatus", chart)
    return {
        "prepared": status["isChartPrepared"], "message": status.get("message", ""), "made_at": status.get("currentChartTime"),
        "berths": [{key: b[key] for key in ("coach", "class", "berthNo", "berthType", "from", "to")} for b in chart["vacantBerths"]],
    }
