import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp import Client


def ask(*calls):
    """Talk to the server the way an AI app does. Returns the tools and the answers."""
    async def talk():
        async with Client(mcp_server.server) as client:
            return (await client.list_tools()).tools, [await client.call_tool(name, details) for name, details in calls]
    return asyncio.run(talk())


def answer(reply):
    return json.loads(reply.content[0].text)


def test_every_tool_is_described_and_only_reads():
    tools, _ = ask()
    assert {t.name for t in tools} == {"find", "trains_between", "live_status", "station_board", "delay_forecast",
                                       "fares_and_seats", "official_notices", "why_late", "plan_trip"}
    assert all(t.description and t.annotations.read_only_hint for t in tools)


def test_find_and_forecast_use_the_same_data_as_the_website():
    _, (found, late) = ask(("find", {"name": "kanpur central"}), ("delay_forecast", {"train": "12566", "station": "cnb", "day": "2027-01-04"}))
    assert answer(found)["stations"][0]["code"] == "CNB"
    assert answer(late)["predicted_delay"] == mcp_server.forecast("12566", "CNB", mcp_server.date(2027, 1, 4))["predicted_delay"]


@pytest.mark.parametrize("name, details, words", [
    ("why_late", {"train": "12566", "station": "MAS"}, "does not stop"),
    ("why_late", {"train": "12566", "station": "NDLS", "day": "2020-01-01"}, "today and tomorrow"),
    ("delay_forecast", {"train": "1", "station": "CNB"}, "too few"),
    ("official_notices", {}, "a train number or a kind"),
    ("trains_between", {"start": "NDLS", "end": "CNB", "day": "soon"}, "date"),
])
def test_problems_are_explained(name, details, words):
    _, (reply,) = ask((name, details))
    assert reply.is_error and words in reply.content[0].text


def test_a_failing_service_is_explained_without_its_address(monkeypatch):
    def busy(*_):
        reply = mcp_server.requests.Response()
        reply.status_code = 429
        raise mcp_server.requests.HTTPError("https://secret.example", response=reply)
    monkeypatch.setattr(mcp_server.sources, "fares", busy)
    _, (reply,) = ask(("fares_and_seats", {"train": "12566", "start": "NDLS", "end": "CNB"}))
    assert "Try again in a minute" in reply.content[0].text and "secret" not in reply.content[0].text


def test_an_ai_team_gives_its_answer_and_its_steps(monkeypatch):
    monkeypatch.setattr(mcp_server, "plan", lambda *details: iter([{"agent": "route", "text": "Found 3."}, {"agent": "plan", "reason": "Best."}]))
    _, (reply,) = ask(("plan_trip", {"start": "ndls", "end": "PNBE"}))
    assert answer(reply) == {"answer": {"agent": "plan", "reason": "Best."}, "how": ["route: Found 3."]}
