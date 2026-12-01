"""Tests for #1945, #1951, #1953, #1954, #1968 PLAY UX wave 2."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ux_benchmark_1968  # noqa: E402


def _run_node(script: str) -> dict[str, object]:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout.strip())


def test_1945_trigger_auto_order_and_structured_log() -> None:
    """#1945: trigger auto-order sorts first/last rules and structured log classifies events."""
    out = _run_node(
        f"""
        const B = require({json.dumps(str(STATIC / "board_ux.js"))});
        const mgr = B.createTriggerAutoOrder();
        mgr.setRule("Chulane", "first");
        mgr.setRule("Rhystic Study", "last");
        const ordered = mgr.sortTriggers([
          {{ name: "Rhystic Study" }},
          {{ name: "Soul Warden" }},
          {{ name: "Chulane" }},
        ]).map((t) => t.name);
        const ev = B.classifyStructuredLogEvent({{ turn: 3, seat: 1, text: "Cast Sol Ring" }});
        console.log(JSON.stringify({{ ordered, ev }}));
        """
    )
    assert out["ordered"] == ["Chulane", "Soul Warden", "Rhystic Study"]
    assert out["ev"]["kind"] == "cast"
    assert out["ev"]["turn"] == 3


def test_1951_1953_1954_recap_director_chair_potg_and_timbre() -> None:
    """#1951, #1953, #1954: fight recap, director chair, 500-frame ring buffer, color timbre."""
    out = _run_node(
        f"""
        const B = require({json.dumps(str(STATIC / "board_ux.js"))});
        const A = require({json.dumps(str(STATIC / "audio_ux.js"))});
        function h(tag, attrs, ...children) {{
          return {{ tag, attrs: attrs || {{}}, children: children.flat(Infinity).filter((c) => c !== null && c !== undefined) }};
        }}
        const recap = B.detectConflictRecap([{{ kind: "combat", damage: 18 }}]);
        const recapNode = B.renderConflictRecap(h, recap);
        const chair = B.directorChairState({{
          players: [
            {{ seat: 0, lost: true, loss_reason: "commander_damage" }},
            {{ seat: 1, lost: false }},
            {{ seat: 2, lost: false }},
          ],
        }}, 0, 2);
        const chairNode = B.renderDirectorChairPanel(h, chair, {{}});
        const frames = [
          {{ turn: 1, players: [{{ seat: 0, life: 40 }}, {{ seat: 1, life: 40 }}] }},
          {{ turn: 5, players: [{{ seat: 0, life: 40 }}, {{ seat: 1, life: 0, lost: true }}] }},
        ];
        const potg = B.selectPlayOfTheGameKeyframes(frames, 500);
        const timbre = A.colorIdentityTimbre(["G", "W", "U"]);
        console.log(JSON.stringify({{
          recapTrigger: recap.trigger,
          recapTag: recapNode.tag,
          chairPlacement: chair.placement,
          chairAuto: chair.autoContinueAi,
          chairTag: chairNode.tag,
          potgLen: potg.length,
          potgTopTurn: potg[0].turn,
          timbreId: timbre.identity,
        }}));
        """
    )
    assert out["recapTrigger"] == "combat"
    assert out["recapTag"] == "div"
    assert out["chairPlacement"] == 3
    assert out["chairAuto"] is True
    assert out["chairTag"] == "div"
    assert out["potgLen"] == 1
    assert out["potgTopTurn"] == 5
    assert out["timbreId"] == "GUW"


def test_1968_ux_benchmark_and_calibration() -> None:
    """#1968: latency measurement, viewport hitbox check, and pacing calibration pass."""
    lat = ux_benchmark_1968.measure_frame_projection_latency_ms([{"turn": 1}, {"turn": 2}])
    box_ok = ux_benchmark_1968.verify_hover_hitbox_bounds(
        [{"x": 10, "y": 10, "w": 200, "h": 280}], 1280, 800
    )
    pacing = ux_benchmark_1968.calibrate_pacing_targets(2.0)
    assert lat["frames"] == 2
    assert box_ok["passed"] is True
    assert pacing["speed"] == 2.0
    assert pacing["draw_ms"] == 110.0
