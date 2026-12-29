"""
Questions about one finished report. A report is small enough to give the model
whole, so this needs no vector search.
"""

import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.rate_limit import rate_limited_user
from app.routers.pipeline import get_owned_session
from app.services.groq_client import call_llm
from app.utils.display import real_name
from app.utils.logging_config import get_logger
from app.utils.prompting import user_data

logger = get_logger(__name__)
router = APIRouter(prefix="/api/reports", tags=["chat"])

# About 4,000 tokens, which leaves room for the answer within small rate limits.
MAX_CONTEXT_CHARS = 16_000
MAX_HISTORY = 6

CHAT_PROMPT = """Answer a question about the requirements report below.
Use only what the report says. If it does not cover the question, say so plainly
and do not guess. Answer in plain text, in at most 150 words.

REPORT:
{report}

EARLIER IN THIS CONVERSATION:
{history}

QUESTION:
{question}"""


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2_000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    history: list[Message] = Field(default_factory=list, max_length=20)


def report_context(row) -> tuple[str, bool]:
    """
    The report as compact JSON, shortest and most asked-about parts first, so a
    cut only ever loses the end of the document. Returns (text, was_cut).
    """
    validation = row.validation_data or {}
    review = row.quality_review or {}
    market = row.competitive_intelligence or {}
    report = {
        "name": real_name(row.startup_name) or None,
        "scores": {
            "idea": validation.get("overall_score"),
            "idea_dimensions": {d.get("dimension"): d.get("score") for d in validation.get("dimensions") or []},
            "recommendation": validation.get("recommendation"),
            "document_review": review.get("overall_score"),
            "suggested_improvements": review.get("improvement_suggestions"),
        },
        "competitors": [
            {
                "name": c.get("name"),
                "strengths": c.get("strengths"),
                "weaknesses": c.get("weaknesses"),
                "pricing": c.get("pricing_model"),
                "sources": [source.get("url") for source in c.get("sources") or []],
            }
            for c in market.get("competitors") or []
        ],
        "market": {k: market.get(k) for k in ("market_overview", "market_gaps", "recommended_positioning", "research")},
        # The document's own competitor list repeats the one above.
        "document": {k: v for k, v in (row.brd_data or {}).items() if k not in ("competitors", "confidence")},
    }
    text = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    return text[:MAX_CONTEXT_CHARS], len(text) > MAX_CONTEXT_CHARS


@router.post("/{session_id}/chat")
def chat(
    session_id: str,
    req: ChatRequest,
    db: Session = Depends(get_db),
    user_id: str = Depends(rate_limited_user),
):
    report, truncated = report_context(get_owned_session(db, session_id, user_id))
    history = "\n".join(f"{m.role}: {m.content[:600]}" for m in req.history[-MAX_HISTORY:])
    prompt = CHAT_PROMPT.format(
        report=user_data(report),
        history=user_data(history or "Nothing yet."),
        question=user_data(req.question),
    )
    try:
        answer = call_llm([{"role": "user", "content": prompt}], temperature=0.2).strip()
    except RuntimeError as error:
        logger.error("Chat failed: %s", error)
        raise HTTPException(status_code=502, detail="Could not answer right now. Try again in a minute.")
    # The page shows plain text, and models use bold even when asked not to.
    answer = re.sub(r"\*\*(.+?)\*\*", r"\1", answer)
    return {"answer": answer, "report_truncated": truncated}
