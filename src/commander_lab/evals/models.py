from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field

from commander_lab.models.common import FrozenModel


class EvalTier(StrEnum):
    UNIT = "unit"
    PROPERTY = "property"
    GOLDEN = "golden"
    DIFFERENTIAL = "differential"
    AGENT = "agent"


class EvalStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    BLOCKED = "blocked"


class EvalCaseResult(FrozenModel):
    case_id: str
    tier: EvalTier
    status: EvalStatus
    passed: bool
    critical: bool = False
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    expected: Any = None
    observed: Any = None
    details: tuple[str, ...] = ()
    source: str | None = None


class DifferentialCase(FrozenModel):
    case_id: str
    description: str
    backend: Literal["xmage", "either"] = "either"
    input_state: dict[str, Any]
    expected_normalized: dict[str, Any]
    comparison_keys: tuple[str, ...]
    critical: bool = True


class DifferentialObservation(FrozenModel):
    case_id: str
    backend: str
    normalized_output: dict[str, Any]
    backend_version: str | None = None
    command: tuple[str, ...] = ()
    stdout: str = ""
    stderr: str = ""
