# Convention audit (37 worked plans)

## A. Sample arithmetic reproduction

| quantity | reproduced |
|---|---|
| unallocated == budget - sum(allocations) | 37/37 |
| spend_usd | 270/270 |
| qualifying_outcomes | 270/270 |
| primary.value | 270/270 |
| primary.status | 270/270 |
| secondary.value | 270/270 |
| secondary.status | 270/270 |
| secondary.meets_limit | 270/270 |
| secondary.limit/operator | 270/270 |
| secondary.numerator/denominator | 270/270 |
| available_for_test_usd == unallocated | 2/2 |
| fits_budget == (estimated <= available) | 2/2 |

Mismatches: none

## B. Phase-1 verification items

### 1. Pending secondary => meets_limit null, never funded
- Pending secondary rows: 64; with meets_limit null: 64; funded: 0.
- Funded pairs whose sample meets_limit is not true (counterexample search): 0/59.
- Verdict: VERIFIED.

### 2. Peer scopes never funded; peer data only as benchmark evidence
- Funded pairs outside the case's own scopes or on non-campaign ads: 0/59.
- Samples citing peer records in evidence_refs_json: 1 {'case_33': ['ad_91', 'delivery_736']}.
- Verdict: VERIFIED (peer citations appear only as evidence).

### 3. Whole-dollar allocations, floored against caps
- allocation_usd JSON types: {'int': 59}.
- What binds each sample allocation: {'ad cap': 6, 'scope cap': 44, 'budget remainder or shared scope room': 9}.
- All budgets, scope caps and ad caps are whole dollars (data_audit), so the floor is never exercised by the samples.
- Verdict: VERIFIED integer amounts; floor ruling is harmless but untested by samples.

### 4. decision_metrics_json row set
- Row set == campaign ad x eligible case scope with a visible delivery: 37/37 (mismatches: none).
- Ineligible-scope pairs are excluded; failing and pending pairs are included.
- Row order in the samples is not sorted by scope, ad or metric (shuffled); treated as not significant.

## C. Data-only allocation coverage (item 5)

Reference rule: for each campaign ad x eligible case scope with a visible delivery, fund only if the outcome is
confirmed and the secondary result is confirmed and meets the limit; outcome = latest visible snapshot that is not an
'Operational dashboard export'; NULL scope cap = no scope cap; ad cap = latest visible ad_limit; rank all
candidates by the objective (CPO asc; outcomes desc; net value per observed dollar desc); fill
floor(min(scope room, ad cap, budget left)).

**Exact allocation match: 37/37 samples.**
Misses: none, so no sample needs a question-text constraint.

Ablations (which parts of the rule carry weight):

| variant | exact matches |
|---|---|
| reference rule | 37/37 |
| ignore the as_of cutoff | 31/37 |
| ignore ad_limits | 31/37 |
| ignore the secondary limit | 8/37 |
| treat pending secondary as passing | 30/37 |
| rank net_value by total, not per dollar | 36/37 |
| rank cost_per_outcome by outcome count | 32/37 |
| no cross-scope ranking (scope order) | 22/37 |

## D. Scored-set question families (not covered by samples)

Sentence templates matched by regex over the 500 scored questions; a case can belong to several families.

| family | cases | kind | measured impact on the reference rule |
|---|---|---|---|
| reference_extract | 57 | evidence pointer |  |
| breakdown | 44 | explanation |  |
| min_outcomes | 40 | ALLOCATION: minimum outcome threshold | threshold changes the reference allocation in 0/40 |
| which_creative_next | 36 | plain allocation |  |
| deck_credits_creative | 34 | claim check |  |
| account_note_room | 34 | plain allocation |  |
| additional_spend | 34 | plain allocation |  |
| credit_single_edit | 30 | comparison attribution |  |
| ab_report_followup | 30 | comparison + proposed test |  |
| settled_zero_test | 20 | conditional test |  |
| placement_creative_req | 20 | ALLOCATION: creative content gate | funded scope has an exact primary tie broken only by the creative gate in 18/20 |
| peer_idea | 19 | peer benchmark |  |
| shared_cap | 18 | ALLOCATION: text-only shared cap | reference rule exceeds the stated shared cap in 9/18 |
| apply_edit_before_flight | 18 | test timing |  |
| split_two_markets | 16 | plain allocation |  |
| per_arm_media | 14 | test cost |  |
| where_next | 12 | plain allocation |  |
| block_booking | 20 | ALLOCATION: indivisible blocks + projection | reference rule books nothing in 0/20; ignores indivisibility and the projection formula in all |
| text_contribution_terms | 6 | ALLOCATION: dated value terms in text | net_value with no CSV outcome value: 16 (terms in question text or ad_limit reason) |

Unmatched (bespoke, sample-like) scored cases: 51.
Scored cases in at least one ALLOCATION family: 104.

## E. Numeric formatting and key order (item 6)

| observation | count |
|---|---|
| primary.value: float, 1 dp | 90 |
| primary.value: float, 2 dp | 170 |
| primary.value: int | 10 |
| sample rows whose JSON cells are already compact | 37 |
| secondary.limit: float | 262 |
| secondary.limit: int | 8 |
| secondary.value: NoneType | 64 |
| secondary.value: float, 1 dp | 51 |
| secondary.value: float, 2 dp | 155 |
| spend_usd: float | 262 |
| spend_usd: int | 4 |
| unallocated_budget_usd: int text | 37 |

Key orders seen (count):

- allocation (59): ad_variant_id, scope, allocation_usd
- decision_metric (266): ad_variant_id, scope, spend_usd, qualifying_outcomes, primary, secondary
- decision_metric (4): ad_variant_id, scope, primary, secondary
- primary (266): name, unit, value, status
- primary (4): name, value, unit, status
- secondary (262): name, unit, value, status, limit, operator, meets_limit
- secondary (4): name, value, unit, status, operator, limit, meets_limit
- secondary (4): name, unit, value, numerator, denominator, status, limit, operator, meets_limit
- creative (3): ad_variant_id, element, reference, proposed_change, reason, source_id
- creative (2): ad_variant_id, element, proposed_change
- creative (1): ad_variant_id, element, proposed_change, reference
- creative (1): ad_variant_id, element, reference, proposed_change, source_id, reason
- comparison (3): status, held_fixed, decision_rule, varied, comparison_id, arms
- comparison (2): status, comparison_id, arms, varied, held_fixed, decision_rule
- comparison (2): status, comparison_id, arms, varied, held_fixed, estimated_cost_usd, available_for_test_usd, fits_budget, decision_rule
- comparison (1): status, comparison_id, arms, varied, held_fixed, finding
- comparison (1): status, arms, held_fixed, comparison_id, varied, finding
- evidence (752): source_id, detail

## F. Holdout

Pinned (scored only at phase gates): case_04, case_13, case_20, case_26, case_27, case_32, case_34, case_637.
