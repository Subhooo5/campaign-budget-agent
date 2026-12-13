"""Which (ad, scope) pairs may be funded, and with what caps and gates (CONTRACT §4, §8)."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from campaign_agent.directives import Directives
from campaign_agent.io_dataset import Ad, AdLimit, CaseView
from campaign_agent.metrics import PairMetrics

SYNONYMS_FILE = Path(__file__).resolve().parents[1] / "config" / "creative_synonyms.json"
GATE_STOP = {"the", "a", "an", "and", "with", "use", "of", "to", "for", "in", "on"}
GATE_MODALITY = {"creative", "copy", "wording", "visual", "message"}
MEDIA_TYPE = {"video": ".mp4", "still": ".jpg"}


def decision_pairs(v: CaseView) -> list[tuple[str, str]]:
    eligible = {s.scope_id for s in v.scopes if s.eligible}
    return sorted({(d.ad_id, d.scope_id) for d in v.deliveries
                   if d.scope_id in eligible and v.ads[d.ad_id].ad_source == "campaign"},
                  key=lambda p: (_num(p[1]), _num(p[0])))


def _num(identifier: str) -> int:
    return int(identifier.rsplit("_", 1)[1])


def scope_cap(v: CaseView, scope_id: str) -> float:
    scope = next(s for s in v.scopes if s.scope_id == scope_id)
    return math.inf if scope.max_spend_usd is None else scope.max_spend_usd


def latest_limit(v: CaseView, ad_id: str, scope_id: str) -> AdLimit | None:
    rows = [l for l in v.ad_limits if l.ad_id == ad_id and l.scope_id == scope_id]
    return max(rows, key=lambda l: (l.effective_on, l.reported_on, _num(l.limit_id))) if rows else None


def ad_cap(v: CaseView, ad_id: str, scope_id: str) -> float:
    lim = latest_limit(v, ad_id, scope_id)
    return math.inf if lim is None else (lim.max_spend_usd or 0.0)


def exclusion_reason(m: PairMetrics, scope_room: float, cap: float) -> str | None:
    if m.outcome_status != "confirmed":
        return f"outcome {m.outcome_status} at the cutoff"
    if m.secondary_status != "confirmed":
        return f"secondary result {m.secondary_status} at the cutoff"
    if m.meets_limit is not True:
        return "secondary result misses the limit"
    if scope_room <= 0:
        return "no room under the scope cap"
    if cap <= 0:
        return "ad limit is $0"
    return None


@dataclass(frozen=True)
class Terms:
    """Text-stated terms in force at the cutoff (A-17): the latest dated shared cap, and contribution per ad."""
    shared_cap: tuple[frozenset[str], Decimal] | None
    contribution: dict[str, Decimal]
    contribution_source: dict[str, str]


def effective_terms(d: Directives, as_of: date) -> Terms:
    amounts = [(when, usd) for when, usd in d.shared_cap_amounts if when <= as_of]
    shared = (d.shared_cap_ads, max(amounts)[1]) if d.shared_cap_ads and amounts else None
    contribution, source = {}, {}
    for ad, usd, when, src in d.contribution_terms:
        if when is None or when <= as_of:
            contribution[ad], source[ad] = usd, src
    return Terms(shared, contribution, source)


# ---------- creative gate (CONTRACT §8, G-1/G-2) ----------

@dataclass(frozen=True)
class GateScore:
    ad_id: str
    score: int
    positive_matches: int
    matched: tuple[str, ...]
    unmatched: tuple[str, ...]


@lru_cache(maxsize=1)
def synonyms() -> dict[str, tuple[str, ...]]:
    raw = json.loads(SYNONYMS_FILE.read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in raw.items() if not k.startswith("_")}


def gate_elements(phrase: str) -> list[tuple[str, bool]]:
    """(element, negated). Capitalized runs (+ trailing number) and hyphenated compounds are one element;
    'A or B' is one element; modality words are dropped."""
    out: list[tuple[str, bool]] = []
    for clause in phrase.split(","):
        words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", clause)
        negate, i = False, 0
        while i < len(words):
            w = words[i]
            if w[0].isupper():
                j = i + 1
                while j < len(words) and (words[j][0].isupper() or words[j].isdigit()):
                    j += 1
                out.append(("-".join(x.lower() for x in words[i:j]), negate))
                negate, i = False, j
                continue
            lw = w.lower()
            if lw in ("no", "without"):
                negate = True
            elif lw == "or" and out and i + 1 < len(words):
                prev, neg = out.pop()
                out.append((f"{prev}|{words[i + 1].lower()}", neg))
                i += 1
            elif lw not in GATE_STOP and lw not in GATE_MODALITY:
                out.append((lw, negate))
                negate = False
            i += 1
    return out


def _tokens(text: str) -> set[str]:
    return {t.rstrip("s") for t in re.split(r"[^a-z0-9]+", text.lower()) if t}


def element_source(element: str, ad: Ad, tags: dict[str, str] | None = None) -> str | None:
    if element in MEDIA_TYPE:
        return "media type" if any(p.endswith(MEDIA_TYPE[element]) for p in ad.media_paths) else None
    sources = {"copy": ad.ad_copy or "", "cta": ad.cta or "", "file name": " ".join(Path(p).stem for p in ad.media_paths)}
    sources.update(tags or {})
    for alt in element.split("|"):
        for wording in (alt, *synonyms().get(alt, ())):
            parts = {t.rstrip("s") for t in re.split(r"[-\s]+", wording) if t}
            for name, text in sources.items():
                if parts and parts <= _tokens(text):
                    return name
    return None


def gate_score(ad: Ad, elements: list[tuple[str, bool]], tags: dict[str, str] | None = None) -> GateScore:
    matched, unmatched, positive = [], [], 0
    for el, neg in elements:
        src = element_source(el, ad, tags)
        hit = (src is None) if neg else (src is not None)
        positive += (not neg) and src is not None
        label = f"no {el}" if neg else el
        if hit:
            matched.append(f"{label} ({src or 'absent'})")
        else:
            unmatched.append(label)
    return GateScore(ad.ad_id, len(matched) if positive else 0, positive, tuple(matched), tuple(unmatched))


LANGUAGE_CODES = {"telugu": "te", "marathi": "mr/hi", "hindi": "mr/hi", "korean": "ko", "japanese": "ja", "spanish": "es", "english": "en"}
PHRASE_GENERIC = GATE_MODALITY | GATE_STOP | {"footage", "caption", "artwork", "section", "visible", "view", "shot",
                                             "image", "sequence", "display", "presentation", "its", "it", "be", "is"}


def content_words(phrase: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", phrase.lower())} - {w.rstrip("s") for w in PHRASE_GENERIC}


def overlap(phrase: str, ad: Ad, tags: dict[str, str] | None, file_name: bool) -> tuple[int, str | None]:
    """Most content words of `phrase` found in one source the viewer sees (plus the file name when allowed)."""
    if phrase in MEDIA_TYPE:
        return (1, "media type") if any(p.endswith(MEDIA_TYPE[phrase]) for p in ad.media_paths) else (0, None)
    words = content_words(phrase)
    if not words:
        return 0, None
    from campaign_agent.comparisons import copy_language
    named = {LANGUAGE_CODES[w] for w in words if w in LANGUAGE_CODES}
    if named:
        return (len(words), "copy language") if copy_language(ad.ad_copy) in named else (0, None)
    sources = {"copy": ad.ad_copy or "", "cta": ad.cta or ""}
    if file_name:
        sources["file name"] = " ".join(Path(p).stem for p in ad.media_paths)
    sources.update(tags or {})
    best = max(sources, key=lambda k: len(words & _tokens(sources[k])))
    hit = len(words & _tokens(sources[best]))
    return (hit, best) if hit else (0, None)


def names_language(phrase: str) -> bool:
    return any(w in LANGUAGE_CODES for w in content_words(phrase))


def compare_elements(required: list[str], excluded: list[str], ads: list[Ad], tags: dict[str, dict[str, str]],
                     file_name: bool) -> dict[str, tuple[list[str], list[str], list[str]]]:
    """Comparative match among competing candidates: a required element counts for the candidates showing the most of
    its words (at least one); an excluded element counts against a candidate that shows all its words, or strictly
    more of them than every other candidate. Returns ad -> (matched, missing, excluded present)."""
    out = {ad.ad_id: ([], [], []) for ad in ads}
    for el in required:
        scores = {ad.ad_id: overlap(el, ad, tags.get(ad.ad_id), file_name) for ad in ads}
        if names_language(el):
            # a named language is met only by copy written in it; another candidate matching other words does not count
            for a, (n, src) in scores.items():
                (out[a][0].append(f"{el} ({src})") if n else out[a][1].append(el))
            continue
        top = max((n for n, _ in scores.values()), default=0)
        for a, (n, src) in scores.items():
            (out[a][0].append(f"{el} ({src})") if top and n == top else out[a][1].append(el))
    for el in excluded:
        scores = {ad.ad_id: overlap(el, ad, tags.get(ad.ad_id), file_name) for ad in ads}
        full = len(content_words(el))
        for a, (n, src) in scores.items():
            others = [m for b, (m, _) in scores.items() if b != a]
            if n and (n == full or all(n > m for m in others)):
                out[a][2].append(f"{el} ({src})")
    return out
