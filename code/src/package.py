"""Submission packaging.

    python code/src/package.py code [--out PATH]   # submission-stage/ -> code.zip (no model cache), scanned, re-run from a fresh unzip
    python code/src/package.py transcript          # ~/.claude/projects history -> agent-trace.zip -> chat_transcript.zip

Run both from the repository root. Neither prints a secret.
"""
from __future__ import annotations

import argparse
import filecmp
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
ROOT = CODE.parent
STAGE = ROOT / "submission-stage"
EXCLUDE_DIRS = {"__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", ".mypy_cache", ".git", ".idea", ".vscode", "cache"}
EXCLUDE_FILES = {".env", ".DS_Store"}
EXCLUDE_SUFFIXES = {".tmp", ".pyc", ".zip"}
KEY_PATTERN = re.compile(rb"sk-ant-[A-Za-z0-9_\-]{8,}")
HISTORY = Path.home() / ".claude" / "projects" / ("-" + str(ROOT).strip("/").replace("/", "-"))


def secret_values() -> list[bytes]:
    env = ROOT / ".env"
    out = []
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if "KEY" in k.upper() and v.strip():
                    out.append(v.strip().strip('"').strip("'").encode())
    return out


def scan(path: Path) -> list[str]:
    """Names of zip members holding a secret value or an sk-ant- pattern (values never printed)."""
    hits = []
    secrets = secret_values()
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            data = z.read(name)
            if any(s in data for s in secrets) or KEY_PATTERN.search(data):
                hits.append(name)
            if name.endswith(".zip"):
                hits.append(f"{name} (nested archive)")
    return hits


def final_cache_entries() -> list[Path]:
    """Recorded responses behind the final run only: same model and labels as usage_ledger_final.json."""
    ledger = json.loads((CODE / "analysis" / "reports" / "usage_ledger_final.json").read_text(encoding="utf-8"))
    labels = {r["label"] for r in ledger}
    models = {r["model"] for r in ledger}
    keep = []
    for f in sorted((CODE / "data" / "cache" / "model").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        if rec.get("model") in models and rec.get("label") in labels:
            keep.append(f)
    return keep


def build_code(include_cache: bool, out: Path) -> Path:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    for src in CODE.rglob("*"):
        rel = src.relative_to(CODE)
        if any(p in EXCLUDE_DIRS for p in rel.parts) or src.name in EXCLUDE_FILES or src.suffix in EXCLUDE_SUFFIXES or src.is_dir():
            continue
        dst = STAGE / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    if include_cache:
        entries = final_cache_entries()
        for f in entries:
            dst = STAGE / "data" / "cache" / "model" / f.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
        print(f"recorded responses included: {len(entries)}")
    if out.exists():
        out.rename(out.with_name(out.stem + ".previous.zip"))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(STAGE.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(STAGE).as_posix())
    return out


def verify_code(zip_path: Path, include_cache: bool) -> None:
    hits = scan(zip_path)
    if hits:
        raise SystemExit(f"secret or nested archive found in code.zip: {hits}")
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        bad = [n for n in names if n.startswith(("dataset/", ".git/")) or n.endswith(".env") or "/.venv/" in n]
        if bad:
            raise SystemExit(f"excluded paths present: {bad[:5]}")
        for need in ("src/main.py", "src/validate_output.py", "README.md", "requirements.txt", ".env.example", "evaluation/evaluation.md", "evaluation/usage_report.md"):
            if need not in names:
                raise SystemExit(f"code.zip is missing {need}")
        print(f"code.zip: {len(names)} files, no secrets, no nested archive, no dataset/.env/.git")
        with tempfile.TemporaryDirectory() as tmp:
            z.extractall(tmp)
            if not include_cache:
                # reproduction check only: the final run's recorded responses are copied next to the unzip, never zipped
                for f in final_cache_entries():
                    dst = Path(tmp) / "data" / "cache" / "model" / f.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst)
            out = Path(tmp) / "reproduced.csv"
            res = subprocess.run([sys.executable, str(Path(tmp) / "src" / "main.py"), "--offline", "--data-dir", str(ROOT / "dataset"),
                                  "--out", str(out)], capture_output=True, text=True)
            if res.returncode != 0:
                raise SystemExit(f"fresh-unzip offline run failed: {res.stderr.strip()[-400:]}")
            same = filecmp.cmp(out, ROOT / "output.csv", shallow=False)
            print(f"fresh unzip offline run: {'byte-identical to output.csv' if same else 'DIFFERS from output.csv'}")
            if not same:
                raise SystemExit("reproduction mismatch")


def redact(data: bytes) -> tuple[bytes, int]:
    n = 0
    for s in secret_values():
        n += data.count(s)
        data = data.replace(s, b"[REDACTED-API-KEY]")
    data, k = KEY_PATTERN.subn(b"[REDACTED-API-KEY]", data)
    n += k
    data, k = re.subn(rb"[A-Za-z0-9._%+-]+@gmail\.com", b"[REDACTED-EMAIL]", data)
    return data, n + k


def build_transcript() -> None:
    stage = ROOT / "agent-trace" / "claude-code"
    if stage.parent.exists():
        shutil.rmtree(stage.parent)
    if not HISTORY.is_dir():
        raise SystemExit(f"no Claude Code history at {HISTORY}")
    redactions, files = 0, 0
    for src in sorted(HISTORY.rglob("*")):
        rel = src.relative_to(HISTORY)
        if src.is_dir() or rel.parts[0] == "memory":
            continue
        dst = stage / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        data, n = redact(src.read_bytes())
        dst.write_bytes(data)
        redactions += n
        files += 1
    print(f"staged {files} history files from {HISTORY.name} (memory/ excluded); redactions: {redactions}")
    trace_zip = ROOT / "agent-trace.zip"
    if trace_zip.exists():
        trace_zip.unlink()
    subprocess.run([sys.executable, "-m", "zipfile", "-c", str(trace_zip), "agent-trace/"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-m", "zipfile", "-t", str(trace_zip)], cwd=ROOT, check=True, capture_output=True)
    if scan(trace_zip) and not all(h.endswith("(nested archive)") for h in scan(trace_zip)):
        raise SystemExit("a secret survived redaction in agent-trace.zip")
    outer = ROOT / "chat_transcript.zip"
    if outer.exists():
        outer.unlink()
    subprocess.run([sys.executable, "-m", "zipfile", "-c", str(outer), "log.txt", "agent-trace.zip"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-m", "zipfile", "-t", str(outer)], cwd=ROOT, check=True, capture_output=True)
    listing = subprocess.run([sys.executable, "-m", "zipfile", "-l", str(outer)], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    print(listing.strip())
    for p in (trace_zip, outer):
        print(f"{p.name}: {p.stat().st_size:,} bytes sha256 {hashlib.sha256(p.read_bytes()).hexdigest()}")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("code")
    c.add_argument("--with-cache", action="store_true", help="also ship the final run's recorded model responses")
    c.add_argument("--out", default=str(ROOT / "code.zip"), help="zip path (default: code.zip at the repository root)")
    sub.add_parser("transcript")
    args = ap.parse_args()
    if args.cmd == "code":
        z = build_code(include_cache=args.with_cache, out=Path(args.out).resolve())
        verify_code(z, include_cache=args.with_cache)
        print(f"code.zip: {z.stat().st_size:,} bytes sha256 {hashlib.sha256(z.read_bytes()).hexdigest()}")
    else:
        build_transcript()
    return 0


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(main())
