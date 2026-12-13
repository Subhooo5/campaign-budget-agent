"""Campaign budget agent: writes one allocation plan per scored request to output.csv.

    python code/src/main.py                          # from the repository root
    python src/main.py --data-dir path/to/dataset    # from an unpacked code.zip
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from campaign_agent.directives import DirectiveError, coverage, read_case  # noqa: E402
from campaign_agent.evidence.media import describe_all, requirement_elements  # noqa: E402
from campaign_agent.evidence.question import read_question  # noqa: E402
from campaign_agent.evidence.writer import write  # noqa: E402
from campaign_agent.llm.client import Budget, Client, Ledger, ModelError, load_dotenv  # noqa: E402
from campaign_agent.io_dataset import Dataset, DatasetError, case_view, load_dataset  # noqa: E402
from campaign_agent.preflight import run_checks  # noqa: E402
from campaign_agent.rationale import Rationale, build  # noqa: E402
from campaign_agent.render import to_row  # noqa: E402
from campaign_agent.solver import Evidence, InvariantError, solve  # noqa: E402
from campaign_agent.writer import write_csv  # noqa: E402
from validate_output import check, report  # noqa: E402

TRACES = CODE / "data" / "traces"
REPORTS = CODE / "analysis" / "reports"
MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
WORKERS = 8
PREDICTIONS = CODE / "analysis" / "reports" / "predictions"


class StageError(RuntimeError):
    """A failure with a message the user can act on; printed without a traceback."""


def plan_case(ds: Dataset, case_id: str) -> Rationale:
    v = case_view(ds, case_id)
    d = read_case(v)
    return build(v, d, solve(v, d))


def plan_case_with_model(ds: Dataset, case_id: str, client: Client, model: str, tags: dict, reqs: dict,
                         write_prose: bool = True) -> Rationale:
    v = case_view(ds, case_id)
    d = read_case(v)
    served = {ad: {s.segment_start_ms for s in v.video_segments for dl in v.deliveries
                   if dl.delivery_id == s.delivery_id and dl.ad_id == ad} for ad in v.ads}
    ad_tags = {ad: {k: " | ".join(tags[p].text(served[ad]).get(k, "") for p in v.ads[ad].media_paths if p in tags)
                    for k in ("tag objects", "tag people", "tag setting", "tag on_screen_text", "tag cta")} for ad in v.ads}
    reading = read_question(client, model, v, d)
    r = solve(v, d, Evidence(ad_tags, reqs, reading))
    plan = build(v, d, r, write(client, model, v, build(v, d, r)) if write_prose else None)
    plan.trace["question_labels"] = [list(x) for x in reading.labels] if reading else []
    return plan


def say(label: str, result: str) -> None:
    print(f"{label:<24} {result}", flush=True)


def run(args: argparse.Namespace) -> int:
    started = time.monotonic()
    try:
        ds = load_dataset(args.data_dir)
    except DatasetError as exc:
        raise StageError(str(exc)) from exc
    requests = [r for r in ds.requests if r.is_sample == args.samples]
    say("Loading dataset", f"{len(requests)} {'sample' if args.samples else 'scored'} requests, {len(ds.briefs)} briefs")

    failed = [c for c in run_checks(ds) if not c.ok]
    if failed:
        raise StageError("dataset does not match the kickoff inputs: " + "; ".join(f"{c.name} ({c.detail})" for c in failed[:3]))
    say("Checking inputs", "ok")

    cov = coverage(ds)
    say("Reading directives", f"{cov['matched']} matched, {cov['queued']} queued for the model, 0 dropped")

    ledger = Ledger()
    if args.deterministic:
        plans = [plan_case(ds, r.case_id) for r in requests]
        say("Planning", f"{len(plans)} plans (deterministic only, no model)")
    else:
        load_dotenv(ds.root.parent / ".env")
        load_dotenv(CODE / ".env")
        model = MODELS[args.model]
        client = Client(args.offline, Budget(args.max_calls, args.max_usd), ledger)
        tag = args.tag if args.samples else ("replay" if args.offline else "final")
        try:
            tags = describe_all(client, model, ds, WORKERS)
            say("Describing media", f"{len(tags)} files")
            sentences = sorted({r.text for c in requests for r in read_case(case_view(ds, c.case_id)).limit_requirements})
            with ThreadPoolExecutor(WORKERS) as pool:
                reqs = dict(zip(sentences, pool.map(lambda t: requirement_elements(client, model, t), sentences)))
                say("Reading placement notes", f"{len(reqs)} distinct notes")
                plans = list(pool.map(lambda r: plan_case_with_model(ds, r.case_id, client, model, tags, reqs), requests))
        finally:
            ledger.write(REPORTS / f"usage_ledger_{tag}.json")
        say("Planning", f"{len(plans)} plans with {args.model}")

    out = Path(args.out) if args.out else (PREDICTIONS / f"{args.tag}.csv" if args.samples else ds.root.parent / "output.csv")
    write_csv([to_row(p) for p in plans], out)
    if args.samples:
        (PREDICTIONS / f"{args.tag}_traces.json").write_text(
            json.dumps({p.case_id: p.trace for p in plans}, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    elif not args.out:
        TRACES.mkdir(exist_ok=True)
        for p in plans:
            (TRACES / f"{p.case_id}.json").write_text(json.dumps(p.trace, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    say("Writing output", str(out))

    if report(out, check(out, ds, [r.case_id for r in requests])):
        return 1
    n = len(requests)

    deps = sum(1 for p in plans if p.trace["open_dependencies"])
    paid = [x for x in ledger.records if not x["cached"]]
    print(f"\nDone in {time.monotonic() - started:.1f}s")
    print(f"  rows written        {n}")
    print(f"  output              {out}")
    print(f"  validation          passed")
    print(f"  open dependencies   {deps} cases (see traces)")
    if not args.deterministic:
        print(f"  model calls         {len(ledger.records)} ({len(paid)} paid, {len(ledger.records) - len(paid)} from cache)")
        print(f"  paid this run       ${ledger.paid_usd():.4f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write output.csv with one campaign plan per scored request.")
    ap.add_argument("--data-dir", help="path to the dataset/ folder (default: ../dataset next to code/)")
    ap.add_argument("--out", help="output path (default: output.csv next to the dataset folder)")
    ap.add_argument("--samples", action="store_true", help="plan the 37 sample requests into analysis/reports/predictions/<tag>.csv")
    ap.add_argument("--tag", default="run", help="prediction file name for --samples")
    ap.add_argument("--model", choices=sorted(MODELS), default="opus", help="model for media tags, question reading, placement notes and prose")
    ap.add_argument("--offline", action="store_true", help="replay cached model responses only; fail on a cache miss")
    ap.add_argument("--deterministic", action="store_true", help="skip the model layer (Phase 2 behaviour)")
    ap.add_argument("--max-usd", type=float, default=15.0, help="stop before a paid call would pass this spend")
    ap.add_argument("--max-calls", type=int, default=3000, help="stop before this many paid calls")
    ap.add_argument("--verbose", action="store_true", help="show full tracebacks")
    args = ap.parse_args(argv)
    try:
        return run(args)
    except (StageError, InvariantError, DirectiveError, ModelError) as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
    except Exception as exc:  # last resort: one line unless --verbose
        if args.verbose:
            traceback.print_exc()
        else:
            print(f"\nerror: unexpected {type(exc).__name__}: {exc} (rerun with --verbose for details)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
