# Rule-type audit (scored set)

Discriminating = solving without the directive changes the allocation.

## Shared cap

| case | cap | ranking (rank key, ad) | without the cap | with the cap |
|---|---|---|---|---|
| case_82 | $110 on ad_135+ad_136 | 5.09 ad_135; 8.15 ad_136 | ad_135@scope_1381 $72, ad_136@scope_1382 $53 | ad_135@scope_1381 $72, ad_136@scope_1382 $38 |
| case_143 | $145 on ad_113+ad_114 | 6.08 ad_113; 9.40 ad_114 | ad_113@scope_1385 $82, ad_114@scope_1386 $63 | ad_113@scope_1385 $82, ad_114@scope_1386 $63 |
| case_165 | $125 on ad_135+ad_136 | 4.56 ad_135; 7.30 ad_136 | ad_135@scope_1388 $72, ad_136@scope_1389 $53 | ad_135@scope_1388 $72, ad_136@scope_1389 $53 |
| case_207 | $105 on ad_131+ad_132 | 5.82 ad_131; 8.15 ad_132 | ad_131@scope_1394 $70, ad_132@scope_1395 $50 | ad_131@scope_1394 $70, ad_132@scope_1395 $35 |
| case_221 | $115 on ad_139+ad_140 | 5.97 ad_139; 7.97 ad_140 | ad_139@scope_1396 $75, ad_140@scope_1397 $55 | ad_139@scope_1396 $75, ad_140@scope_1397 $40 |
| case_264 | $140 on ad_24+ad_25 | 5.60 ad_24; 8.00 ad_25 | ad_24@scope_1400 $80, ad_25@scope_1401 $60 | ad_24@scope_1400 $80, ad_25@scope_1401 $60 |
| case_332 | $105 on ad_46+ad_47 | 4.83 ad_46; 6.45 ad_47 | ad_46@scope_1411 $70, ad_47@scope_1412 $50 | ad_46@scope_1411 $70, ad_47@scope_1412 $35 |
| case_333 | $135 on ad_71+ad_72 | 5.21 ad_72; 6.78 ad_71 | ad_71@scope_1414 $65, ad_72@scope_1413 $85 | ad_71@scope_1414 $50, ad_72@scope_1413 $85 |
| case_375 | $130 on ad_113+ad_114 | 6.51 ad_113; 10.06 ad_114 | ad_113@scope_1415 $82, ad_114@scope_1416 $63 | ad_113@scope_1415 $82, ad_114@scope_1416 $48 |
| case_383 | $120 on ad_85+ad_86 | 2.12 ad_85; 2.72 ad_86 | ad_85@scope_1417 $70, ad_86@scope_1418 $50 | ad_85@scope_1417 $70, ad_86@scope_1418 $50 |
| case_386 | $140 on ad_107+ad_108 | 3.47 ad_107; 4.57 ad_108 | ad_107@scope_1419 $80, ad_108@scope_1420 $60 | ad_107@scope_1419 $80, ad_108@scope_1420 $60 |
| case_392 | $125 on ad_24+ad_25 | 5.69 ad_24; 8.14 ad_25 | ad_24@scope_1421 $80, ad_25@scope_1422 $60 | ad_24@scope_1421 $80, ad_25@scope_1422 $45 |
| case_401 | $120 on ad_46+ad_47 | 4.52 ad_46; 6.03 ad_47 | ad_46@scope_1423 $70, ad_47@scope_1424 $50 | ad_46@scope_1423 $70, ad_47@scope_1424 $50 |
| case_416 | $125 on ad_107+ad_108 | 3.62 ad_107; 4.76 ad_108 | ad_107@scope_1429 $80, ad_108@scope_1430 $60 | ad_107@scope_1429 $80, ad_108@scope_1430 $45 |
| case_495 | $120 on ad_131+ad_132 | 6.50 ad_131; 9.10 ad_132 | ad_131@scope_1433 $70, ad_132@scope_1434 $50 | ad_131@scope_1433 $70, ad_132@scope_1434 $50 |
| case_500 | $130 on ad_139+ad_140 | 5.21 ad_139; 6.95 ad_140 | ad_139@scope_1435 $75, ad_140@scope_1436 $55 | ad_139@scope_1435 $75, ad_140@scope_1436 $55 |
| case_515 | $150 on ad_71+ad_72 | 5.11 ad_72; 6.65 ad_71 | ad_71@scope_1438 $65, ad_72@scope_1437 $85 | ad_71@scope_1438 $65, ad_72@scope_1437 $85 |
| case_523 | $105 on ad_85+ad_86 | 2.19 ad_85; 2.82 ad_86 | ad_85@scope_1439 $70, ad_86@scope_1440 $50 | ad_85@scope_1439 $70, ad_86@scope_1440 $35 |

