"""Run the focused native TAM decision-state contract; no paid services or owner data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_tam_decision_node_contract() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: Node is not installed")
    run = subprocess.run(
        [node, "--test", "tests/js/tam_decision.test.mjs"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
