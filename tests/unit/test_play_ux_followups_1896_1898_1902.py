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


def test_seat_plate_life_tiers_and_commander_damage_tooltip() -> None:
    seat_plate_path = json.dumps(str(STATIC / "seat_plate.js"))
    out = _run_node(f"""
globalThis.StudioUI = {{ esc: (s) => String(s ?? ""), num: (n) => String(n ?? 0) }};
const SP = require({seat_plate_path});
console.log(JSON.stringify({{
  warnThreshold: SP.LIFE_WARN_THRESHOLD,
  critThreshold: SP.LIFE_CRITICAL_THRESHOLD,
  normal: SP.lifeTier(11),
  warn: SP.lifeTier(10),
  crit: SP.lifeTier(5),
  tip16: SP.commanderDamageTooltip({{ fromName: "Chulane", total: 16 }}),
  tip21: SP.commanderDamageTooltip({{ fromName: "Chulane", total: 21 }}),
}}));
""")
    assert out["warnThreshold"] == 10
    assert out["critThreshold"] == 5
    assert out["normal"] == "normal"
    assert out["warn"] == "warn"
    assert out["crit"] == "critical"
    assert "5 more to 21" in str(out["tip16"])
    assert "rule 903.10a threshold reached" in str(out["tip21"])


def test_hand_ux_playability_cue_and_commander_cost_breakdown() -> None:
    hand_ux_path = json.dumps(str(STATIC / "hand_ux.js"))
    out = _run_node(f"""
const H = require({hand_ux_path});
console.log(JSON.stringify({{
  playable: H.playabilityCue({{ playableNow: true }}),
  blocked: H.playabilityCue({{ playableNow: false }}),
  tax2: H.commanderCostBreakdown("2GWU", 2),
  taxUnknown: H.commanderCostBreakdown("2GWU", null),
}}));
""")
    assert out["playable"] == {"glow": "ivory", "clickable": True, "label": "Playable"}
    assert out["blocked"] == {"glow": "none", "clickable": False, "label": "Unavailable"}
    assert out["tax2"] == {
        "baseManaCost": "2GWU",
        "taxKnown": True,
        "taxMana": 4,
        "tooltip": "Base 2GWU + Tax +4",
    }
    assert out["taxUnknown"]["taxKnown"] is False
    assert "unknown" in str(out["taxUnknown"]["tooltip"])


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
