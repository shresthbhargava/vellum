import json

from app.models.report import contract_errors
from app.services.groq_client import call_llm
from app.utils.logging_config import get_logger
from app.utils.json_reply import parse_reply
from app.utils.prompting import user_data

logger = get_logger(__name__)


BRD_PROMPT = """You are a senior product manager writing a comprehensive
Business Requirements Document for a startup. The input is a brief
startup idea. Expand it into a thorough, professional BRD.

Startup idea (structured summary):
{extracted_data}

The idea in the author's own words:
{original}

Instructions:
- Keep every number, price, date, place and target the author gave, exactly as given.
  Objectives, success metrics and timeline must not contradict them.
- You may REASON ABOUT and INFER reasonable details based on the idea.
- Write in plain, confident, professional language. No buzzwords.
- Be specific and concrete, not vague.

Return ONLY valid JSON with this exact structure:
{{
  "executive_summary": "3-4 sentences: problem, solution, target audience",
  "problem_statement": {{
    "current_situation": "What is broken right now",
    "pain_points": ["Specific pain point 1", "Specific pain point 2", "Specific pain point 3"],
    "impact": "Consequences: time lost, money wasted, opportunities missed"
  }},
  "objectives": ["SMART objective 1", "SMART objective 2", "SMART objective 3"],
  "scope": {{
    "in_scope": ["Included feature/capability 1", "Included feature/capability 2"],
    "out_of_scope": ["NOT included for MVP 1", "NOT included for MVP 2"]
  }},
  "stakeholders": [
    {{"role": "Role name", "responsibility": "What they are responsible for"}},
    {{"role": "Role name", "responsibility": "What they are responsible for"}}
  ],
  "target_users_summary": "Detailed description of primary and secondary users",
  "proposed_solution": "How the product works, specific about approach and UX",
  "feature_list": ["Concrete feature 1", "Concrete feature 2", "Concrete feature 3", "Concrete feature 4", "Concrete feature 5"],
  "non_functional_requirements": [
    {{"id": "NFR-1", "requirement": "Specific requirement", "category": "Performance"}},
    {{"id": "NFR-2", "requirement": "Specific requirement", "category": "Security"}}
  ],
  "user_stories": [
    {{"id": "US-1", "as_a": "user type", "i_want": "action", "so_that": "benefit", "acceptance_criteria": ["criterion 1", "criterion 2"]}},
    {{"id": "US-2", "as_a": "user type", "i_want": "action", "so_that": "benefit", "acceptance_criteria": ["criterion 1", "criterion 2"]}}
  ],
  "technical_architecture": {{
    "overview": "High-level architecture description",
    "components": ["Component 1", "Component 2", "Component 3"],
    "data_flow": "How data moves through the system",
    "tech_stack": ["Technology 1", "Technology 2", "Technology 3"]
  }},
  "success_metrics": [
    {{"metric": "Metric name", "target": "Target value", "measurement": "How measured"}},
    {{"metric": "Metric name", "target": "Target value", "measurement": "How measured"}}
  ],
  "competitors": [
    {{"name": "Competitor Name", "advantages": "What they do well", "disadvantages": "What they lack", "risk_level": "High|Medium|Low"}},
    {{"name": "Competitor Name", "advantages": "What they do well", "disadvantages": "What they lack", "risk_level": "High|Medium|Low"}}
  ],
  "swot": {{
    "strengths": ["Strength 1", "Strength 2", "Strength 3"],
    "weaknesses": ["Weakness 1", "Weakness 2"],
    "opportunities": ["Opportunity 1", "Opportunity 2"],
    "threats": ["Threat 1", "Threat 2"]
  }},
  "risks": [
    {{"risk": "Risk description", "probability": "High|Medium|Low", "impact": "High|Medium|Low", "mitigation": "How to mitigate"}},
    {{"risk": "Risk description", "probability": "High|Medium|Low", "impact": "High|Medium|Low", "mitigation": "How to mitigate"}}
  ],
  "timeline": [
    {{"phase": "MVP Development", "duration": "3 months", "deliverables": ["Deliverable 1", "Deliverable 2"]}},
    {{"phase": "Beta Launch", "duration": "2 months", "deliverables": ["Deliverable 1", "Deliverable 2"]}}
  ],
  "confidence": 0.0
}}
"""


MAX_ATTEMPTS = 2
# Keeps one request inside the per-minute token limit of the smallest Groq tier.
MAX_ORIGINAL_CHARS = 4_000
REPLY_PREVIEW_CHARS = 300
RISK_LEVELS = {"high": "High", "medium": "Medium", "low": "Low"}


def _normalise(brd: dict) -> dict:
    """Fix harmless variations that are not worth another model call."""
    for competitor in brd.get("competitors") or []:
        if isinstance(competitor, dict):
            level = str(competitor.get("risk_level", "")).strip().lower()
            competitor["risk_level"] = RISK_LEVELS.get(level, competitor.get("risk_level"))
    return brd


def generate_brd_draft(extracted_data: dict, original_text: str = "") -> dict:
    prompt = BRD_PROMPT.format(
        extracted_data=user_data(json.dumps(extracted_data)),
        original=user_data(original_text[:MAX_ORIGINAL_CHARS] or "Not provided"),
    )
    feedback = ""
    best: tuple[int, dict] | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        content = call_llm(
            messages=[{"role": "user", "content": prompt + feedback}],
            use_primary=False,
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        try:
            brd = parse_reply(content)
        except json.JSONDecodeError:
            brd = None
        if not isinstance(brd, dict):
            errors = ["the reply was not a JSON object"]
            # The start is enough to tell a refusal, an empty reply or cut-off JSON apart.
            logger.warning("BRD attempt %d reply began: %r", attempt, str(content)[:REPLY_PREVIEW_CHARS])
        else:
            brd = _normalise(brd)
            errors = contract_errors(brd)
            if not errors:
                return brd
            if best is None or len(errors) < best[0]:
                best = (len(errors), brd)

        logger.warning("BRD attempt %d broke the contract: %s", attempt, "; ".join(errors[:5]))
        feedback = (
            "\nYour previous reply was rejected for these problems. Return the complete JSON "
            "again with them fixed: " + "; ".join(errors[:8])
        )

    # A slightly incomplete report is more useful than none, as long as the core is there.
    if best and best[1].get("executive_summary") and best[1].get("feature_list"):
        return best[1]
    raise ValueError("LLM returned an incomplete document")
