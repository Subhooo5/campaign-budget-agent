# Data audit

39/39 checks pass.

| status | check | detail |
|---|---|---|
| PASS | row count requests_scored == 500 | actual 500 |
| PASS | row count requests_sample == 37 | actual 37 |
| PASS | row count briefs == 30 | actual 30 |
| PASS | row count ads == 221 | actual 221 |
| PASS | row count case_scopes == 1239 | actual 1239 |
| PASS | row count delivery_report == 2155 | actual 2155 |
| PASS | row count outcome_reports == 4571 | actual 4571 |
| PASS | row count secondary_reports == 2193 | actual 2193 |
| PASS | row count ad_limits == 792 | actual 792 |
| PASS | row count ab_tests == 210 | actual 210 |
| PASS | row count video_segment_metrics == 594 | actual 594 |
| PASS | case_id unique across scored+sample |  |
| PASS | every request campaign has a brief |  |
| PASS | every request has >=1 case scope |  |
| PASS | scope.case_id references a request |  |
| PASS | delivery.scope_id exists |  |
| PASS | delivery.ad_id exists |  |
| PASS | outcome.delivery_id exists |  |
| PASS | secondary.delivery_id exists |  |
| PASS | segment.delivery_id exists |  |
| PASS | ab arm delivery_id exists |  |
| PASS | ad_limit scope and ad exist |  |
| PASS | every media path exists (newline-separated carousels split) |  |
| PASS | peer scope <=> eligible NULL and cap NULL |  |
| PASS | peer scopes carry only peer ads |  |
| PASS | case scopes carry only campaign ads |  |
| PASS | case-scope delivery ad belongs to the request campaign |  |
| PASS | ineligible case scope has NULL cap |  |
| PASS | no case-scope delivery dated after its case as_of |  |
| PASS | outcome pending <=> count NULL and settles_on set |  |
| PASS | secondary pending <=> numerator NULL and settles_on set |  |
| PASS | secondary denominator never NULL |  |
| PASS | every comparison has >= 2 arms |  |
| PASS | ad_limit (scope, ad, effective_on, reported_on) unique |  |
| PASS | budgets, scope caps and ad caps are whole dollars |  |
| PASS | ad_limit always has max_spend_usd |  |
| PASS | net_value without CSV value states contribution terms in the question or a limit visible at as_of |  |
| PASS | success_event has a visible outcome report in every case |  |
| PASS | request secondary_metric has a visible report in every case |  |

## Profile (facts, not assertions)

- Scored objectives: {'net_value': 52, 'cost_per_outcome': 418, 'max_confirmed_outcomes': 30}
- Scored secondary operators: {'<=': 490, '>=': 10}
- Scopes per scored case: {1: 44, 2: 355, 3: 92, 4: 9}
- Scope kind x cap: {('ineligible', 'NULL'): 468, ('eligible', '>0'): 617, ('eligible', '0'): 29, ('peer', 'NULL'): 45, ('eligible', 'NULL'): 80}
- Cases (scored+sample) with a record hidden by the cutoff: {'outcome': 53, 'secondary': 42, 'ad_limit': 142, 'segment': 0}
- Ads by source: {'campaign': 207, 'peer': 14}; media refs by suffix: {'.jpg': 148, '.mp4': 92}; carousel ads (>1 file): 6; text-only ads: 8
- Cases whose visible secondary reports include a metric other than the request's (10): ['case_189', 'case_209', 'case_349', 'case_358', 'case_380', 'case_382', 'case_389', 'case_429', 'case_431', 'case_76']
- Media files on disk: {'.jpg': 60, '.mp4': 28}
- Ad limits with remaining_capacity set: 18
- Comparisons: 98; video-segment deliveries: 270
- Scored rows with incentive_cost_usd: 10
