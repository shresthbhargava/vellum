from types import SimpleNamespace

from groq import GroqError

from app.config import settings
from app.services import groq_client


def test_falls_back_to_the_other_model(monkeypatch):
    tried = []

    def create(model, **kwargs):
        tried.append(model)
        if len(tried) == 1:
            raise GroqError("model has been decommissioned")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(groq_client, "get_client", lambda: fake)

    assert groq_client.call_llm([], use_primary=False) == "ok"
    assert tried == [settings.groq_fallback_model, settings.groq_primary_model]