## Indivisible blocks

| case | objective | blocks (ad: price, projected, rank, disqualified) | pick | pick by projected count | without block rules |
|---|---|---|---|---|---|
| case_54 | max_confirmed_outcomes | ad_41: $150, 11, -11.000; ad_42: $71, 7, -7.000 | ad_41@scope_336 $150 | ad_41 | ad_41@scope_336 $89, ad_42@scope_336 $71 |
| case_59 | net_value | ad_101: $135, 21, -0.346; ad_102: $135, 28, -0.193 | ad_101@scope_340 $135 | ad_102 | ad_101@scope_340 $135 |
| case_63 | max_confirmed_outcomes | ad_28: $131, 15, -15.000; ad_29: $62, 9, -9.000 | ad_28@scope_345 $131 | ad_28 | ad_28@scope_345 $83, ad_29@scope_345 $62 |
| case_145 | net_value | ad_92: $125, 18, -2.744; ad_93: $125, 24, -2.072 | ad_92@scope_389 $125 | ad_93 | ad_92@scope_389 $125 |
| case_197 | max_confirmed_outcomes | ad_76: $142, 32, -32.000; ad_75: $69, 20, -20.000 | ad_76@scope_417 $142 | ad_76 | ad_75@scope_417 $69, ad_76@scope_417 $86 |
| case_245 | net_value | ad_33: $150, 20, -0.300; ad_34: $150, 24, -0.064 | ad_33@scope_449 $150 | ad_34 | ad_33@scope_449 $150 |
| case_247 | max_confirmed_outcomes | ad_132: $107, 17, -17.000; ad_131: $53, 12, -12.000 | ad_132@scope_451 $107 | ad_132 | ad_131@scope_451 $53, ad_132@scope_451 $67 |
| case_282 | net_value | ad_34: $150, 25, -0.458; ad_33: $150, 32, -0.141 | ad_34@scope_471 $150 | ad_33 | ad_34@scope_471 $150 |
| case_291 | net_value | ad_128: $160, 36, -0.552; ad_127: $160, 46, -0.308 | ad_128@scope_475 $160 | ad_127 | ad_128@scope_475 $160 |
| case_307 | max_confirmed_outcomes | ad_42: $151, 18, -18.000; ad_41: $75, 13, -13.000 | ad_42@scope_480 $151 | ad_42 | ad_41@scope_480 $75, ad_42@scope_480 $85 |
| case_308 | max_confirmed_outcomes | ad_131: $112, 12, -12.000; ad_132: $55, 8, -8.000 | ad_131@scope_482 $112 | ad_131 | ad_131@scope_482 $65, ad_132@scope_482 $55 |
| case_343 | net_value | ad_82: $160, 29, -0.559; ad_81: $160, 41, -0.358 | ad_82@scope_500 $160 | ad_81 | ad_82@scope_500 $160 |
| case_346 | net_value | ad_93: $125, 21, -3.175; ad_92: $125, 28, -2.315 | ad_93@scope_504 $125 | ad_92 | ad_93@scope_504 $125 |
| case_440 | max_confirmed_outcomes | ad_29: $138, 19, -19.000; ad_28: $65, 12, -12.000 | ad_29@scope_556 $138 | ad_29 | ad_28@scope_556 $65, ad_29@scope_556 $80 |
| case_470 | net_value | ad_101: $135, 19, 0.261, net value not positive; ad_102: $135, 14, 0.326, net value not positive | nothing | none | ad_101@scope_564 $135 |
| case_477 | max_confirmed_outcomes | ad_12: $116, 18, -18.000; ad_13: $57, 12, -12.000 | ad_12@scope_568 $116 | ad_12 | ad_12@scope_568 $73, ad_13@scope_568 $57 |
| case_518 | net_value | ad_127: $160, 31, -0.443; ad_128: $160, 39, -0.316 | ad_127@scope_594 $160 | ad_128 | ad_127@scope_594 $160 |
| case_520 | max_confirmed_outcomes | ad_13: $123, 13, -13.000; ad_12: $60, 8, -8.000 | ad_13@scope_596 $123 | ad_13 | ad_12@scope_596 $60, ad_13@scope_596 $70 |
| case_586 | max_confirmed_outcomes | ad_75: $139, 29, -29.000; ad_76: $73, 19, -19.000 | ad_75@scope_638 $139 | ad_75 | ad_75@scope_638 $82, ad_76@scope_638 $73 |
| case_626 | net_value | ad_81: $160, 26, -0.682; ad_82: $160, 34, -0.169 | ad_81@scope_649 $160 | ad_82 | ad_81@scope_649 $160 |

## Creative gate (copy, CTA, file name, media type; media tags in Phase 3)

