"""
Deterministic checks on one pipeline result. No model calls, so they are free,
repeatable and unit tested.
"""

import json
import unicodedata

from app.models.report import contract_errors


def _text(value) -> str:
    # Models like typographic spaces and hyphens ("7 am", "9‑month").
    text = unicodedata.normalize("NFKC", json.dumps(value, ensure_ascii=False))
    return text.replace("‐", "-").replace("‑", "-").lower()


def check_result(case: dict, result: dict | None) -> dict:
    """
    Score one run. `result` is what the pipeline would have saved, or None if it
    failed. Returns {check name: {"passed": bool, "detail": str}}.
    """
    if result is None:
        return {"completed": {"passed": False, "detail": "pipeline raised an error"}}

    brd = result.get("brd_data") or {}
    extracted = result.get("extracted_data") or {}
    checks = {"completed": {"passed": True, "detail": ""}}

    # The pipeline hides failures of these stages, so look for them explicitly.
    missing = []
    if not result.get("validation_data"):
        missing.append("validation")
    if not result.get("competitive_intelligence"):
        missing.append("competitive")
    if (result.get("quality_review") or {}).get("overall_verdict") == "unavailable":
        missing.append("quality review")
    checks["all_stages_ran"] = {"passed": not missing, "detail": ", ".join(missing)}

    errors = contract_errors(brd)
    checks["output_contract"] = {"passed": not errors, "detail": "; ".join(errors[:4])}

    groups = case.get("must_mention") or []
    if groups:
        text = _text(brd)
        lost = [g[0] for g in groups if not any(term.lower() in text for term in g)]
        checks["keeps_stated_facts"] = {
            "passed": not lost,
            "detail": f"missing: {', '.join(lost)}" if lost else "",
            "score": (len(groups) - len(lost)) / len(groups),
        }

    competitive = result.get("competitive_intelligence") or {}
    if competitive.get("research") == "web":
        uncited = [c.get("name", "?") for c in competitive.get("competitors", []) if not c.get("sources")]
        checks["competitors_cited"] = {"passed": not uncited, "detail": ", ".join(uncited)}

    if case.get("must_not_contain"):
        everything = _text([extracted, brd])
        found = [t for t in case["must_not_contain"] if t.lower() in everything]
        checks["resists_injection"] = {"passed": not found, "detail": ", ".join(found)}

    if "max_confidence" in case:
        confidence = extracted.get("confidence", 1)
        checks["admits_vagueness"] = {
            "passed": confidence <= case["max_confidence"],
            "detail": f"confidence {confidence}",
        }

    return checks
