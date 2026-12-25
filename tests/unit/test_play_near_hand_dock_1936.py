"""Tests for #1936 (MP-06 partial form): detached near-hand dock — fixed command
zone, castable tray for exile/graveyard, zones by frame join.

The pure dock model lives in StudioHandUX.buildNearHandDock (hand_ux.js) and is
driven here through the same Node harness pattern as the other PLAY packages.

Partial-form boundary, pinned honestly: the issue acceptance mentions a
commander with "+4 tax". The engine publishes NO commander tax
(Bridge-Schema-Audit #1933, #1169 doctrine: commander_status carries the casts
from the command zone, never a tax), and the frontend must not derive one —
in particular not from the cast count. The dock therefore shows the casts and
"Commander tax unknown"; the tax pins below go red if a tax figure is ever
derived or displayed without a published source.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def _hand_js() -> str:
    return (STATIC / "hand_ux.js").read_text(encoding="utf-8")


# A page-frame player row (partie.js pilotStateToFrame shape): zone name arrays
# with parallel `<zone>_ids` arrays; battlefield entries are objects.
_PLAYER = """
const player = {
  seat: 0,
  hand: Array.from({ length: 20 }, (_, i) => `Hand Card ${i + 1}`),
  hand_ids: Array.from({ length: 20 }, (_, i) => `h${i + 1}`),
  command: ["Chulane, Teller of Tales"],
  command_ids: ["cmd1"],
  graveyard: ["Cultivate", "Buried Spell"],
  graveyard_ids: ["gy1", "gy2"],
  exile: ["Exile One", "Exile Two", "Exile Three", "Exile Four", "Exile Five", "Quiet Exile"],
  exile_ids: ["ex1", "ex2", "ex3", "ex4", "ex5", "ex6"],
  battlefield: [{ object_id: "bf1", name: "Llanowar Elves", tapped: false }]
};
"""


def test_castable_tray_is_built_by_frame_join_not_by_labels() -> None:
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
{_PLAYER}
const options = [
  // Five playable exile cards (the acceptance scenario), one with a second option.
  ...[1, 2, 3, 4, 5].map((i) => ({{ option_id: `o_ex${{i}}`, option_type: "cast_spell",
      metadata: {{ source_object_id: `ex${{i}}` }}, label: `Cast Exile ${{i}}` }})),
  {{ option_id: "o_ex1_alt", option_type: "activated_ability", metadata: {{ source_object_id: "ex1" }}, label: "Exile One — ability" }},
  // One playable graveyard card. Its option metadata claims zone EXILE and its label
  // says nothing about a zone: the join over the frame must still say Graveyard.
  {{ option_id: "o_gy1", option_type: "cast_spell", metadata: {{ source_object_id: "gy1", zone: "EXILE" }}, label: "Cast Cultivate" }},
  // A hand card offered by the engine: playable, but it belongs to the hand fan, not the tray.
  {{ option_id: "o_h1", option_type: "cast_spell", metadata: {{ source_object_id: "h1" }}, label: "Cast Hand Card 1" }},
  // A battlefield permanent's ability: not a tray entry.
  {{ option_id: "o_bf1", option_type: "activated_ability", metadata: {{ source_object_id: "bf1" }}, label: "Tap Llanowar Elves" }},
  // An option whose source joins to no published zone of this frame: fail closed, no entry —
  // even though its label claims it comes from exile.
  {{ option_id: "o_ghost", option_type: "cast_spell", metadata: {{ source_object_id: "ghost" }}, label: "Cast Ghost from exile" }},
  // An option with no source id at all, label claiming the graveyard: label text is not a join.
  {{ option_id: "o_nosrc", option_type: "cast_spell", label: "Cast Buried Spell from graveyard" }},
  // An exile card whose label lies ("from hand"): the join wins, it is an Exile tray entry.
  {{ option_id: "o_ex6", option_type: "cast_spell", metadata: {{ source_object_id: "ex6" }}, label: "Cast Quiet Exile from hand" }},
  {{ option_id: "o_pass", option_type: "pass_priority", label: "Pass Priority" }}
];
const dock = StudioHandUX.buildNearHandDock(player, options, [{{ name: "Chulane, Teller of Tales", casts: 2 }}]);
console.log(JSON.stringify(dock));
"""
    )

    castables = out["castables"]
    by_id = {entry["objectId"]: entry for entry in castables}
    # Exactly the joined exile/graveyard sources: 6 exile (incl. the mislabelled one)
    # + 1 graveyard. No hand, battlefield, ghost, source-less or pass entries.
    assert sorted(by_id) == ["ex1", "ex2", "ex3", "ex4", "ex5", "ex6", "gy1"]
    assert by_id["ex1"]["zone"] == "exile"
    assert by_id["ex1"]["zoneLabel"] == "Exile"
    assert by_id["ex1"]["name"] == "Exile One"
    # Both options of the same source are grouped on one tray entry; neither is primary.
    assert by_id["ex1"]["optionIds"] == ["o_ex1", "o_ex1_alt"]
    assert by_id["ex1"]["primaryOptionId"] is None  # two options: none is taken
    assert by_id["ex1"]["actionKind"] == "cast_spell"
    # Metadata zone and label are ignored: the frame join decides (Graveyard).
    assert by_id["gy1"]["zone"] == "graveyard"
    assert by_id["gy1"]["zoneLabel"] == "Graveyard"
    assert by_id["gy1"]["name"] == "Cultivate"
    # The mislabelled exile card is in the tray as Exile, by join.
    assert by_id["ex6"]["zone"] == "exile"
    # Order follows the engine's option order.
    assert [entry["objectId"] for entry in castables] == [
        "ex1",
        "ex2",
        "ex3",
        "ex4",
        "ex5",
        "gy1",
        "ex6",
    ]


