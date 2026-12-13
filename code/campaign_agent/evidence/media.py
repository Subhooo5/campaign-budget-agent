"""Typed tags for every media file, and requirement elements for placement notes (CONTRACT §8, A-19).

Videos are sampled with ffmpeg at the video_segment_metrics boundaries; each frame's window comes from those rows,
never from the model.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from campaign_agent.io_dataset import Dataset
from campaign_agent.llm import schemas
from campaign_agent.llm.client import Client, Image, Request

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
MEDIA_PROMPT = (PROMPTS / "media_system.md").read_text(encoding="utf-8")
REQ_PROMPT = (PROMPTS / "requirement_system.md").read_text(encoding="utf-8")
MAX_TAG = 120
MAX_TEXT_LINE = 400


@dataclass(frozen=True)
class Frame:
    start_ms: int
    end_ms: int | None
    tags: dict


@dataclass(frozen=True)
class MediaTags:
    path: str
    frames: tuple[Frame, ...]

    def text(self, served: set[int] | None = None) -> dict[str, str]:
        """Tags joined per field; with `served` segment starts, only frames from the portion that played."""
        out: dict[str, list[str]] = {}
        for f in self.frames:
            if served and f.start_ms not in served:
                continue
            for k in ("objects", "people", "on_screen_text", "cta"):
                out.setdefault(f"tag {k}", []).extend(f.tags[k])
            out.setdefault("tag setting", []).append(f.tags["setting"])
        return {k: " | ".join(v) for k, v in out.items()}


def _windows(ds: Dataset, path: str) -> list[tuple[int, int | None]]:
    ads = {a.ad_id for a in ds.ads.values() if path in a.media_paths}
    dels = {d.delivery_id for d in ds.deliveries.values() if d.ad_id in ads}
    bounds: list[tuple[int, int | None]] = sorted({(s.segment_start_ms, s.segment_end_ms) for s in ds.video_segments if s.delivery_id in dels})
    return bounds or [(0, None)]


def _frame(file: Path, ms: int) -> bytes:
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ms / 1000:.3f}", "-i", str(file), "-frames:v", "1",
                          "-vf", "scale=640:-2", "-q:v", "5", "-f", "image2", "-c:v", "mjpeg", "pipe:1"],
                         capture_output=True, check=True)
    return out.stdout


def _describe(client: Client, model: str, ds: Dataset, path: str) -> MediaTags:
    file = ds.root / path
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    if path.endswith(".mp4"):
        windows = _windows(ds, path)
        images = [Image("image/jpeg", _frame(file, start), f"{digest}@{start}") for start, _ in windows]
    else:
        windows = [(0, None)]
        images = [Image("image/jpeg", file.read_bytes(), digest)]
    parts: list = []
    for i, img in enumerate(images):
        parts += [f"Frame {i}:", img]
    parts.append(f"Describe frames 0 to {len(images) - 1}.")

    def check(data: dict) -> list[str]:
        errs = schemas.validate(data, schemas.MEDIA)
        if errs:
            return errs
        if sorted(f["frame_index"] for f in data["frames"]) != list(range(len(images))):
            return [f"return exactly one entry for each frame_index 0..{len(images) - 1}"]
        too_long = [t for f in data["frames"] for k in ("objects", "people", "cta") for t in f[k] if len(t) > MAX_TAG]
        too_long += [t for f in data["frames"] for t in f["on_screen_text"] if len(t) > MAX_TEXT_LINE]
        return [f"tags must be at most {MAX_TAG} characters ({MAX_TEXT_LINE} for on-screen text lines): {too_long[:2]}"] if too_long else []

    data = client.call(Request(model, MEDIA_PROMPT, tuple(parts), schemas.MEDIA, f"media:{path}", 3000), check)
    frames = sorted(data["frames"], key=lambda f: f["frame_index"])
    return MediaTags(path, tuple(Frame(w[0], w[1], {k: f[k] for k in ("objects", "people", "setting", "on_screen_text", "cta")})
                                 for w, f in zip(windows, frames)))


def describe_all(client: Client, model: str, ds: Dataset, workers: int = 8) -> dict[str, MediaTags]:
    paths = sorted({p for a in ds.ads.values() for p in a.media_paths})
    with ThreadPoolExecutor(workers) as pool:
        return dict(zip(paths, pool.map(lambda p: _describe(client, model, ds, p), paths)))


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower())}


def requirement_elements(client: Client, model: str, sentence: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    def check(data: dict) -> list[str]:
        errs = schemas.validate(data, schemas.REQUIREMENT)
        if errs:
            return errs
        bad = [e for e in data["required_elements"] + data["excluded_elements"] if not _words(e) <= _words(sentence)]
        return [f"elements must use only words from the sentence: {bad}"] if bad else []

    key = hashlib.sha256(sentence.encode()).hexdigest()[:12]
    data = client.call(Request(model, REQ_PROMPT, (schemas.fence(sentence, "placement note"),), schemas.REQUIREMENT,
                               f"requirement:{key}", 1500), check)
    return tuple(data["required_elements"]), tuple(data["excluded_elements"])
