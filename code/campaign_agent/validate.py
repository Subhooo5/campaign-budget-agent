"""Contract validator for an output CSV (CONTRACT §1–§5).

Eligibility, caps, pooled metrics and the limit test are re-derived here from the raw case view, without importing the
solver, eligibility or metrics modules, so one bug cannot pass both. The only shared code is the text parser
(directives.read_case) used for the shared-cap check, and render.compact for the JSON format check.
"""
from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path

from campaign_agent.directives import read_case
from campaign_agent.io_dataset import CaseView, Dataset, case_view
from campaign_agent.render import OUTPUT_COLUMNS, compact

STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}


class ValidationError(RuntimeError):
    pass


def _passes(req, pct: float) -> bool:
    return {"<=": pct <= req.secondary_limit_pct, ">=": pct >= req.secondary_limit_pct}[req.secondary_operator]


def _eligible_pairs(v: CaseView) -> set[tuple[str, str]]:
    open_scopes = {s.scope_id for s in v.scopes if s.eligible is True}
    return {(d.ad_id, d.scope_id) for d in v.deliveries if d.scope_id in open_scopes and v.ads[d.ad_id].ad_source == "campaign"}


def _scope_limit(v: CaseView, scope_id: str) -> float:
    cap = next(s.max_spend_usd for s in v.scopes if s.scope_id == scope_id)
    return float("inf") if cap is None else cap


def _ad_limit(v: CaseView, ad_id: str, scope_id: str) -> float:
    rows = sorted((l for l in v.ad_limits if (l.ad_id, l.scope_id) == (ad_id, scope_id)),
                  key=lambda l: (l.effective_on, l.reported_on, int(l.limit_id.split("_")[-1])))
    return float("inf") if not rows else float(rows[-1].max_spend_usd or 0)


def _fundable(v: CaseView, ad_id: str, scope_id: str) -> bool:
    req = v.request
    outcomes_ok, num, den = True, 0, 0
    for d in (x for x in v.deliveries if (x.ad_id, x.scope_id) == (ad_id, scope_id)):
        snaps = sorted((o for o in v.outcome_reports if o.delivery_id == d.delivery_id and o.event == req.success_event
                        and o.stage == "outcome" and not (o.measurement_definition or "").startswith("Operational dashboard export")),
                       key=lambda o: (o.reported_on, o.report_id))
        secs = sorted((x for x in v.secondary_reports if x.delivery_id == d.delivery_id and x.metric == req.secondary_metric),
                      key=lambda x: (x.reported_on, x.report_id))
        if not snaps or snaps[-1].count is None or not secs or secs[-1].numerator is None:
            outcomes_ok = False
            continue
        num += secs[-1].numerator
        den += secs[-1].denominator or 0
    return outcomes_ok and den > 0 and _passes(req, 100 * num / den)


def _visible_ids(v: CaseView) -> set[str]:
    ids = {v.request.case_id, v.request.campaign_id}
    ids |= {s.scope_id for s in v.scopes} | set(v.ads) | {d.delivery_id for d in v.deliveries}
    ids |= {r.report_id for r in v.outcome_reports} | {r.report_id for r in v.secondary_reports}
    ids |= {l.limit_id for l in v.ad_limits} | {a.comparison_id for a in v.ab_arms} | {s.segment_report_id for s in v.video_segments}
    return ids


