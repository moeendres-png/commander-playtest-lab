"""Goldfish-Light (Bold-UX B3): the interactive starting-hand simulation in castability.js.

The goldfish is pure combinatorics over the locally known deck list: a seeded shuffle draws
cards client-side, nothing is played out and no game is simulated. These tests pin

- the library construction against the backend's draw_sample_hand construction (commander
  excluded, quantities expanded, front-face land rule, unknown mana value is never an
  early action),
- deterministic deals under a seed and the London bottom count of the sample-hand model
  (first Commander mulligan free: bottom mulligans - 1),
- the hand statistics against the backend definitions (early action = nonland, mana
  value at most 2; keepable = 2 to 4 lands and at least one early action),
- the exact percentages against the backend's hypergeometric calculation
  (opening_hands / role_in_hand in castability.py) — the frontend mirrors them, it does
  not estimate anything from the drawn hands,
- and the labelling guard: the surface names itself a starting-hand simulation that
  counts in no simulation result, and never calls an API or Math.random.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from fractions import Fraction
from math import comb
from pathlib import Path

import pytest

from commander_lab.studio import castability

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"


def _node_json(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [node, "-e", script],
        capture_output=True,
        text=True,
        check=True,
        cwd=STATIC,
    )
    return json.loads(done.stdout)


# A 99-card fixture library built like a deck: 36 lands, 20 early actions (mana value
# 1-2), 43 other cards, plus a commander entry that must never be drawn.
FIXTURE_JS = """
const CARDS = {};
for (let i = 0; i < 36; i++) CARDS['land' + i] = { card_id: 'land' + i, name: 'Land ' + i, type_line: 'Land', mana_value: 0 };
for (let i = 0; i < 20; i++) CARDS['early' + i] = { card_id: 'early' + i, name: 'Early ' + i, type_line: 'Instant', mana_value: 1 + (i % 2) };
for (let i = 0; i < 43; i++) CARDS['other' + i] = { card_id: 'other' + i, name: 'Other ' + i, type_line: 'Sorcery', mana_value: 3 + (i % 5) };
const ENTRIES = [{ card_id: 'cmd', quantity: 1, zone: 'commander' }];
for (const id of Object.keys(CARDS)) ENTRIES.push({ card_id: id, quantity: 1, zone: 'main' });
const cardFor = (id) => CARDS[id] || { card_id: 'cmd', name: 'Cmd', type_line: 'Creature', mana_value: 5 };
"""


def test_goldfish_library_matches_backend_construction() -> None:
    script = """
const G = require('./castability.js');
const entries = [
  { card_id: 'cmd', quantity: 1, zone: 'commander' },
  { card_id: 'dfc-land', quantity: 2, zone: 'main' },
  { card_id: 'dfc-back-land', quantity: 1, zone: 'main' },
  { card_id: 'mystery', quantity: 1, zone: 'main' },
  { card_id: 'cheap', quantity: 3, zone: 'main' },
];
const cards = {
  'dfc-land': { card_id: 'dfc-land', name: 'Front Land', type_line: 'Land // Creature', mana_value: 0 },
  'dfc-back-land': { card_id: 'dfc-back-land', name: 'Back Land', type_line: 'Creature // Land', mana_value: 2 },
  'mystery': { card_id: 'mystery', name: 'Mystery', type_line: 'Sorcery', mana_value: null },
  'cheap': { card_id: 'cheap', name: 'Cheap', type_line: 'Instant', mana_value: 2 },
};
const lib = G.goldfishLibrary(entries, (id) => cards[id]);
console.log(JSON.stringify(lib.map((c) => ({ id: c.card_id, land: c.is_land, early: G.goldfishIsEarly(c), mv: c.mana_value }))));
"""
    lib = _node_json(script)
    assert isinstance(lib, list)
    # Commander excluded, quantities expanded (2 + 1 + 1 + 3), stable order by card_id.
    assert [c["id"] for c in lib] == [
        "cheap",
        "cheap",
        "cheap",
        "dfc-back-land",
        "dfc-land",
        "dfc-land",
        "mystery",
    ]
    by_id = {c["id"]: c for c in lib}
    # Front-face rule of draw_sample_hand: "Land // Creature" is a land,
    # "Creature // Land" is not (its front face is not a land).
    assert by_id["dfc-land"]["land"] is True
    assert by_id["dfc-back-land"]["land"] is False
    # A land is never an early action; a nonland of mana value 2 is; unknown mana
    # value is not (the backend counts it as an ordinary other card).
    assert by_id["dfc-land"]["early"] is False
    assert by_id["cheap"]["early"] is True
    assert by_id["mystery"]["early"] is False
    assert by_id["mystery"]["mv"] is None


def test_goldfish_deal_is_deterministic_and_respects_quantities() -> None:
    script = f"""
