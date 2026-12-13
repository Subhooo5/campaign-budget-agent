import csv
import json
import re
from pathlib import Path

import pytest

from campaign_agent.directives import read_case
from campaign_agent.io_dataset import case_view
from campaign_agent.metrics import pair_metrics
from campaign_agent.solver import InvariantError, solve

CODE = Path(__file__).resolve().parents[1]
HOLDOUT = {ln.strip() for ln in (CODE / "data" / "evidence" / "holdout.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")}


SECTION_DIRECTIVE = {"Shared cap": {"shared_cap_amounts": ()}, "Indivisible blocks": {"block_mode": False},
                     "Creative gate": {"creative_gate": None}, "Contribution terms": {"contribution_terms": ()}}


def _goldens() -> list[tuple[str, set[str], dict]]:
    out, removal = [], {}
    for line in (CODE / "data" / "evidence" / "golden_cases.md").read_text().splitlines():
        if line.startswith("## "):
            removal = next((v for k, v in SECTION_DIRECTIVE.items() if line[3:].startswith(k)), {})
        m = re.match(r"\| (case_\d+) \|.*\| (.+) \|$", line)
        if m:
            out.append((m.group(1), set(re.findall(r"ad_\d+@scope_\d+ \$\d+", m.group(2))), removal))
    return out


def _solve(ds, cid):
    v = case_view(ds, cid)
    return v, solve(v, read_case(v))


@pytest.mark.parametrize("case_id,expected,removal", _goldens())
def test_frozen_golden(ds, case_id, expected, removal):
    import dataclasses
    v, r = _solve(ds, case_id)
    assert {f"{a.ad_id}@{a.scope_id} ${a.amount}" for a in r.allocations} == expected
    ignored = solve(v, dataclasses.replace(read_case(v), **removal))
    plan = lambda res: sorted((a.ad_id, a.scope_id, a.amount) for a in res.allocations)  # noqa: E731
    assert plan(ignored) != plan(r), f"{case_id} does not discriminate"


def test_twenty_goldens_are_frozen():
    assert len(_goldens()) == 20


def _dev_samples(ds):
    with open(ds.root / "sample_output.csv", newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r["case_id"] not in HOLDOUT]


def test_dev_samples_allocations_match(ds):
    for row in _dev_samples(ds):
        _, r = _solve(ds, row["case_id"])
        expected = sorted((a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in json.loads(row["allocations_json"]))
        assert sorted((a.ad_id, a.scope_id, a.amount) for a in r.allocations) == expected, row["case_id"]


def test_case_01_metrics_and_cutoff(ds):
    v = case_view(ds, "case_01")
    seattle_text = pair_metrics(v, "ad_12", "scope_29")
    assert seattle_text.secondary_status == "pending" and seattle_text.meets_limit is None
    boston_video = pair_metrics(v, "ad_13", "scope_110")
    assert (boston_video.numerator, boston_video.denominator, boston_video.meets_limit) == (3, 25, False)


def test_shared_cap_consumed_in_rank_order(ds):
    _, r = _solve(ds, "case_82")
    assert [(a.ad_id, a.amount, a.binding) for a in r.allocations] == [("ad_135", 72, "ad limit"), ("ad_136", 38, "shared cap")]


def test_block_never_trimmed_and_negative_net_books_nothing(ds):
    _, r = _solve(ds, "case_470")
    assert r.allocations == () and all(b.disqualified for b in r.blocks)


def test_creative_gate_logs_matched_and_unmatched(ds):
    _, r = _solve(ds, "case_61")
    g = {x.ad_id: x for x in r.gate_scores}
    assert g["ad_64"].score == 2 and "explainer" in g["ad_64"].unmatched and g["ad_63"].score == 0


def test_case_599_gate_compares_candidates(ds):
    _, r = _solve(ds, "case_599")
    g = {x.ad_id: x for x in r.gate_scores}
    assert [(a.ad_id, a.amount) for a in r.allocations] == [("ad_58", 135)]
    assert any(m.startswith("calendar-first") for m in g["ad_58"].matched) and "no checklist" in g["ad_61"].unmatched


def test_min_outcomes_logged_and_tripwire(ds):
    import dataclasses
    v = case_view(ds, "case_43")
    d = read_case(v)
    r = solve(v, d)
    assert r.min_outcome_checks and all(ok for *_, ok in r.min_outcome_checks)
    with pytest.raises(InvariantError, match="M-1"):
        solve(v, dataclasses.replace(d, min_outcomes=999))
