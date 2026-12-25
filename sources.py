"""The outside services this app asks for live data."""
import os
from threading import Lock

import requests
from cachetools import TTLCache, cached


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


@cached(TTLCache(maxsize=1, ttl=1800), lock=Lock())
def railway_notices():
    """{train: [(start date, message)]} for every cancelled, diverted or rescheduled train."""
    notices = {}
    for t in rail_get("/trains/exceptions")["data"]["trains"]:
        notices.setdefault(t["trainNumber"], []).append((t["startDate"], t["message"]))
    return notices


def vacant_berths(train, station, day):
    """Empty berths from the reservation chart, once the railway has prepared it."""
    chart = irctc_get(f"/trains/{train}/chart-vacant", boardingStation=station, date=day)
    status = chart.get("chartStatus", chart)
    return {
        "prepared": status["isChartPrepared"], "message": status.get("message", ""), "made_at": status.get("currentChartTime"),
        "berths": [{key: b[key] for key in ("coach", "class", "berthNo", "berthType", "from", "to")} for b in chart["vacantBerths"]],
    }
