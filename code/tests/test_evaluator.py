import ast
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("campaign_evaluator", CODE / "src" / "evaluation" / "main.py")
assert _spec is not None and _spec.loader is not None
evaluator = importlib.util.module_from_spec(_spec)
sys.modules["campaign_evaluator"] = evaluator
_spec.loader.exec_module(evaluator)

OUTPUT = CODE.parent / "output.csv"


@pytest.fixture(scope="module")
def world():
    data = evaluator.load(CODE.parent / "dataset")
    rows = evaluator.read_output(OUTPUT)
    return data, rows


def verdict(data, row, trace=None):
    v = evaluator.Verdict(row["case_id"])
    c = evaluator.case_records(data, row["case_id"])
    evaluator.check_evidence(c, row, data, v)
    evaluator.check_reasoning(c, row, v)
    evaluator.check_decision(c, row, trace or {}, v)
    return v


def first(rows, data, pred):
    for cid, row in rows.items():
        if pred(cid, row, evaluator.case_records(data, cid)):
            return copy.deepcopy(row)
    pytest.skip("no case matches")


def funded(row):
    return json.loads(row["allocations_json"])


def set_allocs(row, allocs, budget, keep_unallocated=False):
    row["allocations_json"] = json.dumps(allocs, separators=(",", ":"))
    if not keep_unallocated:
        row["unallocated_budget_usd"] = str(int(budget - sum(a["allocation_usd"] for a in allocs)))
    return row


def failed(v, needle):
    text = " | ".join(r for g in v.fails.values() for r in g)
    return v.verdict == "FAIL" and needle in text


