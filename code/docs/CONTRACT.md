# CONTRACT.md — decision contract

Plan of record for the runtime. Each rule is tagged:

- **[STATEMENT]** from `problem_statement.md` / `dataset/output_json.md` / `SUBMISSION.md`;
- **[MEASURED n/N]** reproduced on the worked samples or counted in the data by `analysis/*_audit.py`;
- **[RULED]** decided where samples are silent; evidence and the ruling id (§15) are given;
- **[PENDING Qn]** waits on a user decision.

**[ASSERT]** = runtime invariant that raises with `case_id` and the rule id. Nothing warns.

Vocabulary: `R` = request row, `V` = case view (`io_dataset.case_view`), `B` = `R.budget_usd`,
pair = (campaign ad, case scope).

Sample score is a **weak proxy** for scored accuracy: the 37 samples contain none of the five scored-set allocation
templates (104 scored cases, §8). Phase gates therefore add template goldens and whole-run invariants (§10).

## 1. Output schema

Header, exact order **[STATEMENT]**:
`case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale`

- 500 rows, one per scored `case_id`, in `marketing_requests.csv` order. UTF-8, LF. **[ASSERT C-1]**
- Every `_json` cell is a compact (`separators=(",", ":")`, `ensure_ascii=False`) array of objects; `[]` if empty. **[STATEMENT; MEASURED 37/37 samples compact]**
- `null` = pending/undefined; `0` = measured zero. **[STATEMENT]**

| column | format [MEASURED, convention audit §E] |
|---|---|
| `allocations_json` | `{"ad_variant_id","scope":{"scope_id"},"allocation_usd":int}` (59/59 int) |
| `unallocated_budget_usd` | integer text when integral (37/37) |
| `decision_metrics_json` | keys `ad_variant_id, scope, spend_usd, qualifying_outcomes, primary, secondary` (266/270) |
| `primary` | `name, unit, value, status`; CPO and net value `round(x, 2)` float; outcome count int |
| `secondary` | `name, unit, value, status, limit, operator, meets_limit`; value `round(100·num/den, 2)`; `numerator, denominator` after `value` when the request asks for counts |
| `comparisons_json` | analyzed: `status, comparison_id, arms, varied, held_fixed, finding`; proposed: `…, estimated_cost_usd, available_for_test_usd, fits_budget, [fits_deadline], decision_rule` |
| `creative_recommendations_json` | `ad_variant_id, element, reference, proposed_change, reason, source_id` |
| `evidence_refs_json` | `source_id, detail` |

Array row order is not significant in the samples (shuffled); we emit scope id, then ad id, numeric order. **[RULED A-14]**

## 2. Cutoff [STATEMENT; MEASURED: ablation 31/37 without it]

A record is visible iff `reported_on <= R.as_of` (deliveries: `delivery_date <= as_of`; ad limits: also
`effective_on <= as_of`). Terms stated in question text or `ad_limits.reason` with a "published and effective on"
date obey the same rule. **[RULED A-17]** **[ASSERT X-1]** no invisible record id appears in any output cell.

## 3. Metrics per pair [MEASURED 270/270 rows on every field]

- Deliveries: visible deliveries of the ad in the scope, pooled.
- Outcome per delivery: the latest visible `outcome`-stage snapshot for `R.success_event`, **excluding** snapshots whose
  `measurement_definition` starts with "Operational dashboard export" (2 rows; they include repeat submissions and the
  questions say they only "help explain demand"). Count NULL ⇒ `pending`; none ⇒ `unavailable`. **[RULED A-05: 114
  multi-snapshot deliveries; 111 of the latest are "Final…"/"Signed review replacing…"]**
- Secondary per delivery: the latest visible report for `R.secondary_metric` only; other metrics are evidence. NULL
  numerator ⇒ `pending`. **[RULED A-07]** In `case_189` the question itself says to defer an ad whose latest audit is pending, which is the default rule. **[RULED A-06, corrected F-010]**
- `cost_per_outcome = spend / outcomes`; `max_confirmed_outcomes = outcomes`;
  `net_value = outcomes · (value − incentive) − spend` with value from the CSV, else from visible dated contribution terms
  (§8). **[RULED A-01; the block questions state this formula verbatim]**
