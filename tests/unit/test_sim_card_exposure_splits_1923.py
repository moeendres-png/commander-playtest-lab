"""Tests for #1923 card exposure splits (opening hand / drawn / played), bias warning, n-dimming, and CI sorting."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from commander_lab.studio import card_outcomes

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "src" / "commander_lab" / "studio" / "static"


def _synthetic_game(
    idx: int,
    *,
    won: bool,
    hand: list[str],
    drawn: list[str],
    played: list[str],
) -> card_outcomes.GameExposure:
    return {
        "game_id": f"sim-{idx}",
        "seed": 1000 + idx,
        "engine_commit": "abc123",
        "bridge_jar_sha256": "deadbeef" * 8,
        "bridge_qualification_state": "QUALIFIED",
        "covered_by_sealed_epoch": True,
        "pilots": ["p0"],
        "decision_policy": "test-policy",
        "table_size": 4,
        "pilot_fingerprint": "fp-test",
        "seats": [
            {
                "seat": 0,
                "deck_id": "chulane",
                "commanders": ["Chulane, Teller of Tales"],
                "first_dealt_hand": hand,
                "mulligans_taken": 0,
                "seen_by_own_turn_3": drawn,
                "drawn_cards": drawn,
                "played_cards": played,
                "result": "win" if won else "loss",
                "win_credit": 1.0 if won else 0.0,
                "deck_hash": "a" * 64,
                "revision_id": "chulane@v1",
            },
            {
                "seat": 1,
                "deck_id": "opp1",
                "commanders": ["Opp1"],
                "first_dealt_hand": ["Forest"],
                "mulligans_taken": 0,
                "seen_by_own_turn_3": ["Forest"],
                "result": "loss" if won else "win",
                "win_credit": 0.0 if won else 1.0,
                "deck_hash": "b" * 64,
                "revision_id": "opp1@v1",
            },
        ],
    }


def test_exposure_splits_bias_warning_dimming_and_ci_sort() -> None:
    games: list[card_outcomes.GameExposure] = []
    # 80 games total: Sol Ring in 40 opening hands (30 wins, high CI lower bound),
    # Rare Finisher in 5 opening hands (5 wins, high raw rate but n=5 < 30 -> dimmed, INSUFFICIENT_SAMPLE),
    # Drawn Bias Card drawn mostly in winning (longer) games.
    for i in range(80):
        won = i < 45
        hand = ["Forest"]
        drawn = ["Forest"]
        played: list[str] = []
        if i < 40:
            hand.append("Sol Ring")
            drawn.append("Sol Ring")
            if i < 30:
                played.append("Sol Ring")
        if 40 <= i < 45:
            hand.append("Rare Finisher")
            drawn.append("Rare Finisher")
            played.append("Rare Finisher")
        if won and i < 35:
            drawn.append("Drawn Bias Card")
            played.append("Drawn Bias Card")
        elif not won and i >= 75:
            drawn.append("Drawn Bias Card")
        games.append(_synthetic_game(i, won=won, hand=hand, drawn=drawn, played=played))

    table = card_outcomes.aggregate(games, deck_id="chulane", min_exposed=10)
    assert table["exposure_bias_warning"] == card_outcomes.EXPOSURE_BIAS_WARNING
    assert table["dim_threshold"] == 30

    by_card = {row["card"]: row for row in table["cards"]}
    sol = by_card["Sol Ring"]
    rare = by_card["Rare Finisher"]
    bias = by_card["Drawn Bias Card"]

    assert sol["splits"]["opening_hand"]["exposed"] == 40
    assert sol["splits"]["opening_hand"]["dimmed"] is False
    assert sol["splits"]["opening_hand"]["rate_per_100_exposures"] is not None
    assert sol["splits"]["played"]["exposed"] == 30
    assert sol["splits"]["played"]["dimmed"] is False

    assert rare["splits"]["opening_hand"]["exposed"] == 5
    assert rare["splits"]["opening_hand"]["dimmed"] is True
    assert bias["splits"]["drawn"]["exposed"] == 40
    assert bias["splits"]["drawn"]["win_rate"] > 0.8

    # CI lower-bound sort puts MEASURED Sol Ring ahead of small-n Rare Finisher
    card_order = [row["card"] for row in table["cards"]]
    assert card_order.index("Sol Ring") < card_order.index("Rare Finisher")


def test_kartenauswertung_renders_splits_warning_and_dim_cells() -> None:
    ka_path = json.dumps(str(STATIC_DIR / "kartenauswertung.js"))
    script = f"""
