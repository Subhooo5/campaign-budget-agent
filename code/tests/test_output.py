import json
import subprocess
import sys
from pathlib import Path

import pytest

from campaign_agent.io_dataset import case_view
from campaign_agent.render import to_row
from campaign_agent.validate import ValidationError, check_row, validate_file
from campaign_agent.writer import write_csv

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE / "src"))
from main import plan_case  # noqa: E402


def test_rows_are_compact_and_valid(ds):
    row = to_row(plan_case(ds, "case_01"))
    assert check_row(case_view(ds, "case_01"), row) == []
    assert ", " not in row["allocations_json"] and row["unallocated_budget_usd"] == "15"


def test_validator_catches_overspend_and_invisible_evidence(ds):
    row = to_row(plan_case(ds, "case_01"))
    allocs = json.loads(row["allocations_json"])
    allocs[0]["allocation_usd"] += 1000
    row["allocations_json"] = json.dumps(allocs, separators=(",", ":"))
    refs = json.loads(row["evidence_refs_json"]) + [{"source_id": "secondary-report_05", "detail": "published after the cutoff"}]
    row["evidence_refs_json"] = json.dumps(refs, separators=(",", ":"), ensure_ascii=False)
    errs = check_row(case_view(ds, "case_01"), row)
    assert any("A-1" in e for e in errs) and any("X-1" in e for e in errs)


def test_validate_file_rejects_wrong_row_set(ds, tmp_path):
    out = tmp_path / "out.csv"
    write_csv([to_row(plan_case(ds, "case_01"))], out)
    with pytest.raises(ValidationError):
        validate_file(out, ds, ["case_36"])


def test_two_runs_are_byte_identical(tmp_path):
    outs = []
    for name in ("a.csv", "b.csv"):
        out = tmp_path / name
        subprocess.run([sys.executable, str(CODE / "src" / "main.py"), "--samples", "--deterministic", "--out", str(out)], check=True, capture_output=True)
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]


def test_validator_rejects_an_unfundable_allocation_on_its_own(ds):
    row = to_row(plan_case(ds, "case_01"))
    allocs = json.loads(row["allocations_json"]) + [{"ad_variant_id": "ad_12", "scope": {"scope_id": "scope_29"}, "allocation_usd": 1}]
    row["allocations_json"] = json.dumps(allocs, separators=(",", ":"))
    row["unallocated_budget_usd"] = "14"
    assert any("E-1" in e for e in check_row(case_view(ds, "case_01"), row))


def test_validator_imports_no_decision_module():
    import ast
    import inspect
    from campaign_agent import validate
    imports = {n.module for n in ast.walk(ast.parse(inspect.getsource(validate))) if isinstance(n, ast.ImportFrom)}
    assert not imports & {"campaign_agent.solver", "campaign_agent.eligibility", "campaign_agent.metrics", "campaign_agent.rationale"}
