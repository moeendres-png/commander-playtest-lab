"""Every node:test suite in tests/js runs here, one case per file.

A new ``tests/js/*.test.mjs`` is picked up without a wrapper of its own. Without Node the case is
NOT_RUN (skipped) on a developer machine and FAILS in CI, where a silent skip would read as green.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUITES = sorted((ROOT / "tests" / "js").glob("*.test.mjs"))


def test_the_suites_are_found() -> None:
    # An empty parameter list is skipped by pytest, not failed. 14 suites are left
    # since the deck builder moved to owner-build-studio (#2674).
    assert len(SUITES) >= 14


@pytest.mark.parametrize("suite", SUITES, ids=lambda path: path.name)
def test_js_suite(suite: Path) -> None:
    node = shutil.which("node")
    if node is None:
        reason = f"node is not installed, tests/js/{suite.name} did not run"
        if os.environ.get("CI"):
            pytest.fail(reason)
        pytest.skip(f"NOT_RUN: {reason}")
    # TAP reporter regardless of TTY (the default reporter differs between a terminal and CI)
    result = subprocess.run(
        [node, "--test", "--test-reporter=tap", str(suite)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-6000:] + result.stderr[-3000:]
    assert "# fail 0\n" in result.stdout and "# pass 0\n" not in result.stdout, result.stdout[
        -6000:
    ]
