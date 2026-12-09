"""Shared, read-only access to the persisted experiment plan and its hash."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

from . import run_modes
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


def seed_plan_with_linked_method(
    seed_plan: dict[str, object], data_folder: str | Path | None, raw: Mapping[str, object]
) -> dict[str, object]:
    """Recover a missing method from the immutable, verified experiment plan."""
    link = raw.get("experiment")
    if seed_plan.get("run_mode") is not None or data_folder is None or not isinstance(link, dict):
        return seed_plan

    experiment_id = link.get("experiment_id")
    if not isinstance(experiment_id, str) or not EXPERIMENT_ID_PATTERN.fullmatch(experiment_id):
        return seed_plan
    record = plan_record(data_folder, experiment_id)
    if record is None or not plan_intact(record, raw):
        return seed_plan
    plan = record.get("plan")
    if not isinstance(plan, dict):
        return seed_plan
    mode = run_modes.infer_run_mode(
        run_mode=plan.get("run_mode"), purpose=plan.get("purpose"), stop_rule=plan.get("stop_rule")
    )
    if mode is None:
        return seed_plan
    return {**seed_plan, "run_mode": mode, "stop_rule": plan.get("stop_rule")}
