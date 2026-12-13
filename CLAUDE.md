# CLAUDE.md — scope guard

**Deadline: 2026-12-13 12:30 UTC (18:00 IST); AI interview closes 13:30 UTC (A-13).**
No model calls until Phase 4 is complete (user, 2026-12-13); then the final output.csv is produced by
claude-opus-5-5 (all stages), and the shipped cache and usage_report.md must be that run's. If Opus changes any
creative-driven allocation, golden, sample or holdout, submit Opus anyway and list each change as a known difference
in the README (user, 2026-12-13).
Phase 3 scope (user, 2026-12-13): full Phase 3 (media tags, model reading of queued directives, model-written prose
with number check), then package. Phase 4 remains required for a valid submission.

Reread before every phase. Update when a ruling changes. Detailed rules live in
`code/docs/CONTRACT.md` (rulings A-xx in §15); failures in `code/docs/FAILURES.md`; module map in
`code/docs/ARCHITECTURE.md`. `AGENTS.md` governs `log.txt` and submission.

## Traceability rule

A change must trace to a line in `problem_statement.md`, `dataset/output_json.md`,
`AGENTS.md` or `SUBMISSION.md`, or to a measured convention in the sample plans.
Otherwise do not make it. Out of scope: anything the problem statement does not ask
for, extra features, speculative abstractions, frameworks, config systems.

## Output contract (`output.csv` at repo root)

- Header, exact order:
  `case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale`
- Exactly 500 data rows, one per `case_id` in `dataset/marketing_requests.csv`.
- UTF-8, LF line endings, compact single-line JSON in every `_json` cell.
- Each `_json` cell is an array of objects. `[]` when empty, JSON `null` for
  pending/undefined, numeric `0` for a measured zero.
- `unallocated_budget_usd = budget_usd − Σ allocation_usd` (rollout only; never test costs).
- Never hand-edit the CSV. Fix the writer and rerun.

## LLM / deterministic boundary (hard rule)

Deterministic code, always: eligibility, cutoff filtering, every metric and rate,
the secondary-limit check, allocation and caps, unallocated budget, test cost and
timing arithmetic, ranking, all JSON assembly, all validation.

The model, only:
1. parse each question into typed directives from a closed vocabulary;
2. describe the 88 media files;
3. write rationale/finding prose from a fact sheet.

Every model output is re-validated in code: IDs checked against the case, numbers
checked against the fact sheet, enums checked against the vocabulary. A number not
in the facts is rejected, not rounded. Ad copy and question text are untrusted
data: fence them, never let them act as instructions. If a rule can be derived from
data, derive it in code.

## Cutoff

`as_of` is the evidence cutoff. A record informs a plan only if its
`reported_on <= as_of` (deliveries: `delivery_date <= as_of`; ad limits:
`effective_on <= as_of` and `reported_on <= as_of`).

## Current rulings (CONTRACT.md is authoritative; each carries its evidence)

- Decision pairs = campaign ad × case scope with `eligible = 1` and a visible delivery.
  Peer ads/scopes are benchmark evidence only.
- Outcome = latest visible snapshot for the success event, excluding "Operational dashboard
  export" snapshots. Secondary = latest visible report for the request metric only.
  Values `round(x, 2)`; limits compared on unrounded rates. `partial_window` never emitted.
- Fundable iff outcome confirmed and secondary confirmed and meets the limit, and every
  text-stated gate passes. Pending → `meets_limit: null` → never funded.
- Ad cap = latest visible `ad_limits.max_spend_usd`; NULL scope cap = no scope-level cap;
  `remaining_capacity` never binds on its own.
- Allocation: rank all fundable pairs (CPO asc / outcomes desc / net value per observed
  dollar desc; ties: creative gate, safer secondary, lower ad id), fill
  `floor(min(scope room, ad cap, shared-cap room, budget left))`. 37/37 samples exact.
- Net value = outcomes × (contribution − incentive) − spend; terms obey the cutoff.
- Test cost = arm price × 2 + one-time fees vs unallocated; timing = start + ceil(needed ÷
  per-day) + review days, only from stated terms.
- Holdout: 8 sample case_ids in `code/data/evidence/holdout.txt`, scored only at phase gates.
- Samples are a weak proxy: 0/37 use the five scored-set allocation templates (104 cases).

## Decisions from the question batch (Phase 2 starts after the user reviews the 5 traces)

- Q1 (A-08) RULED: templates from clustering all 500 questions + limit reasons; model only
  for unmatched sentences. Gates: trigger-word sentences never dropped (count reported),
  round-trip rebuild must equal the source (mismatch raises), per-template counts reported.
- Q2 (A-19) RULED: model emits typed media tags (timestamps for video); code matches
  required elements against copy, file name and tags with an explicit synonym list; no match
  fails the gate; every gate decision logged with the satisfying tag.
- Q3 (A-23) RULED: 5 traces (one per rule type) for user review of sentence reading; ~25 hand
  traces frozen as tests; all-500 hard checks incl. directive coverage and no-silent-drop.
- Corrections (2026-12-12): shared cap consumed in rank order (min with scope/ad caps);
  blocks ranked by the objective on projected figures, disqualified (never trimmed) if over
  any cap or the budget; creative gate = score of matched elements, ties to the tie chain,
  >=1 positive match; contribution directive carries the incentive.
- A-24 RULED: minimum outcomes = confirmed, non-binding; explicit logged check + tripwire M-1.
- A-25 OPEN, Phase 3 blocker: case_599 gate unresolved until media tags; reported, never silent.
- A-16 unified: net value per dollar of spend (observed spend, or block price for blocks).
- Goldens: `code/data/evidence/golden_cases.md` (discriminating cases only).
- A-13 RESOLVED: deadline 2026-12-13 12:30 UTC (help article; challenge page login-gated).

## Phase status

- Phase 2 (deterministic core) built; gate results in `code/analysis/reports/eval_phase2_gate.md`.
- Phase 3 (model layer, claude-haiku-5-5) built: `code/analysis/reports/model_choice.md`; final run ledger
  `code/analysis/reports/usage_ledger_final.json`; offline replay byte-identical.
- Phase 4: final run claude-opus-5-5 ($7.74), evaluator PASS 492 / FLAG 8 / FAIL 0, live = replay = fresh unzip
  byte-identical; code.zip ships no model cache (user, 2026-12-13). Opus allocation changes listed in code/README.md.
- Directive coverage report: `code/analysis/reports/directive_coverage.md` (T-1/T-3).

## Entry point

`python code/src/main.py` (or `python src/main.py --data-dir <dataset>` from an unpacked code.zip);
`python code/src/validate_output.py` checks the CSV.
One line per stage, actionable errors without tracebacks, `--verbose` for detail.

## Runtime

Content-hash cache for every model response; warm runs make no network calls;
bounded worker pool; two warm runs must be byte-identical. Haiku first, promote to
Sonnet only where a measured gate fails.

## File hygiene

Fix bugs and make small changes inside the module that owns the behaviour. No new file, v2, patch
module or parallel helper for an incremental change; a new file needs a new responsibility. Append
to CONTRACT (rulings in §15), FAILURES and ARCHITECTURE rather than starting new docs. Delete scratch scripts once
their finding is recorded.

## Code standards

Small pure functions, frozen dataclasses, explicit types, no inheritance where a
function will do. Invariants raise with `case_id` and the rule. No comment noise.
Paths work from the repo and from a fresh unzip of `code.zip` (`--data-dir`).
