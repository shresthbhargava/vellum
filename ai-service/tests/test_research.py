"""Competitor research must only cite what the search actually returned."""

import json

from app.routers.pipeline import use_researched_competitors
from app.services import competitive_agent, web_search

SOURCES = [{"title": "Best dog walkers", "url": "https://example.com/a", "content": "PetBacker and Rover operate here."}]


def competitor(name, ids):
    return {"name": name, "strengths": ["s1", "s2"], "weaknesses": ["w"], "threat_level": "high", "source_ids": ids}


def run(monkeypatch, sources, *replies):
    queue = [json.dumps(r) for r in replies]
    monkeypatch.setattr(web_search, "search", lambda query, **kw: sources)
    monkeypatch.setattr(competitive_agent, "call_llm", lambda messages, **kw: queue.pop(0))
    return competitive_agent.analyze_competition("PawGo", "Pet Care", "idea", "dog walking Mumbai")


def test_only_competitors_found_in_a_cited_source_survive(monkeypatch):
    result = run(monkeypatch, SOURCES, {"competitors": [
        competitor("Rover", [1]), competitor("InventedCo", [1]), competitor("PetBacker", [7]), competitor("Wag", [])]})
    assert result["research"] == "web"
    assert [c["name"] for c in result["competitors"]] == ["Rover"]
    assert result["competitors"][0]["sources"] == [{"title": "Best dog walkers", "url": "https://example.com/a"}]


def test_falls_back_and_says_so_when_nothing_is_supported(monkeypatch):
    result = run(monkeypatch, SOURCES, {"competitors": [competitor("InventedCo", [1])]},
                 {"competitors": [{"name": "Rover", "sources": [{"url": "https://made-up.invalid"}]}]})
    assert result["research"] == "model_knowledge" and "sources" not in result["competitors"][0]


def test_no_search_results_means_model_knowledge(monkeypatch):
    assert run(monkeypatch, [], {"competitors": []})["research"] == "model_knowledge"


def test_search_is_off_without_a_key():
    assert web_search.search("anything") == []


def test_the_document_uses_the_cited_competitors():
    brd = {"competitors": [{"name": "FromMemory"}]}
    use_researched_competitors(brd, {"research": "web", "competitors": [competitor("Rover", [1])]})
    assert brd["competitors"] == [{"name": "Rover", "advantages": "s1; s2", "disadvantages": "w", "risk_level": "High"}]
    use_researched_competitors(brd, {"research": "model_knowledge", "competitors": []})
    assert brd["competitors"][0]["name"] == "Rover"
