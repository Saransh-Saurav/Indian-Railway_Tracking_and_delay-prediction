import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import app as web
import detective
from rakes import RAKES, late_start

DAY, MORNING = date(2026, 12, 25), datetime(2026, 12, 25, 6, 0)


@pytest.fixture
def team(monkeypatch):
    """Replace the live services and the AI. `team` holds what each of them will answer."""
    answers = {
        "incoming_delay": 0, "chosen": ["coaches"],
        "theory": {"theory": "Late coaches.", "delay_minutes": 100},
        "doubt": {"objection": "It fits.", "convinced": True, "check_also": "nothing"},
        "verdict": {"cause": "late coaches", "delay_minutes": 100, "confidence": "high", "explanation": "", "advice": ""},
    }

    def live(train, day):
        own = train == "12566"
        return {"locationStatus": "yet to start" if own else "departed from", "currentLocation": "X",
                "currentDelayMin": None, "stops": [{"delayMin": answers["incoming_delay"]}]}

    def ask(role, text, answer=None, tools=None):
        return answers["chosen"] if tools else answers[{"theory": "theory", "objection": "doubt", "cause": "verdict"}[answer["required"][0]]]

    monkeypatch.setattr(detective, "live", live)
    monkeypatch.setattr(detective, "ask", ask)
    return answers


def solve():
    return list(detective.solve("12566", "NDLS", DAY, MORNING))


def test_spare_time_absorbs_a_small_delay():
    assert late_start(60, 120) == 0
    assert late_start(300, 120) == 300 - 120 + 45
    assert late_start(0, 30) == 0  # a short planned gap is not a delay


def test_the_known_coach_link():
    assert RAKES["12566"][0] == "12565"


def test_late_coaches_reach_the_verdict(team):
    team["incoming_delay"] = 515  # the plan leaves 460 minutes, and 45 are needed: 100 late
    steps = solve()
    assert [s["agent"] for s in steps] == ["train", "chief", "coaches", "chief", "skeptic", "verdict"]
    assert (steps[-1]["delay_minutes"], steps[-1]["planned"], steps[-1]["expected"]) == (100, "12:45", "14:25")


def test_the_ai_cannot_invent_a_delay(team):
    team["verdict"]["delay_minutes"] = 900  # every clue says on time
    assert solve()[-1]["delay_minutes"] == 0


def test_clues_that_disagree_lower_the_confidence(team):
    team["incoming_delay"], team["chosen"] = 515, ["coaches", "history"]
    assert solve()[-1]["confidence"] == "medium"


def test_the_skeptic_can_ask_for_one_more_check(team):
    team["doubt"]["check_also"] = "history"
    assert "history" in [s["agent"] for s in solve()]


def test_the_coaches_are_always_checked_when_the_link_is_known(team):
    team["chosen"] = ["history"]
    assert "coaches" in [s["agent"] for s in solve()]


def test_a_broken_source_does_not_stop_the_case(team, monkeypatch):
    def broken(case):
        raise detective.requests.ConnectionError
    monkeypatch.setitem(detective.INVESTIGATORS, "coaches", (broken, ""))
    assert solve()[-1]["agent"] == "verdict"


def test_a_running_train_shows_where_it_lost_time(monkeypatch):
    stops = [{"stationName": name, "status": "passed", "delayMin": late} for name, late in (("A", 5), ("B", 10), ("C", 80))]
    monkeypatch.setattr(detective, "live", lambda *_: {"locationStatus": "departed from", "currentLocation": "C", "currentDelayMin": 80, "stops": stops})
    text, _ = detective.check_train(detective.Case("12566", "CNB", DAY))
    assert text.endswith("It left A 5 min late. It lost the most time, 70 min, between B and C.")


def test_bad_cases_never_reach_the_ai(team):
    get = web.app.test_client().get
    assert get("/api/detective?train=12566&station=MAS").status_code == 404
    assert get("/api/detective?train=12566&station=NDLS&date=2099-01-01").status_code == 400


def test_chart_reply_in_both_forms(monkeypatch):
    berth = {"coach": "A1", "class": "2A", "berthNo": 24, "berthType": "Lower", "from": "DBG", "to": "GKP", "cabin": "4"}
    ready = {"chartStatus": {"isChartPrepared": True, "currentChartTime": "2026-12-25 08:00:13"}, "vacantBerths": [berth]}
    early = {"isChartPrepared": False, "message": "Not yet.", "vacantBerths": []}
    today = web.today_ist().isoformat()
    for reply, prepared in ((ready, True), (early, False)):
        monkeypatch.setattr("sources.irctc_get", lambda *a, reply=reply, **k: reply)
        chart = json.loads(web.app.test_client().get(f"/api/chart?train=12565&station=DBG&date={today}").data)
        assert chart["prepared"] is prepared and len(chart["berths"]) == prepared