- `meets_limit`: `pct <= limit` / `pct >= limit` per operator on the unrounded rate; `null` unless confirmed.
- Statuses: `confirmed`, `pending`, `unavailable`; `projected` only for values computed from a formula the request states
  (§8); `partial_window` is never emitted — every confirmed secondary report in the data was published after its window
  closed (2116/2116). **[RULED A-21]**

## 4. Eligibility [MEASURED]

A pair is a **decision pair** iff the scope belongs to `R.case_id`, `eligible = 1`, the ad is `ad_source='campaign'`,
and the ad has a visible delivery in that scope (row set 37/37). A decision pair is **fundable** iff outcome status is
`confirmed`, `meets_limit is true`, scope room > 0, ad cap > 0, and it passes every applicable §8 gate.

- Pending secondary ⇒ `meets_limit: null` ⇒ never funded (64/64 pending rows, 0 funded). **[ASSERT E-1]**
- Peer scopes and peer ads are never funded (0/59); peer data is benchmark evidence only. **[ASSERT E-2]**
- Ad cap = `max_spend_usd` of the latest visible limit for the pair by `(effective_on, reported_on, limit_id)`.
  **[RULED A-03: 184 multi-limit pairs; the latest never describes itself as provisional; 170/184 earlier ones do]**
  `remaining_capacity` never binds on its own (all 17 scored capacity rows sit on $0 caps). **[RULED A-02]**
- Eligible scope with NULL `max_spend_usd` = no scope-level cap; ad caps, stated caps and the budget still bind.
  **[RULED A-04: 80 scored scopes, 62 carry ad caps, the rest sit in cases whose question asks where to spend]**

## 5. Allocation [MEASURED 37/37 exact]

1. Rank all fundable pairs across scopes: CPO ascending; outcomes descending; net value per dollar of spend descending
   (observed spend for rollout pairs, block price for blocks; A-16).
   Exact ties: creative gate (§8) first, then the safer secondary rate, then lower ad id number. **[RULED A-09]**
2. In order: `amount = floor(min(scope room, ad cap, shared-cap room, budget left))`; skip 0; decrement. A second ad
   fills a scope when the first ad's cap binds (`case_16`, `case_26`).
3. `unallocated_budget_usd = B − Σ amount` (rollout only). **[ASSERT A-1]** `0 <= Σ amount <= B`; each amount ≤ every
   cap that applies; every funded pair fundable.

Ablations: no secondary check 8/37; scope order instead of ranking 22/37; no ad limits 31/37; no cutoff 31/37.

## 6. Comparisons, tests and creative

- Analyzed: completed `ab_tests` visible at `as_of`, with recorded `comparison_id` and arm ids; each arm's primary
  and secondary with spend/outcomes or counts; pooled when an arm spans deliveries. Credit an element only when the
  comparison changed that element alone (`changed_element` names one change and `held_fixed` covers the rest). **[STATEMENT]**
- Language comparisons (18 arms): the finding states the copy language detected from the served copy and each arm's
  scope `language`; a mismatch between them voids the language claim. Detection is deterministic (script ranges and
  stopword lists). **[RULED A-22]**
- Proposed: `comparison_id: null`, short arm names, `varied`, `held_fixed`, `decision_rule` naming the primary and
  secondary result that would switch. **[STATEMENT]**
- Cost: `estimated_cost_usd = arm price × 2 + one-time fees`; `available_for_test_usd = unallocated`;
  `fits_budget = estimated <= available` (2/2). **[MEASURED]**
- Timing, only when a use-by date is given: `delivery_days = ceil(required per arm / assignable per arm per day)`;
  `result_date = start + delivery_days + review_days` (start = day zero); `fits_deadline = result_date <= use-by`.
  Prices, counts and days come from the question or the visible `ad_limits.reason` and are never invented.
  **[RULED A-10: the terms are stated verbatim, e.g. ad-limit_10]**
- Video timestamps: `mm:ss–mm:ss` from `video_segment_metrics` ms bounds, measured from the start of the linked
  original video; window bounds are always given. Segment engagement can motivate a test, never an allocation. **[STATEMENT]**