| case | requirement | candidate: score — matched / unmatched | with gate | without gate |
|---|---|---|---|---|
| case_61 | football-season first-app-session explainer | ad_63: 0 — – / football-season, first-app-session, explainer<br>ad_64: 2 — football-season (file name), first-app-session (copy) / explainer | ad_64@scope_1087 $140 | ad_63@scope_1087 $140 |
| case_64 | views-without-conversions creative and copy | ad_131: 0 — – / views-without-conversions<br>ad_132: 1 — views-without-conversions (file name) / – | ad_132@scope_1089 $120 | ad_132@scope_1089 $120 |
| case_132 | Apple Watch close-up | ad_09: 1 — apple-watch (copy) / close-up<br>ad_11: 0 — – / apple-watch, close-up | ad_09@scope_1127 $125 | ad_11@scope_1127 $125 |
| case_157 | first app order browsing wording and visual | ad_97: 3 — first (copy), app (copy), order (copy) / browsing<br>ad_98: 3 — first (copy), app (copy), order (copy) / browsing | ad_98@scope_1141 $130 | ad_98@scope_1141 $130 |
| case_171 | weekend retailer availability multipack video | ad_67: 3 — retailer (copy), multipack (copy), video (media type) / weekend, availability<br>ad_68: 4 — weekend (copy), retailer (copy), multipack (copy), video (media type) / availability | ad_68@scope_1151 $145 | ad_67@scope_1151 $145 |
| case_242 | early-access drop wording and visual | ad_97: 2 — early-access (copy), drop (copy) / –<br>ad_98: 1 — drop (file name) / early-access | ad_97@scope_1188 $130 | ad_98@scope_1188 $130 |
| case_257 | Battle Royale first-session explainer | ad_63: 1 — battle-royale (copy) / first-session, explainer<br>ad_64: 1 — first-session (copy) / battle-royale, explainer | ad_63@scope_1192 $140 | ad_63@scope_1192 $140 |
| case_267 | cost and capacity sizing guide message | ad_46: 1 — guide (copy) / cost, capacity, sizing<br>ad_47: 4 — cost (copy), capacity (copy), sizing (copy), guide (copy) / – | ad_47@scope_1194 $120 | ad_46@scope_1194 $120 |
| case_276 | AI factory build and infrastructure guide message | ad_46: 5 — ai (copy), factory (copy), build (file name), infrastructure (copy), guide (copy) / –<br>ad_47: 4 — ai (copy), factory (file name), infrastructure (copy), guide (copy) / build | ad_46@scope_1204 $120 | ad_46@scope_1204 $120 |
| case_304 | QuietComfort Coastal Collection headphones creative | ad_123: 0 — – / quietcomfort-coastal-collection, headphones<br>ad_124: 2 — quietcomfort-coastal-collection (copy), headphones (copy) / – | ad_124@scope_1227 $155 | ad_124@scope_1227 $155 |
| case_326 | scheduled-post preview wording with checklist | ad_58: 0 — – / scheduled-post, preview, checklist<br>ad_61: 3 — scheduled-post (copy), preview (copy), checklist (copy) / – | ad_61@scope_1240 $135 | ad_61@scope_1240 $135 |
| case_407 | Country Home play-focused creative | ad_50: 0 — – / country-home, play-focused<br>ad_51: 1 — country-home (copy) / play-focused | ad_51@scope_1279 $125 | ad_51@scope_1279 $125 |
| case_451 | Cozy Cottage unboxing or gift-focused copy | ad_50: 1 — cozy-cottage (copy) / unboxing|gift-focused<br>ad_51: 0 — – / cozy-cottage, unboxing|gift-focused | ad_50@scope_1294 $125 | ad_51@scope_1294 $125 |
| case_452 | Parbhani participating parlour wording and storefront creative | ad_71: 1 — parlour (copy) / parbhani, participating, storefront<br>ad_72: 3 — parbhani (copy), participating (copy), parlour (copy) / storefront | ad_72@scope_1297 $150 | ad_71@scope_1296 $150 |
| case_516 | AirPods Max 2 creative | ad_09: 0 — – / airpods-max-2<br>ad_11: 1 — airpods-max-2 (copy) / – | ad_11@scope_1325 $125 | ad_11@scope_1325 $125 |
| case_572 | first sandbox publish walkthrough copy | ad_131: 2 — first (copy), sandbox (copy) / publish, walkthrough<br>ad_132: 0 — – / first, sandbox, publish, walkthrough | ad_131@scope_1337 $120 | ad_132@scope_1337 $120 |
| case_581 | festive get-together multipack video | ad_67: 3 — festive (file name), multipack (copy), video (media type) / get-together<br>ad_68: 3 — festive (file name), multipack (copy), video (media type) / get-together | ad_67@scope_1344 $145 | ad_67@scope_1344 $145 |
| case_595 | Panchvati, Nashik parlour wording and storefront creative | ad_71: 3 — panchvati (copy), nashik (copy), parlour (copy) / storefront<br>ad_72: 1 — parlour (copy) / panchvati, nashik, storefront | ad_71@scope_1355 $150 | ad_71@scope_1355 $150 |
| case_599 | calendar-first text proof with no checklist | ad_58: 0 — no checklist (absent) / calendar-first, text, proof<br>ad_61: 0 — – / calendar-first, text, proof, no checklist | nothing | ad_61@scope_1358 $135 |
| case_610 | Coastal Collection open-ear earbuds still | ad_123: 4 — coastal-collection (copy), open-ear (copy), earbuds (copy), still (media type) / –<br>ad_124: 1 — coastal-collection (copy) / open-ear, earbuds, still | ad_123@scope_1369 $155 | ad_124@scope_1369 $155 |

