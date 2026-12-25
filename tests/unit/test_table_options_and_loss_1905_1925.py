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