def test_evaluator_imports_no_agent_decision_code():
    tree = ast.parse((CODE / "src" / "evaluation" / "main.py").read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    banned = {"campaign_agent.solver", "campaign_agent.metrics", "campaign_agent.eligibility", "campaign_agent.directives",
              "campaign_agent.rationale", "campaign_agent.validate", "campaign_agent.io_dataset"}
    assert not mods & banned


def test_unmutated_rows_have_no_failures(world):
    data, rows = world
    assert all(verdict(data, r).verdict != "FAIL" for r in list(rows.values())[:60])


def test_overspent_scope_cap_fails(world):
    data, rows = world
    row = first(rows, data, lambda cid, r, c: any(c.scopes[a["scope"]["scope_id"]]["max_spend_usd"] for a in funded(r)))
    allocs = funded(row)
    sc = allocs[0]["scope"]["scope_id"]
    c = evaluator.case_records(data, row["case_id"])
    allocs[0]["allocation_usd"] = int(c.scopes[sc]["max_spend_usd"]) + 1
    set_allocs(row, allocs, float(c.req["budget_usd"]) + 1000, keep_unallocated=True)
    assert failed(verdict(data, row), "scope cap") or failed(verdict(data, row), "ad limit")


def test_ineligible_scope_fails(world):
    data, rows = world
    row = first(rows, data, lambda cid, r, c: funded(r) and any(not s["eligible"] for s in c.scopes.values()))
    c = evaluator.case_records(data, row["case_id"])
    bad = next(k for k, s in c.scopes.items() if not s["eligible"])
    allocs = funded(row)
    allocs[0]["scope"]["scope_id"] = bad
    assert failed(verdict(data, set_allocs(row, allocs, float(c.req["budget_usd"]))), "not eligible")


def test_pending_secondary_funding_fails(world):
    data, rows = world
    def pending_pair(c):
        for d in c.deliveries.values():
            if c.scopes[d["scope_id"]]["eligible"] and evaluator.pair_numbers(c, d["ad_id"], d["scope_id"])["pct"] is None:
                return d
    row = first(rows, data, lambda cid, r, c: funded(r) and pending_pair(c))
    c = evaluator.case_records(data, row["case_id"])
    d = pending_pair(c)
    assert d is not None
    allocs = funded(row)[:1]
    allocs[0].update({"ad_variant_id": d["ad_id"], "scope": {"scope_id": d["scope_id"]}, "allocation_usd": 1})
    assert failed(verdict(data, set_allocs(row, allocs, float(c.req["budget_usd"]))), "secondary")


def test_post_cutoff_citation_fails(world):
    data, rows = world
    def late(c):
        sids = set(c.scopes)
        dels = {k for k, d in data.deliveries.items() if d["scope_id"] in sids}
        return next((s["report_id"] for s in data.secondaries if s["delivery_id"] in dels and s["reported_on"] > c.as_of), None)
    row = first(rows, data, lambda cid, r, c: late(c))
    rid = late(evaluator.case_records(data, row["case_id"]))
    refs = json.loads(row["evidence_refs_json"]) + [{"source_id": rid, "detail": "late"}]
    row["evidence_refs_json"] = json.dumps(refs)
    assert failed(verdict(data, row), "not visible at as_of")


def test_broken_unallocated_arithmetic_fails(world):
    data, rows = world
    row = copy.deepcopy(next(iter(rows.values())))
    row["unallocated_budget_usd"] = str(float(row["unallocated_budget_usd"]) + 5)
    assert failed(verdict(data, row), "unallocated")


def test_nonexistent_id_fails(world):
    data, rows = world
    row = copy.deepcopy(next(iter(rows.values())))
    row["evidence_refs_json"] = json.dumps(json.loads(row["evidence_refs_json"]) + [{"source_id": "outcome-report_999999", "detail": "x"}])
    assert failed(verdict(data, row), "unknown id")


def test_timestamp_outside_windows_fails(world):
    data, rows = world
    row = first(rows, data, lambda cid, r, c: funded(r) and c.segments)
    ad = funded(row)[0]["ad_variant_id"]
    row["creative_recommendations_json"] = json.dumps([{"ad_variant_id": ad, "element": "video opening", "reference": "09:58–09:59",
                                                        "proposed_change": "x", "reason": "x", "source_id": ad}])
    assert failed(verdict(data, row), "not a served segment window")


def test_miscomputed_test_cost_fails(world):
    data, rows = world
    row = first(rows, data, lambda cid, r, c: any(x.get("estimated_cost_usd") is not None and "slot" not in x for x in json.loads(r["comparisons_json"])))
    cmps = json.loads(row["comparisons_json"])
    for x in cmps:
        if x.get("estimated_cost_usd") is not None:
            x["estimated_cost_usd"] += 7
    row["comparisons_json"] = json.dumps(cmps)
    assert failed(verdict(data, row), "test cost")


def test_ad_limit_breach_fails(world):
    data, rows = world
    def limited(r, c):
        return [a for a in funded(r) if (evaluator.latest_limit(c, a["ad_variant_id"], a["scope"]["scope_id"]) or {}).get("max_spend_usd")]
    row = first(rows, data, lambda cid, r, c: limited(r, c))
    c = evaluator.case_records(data, row["case_id"])
    allocs = funded(row)
    a = limited(row, c)[0]
    for x in allocs:
        if x == a:
            x["allocation_usd"] = int(evaluator.latest_limit(c, a["ad_variant_id"], a["scope"]["scope_id"])["max_spend_usd"]) + 3
    set_allocs(row, allocs, float(c.req["budget_usd"]), keep_unallocated=True)
    assert failed(verdict(data, row), "ad limit")


def test_shared_cap_breach_fails(world):
    data, rows = world
    row = copy.deepcopy(rows["case_82"])
    allocs = funded(row)
    for x in allocs:
        if x["ad_variant_id"] == "ad_136":
            x["allocation_usd"] = 53
    set_allocs(row, allocs, 125.0)
    assert failed(verdict(data, row), "shared cap")


def test_wrong_metric_value_fails(world):
    data, rows = world
    row = copy.deepcopy(next(r for r in rows.values() if json.loads(r["decision_metrics_json"])))
    ms = json.loads(row["decision_metrics_json"])
    ms[0]["spend_usd"] = ms[0]["spend_usd"] + 11
    row["decision_metrics_json"] = json.dumps(ms)
    assert failed(verdict(data, row), "spend")
