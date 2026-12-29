from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.rate_limit import rate_limited_user
from app.services.groq_client import call_llm
from app.utils.logging_config import get_logger
from app.utils.json_reply import parse_reply
from app.utils.prompting import user_data

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["names"])

NAMES_PROMPT = """Suggest 6 short, distinct brand names for this startup.
Current name: {startup_name}
Summary: {summary}
Problem: {problem}

Return ONLY valid JSON: {{"names": ["Name1", "Name2"]}}"""


class NameRequest(BaseModel):
    startup_name: str = Field(default="", max_length=120)
    summary: str = Field(default="", max_length=600)
    problem: str = Field(default="", max_length=600)


@router.post("/generate-names")
def generate_names(req: NameRequest, user_id: str = Depends(rate_limited_user)):
    try:
        content = call_llm(
            [{"role": "user", "content": NAMES_PROMPT.format(**{k: user_data(v) for k, v in req.model_dump().items()})}],
            temperature=0.9,
            response_format={"type": "json_object"},
        )
        names = parse_reply(content).get("names", [])
    except (RuntimeError, ValueError) as e:
        logger.error("Name generation failed: %s", e)
        raise HTTPException(status_code=502, detail="Name generation failed")
    return {"names": list(dict.fromkeys(n for n in names if isinstance(n, str)))[:6]}
