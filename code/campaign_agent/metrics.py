"""Per (ad, scope) metrics from the visible reports (CONTRACT §3)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from campaign_agent.io_dataset import CaseView, OutcomeReport, Request, SecondaryReport

NON_QUALIFYING_SNAPSHOT = "Operational dashboard export"


@dataclass(frozen=True)
class PairMetrics:
    ad_id: str
    scope_id: str
    delivery_ids: tuple[str, ...]
    spend_usd: float
    outcomes: int
    outcome_status: str
    outcome_report_ids: tuple[str, ...]
    numerator: int | None
    denominator: int | None
    secondary_status: str
    secondary_pct: float | None
    meets_limit: bool | None
    secondary_report_ids: tuple[str, ...]


def _latest(rows: list):
    return max(rows, key=lambda r: (r.reported_on, r.report_id)) if rows else None


def latest_outcome(v: CaseView, delivery_id: str) -> OutcomeReport | None:
    rows = [r for r in v.outcome_reports if r.delivery_id == delivery_id and r.event == v.request.success_event
            and r.stage == "outcome" and not (r.measurement_definition or "").startswith(NON_QUALIFYING_SNAPSHOT)]
    return _latest(rows)


def latest_secondary(v: CaseView, delivery_id: str) -> SecondaryReport | None:
    return _latest([r for r in v.secondary_reports if r.delivery_id == delivery_id and r.metric == v.request.secondary_metric])


def meets(req: Request, pct: float) -> bool:
    return pct <= req.secondary_limit_pct if req.secondary_operator == "<=" else pct >= req.secondary_limit_pct


def pair_metrics(v: CaseView, ad_id: str, scope_id: str) -> PairMetrics:
    dels = [d for d in v.deliveries if d.ad_id == ad_id and d.scope_id == scope_id]
    outcomes, num, den = 0, 0, 0
    o_status, s_status = "confirmed", "confirmed"
    o_ids, s_ids = [], []
    for d in dels:
        o = latest_outcome(v, d.delivery_id)
        if o is None:
            o_status = "unavailable"
        else:
            o_ids.append(o.report_id)
            if o.count is None:
                o_status = "pending" if o_status == "confirmed" else o_status
            else:
                outcomes += o.count
        s = latest_secondary(v, d.delivery_id)
        if s is None:
            s_status = "unavailable"
        else:
            s_ids.append(s.report_id)
            if s.numerator is None:
                s_status = "pending" if s_status == "confirmed" else s_status
            else:
                num, den = num + s.numerator, den + (s.denominator or 0)
    if s_status == "confirmed" and den == 0:
        s_status = "unavailable"
    pct = 100 * num / den if s_status == "confirmed" else None
    return PairMetrics(
        ad_id, scope_id, tuple(d.delivery_id for d in dels), sum(d.spend_usd for d in dels), outcomes, o_status,
        tuple(o_ids), num if s_status == "confirmed" else None, den if s_status == "confirmed" else None,
        s_status, pct, None if pct is None else meets(v.request, pct), tuple(s_ids),
    )


def unit_value(req: Request, contribution: Decimal | None) -> float | None:
    """Value per qualifying outcome net of the per-order incentive (A-01)."""
    base = float(contribution) if contribution is not None else req.outcome_value_usd
    return None if base is None else base - (req.incentive_cost_usd or 0.0)


def net_value(req: Request, outcomes: float, spend: float, contribution: Decimal | None) -> float | None:
    value = unit_value(req, contribution)
    return None if value is None else outcomes * value - spend


def primary_value(req: Request, m: PairMetrics, contribution: Decimal | None = None) -> float | int | None:
    if m.outcome_status != "confirmed":
        return None
    if req.objective == "cost_per_outcome":
        return round(m.spend_usd / m.outcomes, 2) if m.outcomes else None
    if req.objective == "max_confirmed_outcomes":
        return m.outcomes
    nv = net_value(req, m.outcomes, m.spend_usd, contribution)
    return None if nv is None else round(nv, 2)


def objective_rank(req: Request, outcomes: float, spend: float, contribution: Decimal | None = None) -> float:
    """Lower is better. CPO ascending; outcomes descending; net value per dollar of spend descending (A-16)."""
    if req.objective == "cost_per_outcome":
        return spend / outcomes if outcomes else math.inf
    if req.objective == "max_confirmed_outcomes":
        return -outcomes
    nv = net_value(req, outcomes, spend, contribution)
    return math.inf if nv is None or not spend else -nv / spend


def metric_rate(v: CaseView, ad_id: str, scope_id: str, metric: str) -> float | None:
    """Pooled rate of any secondary metric from the latest visible report per delivery; None unless all are settled."""
    num = den = 0
    for d in (x for x in v.deliveries if (x.ad_id, x.scope_id) == (ad_id, scope_id)):
        rep = _latest([r for r in v.secondary_reports if r.delivery_id == d.delivery_id and r.metric == metric])
        if rep is None or rep.numerator is None or not rep.denominator:
            return None
        num, den = num + rep.numerator, den + rep.denominator
    return 100 * num / den if den else None

