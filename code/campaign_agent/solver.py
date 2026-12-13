"""Allocation: ranking, caps, shared caps, indivisible blocks, creative gates (CONTRACT §5, §8)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from campaign_agent.directives import Directives
from campaign_agent.eligibility import (GateScore, Terms, _num, ad_cap, decision_pairs, effective_terms, exclusion_reason,
                                        compare_elements, content_words, gate_elements, names_language, gate_score, latest_limit, scope_cap)
from campaign_agent.io_dataset import CaseView
from campaign_agent.metrics import PairMetrics, metric_rate, net_value, objective_rank, pair_metrics


class InvariantError(RuntimeError):
    pass


@dataclass(frozen=True)
class Evidence:
    """Model-read inputs, already validated: media tags per ad, placement-note elements, question reading."""
    tags: dict[str, dict[str, str]]
    requirements: dict[str, tuple[tuple[str, ...], tuple[str, ...]]]
    question: object | None = None


@dataclass(frozen=True)
class Allocation:
    ad_id: str
    scope_id: str
    amount: int
    binding: str


@dataclass(frozen=True)
class BlockOption:
    ad_id: str
    scope_id: str
    limit_id: str
    price: float
    projected: int
    rank: float
    disqualified: str


@dataclass(frozen=True)
class SolveResult:
    case_id: str
    budget: float
    allocations: tuple[Allocation, ...]
    metrics: tuple[PairMetrics, ...]
    exclusions: tuple[tuple[str, str, str], ...]
    ranking: tuple[tuple[str, str, float], ...]
    gate_scores: tuple[GateScore, ...]
    blocks: tuple[BlockOption, ...]
    min_outcome_checks: tuple[tuple[str, str, int, int, bool], ...]
    shared_cap_used: float | None
    terms: Terms
    blockers: tuple[str, ...] = field(default=())
    placement_log: tuple[tuple[str, str, int, str | None, tuple[str, ...]], ...] = field(default=())
    option_log: tuple[str, ...] = field(default=())

    @property
    def unallocated(self) -> float:
        return self.budget - sum(a.amount for a in self.allocations)


def _gate(v: CaseView, d: Directives, ev: Evidence | None) -> dict[str, GateScore]:
    elements = gate_elements(d.creative_gate) if d.creative_gate else []
    if not elements:
        return {}
    ads = [v.ads[a] for a in sorted({a for a, _ in decision_pairs(v)}, key=_num)]
    tags = ev.tags if ev else {}
    required = [e.replace("|", " ") for e, neg in elements if not neg]
    excluded = [e for e, neg in elements if neg]
    result = compare_elements(required, excluded, ads, tags, file_name=True)
    out = {}
    for ad in ads:
        matched, missing, present = result[ad.ad_id]
        absent = [f"no {e} (absent)" for e in excluded if not any(x.startswith(e + " (") for x in present)]
        score = len(matched) + len(absent) if matched else 0
        out[ad.ad_id] = GateScore(ad.ad_id, score, len(matched), tuple(matched + absent),
                                  tuple(missing + [f"no {e}" for e in excluded if any(x.startswith(e + " (") for x in present)]))
    return out


def _placement_scores(v: CaseView, d: Directives, ev: Evidence, pairs) -> dict[tuple[str, str], tuple[int, str | None, list[str]]]:
    """(matched required elements, failing reason or None, log) per pair under a placement note or a creative
    requirement read from the question. Candidates in the same scope are compared with each other."""
    asked = [e for req in ev.question.creative_requirements for e in req] if ev.question is not None else []  # type: ignore[attr-defined]
    notes_by_pair = {}
    for a, s in pairs:
        lim = latest_limit(v, a, s)
        notes = [r for r in d.limit_requirements if lim is not None and r.limit_id == lim.limit_id]
        if notes or asked:
            notes_by_pair[(a, s)] = notes
    out = {}
    for scope in sorted({s for _, s in notes_by_pair}, key=_num):
        group = [(a, s) for a, s in notes_by_pair if s == scope]
        candidates = [v.ads[a] for a, _ in group]
        for a, s in group:
            # each pair is judged on its own latest note (plus question requirements), compared with its competitors
            texts = sorted({r.text for r in notes_by_pair[(a, s)]})
            required = [e for t in texts for e in ev.requirements[t][0] if content_words(e)] + [e for e in asked if content_words(e)]
            excluded = [e for t in texts for e in ev.requirements[t][1] if content_words(e)]
            result = compare_elements(list(dict.fromkeys(required)), list(dict.fromkeys(excluded)), candidates, ev.tags, file_name=False)
            matched, missing, present = result[a]
            wrong_language = [e for e in missing if names_language(e)]
            reason = (f"placement note excludes {present[0]}" if present
                      else f"placement note requires {wrong_language[0]}" if wrong_language
                      else "placement note requirement not shown" if required and not matched else None)
            out[(a, s)] = (len(matched), reason, matched + [f"missing: {e}" for e in missing] + [f"excluded present: {e}" for e in present])
    return out


def _min_outcome_checks(v: CaseView, d: Directives, ms: dict[tuple[str, str], PairMetrics]) -> list[tuple[str, str, int, int, bool]]:
    if d.min_outcomes is None:
        return []
    confirmed = [m for m in ms.values() if m.outcome_status == "confirmed"]
    if confirmed and d.min_outcomes > min(m.outcomes for m in confirmed):
        raise InvariantError(f"{v.request.case_id}: M-1 tripwire, N={d.min_outcomes} exceeds the smallest confirmed count")
    return [(m.ad_id, m.scope_id, m.outcomes, d.min_outcomes, m.outcomes >= d.min_outcomes) for m in confirmed]


def _blocks(v: CaseView, d: Directives, terms: Terms, ms: dict[tuple[str, str], PairMetrics], fundable: set[tuple[str, str]]) -> list[BlockOption]:
    req = v.request
    out = []
    for (ad, sc), m in ms.items():
        lim = latest_limit(v, ad, sc)
        if lim is None or lim.limit_id not in d.block_limits:
            continue
        price = lim.max_spend_usd or 0.0
        projected = math.floor(price / m.spend_usd * m.outcomes) if m.spend_usd else 0
        contribution = terms.contribution.get(ad)
        rank = objective_rank(req, projected, price, contribution)
        nv = net_value(req, projected, price, contribution)
        reason = ("not fundable: " + (exclusion_reason(m, 1, 1) or "")) if (ad, sc) not in fundable and exclusion_reason(m, 1, 1) \
            else "price above scope cap" if price > scope_cap(v, sc) \
            else "price above budget" if price > req.budget_usd \
            else "price above ad limit" if price > ad_cap(v, ad, sc) \
            else "net value not positive" if req.objective == "net_value" and (nv is None or nv <= 0) \
            else ""
        out.append(BlockOption(ad, sc, lim.limit_id, price, projected, rank, reason))
    return sorted(out, key=lambda b: (b.rank, _num(b.ad_id)))


def _booking_options(v: CaseView, d: Directives, pairs: set[tuple[str, str]]) -> tuple[list[Allocation], list[str]]:
    """Fixed options from the question: each at most once, the bundle never with an overlapping standalone buy,
    within budget, scope and ad caps, the combined projected rate and any per-market cap; most orders, then least spend."""
    from itertools import combinations
    req = v.request
    scope_of = {s.region: s.scope_id for s in v.scopes if s.eligible}
    best, log = None, []
    for k in range(1, len(d.booking_options) + 1):
        for combo in combinations(d.booking_options, k):
            parts = [p for _, ps in combo for p in ps]
            names = [n for n, _ in combo]
            unknown = sorted({region for _, region, *_ in parts if region not in scope_of})
            if unknown:
                log.append(f"{' + '.join(names)} — rejected: no eligible scope for {', '.join(unknown)}")
                continue
            keys = [(ad, scope_of[region]) for ad, region, *_ in parts]
            bundled = any(len(ps) > 1 for _, ps in combo)
            spend: dict[tuple[str, str], float] = {}
            for key, (_, _, usd, *_r) in zip(keys, parts):
                spend[key] = spend.get(key, 0.0) + float(usd)
            installs = sum(p[4] for p in parts)
            uninstalls = sum(p[5] for p in parts)
            market: dict[str, tuple[int, int]] = {}
            for (ad, sc), p in zip(keys, parts):
                i, u = market.get(sc, (0, 0))
                market[sc] = (i + p[4], u + p[5])
            why = ("overlaps" if d.booking_overlap and bundled and k > 1
                   else "not an eligible pair" if any(key not in pairs for key in keys)
                   else "over budget" if sum(spend.values()) > req.budget_usd
                   else "over a cap" if any(amt > min(scope_cap(v, sc), ad_cap(v, ad, sc)) for (ad, sc), amt in spend.items())
                   else "combined rate over the limit" if d.booking_rollout_limit is not None and 100 * uninstalls > float(d.booking_rollout_limit) * installs
                   else "a market over its cap" if d.booking_market_cap is not None and any(100 * u > float(d.booking_market_cap) * i for i, u in market.values())
                   else "")
            orders = sum(p[3] for p in parts)
            log.append(f"{' + '.join(names)}: ${sum(spend.values()):g}, {orders} orders, {uninstalls}/{installs} uninstalls"
                       + (f" — rejected: {why}" if why else ""))
            if not why and (best is None or (orders, -sum(spend.values())) > (best[0], -sum(best[1].values()))):
                best = (orders, spend)
    allocs = [] if best is None else [Allocation(ad, sc, int(amt), "fixed booking option") for (ad, sc), amt in sorted(best[1].items())]
    return allocs, log


def solve(v: CaseView, d: Directives, ev: Evidence | None = None) -> SolveResult:
    req = v.request
    terms = effective_terms(d, req.as_of)
    if d.secondary_floor is not None and (req.secondary_operator, req.secondary_limit_pct) != (">=", float(d.secondary_floor)):
        raise InvariantError(f"{req.case_id}: stated audited-rate floor {d.secondary_floor}% disagrees with the request limit")
    pairs = decision_pairs(v)
    ms = {(a, s): pair_metrics(v, a, s) for a, s in pairs}
    gates = _gate(v, d, ev)
    placement = _placement_scores(v, d, ev, ms) if ev else {}
    gates_2 = ev.question.secondary_gates if ev and ev.question is not None else ()  # type: ignore[attr-defined]
    room = {s.scope_id: scope_cap(v, s.scope_id) for s in v.scopes if s.eligible}
    exclusions, fundable = [], set()
    for (a, s), m in ms.items():
        reason = exclusion_reason(m, room[s], ad_cap(v, a, s))
        if reason is None and gates and gates[a].positive_matches == 0:
            reason = "creative gate: no required element matched"
        if reason is None and gates and gates[a].score < max(g.score for g in gates.values()):
            reason = "creative gate: a higher-scoring candidate wins"
        if reason is None and (a, s) in placement and placement[(a, s)][1]:
            reason = placement[(a, s)][1]
        if reason is None and (a, s) in placement:
            top = max(n for (b, sc), (n, why, _) in placement.items() if sc == s and not why)
            if placement[(a, s)][0] < top:
                reason = "placement note: a higher-scoring candidate wins"
        for g in gates_2:
            if reason is None:
                rate = metric_rate(v, a, s, g.metric)
                if rate is None:
                    reason = f"second audit check ({g.metric}) not settled"
                elif not (rate <= g.limit_pct if g.operator == "<=" else rate >= g.limit_pct):
                    reason = f"second audit check fails: {g.metric} {rate:.2f}% vs {g.operator}{g.limit_pct:g}%"
        if reason:
            exclusions.append((a, s, reason))
        else:
            fundable.add((a, s))
    checks = _min_outcome_checks(v, d, ms)
    blockers = []
    if gates and not any(g.positive_matches for g in gates.values()):
        blockers.append("creative gate unresolved: no candidate matches a required element" + ("" if ev else "; awaiting media tags (A-25)"))
    if ev is None:
        for r in d.limit_requirements:
            if (r.ad_id, r.scope_id) in fundable:
                blockers.append(f"limit-note creative requirement on {r.ad_id}/{r.scope_id} ({r.limit_id}) unverified until media tags exist")
    else:
        for sc in sorted({s for _, s in placement}, key=_num):
            if not any(p[1] == sc and p in fundable for p in placement):
                blockers.append(f"placement note in {sc}: no candidate shows the required elements")
        if ev.question is not None and not (d.block_mode or d.booking_options or d.single_booking):
            blockers += [f"booking options not modelled: {o}" for o in ev.question.booking_options]  # type: ignore[attr-defined]
    blockers += [f"model queue: {s}" for _, s in d.model_queue]

    allocations: list[Allocation] = []
    option_log: list[str] = []
    ranking: list[tuple[str, str, float]] = []
    block_options: list[BlockOption] = []
    shared_used = None
    budget = req.budget_usd
    if d.booking_options:
        allocations, option_log = _booking_options(v, d, set(ms))
    elif d.block_mode:
        block_options = _blocks(v, d, terms, ms, fundable)
        pick = next((b for b in block_options if not b.disqualified), None)
        if pick:
            allocations.append(Allocation(pick.ad_id, pick.scope_id, int(pick.price), "indivisible block price"))
    else:
        def key(p: tuple[str, str]):
            m = ms[p]
            safer = (m.secondary_pct if req.secondary_operator == "<=" else -(m.secondary_pct or 0.0)) if m.secondary_pct is not None else math.inf
            gate = -(gates[p[0]].score if gates else 0) - (placement[p][0] if p in placement else 0)
            return (gate, objective_rank(req, m.outcomes, m.spend_usd, terms.contribution.get(p[0])), safer, _num(p[0]), _num(p[1]))
        shared_ads, shared_room = (terms.shared_cap[0], float(terms.shared_cap[1])) if terms.shared_cap else (frozenset(), math.inf)
        for p in sorted(fundable, key=key):
            a, s = p
            ranking.append((a, s, key(p)[1]))
            limits = {"scope cap": room[s], "ad limit": ad_cap(v, a, s), "budget": budget}
            if a in shared_ads:
                limits["shared cap"] = shared_room
            binding = min(limits, key=lambda k: limits[k])
            amount = math.floor(limits[binding])
            if amount <= 0:
                continue
            allocations.append(Allocation(a, s, amount, binding))
            if d.single_booking:
                break
            room[s] -= amount
            budget -= amount
            if a in shared_ads:
                shared_room -= amount
        if terms.shared_cap:
            shared_used = float(terms.shared_cap[1]) - shared_room
    result = SolveResult(req.case_id, req.budget_usd, tuple(allocations), tuple(ms.values()), tuple(exclusions),
                         tuple(ranking), tuple(gates.values()), tuple(block_options), tuple(checks), shared_used,
                         terms, tuple(blockers),
                         tuple((a, s, n, why, tuple(log)) for (a, s), (n, why, log) in sorted(placement.items())),
                         tuple(option_log))
    check_invariants(v, d, result)
    return result


def check_invariants(v: CaseView, d: Directives, r: SolveResult) -> None:
    cid = r.case_id
    total = sum(a.amount for a in r.allocations)
    if not 0 <= total <= r.budget + 1e-9:
        raise InvariantError(f"{cid}: A-1 allocations {total} outside [0, budget {r.budget}]")
    per_scope: dict[str, int] = {}
    for a in r.allocations:
        m = next(x for x in r.metrics if (x.ad_id, x.scope_id) == (a.ad_id, a.scope_id))
        if m.outcome_status != "confirmed" or m.meets_limit is not True:
            raise InvariantError(f"{cid}: E-1 funded {a.ad_id}/{a.scope_id} is not fundable")
        if v.ads[a.ad_id].ad_source != "campaign" or not any(s.scope_id == a.scope_id and s.eligible for s in v.scopes):
            raise InvariantError(f"{cid}: E-2 funded pair outside the case's eligible campaign pairs")
        if a.amount > ad_cap(v, a.ad_id, a.scope_id) + 1e-9:
            raise InvariantError(f"{cid}: A-1 {a.ad_id}/{a.scope_id} exceeds its ad limit")
        per_scope[a.scope_id] = per_scope.get(a.scope_id, 0) + a.amount
    for s, amt in per_scope.items():
        if amt > scope_cap(v, s) + 1e-9:
            raise InvariantError(f"{cid}: A-1 scope {s} over its cap")
    cap = r.terms.shared_cap
    if cap and sum(a.amount for a in r.allocations if a.ad_id in cap[0]) > float(cap[1]) + 1e-9:
        raise InvariantError(f"{cid}: S-1 shared cap exceeded")
    for a in r.allocations:
        if a.binding == "indivisible block price":
            b = next(x for x in r.blocks if x.ad_id == a.ad_id and x.scope_id == a.scope_id)
            if b.disqualified or a.amount != int(b.price):
                raise InvariantError(f"{cid}: B-1 block booked when disqualified or trimmed")
