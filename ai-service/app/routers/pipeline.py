"""
Vellum Pipeline - SSE streaming and blocking generation endpoints.

Both endpoints run the same pipeline. The response shape is always built from the
stored database row, so a report looks identical when it is reopened later.
"""

import asyncio
import json
import time
import uuid
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.models.db_models import BRDSession
from app.auth import get_current_user
from app.rate_limit import rate_limited_user
from app.services import brd_agent, competitive_agent, critic_agent, extraction_agent
from app.services import multimodal_parser, validation_agent
from app.services.groq_client import usage_log
from app.utils.display import real_name, story_view, utc_iso
from app.utils.logging_config import get_logger
from app.utils.prompting import remove_passages

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["pipeline"])

# Base64 is about 4/3 the size of the file it encodes.
MAX_FILE_B64_CHARS = settings.max_file_size_bytes * 4 // 3 + 200


class GenerateRequest(BaseModel):
    startup_name: str = Field(default="", max_length=120)
    text_input: str = Field(default="", max_length=10_000)
    input_type: str = "text"
    filename: Optional[str] = None
    file_content: Optional[str] = Field(default=None, max_length=MAX_FILE_B64_CHARS)


def sse_event(data: dict) -> str:
    return f"data: {json.dumps(data, default=str)}\n\n"


def status_event(step: int, agent: str, message: str) -> dict:
    return {"type": "status", "step": step, "agent": agent, "message": message}


# ── Vellum Score ────────────────────────────────────────────────

def calculate_vellum_score(extracted: dict, brd: dict, review: dict, validation: dict | None) -> float:
    scores = []
    weights = []

    # 1. Extraction confidence (0–1 → 0–100)
    ext_conf = extracted.get("confidence", 0)
    if isinstance(ext_conf, (int, float)) and ext_conf > 0:
        scores.append(ext_conf * 100)
        weights.append(0.15)
    else:
        scores.append(50)
        weights.append(0.05)

    # 2. Per-section critic scores (actually varies between BRDs)
    sections = review.get("sections", {})
    if sections:
        section_scores = []
        for sec_name, sec_data in sections.items():
            if isinstance(sec_data, dict) and "score" in sec_data:
                section_scores.append(sec_data["score"])
        if section_scores:
            avg_section = sum(section_scores) / len(section_scores)
            scores.append((avg_section / 10) * 100)
            weights.append(0.35)
        else:
            scores.append(50)
            weights.append(0.10)
    else:
        scores.append(50)
        weights.append(0.10)

    # 3. Overall critic score (1–10 → 0–100)
    critic_score = review.get("overall_score", 0)
    if isinstance(critic_score, (int, float)) and critic_score > 0:
        scores.append((critic_score / 10) * 100)
        weights.append(0.30)
    else:
        scores.append(50)
        weights.append(0.10)

    # 4. Validation score
    if validation:
        val_score = validation.get("overall_score", 0)
        if isinstance(val_score, (int, float)) and val_score > 0:
            normalized = (val_score / 10) * 100 if val_score <= 10 else val_score * 100
            scores.append(min(normalized, 100))
            weights.append(0.20)
        else:
            scores.append(50)
            weights.append(0.05)
    else:
        weights.append(0)

    # 5. Content depth — penalize shallow BRDs
    total_chars = 0
    for key in ["executive_summary", "proposed_solution", "problem_statement"]:
        val = brd.get(key, "")
        if isinstance(val, str):
            total_chars += len(val)
        elif isinstance(val, dict):
            total_chars += len(str(val))
    feature_count = len(brd.get("feature_list", []))
    depth_score = min((total_chars / 3000) * 100, 100)  # 3000+ chars = max
    feature_bonus = min(feature_count * 5, 15)  # up to 15 bonus points for features
    depth_final = min(depth_score + feature_bonus, 100)
    scores.append(depth_final)
    weights.append(0.20)

    total_weight = sum(weights)
    if total_weight == 0:
        return 0.0
    weighted = sum(s * w for s, w in zip(scores, weights))
    return round(weighted / total_weight, 1)

# ── Response shape ─────────────────────────────────────────────────

def build_brd_view(brd: dict, extracted: dict) -> dict:
    """Map the stored BRD draft to the section names the frontend renders."""
    return {
        "executive_summary": brd.get("executive_summary", ""),
        "problem_statement": brd.get("problem_statement", {}),
        "objectives": brd.get("objectives", []),
        "scope": brd.get("scope", {}),
        "stakeholders": brd.get("stakeholders", []),
        "target_market": {"content": brd.get("target_users_summary", "")},
        "solution_overview": {"content": brd.get("proposed_solution", "")},
        "functional_requirements": [
            {"id": f"FR-{i+1}", "requirement": f, "priority": "High" if i == 0 else "Medium"}
            for i, f in enumerate(brd.get("feature_list", []))
        ],
        "non_functional_requirements": brd.get("non_functional_requirements", []),
        "user_stories": [story_view(s) for s in brd.get("user_stories") or [] if isinstance(s, dict)],
        "technical_architecture": brd.get("technical_architecture", {}),
        "success_metrics": brd.get("success_metrics", []),
        "overall_confidence": extracted.get("confidence", 0),
        "competitors": brd.get("competitors", []),
        "swot": brd.get("swot", {}),
        "risks": brd.get("risks", []),
        "timeline": brd.get("timeline", []),
    }


