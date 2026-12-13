<div align="center">

# Campaign budget agent

### The model describes the evidence; deterministic code decides where the money goes

[![HackerRank Orchestrate](https://img.shields.io/badge/HackerRank-Orchestrate_Dec_2026-00EA64?style=for-the-badge&logo=hackerrank&logoColor=white)](#attribution)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Claude](https://img.shields.io/badge/Claude-Opus_5.5-D97757?style=for-the-badge&logo=anthropic&logoColor=white)](https://www.anthropic.com/)
[![Evaluator](https://img.shields.io/badge/Evaluator-492_PASS_·_8_FLAG_·_0_FAIL-534AB7?style=for-the-badge)](evaluation/evaluation.md)
[![Deterministic](https://img.shields.io/badge/Replay-byte--identical-534AB7?style=for-the-badge)](#determinism)

</div>

---

## Description

For each of the 500 scored marketing requests, the agent decides which ads to fund, in which eligible market, and
with how much money. Money that the evidence does not support stays unallocated. Each plan comes with metrics,
comparison findings, creative recommendations and citations, all from evidence visible at the request's `as_of` date.

## How it works

1. **Load and pre-check.** The CSVs and SQLite files load into typed records; integrity checks must pass.
2. **Directives.** Question sentences and ad-limit notes are matched against fixed templates (shared caps, blocks,
   booking options, dated terms, test prices and dates, creative gates). A match must rebuild to its source sentence.
   Sentences no template covers go to the model; none are dropped.
3. **Evidence (model, checked in code).** Each of the 88 media files gets typed tags; video frames come from the
   segment windows that were actually served. Placement notes are split into required and excluded elements.
4. **Decision (code).** Metrics come from the latest visible report. A pair is fundable only if the outcome is
   confirmed and the secondary metric is confirmed and within its limit. Caps come from the scope, the latest ad limit,
   shared caps, blocks and booking options. Pairs are ranked by the client's objective, and creative requirements are
   settled by comparing what each candidate visibly shows.
5. **Write and validate.** Prose is written by the model from a facts sheet, and every number must appear in the
   facts. `src/validate_output.py` checks the CSV and one trace per case goes to `data/traces/`.

**Completed comparisons.** For each A/B test visible at `as_of`, both arms' spend, outcomes and secondary counts are
pooled from the arm's own deliveries. What varied is found by diffing the arms' served ads and markets (copy, copy
language, CTA, media, audience, audience language, market, placement, arm spend). A single element is credited only
when exactly one differs; otherwise the result applies to the whole ad. A proposed test states the arms, what varies,
what is held fixed and the result that would switch the plan. Its cost is both arms plus one-time fees, compared with
the budget left after rollout, and its timing comes only from terms the request states.

**How the evaluator reviews decisions.** `python code/src/evaluation/main.py` gives every case PASS, FLAG or FAIL. It
re-derives everything from the raw SQLite files and the CSV, without importing agent decision code:

- evidence: cited ids exist, belong to the case and are dated on or before `as_of`; peer ads are never funded;
- reasoning: metrics recomputed; timestamps lie in a served window; quoted copy is verbatim; comparison arms, varied
  elements, test cost and timing recomputed;
- decision: eligible scopes and campaign ads only; scope caps, ad limits and shared caps; secondary limit met;
  cheaper unfunded ads need a recorded reason; unallocated = budget − allocations.

A sampled model judge (the cheapest model passing a 10-case calibration) can add a FLAG on prose, never clear or fail a
case. Eleven mutation tests in `tests/test_evaluator.py` each inject one violation that must become a FAIL.

## Architecture

```mermaid
flowchart LR
    D[("dataset/<br>CSV + SQLite + media")] --> P["Pre-checks"]
    P --> T["Template parser<br>(rebuild = source)"]
    T -- "unmatched sentences" --> M1["Model: read sentence"]
    D --> M2["Model: media tags<br>and placement notes"]
    T --> S["Solver (code)<br>metrics, caps, ranking"]
    M1 --> S
    M2 --> S
    S --> R["Rationale object"]
    R --> M3["Model: prose<br>(number-checked)"]
    R --> W["CSV writer"]
    M3 --> W
    W --> V["validate_output.py"]
    V --> O[("output.csv + traces")]
    O --> E["Evaluator<br>(independent of solver)"]
```

## Quick start

```bash
python -m pip install -r code/requirements.txt   # anthropic, pytest
cp code/.env.example .env                        # set ANTHROPIC_API_KEY
python code/src/main.py                          # writes output.csv at the repository root
```

From an unpacked `code.zip`, give the dataset folder: `python src/main.py --data-dir /path/to/dataset`. The path can
also come from `CAMPAIGN_DATA_DIR`; by default the agent looks for `dataset/` next to `code/`. `--max-usd` caps spend
and is checked before each paid call. Check a CSV with `python code/src/validate_output.py [output.csv]`.

`code.zip` does not include the recorded model responses, so reproducing the CSV is a live run with the default model
`claude-opus-5-5`: about $7.74 and a few minutes.

## Determinism

- **Replay is byte-identical.** `--offline` replays recorded responses from `data/cache/model/` and fails on any miss.
  Two consecutive replays, and a replay from a fresh unzip with the responses copied in, match the live run's output
  byte for byte.
- **A live run may differ.** The model can tag media or word prose differently, which can change creative decisions
  and text. Metrics, caps, limits, test cost and timing do not depend on the model.
- **Costs** (from `evaluation/usage_report.md`): claude-opus-5-5, 683 logical calls, 709 API attempts (26 failed and
  retried), 1,975,741 tokens, $7.7395 in total, $0.01548 per request. The evaluator's judge pass is separate:
  claude-haiku-5-5, 60 calls, $0.0088.

## Honest limitations

- **A-24:** the "at least N confirmed outcomes" sentence (40 scored cases) never binds on this data. The check is logged
  per case and a tripwire fails the run if it ever would.
- **A-01:** net value subtracts the incentive from contribution; no sample plan exercises this ruling.
- **Sample-fitted conventions:** evidence selection, the tie chain and rounding are fitted to the 37 sample plans, which
  use none of the five scored-set allocation templates (104 cases).
- **Tie-breaks:** 27 scored cases have exact primary ties; creative ties fall to the tie chain (for example `case_391`).
- **`case_454` funds nothing:** neither phone shown is the light silver device its placement note requires; reported
  as an open dependency.
- **8 FLAGs** in `evaluation/evaluation.md`: 1 open dependency (`case_454`) and 7 from the model judge on prose.

**Known differences from the Haiku plan.** The model layer was validated with Haiku; the final run uses Opus for every
stage. Opus evidence changed these allocations; goldens (20/20), samples (37/37) and holdouts (8/8) are unchanged.

| case | Haiku evidence | Opus | why |
|---|---|---|---|
| case_86 | ad_209 $160 | ad_208 $160 | Both ads meet the placement note equally; the tie chain picks the lower id |
| case_236 | ad_12 $130 | ad_13 $105 | ad_13's on-screen text shows the order-ahead message; $105 is its ad limit |
| case_237 | nothing | ad_23 $135 | Opus tags show the required silent-viewing elements |
| case_454 | ad_215 $155 | nothing | Neither phone is the required light silver device |
| case_513 | nothing | ad_102 $135 | Both ads show the green-topped cup; ad_101 misses the secondary limit |

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): boundary, module map, pipeline, prompts, fencing, evaluator
- [`docs/CONTRACT.md`](docs/CONTRACT.md): decision rules with their evidence; rulings A-01 to A-27 in §15
- [`docs/FAILURES.md`](docs/FAILURES.md): every defect found, how it was found, and the fix
- [`evaluation/evaluation.md`](evaluation/evaluation.md) and [`evaluation/usage_report.md`](evaluation/usage_report.md)

Tests and audits: `python -m pytest code/tests`, `python code/src/evaluation/score.py --gate` (37 worked plans).

## Attribution

The problem statement, dataset and starter scaffolding are from HackerRank's official [`interviewstreet/hackerrank-orchestrate-december26`](https://github.com/interviewstreet/hackerrank-orchestrate-december26) repository and remain their property. Everything under `code/`, `docs/ARCHITECTURE.md` and this README is my own work, released under the [MIT License](https://github.com/Subhooo5/campaign-budget-agent/blob/main/LICENSE).
