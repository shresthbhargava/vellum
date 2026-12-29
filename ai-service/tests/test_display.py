"""How stored reports are worded for people: names, times, user stories and chat answers."""

from datetime import datetime

import pytest

from app.routers import chat
from app.services import extraction_agent
from app.utils.display import real_name, story_view, utc_iso
from tests.conftest import auth
from tests.test_hardening import extraction_reply


@pytest.mark.parametrize("stored, shown", [
    ("PawGo", "PawGo"), (" PawGo ", "PawGo"), ("Not specified", ""), ("not specified.", ""), ("", ""), (None, ""),
])
def test_a_placeholder_is_not_a_name(stored, shown):
    assert real_name(stored) == shown


def test_an_unnamed_idea_has_no_name_anywhere(client, monkeypatch):
    monkeypatch.setattr(extraction_agent, "call_llm", lambda messages, **kwargs: extraction_reply(["Booking"]))
    created = client.post("/api/generate", json={"text_input": "A bike repair app for offices"}, headers=auth("nameless"))
    session_id = created.json()["session_id"]
    report = client.get(f"/api/results/{session_id}", headers=auth("nameless")).json()
    assert report["startup_name"] == ""
    assert not any("Not specified" in trace["output_summary"] for trace in report["traces"])
    listed = client.get("/api/sessions", headers=auth("nameless")).json()
    assert [row["startup_name"] for row in listed] == [""]
    pdf = client.get(f"/api/export/pdf/{session_id}", headers=auth("nameless"))
    assert pdf.status_code == 200 and 'filename="brd.pdf"' in pdf.headers["content-disposition"]


def test_times_say_they_are_utc(client):
    assert utc_iso(datetime(2026, 12, 20, 14, 25)) == "2026-12-20T14:25:00+00:00"
    assert utc_iso(None) is None
    client.post("/api/generate", json={"text_input": "A bike repair app for offices"}, headers=auth("clock"))
    listed = client.get("/api/sessions", headers=auth("clock")).json()
    assert listed[0]["created_at"].endswith("+00:00")


@pytest.mark.parametrize("stored, who, want", [
    (("office worker", "to subscribe to a weekly plan"), "an office worker", "to subscribe to a weekly plan"),
    (("subscriber", "Pause a delivery."), "a subscriber", "to pause a delivery"),
    (("a user", "a weekly summary"), "a user", "a weekly summary"),
    (("user", "to get SMS alerts"), "a user", "to get SMS alerts"),
])
def test_user_stories_read_as_sentences(stored, who, want):
    story = story_view({"id": "US-1", "as_a": stored[0], "i_want": stored[1], "so_that": "so that I save time."})
    assert (story["as_a"], story["i_want"], story["so_that"]) == (who, want, "I save time")
    assert story["id"] == "US-1"


def test_chat_answers_are_plain_text(client, monkeypatch):
    created = client.post("/api/generate", json={"text_input": "A bike repair app for offices"}, headers=auth())
    monkeypatch.setattr(chat, "call_llm", lambda messages, **kwargs: "It costs **Rs 120**.\n2 * 3 * 4 and **odd")
    answer = client.post(f"/api/reports/{created.json()['session_id']}/chat",
                         json={"question": "What does it cost?"}, headers=auth()).json()["answer"]
    assert answer == "It costs Rs 120.\n2 * 3 * 4 and **odd"
