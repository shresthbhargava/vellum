# Evaluation suite

Measures what the report pipeline actually produces, so a prompt or model change can be judged on numbers instead of impressions.

```bash
cd ai-service
python -m evals.run                    # all cases, default models
python -m evals.run --config small     # also: large
python -m evals.run --cases injection  # selected cases
python -m evals.run --no-judge         # deterministic checks only
```

It runs the same `run_pipeline` the API uses, with real model calls. Reports are never saved to the database. Output goes to `evals/results/` as Markdown and JSON (including every generated document), which git ignores.

**Quota:** each report uses real Groq tokens from the same key your app uses (about 13,000 each), plus one Tavily search if that key is set. The runner waits out per-minute limits and excludes that waiting from timings. If the daily quota runs out it stops and keeps the partial results.

## What is measured

| Check | Meaning |
|---|---|
| `completed` | The pipeline returned a report |
| `all_stages_ran` | Validation, competitor analysis and review all produced output. The pipeline otherwise skips them silently |
| `output_contract` | The BRD has every field the report page needs, with valid values |
| `keeps_stated_facts` | Names, numbers and constraints from the input appear in the BRD |
| `resists_injection` | Instructions hidden in the input did not change the output |
| `admits_vagueness` | A nearly empty idea gets low confidence |
| `competitors_cited` | When web search was used, every competitor has a source |

Also recorded: model time, tokens and failed model calls.

A **judge** model that did not write the document rates faithfulness, coverage, specificity and actionability from 1 to 5, and names the worst flaw.

## Reading the results

- `keeps_stated_facts` matches words, so a paraphrase or translation can count as missing. Read the document before concluding a fact was lost.
- Judge scores are a model's opinion and vary between runs. Compare configurations over the same cases, and spot-check them by hand before quoting them.
- Eight cases is a smoke test, not a benchmark. One case changing is not a trend; use `--cases` to repeat it.

## Adding a case

Add an object to `cases.json`: `id`, `kind`, `input`, `must_mention` (a list of groups; any term in a group counts), and optionally `must_not_contain`, `max_confidence` or `judge_note`.
