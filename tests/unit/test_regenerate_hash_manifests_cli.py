"""``scripts/regenerate_hash_manifests.py`` takes no options: ``--help`` explains and writes nothing."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "regenerate_hash_manifests.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )


def test_help_prints_the_explanation_and_regenerates_nothing() -> None:
    proc = _run("--help")
    assert proc.returncode == 0
    assert "wrote " not in proc.stdout
    assert "Regenerate the qualification hash manifests" in proc.stdout


def test_an_unknown_argument_is_refused_without_regenerating() -> None:
    proc = _run("--surprise")
    assert proc.returncode == 2
    assert "wrote " not in proc.stdout
