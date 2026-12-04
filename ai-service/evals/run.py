"""
Run the evaluation cases through the real pipeline and write a report.

    python -m evals.run                      # all cases, default models
    python -m evals.run --cases vague        # one case
    python -m evals.run --config small       # a different model setup
    python -m evals.run --no-judge           # deterministic checks only

Nothing is written to the database. Model calls are real and use Groq quota.
"""

import argparse
import asyncio
import dataclasses
import json
import os
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# Set before the app is imported, so an evaluation can never touch the real database.
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tempfile.gettempdir()) / 'vellum-eval-unused.db'}"

import groq  # noqa: E402

from app.config import settings  # noqa: E402
from app.routers import pipeline  # noqa: E402
from app.services import groq_client  # noqa: E402
from evals.checks import check_result  # noqa: E402
from evals.judge import DIMENSIONS, judge  # noqa: E402

HERE = Path(__file__).resolve().parent
LARGE, SMALL = "openai/gpt-oss-120b", "openai/gpt-oss-20b"
CONFIGS = {
    "default": (settings.groq_primary_model, settings.groq_fallback_model),
    "small": (SMALL, SMALL),
    "large": (LARGE, LARGE),
}
MAX_RATE_LIMIT_WAIT = 120  # a longer wait means the daily quota is gone


class QuotaExhausted(BaseException):
    """Not an Exception, so the pipeline's own error handling cannot swallow it."""


class MeteredClient:
    """
    Stands in for the Groq client. Records every call, and waits out rate limits
    itself so that waiting is not counted as model latency.
    """

    def __init__(self, client):
        self._client = client
        self.calls: list[dict] = []
        self.waited = 0.0
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        while True:
            started = time.perf_counter()
            try:
                response = self._client.chat.completions.create(**kwargs)
            except groq.RateLimitError as error:
                wait = float(error.response.headers.get("retry-after") or 20)
                if wait > MAX_RATE_LIMIT_WAIT:
                    raise QuotaExhausted(f"{kwargs['model']}: retry after {wait:.0f}s") from error
                self.waited += wait + 1
                time.sleep(wait + 1)
                continue
            except groq.GroqError as error:
                self.calls.append({"model": kwargs["model"], "ok": False, "error": str(error)[:200],
                                   "seconds": time.perf_counter() - started, "tokens": 0})
                raise
            self.calls.append({"model": kwargs["model"], "ok": True,
                               "seconds": time.perf_counter() - started,
                               "tokens": response.usage.total_tokens if response.usage else 0})
            return response


def run_case(case: dict, meter: MeteredClient) -> tuple[dict | None, str]:
    """Run the pipeline for one case. Returns (what would be saved, error message)."""
    saved: dict = {}
    pipeline.save_session = lambda session_id, user_id, data: saved.update(data)

    async def consume():
        request = pipeline.GenerateRequest(text_input=case["input"])
        async for _ in pipeline.run_pipeline(request, "eval"):
            pass

    try:
        asyncio.run(consume())
    except Exception as error:
        return None, f"{type(error).__name__}: {error}"[:300]
    return saved, ""


def summarise(runs: list[dict]) -> dict:
    names = sorted({name for run in runs for name in run["checks"]})
    passed = {}
    for name in names:
        applicable = [run["checks"][name]["passed"] for run in runs if name in run["checks"]]
        passed[name] = (sum(applicable), len(applicable))
    judged = [run["judge"] for run in runs if run.get("judge")]
    seconds = [run["model_seconds"] for run in runs if run["checks"]["completed"]["passed"]]
    return {
        "cases": len(runs),
        "checks": passed,
        "judge": {d: round(statistics.mean(j[d] for j in judged), 2) for d in DIMENSIONS} if judged else {},
        "judged": len(judged),
        "median_model_seconds": round(statistics.median(seconds), 1) if seconds else None,
        "mean_tokens": round(statistics.mean(run["tokens"] for run in runs)) if runs else 0,
        "failed_calls": sum(run["failed_calls"] for run in runs),
    }


