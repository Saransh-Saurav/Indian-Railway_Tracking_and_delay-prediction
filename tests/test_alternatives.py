import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from alternatives import CITY_GROUPS, alternatives
from app import app
from search import STATIONS


def pairs(start, end):
    found = app.test_client().get(f"/api/alternatives?from={start}&to={end}").json
    return {(o["from"]["code"], o["to"]["code"]) for o in found}


def test_delhi_to_mumbai_matches_irctc():
    found = pairs("NDLS", "LTT")
    assert {("NZM", "BDTS"), ("NDLS", "CSMT"), ("NZM", "KYN")} <= found
    assert ("NDLS", "LTT") not in found


def test_direction_and_best_pair():
    schedule = {"1": {"NZM": {"station_no": 1}, "BDTS": {"station_no": 5}, "BVI": {"station_no": 4}}}
    assert alternatives(schedule, "NDLS", "LTT") == [("NZM", "BDTS", 1)]
    assert alternatives(schedule, "LTT", "NDLS") == []


def test_unknown_station_has_no_alternatives():
    assert pairs("XXXX", "YYYY") == set()


def test_group_codes_are_real_and_used_once():
    codes = [c for g in CITY_GROUPS for c in g]
    assert set(codes) <= {s["code"] for s in STATIONS}
    assert len(codes) == len(set(codes))
