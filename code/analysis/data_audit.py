"""Schema and integrity assertions over dataset/. Writes analysis/reports/data_audit.md; exits 1 if any check fails."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campaign_agent.io_dataset import Dataset, case_view, load_dataset  # noqa: E402
from campaign_agent.preflight import run_checks  # noqa: E402


def profile(ds: Dataset) -> list[str]:
    reqs = [r for r in ds.requests if not r.is_sample]
    hidden = Counter()
    for r in ds.requests:
        sids = {s.scope_id for s in ds.scopes.values() if s.case_id == r.case_id}
        dids = {d.delivery_id for d in ds.deliveries.values() if d.scope_id in sids}
        hidden["outcome"] += any(o.delivery_id in dids and o.reported_on > r.as_of for o in ds.outcome_reports)
        hidden["secondary"] += any(o.delivery_id in dids and o.reported_on > r.as_of for o in ds.secondary_reports)
        hidden["ad_limit"] += any(l.scope_id in sids and (l.reported_on > r.as_of or l.effective_on > r.as_of) for l in ds.ad_limits)
        hidden["segment"] += any(o.delivery_id in dids and o.reported_on > r.as_of for o in ds.video_segments)
    scope_kinds = Counter(
        ("peer" if s.case_id is None else "eligible" if s.eligible else "ineligible",
         "NULL" if s.max_spend_usd is None else "0" if s.max_spend_usd == 0 else ">0")
        for s in ds.scopes.values()
    )
    media = Counter(Path(m).suffix for a in ds.ads.values() for m in a.media_paths)
    extra_metric = sorted(
        r.case_id for r in ds.requests
        if {s.metric for s in case_view(ds, r.case_id).secondary_reports} - {r.secondary_metric}
    )
    files = Counter(p.suffix for p in (ds.root / "media").rglob("*") if p.is_file())
    lines = [
        "## Profile (facts, not assertions)",
        "",
        f"- Scored objectives: {dict(Counter(r.objective for r in reqs))}",
        f"- Scored secondary operators: {dict(Counter(r.secondary_operator for r in reqs))}",
        f"- Scopes per scored case: {dict(sorted(Counter(sum(s.case_id == r.case_id for s in ds.scopes.values()) for r in reqs).items()))}",
        f"- Scope kind x cap: {dict(scope_kinds)}",
        f"- Cases (scored+sample) with a record hidden by the cutoff: {dict(hidden)}",
        f"- Ads by source: {dict(Counter(a.ad_source for a in ds.ads.values()))}; media refs by suffix: {dict(media)}; "
        f"carousel ads (>1 file): {sum(len(a.media_paths) > 1 for a in ds.ads.values())}; text-only ads: {sum(not a.media_paths for a in ds.ads.values())}",
        f"- Cases whose visible secondary reports include a metric other than the request's ({len(extra_metric)}): {extra_metric}",
        f"- Media files on disk: {dict(files)}",
        f"- Ad limits with remaining_capacity set: {sum(l.remaining_capacity is not None for l in ds.ad_limits)}",
        f"- Comparisons: {len({a.comparison_id for a in ds.ab_arms})}; video-segment deliveries: {len({s.delivery_id for s in ds.video_segments})}",
        f"- Scored rows with incentive_cost_usd: {sum(r.incentive_cost_usd is not None for r in reqs)}",
        "",
    ]
    return lines


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "reports" / "data_audit.md"))
    args = ap.parse_args()
    ds = load_dataset(args.data_dir)
    checks = run_checks(ds)
    failed = [c for c in checks if not c.ok]
    lines = ["# Data audit", "", f"{len(checks) - len(failed)}/{len(checks)} checks pass.", "",
             "| status | check | detail |", "|---|---|---|"]
    lines += [f"| {'PASS' if c.ok else 'FAIL'} | {c.name} | {c.detail} |" for c in checks]
    lines += [""] + profile(ds)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    for c in failed:
        print(f"FAIL {c.name}: {c.detail}", file=sys.stderr)
    print(f"{len(checks) - len(failed)}/{len(checks)} checks pass -> {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