const G = require('./castability.js');
{FIXTURE_JS}
const lib = G.goldfishLibrary(ENTRIES, cardFor);
const a = G.goldfishDeal(lib, 7, 0).order.map((c) => c.card_id);
const b = G.goldfishDeal(lib, 7, 0).order.map((c) => c.card_id);
const c = G.goldfishDeal(lib, 8, 0).order.map((c) => c.card_id);
const counts = {{}};
for (const id of a) counts[id] = (counts[id] || 0) + 1;
console.log(JSON.stringify({{ same: JSON.stringify(a) === JSON.stringify(b), differs: JSON.stringify(a) !== JSON.stringify(c),
  size: a.length, hand: a.slice(0, 7), maxCopies: Math.max(...Object.values(counts)), hasCommander: a.includes('cmd') }}));
"""
    out = _node_json(script)
    assert isinstance(out, dict)
    assert out["same"] is True  # same seed, same deal
    assert out["differs"] is True  # the seed actually drives the shuffle
    assert out["size"] == 99  # the whole library, commander excluded
    assert len(out["hand"]) == 7
    assert out["maxCopies"] == 1  # no physical copy is ever drawn twice
    assert out["hasCommander"] is False


def test_goldfish_mulligan_bottom_count_matches_sample_hand_model() -> None:
    script = f"""
const G = require('./castability.js');
{FIXTURE_JS}
const lib = G.goldfishLibrary(ENTRIES, cardFor);
const required = [0, 1, 2, 3, 4].map((m) => G.goldfishDeal(lib, 3, m).bottomRequired);
const deal = G.goldfishDeal(lib, 3, 3);
const kept = G.goldfishKept(deal.order, [0, 3]);
console.log(JSON.stringify({{ required, kept: kept.map((c) => c.card_id),
  expectedKept: deal.order.slice(0, 7).filter((_, i) => i !== 0 && i !== 3).map((c) => c.card_id) }}));
"""
    out = _node_json(script)
    assert isinstance(out, dict)
    # London mulligan with the free first Commander mulligan, as in draw_sample_hand:
    # bottom_required = max(0, mulligans - 1).
    assert out["required"] == [0, 0, 1, 2, 3]
    assert out["kept"] == out["expectedKept"]
    assert len(out["kept"]) == 5  # 7 drawn, 2 bottomed, 5 kept


def test_goldfish_hand_stats_use_backend_definitions() -> None:
    script = """
const G = require('./castability.js');
const mk = (land, mv) => ({ is_land: land, mana_value: mv });
const cases = {
  keepable: [mk(true, 0), mk(true, 0), mk(true, 0), mk(false, 1), mk(false, 4), mk(false, 5), mk(false, 6)],
  fiveLands: [mk(true, 0), mk(true, 0), mk(true, 0), mk(true, 0), mk(true, 0), mk(false, 1), mk(false, 4)],
  noEarly: [mk(true, 0), mk(true, 0), mk(true, 0), mk(false, 3), mk(false, 4), mk(false, 5), mk(false, 6)],
  oneLand: [mk(true, 0), mk(false, 1), mk(false, 2), mk(false, 3), mk(false, 4), mk(false, 5), mk(false, 6)],
  unknownMv: [mk(true, 0), mk(true, 0), mk(false, null), mk(false, null), mk(false, 4), mk(false, 5), mk(false, 6)],
};
const out = {};
for (const [name, cards] of Object.entries(cases)) out[name] = G.goldfishHandStats(cards);
console.log(JSON.stringify(out));
"""
    out = _node_json(script)
    assert isinstance(out, dict)
    assert out["keepable"] == {"cards": 7, "lands": 3, "early": 1, "keepable": True}
    assert out["fiveLands"]["keepable"] is False  # more than 4 lands is not keepable
    assert out["noEarly"] == {"cards": 7, "lands": 3, "early": 0, "keepable": False}
    assert out["oneLand"]["keepable"] is False  # fewer than 2 lands is not keepable
    # Unknown mana value counts as an ordinary card, never as an early action.
    assert out["unknownMv"] == {"cards": 7, "lands": 2, "early": 0, "keepable": False}


def test_goldfish_exact_values_match_backend_hypergeometrics() -> None:
    fixtures = [(36, 20, 43), (30, 15, 55), (10, 5, 15)]
    script = """
