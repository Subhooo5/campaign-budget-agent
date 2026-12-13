"""Check an output CSV against the contract; a thin CLI over campaign_agent/validate.py.

    python code/src/validate_output.py [output.csv] [--dataset PATH]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from campaign_agent.io_dataset import Dataset, load_dataset, resolve_data_dir  # noqa: E402
from campaign_agent.validate import file_problems  # noqa: E402


# Problems for `path` against the given case ids (default: the scored request file, in its order).
def check(path: Path, ds: Dataset, case_ids: list[str] | None = None) -> list[str]:
    ids = case_ids if case_ids is not None else [r.case_id for r in ds.requests if not r.is_sample]
    return file_problems(path, ds, ids)


# Prints the verdict; returns the exit code.
def report(path: Path, problems: list[str]) -> int:
    if problems:
        print(f"INVALID: {len(problems)} problem(s)")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"OK: {path} matches the output contract")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate output.csv against the output contract.")
    ap.add_argument("output", nargs="?", help="output CSV (default: output.csv next to the dataset folder)")
    ap.add_argument("--dataset", help="path to the dataset/ folder")
    args = ap.parse_args(argv)
    ds = load_dataset(resolve_data_dir(args.dataset))
    path = Path(args.output) if args.output else ds.root.parent / "output.csv"
    if not path.is_file():
        print(f"INVALID: 1 problem(s)\n  {path}: file not found")
        return 1
    return report(path, check(path, ds))


if __name__ == "__main__":
    sys.exit(main())
