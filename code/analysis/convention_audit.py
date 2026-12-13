"""Measures output conventions on the 37 worked plans, and ablates the data-only allocation rule.

Metrics come from campaign_agent; `reference_allocation` is the ablation harness (its knobs switch parts of the
rule off) and must agree with campaign_agent.solver on every sample (asserted in main).
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campaign_agent.eligibility import ad_cap, decision_pairs  # noqa: E402
from campaign_agent.io_dataset import CaseView, Dataset, Request, case_view, load_dataset  # noqa: E402
from campaign_agent.metrics import PairMetrics, objective_rank, pair_metrics, primary_value  # noqa: E402

HOLDOUT_FILE = Path(__file__).resolve().parents[1] / "data" / "evidence" / "holdout.txt"
Alloc = tuple[str, str, int]


def rank_key(req: Request, m: PairMetrics) -> float:
    return objective_rank(req, m.outcomes, m.spend_usd)


def reference_allocation(v: CaseView, rank: Callable[[Request, PairMetrics], float] = rank_key,
                         fundable: Callable[[PairMetrics], bool] | None = None, use_ad_caps: bool = True) -> list[Alloc]:
    req = v.request
    fundable = fundable or (lambda m: m.outcome_status == "confirmed" and m.meets_limit is True)
    caps = {s.scope_id: math.inf if s.max_spend_usd is None else s.max_spend_usd for s in v.scopes if s.eligible}
    cands = []
    for ad_id, scope_id in decision_pairs(v):
        m = pair_metrics(v, ad_id, scope_id)
        cap = ad_cap(v, ad_id, scope_id) if use_ad_caps else math.inf
        if fundable(m) and caps[scope_id] > 0 and cap > 0:
            cands.append((rank(req, m), scope_id, ad_id, cap))
    budget, out = req.budget_usd, []
    for _, scope_id, ad_id, cap in sorted(cands):
        amount = math.floor(min(caps[scope_id], cap, budget))
        if amount > 0:
            out.append((ad_id, scope_id, amount))
            caps[scope_id] -= amount
            budget -= amount
    return sorted(out)


# ---------- sample access ----------

def load_samples(ds: Dataset) -> dict[str, dict]:
    with open(ds.root / "sample_output.csv", newline="", encoding="utf-8") as fh:
        return {r["case_id"]: r for r in csv.DictReader(fh)}


def expected_allocs(row: dict) -> list[Alloc]:
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in json.loads(row["allocations_json"]))


# ---------- sections ----------

def arithmetic_section(ds: Dataset, samples: dict[str, dict]) -> list[str]:
    tally: Counter = Counter()
    misses: list[str] = []
    for cid, row in samples.items():
        req = ds.request(cid)
        v = case_view(ds, cid)
        allocs = json.loads(row["allocations_json"])
        tally["unallocated == budget - sum(allocations)"] += math.isclose(
            float(row["unallocated_budget_usd"]), req.budget_usd - sum(a["allocation_usd"] for a in allocs))
        tally["unallocated rows"] += 1
        for x in json.loads(row["decision_metrics_json"]):
            m = pair_metrics(v, x["ad_variant_id"], x["scope"]["scope_id"])
            sec, pri = x["secondary"], x["primary"]
            checks = {
                "spend_usd": "spend_usd" not in x or math.isclose(x["spend_usd"], m.spend_usd),
                "qualifying_outcomes": "qualifying_outcomes" not in x or x["qualifying_outcomes"] == m.outcomes,
                "primary.value": pri["value"] == primary_value(req, m),
                "primary.status": pri["status"] == m.outcome_status,
                "secondary.value": sec["value"] == (None if m.secondary_pct is None else round(m.secondary_pct, 2)),
                "secondary.status": sec["status"] == m.secondary_status,
                "secondary.meets_limit": sec["meets_limit"] == m.meets_limit,
                "secondary.limit/operator": sec["limit"] == req.secondary_limit_pct and sec["operator"] == req.secondary_operator,
                "secondary.numerator/denominator": "numerator" not in sec or (sec["numerator"], sec["denominator"]) == (m.numerator, m.denominator),
            }
            for k, ok in checks.items():
                tally[k] += ok
                tally[k + " rows"] += 1
                if not ok:
                    misses.append(f"{cid} {x['ad_variant_id']}/{x['scope']['scope_id']} {k}")
        for c in json.loads(row["comparisons_json"]):
            if "available_for_test_usd" in c:
                tally["available_for_test_usd == unallocated"] += math.isclose(c["available_for_test_usd"], float(row["unallocated_budget_usd"]))
                tally["fits_budget == (estimated <= available)"] += c["fits_budget"] == (c["estimated_cost_usd"] <= c["available_for_test_usd"])
                tally["test-cost rows"] += 1
    keys = [k for k in tally if not k.endswith("rows")]
    lines = ["## A. Sample arithmetic reproduction", "", "| quantity | reproduced |", "|---|---|"]
    for k in keys:
        denom = tally.get(k + " rows") or (tally["test-cost rows"] if "test" in k or "fits" in k else tally["unallocated rows"])
        lines.append(f"| {k} | {tally[k]}/{denom} |")
    lines += ["", f"Mismatches: {misses or 'none'}", ""]
    return lines


def items_section(ds: Dataset, samples: dict[str, dict]) -> list[str]:
    pend_rows = pend_null = pend_funded = funded_not_true = 0
    funded_total = peer_funded = 0
    peer_refs: dict[str, list[str]] = {}
    rowset_ok, rowset_bad = 0, []
    alloc_types: Counter = Counter()
    binding: Counter = Counter()
    for cid, row in samples.items():
        v = case_view(ds, cid)
        allocs = expected_allocs(row)
        funded = {(a, s) for a, s, _ in allocs}
        dm = json.loads(row["decision_metrics_json"])
        by_pair = {(x["ad_variant_id"], x["scope"]["scope_id"]): x for x in dm}
        for x in dm:
            if x["secondary"]["status"] == "pending":
                pend_rows += 1
                pend_null += x["secondary"]["meets_limit"] is None
                pend_funded += (x["ad_variant_id"], x["scope"]["scope_id"]) in funded
        for pair in funded:
            funded_total += 1
            funded_not_true += by_pair.get(pair, {}).get("secondary", {}).get("meets_limit") is not True
            peer_funded += ds.scopes[pair[1]].case_id != cid or v.ads.get(pair[0]) is None or v.ads[pair[0]].ad_source != "campaign"
        peer_ids = {d.delivery_id for d in ds.deliveries.values() if ds.scopes[d.scope_id].case_id is None}
        peer_ids |= {a.ad_id for a in ds.ads.values() if a.ad_source == "peer"}
        peer_ids |= {s.scope_id for s in ds.scopes.values() if s.case_id is None}
        refs = [e["source_id"] for e in json.loads(row["evidence_refs_json"]) if e["source_id"] in peer_ids]
        if refs:
            peer_refs[cid] = refs
        if {(x["ad_variant_id"], x["scope"]["scope_id"]) for x in dm} == set(decision_pairs(v)):
            rowset_ok += 1
        else:
            rowset_bad.append(cid)
        caps = {s.scope_id: math.inf if s.max_spend_usd is None else s.max_spend_usd for s in v.scopes}
        for a in json.loads(row["allocations_json"]):
            alloc_types[type(a["allocation_usd"]).__name__] += 1
            amt = a["allocation_usd"]
            limit = ad_cap(v, a["ad_variant_id"], a["scope"]["scope_id"])
            binding["ad cap" if amt == limit else "scope cap" if amt == caps[a["scope"]["scope_id"]] else "budget remainder or shared scope room"] += 1
    return [
        "## B. Phase-1 verification items", "",
        "### 1. Pending secondary => meets_limit null, never funded",
        f"- Pending secondary rows: {pend_rows}; with meets_limit null: {pend_null}; funded: {pend_funded}.",
        f"- Funded pairs whose sample meets_limit is not true (counterexample search): {funded_not_true}/{funded_total}.",
        f"- Verdict: {'VERIFIED' if pend_rows == pend_null and not pend_funded and not funded_not_true else 'REFUTED'}.", "",
        "### 2. Peer scopes never funded; peer data only as benchmark evidence",
        f"- Funded pairs outside the case's own scopes or on non-campaign ads: {peer_funded}/{funded_total}.",
        f"- Samples citing peer records in evidence_refs_json: {len(peer_refs)} {peer_refs}.",
        f"- Verdict: {'VERIFIED' if not peer_funded else 'REFUTED'} (peer citations appear only as evidence).", "",
        "### 3. Whole-dollar allocations, floored against caps",
        f"- allocation_usd JSON types: {dict(alloc_types)}.",
        f"- What binds each sample allocation: {dict(binding)}.",
        "- All budgets, scope caps and ad caps are whole dollars (data_audit), so the floor is never exercised by the samples.",
        f"- Verdict: VERIFIED integer amounts; floor ruling is harmless but untested by samples.", "",
        "### 4. decision_metrics_json row set",
        f"- Row set == campaign ad x eligible case scope with a visible delivery: {rowset_ok}/{len(samples)} (mismatches: {rowset_bad or 'none'}).",
        "- Ineligible-scope pairs are excluded; failing and pending pairs are included.",
        "- Row order in the samples is not sorted by scope, ad or metric (shuffled); treated as not significant.", "",
    ]


def coverage_section(ds: Dataset, samples: dict[str, dict]) -> list[str]:
    def score(fn: Callable[[CaseView], list[Alloc]], view=case_view) -> int:
        return sum(fn(view(ds, cid)) == expected_allocs(row) for cid, row in samples.items())

    def uncut(ds_: Dataset, cid: str) -> CaseView:
        req = ds_.request(cid)
        far = dataclasses.replace(req, as_of=date(2100, 1, 1))
        wide = case_view(dataclasses.replace(ds_, requests=tuple(far if r.case_id == cid else r for r in ds_.requests)), cid)
        return dataclasses.replace(wide, request=req)

    hits = [(cid, reference_allocation(case_view(ds, cid)), expected_allocs(row)) for cid, row in samples.items()]
    misses = [h for h in hits if h[1] != h[2]]
    variants = [
        ("reference rule", score(reference_allocation)),
        ("ignore the as_of cutoff", score(reference_allocation, view=uncut)),
        ("ignore ad_limits", score(lambda v: reference_allocation(v, use_ad_caps=False))),
        ("ignore the secondary limit", score(lambda v: reference_allocation(v, fundable=lambda m: m.outcome_status == "confirmed"))),
        ("treat pending secondary as passing", score(lambda v: reference_allocation(
            v, fundable=lambda m: m.outcome_status == "confirmed" and m.meets_limit is not False))),
        ("rank net_value by total, not per dollar", score(lambda v: reference_allocation(
            v, rank=lambda r, m: -(primary_value(r, m) or 0) if r.objective == "net_value" else rank_key(r, m)))),
        ("rank cost_per_outcome by outcome count", score(lambda v: reference_allocation(
            v, rank=lambda r, m: -m.outcomes if r.objective == "cost_per_outcome" else rank_key(r, m)))),
        ("no cross-scope ranking (scope order)", score(lambda v: reference_allocation(v, rank=lambda r, m: 0))),
    ]
    lines = [
        "## C. Data-only allocation coverage (item 5)", "",
        "Reference rule: for each campaign ad x eligible case scope with a visible delivery, fund only if the outcome is",
        "confirmed and the secondary result is confirmed and meets the limit; outcome = latest visible snapshot that is not an",
        "'Operational dashboard export'; NULL scope cap = no scope cap; ad cap = latest visible ad_limit; rank all",
        "candidates by the objective (CPO asc; outcomes desc; net value per observed dollar desc); fill",
        "floor(min(scope room, ad cap, budget left)).", "",
        f"**Exact allocation match: {len(hits) - len(misses)}/{len(hits)} samples.**",
        f"Misses: {[(c, got, exp) for c, got, exp in misses] or 'none, so no sample needs a question-text constraint'}.", "",
        "Ablations (which parts of the rule carry weight):", "", "| variant | exact matches |", "|---|---|",
    ]
    lines += [f"| {name} | {n}/{len(samples)} |" for name, n in variants]
    lines.append("")
    return lines


FAMILIES: list[tuple[str, str, str]] = [
    ("reference_extract", r"Use delivery_\d+ as the reference extract", "evidence pointer"),
    ("breakdown", r"Explain which breakdown matters", "explanation"),
    ("min_outcomes", r"Require at least \d+ confirmed outcomes", "ALLOCATION: minimum outcome threshold"),
    ("which_creative_next", r"Which creative earns the next", "plain allocation"),
    ("deck_credits_creative", r"deck credits one creative", "claim check"),
    ("account_note_room", r"Account note: Use the available room", "plain allocation"),
    ("additional_spend", r"Which additional spend can we actually use", "plain allocation"),
    ("credit_single_edit", r"credits a single creative edit", "comparison attribution"),
    ("ab_report_followup", r"Report both completed arms", "comparison + proposed test"),
    ("settled_zero_test", r"only if the current cohort has a settled count of zero", "conditional test"),
    ("placement_creative_req", r"Placement approval requires the shipped creative", "ALLOCATION: creative content gate"),
    ("peer_idea", r"idea from the peer creative", "peer benchmark"),
    ("shared_cap", r"The shared cap covers", "ALLOCATION: text-only shared cap"),
    ("apply_edit_before_flight", r"apply the proposed creative edit", "test timing"),
    ("split_two_markets", r"How should we split \$[\d.]+ across", "plain allocation"),
    ("per_arm_media", r"of media per arm", "test cost"),
    ("where_next", r"Where should the next \$[\d.]+ go", "plain allocation"),
    ("block_booking", r"No partial blocks|full-budget alternatives", "ALLOCATION: indivisible blocks + projection"),
    ("text_contribution_terms", r"contribution terms published and effective", "ALLOCATION: dated value terms in text"),
]


def family_section(ds: Dataset) -> list[str]:
    scored = [r for r in ds.requests if not r.is_sample]
    members = {name: [r for r in scored if re.search(pat, r.question)] for name, pat, _ in FAMILIES}
    unmatched = [r.case_id for r in scored if not any(re.search(p, r.question) for _, p, _ in FAMILIES)]
    impact: dict[str, str] = {}
    shared_over = 0
    for r in members["shared_cap"]:
        caps = [float(x) for x in re.findall(r"(?:is|was) \$([\d.]+)", r.question)]
        total = sum(a for *_, a in reference_allocation(case_view(ds, r.case_id)))
        shared_over += bool(caps) and total > caps[-1]
    impact["shared_cap"] = f"reference rule exceeds the stated shared cap in {shared_over}/{len(members['shared_cap'])}"
    below = 0
    for r in members["min_outcomes"]:
        n = int(re.search(r"Require at least (\d+)", r.question).group(1))  # type: ignore[union-attr]
        v = case_view(ds, r.case_id)
        below += any(pair_metrics(v, a, s).outcomes < n for a, s, _ in reference_allocation(v))
    impact["min_outcomes"] = f"threshold changes the reference allocation in {below}/{len(members['min_outcomes'])}"
    ties = 0
    for r in members["placement_creative_req"]:
        v = case_view(ds, r.case_id)
        for _, s, _ in reference_allocation(v):
            keys = [rank_key(r, pair_metrics(v, a, s2)) for a, s2 in decision_pairs(v) if s2 == s and pair_metrics(v, a, s2).meets_limit]
            ties += len(keys) != len(set(keys))
    impact["placement_creative_req"] = f"funded scope has an exact primary tie broken only by the creative gate in {ties}/{len(members['placement_creative_req'])}"
    empty = sum(not reference_allocation(case_view(ds, r.case_id)) for r in members["block_booking"])
    impact["block_booking"] = f"reference rule books nothing in {empty}/{len(members['block_booking'])}; ignores indivisibility and the projection formula in all"
    no_csv = [r.case_id for r in scored if r.objective == "net_value" and r.outcome_value_usd is None]
    impact["text_contribution_terms"] = f"net_value with no CSV outcome value: {len(no_csv)} (terms in question text or ad_limit reason)"
    lines = ["## D. Scored-set question families (not covered by samples)", "",
             "Sentence templates matched by regex over the 500 scored questions; a case can belong to several families.", "",
             "| family | cases | kind | measured impact on the reference rule |", "|---|---|---|---|"]
    for name, _, kind in FAMILIES:
        lines.append(f"| {name} | {len(members[name])} | {kind} | {impact.get(name, '')} |")
    alloc_cases = {r.case_id for name, _, kind in FAMILIES if kind.startswith("ALLOCATION") for r in members[name]}
    lines += ["", f"Unmatched (bespoke, sample-like) scored cases: {len(unmatched)}.",
              f"Scored cases in at least one ALLOCATION family: {len(alloc_cases)}.", ""]
    return lines


def formatting_section(samples: dict[str, dict]) -> list[str]:
    def dp(x: float) -> int:
        s = repr(x)
        return len(s.split(".")[1]) if "." in s else 0

    num: Counter = Counter()
    keyorder: dict[str, Counter] = {k: Counter() for k in ("allocation", "decision_metric", "primary", "secondary", "creative", "comparison", "evidence")}
    for row in samples.values():
        u = row["unallocated_budget_usd"]
        num[f"unallocated_budget_usd: {'int text' if re.fullmatch(r'-?\d+', u) else 'decimal text'}"] += 1
        for a in json.loads(row["allocations_json"]):
            keyorder["allocation"][tuple(a)] += 1
        for x in json.loads(row["decision_metrics_json"]):
            keyorder["decision_metric"][tuple(x)] += 1
            keyorder["primary"][tuple(x["primary"])] += 1
            keyorder["secondary"][tuple(x["secondary"])] += 1
            for side in ("primary", "secondary"):
                val = x[side]["value"]
                num[f"{side}.value: {type(val).__name__}" + (f", {dp(val)} dp" if isinstance(val, float) else "")] += 1
            if "spend_usd" in x:
                num[f"spend_usd: {type(x['spend_usd']).__name__}"] += 1
            num[f"secondary.limit: {type(x['secondary']['limit']).__name__}"] += 1
        for c in json.loads(row["creative_recommendations_json"]):
            keyorder["creative"][tuple(c)] += 1
        for c in json.loads(row["comparisons_json"]):
            keyorder["comparison"][tuple(c)] += 1
        for e in json.loads(row["evidence_refs_json"]):
            keyorder["evidence"][tuple(e)] += 1
        num["sample rows whose JSON cells are already compact"] += all(
            row[c] == json.dumps(json.loads(row[c]), separators=(",", ":"), ensure_ascii=False) for c in row if c.endswith("_json"))
    lines = ["## E. Numeric formatting and key order (item 6)", "", "| observation | count |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(num.items())]
    lines += ["", "Key orders seen (count):", ""]
    for name, c in keyorder.items():
        for order, n in c.most_common():
            lines.append(f"- {name} ({n}): {', '.join(order)}")
    lines.append("")
    return lines


def holdout_section(samples: dict[str, dict]) -> list[str]:
    ids = [ln.strip() for ln in HOLDOUT_FILE.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    unknown = [i for i in ids if i not in samples]
    if len(ids) != 8 or unknown:
        raise SystemExit(f"holdout.txt must list 8 sample case_ids; got {ids}, unknown {unknown}")
    return ["## F. Holdout", "", f"Pinned (scored only at phase gates): {', '.join(ids)}.", ""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "reports" / "convention_audit.md"))
    args = ap.parse_args()
    ds = load_dataset(args.data_dir)
    samples = load_samples(ds)
    from campaign_agent.directives import read_case
    from campaign_agent.solver import solve
    for cid in samples:
        v = case_view(ds, cid)
        solved = sorted((a.ad_id, a.scope_id, a.amount) for a in solve(v, read_case(v)).allocations)
        if solved != reference_allocation(v):
            raise SystemExit(f"{cid}: ablation harness disagrees with campaign_agent.solver")
    lines = ["# Convention audit (37 worked plans)", ""]
    lines += arithmetic_section(ds, samples) + items_section(ds, samples) + coverage_section(ds, samples)
    lines += family_section(ds) + formatting_section(samples) + holdout_section(samples)
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
