"""Integrity checks over the dataset, run before every plan and by analysis/data_audit.py."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from campaign_agent.io_dataset import Dataset, case_view

CONTRIBUTION_TERMS = re.compile(r"contribution[^.]*\$\d", re.IGNORECASE)
EXPECTED_ROWS = {
    "requests_scored": 500, "requests_sample": 37, "briefs": 30, "ads": 221, "case_scopes": 1239,
    "delivery_report": 2155, "outcome_reports": 4571, "secondary_reports": 2193, "ad_limits": 792,
    "ab_tests": 210, "video_segment_metrics": 594,
}


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def _check(name: str, bad: list, detail_ok: str = "") -> Check:
    return Check(name, not bad, detail_ok if not bad else f"{len(bad)} violations, e.g. {bad[:5]}")


def row_count_checks(ds: Dataset) -> list[Check]:
    actual = {
        "requests_scored": sum(not r.is_sample for r in ds.requests),
        "requests_sample": sum(r.is_sample for r in ds.requests),
        "briefs": len(ds.briefs), "ads": len(ds.ads), "case_scopes": len(ds.scopes),
        "delivery_report": len(ds.deliveries), "outcome_reports": len(ds.outcome_reports),
        "secondary_reports": len(ds.secondary_reports), "ad_limits": len(ds.ad_limits),
        "ab_tests": len(ds.ab_arms), "video_segment_metrics": len(ds.video_segments),
    }
    return [Check(f"row count {k} == {v}", actual[k] == v, f"actual {actual[k]}") for k, v in EXPECTED_ROWS.items()]


def key_checks(ds: Dataset) -> list[Check]:
    case_ids = [r.case_id for r in ds.requests]
    req_ids = set(case_ids)
    dels = ds.deliveries
    return [
        _check("case_id unique across scored+sample", [c for c, n in Counter(case_ids).items() if n > 1]),
        _check("every request campaign has a brief", [r.case_id for r in ds.requests if r.campaign_id not in ds.briefs]),
        _check("every request has >=1 case scope", sorted(req_ids - {s.case_id for s in ds.scopes.values()})),
        _check("scope.case_id references a request", [s.scope_id for s in ds.scopes.values() if s.case_id and s.case_id not in req_ids]),
        _check("delivery.scope_id exists", [d.delivery_id for d in dels.values() if d.scope_id not in ds.scopes]),
        _check("delivery.ad_id exists", [d.delivery_id for d in dels.values() if d.ad_id not in ds.ads]),
        _check("outcome.delivery_id exists", [r.report_id for r in ds.outcome_reports if r.delivery_id not in dels]),
        _check("secondary.delivery_id exists", [r.report_id for r in ds.secondary_reports if r.delivery_id not in dels]),
        _check("segment.delivery_id exists", [r.segment_report_id for r in ds.video_segments if r.delivery_id not in dels]),
        _check("ab arm delivery_id exists", [a.delivery_id for a in ds.ab_arms if a.delivery_id not in dels]),
        _check("ad_limit scope and ad exist", [l.limit_id for l in ds.ad_limits if l.scope_id not in ds.scopes or l.ad_id not in ds.ads]),
        _check("every media path exists (newline-separated carousels split)",
               [(a.ad_id, m) for a in ds.ads.values() for m in a.media_paths if not (ds.root / m).is_file()]),
    ]


def semantic_checks(ds: Dataset) -> list[Check]:
    scopes, ads, dels = ds.scopes, ds.ads, ds.deliveries
    peer_scope = lambda sid: scopes[sid].case_id is None  # noqa: E731
    req_by_case = {r.case_id: r for r in ds.requests}
    arms_per_cmp = Counter(a.comparison_id for a in {(a.comparison_id, a.arm_id): a for a in ds.ab_arms}.values())
    limit_keys = Counter((l.scope_id, l.ad_id, l.effective_on, l.reported_on) for l in ds.ad_limits)
    return [
        _check("peer scope <=> eligible NULL and cap NULL",
               [s.scope_id for s in scopes.values() if (s.case_id is None) != (s.eligible is None) or (s.case_id is None and s.max_spend_usd is not None)]),
        _check("peer scopes carry only peer ads", [d.delivery_id for d in dels.values() if peer_scope(d.scope_id) and ads[d.ad_id].ad_source != "peer"]),
        _check("case scopes carry only campaign ads", [d.delivery_id for d in dels.values() if not peer_scope(d.scope_id) and ads[d.ad_id].ad_source != "campaign"]),
        _check("case-scope delivery ad belongs to the request campaign",
               [d.delivery_id for d in dels.values() if not peer_scope(d.scope_id) and ads[d.ad_id].campaign_id != req_by_case[str(scopes[d.scope_id].case_id)].campaign_id]),
        _check("ineligible case scope has NULL cap", [s.scope_id for s in scopes.values() if s.eligible is False and s.max_spend_usd is not None]),
        _check("no case-scope delivery dated after its case as_of",
               [d.delivery_id for d in dels.values() if not peer_scope(d.scope_id) and d.delivery_date > req_by_case[str(scopes[d.scope_id].case_id)].as_of]),
        _check("outcome pending <=> count NULL and settles_on set",
               [r.report_id for r in ds.outcome_reports if (r.count is None) != (r.settles_on is not None)]),
        _check("secondary pending <=> numerator NULL and settles_on set",
               [r.report_id for r in ds.secondary_reports if (r.numerator is None) != (r.settles_on is not None)]),
        _check("secondary denominator never NULL", [r.report_id for r in ds.secondary_reports if r.denominator is None]),
        _check("every comparison has >= 2 arms", [c for c, n in arms_per_cmp.items() if n < 2]),
        _check("ad_limit (scope, ad, effective_on, reported_on) unique", [k for k, n in limit_keys.items() if n > 1]),
        _check("budgets, scope caps and ad caps are whole dollars",
               [r.case_id for r in ds.requests if r.budget_usd % 1]
               + [s.scope_id for s in scopes.values() if s.max_spend_usd is not None and s.max_spend_usd % 1]
               + [l.limit_id for l in ds.ad_limits if l.max_spend_usd is not None and l.max_spend_usd % 1]),
        _check("ad_limit always has max_spend_usd", [l.limit_id for l in ds.ad_limits if l.max_spend_usd is None]),
        _check("net_value without CSV value states contribution terms in the question or a limit visible at as_of",
               [r.case_id for r in ds.requests if r.objective == "net_value" and r.outcome_value_usd is None
                and not CONTRIBUTION_TERMS.search(r.question)
                and not any(CONTRIBUTION_TERMS.search(l.reason) for l in case_view(ds, r.case_id).ad_limits)]),
    ]


def case_view_checks(ds: Dataset) -> list[Check]:
    no_success, no_secondary = [], []
    for r in ds.requests:
        v = case_view(ds, r.case_id)
        if not any(o.event == r.success_event and o.stage == "outcome" for o in v.outcome_reports):
            no_success.append(r.case_id)
        if r.secondary_metric not in {s.metric for s in v.secondary_reports}:
            no_secondary.append(r.case_id)
    return [
        _check("success_event has a visible outcome report in every case", no_success),
        _check("request secondary_metric has a visible report in every case", no_secondary),
    ]


def run_checks(ds: Dataset) -> list[Check]:
    return row_count_checks(ds) + key_checks(ds) + semantic_checks(ds) + case_view_checks(ds)
