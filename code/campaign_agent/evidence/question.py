"""Model reading of question sentences no template covers, cross-checked against the template parser (CONTRACT §8)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from campaign_agent.directives import Directives, split_sentences
from campaign_agent.io_dataset import CaseView
from campaign_agent.llm import schemas
from campaign_agent.llm.client import Client, Request

PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / "question_system.md").read_text(encoding="utf-8")

# What the model may call a sentence the template parser already matched; anything else is a disagreement (an error).
EXPECTED = {
    "info": {"framing", "outcome_definition", "restates_rule", "test_terms", "block_rule", "contribution_terms", "creative_requirement"},
    "min_outcomes": {"minimum_outcomes"},
    "shared_cap_covers": {"shared_cap"}, "shared_cap_amount": {"shared_cap"},
    "block": {"block_rule", "restates_rule"},
    "contribution_terms": {"contribution_terms"},
    "creative_gate": {"creative_requirement"},
    "secondary_floor": {"secondary_gate", "restates_rule"},
    "test_price": {"test_terms"}, "test_deadline": {"test_terms"},
    "test_condition": {"test_condition"}, "test_question": {"test_question"},
    "single_booking": {"booking_options", "restates_rule", "framing"},
    **{k: {"booking_options", "block_rule", "restates_rule", "framing", "secondary_gate", "test_terms", "other"}
       for k in ("booking_option", "booking_bundle", "booking_bundle_risk", "booking_rule", "booking_overlap",
                 "booking_rollout_limit", "booking_market_cap")},
}


@dataclass(frozen=True)
class SecondaryGate:
    metric: str
    operator: str
    limit_pct: float
    sentence: str


@dataclass(frozen=True)
class QuestionReading:
    secondary_gates: tuple[SecondaryGate, ...]
    creative_requirements: tuple[tuple[str, ...], ...]
    booking_options: tuple[str, ...]
    labels: tuple[tuple[str, str], ...]


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower())}


def read_question(client: Client, model: str, v: CaseView, d: Directives) -> QuestionReading | None:
    q = d.readings[0]
    if not q.model_queue:
        return None
    sentences = split_sentences(v.request.question)
    parsed = {m.sentence: m.template.kind for m in q.matches}
    metrics = sorted({s.metric for s in v.secondary_reports})
    numbered = "\n".join(f"[{i}] {s}" for i, s in enumerate(sentences))
    user = (f"Allowed metric names for secondary_gate: {metrics}\n\n"
            + schemas.fence(numbered, f"question {v.request.case_id}"))

    def check(data: dict) -> list[str]:
        errs = schemas.validate(data, schemas.QUESTION)
        if errs:
            return errs
        got = sorted(e["index"] for e in data["sentences"])
        if got != list(range(len(sentences))):
            return [f"indices must be exactly 0..{len(sentences) - 1}, one entry each"]
        for e in data["sentences"]:
            s = sentences[e["index"]]
            kind = parsed.get(s)
            if kind and e["kind"] not in EXPECTED.get(kind, {e["kind"]}):
                errs.append(f"sentence {e['index']}: the template parser reads it as {kind}; {e['kind']} disagrees")
            if e["kind"] == "secondary_gate":
                if e["metric"] not in metrics:
                    errs.append(f"sentence {e['index']}: metric must be one of {metrics}")
                if e["operator"] == "none":
                    errs.append(f"sentence {e['index']}: secondary_gate needs an operator")
                if e["limit_pct"] is not None and schemas.numbers(f"{e['limit_pct']:g}") - schemas.numbers(s) and not (e["limit_pct"] == 0 and "zero" in s.lower()):
                    errs.append(f"sentence {e['index']}: limit {e['limit_pct']} does not appear in the sentence")
            if e["kind"] == "creative_requirement":
                for el in e["required_elements"]:
                    if not _words(el) <= _words(s):
                        errs.append(f"sentence {e['index']}: element {el!r} uses words not in the sentence")
        return errs

    data = client.call(Request(model, PROMPT, (user,), schemas.QUESTION, f"question:{v.request.case_id}", 3000), check)
    by_index = {e["index"]: e for e in data["sentences"]}
    queued = [i for i, s in enumerate(sentences) if s in q.model_queue]
    gates = tuple(SecondaryGate(by_index[i]["metric"], by_index[i]["operator"], by_index[i]["limit_pct"], sentences[i])
                  for i in queued if by_index[i]["kind"] == "secondary_gate" and by_index[i]["limit_pct"] is not None)
    reqs = tuple(tuple(by_index[i]["required_elements"]) for i in queued
                 if by_index[i]["kind"] == "creative_requirement" and by_index[i]["required_elements"])
    options = tuple(sentences[i] for i in queued if by_index[i]["kind"] == "booking_options")
    return QuestionReading(gates, reqs, options, tuple((sentences[i], by_index[i]["kind"]) for i in queued))
