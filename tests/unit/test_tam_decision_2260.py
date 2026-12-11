"""Run the focused TAM decision and local review contracts; no owner data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("suite", ("tam_decision", "tam_provisional", "tam_payability"))
def test_tam_decision_node_contract(suite: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: Node is not installed")
    run = subprocess.run(
        [node, "--test", f"tests/js/{suite}.test.mjs"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
