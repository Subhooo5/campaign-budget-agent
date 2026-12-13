"""Model client: content-addressed cache, offline replay, usage ledger, budget caps, error taxonomy (CONTRACT §9)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, cast

if TYPE_CHECKING:
    from anthropic.types import MessageParam, OutputConfigParam

CODE = Path(__file__).resolve().parents[2]
CACHE_DIR = CODE / "data" / "cache" / "model"

# USD per million tokens (input, output, cache read) from the claude-api reference (cached 2026-11-03). Cache reads
# for Opus 5.5 ($0.20) and Sonnet 5.5 ($0.10) are listed there; Haiku 5.5's is not, so 0.1x input is assumed.
# 5-minute cache writes are billed at 1.25x input for every model.
PRICES = {"claude-haiku-5-5": (0.10, 0.50, 0.01), "claude-sonnet-5-5": (2.00, 10.00, 0.10), "claude-opus-5-5": (4.00, 20.00, 0.20)}


class ModelError(RuntimeError):
    pass


class RefusalError(ModelError):
    pass


class ParseError(ModelError):
    pass


class TransportError(ModelError):
    pass


class CacheMissError(ModelError):
    pass


class BudgetError(ModelError):
    pass


@dataclass(frozen=True)
class Image:
    media_type: str
    data: bytes
    identity: str  # stable source identity (file hash + timestamp); the cache key uses it instead of the bytes


@dataclass(frozen=True)
class Request:
    model: str
    system: str
    parts: tuple[str | Image, ...]
    schema: dict
    label: str
    max_tokens: int = 4000
    effort: str = "low"

    def key(self) -> str:
        body = {"model": self.model, "system": self.system, "schema": self.schema, "max_tokens": self.max_tokens,
                "effort": self.effort, "parts": [p if isinstance(p, str) else {"image": p.identity} for p in self.parts]}
        return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def content(self) -> list[dict]:
        out: list[dict] = []
        for p in self.parts:
            if isinstance(p, str):
                out.append({"type": "text", "text": p})
            else:
                out.append({"type": "image", "source": {"type": "base64", "media_type": p.media_type,
                                                        "data": base64.b64encode(p.data).decode()}})
        return out


def call_cost(model: str, usage: dict) -> float:
    if model not in PRICES:
        raise ModelError(f"no price for {model}: add it to PRICES before making paid calls")
    pin, pout, pread = PRICES[model]
    return (usage["input_tokens"] * pin + usage["output_tokens"] * pout + usage["cache_read"] * pread
            + usage["cache_write"] * pin * 1.25) / 1e6


@dataclass
class Ledger:
    """Every attempt, paid or replayed from cache, including failures."""
    records: list[dict] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, **rec) -> None:
        with self.lock:
            self.records.append(rec)

    def paid_usd(self) -> float:
        return sum(r["usd"] for r in self.records if not r["cached"])

    def paid_calls(self) -> int:
        return sum(1 for r in self.records if not r["cached"])

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = sorted(self.records, key=lambda r: (r["label"], r["attempt"]))
        path.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n", encoding="utf-8")


@dataclass
class Budget:
    max_paid_calls: int
    max_usd: float
    per_call_estimate_usd: float = 0.05

    def preflight(self, ledger: Ledger) -> None:
        if ledger.paid_calls() >= self.max_paid_calls:
            raise BudgetError(f"paid-call cap {self.max_paid_calls} reached")
        if ledger.paid_usd() + self.per_call_estimate_usd > self.max_usd:
            raise BudgetError(f"spend ${ledger.paid_usd():.2f} + next call would pass the ${self.max_usd:.2f} cap")


class Client:
    def __init__(self, offline: bool, budget: Budget, ledger: Ledger, cache_dir: Path = CACHE_DIR) -> None:
        self.offline, self.budget, self.ledger, self.cache_dir = offline, budget, ledger, cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._api = None
        self._lock = threading.Lock()

    def _client(self):
        with self._lock:
            if self._api is None:
                import anthropic
                if not os.environ.get("ANTHROPIC_API_KEY"):
                    raise ModelError("ANTHROPIC_API_KEY is not set: add it to .env, or run with --offline to replay the cache")
                self._api = anthropic.Anthropic(max_retries=0, timeout=120.0)
            return self._api

    def call(self, req: Request, check: Callable[[dict], list[str]]) -> dict:
        key = req.key()
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            rec = json.loads(path.read_text(encoding="utf-8"))
            errors = check(rec["data"])
            if errors:
                raise ParseError(f"{req.label}: cached response fails validation: {errors[:3]}")
            for att in rec.get("attempts") or [dict(rec["usage"], attempt=1, status="ok", usd=rec["usd"])]:
                self.ledger.add(label=req.label, model=rec["model"], cached=True, **dict({"errors": []}, **att))
            return rec["data"]
        if self.offline:
            raise CacheMissError(f"{req.label}: no cached model response (key {key[:12]}); rerun with the API key set")
        start = len(self.ledger.records)
        data, usage, usd = self._live(req, check)
        attempts = [{k: r[k] for k in ("attempt", "status", "usd", "input_tokens", "output_tokens", "cache_read", "cache_write", "errors")}
                    for r in self.ledger.records[start:] if r["label"] == req.label]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"key": key, "label": req.label, "model": req.model, "data": data, "usage": usage, "usd": usd,
                                   "attempts": attempts},
                                  indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        return data

    def _live(self, req: Request, check: Callable[[dict], list[str]]) -> tuple[dict, dict, float]:
        import anthropic
        api = self._client()
        messages = cast("list[MessageParam]", [{"role": "user", "content": req.content()}])
        output_config = cast("OutputConfigParam", {"effort": req.effort, "format": {"type": "json_schema", "schema": req.schema}})
        transport_retries = 0
        for attempt in range(1, 4):
            self.budget.preflight(self.ledger)
            try:
                resp = api.messages.create(
                    model=req.model, max_tokens=req.max_tokens,
                    system=[{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}],
                    messages=messages,
                    output_config=output_config,
                )
            except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.APITimeoutError, anthropic.InternalServerError) as exc:
                self.ledger.add(label=req.label, attempt=attempt, model=req.model, cached=False, status="transport_error",
                                usd=0.0, input_tokens=0, output_tokens=0, cache_read=0, cache_write=0, errors=[str(exc)[:200]])
                transport_retries += 1
                if transport_retries > 2:
                    raise TransportError(f"{req.label}: {exc}") from exc
                time.sleep(2 ** transport_retries)
                continue
            except anthropic.APIStatusError as exc:
                self.ledger.add(label=req.label, attempt=attempt, model=req.model, cached=False, status=f"api_error_{exc.status_code}",
                                usd=0.0, input_tokens=0, output_tokens=0, cache_read=0, cache_write=0, errors=[str(exc.message)[:200]])
                raise ModelError(f"{req.label}: API error {exc.status_code}: {exc.message}") from exc
            u = resp.usage
            usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                     "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
                     "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0}
            usd = call_cost(req.model, usage)
            if resp.stop_reason == "refusal":
                self.ledger.add(label=req.label, attempt=attempt, model=req.model, cached=False, status="refusal", usd=usd, errors=["refusal"], **usage)
                raise RefusalError(f"{req.label}: model refused")
            text = next((b.text for b in resp.content if b.type == "text"), "")
            try:
                data = json.loads(text)
                errors = check(data)
            except json.JSONDecodeError as exc:
                data, errors = None, [f"invalid JSON: {exc}"]
            status = "ok" if not errors else "parse_error"
            self.ledger.add(label=req.label, attempt=attempt, model=req.model, cached=False, status=status, usd=usd, errors=errors[:8], **usage)
            if not errors and isinstance(data, dict):
                return data, usage, usd
            messages = cast("list[MessageParam]", [
                messages[0], {"role": "assistant", "content": text or "{}"},
                {"role": "user", "content": "Your answer failed validation. Fix exactly these problems and answer again:\n- " + "\n- ".join(errors[:12])}])
        raise ParseError(f"{req.label}: still invalid after retries: {errors[:3]}")


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
