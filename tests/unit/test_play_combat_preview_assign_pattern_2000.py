"""PLAY (#2000): combat preview assign-by-toughness pattern, aligned with the ticker (#1943).

The #1943 fresh-eye review corrected the ticker's lethal evaluation: an assign-by-toughness
order ("assigns combat damage equal to its toughness rather than its power") is not the
published power, so the projection must stay silent instead of certifying it. The combat
preview (#1827) carried the same assignment pattern in a narrower shape — it only matched
"assign combat damage" with "rather than" immediately behind it, so the canonical Oracle
wording was projected as certain P/T arithmetic. These pins hold the preview to the same
fail-closed line, in the #1943 scenario style: the deviating cases are the strike/trample/
deathtouch constellations carrying an assign-by-* text.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "src" / "commander_lab" / "studio" / "static"

DORAN_TEXT = "This creature assigns combat damage equal to its toughness rather than its power."


def _node_json(script: str) -> object:
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=STATIC_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_combat_preview_detects_assign_by_toughness_text() -> None:
    out = _node_json(
        """
        const CP = require('./combat_preview_ux.js');
        const probe = (oracle_text) => CP.detectComplexCombatText(
          { name: 'Probe', power: 5, toughness: 1, oracle_text }
        );
        console.log(JSON.stringify({
          // (a) the canonical assign-by-toughness wording (Doran): third-person "assigns"
          // plus "equal to its toughness" between "combat damage" and "rather than"
          a: probe('This creature assigns combat damage equal to its toughness rather than its power.'),
          // (b) the global form of the same wording
          b: probe('Each creature assigns combat damage equal to its toughness rather than its power.'),
          // (c) regression: the as-though assignment the preview already caught stays caught
          c: probe("You may have this creature assign combat damage as though it weren't blocked."),
          // (d) regression: the using-form with a following "rather than" stays caught
          d: probe('Assign combat damage using toughness rather than power.'),
          // (e) plain first strike is ordinary keyword arithmetic, not a deviating formula
          e: probe('First strike'),
          // (f) deathtouch alone is simulated by the preview, not complex text
          f: probe('Deathtouch'),
          // (g) regression: "assigns no combat damage" was and stays complex (own pattern)
          g: probe('This creature assigns no combat damage.')
        }));
        """
    )
    assert out["a"]["complex"] is True
    assert "Deviating combat damage formula" in out["a"]["reasons"]
    assert out["b"]["complex"] is True
    assert "Deviating combat damage formula" in out["b"]["reasons"]
    assert out["c"]["complex"] is True
    assert "Deviating combat damage formula" in out["c"]["reasons"]
    assert out["d"]["complex"] is True
    assert "Deviating combat damage formula" in out["d"]["reasons"]
    assert out["e"] == {"complex": False, "reasons": []}
    assert out["f"] == {"complex": False, "reasons": []}
    assert out["g"]["complex"] is True
    assert "Modified combat damage assignment" in out["g"]["reasons"]


def test_combat_preview_assign_by_toughness_stays_uncertain_in_every_strike_edge() -> None:
    out = _node_json(
        """
        const CP = require('./combat_preview_ux.js');
        const DORAN = 'This creature assigns combat damage equal to its toughness rather than its power.';
        const frame = {
          turn: 4,
          phase: 'combat',
          step: 'declare_blockers',
          active_seat: 0,
          seat: 1,
          players: [
            {
              seat: 0,
              player_id: 'p0',
              life: 40,
              hand_count: 0,
              battlefield: [
                // (h) trample edge: 5/1 assign-by-toughness tramper, unblocked into 5 life
                { object_id: 'atk-trample', name: 'Doran Tramper', power: 5, toughness: 1, tapped: true, oracle_text: 'Trample\\n' + DORAN },
                // (i) first-strike edge: assign-by-toughness first striker vs a 3/3
                { object_id: 'atk-fs', name: 'Doran Lancer', power: 3, toughness: 2, tapped: true, oracle_text: 'First strike\\n' + DORAN },
                // (j) plain 4/4, met by a double-strike assign-by-toughness blocker
                { object_id: 'atk-plain', name: 'Ogre', power: 4, toughness: 4, tapped: true },
                // (k) deathtouch edge: assign-by-toughness deathtoucher vs a 5/5
                { object_id: 'atk-dt', name: 'Doran Stinger', power: 5, toughness: 5, tapped: true, oracle_text: 'Deathtouch\\n' + DORAN }
              ]
            },
            {
              seat: 1,
              player_id: 'p1',
              life: 5,
              hand_count: 0,
              battlefield: [
                { object_id: 'blk-fs', name: 'Hill Giant', power: 3, toughness: 3, tapped: false },
                { object_id: 'blk-ds', name: 'Fencing Wall', power: 2, toughness: 2, tapped: false, oracle_text: 'Double strike\\n' + DORAN },
                { object_id: 'blk-dt', name: 'Big Wall', power: 5, toughness: 5, tapped: false }
              ]
            }
          ],
          combat: {
            attacks: [
              { attacker_id: 'atk-trample', attacker: 'Doran Tramper', target: 'Seat 2' },
              { attacker_id: 'atk-fs', attacker: 'Doran Lancer', target: 'Seat 2' },
              { attacker_id: 'atk-plain', attacker: 'Ogre', target: 'Seat 2' },
              { attacker_id: 'atk-dt', attacker: 'Doran Stinger', target: 'Seat 2' }
            ],
            blocks: [
              { attacker_id: 'atk-fs', attacker: 'Doran Lancer', blocker_id: 'blk-fs', blocker: 'Hill Giant' },
              { attacker_id: 'atk-plain', attacker: 'Ogre', blocker_id: 'blk-ds', blocker: 'Fencing Wall' },
              { attacker_id: 'atk-dt', attacker: 'Doran Stinger', blocker_id: 'blk-dt', blocker: 'Big Wall' }
            ]
          }
        };
        const pv = CP.evaluateCombatPreview(frame, null, { seatName: (s) => `Seat ${s + 1}` });
        console.log(JSON.stringify(pv));
        """
    )
    # The whole preview is uncertain, and the deviating formula is named as the reason.
    assert out["certainty"] == "uncertain"
    assert "Deviating combat damage formula" in out["uncertaintyReasons"]
    # (h) no certified trample line into the 5-life seat: nothing projected, no lethal call
    assert out["seatEffects"]["1"]["incomingDamage"] == 0
    assert out["seatEffects"]["1"]["lethal"] is False
    assert out["seatEffects"]["1"]["certain"] is False
    assert out["creatureOutcomes"]["atk-trample"]["outcome"] == "uncertain"
    # (i) the first-strike kill is not projected: both sides stay uncertain
    assert out["creatureOutcomes"]["atk-fs"]["outcome"] == "uncertain"
    assert out["creatureOutcomes"]["blk-fs"]["outcome"] == "uncertain"
    # (j) the double-strike blocker's deviating formula clouds the plain attacker too
    assert out["creatureOutcomes"]["atk-plain"]["outcome"] == "uncertain"
    assert out["creatureOutcomes"]["blk-ds"]["outcome"] == "uncertain"
    # (k) the deathtouch assignment of 1 is not projected as a certain kill
    assert out["creatureOutcomes"]["atk-dt"]["outcome"] == "uncertain"
    assert out["creatureOutcomes"]["blk-dt"]["outcome"] == "uncertain"
