import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import app as web
import trip

DAY, NOW = date(2026, 12, 27), datetime(2026, 12, 25, 9, 0)
SHORT = {"12394": "17:30", "12310": "17:10", "13292": "13:10"}  # three trains from Delhi to Patna


def found(number, leaves, minutes=780):
    return {"train": {"number": number, "name": number}, "from": {"code": "NDLS", "name": "Delhi", "departure": leaves, "day": 1},
            "to": {"code": "PNBE", "name": "Patna", "day": 2}, "duration": minutes}


@pytest.fixture
def team(monkeypatch):
    """Replace the outside services and the AI. `team` holds what each of them will answer."""
    answers = {
        "trains": [found(number, leaves) for number, leaves in SHORT.items()], "notices": [], "late": {}, "seats": {}, "asked": [], "options": [],
        "wish": {"summary": "", "arrive_by": "2026-12-28T10:00", "priority": "arrive on time", "travel_class": "any",
                 "max_fare": 0, "lower_berth": False, "avoid_changes": False},
        "critic": {"objection": "Fine.", "accept": True, "look_for": "nothing"}, "choose": lambda options: options[0],
    }

    def ask(role, text, form):
        kind = form["required"][0]
        if kind != "reason":
            return answers["wish" if kind == "summary" else "critic"]
        options = form["properties"]["choice"]["enum"]
        answers["options"].append(options)
        return {"choice": answers["choose"](options), "backup": options[-1], "reason": ""}

    def trains_on(start, end, day):
        answers["asked"].append(day)
        return {"data": {"trains": answers["trains"]}}

    def seats(train, start, end, travel_class, day):
        kind, status = answers["seats"].get(train, ("AVAILABLE", "AVAILABLE-0012"))
        return [{"date": day.isoformat(), "type": kind, "status": status}]

    monkeypatch.setattr(trip, "ask", ask)
    monkeypatch.setattr(trip, "trains_on", trains_on)
    monkeypatch.setattr(trip, "railway_notices", lambda: answers["notices"])
    monkeypatch.setattr(trip, "forecast", lambda train, station, day: dict(zip(("predicted_delay", "bad_day"), answers["late"].get(train, (10, 60)))))
    monkeypatch.setattr(trip, "fares", lambda *a: [{"class": "3A", "totalFare": 1400}, {"class": "SL", "totalFare": 500}])
    monkeypatch.setattr(trip, "seats", seats)
    monkeypatch.setattr(trip, "sleep", lambda seconds: answers.update(waited=seconds))
    return answers


def plan(words="exam at 10", skip=""):
    return list(trip.plan("NDLS", "PNBE", DAY, words, skip, NOW))


def test_the_team_works_in_order(team):
    steps = plan()
    assert [s["agent"] for s in steps] == ["route", "listener", "risk", "comfort", "planner", "critic", "plan"]
    assert steps[-1]["next"][0]["link"].startswith("https://www.irctc.co.in")


def test_a_late_train_cannot_be_chosen(team):
    team["late"] = {"12394": (200, 300)}  # planned 06:30, but the passenger must be there by 09:00
    plan()
    assert all("12394 on 27 Dec" not in options for options in team["options"])


def test_a_risky_day_makes_the_team_look_a_day_earlier(team):
    team["late"] = dict.fromkeys(SHORT, (100, 500))
    plan()
    assert team["asked"] == ["2026-12-27", "2026-12-26"]


def test_a_risky_trip_comes_first_only_with_a_better_seat(team):
    team["late"] = {"12394": (100, 400), "12310": (100, 500)}  # only 13292 is safe
    plan()
    assert team["options"][0] == ["13292 on 27 Dec"]
    team["seats"] = {"13292": ("WAITLIST", "GNWL9/WL9")}
    plan()
    assert len(team["options"][-1]) == 3


def test_cancelled_trains_are_left_out(team):
    team["notices"] = [{"train": "12394", "day": "2026-12-27", "kind": "CANCELLED", "text": "Cancelled"}]
    if (run := trip.timetabled({"train": "12394", "from": "NDLS", "leave": datetime(2026, 12, 27, 17, 30)})):
        team["notices"][0]["day"] = run.start_day.isoformat()
    plan()
    assert "12394 on 27 Dec" not in team["options"][0]


def test_the_train_to_skip_is_never_offered(team):
    plan(skip="12394")
    assert "12394" not in str(team["options"])


def test_a_replacement_leaves_near_the_old_time(team):
    team["wish"]["arrive_by"] = ""
    team["trains"] = [found("12394", "12:45"), found("12310", "20:00", 300), found("13292", "13:30"), found("12310", "13:00"), found("12310", "06:00", 200)]
    plan(skip="12566")  # leaves Delhi at 12:45
    assert team["options"][0] == ["12394 on 27 Dec", "12310 on 27 Dec", "13292 on 27 Dec"]


