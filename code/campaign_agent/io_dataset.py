from __future__ import annotations

import csv
import os
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REQUEST_FILES = ("marketing_requests.csv", "sample_marketing_requests.csv")


class DatasetError(RuntimeError):
    pass


@dataclass(frozen=True)
class Request:
    case_id: str
    campaign_id: str
    question: str
    as_of: date
    decision_deadline: date
    budget_usd: float
    objective: str
    success_event: str
    outcome_value_usd: float | None
    incentive_cost_usd: float | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: float
    is_sample: bool


@dataclass(frozen=True)
class Ad:
    ad_id: str
    campaign_id: str
    ad_copy: str | None
    cta: str | None
    media_paths: tuple[str, ...]
    ad_source: str
    brand: str


@dataclass(frozen=True)
class Scope:
    scope_id: str
    case_id: str | None
    country: str
    region: str | None
    audience: str
    platform: str
    channel: str
    device: str | None
    os: str | None
    language: str | None
    age_band: str | None
    eligible: bool | None
    max_spend_usd: float | None


@dataclass(frozen=True)
class Delivery:
    delivery_id: str
    scope_id: str
    delivery_date: date
    impressions: int
    clicks: int
    interactions: int | None
    video_starts: int | None
    spend_usd: float
    ad_id: str


@dataclass(frozen=True)
class OutcomeReport:
    report_id: str
    delivery_id: str
    event: str
    stage: str
    count: int | None
    reported_on: date
    settles_on: date | None
    measurement_definition: str | None


@dataclass(frozen=True)
class SecondaryReport:
    report_id: str
    delivery_id: str
    metric: str
    numerator: int | None
    denominator: int | None
    window_days: int
    reported_on: date
    settles_on: date | None


@dataclass(frozen=True)
class AdLimit:
    limit_id: str
    scope_id: str
    ad_id: str
    max_spend_usd: float | None
    remaining_capacity: int | None
    effective_on: date
    reported_on: date
    reason: str


@dataclass(frozen=True)
class AbArm:
    comparison_id: str
    arm_id: str
    delivery_id: str
    assignment_method: str
    changed_element: str
    held_fixed: str
    reported_on: date


@dataclass(frozen=True)
class VideoSegment:
    segment_report_id: str
    delivery_id: str
    segment_start_ms: int
    segment_end_ms: int
    playbacks_at_start: int
    playbacks_at_end: int
    cta_clicks: int | None
    reported_on: date


@dataclass(frozen=True)
class Dataset:
    root: Path
    requests: tuple[Request, ...]
    briefs: dict[str, str]
    ads: dict[str, Ad]
    scopes: dict[str, Scope]
    deliveries: dict[str, Delivery]
    outcome_reports: tuple[OutcomeReport, ...]
    secondary_reports: tuple[SecondaryReport, ...]
    ad_limits: tuple[AdLimit, ...]
    ab_arms: tuple[AbArm, ...]
    video_segments: tuple[VideoSegment, ...]

    def request(self, case_id: str) -> Request:
        for r in self.requests:
            if r.case_id == case_id:
                return r
        raise DatasetError(f"{case_id}: unknown case_id")


@dataclass(frozen=True)
class CaseView:
    """Everything a plan for one request may use: case scopes and records visible at as_of."""

    request: Request
    brief: str
    scopes: tuple[Scope, ...]
    ads: dict[str, Ad]
    deliveries: tuple[Delivery, ...]
    outcome_reports: tuple[OutcomeReport, ...]
    secondary_reports: tuple[SecondaryReport, ...]
    ad_limits: tuple[AdLimit, ...]
    ab_arms: tuple[AbArm, ...]
    video_segments: tuple[VideoSegment, ...]


def resolve_data_dir(explicit: str | None = None) -> Path:
    if explicit and not (Path(explicit) / "marketing_requests.csv").is_file():
        raise DatasetError(f"{explicit} is not the dataset folder (no marketing_requests.csv in it)")
    candidates = [explicit, os.environ.get("CAMPAIGN_DATA_DIR"), Path(__file__).resolve().parents[2] / "dataset"]
    for c in candidates:
        if c and (Path(c) / "marketing_requests.csv").is_file():
            return Path(c).resolve()
    raise DatasetError("dataset not found: pass --data-dir <path to dataset/> or set CAMPAIGN_DATA_DIR")


def _d(v: str | None) -> date | None:
    return date.fromisoformat(v) if v else None


def _f(v: str | None) -> float | None:
    return float(v) if v not in (None, "") else None