const KA = require({ka_path});
function makeEl(tag) {{
  return {{
    tagName: tag.toUpperCase(),
    props: {{}},
    children: [],
  }};
}}
function h(tag, props, ...children) {{
  const el = makeEl(tag);
  el.props = props || {{}};
  for (const c of children) {{
    if (Array.isArray(c)) el.children.push(...c);
    else if (c !== null && c !== undefined && c !== false) el.children.push(c);
  }}
  return el;
}}
global.StudioUI = {{
  num: (v, d) => Number(v).toFixed(d || 0),
  pct: (v) => `${{(Number(v) * 100).toFixed(1)}} %`,
  kids: (...xs) => xs.filter(Boolean),
}};
const cards = [
  {{
    card: "Small Sample",
    status: "MEASURED",
    games_total: 100,
    games_in_first_hand: 10,
    wins_in_first_hand: 9,
    games_not_in_first_hand: 90,
    wins_not_in_first_hand: 40,
    rate_in: 0.9,
    rate_in_ci95: [0.59, 0.98],
    rate_not: 0.44,
    rate_not_ci95: [0.34, 0.55],
    difference_pp: 45.6,
    difference_ci95_pp: [12.0, 65.0],
    splits: {{
      opening_hand: {{ exposed: 10, win_rate: 0.9, ci_low: 0.59, ci_high: 0.98, rate_per_100_exposures: 90.0, dimmed: true }},
      drawn: {{ exposed: 12, win_rate: 0.8, ci_low: 0.5, ci_high: 0.95, rate_per_100_exposures: 80.0, dimmed: true }},
      played: {{ exposed: 8, win_rate: 0.875, ci_low: 0.52, ci_high: 0.98, rate_per_100_exposures: 87.5, dimmed: true }},
    }},
  }},
  {{
    card: "Strong Lower Bound",
    status: "MEASURED",
    games_total: 100,
    games_in_first_hand: 50,
    wins_in_first_hand: 38,
    games_not_in_first_hand: 50,
    wins_not_in_first_hand: 15,
    rate_in: 0.76,
    rate_in_ci95: [0.62, 0.86],
    rate_not: 0.30,
    rate_not_ci95: [0.19, 0.44],
    difference_pp: 46.0,
    difference_ci95_pp: [26.0, 62.0],
    splits: {{
      opening_hand: {{ exposed: 50, win_rate: 0.76, ci_low: 0.62, ci_high: 0.86, rate_per_100_exposures: 76.0, dimmed: false }},
      drawn: {{ exposed: 60, win_rate: 0.75, ci_low: 0.63, ci_high: 0.84, rate_per_100_exposures: 75.0, dimmed: false }},
      played: {{ exposed: 45, win_rate: 0.80, ci_low: 0.66, ci_high: 0.89, rate_per_100_exposures: 80.0, dimmed: false }},
    }},
  }},
];
const sorted = KA.outcomesSortCards(cards).map((c) => c.card);
const table = KA.outcomesCardTable(h, cards, {{}}, "Test");
function collect(node, pred, out = []) {{
  if (node && typeof node === "object") {{
    if (pred(node)) out.push(node);
    for (const c of node.children || []) collect(c, pred, out);
  }}
  return out;
}}
const headers = collect(table, (n) => n.tagName === "TH").map((n) => n.children.join(""));
const dimCells = collect(table, (n) => n.tagName === "TD" && String(n.props.class || "").includes("low-n-dim"));
console.log(JSON.stringify({{
  warning: KA.OUTCOMES_BIAS_WARNING,
  sorted,
  headers,
  dimCount: dimCells.length,
}}));
"""
    proc = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True
    )
    out = json.loads(proc.stdout)
    assert out["warning"] == card_outcomes.EXPOSURE_BIAS_WARNING
    assert out["sorted"] == ["Strong Lower Bound", "Small Sample"]
    assert "Expositionen n" in out["headers"]
    assert any("Gezogen" in h for h in out["headers"])
    assert any("Gespielt" in h for h in out["headers"])
    assert out["dimCount"] >= 4


def test_forest_plot_uses_the_order_of_the_table() -> None:
    cards = [
        {
            "card": name,
            "status": "MEASURED",
            "difference_pp": low + 5,
            "difference_ci95_pp": [low, low + 10],
        }
        for name, low in (("Alpha", -20.0), ("Bravo", 5.0), ("Charlie", -3.0))
    ]
    script = (
        f"const KA = require({json.dumps(str(STATIC_DIR / 'kartenauswertung.js'))});\n"
        f"const cards = {json.dumps(cards)};\n"
        "console.log(JSON.stringify({table: KA.outcomesSortCards(cards).map((c) => c.card),"
        " plot: KA.outcomesForestRows(cards).rows.map((r) => r.card)}));"
    )
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    order = ["Bravo", "Charlie", "Alpha"]
    assert json.loads(proc.stdout) == {"table": order, "plot": order}