def test_the_budget_picks_a_cheaper_class_or_rules_the_trip_out(team):
    team["wish"]["max_fare"] = 600
    assert "SL: ₹500, AVAILABLE" in plan()[-1]["choice"]["cost"]
    team["wish"]["max_fare"] = 100
    assert any("over your limit" in p for p in plan()[-1]["choice"]["problems"])  # nothing fits, and the page says so


def test_a_named_class_is_never_swapped(team):
    team["wish"]["travel_class"] = "2A"  # the fare list has only 3A and SL
    assert plan()[-1]["choice"]["cost"] == "2A: fare not known, AVAILABLE-0012."


def refuse(status):
    reply = trip.requests.Response()
    reply.status_code = status
    raise trip.requests.HTTPError(response=reply)


def test_a_train_the_seat_service_rejects_cannot_be_chosen(team, monkeypatch):
    monkeypatch.setattr(trip, "fares", lambda train, *_: [{"class": "3A", "totalFare": 1400}] if train == "12394" else refuse(400))
    plan()
    assert team["options"][0] == ["12394 on 27 Dec"]


def test_a_busy_seat_service_rules_nothing_out(team, monkeypatch):
    monkeypatch.setattr(trip, "fares", lambda train, *_: refuse(429))
    assert "Try again in a minute" in plan()[-1]["choice"]["problems"][0]
    assert len(team["options"][0]) == 3


def test_the_code_decides_what_night_means(team):
    team["trains"] = [found("12394", "10:00")]
    assert "It arrives at night (23:00)" in plan()[-1]["choice"]["arrival"]
    team["trains"] = [found("12394", "17:38")]
    assert "night" not in plan()[-1]["choice"]["arrival"]  # 06:38


def test_the_waiting_list_is_explained(team):
    team["seats"] = dict.fromkeys(SHORT, ("WAITLIST", "GNWL84/WL 36"))
    result = plan()[-1]
    assert "(waitlist 36)" in result["choice"]["problems"][0]
    assert "Tatkal" in result["next"][1]["text"]


def test_the_critic_can_send_the_route_agent_out_again(team, monkeypatch):
    monkeypatch.setitem(trip.SEARCHES, "nearby stations", lambda *a: trip.direct(*a) and [])
    team["critic"] = {"objection": "Too tight.", "accept": False, "look_for": "nearby stations"}
    assert [s["agent"] for s in plan()][-3:] == ["critic", "route", "plan"]
    assert len(team["options"]) == 2  # the planner decided again


def test_without_direct_trains_it_tries_a_change(team, monkeypatch):
    monkeypatch.setitem(trip.SEARCHES, "nearby stations", lambda *a: [])
    legs = [{"train": {"number": n, "name": n}, "from": {"code": a, "name": a, "departure": at, "date": "2026-12-27"},
             "to": {"code": b, "name": b}, "durationMinutes": 300} for n, a, b, at in (("1", "NDLS", "CNB", "06:00"), ("2", "CNB", "PNBE", "13:00"))]
    monkeypatch.setattr(trip, "connections", lambda *a: [{"legs": legs, "transfers": [{"connectionProbability": 91}]}])
    team["trains"] = []
    choice = plan()[-1]["choice"]
    assert [leg["train"] for leg in choice["legs"]] == ["1", "2"]
    assert "Daytime wait at CNB from 11:00 to 13:00 (2 hours)" in choice["arrival"]
    legs[1]["from"].update(departure="01:00", date="2026-12-28")
    assert "night wait at CNB from 11:00 to 01:00 (14 hours)" in plan()[-1]["choice"]["problems"]


def test_no_words_need_no_listener(team, monkeypatch):
    team["wish"] = None  # asking the Listener would now fail
    assert plan("")[1]["text"].startswith("You named no special needs. No time limit.")


def test_wrong_details_never_reach_the_team(team):
    get = web.app.test_client().get
    assert get("/api/trip?from=NDLS&to=").status_code == 400
    assert get("/api/trip?from=NDLS&to=PNBE&date=2020-01-01").status_code == 400


