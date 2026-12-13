"""Directive coverage over all 500 scored questions and all ad-limit reasons (CONTRACT §8, T-1 and T-3).

Writes analysis/reports/directive_coverage.md: trigger-sentence totals, per-template match counts (so a template that
matches suspiciously many or few sentences is visible), and every sentence queued for the model.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campaign_agent.directives import TEMPLATES, coverage  # noqa: E402
from campaign_agent.io_dataset import load_dataset  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "reports" / "directive_coverage.md"))
    args = ap.parse_args()
    cov = coverage(load_dataset(args.data_dir))
    per = cov["per_template"]
    lines = ["# Directive coverage", "",
             f"Trigger sentences: {cov['triggered']}; matched a template: {cov['matched']}; queued for the model: "
             f"{cov['queued']}; dropped: {cov['triggered'] - cov['matched'] - cov['queued']}.", "",
             "## Matches per template (T-3)", "", "| template | kind | source | matches |", "|---|---|---|---|"]
    lines += [f"| {t.name} | {t.kind} | {t.source} | {per.get(t.name, 0)} |"
              for t in sorted(TEMPLATES, key=lambda t: (-per.get(t.name, 0), t.name))]
    unused = [t.name for t in TEMPLATES if not per.get(t.name)]
    lines += ["", f"Templates with zero matches in the scored set: {', '.join(unused) or 'none'}.", "",
              "## Queued for the model", "", "| source | sentence |", "|---|---|"]
    lines += [f"| {sid} | {s.replace('|', '/')} |" for sid, s in cov["queue"]]
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
