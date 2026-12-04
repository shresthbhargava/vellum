import base64
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.conftest import auth

IDEA = {"text_input": "A dog walking app for busy professionals"}


def generate(client, headers, body=IDEA):
    response = client.post("/api/stream", json=body, headers=headers)
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return events[-1]


@pytest.mark.parametrize("headers", [
    {},
    auth(key=Ed25519PrivateKey.generate()),
    auth(expires_in=-120),
    auth(aud="https://somewhere-else.invalid"),
    auth(iss="https://somewhere-else.invalid"),
    auth(role="anonymous"),
    {"Authorization": "Bearer " + jwt.encode({"sub": "alice", "exp": 9999999999}, "x" * 32, algorithm="HS256")},
    {"Authorization": "Bearer not-a-token"},
])
def test_bad_tokens_are_rejected(client, headers):
    assert client.get("/api/sessions", headers=headers).status_code == 401


@pytest.mark.parametrize("path", [
    "/api/stream", "/api/generate", "/api/validation/validate", "/api/extraction",
    "/api/brd/draft", "/api/brd/critic", "/api/multimodal-extraction", "/api/generate-names",
])
def test_llm_endpoints_require_login(client, path):
    assert client.post(path, json={}).status_code == 401


def test_slow_server_clock_does_not_reject_new_tokens(client):
    headers = auth(iat=int(time.time()) + 300)
    assert client.get("/api/sessions", headers=headers).status_code == 200


def test_report_is_complete_and_private(client):
    done = generate(client, auth("alice"))
    assert done["type"] == "complete"
    sid = done["data"]["session_id"]

    report = client.get(f"/api/results/{sid}", headers=auth("alice")).json()
    assert [f["requirement"] for f in report["brd"]["functional_requirements"]] == ["GPS", "Booking"]
    assert report["brd"]["target_market"] == {"content": "owners"}
    assert report["critic"]["overall_score"] == 7
    assert report["competitive_intelligence"]["competitors"] == [{"name": "Rover"}]
    assert report["extraction"]["business_name"] == "PawGo"
    assert sid in [s["id"] for s in client.get("/api/sessions", headers=auth("alice")).json()]

    for path in (f"/api/results/{sid}", f"/api/sessions/{sid}/agents",
                 f"/api/sessions/{sid}", f"/api/export/pdf/{sid}"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=auth("mallory")).status_code == 404


def test_pdf_export_handles_markup_characters(client):
    sid = generate(client, auth())["data"]["session_id"]
    response = client.get(f"/api/export/pdf/{sid}", headers=auth())
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_pdf_upload_is_read_as_text(client):
    from io import BytesIO
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(72, 720, "A marketplace connecting dog walkers with owners")
    page.save()
    body = {"input_type": "pdf", "file_content": base64.b64encode(buffer.getvalue()).decode()}
    assert generate(client, auth(), body)["type"] == "complete"


def test_unreadable_upload_stops_the_run(client):
    body = {"startup_name": "PawGo", "input_type": "pdf",
            "file_content": base64.b64encode(b"plain bytes").decode()}
    last = generate(client, auth(), body)
    assert last["type"] == "error"
    assert "Unsupported file type" in last["message"]


def test_blocking_generate_and_other_agents(client):
    assert client.post("/api/generate", json=IDEA, headers=auth()).json()["status"] == "success"
    draft = client.post("/api/brd/draft", json={"extracted_data": {}}, headers=auth())
    assert draft.status_code == 200
    multimodal = client.post("/api/multimodal-extraction", json={"text": "A dog app"}, headers=auth())
    assert multimodal.status_code == 200
    names = client.post("/api/generate-names", json={"startup_name": "PawGo"}, headers=auth())
    assert names.json() == {"names": ["Walkly", "Tailo"]}


def test_rate_limit_is_per_user(client):
    body = {"startup_name": "PawGo"}
    codes = [client.post("/api/generate-names", json=body, headers=auth("bob")).status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    assert client.post("/api/generate-names", json=body, headers=auth("carol")).status_code == 200
