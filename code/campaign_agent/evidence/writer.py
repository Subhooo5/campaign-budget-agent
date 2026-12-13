"""Rationale, findings and requested copy edits written from the plan's facts; every number must come from them."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from campaign_agent.io_dataset import CaseView
from campaign_agent.llm import schemas
from campaign_agent.llm.client import Client, Request
from campaign_agent.rationale import Rationale

PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / "writer_system.md").read_text(encoding="utf-8")
MAX_RATIONALE = 700


@dataclass(frozen=True)
class Prose:
    rationale: str
    findings: dict[str, str]
    copy_edit: dict | None


def facts(v: CaseView, rat: Rationale) -> dict:
    req = v.request
    region = {s.scope_id: s.region or s.country for s in v.scopes}
    named: set[str] = {str(m["ad_variant_id"]) for m in rat.decision_metrics}
    named |= {str(c["ad_variant_id"]) for c in rat.creative_recommendations if c.get("ad_variant_id")}
    ads = {a: v.ads[a] for a in sorted(named)}
    return {
        "case_id": req.case_id, "budget_usd": req.budget_usd, "as_of": req.as_of.isoformat(),
        "objective": req.objective, "success_event": req.success_event,
        "secondary_limit": {"metric": req.secondary_metric, "operator": req.secondary_operator, "limit_pct": req.secondary_limit_pct},
        "allocations": [dict(a, region=region[a["scope"]["scope_id"]]) for a in rat.allocations],
        "unallocated_budget_usd": rat.unallocated,
        "decision_metrics": [dict(m, region=region[m["scope"]["scope_id"]]) for m in rat.decision_metrics],
        "not_funded": rat.trace["exclusions"],
        "comparisons": list(rat.comparisons),
        "creative_recommendations": list(rat.creative_recommendations),
        "open_dependencies": rat.trace["open_dependencies"],
        "client_ads": sorted(ads),
        "peer_ads": sorted(a for a, ad in v.ads.items() if ad.ad_source == "peer"),
    }


def ad_copies(v: CaseView, ids: list[str]) -> dict[str, dict]:
    return {a: {"copy": v.ads[a].ad_copy, "cta": v.ads[a].cta, "brand": v.ads[a].brand} for a in ids}


def write(client: Client, model: str, v: CaseView, rat: Rationale) -> Prose:
    fx = facts(v, rat)
    client_copy = ad_copies(v, fx["client_ads"])
    peer_copy = ad_copies(v, fx["peer_ads"])
    copy_text = json.dumps({"client": client_copy, "peer": peer_copy}, ensure_ascii=False, sort_keys=True)
    facts_text = json.dumps(fx, ensure_ascii=False, sort_keys=True) + copy_text
    analyzed = [c["comparison_id"] for c in rat.comparisons if c["status"] == "analyzed"]
    copies = {a: f"{x['copy'] or ''} {x['cta'] or ''}" for a, x in {**client_copy, **peer_copy}.items()}
    user = ("FACTS:\n" + json.dumps(fx, ensure_ascii=False, sort_keys=True) + "\n\n"
            + schemas.fence(json.dumps(client_copy, ensure_ascii=False, sort_keys=True), "client ad copy") + "\n\n"
            + schemas.fence(json.dumps(peer_copy, ensure_ascii=False, sort_keys=True), "peer ad copy (ideas only)") + "\n\n"
            + schemas.fence(v.request.question, f"question {v.request.case_id}"))

    def check(data: dict) -> list[str]:
        errs = schemas.validate(data, schemas.WRITER)
        if errs:
            return errs
        text = data["rationale"]
        if not text.strip() or "\n" in text or len(text) > MAX_RATIONALE:
            errs.append(f"rationale must be one line of at most {MAX_RATIONALE} characters")
        if bad := schemas.unsupported_numbers(text, facts_text):
            errs.append(f"rationale uses numbers not in FACTS: {bad}")
        if sorted(f["comparison_id"] for f in data["findings"]) != sorted(analyzed):
            errs.append(f"findings must cover exactly these comparison ids: {analyzed}")
        for f in data["findings"]:
            if bad := schemas.unsupported_numbers(f["finding"], facts_text):
                errs.append(f"finding {f['comparison_id']} uses numbers not in FACTS: {bad}")
        edit = data["copy_edit"]
        if not data["copy_edit_requested"] and edit is not None:
            errs.append("copy_edit must be null when copy_edit_requested is false")
        if data["copy_edit_requested"] and edit is None:
            errs.append("copy_edit is required when copy_edit_requested is true")
        if edit:
            if edit["ad_variant_id"] not in client_copy:
                errs.append(f"copy_edit.ad_variant_id must be one of the client ads {sorted(client_copy)}")
            if edit["reference_source"] not in copies:
                errs.append(f"copy_edit.reference_source must be one of {sorted(copies)}")
            elif edit["reference"] not in copies[edit["reference_source"]]:
                errs.append("copy_edit.reference must be copied verbatim from the copy or CTA of reference_source")
            for k in ("proposed_change", "reason"):
                if bad := schemas.unsupported_numbers(edit[k], facts_text):
                    errs.append(f"copy_edit.{k} uses numbers not in FACTS: {bad}")
        return errs

    data = client.call(Request(model, PROMPT, (user,), schemas.WRITER, f"writer:{v.request.case_id}", 4000), check)
    return Prose(data["rationale"], {f["comparison_id"]: f["finding"] for f in data["findings"]}, data["copy_edit"])
