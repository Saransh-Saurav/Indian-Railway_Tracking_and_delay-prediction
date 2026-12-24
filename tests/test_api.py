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