def check_row(v: CaseView, row: dict[str, str]) -> list[str]:
    cid, req = row["case_id"], v.request
    errs: list[str] = []
    cells = {}
    for col in OUTPUT_COLUMNS:
        if not col.endswith("_json"):
            continue
        try:
            value = json.loads(row[col])
        except json.JSONDecodeError as exc:
            errs.append(f"{cid} {col}: invalid JSON ({exc})")
            continue
        if row[col] != compact(value):
            errs.append(f"{cid} {col}: not compact single-line JSON")
        if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
            errs.append(f"{cid} {col}: not an array of objects")
        cells[col] = value if isinstance(value, list) else []
    allocs = cells.get("allocations_json", [])
    pairs = _eligible_pairs(v)
    total, per_scope = 0, {}
    for a in allocs:
        ad, sc, amt = a.get("ad_variant_id"), (a.get("scope") or {}).get("scope_id"), a.get("allocation_usd")
        if not isinstance(amt, int) or amt <= 0:
            errs.append(f"{cid} allocation {ad}/{sc}: amount {amt!r} is not a positive integer")
            continue
        if not isinstance(ad, str) or not isinstance(sc, str) or (ad, sc) not in pairs:
            errs.append(f"{cid} E-2 allocation {ad}/{sc} is not an eligible campaign pair")
            continue
        if not _fundable(v, ad, sc):
            errs.append(f"{cid} E-1 allocation {ad}/{sc} is not fundable")
        if amt > _ad_limit(v, ad, sc) + 1e-9:
            errs.append(f"{cid} A-1 allocation {ad}/{sc} exceeds its ad limit")
        total += amt
        per_scope[sc] = per_scope.get(sc, 0) + amt
    for sc, amt in per_scope.items():
        if amt > _scope_limit(v, sc) + 1e-9:
            errs.append(f"{cid} A-1 scope {sc} allocated {amt} above its cap")
    d = read_case(v)
    amounts = [usd for when, usd in d.shared_cap_amounts if when <= req.as_of]
    if d.shared_cap_ads and amounts:
        cap = max((when, usd) for when, usd in d.shared_cap_amounts if when <= req.as_of)[1]
        covered = sum(a.get("allocation_usd", 0) for a in allocs if a.get("ad_variant_id") in d.shared_cap_ads)
        if covered > float(cap) + 1e-9:
            errs.append(f"{cid} S-1 covered ads allocated {covered} above the shared cap {cap}")
    if total > req.budget_usd + 1e-9:
        errs.append(f"{cid} A-1 allocations {total} exceed budget {req.budget_usd}")
    try:
        if not math.isclose(float(row["unallocated_budget_usd"]), req.budget_usd - total, abs_tol=1e-6):
            errs.append(f"{cid} A-1 unallocated {row['unallocated_budget_usd']} != budget - allocations")
    except ValueError:
        errs.append(f"{cid} unallocated_budget_usd is not a number")
    for m in cells.get("decision_metrics_json", []):
        sec, pri = m.get("secondary", {}), m.get("primary", {})
        if pri.get("status") not in STATUSES or sec.get("status") not in STATUSES:
            errs.append(f"{cid} decision metric status outside the vocabulary")
        if sec.get("status") == "pending" and sec.get("meets_limit") is not None:
            errs.append(f"{cid} E-1 pending secondary with a meets_limit verdict")
        for side in (pri, sec):
            measured = side.get("status") == "confirmed"
            if measured != isinstance(side.get("value"), (int, float)) or isinstance(side.get("value"), bool):
                errs.append(f"{cid} {m.get('ad_variant_id')} {side.get('name')}: a confirmed value must be a number "
                            f"(0 for a measured zero) and an unmeasured one null")
        if sec.get("numerator") is not None and sec.get("denominator"):
            if sec.get("meets_limit") != _passes(req, 100 * sec["numerator"] / sec["denominator"]):
                errs.append(f"{cid} meets_limit inconsistent with the counts for {m.get('ad_variant_id')}")
    visible = _visible_ids(v)
    for e in cells.get("evidence_refs_json", []):
        if e.get("source_id") not in visible:
            errs.append(f"{cid} X-1 evidence {e.get('source_id')} is not visible at the cutoff")
    for c in cells.get("comparisons_json", []):
        if c.get("status") not in ("analyzed", "proposed"):
            errs.append(f"{cid} comparison status {c.get('status')!r}")
        if c.get("status") == "proposed" and c.get("comparison_id") is not None:
            errs.append(f"{cid} proposed comparison has a comparison_id")
        for k in ("arms", "varied", "held_fixed"):
            if not isinstance(c.get(k), list) or not all(isinstance(x, str) for x in c.get(k, [])):
                errs.append(f"{cid} comparison {k} is not a list of strings")
    for c in cells.get("creative_recommendations_json", []):
        if c.get("ad_variant_id") is not None and c["ad_variant_id"] not in v.ads:
            errs.append(f"{cid} creative recommendation names an unknown ad")
    if not row["rationale"].strip() or "\n" in row["rationale"]:
        errs.append(f"{cid} rationale empty or multi-line")
    return errs


def file_problems(path: Path, ds: Dataset, case_ids: list[str]) -> list[str]:
    """Every contract problem in an output file; file-level problems stop the row checks."""
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return [f"{path}: starts with a UTF-8 BOM"]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [f"{path}: not UTF-8 ({exc})"]
    if "\r" in text:
        return [f"{path}: CR line endings found"]
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != OUTPUT_COLUMNS:
        return [f"{path}: header {reader.fieldnames} does not match the contract"]
    rows = list(reader)
    if [r["case_id"] for r in rows] != case_ids:
        return [f"{path}: {len(rows)} rows; case ids do not match the request file one-to-one in order"]
    return [e for r in rows for e in check_row(case_view(ds, r["case_id"]), r)]


def validate_file(path: Path, ds: Dataset, case_ids: list[str]) -> int:
    errs = file_problems(path, ds, case_ids)
    if errs:
        raise ValidationError(f"{len(errs)} contract violations, e.g. " + "; ".join(errs[:5]))
    return len(case_ids)
