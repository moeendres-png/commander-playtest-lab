"""What the replay-twin campaign writes into its report (scripts/run_replay_twin_campaign.py)."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location(
        "run_replay_twin_campaign", ROOT / "scripts/run_replay_twin_campaign.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_missing_bridge_build_is_reported_without_its_directory(tmp_path: Path) -> None:
    args = argparse.Namespace(player_count=4, seed=1, xmage_workspace=tmp_path, xmage_mage_jar=None)
    document = _module().run_xmage(args, tmp_path)
    assert document["verdict"] == "UNKNOWN"
    assert document["missing_capability"]["evidence_channel"] == "cp-wsr22.txt"
    assert str(tmp_path) not in json.dumps(document)
