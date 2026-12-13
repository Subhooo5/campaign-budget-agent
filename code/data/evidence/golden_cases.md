# Golden cases — discriminating hand traces for the scored-only rule types

Each case is chosen because the rule changes the allocation: solving the same case with that directive removed
(analysis/rule_type_audit.py) gives a different answer, so an implementation that ignores or misreads the rule fails it. Expected allocations follow CONTRACT §8 and are hand-checked before being frozen as tests in Phase 2.
Source: `analysis/reports/rule_type_audit.md`. Format: `ad@scope $amount`.

## Shared cap (9 discriminating of 18)

| case | why it discriminates | expected |
|---|---|---|
| case_82 | $110 cap binds; ad_135 ranks first ($5.09 vs $8.15) | ad_135@scope_1381 $72, ad_136@scope_1382 $38 |
| case_207 | $105 cap binds | ad_131@scope_1394 $70, ad_132@scope_1395 $35 |
| case_333 | rank order ≠ ad-id order: ad_72 ($5.21) is consumed before ad_71 | ad_72@scope_1413 $85, ad_71@scope_1414 $50 |
| case_375 | $130 cap binds | ad_113@scope_1415 $82, ad_114@scope_1416 $48 |
| case_523 | $105 cap binds | ad_85@scope_1439 $70, ad_86@scope_1440 $35 |

## Indivisible blocks (11 discriminating of 20)

| case | why it discriminates | expected |
|---|---|---|
| case_63 | outcomes objective; without the block rule the budget splits $83 + $62 | ad_28@scope_345 $131 |
| case_197 | larger block wins on projected count (32 vs 20); without the rule the budget splits | ad_76@scope_417 $142 |
| case_247 | one block only (17 vs 12 projected); without the rule ad_131 $53 + ad_132 $67 | ad_132@scope_451 $107 |
| case_477 | one block only (18 vs 12 projected); without the rule ad_12 $73 + ad_13 $57 | ad_12@scope_568 $116 |
| case_470 | both blocks have negative net value → book nothing; without the rule ad_101 gets $135 | nothing ($135 unallocated) |

Replaced (F-012): case_282 and case_346 give the same plan without the block rule; their pick comes from the
contribution terms, which the contribution goldens already cover.

## Creative gate (10 discriminating of 20)

| case | why it discriminates | expected |
|---|---|---|
| case_61 | ad_64 scores 2 vs 0; without the gate the tie chain funds ad_63 | ad_64@scope_1087 $140 |
| case_171 | ad_68 matches weekend + retailer + multipack + video (4 vs 3) | ad_68@scope_1151 $145 |
| case_267 | ad_47 matches cost, capacity, sizing, guide (4 vs 1) | ad_47@scope_1194 $120 |
| case_452 | ad_72 matches Parbhani, participating, parlour (3 vs 1); funds a different scope | ad_72@scope_1297 $150 |
| case_610 | ad_123 matches Coastal Collection, open-ear, earbuds, still (4 vs 1) | ad_123@scope_1369 $155 |

Replaced after the definition was tightened (F-011): case_304, case_326 and case_516 fund the same ad without the gate
(the tie chain already picks it), so they do not discriminate. Not frozen: case_599 (A-25, awaits media tags).

## Contribution terms (12 discriminating of 16)

| case | why it discriminates | expected |
|---|---|---|
| case_158 | question terms ($22 vs $25) make ad_123 lead; without them the tie chain funds ad_124 | ad_123@scope_1387 $155 |
| case_532 | question terms reverse the ad-id order | ad_11@scope_1441 $125 |
| case_569 | question terms reverse the ad-id order | ad_51@scope_1444 $125 |
| case_291 | limit-reason terms + $0.65 incentive; block net value picks ad_128 | ad_128@scope_475 $160 |
| case_343 | limit-reason terms + $0.80 incentive; block net value picks ad_82 | ad_82@scope_500 $160 |

The incentive changes net values but no pick in the data, so no golden isolates it. case_296 was dropped (F-011).

## Minimum outcomes

No golden: under the adopted reading (A-24, confirmed outcomes) the threshold binds in 0 of 40 cases, so no case
discriminates. The rule is still applied and logged per case, with tripwire M-1.
