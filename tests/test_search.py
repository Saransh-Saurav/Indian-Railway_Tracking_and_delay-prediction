import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import app
from search import STATIONS, TRAINS


@pytest.mark.parametrize("url, code", [
    ("/api/stations?q=CNB", "CNB"),
    ("/api/stations?q=kanpur", "CNB"),
    ("/api/stations?q=delhi", "NDLS"),
    ("/api/stations?q=bengaluru", "SBC"),
    ("/api/stations?q=mughal sarai", "DDU"),
    ("/api/stations?q=BCT", "MMCT"),
    ("/api/stations?q=bhuj", "BHUJ"),
    ("/api/stations?q=दरभंगा", "DBG"),
    ("/api/trains?q=12301", "12301"),
    ("/api/trains?q=howrah rajdhani", "12301"),
])
def test_best_match(url, code):
    assert app.test_client().get(url).json[0]["code"] == code


def test_station_has_a_hindi_name():
    assert app.test_client().get("/api/stations?q=NDLS").json[0]["hindi"] == "नई दिल्ली"


def test_shortened_train_name_is_suggested():
    # "S KRANTI" is short for two different trains, so only check that ours is offered
    assert "12565" in [t["code"] for t in app.test_client().get("/api/trains?q=bihar sampark").json]


def test_data_is_complete_and_unique():
    for items, minimum in ((STATIONS, 8900), (TRAINS, 8600)):
        assert len({i["code"] for i in items}) == len(items) > minimum


@pytest.mark.parametrize("q", ["", "   ", "%%%", "zzzzzz"])
def test_no_match_is_an_empty_list(q):
    assert app.test_client().get("/api/stations", query_string={"q": q}).json == []
