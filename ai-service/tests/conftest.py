"""Test setup: temporary SQLite database, test signing secret, and a fake LLM."""

import json
import os
import tempfile
import time

_db_path = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ["SUPABASE_JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["SUPABASE_URL"] = ""
os.environ["GROQ_API_KEY"] = "test-key"
os.environ["RATE_LIMIT_PER_MINUTE"] = "10"

import jwt
import pytest
from fastapi.testclient import TestClient

from app import rate_limit
from app.main import app
from app.routers import names
from app.services import (
    brd_agent, competitive_agent, critic_agent, extraction_agent, validation_agent,
)

SECRET = os.environ["SUPABASE_JWT_SECRET"]


def fake_llm(messages, **kwargs):
    prompt = messages[0]["content"]
    if "precise business analyst" in prompt:
        return json.dumps({"business_name": "PawGo", "problem_statement": "p", "target_users": ["u"],
                           "proposed_solution": "s", "key_features": ["f"], "domain": "Pet Care",
                           "confidence": 0.8})
    if "comprehensive\nBusiness Requirements" in prompt:
        return json.dumps({"executive_summary": "Walks <dogs> & more", "target_users_summary": "owners",
                           "proposed_solution": "app", "feature_list": ["GPS", "Booking"],
                           "problem_statement": {"current_situation": "busy"}})
    if "reviewing a Business" in prompt:
        return json.dumps({"overall_score": 7, "overall_verdict": "strong", "sections": {}})
    if "idea validator" in prompt:
        return json.dumps({"idea_summary": "i", "dimensions": [], "overall_score": 6,
                           "verdict": "promising_with_gaps", "recommendation": "r"})
    if "brand names" in prompt:
        return json.dumps({"names": ["Walkly", "Walkly", "Tailo"]})
    return json.dumps({"competitors": [{"name": "Rover"}], "market_gaps": [], "market_maturity": "growing"})


@pytest.fixture(autouse=True)
def fake_agents(monkeypatch):
    for module in (extraction_agent, brd_agent, critic_agent, validation_agent, competitive_agent, names):
        monkeypatch.setattr(module, "call_llm", fake_llm)
    rate_limit._hits.clear()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def auth(user_id="alice", secret=SECRET, expires_in=3600, audience="authenticated"):
    token = jwt.encode(
        {"sub": user_id, "aud": audience, "exp": int(time.time()) + expires_in},
        secret, algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}