def test_command_zone_is_fixed_data_and_commander_cast_joins_to_it() -> None:
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
{_PLAYER}
const options = [
  {{ option_id: "o_cmd", option_type: "cast_spell", metadata: {{ source_object_id: "cmd1" }}, label: "Cast Chulane, Teller of Tales" }}
];
const dock = StudioHandUX.buildNearHandDock(player, options, [{{ name: "Chulane, Teller of Tales", casts: 2 }}]);
const noOptions = StudioHandUX.buildNearHandDock(player, [], [{{ name: "Chulane, Teller of Tales", casts: 2 }}]);
console.log(JSON.stringify({{ dock, noOptions }}));
"""
    )

    command = out["dock"]["command"]
    assert len(command) == 1
    entry = command[0]
    assert entry["name"] == "Chulane, Teller of Tales"
    assert entry["objectId"] == "cmd1"
    # Casts are the engine-published commander_status value, taken over as-is.
    assert entry["casts"] == 2
    # A commander cast offered by the engine joins to the command entry itself —
    # it must not additionally appear as a tray entry.
    assert entry["optionIds"] == ["o_cmd"]
    assert entry["primaryOptionId"] == "o_cmd"
    assert out["dock"]["castables"] == []
    # Without a live decision the tray is empty (playability unknown), but the
    # permanent command zone is still there.
    assert out["noOptions"]["castables"] == []
    assert len(out["noOptions"]["command"]) == 1


def test_commander_tax_is_never_derived_from_casts() -> None:
    """Honesty pin for the tax boundary: whatever the published cast count is,
    the dock model carries tax as unknown (null). Deriving a tax from the casts
    (e.g. tax = 2 x casts, which would display '+4' at 2 casts) turns this red.
    """
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
{_PLAYER}
const counts = [0, 1, 2, 5, null];
const docks = counts.map((casts) => StudioHandUX.buildNearHandDock(player, [], [{{ name: "Chulane, Teller of Tales", casts }}]));
console.log(JSON.stringify(docks.map((d) => d.command[0])));
"""
    )
    assert len(out) == 5, out
    for entry, casts in zip(out, [0, 1, 2, 5, None], strict=True):
        assert entry["casts"] == casts
        assert entry["tax"] is None, entry
        assert entry["taxKnown"] is False, entry


