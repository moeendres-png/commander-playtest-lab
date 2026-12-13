#!/usr/bin/env python3
"""Shared primitives for the V2 rating toolchain (stdlib only, path-independent).

Design rules (from the V1 audit):
- No silent type coercion: JSON ``"50"``, ``50.0`` and ``true`` are never ints.
- Validation collects *all* issues with stable IDs instead of raising on the
  first one; schema, reference, semantic, provenance and gate layers are kept
  strictly separate.
- Canonical JSON (sorted keys, no NaN) is the only hashing basis.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field as dc_field

TOOLCHAIN_VERSION = "bewertungsmodell-v2-tech/1.0.0"
HEX64 = re.compile(r"^[a-f0-9]{64}$")
UUID = re.compile(r"^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$")
# Mana-cost grammar for typed ``cost`` answers, e.g. {2}{R}{R}, {X}{G/U}, {T}.
COST = re.compile(r"^(\{[0-9]{1,3}\}|\{[WUBRGCXSTQE]\}|\{[WUBRG]/[WUBRGP]\}|\{2/[WUBRG]\})+$")


@dataclass
class Issue:
    code: str
    layer: str  # SCHEMA | REFERENCE | SEMANTIC | PROVENANCE | GATE | MANIFEST | RECEIPT
    ident: str  # row / task / session / file id the issue belongs to
    field: str
    message: str

    def as_dict(self):
        return {"code": self.code, "layer": self.layer, "id": self.ident,
                "field": self.field, "message": self.message}


@dataclass
class Issues:
    items: list = dc_field(default_factory=list)

    def add(self, code, layer, ident, field, message):
        self.items.append(Issue(code, layer, str(ident), str(field), str(message)))

    def __bool__(self):
        return bool(self.items)

    def __len__(self):
        return len(self.items)

    def codes(self):
        return [i.code for i in self.items]

    def by_layer(self, layer):
        return [i for i in self.items if i.layer == layer]

    def as_list(self):
        return [i.as_dict() for i in self.items]


class StrictJSONError(ValueError):
    pass


def parse_json_strict(text, ident="<json>"):
    """Parse JSON rejecting duplicate keys and non-finite constants."""
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise StrictJSONError(f"{ident}: duplicate JSON key {k!r}")
            out[k] = v
        return out

    def reject(const):
        raise StrictJSONError(f"{ident}: non-finite JSON constant {const}")

    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=reject)
    except StrictJSONError:
        raise
    except (ValueError, TypeError) as exc:
        raise StrictJSONError(f"{ident}: invalid JSON: {exc}") from exc


def parse_jsonl_strict(text, ident="<jsonl>"):
    rows, issues = [], Issues()
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            issues.add("BLANK_LINE", "SCHEMA", ident, f"line:{lineno}",
                       "blank line in JSONL input")
            continue
        try:
            rows.append(parse_json_strict(line, f"{ident}:{lineno}"))
        except StrictJSONError as exc:
            issues.add("INVALID_JSON", "SCHEMA", ident, f"line:{lineno}", str(exc))
    return rows, issues


def canonical_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_obj(obj) -> str:
    return sha256_bytes(canonical_bytes(obj))


# --- strict type predicates (bool is not int, float is not int) -------------
def is_int(v):
    return type(v) is int


def is_bool(v):
    return type(v) is bool


def is_str(v):
    return type(v) is str


def is_text(v, maxlen=2000):
    return type(v) is str and 0 < len(v.strip()) <= maxlen


def is_grid(v, lo=0, hi=100, step=5):
    return type(v) is int and lo <= v <= hi and v % step == 0


def check_exact_keys(obj, required, issues, ident, field=""):
    """obj must be a dict with exactly `required` keys. Returns True if dict."""
    if not isinstance(obj, dict):
        issues.add("NOT_OBJECT", "SCHEMA", ident, field or "<root>",
                   f"expected object, got {type(obj).__name__}")
        return False
    for k in sorted(set(required) - set(obj)):
        issues.add("MISSING_FIELD", "SCHEMA", ident, f"{field}.{k}" if field else k,
                   "required field missing")
    for k in sorted(set(obj) - set(required)):
        issues.add("EXTRA_FIELD", "SCHEMA", ident, f"{field}.{k}" if field else k,
                   "field not in schema allowlist")
    return True


def check_typed_value(value, spec, issues, ident, field):
    """Validate one typed answer-vector value against its frozen spec.

    spec: {"type": "bool"|"int"|"cost"|"enum"|"condition_codes",
           "values": [...] (enum / condition_codes), "min"/"max" (int)}
    No coercion ever: a string "4" is not an int, 1 is not a bool.
    """
    t = spec.get("type") if isinstance(spec, dict) else None
    if t == "bool":
        if not is_bool(value):
            issues.add("TYPE_MISMATCH", "SCHEMA", ident, field,
                       f"expected bool, got {type(value).__name__} {value!r}")
            return False
        return True
    if t == "int":
        if not is_int(value):
            issues.add("TYPE_MISMATCH", "SCHEMA", ident, field,
                       f"expected int, got {type(value).__name__} {value!r}")
            return False
        lo, hi = spec.get("min"), spec.get("max")
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            issues.add("VALUE_RANGE", "SCHEMA", ident, field,
                       f"int {value} outside [{lo},{hi}]")
            return False
        return True
    if t == "cost":
        if not is_str(value) or not COST.fullmatch(value):
            issues.add("TYPE_MISMATCH", "SCHEMA", ident, field,
                       f"expected mana-cost string like '{{2}}{{R}}', got {value!r}")
            return False
        return True
    if t == "enum":
        values = spec.get("values") or []
        if not is_str(value) or value not in values:
            issues.add("ENUM_VALUE", "SCHEMA", ident, field,
                       f"expected one of {values}, got {value!r}")
            return False
        return True
    if t == "condition_codes":
        values = spec.get("values") or []
        if not isinstance(value, list) or any(not is_str(v) for v in value):
            issues.add("TYPE_MISMATCH", "SCHEMA", ident, field,
                       f"expected list of condition-code strings, got {value!r}")
            return False
        bad = [v for v in value if v not in values]
        if bad:
            issues.add("ENUM_VALUE", "SCHEMA", ident, field,
                       f"unknown condition codes {bad}, allowed {values}")
            return False
        if len(set(value)) != len(value):
            issues.add("DUPLICATE_VALUE", "SCHEMA", ident, field,
                       "duplicate condition codes")
            return False
        return True
    issues.add("BAD_SPEC", "SCHEMA", ident, field, f"unknown answer type {t!r}")
    return False


def check_answer_vector(answer, spec_map, issues, ident, field="answer"):
    """answer must be an object with exactly the spec fields, each typed."""
    if not isinstance(spec_map, dict) or not spec_map:
        issues.add("BAD_SPEC", "SCHEMA", ident, field, "answer_spec missing/empty")
        return False
    if not check_exact_keys(answer, set(spec_map), issues, ident, field):
        return False
    ok = True
    for name in sorted(spec_map):
        if name in answer:
            ok = check_typed_value(answer[name], spec_map[name], issues,
                                   ident, f"{field}.{name}") and ok
    return ok


def vectors_equal(answer, expected):
    """Exact typed equality; condition-code lists compare as sets."""
    if not isinstance(answer, dict) or not isinstance(expected, dict):
        return False
    if set(answer) != set(expected):
        return False
    for k, exp in expected.items():
        got = answer[k]
        if isinstance(exp, list):
            if not isinstance(got, list) or sorted(got) != sorted(exp):
                return False
        elif type(got) is not type(exp) or got != exp:
            return False
    return True