def build_session_response(row: BRDSession) -> dict:
    extracted = row.extracted_data or {}
    return {
        "session_id": row.id,
        "status": "success",
        "created_at": utc_iso(row.created_at),
        "startup_name": real_name(row.startup_name),
        "vellum_score": row.vellum_score,
        "traces": row.traces or [],
        "brd": build_brd_view(row.brd_data or {}, extracted),
        "competitive_intelligence": row.competitive_intelligence or None,
        "critic": row.quality_review or {},
        "validation": row.validation_data or None,
        "extraction": extracted,
        "processing_time_ms": row.processing_time_ms,
        "gcs_uri": None,
        "error": None,
    }


def get_owned_session(db: Session, session_id: str, user_id: str) -> BRDSession:
    """Load a session only if it belongs to the caller."""
    row = db.query(BRDSession).filter(
        BRDSession.id == session_id, BRDSession.user_id == user_id
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    return row


def save_session(session_id: str, user_id: str, data: dict) -> None:
    """Persist a finished run. Errors propagate so the user is not sent to a missing report."""
    with SessionLocal() as db:
        db.add(BRDSession(id=session_id, user_id=user_id, **data))
        db.commit()
    logger.info("Session saved to DB: %s", session_id)


def use_researched_competitors(brd: dict, competitive: dict | None) -> None:
    """
    The document step names competitors from memory. When cited research exists,
    use that instead, so the report and its exports never disagree.
    """
    if not competitive or competitive.get("research") != "web":
        return
    brd["competitors"] = [
        {
            "name": c.get("name", ""),
            "advantages": "; ".join(c.get("strengths") or []),
            "disadvantages": "; ".join(c.get("weaknesses") or []),
            "risk_level": str(c.get("threat_level", "medium")).capitalize(),
        }
        for c in competitive["competitors"]
    ]


async def metered(metrics: dict, step: str, function, *args, **kwargs):
    """Run a blocking agent in a thread and add its time and token use to metrics[step]."""
    calls: list = []
    token = usage_log.set(calls)
    started = time.perf_counter()
    try:
        return await asyncio.to_thread(function, *args, **kwargs)
    finally:
        usage_log.reset(token)
        entry = metrics.setdefault(step, {"duration_ms": 0, "tokens_used": 0, "models": []})
        entry["duration_ms"] += round((time.perf_counter() - started) * 1000)
        entry["tokens_used"] += sum(c["tokens"] for c in calls)
        entry["models"] = list(dict.fromkeys(entry["models"] + [c["model"] for c in calls]))


# ── Pipeline ───────────────────────────────────────────────────────

async def run_pipeline(req: GenerateRequest, user_id: str) -> AsyncGenerator[dict, None]:
    """Run every agent, yielding progress events and finally a completion event."""
    start = time.time()
    session_id = str(uuid.uuid4())
    metrics: dict = {}
    logger.info("Pipeline start | session=%s | type=%s", session_id, req.input_type)

    yield status_event(0, "system", "Warming up agent pipeline...")

    raw_idea = req.text_input.strip()
    if req.file_content:
        # A failed upload stops the run: continuing would invent a report from the name alone.
        file_text = await metered(metrics, "InputAgent", multimodal_parser.extract_text_from_file, req.file_content)
        raw_idea = f"{raw_idea}\n\n{file_text}".strip()
    if len(raw_idea) < 10:
        raise ValueError("Describe the idea in at least 10 characters or upload a document.")
    if req.startup_name:
        raw_idea = f"{req.startup_name}. {raw_idea}"

    yield status_event(1, "InputAgent", f"Validated {len(raw_idea)} characters of {req.input_type} input")

    yield status_event(2, "ExtractionAgent", "Extracting business data, domain, and key entities...")
    extracted = await metered(metrics, "ExtractionAgent", extraction_agent.extract_business_data, raw_idea)
    if extracted.ignored_instructions:
        # Later steps read the text too, so they get it without the flagged instructions.
        raw_idea = remove_passages(raw_idea, extracted.ignored_instructions)
    extracted_dict = extracted.model_dump(exclude={"ignored_instructions"})
    startup_name = req.startup_name or real_name(extracted.business_name)
    idea_label = startup_name or "the idea"
    yield status_event(2, "ExtractionAgent", f"Extracted data for {idea_label} in {extracted.domain} domain")

    yield status_event(3, "EnrichmentAgent", "Validating the idea...")
    validation = None
    try:
        validation = await metered(
            metrics, "EnrichmentAgent", validation_agent.validate_idea, idea=raw_idea, industry=extracted.domain
        )
    except Exception as e:
        logger.warning("Validation skipped: %s", e)

    yield status_event(3, "EnrichmentAgent", "Analyzing competitive landscape...")
    competitive = None
    try:
        competitive = await metered(
            metrics, "EnrichmentAgent", competitive_agent.analyze_competition, startup_name, extracted.domain, raw_idea,
            extracted.search_phrase
        )
    except Exception as e:
        logger.warning("Competitive agent failed: %s", e)

    yield status_event(4, "BRDAgent", "Generating Business Requirements Document...")
    brd = await metered(metrics, "BRDAgent", brd_agent.generate_brd_draft, extracted_dict, raw_idea)
    use_researched_competitors(brd, competitive)
    feature_count = len(brd.get("feature_list", []))
    story_count = len(brd.get("user_stories", []))
    yield status_event(4, "BRDAgent", f"Generated {feature_count} features and {story_count} user stories")

    yield status_event(5, "QualityAgent", "Running quality review and scoring...")
    try:
        review = await metered(metrics, "QualityAgent", critic_agent.review_brd, brd, extracted_dict)
    except Exception as e:
        logger.warning("Critic failed: %s", e)
        review = {"overall_score": 0, "overall_verdict": "unavailable", "sections": {}}
    yield status_event(5, "QualityAgent", f"Quality score: {review.get('overall_score', 'N/A')}/10")

    competitor_count = len((competitive or {}).get("competitors", []))
    summaries = [
        ("InputAgent", f"Validated {len(raw_idea)} characters of {req.input_type} input."),
        ("ExtractionAgent", f"Extracted data for {idea_label} in {extracted.domain} domain. Confidence: {extracted.confidence}."),
        ("EnrichmentAgent", f"Analyzed {competitor_count} competitors. Market maturity: {(competitive or {}).get('market_maturity', 'N/A')}."),
        ("BRDAgent", f"Generated BRD with {feature_count} features and {story_count} user stories."),
        ("QualityAgent", f"Quality score: {review.get('overall_score', 'N/A')}/10 - {review.get('overall_verdict', 'N/A')}."),
    ]
    traces = [
        {"step": str(i), "agent": agent, "output_summary": summary, **metrics.get(agent, {})}
        for i, (agent, summary) in enumerate(summaries, start=1)
    ]

    vellum_score = calculate_vellum_score(extracted_dict, brd, review, validation)
    elapsed = round((time.time() - start) * 1000, 1)

    await asyncio.to_thread(save_session, session_id, user_id, {
        "startup_name": startup_name,
        "domain": extracted.domain,
        "raw_input": req.text_input,
        "extracted_data": extracted_dict,
        "brd_data": brd,
        "validation_data": validation,
        "quality_review": review,
        "competitive_intelligence": competitive,
        "traces": traces,
        "vellum_score": vellum_score,
        "processing_time_ms": elapsed,
    })

    logger.info("Pipeline complete | session=%s | %.0fms | score=%.1f", session_id, elapsed, vellum_score)
    yield {
        "type": "complete",
        "step": 5,
        "agent": "QualityAgent",
        "message": "BRD generation complete!",
        "data": {"session_id": session_id, "processing_time_ms": elapsed, "vellum_score": vellum_score},
    }


def public_error(error: Exception) -> str:
    """Input problems are shown to the user; internal details only go to the log."""
    if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError):
        message = str(error)
        if not message.startswith(("LLM", "Critic")) and "validation error" not in message:
            return message
    return "Generation failed. Please try again in a moment."


# ── Endpoints ──────────────────────────────────────────────────────

@router.post("/stream")
async def stream_generate(req: GenerateRequest, user_id: str = Depends(rate_limited_user)):
    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            async for event in run_pipeline(req, user_id):
                yield sse_event(event)
        except Exception as e:
            logger.error("Pipeline failed: %s", e)
            yield sse_event({"type": "error", "step": 0, "agent": "system", "message": public_error(e)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.post("/generate")
async def generate(req: GenerateRequest, user_id: str = Depends(rate_limited_user)):
    """Same pipeline without streaming."""
    try:
        async for event in run_pipeline(req, user_id):
            if event["type"] == "complete":
                return {"session_id": event["data"]["session_id"], "status": "success"}
    except ValueError as e:
        logger.error("Pipeline failed: %s", e)
        raise HTTPException(status_code=422, detail=public_error(e))
    except Exception as e:
        logger.error("Pipeline failed: %s", e)
        raise HTTPException(status_code=500, detail=public_error(e))


@router.get("/sessions/{session_id}/agents")
@router.get("/results/{session_id}")
def get_results(
    session_id: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    return build_session_response(get_owned_session(db, session_id, user_id))
