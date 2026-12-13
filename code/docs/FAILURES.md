# FAILURES.md

Append-only. Each entry: incorrect behavior → root cause → fix → measured effect.

## F-001 — media_path assertion fired on 6 ads (2026-12-12, Phase 1)

- Incorrect behavior: `data_audit.py` check "media_path files exist" failed for ad_33, ad_36, ad_103, ad_104, ad_106, ad_153.
- Root cause: `ads.media_path` holds several newline-separated files for carousel ads (8, 3, 3 images); the loader treated it as one path.
- Fix: `io_dataset.Ad.media_paths: tuple[str, ...]` split on newlines; the check iterates every path.
- Measured effect: all media references resolve; report now lists carousel and text-only ad counts.

## F-002 — Assumed every net_value request carries outcome_value_usd (2026-12-12, Phase 1)

- Incorrect behavior: check "net_value outcome value present in CSV" failed for 16 scored cases.
- Root cause: wrong premise from the samples (both sample net_value rows have the value). In 16 scored cases the per-outcome contribution is stated in the question text (with its own publish/effective date) or in `ad_limits.reason`.
- Fix: check rewritten to assert the terms exist in text or a case ad-limit reason; ruling tracked as A-01/A-17.
- Measured effect: 16/16 have locatable terms.

## F-003 — Assumed case secondary reports use only the request metric (2026-12-12, Phase 1)

- Incorrect behavior: check failed for 10 cases (e.g. case_76 also has `rejected_eligible_area_claim_rate`).
- Root cause: some cases carry a second audit metric alongside the request's secondary metric.
- Fix: the check now asserts the request metric is present in every case; extra metrics are listed in the profile. Metrics code filters on `R.secondary_metric` (A-07).
- Measured effect: 40/40 → 39/39 checks after consolidation, all passing.

## F-004 — Over-escaped regex from a scripted edit (2026-12-12, Phase 1)

- Incorrect behavior: the rewritten contribution-terms check still failed 16/16.
- Root cause: the edit wrote `\\$\\d` inside a raw string (literal backslash, then end-anchor `$`), which can never match.
- Fix: pattern corrected to `contribution[^.]*\$\d`.
- Measured effect: 39/39 checks pass.

## F-005 — Compact-JSON observation false negative (2026-12-12, Phase 1)

- Incorrect behavior: the convention audit first reported only 17/37 sample rows as compact JSON.
- Root cause: the check also required `", "` to be absent from the re-serialized JSON, which fails on any prose string that contains a comma and space.
- Fix: compare the raw cell with `json.dumps(..., separators=(",", ":"), ensure_ascii=False)` only.
- Measured effect: 37/37 sample rows are compact.

## F-006 — Exploratory probe overstated capacity binding (2026-12-12, Phase 1, scratch script only)

- Incorrect behavior: a scratch probe reported `remaining_capacity` would bind in 17/17 scored rows.
- Root cause: `max_spend or 1e9` turned a $0 cap into 1e9.
- Fix: explicit zero-cap branch.
- Measured effect: all 17 are $0-cap stops; capacity never binds independently (A-02 resolved). No committed code was affected.

## F-007 — Proposed "latest outcome snapshot wins" was wrong for 2 cases (2026-12-12, verification pass)

- Incorrect behavior: A-05 as proposed would have used a 27-count "Operational dashboard export" over the signed 23- and 13-count reconciliations in case_164 and case_323.
- Root cause: the rule was generalized from snapshot titles without listing every distinct measurement definition.
- Fix: snapshots whose definition starts with "Operational dashboard export" are excluded before taking the latest (CONTRACT §3); the reference rule applies it.
- Measured effect: samples unchanged at 37/37; 2 scored deliveries now read the signed count.

## F-008 — Reference rule contradicted a proposed ruling (2026-12-12, verification pass)

- Incorrect behavior: `convention_audit.reference_allocation` treated a NULL scope cap as $0 while the A-04 ruling proposed "no scope cap"; the family table reported "books nothing in 6/20" block cases on that basis.
- Root cause: the audit was written before the ruling and not re-synced.
- Fix: NULL cap = no scope cap in the reference rule; block-family impact text corrected; shared-cap overspend recount 9/18 (was 7/18).
- Measured effect: samples unchanged at 37/37.