## Contribution terms

| case | incentive | terms | pick | without terms (ad-id order) | without incentive |
|---|---|---|---|---|---|
| case_36 | None | ad_09 $22, ad_11 $25 | ad_09@scope_1379 $125 | ad_09@scope_1379 $125 | same |
| case_44 | None | ad_50 $22, ad_51 $25 | ad_50@scope_1380 $125 | ad_50@scope_1380 $125 | same |
| case_59 | 0.55 | ad_101 $9.20, ad_102 $6.30 | ad_101@scope_340 $135 | nothing | same |
| case_145 | 2.0 | ad_92 $28.00, ad_93 $18.00 | ad_92@scope_389 $125 | nothing | same |
| case_158 | None | ad_123 $22, ad_124 $25 | ad_123@scope_1387 $155 | ad_124@scope_1387 $155 | same |
| case_245 | 0.75 | ad_33 $10.50, ad_34 $7.40 | ad_33@scope_449 $150 | nothing | same |
| case_282 | 0.65 | ad_33 $6.00, ad_34 $9.40 | ad_34@scope_471 $150 | nothing | same |
| case_291 | 0.65 | ad_127 $5.20, ad_128 $7.55 | ad_128@scope_475 $160 | nothing | same |
| case_296 | None | ad_123 $18, ad_124 $25 | ad_124@scope_1402 $155 | ad_124@scope_1402 $155 | same |
| case_343 | 0.8 | ad_81 $6.10, ad_82 $9.40 | ad_82@scope_500 $160 | nothing | same |
| case_346 | 3.0 | ad_92 $17.80, ad_93 $27.85 | ad_93@scope_504 $125 | nothing | same |
| case_470 | 0.6 | ad_101 $5.85, ad_102 $7.10 | nothing | nothing | same |
| case_518 | 0.7 | ad_127 $8.15, ad_128 $6.10 | ad_127@scope_594 $160 | nothing | same |
| case_532 | None | ad_09 $18, ad_11 $25 | ad_11@scope_1441 $125 | ad_09@scope_1441 $125 | same |
| case_569 | None | ad_50 $18, ad_51 $25 | ad_51@scope_1444 $125 | ad_50@scope_1444 $125 | same |
| case_626 | 1.25 | ad_81 $11.60, ad_82 $6.75 | ad_81@scope_649 $160 | nothing | same |

## Minimum outcomes: alternate readings (A-24, adopted reading = confirmed)

| reading | binds in | cases |
|---|---|---|
| pair confirmed outcomes < N (adopted reading) | 0/40 | – |
| scope-level confirmed outcomes < N | 0/40 | – |
| projected outcomes for the allocated dollars < N | 16/40 | case_87, case_118, case_129, case_227, case_298, case_311, case_327, case_487 |
| smallest single-delivery count < N | 0/40 | – |
| 'unproven' = had an open review snapshot, and its count < N | 0/40 | – |
| 'unproven' = any ad with an open review snapshot (threshold ignored) | 20/40 | case_43, case_70, case_74, case_81, case_102, case_114, case_149, case_177 |

## Discriminating cases

- shared_cap: 9 of 18 — case_82, case_207, case_221, case_332, case_333, case_375, case_392, case_416, case_523
- block: 11 of 20 — case_54, case_63, case_197, case_247, case_307, case_308, case_440, case_470, case_477, case_520, case_586
- creative_gate: 10 of 20 — case_61, case_132, case_171, case_242, case_267, case_451, case_452, case_572, case_599, case_610
- contribution: 12 of 16 — case_59, case_145, case_158, case_245, case_282, case_291, case_343, case_346, case_518, case_532, case_569, case_626
- min_outcomes: 0 of 40 — none
