import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from app import app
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
