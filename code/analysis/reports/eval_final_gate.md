Scored on all 37 samples incl. holdout

| check | ours (matched/compared) | baseline | regression |
|---|---|---|---|
| allocations_json: exact | 37/37 (1.000) | 0.162 |  |
| unallocated_budget_usd: exact | 37/37 (1.000) | 0.865 |  |
| decision_metrics_json: row set | 37/37 (1.000) | 0.000 |  |
| decision_metrics_json: primary.name | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: primary.unit | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: primary.value | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: primary.status | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.name | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.unit | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.value | 270/270 (1.000) | 0.237 |  |
| decision_metrics_json: secondary.status | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.operator | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.limit | 270/270 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.meets_limit | 270/270 (1.000) | 0.237 |  |
| comparisons_json: statuses | 37/37 (1.000) | 0.811 |  |
| comparisons_json: analyzed comparison_id | 2/2 (1.000) | 0.000 |  |
| comparisons_json: analyzed arms | 2/2 (1.000) | 0.000 |  |
| comparisons_json: proposed present | 7/7 (1.000) | 0.000 |  |
| comparisons_json: proposed comparison_id | 7/7 (1.000) | 0.000 |  |
| creative_recommendations_json: presence | 36/37 (0.973) | 0.811 |  |
| creative_recommendations_json: ad_variant_id | 5/7 (0.714) | 0.000 |  |
| creative_recommendations_json: video timestamp | 1/1 (1.000) | 0.000 |  |
| evidence_refs_json: source_id recall | 705/752 (0.938) | 0.000 |  |
| evidence_refs_json: source_id precision | 705/710 (0.993) | n/a (nothing to compare) |  |
| all columns: contract valid | 37/37 (1.000) | 0.162 |  |
| decision_metrics_json: spend_usd | 266/266 (1.000) | 0.000 |  |
| decision_metrics_json: qualifying_outcomes | 266/266 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.numerator | 4/4 (1.000) | 0.000 |  |
| decision_metrics_json: secondary.denominator | 4/4 (1.000) | 0.000 |  |
| comparisons_json: proposed estimated_cost_usd | 2/2 (1.000) | 0.000 |  |
| comparisons_json: proposed available_for_test_usd | 2/2 (1.000) | 0.000 |  |
| comparisons_json: proposed fits_budget | 2/2 (1.000) | 0.000 |  |

Not scorable until Phase 3 writes prose: rationale (prose); comparisons_json: finding, varied, held_fixed, decision_rule wording; creative_recommendations_json: element, proposed_change, reason wording; evidence_refs_json: detail wording.

Holdout only (8): creative_recommendations_json: presence 7/8; evidence_refs_json: source_id recall 132/144; creative_recommendations_json: ad_variant_id 2/3 (all other checks full)

Directive extraction vs hand labels: 39/39 queued sample sentences labelled correctly
Prose number check: 37/37 rows written by the model passed (a failing row raises).