- New creative (no base ad): `ad_variant_id: null`; the brief names scene, copy line and CTA, each citing a source in
  `evidence_refs_json`. **[STATEMENT]**
- Peer benchmark only when goal (outcome definition), audience and window are comparable; otherwise an idea only.
  **[RULED A-11]** `delivery_X` named as a "reference extract" is evidence, never funded unless it is a fundable pair.
  **[RULED A-18]**

## 7. Rationale object

One frozen `Rationale` per case is the single source of every column; prose is written last from it and every number
in the prose must appear in it. **[ASSERT R-1]**

## 8. Terms stated in text [RULED by user: A-08, A-19; evidence in analysis/reports/rule_type_audit.md]

Measured in the scored set only (0 samples). The same kinds of terms appear in `ad_limits.reason` (creative
requirements 88, blocks 40, contribution 20, shared 16, arm prices 10).

**Parsing:** deterministic templates first; the model reads only sentences no template matches, and its output is
checked against the sentence. Templates come from clustering all 500 question texts and all limit reasons.
**[ASSERT T-1]** every sentence containing a directive trigger word matches a template or is routed to the model; both
counts are reported; nothing is dropped. **[ASSERT T-2]** every extracted directive is rendered back into a sentence from
its parsed fields and must equal the normalized source sentence; a mismatch raises. **[REPORT T-3]** match count per
template, so a template matching suspiciously many or few cases is visible.

**Shared cap** (18 cases; changes the allocation in 9). The latest cap amount with a "published and effective on" date
<= `as_of` applies to the named ads together. It is consumed in objective rank order, never pro-rata: walking the §5
ranking, each pair gets `floor(min(scope room, own ad cap, shared-cap room if the ad is covered, budget left))`, and the
shared room shrinks by what each covered ad receives. Example `case_82`: cap $110 on ad_135+ad_136; rank by CPO puts
ad_135 first ($407.45 / 80 = $5.09) before ad_136 ($407.45 / 50 = $8.15); ad_135 takes its own $72 limit, ad_136
gets the remaining $38 (its own $53 limit no longer binds). **[ASSERT S-1]** Σ allocations over covered ads <= cap.

**Indivisible blocks** (20 cases; changes the allocation in 15). A block is the latest visible limit for a pair whose
reason marks it indivisible / a full booking; its price is that limit's `max_spend_usd`.
`projected = floor(price / historical spend × historical outcomes)` for that pair (the question states this formula).
Blocks are ranked by the request objective computed on projected figures: `max_confirmed_outcomes` → projected count
(desc); `cost_per_outcome` → price / projected (asc); `net_value` → `(projected × (contribution − incentive) − price) / price`
(desc; A-16 per dollar of spend), and net value must be > 0 ("leave the budget unallocated if neither offers positive net value"). At most one block is
booked when the question says so. A block whose secondary result does not pass is ineligible. **[ASSERT B-1]** a block
whose price exceeds the scope cap, its own ad limit, or the budget remaining is disqualified, never trimmed; a booked
block's allocation equals its price exactly. `case_63` is `max_confirmed_outcomes`: ad_28 $131 → 15 projected vs ad_29
$62 → 9; book ad_28 $131, $14 unallocated. For the 10 net-value block cases, objective order and projected-count order
disagree in 9.

**Creative gates** (20 question gates; limit-reason requirements are matched the same way). Required elements are
decomposed: a run of capitalized words (with a trailing number) is one named element ("Battle Royale", "AirPods Max 2"),
a hyphenated compound is one element, "A or B" is one element satisfied by either, "no X"/"without X" is a negated
element, and modality words (creative, copy, wording, visual, message) are dropped; "video"/"still" match the media type.
An element matches when all its word parts appear in the ad copy, CTA, media file name, or a model media tag (Phase 3),
after the explicit synonym list in `code/config/creative_synonyms.json`. Each candidate's score = matched elements. The
highest score wins; equal scores fall through to the tie-break chain (objective rank, safer secondary, lower ad id).
**[ASSERT G-1]** an ad is fundable under a gate only with at least one matched positive element; a satisfied negation
adds to the score but cannot qualify an ad on its own. One unmatched element never removes an ad that matches others.
**[TRACE G-2]** every gate case logs matched and unmatched elements per candidate. `case_61`: ad_64 scores 2
(football-season via file name, first-app-session via copy) vs ad_63 0, so ad_64 wins whether or not "explainer"
resolves (3–0 or 3–1).

