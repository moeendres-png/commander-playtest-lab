"""Issue #1917: PLAY accessibility as an automatically tested requirement.

Runs tests/js/accessibility.test.mjs (node:test): contrast floors for the PLAY colour
tokens in both themes, a scan of every pure var() colour/background rule pair in
partie.css, the prefers-reduced-motion blocks, colour-never-the-only-signal cues,
screenreader names for icon buttons and the keyboard-parity anchors. No node: skipped,
which is NOT_RUN, not a pass. A runtime axe pass is not part of this file: the repo
carries no DOM implementation and no axe-core (see the header of the .mjs file).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


def test_accessibility_node_test_file_runs() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed, tests/js/accessibility.test.mjs did not run")
    repo = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            node,
            "--test",
            "--test-reporter=tap",
            str(repo / "tests" / "js" / "accessibility.test.mjs"),
        ],
        capture_output=True,
        text=True,
        cwd=repo,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    # TAP reporter regardless of TTY (the default reporter differs between a terminal and CI)
    assert "# fail 0" in result.stdout and "# pass 0" not in result.stdout
