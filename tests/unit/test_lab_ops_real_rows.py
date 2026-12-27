"""``real_rows.py midgame`` records the configured engine pin, not a copy of it."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from commander_lab.qualification.current_boundary import bridge_launcher, midgame_rows

SCRIPT = Path(__file__).resolve().parents[2] / ".claude/skills/lab-ops/scripts/real_rows.py"


def test_the_recorded_commit_follows_the_configured_pin(monkeypatch: pytest.MonkeyPatch) -> None:
    spec = importlib.util.spec_from_file_location("lab_ops_real_rows", SCRIPT)
    assert spec and spec.loader
    real_rows = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "path", list(sys.path))  # the script prepends ./src
    spec.loader.exec_module(real_rows)
    seen: dict[str, Any] = {}

    def persist(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return {"rows_verified": 0, "rows_declared": 0, "rows": {}}

    monkeypatch.setattr(real_rows, "_records", dict)
    monkeypatch.setattr(midgame_rows, "execute_and_persist", persist)
    monkeypatch.setattr(bridge_launcher, "canonical_xmage_engine_pin", lambda: "b" * 40)
    monkeypatch.setattr(sys, "argv", ["real_rows.py", "midgame"])
    real_rows.main()
    assert seen["candidate_commit"] == "b" * 40