**Contribution terms** (16 net-value cases without a CSV value). Terms come from the question (6 cases, dated, cutoff
applies) or a visible limit reason (10). The directive carries `contribution` per ad and `incentive =
R.incentive_cost_usd`; all 10 limit-reason cases carry an incentive, the 6 question cases carry none. Net value uses
A-01. The incentive changes net values but no pick in the data; the terms themselves change the pick in 7 cases
versus ad-id order.

**Minimum outcomes** (40 cases) **[RULED by user, A-24]**: the threshold applies to confirmed outcomes of the candidate
pair and never binds (N = smallest confirmed count − 2 in 40/40). It is still applied as an explicit check and logged per
case. **[ASSERT M-1]** tripwire: the run fails if any case has N above the smallest confirmed count among its candidates.

**Open dependency (A-25):** a gate where no candidate matches any positive element is reported as unresolved (trace,
validator report, run summary), not as a silent zero allocation. `case_599` is a Phase 3 blocker, re-checked once media
tags exist.

## 9. Model layer and runtime (adopted pattern, built in Phase 3)

- Split: retrieval (SQL over the case view, deterministic) → interpretation (model: directives for unmatched text,
  media descriptions, prose) → decision (deterministic §3–§6).
- Client: content-addressed cache, key = sha256 of canonical JSON {model, system, messages, schema, max_tokens,
  effort}; offline mode raises `CacheMissError`; warm runs make no network calls.
- Structured output via `output_config.format` JSON schema; schemas stay flat; every reply re-validated in code.
- Error taxonomy before retry: refusal (never retried), parse error (≤ 2 retries with the validation errors),
  transport (≤ 2 retries with backoff). Caps per call, per run and in USD, with a pre-flight check before paid calls.
- Untrusted question text and ad copy fenced with defanged delimiters.
- Usage ledger per call → `evaluation/usage_report.md`. Bounded worker pool across cases; output byte-identical across
  two warm runs. **[ASSERT RT-1]**

## 10. Phase gates beyond the samples

1. Sample allocations stay 37/37 and holdout is scored only at gates.
2. Template goldens [RULED by user, A-23]: only cases where the rule changes the allocation, listed in
   `code/data/evidence/golden_cases.md`, hand-checked and frozen as tests before the logic. A rule type with no discriminating
   case gets no golden, and that is stated.
3. Whole-run invariants on all 500: every §1, §4, §5 assertion; every stated cap respected; no invisible id cited; directive coverage and no silent drop (ASSERT T-1); round-trip equality (ASSERT T-2).
4. Parser coverage: every sentence of every question and limit reason is matched to a template or listed as unmatched.

## 11. Phase 2 implementation notes (appended 2026-12-13)

- Module map: `directives.py` (templates, T-1/T-2), `metrics.py` (§3), `eligibility.py` (§4, creative gate scoring),
  `solver.py` (§5, §8, invariants A-1/E-1/E-2/S-1/B-1/M-1), `comparisons.py` (§6), `rationale.py` (§7, traces),
  `render.py` + `writer.py` (§1), `validate.py` (independent contract check), `src/main.py` (entry point).
- `secondary.numerator`/`denominator` are emitted whenever the rate is confirmed, so every rate can be checked from its
  counts (OJ "the counts behind a rate"); samples show them in 4/270 rows.
- `varied`/`held_fixed` for completed comparisons are computed by diffing the two arms' served ads and scopes (copy,
  copy language, CTA, media, audience, audience language, market, placement, arm spend), because the recorded prose
  often says only "verify the treatment" and some arms carry an extra CTA difference. An element is credited only when
  exactly one field differs.
