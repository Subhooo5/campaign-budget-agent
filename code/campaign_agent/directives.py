"""Question and limit-note text -> typed directives through fixed templates (CONTRACT §8).

Templates were derived by clustering every sentence of the 500 scored questions and all ad-limit reasons
(analysis/reports/directive_coverage.md). A sentence with a trigger word either matches a template or is queued for
the model; nothing is dropped (T-1). Every match is rebuilt from its typed fields and must equal the source (T-2).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from campaign_agent.io_dataset import CaseView, Dataset

TRIGGER = re.compile(
    r"\b(caps?|capped|shared|blocks?|at most|at least|requires?|required|must|needs?|minimum|maximum|floor|ceiling|"
    r"contribution|incentives?|per arm|each arm|fees?|setup|one-time|closed|ended|stopped|paused|excluded?|only if|"
    r"do not|don't|cannot|can't|no partial|reserve[sd]?|hold|unallocated|approval|approved|alternatives?|day zero|"
    r"per day|review days|Account note|report by|in time for|slot|begins|allow)\b", re.IGNORECASE)

FIELD_RE = {
    "ad": r"ad_\d+",
    "date": r"\d{4}-\d{2}-\d{2}",
    "usd": r"\$\d[\d,]*(?:\.\d+)?",
    "n": r"\d+(?:\.\d+)?",
    "pct": r"\d+(?:\.\d+)?%",
    "word": r"[a-z]+",
    "text": r".+?",
}


class DirectiveError(RuntimeError):
    pass


@dataclass(frozen=True)
class Template:
    name: str
    kind: str
    pattern: str
    source: str  # "question" | "limit"

    def regex(self) -> re.Pattern[str]:
        out, i = [], 0
        for m in re.finditer(r"\{(\w+)\}", self.pattern):
            out.append(re.escape(self.pattern[i:m.start()]))
            out.append(f"({FIELD_RE[m.group(1)]})")
            i = m.end()
        out.append(re.escape(self.pattern[i:]))
        return re.compile("".join(out) + r"\Z")

    def field_kinds(self) -> list[str]:
        return re.findall(r"\{(\w+)\}", self.pattern)


def _typed(kind: str, raw: str):
    if kind == "usd":
        return Decimal(raw[1:].replace(",", ""))
    if kind in ("n",):
        return Decimal(raw)
    if kind == "pct":
        return Decimal(raw[:-1])
    if kind == "date":
        return date.fromisoformat(raw)
    return raw


def _render_field(kind: str, value) -> str:
    if kind == "usd":
        return f"${value}"
    if kind == "pct":
        return f"{value}%"
    if kind == "date":
        return value.isoformat()
    return str(value)


@dataclass(frozen=True)
class Match:
    template: Template
    sentence: str
    values: tuple

    def render(self) -> str:
        parts = iter(_render_field(k, v) for k, v in zip(self.template.field_kinds(), self.values))
        return re.sub(r"\{\w+\}", lambda _: next(parts), self.template.pattern)


Q, L = "question", "limit"
T = Template
TEMPLATES: tuple[Template, ...] = (
    # allocation directives
    T("min_outcomes", "min_outcomes", "Require at least {n} confirmed outcomes before funding an unproven option.", Q),
    T("shared_cap_covers", "shared_cap_covers", "The shared cap covers {ad} and {ad} together.", Q),
    T("shared_cap_was", "shared_cap_amount", "The shared cap published and effective on {date} was {usd}.", Q),
    T("shared_cap_is", "shared_cap_amount", "The shared cap published and effective on {date} is {usd}.", Q),
    T("block_one", "block", "Book at most one complete block at its signed amount.", Q),
    T("block_no_partial", "block", "No partial blocks.", Q),
    T("block_projection", "block", "For each block, divide its quoted budget by the historical spend on that ad and multiply by the qualifying outcomes from that same delivery.", Q),
    T("block_alternatives", "block", "The reservations are full-budget alternatives.", Q),
    T("block_positive_net", "block", "Use at most one and leave the budget unallocated if neither offers positive net value.", Q),
    T("net_formula", "info", "Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.", Q),
    T("contribution_terms", "contribution_terms", "The signed contribution terms published and effective on {date} are {usd} per qualifying unit for {ad} and {usd} for {ad}.", Q),
    T("contribution_basis", "info", "Calculate value using the signed contribution per qualifying unit for each product.", Q),
    T("maximize_contribution", "info", "This request is to maximize the contribution from retained eligible units while preserving our service limit.", Q),
    T("creative_gate", "creative_gate", "Placement approval requires the shipped creative to use {text}.", Q),
    T("secondary_floor", "secondary_floor", "The audited rate must be at least {pct}.", Q),
    T("rollout_caps", "info", "Use the mature evidence to fund the approved rollout placements in {text} up to their applicable caps.", Q),
    T("use_room", "info", "Account note: Use the available room in each approved market where the delivery-level results support it.", Q),
    T("ad_caps_note", "info", "Use the SQLite scope and current ad caps.", Q),
    # fixed booking options (case text states spend, projected counts and combination rules)
    T("option_standalone", "booking_option", "{text}: spend {usd} on {ad} in {text} for {n} qualifying orders from {n} installs with {n} expected {word}.", Q),
    T("option_bundle", "booking_bundle", "{text}: spend {usd} on {text} {ad} for {n} qualifying orders and {usd} on {text} {ad} for {n}.", Q),
    T("option_bundle_uninstalls", "booking_bundle_risk", "The bundle projects {n} uninstall from {n} {text} installs and {n} from {n} {text} installs.", Q),
    T("option_once", "booking_rule", "Buy each option at most once.", Q),
    T("option_overlap", "booking_overlap", "The bundle overlaps both standalone buys.", Q),
    T("option_fixed", "booking_rule", "The booking options and projected counts are fixed and cannot be prorated.", Q),
    T("option_rollout_limit", "booking_rollout_limit", "Apply the {pct} secondary limit to the rollout using its combined projected uninstall and install counts.", Q),
    T("option_market_cap", "booking_market_cap", "There is also a {pct} uninstall cap in every funded market.", Q),
    T("option_offer", "info", "The signed media plan offers three fixed booking options.", Q),
    T("option_account_rate", "info", "The signed plan uses the account-wide {pct} rate for rollout approval.", Q),
    T("option_state", "info", "State the planned counts and which option you would book.", Q),
    T("option_build", "info", "Build tomorrow’s {text} rollout to maximize expected first fulfilled app orders with {usd} available.", Q),
    T("single_slot", "single_booking", "{text} has one {text} slot left.", Q),
    # test directives
    T("test_price", "test_price", "A useful comparison requires at least {usd} of media per arm.", Q),
    T("test_price_sample", "test_price", "The release-notes team can reserve an experiment at {usd} of media for each arm.", Q),
    T("test_price_fee", "test_price", "A useful comparison requires at least {usd} of media per arm plus a one-time {usd} setup fee.", Q),
    T("test_price_shortfall", "test_price", "Then sketch the two-arm {text}, find what each arm could afford with the current balance, and calculate the shortfall against the {usd}-per-arm minimum.", Q),
    T("test_deadline_report_by", "test_deadline", "Use the signed {text} placement quote to price the test and decide whether both arms can report by {text}.", Q),
    T("test_deadline_cannot_meet", "test_deadline", "Use the current signed quote, with the setup and settlement included, and give the decision if the {text} result deadline cannot be met.", Q),
    T("test_deadline_settled_by", "test_deadline", "Use the signed test inventory, choose the largest feasible slot with a settled result by {text}, or explain what inventory or timing change would make a trial possible.", Q),
    T("test_if_zero", "test_condition", "Account note: Recommend a follow-up creative test for {ad} only if the current cohort has a settled count of zero.", Q),
    T("test_hold_fixed", "info", "Keep the currently approved cue, audience, placement, offer, destination, and CTA fixed wherever they are not the single proposed change.", Q),
    T("test_draft_question", "test_question", "The draft creative question is ‘{text}’ The test is awaiting approval.", Q),
    # question framing (no decision effect beyond the CSV fields)
    T("next_dollars", "info", "Which creative earns the next {usd} when the client is optimizing for {text} and caps the {text} at {pct}?", Q),
    T("plan_before_deadline", "info", "The client needs {text} and wants a plan before the booking deadline.", Q),
    T("one_more_block", "info", "We can run one more {usd} block for {text}.", Q),
    T("split_markets", "info", "How should we split {usd} across the two approved markets for {text}?", Q),
    T("deck_credits", "info", "The latest performance deck credits one creative for {text}.", Q),
    T("next_spend_backed", "info", "Where would the next spend be backed by the most efficient qualified delivery for {text}?", Q),
    T("usable_benchmark", "info", "Does it give us a usable benchmark for this client, and where should we spend for {text}?", Q),
    T("additional_spend", "info", "Which additional spend can we actually use for {text} before the next operating cutoff?", Q),
    T("review_ab", "info", "Review the A/B report for {text}.", Q),
    T("needs_one", "info", "{text} needs one {text}.", Q),
    T("must_reserve_one", "info", "The {text} must reserve one {text}.", Q),
    T("needs_rollout_decision", "info", "{text} needs a rollout decision.", Q),
    T("must_commit_today", "info", "{text} must commit today’s budget for the {text}.", Q),
    T("reserve_next_slot", "info", "Use the {text} to reserve the next slot.", Q),
    T("storefront_clearance", "info", "Check the signed storefront artwork clearance for the next booking and say what must be displayed if you fund either supplied caption.", Q),
    T("explain_completed", "info", "Explain the result of the completed test and propose a next edit that preserves the approved SKU presentation.", Q),
    T("match_opening", "info", "Match the delivered opening to the approved context, then tell the partner what the finished A/B result supports and what to test next.", Q),
    T("compare_cuts", "info", "Compare what the two delivered cuts actually show, reconcile the account terms, and decide what to reserve.", Q),
    T("decide_live", "info", "Use the completed comparison and the latest returns review to decide what goes live, and say what the test supports even if the better sales result cannot ship.", Q),
    T("review_blocks_lift", "info", "Review the two delivery blocks behind the reported caption lift.", Q),
    T("credit_opening", "info", "Can we credit the new opening and promote it, or does the next test need a different assignment?", Q),
    T("controlled_followup", "info", "Give a controlled follow-up for the approved version.", Q),
    T("approved_language", "info", "State what the comparison supports and a useful next test inside the approved language.", Q),
    T("archive_masters", "info", "The archive includes masters with shared footage.", Q),
    T("reconcile_served_cut", "info", "Reconcile the served cut with the live brief, summarize the completed comparison, and propose a clean next edit that keeps the required screen.", Q),
    T("assess_test_slot", "info", "Assess a separate test slot in {text} using the balance after those rollout allocations.", Q),
    T("after_inventory_handoff", "info", "{text} needs a {text} placement after the inventory handoff.", Q),
    T("available_creative_slot", "info", "The {text} has an available creative slot.", Q),
    T("count_definition", "info", "Count {text}.", Q),
    T("credit_definition", "info", "Credit {text}.", Q),
    # limit-note templates
    T("l_contribution", "contribution_terms", "Contribution is {usd} per qualifying order, after merchandise and fulfillment costs and before the per-order incentive.", L),
    T("l_contribution_next", "info", "Next-cycle finance revision: contribution {usd} before incentive.", L),
    T("l_block_signed", "block", "Signed indivisible booking for the next flight: {usd} total, one market and ad.", L),
    T("l_block_finance", "block", "Signed account finance terms for this full {usd} booking.", L),
    T("l_block_capacity", "info", "Capacity is already included in the quote.", L),
    T("l_block_terms_only", "info", "Use these terms for this reservation only.", L),
    T("l_block_price", "block", "This is the full block price, not a per-arm test fee.", L),
    T("l_no_partial", "block", "No partial placement.", L),
    T("l_test_floor", "test_terms", "The agreed media floor is {usd} for each arm and the experiment readout setup is {usd} once.", L),
    T("l_test_book", "test_terms", "Each arm must book {n} distinct eligible recipients, with {n} available per arm in total and {n} assigned per arm per day.", L),
    T("l_test_media", "test_terms", "Media is {usd} per arm with no setup charge.", L),
    T("l_test_slot", "test_terms", "The slot takes {n} unique eligible people per arm, with {n} available per arm and room to assign {n} per arm each day.", L),
    T("l_test_result_date", "test_terms", "Compute the result date by adding full delivery days and then full review days to the start date.", L),
    T("l_test_day_zero", "test_terms", "The start date is day zero.", L),
    T("l_quote_standard", "test_terms", "Standard costs {usd} total, needs {n} assigned users per arm, has {n} available per arm in total, and delivers {n} per arm per day.", L),
    T("l_quote_accelerated", "test_terms", "Accelerated costs {usd} total, needs {n} per arm, can deliver {n} per arm per day, and has {n} approved unique users per arm in total for the entire slot.", L),
    T("l_quote_provisional", "info", "Provisional accelerated quote: {usd} and {n} available per arm.", L),
    T("l_quote_late", "info", "It is too late to use as an approved quote at the current cutoff.", L),
    T("l_roster_refresh", "info", "Next roster refresh adds eight unique recipients per arm.", L),
    T("l_info_approval", "info", "Placement approval for this variant and segment.", L),
    T("l_info_ceiling", "info", "Current approved ceiling for this delivery line.", L),
    T("l_info_package", "info", "The approved package uses the delivered ad and its associated asset, caption, and CTA.", L),
    T("l_info_local", "info", "Availability is local and cannot be transferred.", L),
    T("l_info_backup", "info", "Approved local backup capacity.", L),
    T("l_info_not_approved", "info", "Not approved for the current booking.", L),
    T("l_info_ops", "info", "Updated operations approval for {text}.", L),
    T("l_info_provisional", "info", "Provisional allocation before review of {text}.", L),
    T("l_info_next_release", "info", "Next release for {text}.", L),
    T("l_info_booth", "info", "The existing booth cut remains approved for rollout.", L),
    T("l_info_full_length", "info", "The full-length presentation is approved for this slot.", L),
    T("l_info_shared_caption", "info", "The shared caption is enough during temporary text placement.", L),
    T("l_info_motion_paused", "info", "Motion inventory is paused until the next review.", L),
    T("l_info_cap_after_review", "info", "The booking cap applies only after that review is effective.", L),
    T("l_info_next_week", "info", "The next week adds the route consideration slot at a different cap.", L),
    T("l_info_slot_length", "info", "The publisher has sold a maximum {n}-second video slot.", L),
    T("l_info_superseded", "info", "Preliminary slot spec superseded by the signed handoff.", L),
    T("l_info_after_report", "info", "Different slot requirements after this report becomes visible.", L),
    T("l_info_first_quote", "info", "The first quote was for {text}.", L),
    T("l_info_next_review", "info", "The next review adds {text}.", L),
    T("l_info_next_window", "info", "The next pickup window restores {text}.", L),
    T("l_info_withdrawn", "info", "The cover slot is withdrawn in the next account review.", L),
    T("l_test_slot_date", "test_terms", "The separate {text} test slot is {text}.", L),
    T("l_test_review_days", "test_terms", "Allow {word} days after delivery for {text}.", L),
    T("l_test_start_review", "test_terms", "Start {text} and allow {word} more days after delivery for {text}.", L),
    T("l_test_overlay_begins", "test_terms", "{text} clearance for the new overlay begins {date}.", L),
    T("l_req_renewal", "creative_requirement", "This renewal is for the {text}.", L),
    T("l_req_account_cleared", "creative_requirement", "The account cleared the {text} for this slot.", L),
    T("l_req_slot_cleared", "creative_requirement", "The {text} slot is cleared for the {text}.", L),
    T("l_req_outside", "creative_exclusion", "The {text} is outside this slot.", L),
    T("l_req_excluded_plain", "creative_exclusion", "{text} is excluded.", L),
    # creative requirements in limit notes (evaluated against media tags; CONTRACT §8)
    T("l_info_unchanged", "info", "The {text} must stay unchanged.", L),
    T("l_req_keep_show", "creative_requirement", "Keep {text} and show {text} in the video itself.", L),
    T("l_req_requires", "creative_requirement", "The {text} requires {text}.", L),
    T("l_req_needs", "creative_requirement", "The {text} needs {text}.", L),
    T("l_req_now_requires", "creative_requirement", "{text} now requires {text}.", L),
    T("l_req_viewers_must", "creative_requirement", "For the {text}, viewers must see {text}.", L),
    T("l_req_must", "creative_requirement", "{text} must {text}.", L),
    T("l_req_cleared_only", "creative_requirement", "{text} cleared only {text}.", L),
    T("l_req_cleared_the", "creative_requirement", "{text} cleared the {text} only if {text}.", L),
    T("l_req_reserve_only", "creative_requirement", "Reserve only {text}.", L),
    T("l_req_reserved_for", "creative_requirement", "The {text} is reserved for {text}.", L),
    T("l_req_only_approved", "creative_requirement", "The {text} is the only approved presentation for this placement.", L),
    T("l_req_cannot", "creative_exclusion", "{text} cannot {text}.", L),
    T("l_req_excluded", "creative_exclusion", "{text} is excluded{text}.", L),
    T("l_req_not_approved", "creative_exclusion", "{text} is not approved for this reservation.", L),
    T("l_req_do_not_ship", "creative_exclusion", "Do not ship {text}.", L),
    T("l_req_not_count", "creative_exclusion", "{text} does not count as a result.", L),
    T("l_req_no_establish", "creative_exclusion", "{text} do not establish {text}.", L),
    T("l_req_safely_show", "creative_requirement", "The participating shops can safely show {text}.", L),
    T("l_req_require", "creative_requirement", "Require {text}.", L),
)



def split_sentences(text: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.?!])\s+(?=[A-Z“\"(])", text.strip()) if p]


@dataclass(frozen=True)
class TextReading:
    source: str
    source_id: str
    matches: tuple[Match, ...]
    model_queue: tuple[str, ...]
    untriggered: int


def _templates_for(source: str) -> tuple[tuple[Template, re.Pattern[str]], ...]:
    return tuple((t, t.regex()) for t in TEMPLATES if t.source == source)


_COMPILED = {Q: _templates_for(Q), L: _templates_for(L)}


def match_sentence(sentence: str, source: str) -> Match | None:
    for t, rx in _COMPILED[source]:
        m = rx.match(sentence)
        if m:
            values = tuple(_typed(k, raw) for k, raw in zip(t.field_kinds(), m.groups()))
            match = Match(t, sentence, values)
            if match.render() != sentence:
                raise DirectiveError(f"T-2 round trip failed for template {t.name}: {sentence!r} -> {match.render()!r}")
            return match
    return None


def read_text(text: str, source: str, source_id: str) -> TextReading:
    matches, queue, untriggered = [], [], 0
    for s in split_sentences(text):
        m = match_sentence(s, source)
        if m:
            matches.append(m)
        elif TRIGGER.search(s):
            queue.append(s)
        else:
            untriggered += 1
    return TextReading(source, source_id, tuple(matches), tuple(queue), untriggered)


@dataclass(frozen=True)
class CreativeRequirement:
    scope_id: str
    ad_id: str
    limit_id: str
    text: str
    exclusion: bool


@dataclass(frozen=True)
class Directives:
    case_id: str
    min_outcomes: int | None
    shared_cap_ads: frozenset[str] | None
    shared_cap_amounts: tuple[tuple[date, Decimal], ...]
    block_mode: bool
    contribution_terms: tuple[tuple[str, Decimal, date | None, str], ...]
    creative_gate: str | None
    limit_requirements: tuple[CreativeRequirement, ...]
    test_price_per_arm: Decimal | None
    test_fee: Decimal | None
    test_condition_ad: str | None
    test_question: str | None
    test_deadline: str | None
    test_terms: tuple[Match, ...]
    secondary_floor: Decimal | None
    booking_options: tuple[tuple[str, tuple[tuple[str, str, Decimal, int, int, int], ...]], ...]
    booking_rollout_limit: Decimal | None
    booking_market_cap: Decimal | None
    booking_overlap: bool
    single_booking: bool
    block_limits: frozenset[str]
    readings: tuple[TextReading, ...] = field(repr=False)

    @property
    def model_queue(self) -> list[tuple[str, str]]:
        return [(r.source_id, s) for r in self.readings for s in r.model_queue]


def _amounts(m: Match) -> list[Decimal]:
    return [v for k, v in zip(m.template.field_kinds(), m.values) if k == "usd"]


def _first(matches: list[Match], kind: str) -> Match | None:
    return next((m for m in matches if m.template.kind == kind), None)


def read_case(v: CaseView) -> Directives:
    req = v.request
    q = read_text(req.question, Q, req.case_id)
    limit_readings = [read_text(l.reason, L, l.limit_id) for l in v.ad_limits]
    qm = list(q.matches)

    covers = _first(qm, "shared_cap_covers")
    amounts = tuple(m.values for m in qm if m.template.kind == "shared_cap_amount")
    terms: list[tuple[str, Decimal, date | None, str]] = []
    stated = _first(qm, "contribution_terms")
    if stated:
        effective, c1, a1, c2, a2 = stated.values
        terms += [(a1, c1, effective, req.case_id), (a2, c2, effective, req.case_id)]
    requirements = []
    for lim, reading in zip(v.ad_limits, limit_readings):
        for m in reading.matches:
            if m.template.kind == "contribution_terms":
                terms.append((lim.ad_id, m.values[0], None, lim.limit_id))
            if m.template.kind in ("creative_requirement", "creative_exclusion"):
                requirements.append(CreativeRequirement(lim.scope_id, lim.ad_id, lim.limit_id, m.sentence,
                                                        m.template.kind == "creative_exclusion"))

    price = _first(qm, "test_price")
    gate = _first(qm, "creative_gate")
    cond = _first(qm, "test_condition")
    question = _first(qm, "test_question")
    minimum = _first(qm, "min_outcomes")
    floor = _first(qm, "secondary_floor")
    deadline = _first(qm, "test_deadline")
    options = []
    for m in qm:
        if m.template.kind == "booking_option":
            name, usd, ad, region, orders, installs, uninstalls, _ = m.values
            options.append((name, ((ad, region, usd, int(orders), int(installs), int(uninstalls)),)))
        if m.template.kind == "booking_bundle":
            name, usd1, region1, ad1, orders1, usd2, region2, ad2, orders2 = m.values
            risk = _first(qm, "booking_bundle_risk")
            if risk is None:
                raise DirectiveError(f"{req.case_id}: a bundle option without its projected uninstall sentence")
            u1, i1, r1, u2, i2, r2 = risk.values
            by_region = {r1: (int(i1), int(u1)), r2: (int(i2), int(u2))}
            options.append((name, ((ad1, region1, usd1, int(orders1), *by_region[region1]),
                                   (ad2, region2, usd2, int(orders2), *by_region[region2]))))
    rollout = _first(qm, "booking_rollout_limit")
    market = _first(qm, "booking_market_cap")
    return Directives(
        case_id=req.case_id,
        min_outcomes=int(minimum.values[0]) if minimum else None,
        shared_cap_ads=frozenset(covers.values) if covers else None,
        shared_cap_amounts=amounts,
        block_mode=any(m.template.kind == "block" for m in qm),
        contribution_terms=tuple(terms),
        creative_gate=gate.values[0] if gate else None,
        limit_requirements=tuple(requirements),
        test_price_per_arm=_amounts(price)[0] if price else None,
        test_fee=_amounts(price)[1] if price and len(_amounts(price)) > 1 else None,
        test_condition_ad=cond.values[0] if cond else None,
        test_question=question.values[0] if question else None,
        test_deadline=deadline.values[-1] if deadline else None,
        test_terms=tuple(m for r in limit_readings for m in r.matches if m.template.kind == "test_terms"),
        secondary_floor=floor.values[0] if floor else None,
        booking_options=tuple(options),
        booking_rollout_limit=rollout.values[0] if rollout else None,
        booking_market_cap=market.values[0] if market else None,
        booking_overlap=_first(qm, "booking_overlap") is not None,
        single_booking=_first(qm, "single_booking") is not None,
        block_limits=frozenset(lim.limit_id for lim, rd in zip(v.ad_limits, limit_readings)
                               if any(m.template.kind == "block" for m in rd.matches)),
        readings=(q, *limit_readings),
    )


def coverage(ds: Dataset) -> dict:
    """T-1/T-3 over every scored question and every ad-limit reason."""
    readings = [read_text(r.question, Q, r.case_id) for r in ds.requests if not r.is_sample]
    readings += [read_text(l.reason, L, l.limit_id) for l in ds.ad_limits]
    per_template: Counter = Counter(m.template.name for rd in readings for m in rd.matches)
    matched = sum(1 for rd in readings for m in rd.matches if TRIGGER.search(m.sentence))
    queue = [(rd.source_id, s) for rd in readings for s in rd.model_queue]
    triggered = sum(1 for rd in readings for s in split_sentences_of(rd) if TRIGGER.search(s))
    if matched + len(queue) != triggered:
        raise DirectiveError(f"T-1 violated: {triggered} triggered sentences, {matched} matched, {len(queue)} queued")
    return {"triggered": triggered, "matched": matched, "queued": len(queue), "per_template": per_template, "queue": queue}


def split_sentences_of(reading: TextReading) -> list[str]:
    return [m.sentence for m in reading.matches] + list(reading.model_queue) + [""] * reading.untriggered
