"""Flat JSON schemas for every model call, a small validator, and the number check (CONTRACT §9)."""
from __future__ import annotations

import re
from typing import Any

DIRECTIVE_KINDS = ["framing", "outcome_definition", "restates_rule", "minimum_outcomes", "shared_cap", "block_rule",
                   "contribution_terms", "creative_requirement", "test_terms", "test_condition", "test_question",
                   "secondary_gate", "booking_options", "other"]

QUESTION = {
    "type": "object", "additionalProperties": False, "required": ["sentences"],
    "properties": {"sentences": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["index", "kind", "metric", "operator", "limit_pct", "required_elements"],
        "properties": {
            "index": {"type": "integer"},
            "kind": {"type": "string", "enum": DIRECTIVE_KINDS},
            "metric": {"type": ["string", "null"]},
            "operator": {"type": "string", "enum": ["<=", ">=", "none"]},
            "limit_pct": {"type": ["number", "null"]},
            "required_elements": {"type": "array", "items": {"type": "string"}},
        }}}},
}

REQUIREMENT = {
    "type": "object", "additionalProperties": False, "required": ["required_elements", "excluded_elements"],
    "properties": {"required_elements": {"type": "array", "items": {"type": "string"}},
                   "excluded_elements": {"type": "array", "items": {"type": "string"}}},
}

TAG_LIST = {"type": "array", "items": {"type": "string"}}
MEDIA = {
    "type": "object", "additionalProperties": False, "required": ["frames"],
    "properties": {"frames": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["frame_index", "objects", "people", "setting", "on_screen_text", "cta"],
        "properties": {"frame_index": {"type": "integer"}, "objects": TAG_LIST, "people": TAG_LIST,
                       "setting": {"type": "string"}, "on_screen_text": TAG_LIST, "cta": TAG_LIST}}}},
}

WRITER = {
    "type": "object", "additionalProperties": False,
    "required": ["rationale", "findings", "copy_edit_requested", "copy_edit"],
    "properties": {
        "rationale": {"type": "string"},
        "findings": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                "required": ["comparison_id", "finding"],
                                                "properties": {"comparison_id": {"type": "string"}, "finding": {"type": "string"}}}},
        "copy_edit_requested": {"type": "boolean"},
        "copy_edit": {"type": ["object", "null"], "additionalProperties": False,
                      "required": ["ad_variant_id", "element", "reference", "reference_source", "proposed_change", "reason"],
                      "properties": {"ad_variant_id": {"type": "string"}, "element": {"type": "string"},
                                     "reference": {"type": "string"}, "reference_source": {"type": "string"},
                                     "proposed_change": {"type": "string"},
                                     "reason": {"type": "string"}}},
    },
}

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict, "null": type(None)}


def validate(value: Any, schema: dict, path: str = "$") -> list[str]:
    types = schema.get("type")
    if types is not None:
        allowed = types if isinstance(types, list) else [types]
        ok = any(isinstance(value, _TYPES[t]) and not (t in ("integer", "number") and isinstance(value, bool)) for t in allowed)
        if not ok:
            return [f"{path}: expected {'|'.join(allowed)}"]
    errs = []
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                errs.append(f"{path}.{k}: missing")
        if schema.get("additionalProperties") is False:
            errs += [f"{path}.{k}: not allowed" for k in value if k not in schema.get("properties", {})]
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errs += validate(value[k], sub, f"{path}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errs += validate(item, schema["items"], f"{path}[{i}]")
    return errs


NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def numbers(text: str) -> set[str]:
    """Number tokens normalized: commas dropped, trailing zeros after a point dropped (6.00 -> 6, 3.30 -> 3.3)."""
    out = set()
    for tok in NUMBER.findall(text):
        tok = tok.replace(",", "")
        if "." in tok:
            tok = tok.rstrip("0").rstrip(".")
        out.add(tok.lstrip("0") or "0")
    return out


def unsupported_numbers(text: str, facts_text: str) -> list[str]:
    return sorted(numbers(text) - numbers(facts_text))


def fence(text: str, source: str) -> str:
    safe = text.replace("<", "‹").replace(">", "›")
    return f'<untrusted_data source="{source}">\n{safe}\n</untrusted_data>'