def test_the_page_receives_every_step(team, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(web, "now_ist", lambda: NOW)
    monkeypatch.setattr(web, "today_ist", lambda: NOW.date())
    lines = web.app.test_client().get("/api/trip?from=NDLS&to=PNBE&date=2026-12-27&need=x").text.splitlines()
    assert json.loads(lines[-1])["agent"] == "plan"


def test_a_low_price_puts_costly_trains_last(team):
    fast = [found(number, "06:00", 200) for number in ("12310", "12309", "22436", "12304")]
    for train in fast:
        train["train"]["type"], train["distance"] = "Vande Bharat Express", 440
    team["trains"] = fast + team["trains"]
    team["wish"].update(arrive_by="", priority="nothing special", max_fare=500)
    plan()
    assert {option[:5] for option in team["options"][0]} == set(SHORT)
    team["wish"]["max_fare"] = 3000  # enough for any train, so the fast ones may come first
    plan()
    assert not {option[:5] for option in team["options"][1]} & {"12394", "13292"}


def test_a_full_train_names_the_next_day_with_seats(team, monkeypatch):
    monkeypatch.setattr(trip, "seats", lambda *a: [{"date": f"2026-12-{day}", "type": kind, "status": status} for day, kind, status in (
        (27, "WAITLIST", "GNWL9/WL9"), (28, "WAITLIST", "GNWL2/WL2"), (29, "AVAILABLE", "AVAILABLE-0012"))])
    last = plan()[-1]
    assert "waitlist 9, but seats are free on Tue 29 Dec" in last["choice"]["cost"]
    assert "has free seats on Tue 29 Dec (3A, ₹1400)" in last["next"][0]["text"]


def test_a_train_the_seat_service_rejects_is_replaced_once(team, monkeypatch):
    team["trains"] += [found("12562", "18:00"), found("12560", "18:10")]
    monkeypatch.setattr(trip, "fares", lambda train, *_: refuse(400) if train != "12560" else [{"class": "SL", "totalFare": 300}])
    steps = plan()
    assert [s["agent"] for s in steps].count("comfort") == 2
    assert team["options"][0] == ["12560 on 27 Dec"]


def test_a_busy_seat_service_is_asked_again_after_a_minute(team, monkeypatch):
    monkeypatch.setattr(trip, "fares", lambda *_: [{"class": "SL", "totalFare": 300}] if team.get("waited") else refuse(429))
    assert "SL: ₹300, AVAILABLE" in plan()[-1]["choice"]["cost"]
    assert team["waited"] == 61


def test_full_trains_make_the_team_look_at_nearby_stations(team):
    team["wish"]["arrive_by"] = ""
    team["seats"] = dict.fromkeys(SHORT, ("WAITLIST", "GNWL 84/WL 36"))
    steps = plan()
    assert any("nearby stations" in s.get("text", "") for s in steps)
    assert team["options"][0][0][:5] in SHORT and len(team["options"][0]) == 6


def test_nearby_trains_come_from_our_timetable_and_run_that_day():
    trips = trip.nearby("NDLS", "CNB", DAY)
    legs = {t.legs[0]["train"]: t.legs[0] for t in trips}
    assert (legs["20434"]["from"], legs["20434"]["to"]) == ("DLI", "GOY")
    assert all((leg["from"], leg["to"]) != ("NDLS", "CNB") and leg["leave"].date() == DAY < leg["arrive"].date() or leg["leave"] < leg["arrive"] for leg in legs.values())
    assert "15134" not in legs  # does not run on a Sunday


def test_the_backup_is_another_trip_and_no_day_earlier_without_a_limit(team, monkeypatch):
    team["wish"]["arrive_by"] = ""
    asked, ask = [], trip.ask
    monkeypatch.setattr(trip, "ask", lambda role, text, form: asked.append(form) or ({"choice": (o := form["properties"]["choice"]["enum"])[0], "backup": o[0], "reason": ""}
                                                                                     if form["required"][0] == "reason" else ask(role, text, form)))
    last = plan()[-1]
    assert last["backup"]["legs"][0]["train"] != last["choice"]["legs"][0]["train"]
    assert "a day earlier" not in str(asked)


def test_no_seat_answer_for_today_makes_the_team_check_tomorrow(team, monkeypatch):
    team["wish"]["arrive_by"] = ""
    good = trip.seats
    monkeypatch.setattr(trip, "seats", lambda *a: refuse(400) if a[-1] == NOW.date() else good(*a))
    steps = list(trip.plan("NDLS", "PNBE", NOW.date(), "cheap", "", NOW))
    assert [s["agent"] for s in steps].count("comfort") == 2  # today once, then tomorrow
    assert "₹1400, seats not known" in str(steps)  # the fare is still shown
    assert steps[-1]["choice"]["day"] == "2026-12-26" and steps[-1]["choice"]["seat"] == "free"


def test_the_page_knows_when_no_seat_is_confirmed(team, monkeypatch):
    team["seats"] = dict.fromkeys(SHORT, ("WAITLIST", "GNWL84/WL 36"))
    assert plan()[-1]["choice"]["seat"] == "waiting"
    monkeypatch.setattr(trip, "seats", lambda *a: refuse(400))
    assert plan()[-1]["choice"]["seat"] == "unknown"
