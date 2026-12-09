"""Shared, read-only access to the persisted experiment plan and its hash."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

from .games import games_folder
from .table_spec import sha256_of

#: An experiment id as ``experiments`` writes it; a legacy row's id is its series id.
EXPERIMENT_ID_PATTERN = re.compile(r"^exp-[A-Za-z0-9_-]{1,90}$")
MAX_PLAN_FILE_BYTES = 2_000_000


def experiments_folder(data_folder: str | Path) -> Path:
    return games_folder(Path(data_folder).resolve()) / "experiments"


def plan_sha(plan: Mapping[str, object], resolved: Mapping[str, object]) -> str:
    return sha256_of({"plan": plan, "resolved": resolved})


def plan_record(data_folder: str | Path, experiment_id: str) -> dict[str, object] | None:
    path = experiments_folder(data_folder) / experiment_id / "plan.json"
    try:
        if not path.is_file() or path.stat().st_size > MAX_PLAN_FILE_BYTES:
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return raw if isinstance(raw, dict) else None


def plan_intact(record: Mapping[str, object] | None, series_raw: Mapping[str, object]) -> bool:
    """The result belongs to this plan: the plan file's own SHA is right and the series names
    it (M2). A result whose plan does not match never counts."""
    if record is None:
        return False
    plan, resolved = record.get("plan"), record.get("resolved")
    if not isinstance(plan, dict) or not isinstance(resolved, dict):
        return False
    sha = record.get("plan_sha")
    if sha != plan_sha(plan, resolved):
        return False
    experiment = series_raw.get("experiment")
    return isinstance(experiment, dict) and experiment.get("plan_sha") == sha
