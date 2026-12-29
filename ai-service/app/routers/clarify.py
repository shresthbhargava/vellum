"""Before writing, ask for what is missing instead of inventing it."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.rate_limit import rate_limited_user
from app.services.groq_client import call_llm
from app.utils.logging_config import get_logger
from app.utils.json_reply import parse_reply
from app.utils.prompting import user_data

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["clarify"])

MAX_QUESTIONS = 3
# A description this long already says enough; asking would only cost quota.
DETAILED_ENOUGH_CHARS = 300

CLARIFY_PROMPT = """You are preparing to write a requirements document for this idea.

{idea}

Which of these are missing or too vague to plan from: who the users are, what
problem they have, what the product does? Ask at most 3 short, specific
questions about only the missing ones. If all three are clear, ask nothing.

Return ONLY valid JSON: {{"questions": ["..."]}}"""


class ClarifyRequest(BaseModel):
    text: str = Field(min_length=10, max_length=10_000)


@router.post("/clarify")
def clarify(req: ClarifyRequest, user_id: str = Depends(rate_limited_user)):
    """Never blocks generation: on any problem it returns no questions."""
    text = req.text.strip()
    if len(text) >= DETAILED_ENOUGH_CHARS:
        return {"questions": []}
    try:
        reply = parse_reply(call_llm(
            [{"role": "user", "content": CLARIFY_PROMPT.format(idea=user_data(text))}],
            temperature=0.2,
            response_format={"type": "json_object"},
        ))
        questions = reply.get("questions", [])
    except (RuntimeError, ValueError, AttributeError) as error:
        logger.warning("Clarification skipped: %s", error)
        return {"questions": []}
    if not isinstance(questions, list):
        return {"questions": []}
    clean = [q.strip()[:200] for q in questions if isinstance(q, str) and q.strip()]
    return {"questions": clean[:MAX_QUESTIONS]}
