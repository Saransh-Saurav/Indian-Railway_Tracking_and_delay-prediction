import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from app import app
from railmap import PLACES, TIMETABLE, route_line
from search import STATIONS

ROWS = {row[0]: row for row in json.loads((ROOT / "data" / "map_stations.json").read_text(encoding="utf-8"))}


def test_pages_load():
    client = app.test_client()
    assert client.get("/map").status_code == 200
    assert len(client.get("/api/map/stations").json) == len(ROWS)


def test_nearly_every_station_with_trains_is_on_the_map():
    used = {s["code"] for s in STATIONS if s["trains"]}
    assert len(used & set(ROWS)) / len(used) > 0.98


def test_positions_are_in_the_right_place():
    for code, lat, lng in (("NDLS", 28.64, 77.22), ("CSMT", 18.94, 72.84), ("MAS", 13.08, 80.27), ("VGLJ", 25.44, 78.55)):
        assert abs(ROWS[code][3] - lat) < 0.05 and abs(ROWS[code][2] - lng) < 0.05
    assert all(6 < r[3] < 37.5 and 67 < r[2] < 98 for r in ROWS.values())


def test_official_borders_are_complete():
    features = app.test_client().get("/api/map/borders").json["features"]
    names = {f["properties"]["name"] for f in features if f["properties"]["kind"] == "name"}
    assert len(names) == 36 and {"Ladakh", "Jammu & Kashmir", "Arunachal Pradesh", "Telangana"} <= names
    outline = next(f for f in features if f["properties"]["kind"] == "country")["geometry"]["coordinates"]
    assert max(lat for line in outline for _, lat in line) > 37  # the northern tip of Ladakh


def test_route_passes_stations_between_stops_in_both_directions():
    codes = [stop[0] for stop in TIMETABLE["12301"]]
    line = route_line(codes)
    assert len(line) > 5 * len(codes)
    assert line[0] == PLACES["HWH"] and line[-1] == PLACES["NDLS"]
    assert route_line(codes[::-1]) == line[::-1]


def test_route_and_station_details():
    client = app.test_client()
    stops = client.get("/api/trains/12301/route").json["stops"]
    assert stops[0]["code"] == "HWH" and stops[0]["depart"] < stops[1]["arrive"]
    assert "12301" in {t["code"] for t in client.get("/api/stations/CNB/trains").json}
    assert client.get("/api/trains/99999/route").status_code == 404


def test_search_mixes_trains_and_stations():
    client = app.test_client()
    assert client.get("/api/search?q=12301").json[0]["code"] == "12301"
    assert client.get("/api/search?q=kanpur").json[0]["code"] == "CNB"