- A proposed test is written only when the question asks for one (request verb near test/comparison, or "two-arm",
  "testable", "what to test"); `result_date` is reported when the stated terms give a start date, per-arm volume,
  daily rate and review days. `fits_deadline` needs a use-by date, which so far appears only in queued sentences (Phase 3).
- Open dependencies are listed per case in the trace and counted in the run summary: limit-note creative requirements
  (41 cases) and the unresolved gate in case_599 (A-25).

## 12. Phase 2 audit corrections (appended 2026-12-13)

- `directives.py` parses only: it returns raw dated terms and never reads `as_of`. `eligibility.effective_terms` applies
  the cutoff (A-17) and picks the latest shared-cap amount; `SolveResult.terms` carries the resolved terms. Asserted by
  an AST test.
- `validate.py` re-derives eligibility, caps, pooled metrics and the limit test from the raw case view. It shares only
  the text parser (for the shared-cap check S-1) and the JSON formatter with the solver. Asserted by an AST test.
- Primary status is `unavailable` when cost per outcome has zero confirmed outcomes (output_json.md: "a denominator is
  zero").
- Proposed tests: a stated test price or use-by date counts as a test request. `result_date`, `use_by_date` and
  `fits_deadline` appear only when the request gives a use-by date; a value that cannot be established is `null`. With
  slot quotes (case_433) the slot is the largest feasible one that settles by the date ("largest feasible slot with a
  settled result by…"); `estimated_cost_usd` is that quote's stated total.
- Sample scorer compares, per field: allocations, unallocated budget, every decision_metrics field, comparison
  statuses, analyzed comparison ids and arms, proposed cost/feasibility fields, creative presence, ad id and video
  timestamp, evidence source-id recall and precision, contract validity. Not compared until Phase 3: rationale prose,
  finding/varied/held_fixed/decision_rule wording, creative wording, evidence detail wording.

## 13. Phase 3 model layer (appended 2026-12-13)

- Model: claude-haiku-5-5, the cheaper model passing all three gates on the samples (analysis/reports/model_choice.md).
- `llm/client.py`: cache key = sha256 of {model, system, schema, max_tokens, effort, parts}, with frames identified by
  file hash + timestamp rather than bytes. `--offline` raises on a miss. Each cache record stores every attempt; a
  replay re-records them, so the ledger of any run lists every call behind its output, failures included. Caps on paid
  calls and USD are checked before each paid call. The static system prompt carries the cache breakpoint; cache-read
  tokens are non-zero in every stage of the final run.
- `evidence/question.py` reads only questions with queued sentences. Every sentence the template parser matched must
  get a compatible kind, or the call fails and retries; a persistent disagreement raises. Second audit checks
  (`secondary_gate`) are applied only with a metric present in the case's reports and a limit printed in the sentence.
- `evidence/media.py`: each of the 88 files is described once as typed tags (objects, people, setting, on-screen
  text, CTA). Videos are sampled with ffmpeg at the video_segment_metrics boundaries; windows come from those rows.
  Placement notes are decomposed into required and excluded elements whose words must come from the note.
- Placement-note gate (A-19 extended to limit notes): only notes on the pair's latest visible limit apply. A required
  element matches when at least half of its content words appear in one source (copy, CTA, file name, one tag
  field); medium words such as caption, footage and artwork are ignored; an element naming a language matches the
  detected copy language. An excluded element must match all its words. A pair is fundable under a note only with at
  least one required match and no excluded match; matched counts add to the gate score. Every decision is in the
  trace (`placement_notes`).
- `evidence/writer.py`: rationale, findings and a copy edit (only when the request asks) are written from the plan's
  facts. Every number must appear in the facts; a copy-edit reference must be verbatim from that ad's copy; failing
  replies are retried and a persistent failure raises.

## 14. Phase 3 verification corrections (appended 2026-12-13)

- Creative matching is comparative among competing candidates (eligibility.compare_elements). A required element
  counts for the candidates showing the most of its content words (at least one); an excluded element counts against a
  candidate that shows all its words, or strictly more of them than every other candidate. Only what a viewer sees
  is evidence for a placement note (copy, CTA, media tags); file names count only for template question gates.
- Each pair is judged on its own latest note (plus creative requirements read from the question), compared with the
  other candidates in its scope.
- Highest score wins: under a gate or placement note, a candidate scoring below the best is not fundable, even when
  the best candidate is unfundable for another reason (the slot is not handed to a worse-matching creative).
- Media tags for an ad come only from frames inside the segments its deliveries actually served in the case
  (video_segment_metrics); all frames when no segment data exists.
- Fixed booking options stated in the question (case_293, case_442) are chosen deterministically: each option at most
  once, the bundle never with an overlapping standalone buy, within budget and caps, combined projected rate and any
  per-market cap; most orders, then least spend. "{place} has one {slot} slot left" books at most one pair.
- Writer: ad copy and the case's peer ad copy are fenced; a copy edit may cite a peer line as its source
  (`reference_source`, verified verbatim), and that ad is added to evidence_refs_json.
- Ledger records validation errors for every failed attempt; cache records keep them.

## 15. Rulings (folded from the former open-questions file, 2026-12-13)

One line per ruling; the A-xx ids used across the code, tests and reports point here.

| id | question | ruling |
|---|---|---|
| A-01 | Net value with an incentive, or no value in the CSV | `outcomes × (contribution − incentive) − spend`, terms under the cutoff (§3) |
| A-02 | Does `remaining_capacity` cap spend? | No; informational, `max_spend_usd` governs |
| A-03 | Several visible ad limits for one pair | Latest by `(effective_on, reported_on, limit_id)` |
| A-04 | Eligible scope with a NULL cap | No scope-level cap; other caps still bind |
| A-05 | Outcome snapshot revisions | Latest visible, excluding "Operational dashboard export" (F-007) |
| A-06 | Latest secondary pending, earlier confirmed | Latest governs; pending is not fundable (F-010) |
| A-07 | Secondary reports for another metric | Only the request's secondary metric decides |
| A-08 | Who reads constraints in question text and limit notes | Templates from clustering all 500 questions and notes; model only for unmatched sentences; no silent drop; rebuild must equal source (user, 2026-12-12) |
| A-09 | Exact primary ties | Creative gate, then safer secondary, then lower ad id |
| A-10 | Test timing source | Arithmetic from stated terms only; never invented |
| A-11 | Peer benchmark comparability | Comparable only if goal, audience and window match |
| A-12 | Agent trace format | One JSON per case in `code/data/traces/` |
| A-13 | Deadline | 2026-12-13 12:30 UTC; AI interview by 13:30 UTC (HackerRank help article) |
| A-14 | JSON key and row order | Dominant sample key order; rows by scope then ad id |
| A-15 | Rounding | `round(x, 2)`; limits compared on unrounded rates |
| A-16 | Net-value ranking basis | Net value per dollar: observed spend, or block price for blocks |
| A-17 | Cutoff for text-stated terms | Same rule as records (published and effective on or before `as_of`) |
| A-18 | "Reference extract" deliveries | Evidence only; never funded unless fundable |
| A-19 | Creative requirements | Model emits typed media tags; code matches elements via `code/config/creative_synonyms.json`; every gate decision logged; no match fails (user, 2026-12-12) |
| A-20 | Missing screenshots | Used the repository README instead |
| A-21 | When `partial_window` is used | Never emitted (2116/2116 confirmed reports published after the window) |
| A-22 | Language comparisons | Detect copy language in code; compare with the scope language |
| A-23 | Phase gates beyond the samples | One reviewed trace per rule type, ~20 frozen goldens, all-500 checks with coverage and no-silent-drop (user, 2026-12-12) |
| A-24 | "Require at least N confirmed outcomes before funding an unproven option" | Confirmed outcomes; non-binding on this data (N = smallest confirmed − 2 in 40/40); logged per case, tripwire M-1 fails the run if it ever binds (user, 2026-12-13) |
| A-25 | Creative gate where no candidate matches a positive element (case_599) | Comparative matching; funds ad_58 (F-018) |
| A-26 | Fixed booking options in the question (case_293, case_442) | Deterministic option chooser (§14) |
| A-27 | Requirement no tag can show ("works without sound", case_237) | Funds only on a visible match; otherwise unallocated with an open dependency |

