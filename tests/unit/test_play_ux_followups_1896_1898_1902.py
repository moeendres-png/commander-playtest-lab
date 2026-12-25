"""Unit tests for #1896, #1898, #1902 PLAY UX follow-ups."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict[str, object]:
    proc = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )
    return json.loads(proc.stdout)


def test_drag_target_ux_arrow_languages_and_attacker_bundling() -> None:
    drag_path = json.dumps(str(STATIC / "drag_target_ux.js"))
    out = _run_node(f"""
const D = require({drag_path});
const bundled = D.bundleAttackerArrows([
  {{ sourceName: "Soldier", targetKey: "seat-1" }},
  {{ sourceName: "Soldier", targetKey: "seat-1" }},
  {{ sourceName: "Soldier", targetKey: "seat-1" }},
  {{ sourceName: "Chulane", targetKey: "seat-2" }},
]);
console.log(JSON.stringify({{ langs: D.ARROW_LANGUAGES, bundled }}));
""")
    assert out["langs"] == {
        "attack": {"token": "oxblood", "dash": "solid", "shape": "chevron"},
        "stack_target": {"token": "ink", "dash": "dashed", "shape": "dot"},
        "live_target": {"token": "amber", "dash": "dotted", "shape": "ring"},
    }
    bundled = out["bundled"]
    assert len(bundled) == 2
    assert bundled[0]["bundleCount"] == 3
    assert bundled[0]["badgeText"] == "x3"
    assert bundled[1]["bundleCount"] == 1
    assert bundled[1]["badgeText"] is None
