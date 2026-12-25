import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import app as web


@pytest.fixture
def api(monkeypatch):
    """Replace the real API, so tests are free and work offline. Records every request."""
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        reply = requests.Response()
        reply.status_code = api.status
        reply._content = b'{"data": {"trains": []}}'
        return reply

    api.calls, api.status = calls, 200
    monkeypatch.setattr(web, "RAILAPI_KEY", "test")
    monkeypatch.setattr(web.requests, "get", fake_get)
    web.trains_on.cache.clear()
    web.live_train.cache.clear()
    return api


def get(url):
    return web.app.test_client().get(url)


def test_same_search_uses_one_request(api):
    for _ in range(3):
        assert get("/trains_between?from=ndls&to=HWH&date=2099-01-01").status_code == 200
    get("/trains_between?from=NDLS&to=HWH&date=2099-01-02")
    assert [u[-10:] for u in api.calls] == ["2099-01-01", "2099-01-02"]


@pytest.mark.parametrize("query", [
    "from=NDLS&to=HWH&date=2020-01-01", "from=NDLS&to=HWH&date=2099-02-30",
    "from=NDLS&to=", "from=../x&to=HWH",
])
def test_bad_input_never_reaches_the_api(api, query):
    assert get(f"/trains_between?{query}").status_code == 400
    assert api.calls == []


def test_api_errors_are_clear_and_not_cached(api):
    api.status = 429
    assert "limit" in get("/live_status?train=12301").json["error"]
    api.status = 200
    assert get("/live_status?train=12301").status_code == 200


def test_a_finished_run_is_remembered_longer_than_a_running_one():
    assert web.keep_until(None, {"data": {"status": "completed"}}, 0) == 86400
    assert web.keep_until(None, {"data": {"status": "running"}}, 0) == 60


def test_past_runs_can_be_opened_for_30_days(api):
    day = lambda back: (web.today_ist() - web.timedelta(days=back)).isoformat()
    assert get(f"/live_status?train=12565&date={day(2)}").status_code == 200
    assert api.calls[-1].endswith(f"/trains/12565/live?date={day(2)}")
    for bad in (day(31), day(-1), "yesterday"):
        assert get(f"/live_status?train=12565&date={bad}").status_code == 400
    assert len(api.calls) == 1


TOMORROW = (web.today_ist() + web.timedelta(days=1)).isoformat()


def test_forecast_is_sensible_and_free(api):
    result = get(f"/predict_delay?train=12301&station=CNB&date={TOMORROW}").json
    assert 0 <= result["predicted_delay"] < 30 < result["bad_day"]
    assert api.calls == []


def test_today_falls_back_to_history_when_train_is_not_running(api):
    api.status = 422
    assert get("/predict_delay?train=12301&station=CNB").json["mode"] == "forecast"


def test_live_delay_prefers_the_chosen_station():
    data = {"delayMinutes": 40, "route": [{"stationCode": "CNB", "delayArrival": 0}]}
    assert web.live_delay({"data": data}, "CNB")["predicted_delay"] == 0
    assert web.live_delay({"data": data}, "NDLS")["predicted_delay"] == 40


@pytest.mark.parametrize("query, status", [
    ("train=12301&station=MAS", 404), ("train=99999&station=CNB", 404), ("train=12301&station=CNB&date=2020-01-01", 400),
])
def test_forecast_errors(query, status):
    assert get(f"/predict_delay?{query}").status_code == status


def test_forecast_changes_with_the_date():
    days = [web.date(2027, 1, 4) + web.timedelta(days=30 * i + i) for i in range(12)]
    assert len({web.forecast("12566", "CNB", day)["predicted_delay"] for day in days}) > 1


@pytest.mark.parametrize("url", [
    "/api/stations/CNB/board?hours=3", "/api/stations/C-B/board",
    "/api/fares?train=12301&from=HWH", "/api/fares?train=../x&from=HWH&to=NDLS",
    "/api/seats?train=12301&from=HWH&to=NDLS&class=3A&date=2020-01-01", "/api/connections?from=HWH&to=",
])
def test_wrong_details_never_reach_the_services(api, url):
    assert get(url).status_code == 400
    assert api.calls == []


def test_seat_request_uses_the_date_style_of_the_service(monkeypatch):
    asked = {}
    monkeypatch.setattr("sources.irctc_get", lambda path, **details: asked.update(details, path=path) or {"availability": []})
    assert get("/api/seats?train=12301&from=hwh&to=NDLS&class=3a&date=2099-01-31").json == []
    assert asked == {"path": "/trains/12301/availability", "from": "HWH", "to": "NDLS", "class": "3A", "date": "31-01-2099"}


def test_an_incomplete_ai_answer_is_not_remembered(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    runs = []
    for text, times in (("This could not be checked.", 2), ("All fine.", 1)):
        def team(now, text=text):
            runs.append(text)
            yield {"text": text}
        with web.app.app_context():
            for _ in range(2):
                list(web.stream(team).response)
        assert runs.count(text) == times


def test_notices_are_shortened(monkeypatch):
    train = {"trainNumber": "1", "trainName": "A", "startDate": "2026-12-25", "primaryType": "CANCELLED",
             "exceptions": [{"message": "[Train is Cancelled]"}]}
    monkeypatch.setattr("sources.rail_get", lambda path: {"data": {"trains": [train]}})
    web.railway_notices.cache.clear()
    assert get("/api/notices").json == [{"train": "1", "name": "A", "day": "2026-12-25", "kind": "CANCELLED", "text": "Train is Cancelled"}]
    web.railway_notices.cache.clear()


def test_the_privacy_page_is_linked_from_the_home_page():
    browser = web.app.test_client()
    assert 'href="/privacy"' in browser.get("/").text
    assert "Delete account" in browser.get("/privacy").text