const G = require('./castability.js');
const fixtures = [[36, 20, 43], [30, 15, 55], [10, 5, 15]];
console.log(JSON.stringify(fixtures.map(([L, E, O]) => ({
  keep: G.goldfishKeepableShare(L, E, O),
  alo9: G.goldfishAtLeastOne(L + E + O, E, 9),
  alo10: G.goldfishAtLeastOne(L + E + O, E, 10),
  dist: G.goldfishLandDistribution(L + E + O, L, 7),
}))));
"""
    rows = _node_json(script)
    assert isinstance(rows, list)
    for (lands, early, other), js in zip(fixtures, rows, strict=True):
        total = lands + early + other
        # The backend rounds its shares to 4 decimals (_share); the frontend returns the
        # raw ratio, so round it the same way before comparing.
        assert round(js["keep"], 4) == castability.opening_hands(lands, early, other)["p_keepable"]
        assert round(js["alo9"], 4) == castability.role_in_hand(total, early, 9)["p_at_least_1"]
        assert round(js["alo10"], 4) == castability.role_in_hand(total, early, 10)["p_at_least_1"]
        expected_dist = [
            round(float(Fraction(comb(lands, k) * comb(total - lands, 7 - k), comb(total, 7))), 4)
            for k in range(8)
        ]
        assert [round(v, 4) for v in js["dist"]] == expected_dist
        assert sum(js["dist"]) == pytest.approx(1.0)


def test_goldfish_series_is_deterministic_and_descriptive() -> None:
    script = f"""
const G = require('./castability.js');
{FIXTURE_JS}
const lib = G.goldfishLibrary(ENTRIES, cardFor);
const slim = (s) => ({{ landDist: s.landDist, keepable: s.keepable, earlyByTurn2: s.earlyByTurn2,
  earlyByTurn3: s.earlyByTurn3, count: s.count,
  hands: s.hands.map((hh) => ({{ lands: hh.stats.lands, early: hh.stats.early, keepable: hh.stats.keepable,
    by2: hh.earlyByTurn2, by3: hh.earlyByTurn3, names: hh.names }})) }});
const a = slim(G.goldfishSeries(lib, 42));
const b = slim(G.goldfishSeries(lib, 42));
console.log(JSON.stringify({{ a, same: JSON.stringify(a) === JSON.stringify(b) }}));
"""
    out = _node_json(script)
    assert isinstance(out, dict)
    assert out["same"] is True  # same seed, same series
    series = out["a"]
    assert series["count"] == 10 and len(series["hands"]) == 10
    # The aggregate describes exactly the 10 drawn hands, nothing else.
    assert sum(series["landDist"].values()) == 10
    assert series["keepable"] == sum(1 for hh in series["hands"] if hh["keepable"])
    assert series["earlyByTurn2"] == sum(1 for hh in series["hands"] if hh["by2"])
    assert series["earlyByTurn3"] == sum(1 for hh in series["hands"] if hh["by3"])
    for hand in series["hands"]:
        assert len(hand["names"]) == 7
        assert hand["lands"] == sum(1 for n in hand["names"] if n.startswith("Land "))
        # Seeing more cards can only grow the early-action flag (9 cards, then 10).
        assert hand["by3"] >= hand["by2"]
        if hand["early"] > 0:
            assert hand["by2"] is True  # an early action in the 7 is seen by turn 2


def test_goldfish_surface_is_labelled_and_client_side_only() -> None:
    js = (STATIC / "castability.js").read_text(encoding="utf-8")
    assert "Starting-hand simulation — not a game, counts in no simulation result" in js
    assert 'id: "goldfish-section"' in js
    assert "renderGoldfish" in js
    goldfish_code = js[js.index("// ---------- Goldfish-Light") :]
    # The goldfish never calls an API and never uses unseeded randomness: every draw
    # comes from the seeded shuffle over the local deck list.
    assert "deps.api" not in goldfish_code
    assert "Math.random" not in goldfish_code
    assert "/api/sample-hand" not in goldfish_code
    # app.js hands the surface the pool-card lookup and the card-image helper.
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "card: (cardId) => state.byId.get(cardId)" in app
    assert "cardImageUrl," in app
    # The fan styles exist and stay scoped to the build studio (build.css contract).
    css = (STATIC / "build.css").read_text(encoding="utf-8")
    assert "body.build-studio .goldfish-fan" in css
    assert "body.build-studio .goldfish-card" in css


def test_goldfish_exact_values_pin_independent_reference_decks() -> None:
    """Parity pin (review finding): the land distribution, the early-action chance by turn 2
    and 3 and the keepable share are re-derived here with exact integer arithmetic
    (math.comb), independent of both the JS and castability.py, for 99-card decks with 36,
    40 and 44 lands and a 7-card hand. Tolerance 1e-9, no rounding."""
    fixtures = [(36, 20, 43), (40, 18, 41), (44, 16, 39)]
    script = f"""
