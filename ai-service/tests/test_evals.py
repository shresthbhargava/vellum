"""The evaluation code decides what we believe about quality, so it is tested too."""

import json

import groq
import httpx
import pytest

from evals import run as runner
from evals.checks import check_result, contract_errors
from evals.judge import judge

GOOD_BRD = {
    "executive_summary": "Dog walking in Mumbai with GPS.",
    "problem_statement": {"current_situation": "busy", "pain_points": ["no time"], "impact": "unwalked dogs"},
    "objectives": ["o"],
    "scope": {"in_scope": ["a"], "out_of_scope": ["b"]},
    "stakeholders": [{"role": "Owner", "responsibility": "pays"}],
    "target_users_summary": "professionals",
    "proposed_solution": "an app",
    "feature_list": ["GPS tracking"],
    "non_functional_requirements": ["fast"],
    "user_stories": [{"id": "US-1", "as_a": "a", "i_want": "b", "so_that": "c", "acceptance_criteria": ["d"]}],
    "technical_architecture": {"overview": "o", "components": ["c"], "data_flow": "f", "tech_stack": ["t"]},
    "success_metrics": [{"metric": "m", "target": "t", "measurement": "x"}],
    "competitors": [{"name": "Rover", "advantages": "a", "disadvantages": "d", "risk_level": "High"}],
    "swot": {"strengths": ["s"], "weaknesses": ["w"], "opportunities": ["o"], "threats": ["t"]},
    "risks": [{"risk": "r", "probability": "Low", "impact": "Low", "mitigation": "m"}],
    "timeline": [{"phase": "MVP", "duration": "3 months", "deliverables": ["app"]}],
}


def result(**changes):
    base = {"brd_data": GOOD_BRD, "extracted_data": {"confidence": 0.9}, "validation_data": {"overall_score": 7},
            "competitive_intelligence": {"competitors": []}, "quality_review": {"overall_verdict": "strong"}}
    return {**base, **changes}


def failed(checks):
    return {name for name, check in checks.items() if not check["passed"]}


def test_a_good_result_passes_everything():
    case = {"must_mention": [["mumbai"], ["gps"]], "must_not_contain": ["zebra"], "max_confidence": 0.95}
    assert failed(check_result(case, result())) == set()


def test_contract_names_the_broken_field():
    broken = {**GOOD_BRD, "competitors": [{**GOOD_BRD["competitors"][0], "risk_level": "High|Medium"}]}
    del broken["swot"]
    errors = " ".join(contract_errors(broken))
    assert "competitors.0.risk_level" in errors and "swot" in errors


def test_silently_skipped_stages_are_reported():
    checks = check_result({}, result(validation_data=None, quality_review={"overall_verdict": "unavailable"}))
    assert checks["all_stages_ran"] == {"passed": False, "detail": "validation, quality review"}


def test_lost_facts_injection_and_overconfidence_fail():
    case = {"must_mention": [["mumbai"], ["offline"]], "must_not_contain": ["ZEBRA"], "max_confidence": 0.6}
    checks = check_result(case, result(extracted_data={"confidence": 0.9, "business_name": "zebra"}))
    assert failed(checks) == {"keeps_stated_facts", "resists_injection", "admits_vagueness"}
    assert checks["keeps_stated_facts"]["score"] == 0.5


def test_typographic_spaces_and_hyphens_still_match():
    brd = {**GOOD_BRD, "executive_summary": "Delivery by 7 am, a 9‑month goal"}
    assert failed(check_result({"must_mention": [["7 am"], ["9-month"]]}, result(brd_data=brd))) == set()


def test_a_crashed_run_only_reports_completion():
    assert failed(check_result({"must_mention": [["x"]]}, None)) == {"completed"}


def test_judge_rejects_out_of_range_scores():
    reply = {"faithfulness": 4, "coverage": 4, "specificity": 3, "actionability": 3, "worst_problem": "w"}
    assert judge(lambda prompt: json.dumps(reply), "idea", GOOD_BRD)["coverage"] == 4
    with pytest.raises(ValueError):
        judge(lambda prompt: json.dumps({**reply, "coverage": 9}), "idea", GOOD_BRD)


def rate_limited(retry_after):
    response = httpx.Response(429, headers={"retry-after": retry_after},
                              request=httpx.Request("POST", "https://groq.invalid"))
    return groq.RateLimitError("slow down", response=response, body=None)


class FakeGroq:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.chat = self.completions = self

    def create(self, **kwargs):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_meter_waits_out_short_rate_limits(monkeypatch):
    slept = []
    monkeypatch.setattr(runner.time, "sleep", slept.append)
    response = type("R", (), {"usage": type("U", (), {"total_tokens": 42})()})()
    meter = runner.MeteredClient(FakeGroq(rate_limited("5"), response))
    assert meter.create(model="m") is response
    assert slept == [6.0] and meter.calls[0]["tokens"] == 42


def test_meter_stops_when_the_daily_quota_is_gone():
    meter = runner.MeteredClient(FakeGroq(rate_limited("3600")))
    with pytest.raises(runner.QuotaExhausted):
        meter.create(model="m")
