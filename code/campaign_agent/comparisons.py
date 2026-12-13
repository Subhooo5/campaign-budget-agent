"""Completed A/B comparisons and proposed tests (CONTRACT §6)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from campaign_agent.directives import Directives
from campaign_agent.eligibility import _num
from campaign_agent.io_dataset import CaseView, Scope
from campaign_agent.metrics import latest_outcome, latest_secondary, meets
from campaign_agent.solver import SolveResult

TEST_ASK = re.compile(
    r"\b(propose|recommend|draft|sketch|specify|design|suggest|give|assess|write)\b[^.?]*\b(tests?|comparison|experiment|follow-up)\b"
    r"|\bhow would you test\b|\bwhat to test\b|\btestable\b|\bnext test\b|\btwo-arm\b|\bwhat should happen to the test\b",
    re.IGNORECASE)
WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
SCRIPTS = (("mr/hi", "ऀ", "ॿ"), ("te", "ఀ", "౿"), ("ko", "가", "힯"), ("ja", "぀", "ヿ"))
SPANISH = re.compile(r"\b(el|la|los|las|para|con|tu|tus|y|en|del)\b", re.IGNORECASE)


def copy_language(text: str | None) -> str:
    if not text:
        return "none"
    for code, lo, hi in SCRIPTS:
        if any(lo <= ch <= hi for ch in text):
            return code
    return "es" if len(SPANISH.findall(text)) >= 2 else "en"


@dataclass(frozen=True)
class ArmResult:
    arm_id: str
    delivery_ids: tuple[str, ...]
    ad_ids: tuple[str, ...]
    scope_ids: tuple[str, ...]
    spend: float
    outcomes: int | None
    numerator: int | None
    denominator: int | None
    report_ids: tuple[str, ...]


def _arm(v: CaseView, comparison_id: str, arm_id: str) -> ArmResult:
    dids = tuple(sorted({a.delivery_id for a in v.ab_arms if a.comparison_id == comparison_id and a.arm_id == arm_id}, key=_num))
    dels = [d for d in v.deliveries if d.delivery_id in dids]
    outs = [latest_outcome(v, d) for d in dids]
    secs = [latest_secondary(v, d) for d in dids]
    outcomes = None if any(o is None or o.count is None for o in outs) or len(dels) != len(dids) else sum(o.count for o in outs)  # type: ignore[union-attr]
    confirmed = all(s is not None and s.numerator is not None for s in secs) and secs
    return ArmResult(
        arm_id, dids, tuple(sorted({d.ad_id for d in dels}, key=_num)), tuple(sorted({d.scope_id for d in dels}, key=_num)),
        sum(d.spend_usd for d in dels), outcomes,
        sum(s.numerator for s in secs) if confirmed else None, sum(s.denominator or 0 for s in secs) if confirmed else None,  # type: ignore[union-attr,misc]
        tuple(r.report_id for r in [*outs, *secs] if r is not None),
    )


def _differences(v: CaseView, a: ArmResult, b: ArmResult) -> tuple[list[str], list[str]]:
    if not (a.ad_ids and b.ad_ids):
        return [], []
    ad_a, ad_b = v.ads[a.ad_ids[0]], v.ads[b.ad_ids[0]]
    sc_a: Scope = next(s for s in v.scopes if s.scope_id == a.scope_ids[0])
    sc_b: Scope = next(s for s in v.scopes if s.scope_id == b.scope_ids[0])
    fields = {
        "copy language": (copy_language(ad_a.ad_copy), copy_language(ad_b.ad_copy)),
        "ad copy": (ad_a.ad_copy, ad_b.ad_copy),
        "CTA label": (ad_a.cta, ad_b.cta),
        "media asset": (ad_a.media_paths, ad_b.media_paths),
        "audience": (sc_a.audience, sc_b.audience),
        "audience language setting": (sc_a.language, sc_b.language),
        "market": (sc_a.region, sc_b.region),
        "placement": (sc_a.channel, sc_b.channel),
        "arm spend": (round(a.spend, 2), round(b.spend, 2)),
    }
    varied = [k for k, (x, y) in fields.items() if x != y]
    if "copy language" in varied and "ad copy" in varied:
        varied.remove("ad copy")
    return varied, [k for k in fields if k not in varied and not (k == "copy language" and "ad copy" in varied)]


def _arm_text(v: CaseView, arm: ArmResult) -> str:
    req = v.request
    if arm.outcomes is None:
        primary = "outcomes pending"
    elif req.objective == "cost_per_outcome":
        primary = f"{arm.outcomes} outcomes on ${arm.spend:.2f}" + (f" (${arm.spend / arm.outcomes:.2f} each)" if arm.outcomes else "")
    else:
        primary = f"{arm.outcomes} outcomes on ${arm.spend:.2f}"
    if arm.numerator is None or not arm.denominator:
        secondary = "secondary pending"
    else:
        pct = 100 * arm.numerator / arm.denominator
        secondary = f"{pct:.2f}% {req.secondary_metric.replace('_', ' ')} ({arm.numerator}/{arm.denominator}), {'meets' if meets(req, pct) else 'misses'} the {req.secondary_operator}{req.secondary_limit_pct:g}% limit"
    return f"{arm.arm_id}: {primary}; {secondary}"


def analyzed(v: CaseView) -> list[tuple[dict, list[str]]]:
    """(comparison object, report ids it relies on) per completed comparison visible at the cutoff."""
    out = []
    for cid in sorted({a.comparison_id for a in v.ab_arms}, key=_num):
        arms = [_arm(v, cid, arm) for arm in sorted({a.arm_id for a in v.ab_arms if a.comparison_id == cid}, key=_num)]
        varied, held = _differences(v, arms[0], arms[-1]) if len(arms) >= 2 else ([], [])
        isolated = len(varied) == 1
        langs = ""
        if "copy language" in varied or "audience language setting" in varied:
            a0, a1 = (v.ads[x.ad_ids[0]] for x in (arms[0], arms[-1]))
            s0, s1 = (next(s for s in v.scopes if s.scope_id == x.scope_ids[0]) for x in (arms[0], arms[-1]))
            langs = (f" Copy language {copy_language(a0.ad_copy)} vs {copy_language(a1.ad_copy)}; audience language "
                     f"setting {s0.language} vs {s1.language}.")
        credit = (f"The comparison isolates the {varied[0]}, so the difference can be credited to it."
                  if isolated else f"Several elements differ ({', '.join(varied) or 'none found'}), so the result applies to the full ads, not one element.")
        out.append(({
            "status": "analyzed",
            "comparison_id": cid,
            "arms": [a.arm_id for a in arms],
            "varied": varied,
            "held_fixed": held,
            "finding": " ".join(_arm_text(v, a) + "." for a in arms) + " " + credit + langs,
        }, [r for a in arms for r in a.report_ids]))
    return out


def _month_day(text: str, year: int) -> date | None:
    m = re.fullmatch(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})", text.strip())
    if not m:
        return None
    month = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"].index(m.group(1)) + 1
    return date(year, month, int(m.group(2)))


def test_terms(v: CaseView, d: Directives) -> dict:
    """Price, fee and timing stated in the question or in visible limit notes; nothing is inferred."""
    terms: dict = {"price_per_arm": d.test_price_per_arm, "fee": d.test_fee or (Decimal(0) if d.test_price_per_arm else None)}
    for m in d.test_terms:
        name, vals = m.template.name, m.values
        if name == "l_test_floor":
            terms["price_per_arm"], terms["fee"] = vals[0], vals[1]
        elif name == "l_test_media":
            terms["price_per_arm"], terms["fee"] = vals[0], Decimal(0)
        elif name in ("l_test_book", "l_test_slot"):
            terms["needed_per_arm"], terms["per_day"] = int(vals[0]), int(vals[2])
        elif name == "l_test_review_days":
            terms["review_days"] = WORD_NUMBERS.get(vals[0])
        elif name == "l_test_start_review":
            terms["start"] = _month_day(vals[0], v.request.as_of.year)
            terms["review_days"] = WORD_NUMBERS.get(vals[1])
        elif name == "l_test_slot_date":
            terms["start"] = _month_day(vals[1], v.request.as_of.year)
        elif name == "l_test_overlay_begins":
            terms["start"] = vals[1]
        elif name == "l_quote_standard":
            terms.setdefault("quotes", []).append(("standard", vals[0], int(vals[1]), int(vals[2]), int(vals[3])))
        elif name == "l_quote_accelerated":
            terms.setdefault("quotes", []).append(("accelerated", vals[0], int(vals[1]), int(vals[3]), int(vals[2])))
    start: date | None = terms.get("start")
    needed: int | None = terms.get("needed_per_arm")
    per_day: int | None = terms.get("per_day")
    review: int | None = terms.get("review_days")
    if start is not None and needed is not None and per_day and review is not None:
        terms["result_date"] = start + timedelta(days=math.ceil(needed / per_day) + review)
    return terms


def proposed(v: CaseView, d: Directives, r: SolveResult) -> list[dict]:
    req = v.request
    if not (TEST_ASK.search(req.question) or d.test_deadline or d.test_price_per_arm is not None):
        return []
    if d.test_condition_ad:
        m = next((x for x in r.metrics if x.ad_id == d.test_condition_ad), None)
        if m is None or m.outcome_status != "confirmed" or m.outcomes != 0:
            return []
        base = d.test_condition_ad
    else:
        base = r.allocations[0].ad_id if r.allocations else (r.metrics[0].ad_id if r.metrics else None)
    if base is None:
        return []
    metric = req.secondary_metric.replace("_", " ")
    rule = (f"Switch if the edited version lowers {'cost per qualifying outcome' if req.objective == 'cost_per_outcome' else 'the primary metric'}"
            f" and {metric} stays {'at or below' if req.secondary_operator == '<=' else 'at or above'} {req.secondary_limit_pct:g}% after both arms settle.")
    test = {
        "status": "proposed",
        "comparison_id": None,
        "arms": [f"current {base}", f"{base} with one edited element"],
        "varied": [d.test_question or "one creative element"],
        "held_fixed": ["audience", "placement", "offer", "CTA", "spend per arm"],
        "decision_rule": rule,
    }
    terms = test_terms(v, d)
    use_by = _month_day(d.test_deadline, req.as_of.year) if d.test_deadline else None
    if terms.get("quotes") and terms.get("start") is not None and terms.get("review_days") is not None:
        # quote = (slot, total cost, needed per arm, available per arm, delivered per arm per day); the question asks
        # for the largest feasible slot that settles by the use-by date.
        rows = []
        for slot, cost, needed, available, per_day in terms["quotes"]:
            done = terms["start"] + timedelta(days=math.ceil(needed / per_day) + terms["review_days"])
            feasible = available >= needed and float(cost) <= r.unallocated and (use_by is None or done <= use_by)
            rows.append((feasible, needed, slot, float(cost), done))
        feasible, _, slot, cost, done = max(rows, key=lambda x: (x[0], x[1] if x[0] else -x[4].toordinal()))
        test.update({"slot": slot, "estimated_cost_usd": round(cost, 2), "available_for_test_usd": round(r.unallocated, 2),
                     "fits_budget": cost <= r.unallocated, "result_date": done.isoformat()})
        if d.test_deadline:
            test["use_by_date"] = use_by.isoformat() if use_by else None
            test["fits_deadline"] = (done <= use_by) if use_by else None
        return [test]
    if terms.get("price_per_arm") is not None:
        est = 2 * float(terms["price_per_arm"]) + float(terms.get("fee") or 0)
        test["estimated_cost_usd"] = round(est, 2)
        test["available_for_test_usd"] = round(r.unallocated, 2)
        test["fits_budget"] = est <= r.unallocated
    if d.test_deadline:
        test["result_date"] = terms["result_date"].isoformat() if terms.get("result_date") else None
        test["use_by_date"] = use_by.isoformat() if use_by else None
        test["fits_deadline"] = (terms["result_date"] <= use_by) if use_by and terms.get("result_date") else None
    return [test]
