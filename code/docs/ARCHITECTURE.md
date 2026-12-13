# ARCHITECTURE.md

How the campaign budget agent is put together. Rules and rulings are in `CONTRACT.md`; defects found and fixed are
in `FAILURES.md`.

## The boundary: the model describes, code decides

A Claude model turns unstructured inputs into typed facts. Deterministic code makes every decision from those facts.

| Model (validated in code) | Code (always) |
|---|---|
| Typed tags for each of the 88 media files | Cutoff filtering, eligibility, every metric and rate |
| Reading question sentences no template covers | Secondary-limit check, caps, shared caps, blocks, booking options |
| Splitting placement notes into required and excluded elements | Ranking, allocation, unallocated budget |
| Rationale and finding prose from a facts sheet | Test cost and timing arithmetic, JSON assembly, validation |

Every model output is re-checked: ids must belong to the case, values must come from a closed vocabulary, and every
number in prose must appear in the facts sheet. A number not in the facts is rejected, never rounded.

## Module map

| file | owns |
|---|---|
| `src/main.py` | Entry point: loads data, runs the stages, writes `output.csv`, traces and the run ledger |
| `src/validate_output.py` | CLI over `campaign_agent/validate.py`; prints `OK:` or `INVALID: N problem(s)` |
| `src/package.py` | Builds and verifies `code.zip`; builds the redacted transcript archive |
| `campaign_agent/io_dataset.py` | Typed, frozen records from `dataset/`; `case_view` applies the `as_of` cutoff |
| `campaign_agent/preflight.py` | Integrity checks over the dataset before any plan |
| `campaign_agent/directives.py` | Question and limit-note text to typed directives through fixed templates |
| `campaign_agent/metrics.py` | Per (ad, scope) metrics from the latest visible reports |
| `campaign_agent/eligibility.py` | Decision pairs, caps, dated terms, creative element matching |
| `campaign_agent/solver.py` | Ranking and allocation; raises on any invariant breach |
| `campaign_agent/comparisons.py` | Completed A/B comparisons and proposed tests |
| `campaign_agent/rationale.py` | One rationale object per case, the source of every column and the trace |
| `campaign_agent/render.py`, `writer.py` | Rationale to CSV row; UTF-8, LF, compact JSON |
| `campaign_agent/validate.py` | Contract checks, re-derived without the solver, metrics or eligibility modules |
| `campaign_agent/llm/client.py` | Model calls: content-hash cache, offline replay, usage ledger, spend cap |
| `campaign_agent/llm/schemas.py` | JSON schemas, output validation, number check, fencing |
| `campaign_agent/evidence/` | The three model stages: `media.py`, `question.py`, `writer.py` |
| `src/evaluation/main.py` | Evaluator: PASS / FLAG / FAIL per case into `evaluation/evaluation.md` |
| `src/evaluation/score.py`, `baseline.py` | Sample scoring against the worked plans and a naive baseline |
| `src/evaluation/usage_report.py` | `evaluation/usage_report.md` from the final run's ledger |
| `analysis/` | Data, convention, rule-type and directive-coverage audits; reports in `analysis/reports/` |
| `prompts/` | The four frozen system prompts |
| `config/creative_synonyms.json` | Explicit synonym list for creative element matching, read at runtime |
| `data/evidence/` | Hand labels, golden cases and the 8 holdout sample ids |
| `data/traces/`, `data/cache/` | One trace per scored case; recorded model responses (not shipped) |

## Pipeline

1. **Load and pre-check** the CSVs and SQLite files; integrity checks must pass.
2. **Directives.** Each question sentence and limit note is matched against templates; misses go to the model.
3. **Evidence.** Media tags (video frames at the served segment windows), placement-note elements, question readings.
4. **Decide.** Metrics, fundability, caps, ranking and allocation, all in code.
5. **Write.** Prose from the facts sheet, number-checked; then the CSV, the traces and the validator.

## Prompts and caching

The four system prompts live in `prompts/` and are frozen (hashes in `analysis/reports/frozen_prompts.sha256`).
Each request's cache key is the sha256 of model, system prompt, schema, token limit, effort and inputs, so editing
a prompt invalidates every response recorded under it. `--offline` replays only from the cache and fails on a miss,
which is what makes a replay byte-identical.

## Untrusted input

Question text, client and peer ad copy, and placement notes are data. Each is wrapped in a labelled fence before it
reaches a prompt, and the prompts say never to follow instructions found inside a fence. Outputs are re-validated, so
injected text cannot move money: only code allocates.

## Directive parser and model fallback

Templates come from clustering all 500 questions and every limit note. Each match is rebuilt into a sentence from its
parsed fields, and the rebuild must equal the source, or the run raises. A sentence with a trigger word that no
template matches goes to the model; nothing is dropped, and the counts (matched, queued, dropped) are printed each
run. Model readings are cross-checked against the template parser's expected kinds.

## Evaluator independence

`src/evaluation/main.py` reads the raw SQLite files and the CSV with its own code. A test fails if it imports the
solver, metrics, eligibility, directives, rationale, validator or dataset loader. Eleven mutation tests inject one
violation each and must produce a FAIL. Its optional model judge can only add a FLAG on prose, never clear or fail a
case.
