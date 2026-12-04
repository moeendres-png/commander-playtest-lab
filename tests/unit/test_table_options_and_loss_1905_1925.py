"""Unit tests for #1905, #1969, #1913, #1914, #1925 table options and post-game summary."""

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


def test_seat_plate_table_options_and_out_of_range_badge() -> None:
    seat_plate_path = json.dumps(str(STATIC / "seat_plate.js"))
    out = _run_node(f"""
globalThis.StudioUI = {{ esc: (s) => String(s ?? ""), num: (n) => String(n ?? 0) }};
const SP = require({seat_plate_path});
const h = (tag, props, ...children) => ({{ tag, props: props || {{}}, children }});
const defOpts = SP.normalizeTableOptions({{ seats: 4 }});
const twoPOpts = SP.normalizeTableOptions({{ seats: 2 }});
const customOpts = SP.normalizeTableOptions({{
  seats: 5,
  free_mulligans: 2,
  mulligan_rule: "vancouver",
  range_of_influence: "one",
}});
const outBadge = SP.renderOutOfRangeBadge(h, {{ seat: 2, in_range: false }});
const inBadge = SP.renderOutOfRangeBadge(h, {{ seat: 1, in_range: true }});
console.log(JSON.stringify({{ defOpts, twoPOpts, customOpts, outBadge, inBadge }}));
""")
    assert out["defOpts"] == {
        "freeMulligans": 1,
        "mulliganRule": "LONDON",
        "rangeOfInfluence": "ALL",
    }
    assert out["twoPOpts"] == {
        "freeMulligans": 0,
        "mulliganRule": "LONDON",
        "rangeOfInfluence": "ALL",
    }
    assert out["customOpts"] == {
        "freeMulligans": 2,
        "mulliganRule": "VANCOUVER",
        "rangeOfInfluence": "ONE",
    }
    assert out["outBadge"] is not None
    assert out["inBadge"] is None


def test_board_ux_post_game_summary_placements_and_loss_reasons() -> None:
    board_ux_path = json.dumps(str(STATIC / "board_ux.js"))
    out = _run_node(f"""
const B = require({board_ux_path});
const summary = B.formatPostGameSummary({{
  turn: 9,
  players: [
    {{ seat: 0, player_id: "p0", has_lost: true, loss_reason: "life", placement: 3 }},
    {{ seat: 1, player_id: "p1", has_lost: false }},
    {{ seat: 2, player_id: "p2", has_lost: true, loss_reason: "poison", placement: 2 }},
  ],
}});
console.log(JSON.stringify(summary));
""")
    assert out["turn"] == 9
    assert out["winnerSeat"] == 1
    placements = out["placements"]
    assert [p["seat"] for p in placements] == [1, 2, 0]
    assert placements[0]["lossLabel"] == "Winner"
    assert placements[1]["lossLabel"] == "Poison >= 10"
    assert placements[2]["lossLabel"] == "Life <= 0"


def test_board_ux_post_game_summary_does_not_rank_equal_engine_placements() -> None:
    """Audit 2026-12-04: the bridge stamps every lost seat with alive + 1 of the frame, so three
    losers of a finished game all read placement 2. That is no finishing order: it is shown as
    unknown (null), sorted after the winner by seat, with the loss reasons kept."""
    board_ux_path = json.dumps(str(STATIC / "board_ux.js"))
    out = _run_node(f"""
const B = require({board_ux_path});
const summary = B.formatPostGameSummary({{
  turn: 12,
  players: [
    {{ seat: 0, player_id: "p0", has_lost: true, loss_reason: "life", placement: 2 }},
    {{ seat: 1, player_id: "p1", has_lost: false }},
    {{ seat: 2, player_id: "p2", has_lost: true, loss_reason: "poison", placement: 2 }},
    {{ seat: 3, player_id: "p3", has_lost: true, loss_reason: "effect_or_concede", placement: 2 }},
  ],
}});
console.log(JSON.stringify(summary));
""")
    rows = out["placements"]
    assert [r["seat"] for r in rows] == [1, 0, 2, 3]
    assert rows[0]["placement"] == 1
    assert [r["placement"] for r in rows[1:]] == [None, None, None]
    assert [r["lossLabel"] for r in rows[1:]] == [
        "Life <= 0",
        "Poison >= 10",
        "Conceded or effect",
    ]


def test_post_game_summary_names_the_bridge_loss_reasons() -> None:
    """Loss reasons the bridges emit (``empty_library`` in game frames, ``commander_damage``) have a label."""
    board_ux_path = json.dumps(str(STATIC / "board_ux.js"))
    out = _run_node(f"""
const B = require({board_ux_path});
const summary = B.formatPostGameSummary({{ players: [
  {{ seat: 0, has_lost: true, loss_reason: "empty_library", placement: 3 }},
  {{ seat: 1, has_lost: true, loss_reason: "commander_damage", placement: 2 }},
  {{ seat: 2, has_lost: false }},
] }});
console.log(JSON.stringify(summary.placements.map((r) => r.lossLabel)));
""")
    assert out == ["Winner", "Commander damage 21", "Empty deck"]


def test_director_chair_placement_is_unknown_once_a_second_seat_has_lost() -> None:
    board_ux_path = json.dumps(str(STATIC / "board_ux.js"))
    out = _run_node(f"""
const B = require({board_ux_path});
const lone = B.directorChairState({{ players: [
  {{ seat: 0, lost: true }}, {{ seat: 1, lost: false }}, {{ seat: 2, lost: false }}, {{ seat: 3, lost: false }},
] }}, 0);
const later = B.directorChairState({{ players: [
  {{ seat: 0, lost: true }}, {{ seat: 1, lost: true }}, {{ seat: 2, lost: false }}, {{ seat: 3, lost: false }},
] }}, 0);
console.log(JSON.stringify({{ lone: lone.placement, later: later.placement }}));
""")
    assert out == {"lone": 4, "later": None}


def test_paired_mulligan_policy_profiles_and_normalization() -> None:
    paired_path = json.dumps(str(STATIC / "paired.js"))
    out = _run_node(f"""
globalThis.StudioUI = {{ esc: (s) => String(s ?? ""), num: (n) => String(n ?? 0) }};
const P = require({paired_path});
console.log(JSON.stringify({{
  profiles: P.MULLIGAN_POLICY_PROFILES,
  casual: P.normalizeMulliganPolicy("london_casual"),
  comp: P.normalizeMulliganPolicy("london_competitive"),
  none: P.normalizeMulliganPolicy("no_mulligan"),
  custom: P.normalizeMulliganPolicy({{ id: "house", label: "House", freeMulligans: 2, maxMulligans: 4 }}),
  fallback: P.normalizeMulliganPolicy(null),
}}));
""")
    assert "london_casual" in out["profiles"]
    assert out["casual"]["freeMulligans"] == 1
    assert out["comp"]["freeMulligans"] == 0
    assert out["none"]["maxMulligans"] == 0
    assert out["custom"] == {
        "id": "house",
        "label": "House",
        "freeMulligans": 2,
        "maxMulligans": 4,
    }
    assert out["fallback"]["id"] == "london_casual"