def to_markdown(meta: dict, summary: dict, runs: list[dict]) -> str:
    lines = [
        f"# Evaluation: {meta['config']}",
        "",
        f"- Date: {meta['date']}",
        f"- Models: primary `{meta['primary']}`, fallback `{meta['fallback']}`",
        f"- Judge: {'`' + meta['judge_model'] + '`' if meta['judge_model'] else 'off'}",
        f"- Cases run: {summary['cases']} of {meta['cases_requested']}",
        f"- Median model time per report: {summary['median_model_seconds']} s (rate-limit waits excluded)",
        f"- Mean tokens per report: {summary['mean_tokens']}",
        f"- Failed model calls: {summary['failed_calls']}",
        "",
        "## Checks",
        "",
        "| Check | Passed |",
        "|---|---|",
        *[f"| {name} | {ok}/{total} |" for name, (ok, total) in summary["checks"].items()],
    ]
    if summary["judge"]:
        lines += ["", f"## Judge scores (1 to 5, {summary['judged']} reports)", "", "| Dimension | Mean |", "|---|---|",
                  *[f"| {d} | {v} |" for d, v in summary["judge"].items()]]
    lines += ["", "## By case", "", "| Case | Failed checks | Judge (F/C/S/A) |", "|---|---|---|"]
    for run in runs:
        failed = "; ".join(
            f"{name} ({c['detail']})" if c["detail"] else name
            for name, c in run["checks"].items() if not c["passed"]
        ) or "none"
        scores = "/".join(str(run["judge"][d]) for d in DIMENSIONS) if run.get("judge") else "-"
        lines.append(f"| {run['id']} | {failed.replace('|', '/')} | {scores} |")
    notes = [f"- **{r['id']}:** {r['judge']['worst_problem']}" for r in runs if r.get("judge")]
    if notes:
        lines += ["", "## Worst problem per report, according to the judge", "", *notes]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", choices=CONFIGS, default="default")
    parser.add_argument("--cases", nargs="*", help="case ids to run (default: all)")
    parser.add_argument("--judge-model", default=settings.groq_vision_model)
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--repeat", type=int, default=1, help="run each case this many times")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()

    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if args.cases:
        unknown = set(args.cases) - {c["id"] for c in cases}
        if unknown:
            parser.error(f"unknown case ids: {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c["id"] in args.cases]
    cases = [c for c in cases for _ in range(max(args.repeat, 1))]

    primary, fallback = CONFIGS[args.config]
    groq_client.settings = dataclasses.replace(settings, groq_primary_model=primary, groq_fallback_model=fallback)
    raw = groq.Groq(api_key=settings.groq_api_key, max_retries=0)
    meter = MeteredClient(raw)
    judge_meter = MeteredClient(raw)
    groq_client.get_client = lambda: meter

    def judge_complete(prompt: str) -> str:
        response = judge_meter.create(model=args.judge_model, temperature=0.0,
                                      response_format={"type": "json_object"},
                                      messages=[{"role": "user", "content": prompt}])
        return response.choices[0].message.content or ""

    meta = {"config": args.config, "primary": primary, "fallback": fallback,
            "judge_model": None if args.no_judge else args.judge_model,
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "cases_requested": len(cases)}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    args.out.mkdir(parents=True, exist_ok=True)
    json_path = args.out / f"{stamp}-{args.config}.json"
    md_path = json_path.with_suffix(".md")
    runs: list[dict] = []

    def write():
        summary = summarise(runs)
        json_path.write_text(json.dumps({"meta": meta, "summary": summary, "runs": runs},
                                        indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        md_path.write_text(to_markdown(meta, summary, runs), encoding="utf-8")

    exit_code = 0
    for number, case in enumerate(cases, 1):
        before, waited_before = len(meter.calls), meter.waited
        try:
            result, error = run_case(case, meter)
            calls = meter.calls[before:]
            run = {
                "id": case["id"], "kind": case["kind"], "error": error,
                "checks": check_result(case, result),
                "model_seconds": round(sum(c["seconds"] for c in calls if c["ok"]), 2),
                "tokens": sum(c["tokens"] for c in calls),
                "failed_calls": sum(not c["ok"] for c in calls),
                "calls": calls,
                "output": result,
            }
            if result and not args.no_judge:
                try:
                    run["judge"] = judge(judge_complete, case["input"], result.get("brd_data") or {},
                                         case.get("judge_note", ""))
                except (groq.GroqError, ValueError) as problem:
                    run["judge_error"] = str(problem)[:300]
        except QuotaExhausted as problem:
            print(f"Stopped: Groq quota exhausted ({problem}). Results so far are saved.")
            exit_code = 2
            break
        runs.append(run)
        write()
        failed = [n for n, c in run["checks"].items() if not c["passed"]]
        print(f"[{number}/{len(cases)}] {case['id']}: {'ok' if not failed else 'failed ' + ', '.join(failed)}"
              f" | {run['model_seconds']}s model, {meter.waited - waited_before:.0f}s waiting,"
              f" {run['tokens']} tokens", flush=True)

    if runs:
        print(f"Report: {md_path}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
