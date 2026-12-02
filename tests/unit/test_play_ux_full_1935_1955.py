"""Tests for #1935, #1936, #1939, #1940, #1955 full-form PLAY UI helpers."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"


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


def test_1935_exact_state_key_splits_on_bridge_fields() -> None:
    """#1935: exactStateKey merges identical copies and splits on sickness/phased/token/attachments."""
    out = _run_node(
        f"""
        const P = require({json.dumps(str(STATIC / "permanent_state.js"))});
        const base = {{
          name: "Soldier", tapped: false, power: 1, toughness: 1, damage: 0,
          counters: {{}}, face_down: false, owner_seat: 0, controller_seat: 0,
          summoning_sick: false, is_token: true, phased_out: false, attachments: [],
        }};
        const twin = {{ ...base }};
        const sick = {{ ...base, summoning_sick: true }};
        const phased = {{ ...base, phased_out: true }};
        const attached = {{ ...base, attachments: [{{ object_id: "a1", name: "Rancor" }}] }};
        console.log(JSON.stringify({{
          same: P.exactStateKey(base) === P.exactStateKey(twin),
          diffSick: P.exactStateKey(base) !== P.exactStateKey(sick),
          diffPhased: P.exactStateKey(base) !== P.exactStateKey(phased),
          diffAttached: P.exactStateKey(base) !== P.exactStateKey(attached),
        }}));
        """
    )
    assert out["same"] is True
    assert out["diffSick"] is True
    assert out["diffPhased"] is True
    assert out["diffAttached"] is True


def test_1936_extract_zone_castables_from_source_zone() -> None:
    """#1936: extractZoneCastables groups EXILE, GRAVEYARD, and COMMAND options."""
    out = _run_node(
        f"""
        const P = require({json.dumps(str(STATIC / "permanent_state.js"))});
        const grouped = P.extractZoneCastables([
          {{ label: "Cast Chulane", source_zone: "COMMAND", action_id: "c1" }},
          {{ label: "Cast Snapcaster", source_zone: "GRAVEYARD", action_id: "g1" }},
          {{ label: "Cast Impulse", source_zone: "EXILE", action_id: "e1" }},
          {{ label: "Cast Hand Spell", source_zone: "HAND", action_id: "h1" }},
        ], 2);
        console.log(JSON.stringify(grouped));
        """
    )
    assert len(out["COMMAND"]) == 1
    assert out["COMMAND"][0]["taxLabel"] == "+2 tax"
    assert len(out["GRAVEYARD"]) == 1
    assert len(out["EXILE"]) == 1


def test_1939_attachment_tuck_foreign_control_and_overflow() -> None:
    """#1939: StudioAttachUX flags foreign control by owner_seat/controller_seat and +N fan."""
    out = _run_node(
        f"""
        const A = require({json.dumps(str(STATIC / "attach_ux.js"))});
        const model = A.attachmentTuckModel(
          {{ x: 100, y: 100, width: 120, height: 168 }},
          [
            {{ object_id: "1", name: "Rancor", owner_seat: 0, controller_seat: 0 }},
            {{ object_id: "2", name: "Pacifism", owner_seat: 0, controller_seat: 1 }},
            {{ object_id: "3", name: "Swiftfoot Boots", owner_seat: 0, controller_seat: 0 }},
          ],
          {{ width: 1280, height: 800 }}
        );
        console.log(JSON.stringify(model));
        """
    )
    assert len(out["visibleNames"]) == 2
    assert out["overflowCount"] == 1
    assert out["tucked"][1]["foreignControlled"] is True


def test_1940_1955_opponent_mana_bar_and_exposure_radar() -> None:
    """#1940 & #1955: opponent mana bar and exposure radar consume producible_mana_colors."""
    out = _run_node(
        f"""
        const S = require({json.dumps(str(STATIC / "seat_plate.js"))});
        function h(tag, attrs, ...children) {{
          return {{ tag, attrs: attrs || {{}}, children: children.flat(Infinity).filter((c) => c !== null && c !== undefined) }};
        }}
        const bf = [
          {{ name: "Forest", tapped: false, face_down: false, producible_mana_colors: ["G"], abilities: ["T: Add G"] }},
          {{ name: "Boseiju", tapped: false, face_down: false, producible_mana_colors: ["G"], abilities: ["T: Add G", "Channel"] }},
          {{ name: "Llanowar Elves", tapped: false, face_down: false, power: 1, toughness: 1, producible_mana_colors: ["G"], abilities: ["T: Add G"] }},
          {{ name: "Tapped Land", tapped: true, enters_tapped: true, face_down: false, producible_mana_colors: ["U"] }},
        ];
        const summary = S.buildOpponentManaSummary(bf);
        const radar = S.buildExposureRadar(bf);
        const barTree = S.renderOpponentManaBar(h, bf);
        const radarTree = S.renderExposureRadar(h, bf);
        console.log(JSON.stringify({{ summary, radar, barTag: barTree.tag, radarTag: radarTree.tag }}));
        """
    )
    assert out["summary"]["totalOpen"] == 3
    assert out["summary"]["counts"]["G"] == 3
    assert out["summary"]["entersTappedCount"] == 1
    assert out["radar"]["manaShield"] is True
    assert out["radar"]["blockerShield"] is True
    assert out["barTag"] == "div"
    assert out["radarTag"] == "div"