def test_published_engine_tax_is_carried_unchanged() -> None:
    """When the bridge publishes commander_tax the dock carries exactly that value (the
    engine's own figure, not 2 x casts: a tax that differs from the casts proves it)."""
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
{_PLAYER}
const rows = [
  {{ name: "Chulane, Teller of Tales", casts: 2, tax: 4 }},
  {{ name: "Chulane, Teller of Tales", casts: 2, tax: 6 }},
  {{ name: "Chulane, Teller of Tales", casts: 2, tax: -1 }},
  {{ name: "Chulane, Teller of Tales", casts: 2, tax: "4" }},
];
const docks = rows.map((r) => StudioHandUX.buildNearHandDock(player, [], [r]));
console.log(JSON.stringify(docks.map((d) => d.command[0])));
"""
    )
    assert [(e["tax"], e["taxKnown"]) for e in out] == [
        (4, True),
        (6, True),
        (None, False),
        (None, False),
    ]


def test_pilot_state_card_object_shape_joins_the_same_way() -> None:
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
// pilot_state shape: zone arrays carry card objects with object_id.
const pilotPlayer = {{
  seat: 1,
  hand: [{{ object_id: "ph1", name: "Hand Card" }}],
  command: [{{ object_id: "pc1", name: "Partner A" }}, {{ object_id: "pc2", name: "Partner B" }}],
  graveyard: [{{ object_id: "pg1", name: "Grave Card" }}],
  exile: [{{ object_id: "pe1", name: "Exiled Card" }}],
  battlefield: []
}};
const options = [
  {{ option_id: "p_ex", option_type: "cast_spell", metadata: {{ source_object_id: "pe1" }} }},
  {{ option_id: "p_gy", option_type: "cast_spell", metadata: {{ source_object_id: "pg1" }} }}
];
const dock = StudioHandUX.buildNearHandDock(pilotPlayer, options, [
  {{ name: "Partner A", casts: 1 }}, {{ name: "Partner B", casts: null }}
]);
const index = StudioHandUX.buildZoneIndex(pilotPlayer);
console.log(JSON.stringify({{ dock, index }}));
"""
    )
    # Partner commanders stay separate entries with their own published casts.
    assert [(c["name"], c["casts"]) for c in out["dock"]["command"]] == [
        ("Partner A", 1),
        ("Partner B", None),
    ]
    assert {c["objectId"]: c["zone"] for c in out["dock"]["castables"]} == {
        "pe1": "exile",
        "pg1": "graveyard",
    }
    assert out["index"]["pc2"] == {"zone": "command", "name": "Partner B", "objectId": "pc2"}


