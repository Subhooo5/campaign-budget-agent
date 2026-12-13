"""Builds evaluation/usage_report.md from the ledger of the run that produced output.csv (and the evaluator's judge ledger)."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
REPORTS = CODE / "analysis" / "reports"
OUT = CODE / "evaluation" / "usage_report.md"
REQUESTS = 500
PRICE_SOURCE = ("Anthropic pricing page, https://platform.claude.com/docs/en/about-claude/pricing, fetched 2026-12-13 "
                "(no last-updated date shown). USD per million tokens: Opus 5.5 $4 input / $20 output / $0.20 cache read / "
                "$5 5-minute cache write; Sonnet 5.5 $2 / $10 / $0.10 / $2.50; Haiku 5.5 (prompts up to 100K tokens) "
                "$0.10 / $0.50 / $0.01 / $0.125. Every prompt in these runs is far below 100K tokens.")


def _table(records: list[dict], title: str) -> tuple[list[str], dict[str, float]]:
    by = defaultdict(list)
    for r in records:
        by[r["model"]].append(r)
    lines = [f"### {title}", "",
             "| model | logical calls | API attempts | failed attempts | replayed from cache | input tokens | output tokens | cache-read tokens | cache-write tokens | total tokens | est. cost (USD) |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    tot = defaultdict(float)
    for model, rs in sorted(by.items()):
        row = {"calls": len({r["label"] for r in rs}), "attempts": len(rs), "failed": sum(r["status"] != "ok" for r in rs),
               "cached": sum(r["cached"] for r in rs), "in": sum(r["input_tokens"] for r in rs), "out": sum(r["output_tokens"] for r in rs),
               "cr": sum(r["cache_read"] for r in rs), "cw": sum(r["cache_write"] for r in rs), "usd": sum(r["usd"] for r in rs)}
        row["total"] = row["in"] + row["out"] + row["cr"] + row["cw"]
        for k, val in row.items():
            tot[k] += val
        lines.append(f"| {model} | {row['calls']} | {row['attempts']} | {row['failed']} | {row['cached']} | {row['in']:,} | {row['out']:,} | "
                     f"{row['cr']:,} | {row['cw']:,} | {row['total']:,} | {row['usd']:.4f} |")
    lines.append(f"| **total** | {int(tot['calls'])} | {int(tot['attempts'])} | {int(tot['failed'])} | {int(tot['cached'])} | {int(tot['in']):,} | "
                 f"{int(tot['out']):,} | {int(tot['cr']):,} | {int(tot['cw']):,} | {int(tot['total']):,} | {tot['usd']:.4f} |")
    return lines + [""], tot


def build(run_ledger: Path, evaluator_ledger: Path | None) -> str:
    run = json.loads(run_ledger.read_text(encoding="utf-8"))
    stages = defaultdict(list)
    for r in run:
        stages[r["label"].split(":")[0]].append(r)
    lines = ["# Token usage and cost report", "",
             f"Run: the final full run that produced the submitted `output.csv` (ledger `{run_ledger.relative_to(CODE)}`), "
             f"{REQUESTS} scored requests. Provider: Anthropic (Claude API).", "",
             "Every API attempt is recorded, including attempts that failed validation and were retried. Calls served from "
             "the recorded-response cache are counted separately and carry the usage and cost of the original paid call. "
             "Decisions are made by code; the model describes media, parses sentences no template covers, reads placement "
             "notes and writes prose.", "",
             "The run was resumed twice: the first live invocation stopped when the API account's credit balance ran out, "
             "and a later invocation re-wrote the few rows whose plans changed after three bug fixes. Every call that "
             "completed was cached, so in the final invocation most calls appear as replays; their usage and cost are the "
             "original paid call's, including failed attempts. The two requests rejected for the credit balance returned no "
             "tokens and are not in this ledger.", ""]
    table, tot = _table(run, "Run that produced output.csv")
    lines += table
    lines += ["| metric | value |", "|---|---|",
              f"| total tokens (input + output + cache read + cache write) | {int(tot['total']):,} |",
              f"| average tokens per request | {tot['total'] / REQUESTS:,.1f} |",
              f"| estimated total cost | ${tot['usd']:.4f} |",
              f"| estimated cost per request | ${tot['usd'] / REQUESTS:.5f} |", "",
              "### By stage", "", "| stage | logical calls | API attempts | failed attempts | est. cost (USD) |", "|---|---|---|---|---|"]
    for st, rs in sorted(stages.items()):
        lines.append(f"| {st} | {len({r['label'] for r in rs})} | {len(rs)} | {sum(r['status'] != 'ok' for r in rs)} | {sum(r['usd'] for r in rs):.4f} |")
    if evaluator_ledger is not None and evaluator_ledger.exists():
        ev = json.loads(evaluator_ledger.read_text(encoding="utf-8"))
        table, etot = _table(ev, "Evaluator model-judge pass (separate; not part of the run that produced output.csv)")
        lines += ["", "## Evaluator", "", "The evaluator's sampled prose judge makes its own calls (label `evaluator:`). They are "
                  "reported here only and are excluded from the totals above.", ""] + table
    lines += ["", "## Prices", "", PRICE_SOURCE, ""]
    return "\n".join(lines)


def main() -> int:
    run = REPORTS / "usage_ledger_final.json"
    OUT.write_text(build(run, REPORTS / "usage_ledger_evaluator.json") + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
