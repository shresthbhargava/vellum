from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.rate_limit import rate_limited_user
from app.services import validation_agent
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/validation", tags=["validation"])


class ValidateRequest(BaseModel):
    idea: str = Field(..., max_length=10_000)
    industry: str | None = Field(default=None, max_length=120)


@router.post("/validate")
def validate(req: ValidateRequest, user_id: str = Depends(rate_limited_user)):
    if len(req.idea.strip()) < 10:
        raise HTTPException(status_code=400, detail="Idea must be at least 10 characters")

    try:
        return validation_agent.validate_idea(idea=req.idea, industry=req.industry)
    except Exception as e:
        logger.error("Validation failed: %s", e)
        raise HTTPException(status_code=500, detail="Validation failed. Please try again.")