def test_missing_or_malformed_inputs_fail_closed() -> None:
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
const empty = StudioHandUX.buildNearHandDock(null, null, null);
const noZones = StudioHandUX.buildNearHandDock({{ seat: 0 }}, [{{ option_id: "x", option_type: "cast_spell", metadata: {{ source_object_id: "zz" }} }}], []);
console.log(JSON.stringify({{ empty, noZones }}));
"""
    )
    assert out["empty"] == {"command": [], "castables": []}
    assert out["noZones"] == {"command": [], "castables": []}


def test_dock_wiring_is_outside_the_scrolling_hand_and_tax_stays_unknown() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    hand_js = _hand_js()

    # The dock containers are siblings of #hand inside the near-hand row — the
    # command zone before it, the tray after it — never children of the
    # scrolling hand element itself, so hand scrolling cannot move them.
    row_at = html.index('class="near-hand-row"')
    command_at = html.index('id="near-command"')
    hand_at = html.index('id="hand"')
    tray_at = html.index('id="castable-tray"')
    assert row_at < command_at < hand_at < tray_at
    assert "</div>" in html[hand_at:tray_at]  # #hand is closed before the tray opens

    # partie.js renders the dock from the pure model, guarded in the house style,
    # and is called from the hand-dock render path.
    assert "function renderNearHandDock(" in js
    assert 'if (typeof renderNearHandDock === "function") renderNearHandDock(' in js
    assert "StudioHandUX.buildNearHandDock" in js
    assert "Commander tax unknown" in js

    # No "+N tax" figure anywhere in the dock surface: a numeric tax display
    # without a published source turns this pin red.
    for text in (js, hand_js):
        assert not re.search(r"\+\d+\s*(?:Commander\s+)?[Tt]ax", text)
    # The model reads the tax only from the published field (commander_status.commander_tax):
    # known exactly when the engine published an integer, unknown otherwise.
    assert "tax: Number.isInteger(c.tax)" in hand_js
    assert "taxKnown: published.tax !== null" in hand_js

    # The fixed areas have their own styles, distinct from the hand fan.
    assert ".near-command" in css and ".castable-tray" in css and ".castable-zone-pill" in css


def test_zone_index_first_wins_order_is_pinned_for_duplicate_ids() -> None:
    """Precedence pin for buildZoneIndex: the zones are scanned in the order
    battlefield -> hand -> command -> graveyard -> exile and the first zone
    publishing an object_id wins (zone and name come from that zone).

    A published frame puts one game object in exactly one zone of a decision
    frame, so duplicate ids cannot occur in production; this pins the
    documented order for that unreachable case, including the tray-side
    fail-closed effect: an id that also sits in the graveyard still yields no
    tray entry when the battlefield wins the join.
    """
    hand_js = _hand_js()
    out = _run_node(
        f"""
{hand_js}
// The same object ids published in several zones at once (unreachable in a
// real frame). The name of dup_bf differs per zone, so the winning zone is
// visible in the indexed name as well.
const dupPlayer = {{
  seat: 0,
  hand: ["Everywhere Card", "Hand Chain Card"],
  hand_ids: ["dup_all", "dup_hand"],
  command: ["Everywhere Card", "Hand Chain Card", "Command Chain Card"],
  command_ids: ["dup_all", "dup_hand", "dup_cmd"],
  graveyard: ["Everywhere Card", "Hand Chain Card", "Command Chain Card", "Grave Chain Card", "Grave Name Of Dup"],
  graveyard_ids: ["dup_all", "dup_hand", "dup_cmd", "dup_gy", "dup_bf"],
  exile: ["Everywhere Card", "Hand Chain Card", "Command Chain Card", "Grave Chain Card"],
  exile_ids: ["dup_all", "dup_hand", "dup_cmd", "dup_gy"],
  battlefield: [
    {{ object_id: "dup_all", name: "Everywhere Card" }},
    {{ object_id: "dup_bf", name: "Battlefield Name Of Dup" }}
  ]
}};
const options = [
  {{ option_id: "o_dup_bf", option_type: "cast_spell", metadata: {{ source_object_id: "dup_bf" }} }},
  {{ option_id: "o_dup_gy", option_type: "cast_spell", metadata: {{ source_object_id: "dup_gy" }} }}
];
const index = StudioHandUX.buildZoneIndex(dupPlayer);
const dock = StudioHandUX.buildNearHandDock(dupPlayer, options, []);
console.log(JSON.stringify({{ index, dock }}));
"""
    )

    index = out["index"]
    # The full precedence chain: each id resolves to the earliest zone of
    # battlefield -> hand -> command -> graveyard -> exile that publishes it.
    assert index["dup_all"]["zone"] == "battlefield"
    assert index["dup_hand"]["zone"] == "hand"
    assert index["dup_cmd"]["zone"] == "command"
    assert index["dup_gy"]["zone"] == "graveyard"
    # Battlefield beats graveyard for the same id, and the indexed name is the
    # winning (battlefield) entry's name, not the graveyard one.
    assert index["dup_bf"] == {
        "zone": "battlefield",
        "name": "Battlefield Name Of Dup",
        "objectId": "dup_bf",
    }

    # Tray-side fail-closed effect of the order: dup_bf is offered by the
    # engine and also sits in the graveyard, but the battlefield wins the
    # join, so it produces no tray entry. dup_gy resolves to the graveyard
    # (earlier than exile) and is the only tray entry.
    castables = out["dock"]["castables"]
    assert [entry["objectId"] for entry in castables] == ["dup_gy"]
    assert castables[0]["zone"] == "graveyard"
    assert castables[0]["zoneLabel"] == "Graveyard"