## F-009 — Phase 1 omitted the requirement matrix the plan promised (2026-12-12, verification pass)

- Incorrect behavior: the approved plan listed a requirement→output-column matrix for Phase 1; it was not built.
- Root cause: the convention audit absorbed the time; the plan item was not checked off against the deliverable list.
- Fix: a requirement map (since folded into CONTRACT.md) mapped every statement rule and deliverable to a home; five rules had none (funnel numbers, language comparisons, timestamp bounds, segment-vs-outcome use, new-creative briefs, plus status vocabulary) and now do.
- Measured effect: every row in the requirement map had a home or an ASKED question.

## F-010 — A-06 ruled from a partial reading of case_189 (2026-12-13, Phase 2)

- Incorrect behavior: A-06 said to use the latest snapshot that has a value when the latest secondary snapshot is pending.
- Root cause: the ruling quoted one sentence ("use its latest published snapshot even if reconciliation is pending") and missed the next one ("If the latest audit is pending, defer that ad and use the settled eligible alternative if available"), which the directive model queue surfaced.
- Fix: A-06 reverts to the default rule (latest snapshot governs; pending is not fundable). CONTRACT §3 corrected.
- Measured effect: no code had implemented the wrong reading.

## F-011 — Some frozen goldens did not discriminate against our own tie chain (2026-12-13, Phase 2)

- Incorrect behavior: case_304, case_326, case_516 (creative gate) and case_296 (contribution) were frozen as discriminating, but solving them with the directive removed gives the same allocation, because the A-09 tie chain (safer secondary rate) already picks that ad.
- Root cause: "discriminating" was measured against ad-id ordering, not against the real solver with the directive switched off.
- Fix: rule_type_audit.py now defines discriminating as "solve without the directive gives a different allocation"; those four were replaced with case_171, case_267, case_610 and case_158.
- Measured effect: every golden fails if its directive is ignored (shared cap 9/18, blocks 20/20, gate 10/20, contribution 12/16 discriminating).

## F-012 — "Discriminating" compared internal binding labels, not plans (2026-12-13, Phase 2 audit)

- Incorrect behavior: rule_type_audit.py and the golden test reported case_282 and case_346 as discriminating for the block rule, and block discrimination as 20/20, although both cases fund the same ad, scope and amount with the block rule removed.
- Root cause: the comparison used `Allocation` objects, whose `binding` label ("indivisible block price" vs "ad limit") differs even when the plan is identical.
- Fix: both compare sorted (ad, scope, amount) only; case_282 and case_346 replaced by case_247 and case_477.
- Measured effect: block discrimination is 11/20; all 20 goldens discriminate under the corrected comparison.

## F-013 — Test price read from the wrong field (2026-12-13, Phase 2 audit)

- Incorrect behavior: after adding case_637's template ("…the {text}…against the {usd}-per-arm minimum"), the full run crashed: "could not convert string to float: 'verification-message test'".
- Root cause: `read_case` took the first parsed value as the price, which is only correct when the dollar amount is the first field.
- Fix: price and fee come from the typed `usd` fields only (`_amounts`).
- Measured effect: case_637 parses $25 per arm; dev "proposed cost fields" 1.000.

## F-014 — Decision logic inside the parser and a validator sharing solver code (2026-12-13, Phase 2 audit)

- Incorrect behavior: directives.read_case applied the cutoff to text-stated terms and picked the latest shared-cap amount (decision logic in the parser). validate.py imported decision_pairs, ad_cap, scope_cap, pair_metrics and meets from the solver's modules, so one bug there would pass both checks.
- Root cause: convenience reuse during the Phase 2 build.
- Fix: directives returns raw dated terms; eligibility.effective_terms applies the cutoff; SolveResult carries the resolved terms. validate.py re-derives eligibility, caps, pooled metrics and the limit test itself; only the text parser and the JSON formatter are shared. Tests assert neither module imports decision modules.
- Measured effect: output.csv unchanged except the intended fixes below; 42 tests pass.

## F-015 — Placeholder and status gaps against output_json.md (2026-12-13, Phase 2 audit)

