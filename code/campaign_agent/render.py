"""Rationale -> output.csv row (CONTRACT §1)."""
from __future__ import annotations

import json

from campaign_agent.rationale import Rationale

OUTPUT_COLUMNS = ("case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
                  "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale")


def compact(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def money(x: float) -> str:
    return str(int(round(x))) if abs(x - round(x)) < 1e-9 else f"{x:.2f}"


def to_row(r: Rationale) -> dict[str, str]:
    return {
        "case_id": r.case_id,
        "allocations_json": compact(list(r.allocations)),
        "unallocated_budget_usd": money(r.unallocated),
        "decision_metrics_json": compact(list(r.decision_metrics)),
        "creative_recommendations_json": compact(list(r.creative_recommendations)),
        "comparisons_json": compact(list(r.comparisons)),
        "evidence_refs_json": compact(list(r.evidence_refs)),
        "rationale": r.text,
    }
