"""PLAY (#1903, Folgepaket zu #1827): DefenderPicker model for attack declaration.

The picker groups the legal_options of a declare_attacker decision per attacker
and enriches every real defender choice with the values the frame openly shows
(player life, planeswalker loyalty, battle defense, controller). It must only
report a needed dialog when more than one legal defender exists, and it must
never invent a value the frame does not carry (no attack taxes exist in the
frame, so none are shown).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "src" / "commander_lab" / "studio" / "static"


def _node_json(script: str) -> object:
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=STATIC_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def _picker_script(body: str) -> str:
    return (
        "const CP = require('./combat_preview_ux.js');\n"
        "const seatName = (s) => `Sitz ${s + 1}`;\n" + body
    )


def test_defender_picker_player_planeswalker_battle_choices_and_warnings() -> None:
    out = _node_json(
        _picker_script(
            """
        const frame = {
          turn: 4, phase: 'combat', step: 'declare_attackers', active_seat: 0, seat: 0,
          players: [
            { seat: 0, player_id: 'p0', life: 40, hand_count: 0, battlefield: [
              { object_id: 'atk-1', name: 'Dragon', power: 5, toughness: 5, tapped: false }
            ] },
            { seat: 1, player_id: 'p1', life: 4, hand_count: 0, battlefield: [
              { object_id: 'pw-1', name: 'Jace, Test', counters: { loyalty: 3 }, type_line: 'Legendary Planeswalker — Jace' }
            ] },
            { seat: 2, player_id: 'p2', life: 20, hand_count: 0, battlefield: [
              { object_id: 'bt-1', name: 'Invasion of Test', counters: { defense: 4 }, type_line: 'Battle — Siege' }
            ] }
          ]
        };
        const pending = {
          decision_id: 'atk-pick', decision_class: 'declare_attacker', seat: 0,
          legal_options: [
            { option_id: 'o-player', option_type: 'declare_attacker', label: 'Dragon attacks Sitz 2', metadata: { object_id: 'atk-1', defender_id: 'p1' } },
            { option_id: 'o-pw', option_type: 'declare_attacker', label: 'Dragon attacks Jace, Test', metadata: { object_id: 'atk-1', defender_id: 'pw-1' } },
            { option_id: 'o-battle', option_type: 'declare_attacker', label: 'Dragon attacks Invasion of Test', metadata: { object_id: 'atk-1', defender_id: 'bt-1' } },
            { option_id: 'o-hold', option_type: 'hold_attacker', label: 'Dragon does not attack', metadata: { object_id: 'atk-1' } }
          ]
        };
        const picker = CP.buildDefenderPicker(frame, pending, { seatName });
        console.log(JSON.stringify(picker));
        """
        )
    )
    assert out["needed"] is True
    assert len(out["attackers"]) == 1
    atk = out["attackers"][0]
    assert atk["attackerName"] == "Dragon"
    assert atk["attackerPt"] == "5/5"
    assert atk["potentialDamage"] == 5
    assert atk["needsChoice"] is True
    assert len(atk["choices"]) == 3

    by_kind = {c["kind"]: c for c in atk["choices"]}
    player = by_kind["player"]
    assert player["seat"] == 1
    assert player["life"] == 4
    assert player["valueLabel"] == "Life: 4"
    assert player["controllerLabel"] == "Sitz 2"
    assert player["optionIds"] == ["o-player"]
    assert [w["code"] for w in player["warnings"]] == ["lethal"]

    pw = by_kind["planeswalker"]
    assert pw["objectId"] == "pw-1"
    assert pw["label"] == "Jace, Test"
    assert pw["loyalty"] == 3
    assert pw["valueLabel"] == "Loyalty: 3"
    # Jace lies on seat 1's battlefield, so seat 1 controls it.
    assert pw["controllerSeat"] == 1
    assert pw["controllerLabel"] == "Sitz 2"
    assert pw["optionIds"] == ["o-pw"]
    assert [w["code"] for w in pw["warnings"]] == ["destroys_planeswalker"]

    battle = by_kind["battle"]
    assert battle["objectId"] == "bt-1"
    assert battle["defense"] == 4
    assert battle["valueLabel"] == "Defense: 4"
    assert battle["controllerSeat"] == 2
    assert battle["controllerLabel"] == "Sitz 3"
    assert battle["optionIds"] == ["o-battle"]
    assert [w["code"] for w in battle["warnings"]] == ["defeats_battle"]

    warnings_blob = " ".join(out["warnings"])
    assert "Lethal damage possible" in warnings_blob
    assert "Can destroy" in warnings_blob
    assert "Can defeat" in warnings_blob


def test_defender_picker_no_dialog_when_single_legal_defender() -> None:
    out = _node_json(
        _picker_script(
            """
        const frame = {
          turn: 2, phase: 'combat', step: 'declare_attackers', active_seat: 0, seat: 0,
          players: [
            { seat: 0, player_id: 'p0', life: 40, hand_count: 0, battlefield: [
              { object_id: 'atk-1', name: 'Bear', power: 2, toughness: 2, tapped: false }
            ] },
            { seat: 1, player_id: 'p1', life: 20, hand_count: 0, battlefield: [] }
          ]
        };
        const pending = {
          decision_id: 'atk-one', decision_class: 'declare_attacker', seat: 0,
          legal_options: [
            { option_id: 'o-only', option_type: 'declare_attacker', label: 'Bear attacks Sitz 2', metadata: { object_id: 'atk-1', defender_id: 'p1' } },
            { option_id: 'o-hold', option_type: 'hold_attacker', label: 'Bear does not attack', metadata: { object_id: 'atk-1' } }
          ]
        };
        const single = CP.buildDefenderPicker(frame, pending, { seatName });
        const blockerDecision = CP.buildDefenderPicker(frame, { decision_class: 'declare_blocker', seat: 0, legal_options: [] }, { seatName });
        const noDecision = CP.buildDefenderPicker(frame, null, { seatName });
        const noFrame = CP.buildDefenderPicker(null, pending, { seatName });
        console.log(JSON.stringify({ single, blockerDecision, noDecision, noFrame }));
        """
        )
    )
    assert out["single"]["needed"] is False
    assert len(out["single"]["attackers"]) == 1
    assert out["single"]["attackers"][0]["needsChoice"] is False
    assert len(out["single"]["attackers"][0]["choices"]) == 1
    assert out["single"]["attackers"][0]["choices"][0]["life"] == 20
    for key in ("blockerDecision", "noDecision", "noFrame"):
        assert out[key]["needed"] is False
        assert out[key]["attackers"] == []


def test_defender_picker_warnings_off_when_values_sufficient() -> None:
    out = _node_json(
        _picker_script(
            """
        const frame = {
          turn: 4, phase: 'combat', step: 'declare_attackers', active_seat: 0, seat: 0,
          players: [
            { seat: 0, player_id: 'p0', life: 40, hand_count: 0, battlefield: [
              { object_id: 'atk-1', name: 'Ogre', power: 3, toughness: 3, tapped: false }
            ] },
            { seat: 1, player_id: 'p1', life: 20, hand_count: 0, battlefield: [
              { object_id: 'pw-1', name: 'Big Walker', counters: { loyalty: 7 }, type_line: 'Planeswalker' }
            ] },
            { seat: 2, player_id: 'p2', life: 20, hand_count: 0, battlefield: [
              { object_id: 'bt-1', name: 'Big Battle', counters: { defense: 9 }, type_line: 'Battle — Siege' }
            ] }
          ]
        };
        const pending = {
          decision_id: 'atk-safe', decision_class: 'declare_attacker', seat: 0,
          legal_options: [
            { option_id: 'o-player', option_type: 'declare_attacker', label: 'Ogre attacks Sitz 2', metadata: { object_id: 'atk-1', defender_id: 'p1' } },
            { option_id: 'o-pw', option_type: 'declare_attacker', label: 'Ogre attacks Big Walker', metadata: { object_id: 'atk-1', defender_id: 'pw-1' } },
            { option_id: 'o-battle', option_type: 'declare_attacker', label: 'Ogre attacks Big Battle', metadata: { object_id: 'atk-1', defender_id: 'bt-1' } }
          ]
        };
        const picker = CP.buildDefenderPicker(frame, pending, { seatName });
        console.log(JSON.stringify(picker));
        """
        )
    )
    assert out["needed"] is True
    atk = out["attackers"][0]
    assert atk["warnings"] == []
    for choice in atk["choices"]:
        assert choice["warnings"] == []
    assert out["warnings"] == []


def test_defender_picker_must_be_blocked_double_strike_and_unknown_values() -> None:
    out = _node_json(
        _picker_script(
            """
        const frame = {
          turn: 5, phase: 'combat', step: 'declare_attackers', active_seat: 0, seat: 0,
          players: [
            { seat: 0, player_id: 'p0', life: 40, hand_count: 0, battlefield: [
              { object_id: 'atk-mb', name: 'Lure Beast', power: 4, toughness: 4, tapped: false, oracle_text: 'Lure Beast must be blocked if able.' },
              { object_id: 'atk-ds', name: 'Fencing Ace', power: 3, toughness: 2, tapped: false, oracle_text: 'Double strike' }
            ] },
            { seat: 1, player_id: 'p1', life: 6, hand_count: 0, battlefield: [
              { object_id: 'pw-x', name: 'Counterless Walker', type_line: 'Planeswalker' },
              { object_id: 'bt-x', name: 'Array Battle', counters: [{ type: 'defense', count: 2 }], type_line: 'Battle — Siege' }
            ] }
          ]
        };
        const pending = {
          decision_id: 'atk-mixed', decision_class: 'declare_attacker', seat: 0,
          legal_options: [
            { option_id: 'o-mb-pw', option_type: 'declare_attacker', label: 'Lure Beast attacks Counterless Walker', metadata: { object_id: 'atk-mb', defender_id: 'pw-x' } },
            { option_id: 'o-mb-bt', option_type: 'declare_attacker', label: 'Lure Beast attacks Array Battle', metadata: { object_id: 'atk-mb', defender_id: 'bt-x' } },
            { option_id: 'o-ds-p1', option_type: 'declare_attacker', label: 'Fencing Ace attacks Sitz 2', metadata: { object_id: 'atk-ds', defender_id: 'p1' } }
          ]
        };
        const picker = CP.buildDefenderPicker(frame, pending, { seatName });
        console.log(JSON.stringify(picker));
        """
        )
    )
    by_attacker = {a["attackerId"]: a for a in out["attackers"]}

    lure = by_attacker["atk-mb"]
    assert [w["code"] for w in lure["warnings"]] == ["must_be_blocked"]
    lure_by_kind = {c["kind"]: c for c in lure["choices"]}
    # No loyalty counter in the frame: value stays unknown, no destroy claim.
    walker = lure_by_kind["planeswalker"]
    assert walker["loyalty"] is None
    assert walker["valueLabel"] is None
    assert [w["code"] for w in walker["warnings"]] == ["value_unknown"]
    # Counters in the raw [{type, count}] list form are read as well.
    battle = lure_by_kind["battle"]
    assert battle["defense"] == 2
    assert [w["code"] for w in battle["warnings"]] == ["defeats_battle"]

    # Double strike doubles the unblocked potential: 3 x 2 = 6 >= 6 life.
    ace = by_attacker["atk-ds"]
    assert ace["potentialDamage"] == 6
    assert ace["needsChoice"] is False
    assert [w["code"] for w in ace["choices"][0]["warnings"]] == ["lethal"]


def test_defender_picker_complex_attacker_yields_no_damage_claim() -> None:
    out = _node_json(
        _picker_script(
            """
        const frame = {
          turn: 4, phase: 'combat', step: 'declare_attackers', active_seat: 0, seat: 0,
          players: [
            { seat: 0, player_id: 'p0', life: 40, hand_count: 0, battlefield: [
              { object_id: 'atk-x', name: 'Variable Horror', power: 'X', toughness: 'X', tapped: false }
            ] },
            { seat: 1, player_id: 'p1', life: 3, hand_count: 0, battlefield: [] },
            { seat: 2, player_id: 'p2', life: 20, hand_count: 0, battlefield: [] }
          ]
        };
        const pending = {
          decision_id: 'atk-complex', decision_class: 'declare_attacker', seat: 0,
          legal_options: [
            { option_id: 'o-p1', option_type: 'declare_attacker', label: 'Variable Horror attacks Sitz 2', metadata: { object_id: 'atk-x', defender_id: 'p1' } },
            { option_id: 'o-p2', option_type: 'declare_attacker', label: 'Variable Horror attacks Sitz 3', metadata: { object_id: 'atk-x', defender_id: 'p2' } }
          ]
        };
        const picker = CP.buildDefenderPicker(frame, pending, { seatName });
        console.log(JSON.stringify(picker));
        """
        )
    )
    atk = out["attackers"][0]
    # Complex card state (variable power): no potential, hence no lethal
    # claim even against the 3-life player — unknown stays unknown.
    assert atk["potentialDamage"] is None
    for choice in atk["choices"]:
        assert choice["warnings"] == []
    assert out["warnings"] == []


def test_defender_picker_dedupes_options_per_defender() -> None:
    out = _node_json(
        _picker_script(
            """
        const frame = {
          turn: 2, phase: 'combat', step: 'declare_attackers', active_seat: 0, seat: 0,
          players: [
            { seat: 0, player_id: 'p0', life: 40, hand_count: 0, battlefield: [
              { object_id: 'atk-1', name: 'Bear', power: 2, toughness: 2, tapped: false }
            ] },
            { seat: 1, player_id: 'p1', life: 20, hand_count: 0, battlefield: [] }
          ]
        };
        const pending = {
          decision_id: 'atk-dup', decision_class: 'declare_attacker', seat: 0,
          legal_options: [
            { option_id: 'o-a', option_type: 'declare_attacker', label: 'Bear attacks Sitz 2', metadata: { object_id: 'atk-1', defender_id: 'p1' } },
            { option_id: 'o-b', option_type: 'declare_attacker', label: 'Bear attacks Sitz 2', metadata: { object_id: 'atk-1', defender_id: 'p1' } }
          ]
        };
        const picker = CP.buildDefenderPicker(frame, pending, { seatName });
        console.log(JSON.stringify(picker));
        """
        )
    )
    atk = out["attackers"][0]
    assert len(atk["choices"]) == 1
    assert atk["choices"][0]["optionIds"] == ["o-a", "o-b"]
    assert atk["needsChoice"] is False
    assert out["needed"] is False


def test_defender_picker_static_hygiene() -> None:
    module_js = (STATIC_DIR / "combat_preview_ux.js").read_text(encoding="utf-8")
    assert "buildDefenderPicker" in module_js
    for forbidden in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "eval(",
        "document.",
        "window.",
    ):
        assert forbidden not in module_js
