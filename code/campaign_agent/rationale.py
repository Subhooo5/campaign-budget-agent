"""One Rationale per case: the single source of every output column (CONTRACT §7)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from campaign_agent.comparisons import analyzed, proposed
from campaign_agent.directives import Directives
from campaign_agent.eligibility import _num, latest_limit
from campaign_agent.io_dataset import CaseView, VideoSegment
from campaign_agent.metrics import PairMetrics, primary_value
from campaign_agent.solver import SolveResult

OPENING_ASK = re.compile(r"\b(timestamp|opening|opener|segment|cut|first shot|playback)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Rationale:
    case_id: str
    allocations: tuple[dict, ...]
    unallocated: float
    decision_metrics: tuple[dict, ...]
    creative_recommendations: tuple[dict, ...]
    comparisons: tuple[dict, ...]
    evidence_refs: tuple[dict, ...]
    text: str
    trace: dict


def _region(v: CaseView, scope_id: str) -> str:
    s = next(x for x in v.scopes if x.scope_id == scope_id)
    return s.region or s.country


def primary_status(req, m: PairMetrics) -> str:
    """Cost per outcome over zero confirmed outcomes has no usable value: `unavailable` (output_json.md)."""
    if m.outcome_status == "confirmed" and req.objective == "cost_per_outcome" and m.outcomes == 0:
        return "unavailable"
    return m.outcome_status


def metric_row(v: CaseView, m: PairMetrics, r: SolveResult) -> dict:
    req = v.request
    secondary = {"name": req.secondary_metric, "unit": "percent",
                 "value": None if m.secondary_pct is None else round(m.secondary_pct, 2)}
    if m.numerator is not None:
        secondary.update({"numerator": m.numerator, "denominator": m.denominator})
    secondary.update({"status": m.secondary_status, "limit": req.secondary_limit_pct,
                      "operator": req.secondary_operator, "meets_limit": m.meets_limit})
    return {
        "ad_variant_id": m.ad_id,
        "scope": {"scope_id": m.scope_id},
        "spend_usd": round(m.spend_usd, 2),
        "qualifying_outcomes": m.outcomes if m.outcome_status == "confirmed" else None,
        "primary": {"name": req.objective, "unit": "count" if req.objective == "max_confirmed_outcomes" else "USD",
                    "value": primary_value(req, m, r.terms.contribution.get(m.ad_id)), "status": primary_status(req, m)},
        "secondary": secondary,
    }


def _mmss(ms: int) -> str:
    return f"{ms // 60000:02d}:{ms // 1000 % 60:02d}"


def opening_recommendation(v: CaseView, r: SolveResult) -> tuple[list[dict], list[VideoSegment]]:
    if not OPENING_ASK.search(v.request.question) or not v.video_segments:
        return [], []
    funded = [a.ad_id for a in r.allocations] or [m.ad_id for m in r.metrics]
    by_delivery: dict[str, list[VideoSegment]] = {}
    for s in v.video_segments:
        by_delivery.setdefault(s.delivery_id, []).append(s)
    for did in sorted(by_delivery, key=_num):
        ad = next(d.ad_id for d in v.deliveries if d.delivery_id == did)
        if ad not in funded:
            continue
        segs = sorted(by_delivery[did], key=lambda s: s.segment_start_ms)
        rate = lambda s: (s.cta_clicks or 0) / s.playbacks_at_start if s.playbacks_at_start else 0.0  # noqa: E731
        best = max(segs, key=lambda s: (rate(s), -s.segment_start_ms))
        if best is segs[0]:
            continue
        window = f"{_mmss(best.segment_start_ms)}–{_mmss(best.segment_end_ms)}"
        return [{
            "ad_variant_id": ad,
            "element": "video opening",
            "reference": window,
            "proposed_change": f"Test a cut that opens with the {window} segment.",
            "reason": (f"That segment drew {best.cta_clicks} CTA clicks from {best.playbacks_at_start} playbacks "
                       f"({100 * rate(best):.2f} per 100) versus {100 * rate(segs[0]):.2f} in the current opening; "
                       f"fund the edit only if qualifying outcomes improve."),
            "source_id": best.segment_report_id,
        }], [segs[0], best]
    return [], []


def _evidence(v: CaseView, r: SolveResult, d: Directives, cmp_reports: list[str], segments: list[VideoSegment],
              comparisons: list[dict]) -> list[dict]:
    req = v.request
    refs = [{"source_id": req.case_id,
             "detail": f"${req.budget_usd:g} budget; {req.secondary_metric} {req.secondary_operator} {req.secondary_limit_pct:g}%"}]
    funded = {(a.ad_id, a.scope_id): a for a in r.allocations}
    for a in r.allocations:
        s = next(x for x in v.scopes if x.scope_id == a.scope_id)
        cap = "no scope cap" if s.max_spend_usd is None else f"scope cap ${s.max_spend_usd:g}"
        refs.append({"source_id": a.scope_id, "detail": f"{_region(v, a.scope_id)}: eligible, {cap}"})
        lim = latest_limit(v, a.ad_id, a.scope_id)
        if lim is not None:
            refs.append({"source_id": lim.limit_id, "detail": f"{a.ad_id} limit ${lim.max_spend_usd:g} in {_region(v, a.scope_id)}"})
    for m in r.metrics:
        place = f"{m.ad_id} in {_region(v, m.scope_id)}"
        for did in m.delivery_ids:
            if (m.ad_id, m.scope_id) in funded:
                dl = next(x for x in v.deliveries if x.delivery_id == did)
                refs.append({"source_id": did, "detail": f"{place}: ${dl.spend_usd:g} spend on {dl.delivery_date.isoformat()}"})
        for rid in m.outcome_report_ids:
            rep = next(x for x in v.outcome_reports if x.report_id == rid)
            refs.append({"source_id": rid, "detail": f"{place}: {'pending' if rep.count is None else rep.count} {req.success_event} reported {rep.reported_on.isoformat()}"})
        for rid in m.secondary_report_ids:
            rep = next(x for x in v.secondary_reports if x.report_id == rid)
            val = "pending" if rep.numerator is None else f"{rep.numerator}/{rep.denominator}"
            refs.append({"source_id": rid, "detail": f"{place}: {req.secondary_metric} {val} reported {rep.reported_on.isoformat()}"})
    for ad, src in sorted(r.terms.contribution_source.items()):
        refs.append({"source_id": src, "detail": f"contribution ${r.terms.contribution[ad]} per qualifying outcome for {ad}"})
    for c in comparisons:
        if c["status"] == "analyzed":
            refs.append({"source_id": c["comparison_id"], "detail": f"completed comparison of {', '.join(c['arms'])}"})
    for s in segments:
        refs.append({"source_id": s.segment_report_id,
                     "detail": f"{_mmss(s.segment_start_ms)}–{_mmss(s.segment_end_ms)}: {s.cta_clicks} CTA clicks from {s.playbacks_at_start} playbacks"})
    seen, out = set(), []
    for ref in refs + [{"source_id": rid, "detail": "arm result in the completed comparison"} for rid in cmp_reports]:
        if ref["source_id"] not in seen:
            seen.add(ref["source_id"])
            out.append(ref)
    return out


def _with_creative_sources(refs: list[dict], creative: list[dict]) -> list[dict]:
    cited = {x["source_id"] for x in refs}
    extra = [{"source_id": c["source_id"], "detail": f"line that informed the {c['element']} edit: {c.get('reference', '')}"}
             for c in creative if c.get("source_id") and c["source_id"] not in cited]
    return refs + extra


def _text(v: CaseView, r: SolveResult) -> str:
    req = v.request
    parts = []
    if r.allocations:
        funded = []
        for a in r.allocations:
            m = next(x for x in r.metrics if (x.ad_id, x.scope_id) == (a.ad_id, a.scope_id))
            funded.append(f"{a.ad_id} in {_region(v, a.scope_id)} with ${a.amount} ({a.binding} binds; "
                          f"{m.secondary_pct:.2f}% {req.secondary_metric.replace('_', ' ')} {'meets' if m.meets_limit else 'misses'} the limit)")
        parts.append("Fund " + "; ".join(funded) + ".")
    else:
        parts.append("Fund nothing today.")
    excluded = [f"{a} in {_region(v, s)} ({why})" for a, s, why in r.exclusions]
    if excluded:
        parts.append("Not funded: " + "; ".join(excluded[:4]) + ("." if len(excluded) <= 4 else f"; and {len(excluded) - 4} more."))
    parts.append(f"${r.unallocated:g} stays unallocated." if r.unallocated else "The full budget is allocated.")
    return " ".join(parts)


def build(v: CaseView, d: Directives, r: SolveResult, prose=None) -> Rationale:
    """`prose` (evidence.writer.Prose) replaces the templated rationale and findings and may add one copy edit."""
    cmp_pairs = analyzed(v)
    comparisons = [c for c, _ in cmp_pairs] + proposed(v, d, r)
    if prose is not None:
        comparisons = [dict(c, finding=prose.findings[c["comparison_id"]]) if c["status"] == "analyzed" else c for c in comparisons]
    cmp_reports = [rid for _, ids in cmp_pairs for rid in ids]
    creative, segments = opening_recommendation(v, r)
    if prose is not None and prose.copy_edit:
        e = prose.copy_edit  # fixed key order: live replies and cached replays must render identically
        creative = creative + [{"ad_variant_id": e["ad_variant_id"], "element": e["element"], "reference": e["reference"],
                                "proposed_change": e["proposed_change"], "reason": e["reason"], "source_id": e["reference_source"]}]
    allocations = tuple({"ad_variant_id": a.ad_id, "scope": {"scope_id": a.scope_id}, "allocation_usd": a.amount}
                        for a in sorted(r.allocations, key=lambda a: (_num(a.scope_id), _num(a.ad_id))))
    trace = {
        "case_id": v.request.case_id,
        "retrieval": {"brief": v.request.campaign_id, "scopes": [s.scope_id for s in v.scopes],
                      "deliveries": [x.delivery_id for x in v.deliveries], "ad_limits": [l.limit_id for l in v.ad_limits],
                      "comparisons": sorted({a.comparison_id for a in v.ab_arms}), "as_of": v.request.as_of.isoformat()},
        "directives": [{"source": rd.source_id, "template": m.template.name, "sentence": m.sentence}
                       for rd in d.readings for m in rd.matches if m.template.kind != "info"],
        "model_queue": [{"source": s, "sentence": t} for s, t in d.model_queue],
        "ranking": [{"ad": a, "scope": s, "rank": rk} for a, s, rk in r.ranking],
        "exclusions": [{"ad": a, "scope": s, "reason": why} for a, s, why in r.exclusions],
        "creative_gate": [{"ad": g.ad_id, "score": g.score, "matched": list(g.matched), "unmatched": list(g.unmatched)} for g in r.gate_scores],
        "placement_notes": [{"ad": a, "scope": s, "matched_required": n, "excluded_reason": why, "log": list(log)} for a, s, n, why, log in r.placement_log],
        "booking_options": list(r.option_log),
        "prose": "model" if prose is not None else "template",
        "blocks": [b.__dict__ for b in r.blocks],
        "min_outcomes": [{"ad": a, "scope": s, "confirmed": n, "required": k, "passes": ok} for a, s, n, k, ok in r.min_outcome_checks],
        "shared_cap_used": r.shared_cap_used,
        "open_dependencies": [b for b in r.blockers if not b.startswith("model queue")],
    }
    return Rationale(
        case_id=v.request.case_id,
        allocations=allocations,
        unallocated=r.unallocated,
        decision_metrics=tuple(metric_row(v, m, r) for m in r.metrics),
        creative_recommendations=tuple(creative),
        comparisons=tuple(comparisons),
        evidence_refs=tuple(_with_creative_sources(_evidence(v, r, d, cmp_reports, segments, comparisons), creative)),
        text=prose.rationale if prose is not None else _text(v, r),
        trace=trace,
    )
