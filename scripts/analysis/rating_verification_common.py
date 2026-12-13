"""Shared strict-JSON helpers for private rating verification tools."""

from __future__ import annotations

import json
import math


class VerificationError(ValueError):
    """Stable audit classification without echoing rating data."""

    def __init__(self, code: str, where: str) -> None:
        super().__init__(f"{code}: {where}")
        self.code = code


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate key")
    return result


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("nonfinite number")
    return value


def _object(raw: bytes, where: str) -> dict[str, object]:
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_constant=_finite,
            parse_float=_finite,
        )
    except (ValueError, RecursionError):
        raise VerificationError("schema", where) from None
    if not isinstance(value, dict):
        raise VerificationError("schema", where)
    return value
