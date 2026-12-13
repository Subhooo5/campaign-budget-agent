"""Per-rule-type audit over the scored set, using campaign_agent's directives and solver.

A rule "discriminates" in a case when solving with the directive removed gives a different allocation. Also reports
the creative-gate log for every gate case and the alternate readings of the minimum-outcomes rule (A-24).
"""
from __future__ import annotations

import argparse
import dataclasses
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campaign_agent.directives import Directives, read_case  # noqa: E402
from campaign_agent.io_dataset import CaseView, case_view, load_dataset  # noqa: E402
from campaign_agent.solver import SolveResult, solve  # noqa: E402


def fmt(r: SolveResult) -> str:
    return ", ".join(f"{a.ad_id}@{a.scope_id} ${a.amount}" for a in sorted(r.allocations, key=lambda a: a.ad_id)) or "nothing"


def plan(r: SolveResult) -> list[tuple[str, str, int]]:
    return sorted((a.ad_id, a.scope_id, a.amount) for a in r.allocations)


def without(v: CaseView, d: Directives, **changes) -> SolveResult:
    return solve(v, dataclasses.replace(d, **changes))


def min_outcome_readings(v: CaseView, r: SolveResult, n: int) -> dict[str, bool]:
    req = v.request
    funded = [(a, next(m for m in r.metrics if (m.ad_id, m.scope_id) == (a.ad_id, a.scope_id))) for a in r.allocations]
    scope_total = {s.scope_id: sum(m.outcomes for m in r.metrics if m.scope_id == s.scope_id) for s in v.scopes}

    def had_open_review(m) -> bool:
        return any(o.count is None for o in v.outcome_reports if o.delivery_id in m.delivery_ids and o.event == req.success_event)

    def smallest_delivery(m) -> int:
        counts = [o.count for o in v.outcome_reports if o.delivery_id in m.delivery_ids and o.event == req.success_event and o.count is not None]
        return min(counts) if counts else 0

    return {
        "pair confirmed outcomes < N (adopted reading)": any(m.outcomes < n for _, m in funded),
        "scope-level confirmed outcomes < N": any(scope_total[a.scope_id] < n for a, _ in funded),
        "projected outcomes for the allocated dollars < N": any(math.floor(a.amount / m.spend_usd * m.outcomes) < n for a, m in funded if m.spend_usd),
        "smallest single-delivery count < N": any(smallest_delivery(m) < n for _, m in funded),
        "'unproven' = had an open review snapshot, and its count < N": any(had_open_review(m) and m.outcomes < n for _, m in funded),
        "'unproven' = any ad with an open review snapshot (threshold ignored)": any(had_open_review(m) for _, m in funded),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "reports" / "rule_type_audit.md"))
    args = ap.parse_args()
    ds = load_dataset(args.data_dir)
    disc: dict[str, list[str]] = {k: [] for k in ("shared_cap", "block", "creative_gate", "contribution", "min_outcomes")}
    counts = dict.fromkeys(disc, 0)
    shared, blocks, gates, contrib, readings = [], [], [], [], {}
    for req in (r for r in ds.requests if not r.is_sample):
        v = case_view(ds, req.case_id)
        d = read_case(v)
        r = solve(v, d)
        if r.terms.shared_cap:
            counts["shared_cap"] += 1
            ref = without(v, d, shared_cap_amounts=())
            if plan(ref) != plan(r):
                disc["shared_cap"].append(req.case_id)
            ranks = "; ".join(f"{rk:.2f} {a}" for a, _, rk in r.ranking)
            shared.append(f"| {req.case_id} | ${r.terms.shared_cap[1]} on {'+'.join(sorted(r.terms.shared_cap[0]))} | {ranks} | {fmt(ref)} | {fmt(r)} |")
        if d.block_mode:
            counts["block"] += 1
            ref = without(v, d, block_mode=False)
            if plan(ref) != plan(r):
                disc["block"].append(req.case_id)
            ok = [b for b in r.blocks if not b.disqualified]
            by_count = max(ok, key=lambda b: b.projected).ad_id if ok else "none"
            desc = "; ".join(f"{b.ad_id}: ${b.price:g}, {b.projected}, {b.rank:.3f}{', ' + b.disqualified if b.disqualified else ''}" for b in r.blocks)
            blocks.append(f"| {req.case_id} | {req.objective} | {desc} | {fmt(r)} | {by_count} | {fmt(ref)} |")
        if d.creative_gate:
            counts["creative_gate"] += 1
            ref = without(v, d, creative_gate=None)
            if plan(ref) != plan(r):
                disc["creative_gate"].append(req.case_id)
            log = "<br>".join(f"{g.ad_id}: {g.score} — {', '.join(g.matched) or '–'} / {', '.join(g.unmatched) or '–'}" for g in r.gate_scores)
            gates.append(f"| {req.case_id} | {d.creative_gate} | {log} | {fmt(r)} | {fmt(ref)} |")
        if r.terms.contribution and req.outcome_value_usd is None:
            counts["contribution"] += 1
            ref = without(v, d, contribution_terms=())
            no_inc = solve(dataclasses.replace(v, request=dataclasses.replace(req, incentive_cost_usd=None)), d)
            if plan(ref) != plan(r):
                disc["contribution"].append(req.case_id)
            contrib.append(f"| {req.case_id} | {req.incentive_cost_usd} | {', '.join(f'{a} ${c}' for a, c in sorted(r.terms.contribution.items()))} | "
                           f"{fmt(r)} | {fmt(ref)} | {'same' if plan(no_inc) == plan(r) else fmt(no_inc)} |")
        if d.min_outcomes is not None:
            counts["min_outcomes"] += 1
            for name, binds in min_outcome_readings(v, r, d.min_outcomes).items():
                readings.setdefault(name, [])
                if binds:
                    readings[name].append(req.case_id)
    disc["min_outcomes"] = readings.get("pair confirmed outcomes < N (adopted reading)", [])
    lines = ["# Rule-type audit (scored set)", "", "Discriminating = solving without the directive changes the allocation.", "",
             "## Shared cap", "", "| case | cap | ranking (rank key, ad) | without the cap | with the cap |", "|---|---|---|---|---|", *shared,
             "", "## Indivisible blocks", "", "| case | objective | blocks (ad: price, projected, rank, disqualified) | pick | pick by projected count | without block rules |", "|---|---|---|---|---|---|", *blocks,
             "", "## Creative gate (copy, CTA, file name, media type; media tags in Phase 3)", "", "| case | requirement | candidate: score — matched / unmatched | with gate | without gate |", "|---|---|---|---|---|", *gates,
             "", "## Contribution terms", "", "| case | incentive | terms | pick | without terms (ad-id order) | without incentive |", "|---|---|---|---|---|---|", *contrib,
             "", "## Minimum outcomes: alternate readings (A-24, adopted reading = confirmed)", "", "| reading | binds in | cases |", "|---|---|---|"]
    lines += [f"| {k} | {len(v)}/{counts['min_outcomes']} | {', '.join(v[:8]) or '–'} |" for k, v in readings.items()]
    lines += ["", "## Discriminating cases", ""]
    lines += [f"- {k}: {len(v)} of {counts[k]} — {', '.join(v) or 'none'}" for k, v in disc.items()]
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
