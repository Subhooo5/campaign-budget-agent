"""Naive baseline for the samples: cheapest observed ad per eligible scope, ignoring the cutoff, the secondary limit
and ad limits. Written through the same writer so the scorer compares like with like."""
from __future__ import annotations

import argparse
import dataclasses
import math
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from campaign_agent.eligibility import decision_pairs, scope_cap  # noqa: E402
from campaign_agent.io_dataset import Dataset, case_view, load_dataset  # noqa: E402
from campaign_agent.metrics import pair_metrics  # noqa: E402
from campaign_agent.render import compact, money  # noqa: E402
from campaign_agent.writer import write_csv  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "analysis" / "reports" / "predictions" / "baseline.csv"


def baseline_row(ds: Dataset, case_id: str) -> dict[str, str]:
    req = ds.request(case_id)
    wide = dataclasses.replace(ds, requests=tuple(dataclasses.replace(r, as_of=date(2100, 1, 1)) if r.case_id == case_id else r for r in ds.requests))
    v = dataclasses.replace(case_view(wide, case_id), request=req)
    cands = []
    for a, s in decision_pairs(v):
        m = pair_metrics(v, a, s)
        if m.outcome_status == "confirmed" and m.outcomes:
            cands.append((m.spend_usd / m.outcomes, s, a))
    budget, used, allocs = req.budget_usd, set(), []
    for _, s, a in sorted(cands):
        if s in used:
            continue
        amount = math.floor(min(scope_cap(v, s), budget))
        if amount > 0:
            allocs.append({"ad_variant_id": a, "scope": {"scope_id": s}, "allocation_usd": amount})
            used.add(s)
            budget -= amount
    return {"case_id": case_id, "allocations_json": compact(allocs), "unallocated_budget_usd": money(budget),
            "decision_metrics_json": "[]", "creative_recommendations_json": "[]", "comparisons_json": "[]",
            "evidence_refs_json": "[]", "rationale": "Naive baseline: cheapest observed ad per eligible scope."}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    ds = load_dataset(args.data_dir)
    write_csv([baseline_row(ds, r.case_id) for r in ds.requests if r.is_sample], Path(args.out))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
