"""Per-column score of sample predictions against the worked plans, side by side with the naive baseline.

Holdout cases (data/evidence/holdout.txt) are excluded unless --gate is passed.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CODE))

from campaign_agent.io_dataset import case_view, load_dataset  # noqa: E402
from campaign_agent.validate import check_row  # noqa: E402

HOLDOUT = CODE / "data" / "evidence" / "holdout.txt"
PRED = CODE / "analysis" / "reports" / "predictions"


def holdout_ids() -> set[str]:
    return {ln.strip() for ln in HOLDOUT.read_text().splitlines() if ln.strip() and not ln.startswith("#")}


def read_rows(path: Path) -> dict[str, dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["case_id"]: r for r in csv.DictReader(fh)}


def _allocs(row: dict) -> list[tuple]:
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in json.loads(row["allocations_json"]))


def _metric_map(row: dict) -> dict[tuple, dict]:
    return {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in json.loads(row["decision_metrics_json"])}


def score(pred: dict[str, dict], gold: dict[str, dict], ds, ids: list[str]) -> dict[str, tuple[float, float]]:
    """(matched, compared) per check. Prose fields are not compared (named in UNSCORED)."""
    t: defaultdict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])

    def hit(name: str, ok: float) -> None:
        t[name][0] += ok
        t[name][1] += 1

    for cid in ids:
        p, g = pred[cid], gold[cid]
        hit("allocations_json: exact", _allocs(p) == _allocs(g))
        hit("unallocated_budget_usd: exact", math.isclose(float(p["unallocated_budget_usd"]), float(g["unallocated_budget_usd"])))
        pm, gm = _metric_map(p), _metric_map(g)
        hit("decision_metrics_json: row set", set(pm) == set(gm))
        for k, gr in gm.items():
            pr = pm.get(k, {})
            for field in ("spend_usd", "qualifying_outcomes"):
                if field in gr:
                    hit(f"decision_metrics_json: {field}", pr.get(field) == gr[field])
            for side in ("primary", "secondary"):
                for field in ("name", "unit", "value", "status") + (("operator", "limit", "meets_limit", "numerator", "denominator") if side == "secondary" else ()):
                    if field in gr[side]:
                        hit(f"decision_metrics_json: {side}.{field}", (pr.get(side) or {}).get(field) == gr[side][field])
        pc, gc = json.loads(p["comparisons_json"]), json.loads(g["comparisons_json"])
        hit("comparisons_json: statuses", sorted(c["status"] for c in pc) == sorted(c["status"] for c in gc))
        for gg in gc:
            if gg["status"] == "analyzed":
                pp = next((c for c in pc if c.get("comparison_id") == gg["comparison_id"]), None)
                hit("comparisons_json: analyzed comparison_id", pp is not None)
                hit("comparisons_json: analyzed arms", pp is not None and pp["arms"] == gg["arms"])
            else:
                pp = next((c for c in pc if c["status"] == "proposed"), None)
                hit("comparisons_json: proposed present", pp is not None)
                for field in ("comparison_id", "estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline"):
                    if field in gg:
                        hit(f"comparisons_json: proposed {field}", pp is not None and pp.get(field) == gg[field])
        pcr, gcr = json.loads(p["creative_recommendations_json"]), json.loads(g["creative_recommendations_json"])
        hit("creative_recommendations_json: presence", bool(pcr) == bool(gcr))
        for gg in gcr:
            hit("creative_recommendations_json: ad_variant_id", any(c.get("ad_variant_id") == gg.get("ad_variant_id") for c in pcr))
            if re.fullmatch(r"\d\d:\d\d–\d\d:\d\d", str(gg.get("reference", ""))):
                hit("creative_recommendations_json: video timestamp", any(c.get("reference") == gg["reference"] for c in pcr))
        gs = {e["source_id"] for e in json.loads(g["evidence_refs_json"])}
        ps = {e["source_id"] for e in json.loads(p["evidence_refs_json"])}
        t["evidence_refs_json: source_id recall"][0] += len(gs & ps)
        t["evidence_refs_json: source_id recall"][1] += len(gs)
        t["evidence_refs_json: source_id precision"][0] += len(gs & ps)
        t["evidence_refs_json: source_id precision"][1] += len(ps)
        hit("all columns: contract valid", not check_row(case_view(ds, cid), p))
    return {k: (v[0], v[1]) for k, v in t.items()}


UNSCORED = ("rationale (prose)", "comparisons_json: finding, varied, held_fixed, decision_rule wording",
            "creative_recommendations_json: element, proposed_change, reason wording", "evidence_refs_json: detail wording")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--predictions", default=str(PRED / "run.csv"))
    ap.add_argument("--baseline", default=str(PRED / "baseline.csv"))
    ap.add_argument("--gate", action="store_true", help="include the 8 holdout cases (phase gates only)")
    ap.add_argument("--data-dir")
    ap.add_argument("--report", help="also write the table to this markdown file")
    args = ap.parse_args()
    ds = load_dataset(args.data_dir)
    with open(ds.root / "sample_output.csv", newline="", encoding="utf-8") as fh:
        gold = {r["case_id"]: r for r in csv.DictReader(fh)}
    hold = holdout_ids()
    ids = [c for c in gold if args.gate or c not in hold]
    pred, base = read_rows(Path(args.predictions)), read_rows(Path(args.baseline))
    ours, naive = score(pred, gold, ds, ids), score(base, gold, ds, ids)
    rate = lambda r: r[0] / r[1] if r[1] else 1.0  # noqa: E731
    title = f"{'all 37 samples incl. holdout' if args.gate else f'{len(ids)} dev samples (holdout excluded)'}"
    lines = [f"Scored on {title}", "", "| check | ours (matched/compared) | baseline | regression |", "|---|---|---|---|"]
    regressions = [k for k in ours if naive.get(k, (0, 0))[1] and rate(ours[k]) + 1e-9 < rate(naive[k])]
    shown = lambda k: f"{rate(naive[k]):.3f}" if naive.get(k, (0, 0))[1] else "n/a (nothing to compare)"  # noqa: E731
    lines += [f"| {k} | {ours[k][0]:g}/{ours[k][1]:g} ({rate(ours[k]):.3f}) | {shown(k)} | {'YES' if k in regressions else ''} |" for k in ours]
    lines += ["", "Not scorable until Phase 3 writes prose: " + "; ".join(UNSCORED) + "."]
    if args.gate:
        hold_ids = sorted(hold)
        h = score(pred, gold, ds, hold_ids)
        lines += ["", f"Holdout only ({len(hold_ids)}): " + "; ".join(f"{k} {v[0]:g}/{v[1]:g}" for k, v in h.items() if v[0] < v[1]) + (" (all other checks full)" if any(v[0] < v[1] for v in h.values()) else "every check full")]
    traces_path = Path(args.predictions).with_name(Path(args.predictions).stem + "_traces.json")
    if traces_path.exists():
        labels = json.loads((CODE / "data" / "evidence" / "question_labels.json").read_text(encoding="utf-8"))["labels"]
        traces = json.loads(traces_path.read_text(encoding="utf-8"))
        got = {(c, s): k for c, tr in traces.items() for s, k in tr.get("question_labels", [])}
        want = [(c, s, ok) for c, per in labels.items() for s, ok in per.items() if args.gate or c not in hold]
        agree = sum(got.get((c, s)) in ok for c, s, ok in want)
        lines += ["", f"Directive extraction vs hand labels: {agree}/{len(want)} queued sample sentences labelled correctly"
                  + "".join(f"; {c}: {got.get((c, s))!r} for {s[:60]!r}" for c, s, ok in want if got.get((c, s)) not in ok)]
        prose = sum(1 for tr in traces.values() if tr.get("prose") == "model")
        lines += [f"Prose number check: {prose}/{len(traces)} rows written by the model passed (a failing row raises)."]
    text = "\n".join(lines)
    print(text)
    if args.report:
        Path(args.report).write_text(text + "\n", encoding="utf-8")
    return 1 if regressions else 0


if __name__ == "__main__":
    sys.exit(main())