const G = require('./castability.js');
const fixtures = {json.dumps(fixtures)};
console.log(JSON.stringify(fixtures.map(([L, E, O]) => ({{
  keep: G.goldfishKeepableShare(L, E, O),
  alo9: G.goldfishAtLeastOne(L + E + O, E, 9),
  alo10: G.goldfishAtLeastOne(L + E + O, E, 10),
  dist: G.goldfishLandDistribution(L + E + O, L, 7),
}}))));
"""
    rows = _node_json(script)
    assert isinstance(rows, list)
    for (lands, early, other), js in zip(fixtures, rows, strict=True):
        total = lands + early + other
        assert total == 99

        def at_least_one(draws: int, role: int = early, size: int = total) -> float:
            return float(1 - Fraction(comb(size - role, draws), comb(size, draws)))

        expected_dist = [
            float(Fraction(comb(lands, k) * comb(total - lands, 7 - k), comb(total, 7)))
            for k in range(8)
        ]
        keep = sum(
            Fraction(
                comb(lands, k) * (comb(early + other, 7 - k) - comb(other, 7 - k)),
                comb(total, 7),
            )
            for k in (2, 3, 4)
        )
        assert js["dist"] == pytest.approx(expected_dist, abs=1e-9)
        assert js["alo9"] == pytest.approx(at_least_one(9), abs=1e-9)
        assert js["alo10"] == pytest.approx(at_least_one(10), abs=1e-9)
        assert js["keep"] == pytest.approx(float(keep), abs=1e-9)
        assert sum(js["dist"]) == pytest.approx(1.0, abs=1e-9)


def _goldfish_css_rules() -> list[tuple[str, str]]:
    css = (STATIC / "build.css").read_text(encoding="utf-8")
    rules = []
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if "goldfish" in selector:
            rules.append((" ".join(selector.split()), " ".join(body.split())))
    return rules


def test_goldfish_layout_never_clips_or_overlaps_in_the_narrow_rail() -> None:
    """The #2013 right rail is about 386 px wide and #deck-body only 257 px high with the
    collapsed #2008 strip. The fan therefore is one non-wrapping row that scrolls
    horizontally inside the goldfish box (no negative margins, no rotation), the box has its
    own max-height with an internal scroll, and the controls wrap as whole buttons."""
    rules = _goldfish_css_rules()
    assert rules, "goldfish CSS rules are missing"
    for selector, body in rules:
        assert not re.search(r"margin[a-z-]*\s*:[^;]*(?<![\w.])-\s*\d", body), (
            f"negative margin in goldfish rule {selector!r}"
        )
        assert "rotate(" not in body, f"rotation in goldfish rule {selector!r}"
    by_selector = {selector: body for selector, body in rules}

    def rule(suffix: str) -> str:
        found = [body for selector, body in by_selector.items() if selector.endswith(suffix)]
        assert found, f"no rule for {suffix}"
        return found[0]

    fan = rule(".goldfish-fan")
    assert "flex-wrap: nowrap" in fan
    assert "overflow-x: auto" in fan
    assert "scroll-snap-type" in fan
    card = rule(".goldfish-card")
    assert "flex: 0 0" in card and "scroll-snap-align" in card
    box = rule(".goldfish-box")
    assert "max-height" in box and "overflow-y: auto" in box
    assert "min-width: 0" in box
    controls = rule(".goldfish-controls")
    assert "flex-wrap: wrap" in controls
    buttons = rule(".goldfish-controls button")
    assert re.search(r"min-height:\s*(2[4-9]|[3-9]\d)px", buttons)
    assert "white-space: nowrap" in buttons
    js = (STATIC / "castability.js").read_text(encoding="utf-8")
    assert 'class: "goldfish-box"' in js
    assert 'class: "goldfish-controls"' in js


def test_goldfish_strings_are_english_and_keep_the_pinned_label() -> None:
    js = (STATIC / "castability.js").read_text(encoding="utf-8")
    goldfish_code = js[js.index("// ---------- Goldfish-Light") :]
    # The fixed label stays verbatim (issue and test pin it) and gets an English explanation.
    assert (
        'const GOLDFISH_LABEL = "Starting-hand simulation — not a game, counts in no simulation result";'
        in js
    )
    assert "This exercise is not a game and is not included in simulation results." in goldfish_code
    assert (
        "Sample hand and Goldfish draw independently. The same seed gives a different hand in each exercise."
        in goldfish_code
    )
    for english in (
        "New hand",
        "Turn 4 reached",
        "Draw 10 hands",
        "Early play",
        "Put on bottom",
        "Bottom of library",
        "Kept hand",
        "Ten drawn hands",
        "Add cards to the deck list",
        "Exact for this deck",
        "Exact values",
        "The counts describe",
        "Cards are drawn",
        "No image loaded",
        '"Keep"',
    ):
        assert english in goldfish_code, english
    # Numbers go through StudioUI.num / StudioUI.pct only, never toFixed or raw template numbers.
    assert ".toFixed(" not in goldfish_code