- Incorrect behavior: cost per outcome over zero confirmed outcomes was reported `confirmed` with a null value (10 rows); `result_date` was emitted when no use-by date was given; three deadline cases (case_50, case_88, case_433) wrote no proposed test.
- Root cause: status vocabulary not applied to a zero denominator; timing emitted unconditionally; the test trigger missed "price the test"/"report by" phrasing.
- Fix: status `unavailable` for a zero denominator; timing fields only with a use-by date, with `fits_deadline: null` when it cannot be established; a stated test price or use-by date counts as a test request; case_433's quote choice follows its own rule (largest feasible slot that settles by the date).
- Measured effect: case_50 and case_88 fit by January 31; case_433 books the accelerated slot ($22, settles February 25).

## F-016 — Phase 3 build failures (2026-12-13)

- API rejected a nullable enum in the question schema (400). Operator became a plain enum with "none". The rejected call was missing from the ledger, so API status errors are now recorded before raising.
- The media check capped every tag at 120 characters and rejected an exactly copied on-screen caption; on-screen text lines may be up to 400.
- A `--deterministic --out` comparison run overwrote code/data/traces; traces are now written only with the default output.
- Cached replays recorded one attempt; cache records now store every attempt and replays re-record them.
- Gate 1 first pass: Haiku 28/30, Sonnet 27/30 because three kind definitions were loose (contribution_terms, shared_cap, secondary_gate); tightened in prompts/question_system.md, then both 30/30.

## F-017 — Placement-note matching first too strict, then too loose (2026-12-13)

- Incorrect behavior: exact all-words matching left 29 cases funding nothing; half-word matching of exclusions then knocked out both ads on one shared word ("checkout", "white", "workflow"); an all-medium element ("caption") could never match; the requirement model listed an ordering condition ("before introducing any build workflow") as an exclusion.
- Fix: required elements need half their content words, exclusions need all; medium words are ignored; language-named elements use copy-language detection; the requirement prompt states that ordering and "does not establish" sentences exclude nothing.
- Measured effect: 12 cases change versus the deterministic plan; 7 fund nothing because no candidate shows the required element (listed as open dependencies); 5 switch to the ad that shows it (case_75, case_86, case_103, case_246, case_397); case_455 funds the Telugu-copy ad.

## F-018 — Third creative-matching error, and gaps found in the Phase 3 verification (2026-12-13)

- Incorrect behavior: (1) the absolute half-of-words threshold rejected the single word that separates candidates ("silver", "black", "calendar"), zeroing five cases; (2) a file name counted as something viewers see ("training caption" matched case_71 through the file name); (3) a lower-scoring candidate took leftover budget in the same scope (case_625); (4) the fixed booking options in case_293/case_442 were labelled by the model but never planned; (5) writer prompts carried ad copy unfenced inside FACTS; (6) peer ad copy never reached the writer (case_33); (7) the ledger did not record why attempts failed.
- Root cause: rules tuned on the outcomes being reviewed instead of on what the requirement discriminates; option sentences routed to the model with no deterministic consumer.
- Fix: comparative matching (CONTRACT §14), viewer-visible sources only for notes, highest score wins, served-window tags, deterministic option chooser, fenced client and peer copy, error text in the ledger.
- Measured effect (offline, allocations only): 16 cases differ from the Phase 3 output; every change is justified per case in the turn report and the traces. Writer prose for the changed cases cannot be regenerated offline.

## F-019 — Defects found by the Opus run (2026-12-13)

- Comparative matching had dropped the media-type check, so "still" counted as unmatched and golden case_610 flipped
  under Opus tags. Fixed in `eligibility.overlap` (media type from the file extension).
- A language-named placement element (Telugu body copy, case_455) could be outscored by another candidate matching a
  different element. Now only copy written in that language meets it, and missing it excludes the ad.
- Two placement-note phrasings were unmatched: "The {text} must stay unchanged." (info) and "Keep {text} and show
  {text} in the video itself." (requirement), case_236.
- The run ledger was written only after planning, so a run stopped by an API error left no record. Now written in a
  `finally`.
- A model copy edit was rendered in the model's key order, so the live run and replays differed only in JSON key
  order (49 rows). Rendered in fixed key order now; live, replay and fresh-unzip outputs are byte-identical.
- The evaluator's judge failed calibration (6/10) because it lacked market names, caps, ad limits and recorded
  exclusions, and reported "consistent" notes as issues. Inputs completed; a flag needs a listed issue. 10/10.
- The first live Opus run stopped on the API account's credit balance (not the spend cap); resumed from cache.