def _rows(path: Path, sql: str) -> list[sqlite3.Row]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _requests(root: Path) -> tuple[Request, ...]:
    out = []
    for name in REQUEST_FILES:
        with open(root / name, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                out.append(Request(
                    case_id=r["case_id"], campaign_id=r["campaign_id"], question=r["question"],
                    as_of=date.fromisoformat(r["as_of"]), decision_deadline=date.fromisoformat(r["decision_deadline"]),
                    budget_usd=float(r["budget_usd"]), objective=r["objective"], success_event=r["success_event"],
                    outcome_value_usd=_f(r["outcome_value_usd"]), incentive_cost_usd=_f(r["incentive_cost_usd"]),
                    secondary_metric=r["secondary_metric"], secondary_operator=r["secondary_operator"],
                    secondary_limit_pct=float(r["secondary_limit_pct"]), is_sample=name.startswith("sample_"),
                ))
    return tuple(out)


def _briefs(root: Path) -> dict[str, str]:
    briefs = {}
    for p in sorted((root / "campaign_briefs").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "Campaign ID" in line and "`" in line:
                briefs[line.split("`")[1]] = text
                break
    return briefs


def _ad(r: sqlite3.Row) -> Ad:
    row = dict(r)
    paths = tuple(p.strip() for p in row.pop("media_path").splitlines() if p.strip())
    return Ad(**row, media_paths=paths)


def load_dataset(data_dir: str | Path | None = None) -> Dataset:
    root = resolve_data_dir(str(data_dir) if data_dir else None)
    db = lambda name: root / f"{name}.sqlite"  # noqa: E731
    ads = {r["ad_id"]: _ad(r) for r in _rows(db("ads"), "select * from ads")}
    scopes = {
        r["scope_id"]: Scope(**{**dict(r), "eligible": None if r["eligible"] is None else bool(r["eligible"])})
        for r in _rows(db("case_scopes"), "select * from case_scopes")
    }
    deliveries = {
        r["delivery_id"]: Delivery(**{**dict(r), "delivery_date": date.fromisoformat(r["delivery_date"])})
        for r in _rows(db("delivery_report"), "select * from delivery_report")
    }
    outcomes = tuple(
        OutcomeReport(**{**dict(r), "reported_on": _d(r["reported_on"]), "settles_on": _d(r["settles_on"])})
        for r in _rows(db("outcome_reports"), "select * from outcome_reports order by report_id")
    )
    secondaries = tuple(
        SecondaryReport(**{**dict(r), "reported_on": _d(r["reported_on"]), "settles_on": _d(r["settles_on"])})
        for r in _rows(db("secondary_reports"), "select * from secondary_reports order by report_id")
    )
    limits = tuple(
        AdLimit(**{**dict(r), "effective_on": _d(r["effective_on"]), "reported_on": _d(r["reported_on"])})
        for r in _rows(db("ad_limits"), "select * from ad_limits order by limit_id")
    )
    arms = tuple(
        AbArm(**{**dict(r), "reported_on": _d(r["reported_on"])})
        for r in _rows(db("ab_tests"), "select * from ab_tests order by comparison_id, arm_id, delivery_id")
    )
    segments = tuple(
        VideoSegment(**{**dict(r), "reported_on": _d(r["reported_on"])})
        for r in _rows(db("video_segment_metrics"), "select * from video_segment_metrics order by segment_report_id")
    )
    return Dataset(root, _requests(root), _briefs(root), ads, scopes, deliveries,
                   outcomes, secondaries, limits, arms, segments)


def _visible_limit(lim: AdLimit, as_of: date) -> bool:
    return lim.effective_on <= as_of and lim.reported_on <= as_of


def case_view(ds: Dataset, case_id: str) -> CaseView:
    req = ds.request(case_id)
    if req.campaign_id not in ds.briefs:
        raise DatasetError(f"{case_id}: no brief for {req.campaign_id}")
    scopes = tuple(sorted((s for s in ds.scopes.values() if s.case_id == case_id), key=lambda s: s.scope_id))
    scope_ids = {s.scope_id for s in scopes}
    dels = tuple(sorted(
        (d for d in ds.deliveries.values() if d.scope_id in scope_ids and d.delivery_date <= req.as_of),
        key=lambda d: d.delivery_id,
    ))
    del_ids = {d.delivery_id for d in dels}
    by_delivery = lambda rows: tuple(r for r in rows if r.delivery_id in del_ids and r.reported_on <= req.as_of)  # noqa: E731
    arms_by_cmp: dict[str, list[AbArm]] = defaultdict(list)
    for a in ds.ab_arms:
        arms_by_cmp[a.comparison_id].append(a)
    touched = {a.comparison_id for a in ds.ab_arms if a.delivery_id in del_ids and a.reported_on <= req.as_of}
    return CaseView(
        request=req,
        brief=ds.briefs[req.campaign_id],
        scopes=scopes,
        ads={k: v for k, v in ds.ads.items() if v.campaign_id == req.campaign_id},
        deliveries=dels,
        outcome_reports=by_delivery(ds.outcome_reports),
        secondary_reports=by_delivery(ds.secondary_reports),
        ad_limits=tuple(l for l in ds.ad_limits if l.scope_id in scope_ids and _visible_limit(l, req.as_of)),
        ab_arms=tuple(a for c in sorted(touched) for a in arms_by_cmp[c] if a.reported_on <= req.as_of),
        video_segments=by_delivery(ds.video_segments),
    )
