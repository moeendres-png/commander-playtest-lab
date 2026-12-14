"""Chulane diagnostics (Refs #2310): synthetic scope, coverage, mana, mechanisms.

All cards are invented fixtures. The store is a minimal synthetic database with
the tables the reader touches, plus rating/usage/simulation tables that must
never influence the payload.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import sqlite3
from fractions import Fraction
from math import comb
from pathlib import Path

import pytest

from commander_lab.studio import castability, number_contract
from commander_lab.studio import chulane_diagnostics as diag
from commander_lab.studio.decks import RevisionCard, deck_hash
from commander_lab.studio.store import SCHEMA_VERSION

CHULANE = "Chulane, Teller of Tales"

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE deck (deck_id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE deck_revision (
    revision_id TEXT PRIMARY KEY, deck_id TEXT NOT NULL, parent_revision_id TEXT,
    deck_hash TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', source_id TEXT,
    created_at TEXT NOT NULL);
CREATE TABLE deck_revision_card (
    revision_id TEXT NOT NULL, card_id TEXT NOT NULL, zone TEXT NOT NULL,
    quantity INTEGER NOT NULL, PRIMARY KEY (revision_id, card_id, zone));
CREATE TABLE deck_branch (
    deck_id TEXT NOT NULL, branch TEXT NOT NULL, revision_id TEXT NOT NULL,
    PRIMARY KEY (deck_id, branch));
CREATE TABLE deck_draft (
    deck_id TEXT NOT NULL, branch TEXT NOT NULL, cards TEXT NOT NULL,
    base_revision_id TEXT, updated_at TEXT NOT NULL, PRIMARY KEY (deck_id, branch));
CREATE TABLE card (
    card_id TEXT PRIMARY KEY, oracle_id TEXT, oracle_name TEXT NOT NULL,
    color_identity TEXT NOT NULL, mana_cost TEXT, mana_value REAL, type_line TEXT,
    oracle_text TEXT, is_basic_land INTEGER NOT NULL DEFAULT 0,
    commander_legal INTEGER, source_id TEXT NOT NULL DEFAULT 'fixture');
CREATE TABLE scryfall_card (
    oracle_id TEXT PRIMARY KEY, name TEXT NOT NULL, front_name TEXT NOT NULL,
    layout TEXT NOT NULL DEFAULT 'normal', mana_cost TEXT, mana_value REAL,
    type_line TEXT, oracle_text TEXT, color_identity TEXT NOT NULL DEFAULT '',
    commander_legality TEXT NOT NULL DEFAULT 'legal', produced_mana TEXT,
    game_changer INTEGER);
CREATE TABLE card_mark (card_id TEXT PRIMARY KEY, excluded INTEGER NOT NULL);
CREATE TABLE inventory (
    card_id TEXT PRIMARY KEY, available_lower_bound INTEGER NOT NULL,
    reserved INTEGER NOT NULL DEFAULT 0, owned_lower_bound INTEGER NOT NULL DEFAULT 99);
CREATE TABLE card_role (oracle_id TEXT NOT NULL, role TEXT NOT NULL,
    source_id TEXT NOT NULL DEFAULT 'fixture', PRIMARY KEY (oracle_id, role));
CREATE TABLE rating_fixture (card_id TEXT PRIMARY KEY, score REAL);
CREATE TABLE usage_fixture (card_id TEXT PRIMARY KEY, inclusion REAL);
CREATE TABLE simulation_fixture (card_id TEXT PRIMARY KEY, win_rate REAL);
CREATE VIEW card_fact AS
SELECT c.card_id, c.oracle_name, COALESCE(s.oracle_id, c.oracle_id) AS oracle_id,
       c.oracle_name AS engine_name,
       COALESCE(s.color_identity, c.color_identity) AS color_identity,
       COALESCE(s.mana_cost, c.mana_cost) AS mana_cost,
       COALESCE(s.mana_value, c.mana_value) AS mana_value,
       COALESCE(s.type_line, c.type_line) AS type_line,
       COALESCE(s.oracle_text, c.oracle_text) AS oracle_text,
       c.is_basic_land,
       CASE WHEN s.oracle_id IS NULL THEN c.commander_legal
            WHEN s.commander_legality = 'legal' THEN 1 ELSE 0 END AS commander_legal,
       CASE WHEN s.oracle_id IS NULL THEN 'workbook' ELSE 'scryfall' END AS fact_source,
       s.layout, s.produced_mana, s.game_changer
FROM card c LEFT JOIN scryfall_card s ON s.oracle_id = c.oracle_id;
"""

# card_id, name, identity, cost, mv, type, text, basic, produced
_CARDS = [
    (
        "cmd",
        CHULANE,
        "GWU",
        "{2}{G}{W}{U}",
        5,
        "Legendary Creature — Human Druid",
        "Whenever you cast a creature spell, draw a card. Then you may put a land card "
        "from your hand onto the battlefield.",
        0,
        "",
    ),
    ("forest", "Fixture Forest", "G", "", 0, "Basic Land — Forest", "", 1, "G"),
    ("island", "Fixture Island", "U", "", 0, "Basic Land — Island", "", 1, "U"),
    ("plains", "Fixture Plains", "W", "", 0, "Basic Land — Plains", "", 1, "W"),
    (
        "etb",
        "Fixture Whisperer",
        "G",
        "{3}{G}",
        4,
        "Creature — Elf Druid",
        "Whenever another nontoken creature you control enters, draw a card.",
        0,
        "",
    ),
    (
        "blink",
        "Fixture Flicker",
        "W",
        "{1}{W}",
        2,
        "Instant",
        "Exile target creature you control, then return it to the battlefield.",
        0,
        "",
    ),
    (
        "landfall",
        "Fixture Landfaller",
        "G",
        "{2}{G}",
        3,
        "Creature — Elemental",
        "Landfall — Whenever a land you control enters, you gain 2 life.",
        0,
        "",
    ),
    (
        "ramp_hand",
        "Fixture Survey",
        "G",
        "{1}{G}",
        2,
        "Sorcery",
        "Search your library for a basic land card, put it into your hand, then shuffle.",
        0,
        "",
    ),
    (
        "ramp_bf",
        "Fixture Growth",
        "G",
        "{1}{G}",
        2,
        "Sorcery",
        "Search your library for a basic land card, put it onto the battlefield tapped, "
        "then shuffle.",
        0,
        "",
    ),
    (
        "hexproof",
        "Fixture Veil",
        "W",
        "{1}{W}",
        2,
        "Enchantment",
        "Creatures you control have hexproof.",
        0,
        "",
    ),
    (
        "indestructible",
        "Fixture Aegis",
        "W",
        "{2}{W}",
        3,
        "Enchantment",
        "Creatures you control have indestructible.",
        0,
        "",
    ),
    (
        "capped",
        "Fixture Archivist",
        "U",
        "{2}{U}",
        3,
        "Creature — Wizard",
        "Whenever you cast a creature spell, draw a card. This ability triggers only "
        "once each turn.",
        0,
        "",
    ),
    (
        "bounce",
        "Fixture Recall",
        "U",
        "{U}",
        1,
        "Instant",
        "Return target creature you control to its owner's hand.",
        0,
        "",
    ),
    (
        "recursion",
        "Fixture Regrowth",
        "G",
        "{1}{G}",
        2,
        "Sorcery",
        "Return target card from your graveyard to your hand.",
        0,
        "",
    ),
    ("untap", "Fixture Untap", "U", "{1}{U}", 2, "Instant", "Untap target permanent.", 0, ""),
    (
        "token",
        "Fixture Sower",
        "G",
        "{2}{G}",
        3,
        "Creature — Druid",
        "When this creature enters, create a 1/1 green Saproling creature token.",
        0,
        "",
    ),
    ("filler", "Fixture Bear", "G", "{1}{G}", 2, "Creature — Bear", "", 0, ""),
    (
        "other_cmd",
        "Fixture Other Commander",
        "G",
        "{2}{G}",
        3,
        "Legendary Creature — Elf",
        "Whenever you cast a creature spell, draw a card.",
        0,
        "",
    ),
]


def _deck_entries(extra_unresolved: bool = False) -> list[tuple[str, str, int]]:
    entries = [("commander", "cmd", 1)]
    entries += [("main", "forest", 20), ("main", "island", 10), ("main", "plains", 8)]
    singles = [card[0] for card in _CARDS[4:-2]]
    entries += [("main", card_id, 1) for card_id in singles]
    filler = 100 - sum(qty for _, _, qty in entries)
    entries.append(("main", "filler", filler))
    merged: dict[tuple[str, str], int] = {}
    for zone, card_id, qty in entries:
        merged[(zone, card_id)] = merged.get((zone, card_id), 0) + qty
    out = [(zone, card_id, qty) for (zone, card_id), qty in sorted(merged.items())]
    if extra_unresolved:
        out.append(("main", "missing-card", 1))
    return out


def _make_store(tmp_path: Path, *, extra_unresolved: bool = False) -> Path:
    folder = tmp_path / "studio"
    folder.mkdir()
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.executescript(_SCHEMA)
    db.execute("INSERT INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    for card_id, name, identity, cost, mv, type_line, text, basic, produced in _CARDS:
        oracle_id = f"oracle-{card_id}"
        db.execute(
            "INSERT INTO card VALUES (?,?,?,?,?,?,?,?,?,1,'fixture')",
            (card_id, oracle_id, name, identity, cost, mv, type_line, text, basic),
        )
        db.execute(
            "INSERT INTO scryfall_card (oracle_id, name, front_name, mana_cost, "
            "mana_value, type_line, oracle_text, color_identity, produced_mana, "
            "game_changer) VALUES (?,?,?,?,?,?,?,?,?,0)",
            (oracle_id, name, name, cost, mv, type_line, text, identity, produced),
        )
        db.execute("INSERT INTO inventory VALUES (?, 99, 0, 99)", (card_id,))
        db.execute("INSERT INTO rating_fixture VALUES (?, 50.0)", (card_id,))
        db.execute("INSERT INTO usage_fixture VALUES (?, 0.5)", (card_id,))
        db.execute("INSERT INTO simulation_fixture VALUES (?, 0.5)", (card_id,))
    db.execute("INSERT INTO card_role VALUES ('oracle-etb', 'card_draw', 'fixture')")
    db.execute("INSERT INTO card_role VALUES ('oracle-landfall', 'landfall', 'fixture')")
    entries = _deck_entries(extra_unresolved)
    digest = deck_hash(RevisionCard(card_id, qty, zone) for zone, card_id, qty in entries)
    db.execute("INSERT INTO deck VALUES ('deck1', 'Fixture', '2026-01-01T00:00:00Z')")
    db.execute(
        "INSERT INTO deck_revision VALUES ('rev1', 'deck1', NULL, ?, '', NULL, "
        "'2026-01-01T00:00:00Z')",
        (digest,),
    )
    db.executemany(
        "INSERT INTO deck_revision_card VALUES ('rev1', ?, ?, ?)",
        [(card_id, zone, qty) for zone, card_id, qty in entries],
    )
    db.execute("INSERT INTO deck_branch VALUES ('deck1', 'main', 'rev1')")
    draft = [{"card_id": card_id, "zone": zone, "quantity": qty} for zone, card_id, qty in entries]
    db.execute(
        "INSERT INTO deck_draft VALUES ('deck1', 'main', ?, 'rev1', 'stamp-1')",
        (json.dumps(draft),),
    )
    db.commit()
    db.close()
    return folder


def _revision(**overrides: object) -> diag.ScopeRequest:
    fields: dict[str, object] = {
        "kind": "revision",
        "deck_id": "deck1",
        "branch": "main",
        "revision_id": "rev1",
    }
    fields.update(overrides)
    return diag.ScopeRequest(**fields)  # type: ignore[arg-type]


def test_coverage_first_and_complete_payload(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    payload = diag.diagnose(folder, _revision())
    assert list(payload)[:2] == ["schema", "coverage"]
    assert payload["schema"] == "studio-chulane-diagnostics-1"
    coverage = payload["coverage"]
    assert coverage["total_copies"] == 100
    assert coverage["resolved_copies"] == 100
    assert coverage["unresolved_copies"] == 0
    assert coverage["complete"] is True
    assert payload["scope"] == {
        "kind": "revision",
        "deck_id": "deck1",
        "branch": "main",
        "revision_id": "rev1",
        "draft_stamp": None,
        "expected_hash": None,
    }
    assert payload["mana"]["lands"] == 38
    assert [entry["opponents"] for entry in payload["table_sizes"]] == [5, 6, 7]
    tax = payload["mana"]["commander_tax"]["facts"]
    assert [fact["cost"] for fact in tax] == ["{2}{G}{W}{U}", "{4}{G}{W}{U}", "{6}{G}{W}{U}"]


def test_unresolved_slot_kept_and_dependent_totals_null(tmp_path: Path) -> None:
    folder = _make_store(tmp_path, extra_unresolved=True)
    payload = diag.diagnose(folder, _revision())
    coverage = payload["coverage"]
    assert (
        coverage["total_copies"],
        coverage["resolved_copies"],
        coverage["unresolved_copies"],
    ) == (101, 100, 1)
    assert coverage["complete"] is False
    assert coverage["unresolved_slots"] == [
        {"card_id": "missing-card", "zone": "main", "quantity": 1}
    ]
    assert payload["mana"]["lands"] is None
    assert payload["mana"]["colours"] is None
    assert all(cell["p_at_least"] is None for cell in payload["mana"]["land_drops"])
    assert all(row["positive_copies"] is None for row in payload["engine"])
    assert all(cell["positive_copies"] is None for cell in payload["protection"])
    assert payload["integrity"]["bracket_facts"]["game_changers"]["count"] is None
    assert all(number["wert"] is None for number in payload["numbers"])


def test_stale_hash_draft_and_unknown_scope(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(folder, _revision(expected_hash="0" * 64))
    assert refused.value.code == "stale_scope"
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(folder, _revision(revision_id="rev-other"))
    assert refused.value.code == "unknown_scope"
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(folder, _revision(deck_id="nope"))
    assert refused.value.code == "unknown_scope"
    draft = diag.ScopeRequest(
        kind="draft",
        deck_id="deck1",
        branch="main",
        revision_id="rev1",
        draft_stamp="stamp-1",
    )
    snapshot = diag.resolve_snapshot(folder, draft)
    assert snapshot["coverage"]["total_copies"] == 100
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(
            folder,
            diag.ScopeRequest(
                kind="draft",
                deck_id="deck1",
                branch="main",
                revision_id="rev1",
                draft_stamp="stamp-old",
            ),
        )
    assert refused.value.code == "stale_scope"
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(tmp_path / "missing", _revision())
    assert refused.value.code == "store_unavailable"


def test_commander_mismatch(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("UPDATE deck_revision_card SET card_id = 'other_cmd' WHERE zone = 'commander'")
    db.commit()
    db.close()
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(folder, _revision())
    assert refused.value.code == "commander_mismatch"


def test_read_only_database_unchanged(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    path = folder / "studio.sqlite3"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    diag.diagnose(folder, _revision())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert not list(folder.glob("*-wal")) and not list(folder.glob("*-journal"))


_FORBIDDEN = {
    "score",
    "rating",
    "ratings",
    "usage",
    "inclusion",
    "price",
    "prices",
    "simulation",
    "simulated",
    "win_rate",
    "tier",
    "rank",
    "swap",
    "suggestion",
}


def _keys(payload: object) -> set[str]:
    found: set[str] = set()
    if isinstance(payload, dict):
        for key, value in payload.items():
            found.add(str(key).lower())
            found |= _keys(value)
    elif isinstance(payload, list):
        for item in payload:
            found |= _keys(item)
    return found


def test_isolation_from_rating_usage_simulation(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    before = diag.diagnose(folder, _revision())
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("UPDATE rating_fixture SET score = 99.0")
    db.execute("UPDATE usage_fixture SET inclusion = 0.99")
    db.execute("UPDATE simulation_fixture SET win_rate = 0.99")
    db.commit()
    db.close()
    after = diag.diagnose(folder, _revision())
    assert before == after
    assert not (_keys(after) & _FORBIDDEN)
    assert set(after) <= {
        "schema",
        "coverage",
        "scope",
        "deck_hash",
        "fact_fingerprint",
        "roles_fingerprint",
        "registry",
        "integrity",
        "mana",
        "numbers",
        "engine",
        "ramp_options",
        "protection",
        "recovery",
        "table_sizes",
        "finite_finishers",
        "hints",
        "hints_note_en",
        "hints_note_de",
        "method_en",
        "method_de",
        "compare",
    }


def test_mana_brute_force_small() -> None:
    # at_least_lands against explicit enumeration of a 12-card library.
    library = ["L"] * 5 + ["X"] * 7
    for draws, minimum in [(7, 3), (8, 4), (9, 2)]:
        hands = list(itertools.combinations(range(12), draws))
        hits = sum(
            1 for hand in hands if sum(1 for index in hand if library[index] == "L") >= minimum
        )
        exact = castability.at_least_lands(12, 5, draws, minimum)
        assert exact == Fraction(hits, len(hands))
        assert exact == Fraction(
            sum(
                comb(5, held) * comb(7, draws - held) for held in range(minimum, min(5, draws) + 1)
            ),
            comb(12, draws),
        )
    # colour_probability against enumeration: groups G x3, U x2, colourless x1,
    # 6 nonland; need G+U by turn 3 (10 seen, at least 3 lands).
    cards = [frozenset("G")] * 3 + [frozenset("U")] * 2 + [frozenset()] + [None] * 6
    hands = list(itertools.combinations(range(12), 10))
    with_lands = with_both = 0
    for hand in hands:
        lands = [cards[index] for index in hand if cards[index] is not None]
        if len(lands) >= 3:
            with_lands += 1
            if any("G" in land for land in lands) and any("U" in land for land in lands):
                with_both += 1
    result = castability.colour_probability(
        [(frozenset("G"), 3), (frozenset("U"), 2), (frozenset(), 1)],
        6,
        {"G": 1, "U": 1},
        3,
    )
    assert result["p_colours_given_lands"] == round(with_both / with_lands, 4)
    assert result["p_on_curve"] == round(with_both / len(hands), 4)


def test_mechanism_negative_examples(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    payload = diag.diagnose(folder, _revision())
    rows = {row["id"]: row for row in payload["engine"]}
    positive = {row_id: {card["card_id"] for card in row["cards"]} for row_id, row in rows.items()}
    # ETB draw is not a cast trigger; blink is not a cast trigger either.
    assert "etb" not in positive["creature_cast_trigger"]
    assert "etb" in positive["creature_etb_draw"]
    assert "blink" not in positive["creature_cast_trigger"]
    assert "blink" in positive["blink"]
    assert "token" not in positive["creature_cast_trigger"]
    # Landfall is not an extra drop; ramp to hand is not ramp to battlefield.
    assert "landfall" in positive["landfall_trigger"]
    assert "landfall" not in positive["extra_land_drop"]
    assert "ramp_hand" in positive["ramp_to_hand"]
    assert "ramp_hand" not in positive["ramp_to_battlefield"]
    assert "ramp_bf" in positive["ramp_to_battlefield"]
    assert "ramp_bf" not in positive["ramp_to_hand"]
    # Once-per-turn draw stays separate from repeatable draw rows' timing note.
    assert "capped" in positive["draw_once_per_turn"]
    assert "capped" not in positive["draw_repeatable"]
    assert rows["draw_once_per_turn"]["timing_en"] != rows["draw_repeatable"]["timing_en"]
    # Tri-state: assessed copies cover the main deck, positives carry digests.
    for row in rows.values():
        assert row["assessed_copies"] + row["unassessed_copies"] == row["total_copies"]
        for card in row["cards"]:
            assert card["status"] == "positive"
            assert card["text_digest"] and card["mechanism_digest"]
    # Hints never promote: the role hint for etb exists, status stays pattern-based.
    hints = {(hint["card_id"], hint["source"]) for hint in payload["hints"]}
    assert ("etb", "role") in hints


def test_protection_matrix_non_equivalences(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    payload = diag.diagnose(folder, _revision())
    cells = {cell["effect"]: cell for cell in payload["protection"]}
    assert "hexproof" in {card["card_id"] for card in cells["hexproof"]["cards"]}
    assert "wipe" in cells["hexproof"]["not_en"]
    assert "sacrifice" in cells["hexproof"]["not_en"]
    assert "exile" in cells["indestructible"]["not_en"]
    assert "sacrifice" in cells["indestructible"]["not_en"]
    for cell in cells.values():
        assert cell["object_en"] and cell["timing"] in {
            "as_printed",
            "activated",
            "triggered",
            "instant",
        }


def test_number_contract_exact(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    payload = diag.diagnose(folder, _revision())
    assert payload["numbers"]
    for number in payload["numbers"]:
        assert number_contract.check(number) == []
        assert number["klasse"] == number_contract.EXAKT
    land_drops = payload["mana"]["land_drops"]
    assert [(cell["turn"], cell["draws"]) for cell in land_drops] == [
        (1, 8),
        (2, 9),
        (3, 10),
        (4, 11),
        (5, 12),
    ]


def test_compare_identical_and_delta(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    snapshot = diag.resolve_snapshot(folder, _revision())
    same = diag.compare(snapshot, snapshot)
    assert same == {"slot_deltas": [], "manabase_delta": {}, "identical": True}
    # B: one Forest becomes an Island (still complete, different hash).
    db = sqlite3.connect(folder / "studio.sqlite3")
    entries = [
        (zone, card_id, qty - 1 if card_id == "forest" else qty + 1 if card_id == "island" else qty)
        for zone, card_id, qty in _deck_entries()
    ]
    digest = deck_hash(RevisionCard(card_id, qty, zone) for zone, card_id, qty in entries)
    db.execute(
        "INSERT INTO deck_revision VALUES ('rev2', 'deck1', 'rev1', ?, '', NULL, "
        "'2026-01-02T00:00:00Z')",
        (digest,),
    )
    db.executemany(
        "INSERT INTO deck_revision_card VALUES ('rev2', ?, ?, ?)",
        [(card_id, zone, qty) for zone, card_id, qty in entries],
    )
    db.execute("UPDATE deck_branch SET revision_id = 'rev2'")
    db.commit()
    db.close()
    other = diag.resolve_snapshot(folder, _revision(revision_id="rev2"))
    result = diag.compare(snapshot, other)
    assert result["identical"] is False
    assert {delta["card_id"]: delta["delta"] for delta in result["slot_deltas"]} == {
        "forest": -1,
        "island": 1,
    }
    assert result["manabase_delta"]["lands"] == 0
    assert result["manabase_delta"]["land_sources"] == {"G": -1, "W": 0, "U": 1}
    # Incomplete side: manabase delta unknown with reason, never 0.
    incomplete = json.loads(json.dumps(other))
    incomplete["coverage"]["complete"] = False
    incomplete["deck_hash"] = "f" * 64
    unknown = diag.compare(snapshot, incomplete)
    assert unknown["manabase_delta"]["lands"] is None
    assert unknown["manabase_delta"]["reason"] == "coverage_incomplete"


def test_route_scope_echo_and_errors(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    folder = _make_store(tmp_path)
    client = TestClient(create_app(folder))
    headers = {"x-studio": "1", "host": "127.0.0.1"}
    body = {
        "kind": "revision",
        "deck_id": "deck1",
        "branch": "main",
        "revision_id": "rev1",
    }
    response = client.post("/api/chulane-diagnostics", json=body, headers=headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert list(payload)[:2] == ["schema", "coverage"]
    assert payload["scope"]["revision_id"] == "rev1"
    stale = client.post(
        "/api/chulane-diagnostics",
        json={**body, "expected_hash": "0" * 64},
        headers=headers,
    )
    assert stale.status_code == 409
    unknown = client.post(
        "/api/chulane-diagnostics",
        json={**body, "deck_id": "nope"},
        headers=headers,
    )
    assert unknown.status_code == 404
    extra = client.post(
        "/api/chulane-diagnostics",
        json={**body, "surprise": True},
        headers=headers,
    )
    assert extra.status_code == 422
    draft = client.post(
        "/api/chulane-diagnostics",
        json={
            "kind": "draft",
            "deck_id": "deck1",
            "branch": "main",
            "revision_id": "rev1",
            "draft_stamp": "stamp-old",
        },
        headers=headers,
    )
    assert draft.status_code == 409


def test_unknown_type_is_neither_land_nor_nonland(tmp_path: Path) -> None:
    # PR1 unknown semantics: a resolved card without a type line must not be
    # counted as a nonland in the curve, and exact land figures are unknown.
    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("UPDATE card SET type_line = '' WHERE card_id = 'filler'")
    db.execute("UPDATE scryfall_card SET type_line = '' WHERE oracle_id = 'oracle-filler'")
    db.commit()
    db.close()
    payload = diag.diagnose(folder, _revision())
    mana = payload["mana"]
    assert mana["unknown_type"] > 0
    assert mana["complete"] is False
    assert mana["lands"] is None and mana["nonland"] is None
    assert mana["curve"]["unknown_type"] == mana["unknown_type"]
    assert sum(mana["curve"]["known"].values()) + mana["curve"]["unknown"] < 62
    assert all(cell["p_at_least"] is None for cell in mana["land_drops"])


def _mana_fixture_slots() -> list[dict[str, object]]:
    return [
        {
            "card_id": "forest",
            "zone": "main",
            "quantity": 6,
            "resolved": True,
            "type_line": "Basic Land — Forest",
            "is_basic_land": True,
            "produced_mana": "G",
            "oracle_text": "{T}: Add {G}.",
        },
        {
            "card_id": "island",
            "zone": "main",
            "quantity": 2,
            "resolved": True,
            "type_line": "Basic Land — Island",
            "is_basic_land": True,
            "produced_mana": "U",
            "oracle_text": "{T}: Add {U}.",
        },
        {
            "card_id": "fixture",
            "zone": "main",
            "quantity": 10,
            "resolved": True,
            "type_line": "Creature — Human",
            "mana_cost": "{1}{G}",
            "mana_value": 2,
        },
        {
            "card_id": "cmd",
            "zone": "commander",
            "quantity": 1,
            "resolved": True,
            "type_line": "Legendary Creature — Human Druid",
            "mana_cost": "{2}{G}{W}{U}",
            "color_identity": "GWU",
        },
    ]


def _first_mana_requirement(mana: dict[str, object]) -> dict[str, object]:
    first = next(row for row in mana["colour_requirements"] if row["requirement"] == "G")
    return first["turns"][0]


@pytest.mark.parametrize(
    ("oracle_text", "produced"),
    [
        (None, None),
        (
            "{T}, Sacrifice this land: Search your library for a basic land card, "
            "put it onto the battlefield tapped, then shuffle.",
            "",
        ),
    ],
)
def test_mana_sources_are_unknown_when_a_land_is_unknown_or_search_only(
    oracle_text: str | None, produced: str | None
) -> None:
    base = _mana_fixture_slots()
    known, _known_numbers = diag._mana(base, True, "known")
    land = {
        "card_id": "new-land",
        "zone": "main",
        "quantity": 1,
        "resolved": True,
        "type_line": "Land",
        "produced_mana": produced,
        "oracle_text": oracle_text,
    }
    mana, numbers = diag._mana([*base, land], True, "variable")
    assert known["lands"] == 8
    assert _first_mana_requirement(known)["sources"] == {"G": 6}
    assert _first_mana_requirement(known)["p_on_curve"] > 0
    assert mana["lands"] == 9
    assert mana["total_pips"] == 10
    assert mana["land_drops"][0]["p_at_least"] > 0
    assert _first_mana_requirement(mana)["sources"] == {"G": None}
    assert _first_mana_requirement(mana)["p_on_curve"] is None
    assert all(
        number["wert"] is None
        for number in numbers
        if str(number["id"]).startswith("chulane_colours_")
    )


def test_known_no_cost_and_unknown_cost_do_not_share_zero() -> None:
    base = _mana_fixture_slots()
    known_zero = [
        slot | {"mana_cost": ""} if slot["card_id"] == "fixture" else slot for slot in base
    ]
    missing = [
        slot | {"mana_cost": None} if slot["card_id"] == "fixture" else slot for slot in base
    ]
    observed, _ = diag._mana(known_zero, True, "zero")
    unknown, _ = diag._mana(missing, True, "unknown")
    assert observed["total_pips"] == 0
    assert unknown["total_pips"] is None
    assert unknown["lands"] == 8
    assert _first_mana_requirement(unknown)["sources"] == {"G": 6}
    assert unknown["commander_pips"] == {"G": 1, "W": 1, "U": 1}


def test_compare_identity_binds_facts_and_roles_and_reports_unknown_deltas() -> None:
    slots = _mana_fixture_slots()
    base = {
        "deck_hash": "same",
        "fact_fingerprint": "facts-a",
        "roles_fingerprint": "roles-a",
        "coverage": {"complete": True},
        "slots": slots,
    }
    assert diag.compare(base, base) == {"slot_deltas": [], "manabase_delta": {}, "identical": True}
    for key in ("fact_fingerprint", "roles_fingerprint"):
        changed = diag.compare(base, {**base, key: "different"})
        assert changed["identical"] is False
        assert changed["slot_deltas"] == []
        assert changed["manabase_delta"]["lands"] == 0
        assert changed["manabase_delta"]["land_sources"] == {"G": 0, "W": 0, "U": 0}
    missing_type = [
        slot | {"type_line": None} if slot["card_id"] == "fixture" else slot for slot in slots
    ]
    missing = diag.compare(base, {**base, "fact_fingerprint": "facts-b", "slots": missing_type})
    assert missing["manabase_delta"]["lands"] is None
    assert missing["manabase_delta"]["land_sources"] == {"G": None, "W": None, "U": None}
    assert missing["manabase_delta"]["reason"] == "unknown_type"
    incomplete = {**base, "coverage": {"complete": False}}
    unavailable = diag.compare(incomplete, incomplete)
    assert unavailable["identical"] is False
    assert unavailable["manabase_delta"]["total_pips"] is None
    assert unavailable["manabase_delta"]["reason"] == "coverage_incomplete"


def test_route_keeps_exact_revision_scope_with_unknown_mana_and_strict_compare(
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("UPDATE card SET mana_cost = NULL WHERE card_id = 'filler'")
    db.execute("UPDATE scryfall_card SET mana_cost = NULL WHERE oracle_id = 'oracle-filler'")
    db.commit()
    db.close()
    client = TestClient(create_app(folder))
    headers = {"x-studio": "1", "host": "127.0.0.1"}
    scope = {"kind": "revision", "deck_id": "deck1", "branch": "main", "revision_id": "rev1"}
    response = client.post(
        "/api/chulane-diagnostics", json={**scope, "compare": scope}, headers=headers
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["scope"]["revision_id"] == payload["compare"]["scope"]["revision_id"] == "rev1"
    assert payload["mana"]["lands"] == 38
    assert payload["mana"]["total_pips"] is None
    assert payload["compare"]["identical"] is True
    invalid = client.post(
        "/api/chulane-diagnostics",
        json={**scope, "compare": {**scope, "surprise": True}},
        headers=headers,
    )
    assert invalid.status_code == 422


def test_nullable_oracle_is_unknown_not_a_proven_colourless_land() -> None:
    base = [slot for slot in _mana_fixture_slots() if slot["card_id"] not in {"forest", "island"}]
    land = {
        "card_id": "uncoloured",
        "zone": "main",
        "quantity": 8,
        "resolved": True,
        "type_line": "Land",
        "produced_mana": "C",
        "oracle_text": None,
    }
    known_colourless = land | {"oracle_text": "{T}: Add {C}."}
    known_blank = land | {"oracle_text": "", "produced_mana": ""}
    direct_basic = land | {
        "type_line": "Basic Land — Forest",
        "is_basic_land": True,
        "produced_mana": "G",
    }

    assert castability.classify_land(land)["class"] == castability.LAND_UNKNOWN
    for known in (known_colourless, known_blank):
        assert castability.classify_land(known)["class"] == castability.LAND_NO_COLOUR
        mana, _numbers = diag._mana([*base, known], True, "known")
        assert _first_mana_requirement(mana)["sources"] == {"G": 0}
        assert _first_mana_requirement(mana)["p_on_curve"] == 0.0
    direct, _numbers = diag._mana([*base, direct_basic], True, "basic")
    assert _first_mana_requirement(direct)["sources"] == {"G": 8}
    assert _first_mana_requirement(direct)["p_on_curve"] > 0

    unknown, numbers = diag._mana([*base, land], True, "unknown")
    assert unknown["lands"] == 8
    assert unknown["land_drops"][0]["p_at_least"] > 0
    assert _first_mana_requirement(unknown)["sources"] == {"G": None}
    assert _first_mana_requirement(unknown)["p_on_curve"] is None
    assert all(
        number["wert"] is None
        for number in numbers
        if str(number["id"]).startswith("chulane_colours_")
    )


def test_route_compare_distinguishes_null_text_from_counted_colourless(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute(
        "UPDATE card SET type_line = 'Land', oracle_text = NULL, is_basic_land = 0 "
        "WHERE card_id = 'forest'"
    )
    db.execute(
        "UPDATE scryfall_card SET type_line = 'Land', oracle_text = '{T}: Add {C}.', "
        "produced_mana = 'C' WHERE oracle_id = 'oracle-forest'"
    )
    stored = db.execute("SELECT cards FROM deck_draft WHERE deck_id = 'deck1'").fetchone()
    cards = json.loads(stored[0])
    for card in cards:
        if card["card_id"] == "forest":
            card["quantity"] -= 1
    db.execute("UPDATE deck_draft SET cards = ? WHERE deck_id = 'deck1'", (json.dumps(cards),))
    db.commit()

    client = TestClient(create_app(folder))
    headers = {"x-studio": "1", "host": "127.0.0.1"}
    scope = {"kind": "revision", "deck_id": "deck1", "branch": "main", "revision_id": "rev1"}
    draft = {**scope, "kind": "draft", "draft_stamp": "stamp-1"}
    query = {**scope, "compare": draft}
    response = client.post("/api/chulane-diagnostics", json=query, headers=headers)
    assert response.status_code == 200, response.text
    known = response.json()
    assert _first_mana_requirement(known["mana"])["sources"] == {"G": 0}
    assert known["compare"]["scope"]["draft_stamp"] == "stamp-1"
    assert known["compare"]["manabase_delta"]["lands"] == -1
    assert known["compare"]["manabase_delta"]["land_sources"] == {"G": 0, "W": 0, "U": 0}

    db.execute("UPDATE scryfall_card SET oracle_text = NULL WHERE oracle_id = 'oracle-forest'")
    db.commit()
    db.close()
    response = client.post("/api/chulane-diagnostics", json=query, headers=headers)
    assert response.status_code == 200, response.text
    unknown = response.json()
    assert unknown["scope"]["revision_id"] == "rev1"
    assert _first_mana_requirement(unknown["mana"])["sources"] == {"G": None}
    assert unknown["compare"]["manabase_delta"]["lands"] == -1
    assert unknown["compare"]["manabase_delta"]["land_sources"] == {"G": None, "W": None, "U": None}
    assert unknown["compare"]["manabase_delta"]["reason"] == "colour_unknown_or_search"


@pytest.mark.parametrize(
    ("text", "repeatable", "capped", "etb"),
    [
        (
            "Whenever one or more other creatures you control with power 2 or less enter, "
            "draw a card. This ability triggers only once each turn.",
            False,
            True,
            True,
        ),
        (
            "At the beginning of your draw step, you may draw two additional cards.",
            True,
            False,
            False,
        ),
        (
            "Landfall — Whenever a land you control enters, you gain 1 life and draw a card.",
            True,
            False,
            False,
        ),
        (
            "Whenever an opponent searches their library, you gain 1 life and draw a card.",
            True,
            False,
            False,
        ),
        (
            "Whenever another creature with power 2 or less enters under your control, you gain 1 life and draw a card.",
            True,
            False,
            True,
        ),
        (
            "Whenever a creature enters, draw a card. If this is the first time each turn this ability has resolved, gain 1 life.",
            True,
            False,
            True,
        ),
        ("{T}: Draw a card. Activate only once each turn.", False, True, False),
        (
            "{T}: Draw a card. Activate only as a sorcery and only once each turn.",
            False,
            True,
            False,
        ),
        (
            "Whenever you attack, draw a card. You can draw this way only once each turn.",
            False,
            True,
            False,
        ),
        (
            'Whenever a creature enters, draw a card. It gains "Whenever you attack, gain 1 life. This ability triggers only once each turn."',
            True,
            False,
            True,
        ),
        (
            "{3}, {T}, Pay life equal to the number of colors in your commander's color identity: Draw a card.",
            True,
            False,
            False,
        ),
        (
            "{T}: Put a burden counter on The One Ring, then draw a card for each burden counter on The One Ring.",
            True,
            False,
            False,
        ),
        (
            "{3}, {T}, Pay life equal to the number of cards in your hand, Sacrifice this artifact: Draw a card.",
            False,
            False,
            False,
        ),
        ("Draw two cards.", False, False, False),
        ("When this creature enters, draw a card.", False, False, False),
        ("{T}, Sacrifice this artifact: Draw a card.", False, False, False),
        ("Whenever you draw a card, gain 1 life.", False, False, False),
        ("Whenever a creature enters, target opponent may draw a card.", False, False, False),
        ("Whenever you gain life, opponents draw a card.", False, False, False),
        ("Whenever an opponent casts a spell, you may draw a card.", True, False, False),
        ("Whenever you cast a creature spell, draw a card.", True, False, False),
        ("{2}, {T}: Draw a card.", True, False, False),
        ("At the beginning of your upkeep, draw a card.", True, False, False),
        (
            "Whenever another creature enters, you may pay {1}. If you do, draw a card.",
            True,
            False,
            True,
        ),
        (
            "Whenever a creature enters, draw a card. This ability triggers only once each turn.",
            False,
            True,
            True,
        ),
        (
            "Whenever a creature enters, gain 1 life. This ability triggers only once each turn.",
            False,
            False,
            False,
        ),
        (
            "Whenever a creature enters, draw a card.\nWhenever you attack, gain 1 life. This ability triggers only once each turn.",
            True,
            False,
            True,
        ),
        (
            "Whenever you attack for the first time each turn, draw a card.\n{T}: Draw a card.",
            True,
            True,
            False,
        ),
        (
            "Whenever you attack for the first time each turn, draw a card. Then draw a card.",
            False,
            True,
            False,
        ),
    ],
)
def test_draw_mechanisms_bind_effect_and_cap_to_same_ability(
    tmp_path: Path, text: str, repeatable: bool, capped: bool, etb: bool
) -> None:
    folder = _make_store(tmp_path)
    with sqlite3.connect(folder / "studio.sqlite3") as db:
        db.execute(
            "UPDATE scryfall_card SET oracle_text = ? WHERE oracle_id = 'oracle-etb'", (text,)
        )
    payload = diag.diagnose(folder, _revision())
    rows = {row["id"]: row for row in payload["engine"]}
    for key, expected in (
        ("draw_repeatable", repeatable),
        ("draw_once_per_turn", capped),
        ("creature_etb_draw", etb),
    ):
        row = rows[key]
        assert any(card["card_id"] == "etb" for card in row["cards"]) is expected
        assert row["positive_copies"] == len(row["cards"])
    recovery = next(item for item in payload["recovery"] if item["scenario"] == "hand_disruption")
    assert {item["id"]: item["positive_copies"] for item in recovery["mechanisms"]} == {
        "draw_repeatable": int(repeatable),
        "draw_once_per_turn": 1 + int(capped),
        "creature_etb_draw": int(etb),
    }


def test_manual_land_search_requires_exact_owned_legality_and_direct_witness(
    tmp_path: Path,
) -> None:
    folder = _make_store(tmp_path)
    path = folder / "studio.sqlite3"
    db = sqlite3.connect(path)
    db.execute("UPDATE card SET is_basic_land=1 WHERE card_id='filler'")
    db.execute("UPDATE scryfall_card SET type_line='Creature' WHERE oracle_id='oracle-ramp_bf'")
    text = "Sacrifice this creature: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle."
    db.execute("UPDATE scryfall_card SET oracle_text=? WHERE oracle_id='oracle-ramp_bf'", (text,))
    for cid in (
        "good",
        "reserved",
        "red",
        "banned",
        "unknown",
        "marked",
        "alias",
        "token_only",
        "gift",
        "second",
        "not_owned",
    ):
        db.execute(
            "INSERT INTO card VALUES (?, ?, ?, 'G', '{G}', 1, 'Creature', ?, 0, 1, 'fixture')",
            (cid, "id-" + cid, cid, text),
        )
        db.execute("INSERT INTO inventory VALUES (?,1,0,1)", (cid,))
        db.execute(
            "INSERT INTO scryfall_card (oracle_id,name,front_name,type_line,oracle_text,color_identity) VALUES (?, ?, ?, 'Creature', ?, 'G')",
            ("id-" + cid, cid, cid, text),
        )
    db.execute("UPDATE card SET oracle_id='oracle-ramp_bf' WHERE card_id='alias'")
    db.execute("UPDATE card SET oracle_id=NULL WHERE card_id='unknown'")
    db.execute("UPDATE inventory SET available_lower_bound=0,reserved=1 WHERE card_id='reserved'")
    db.execute("UPDATE inventory SET owned_lower_bound=0 WHERE card_id='not_owned'")
    db.execute("UPDATE scryfall_card SET color_identity='R' WHERE oracle_id='id-red'")
    db.execute("UPDATE scryfall_card SET commander_legality='banned' WHERE oracle_id='id-banned'")
    db.execute(
        "UPDATE scryfall_card SET oracle_text=? WHERE oracle_id='id-token_only'",
        ("Create a token. (" + text + ")",),
    )
    db.execute(
        "UPDATE scryfall_card SET oracle_text=? WHERE oracle_id='id-gift'",
        (text.replace("tapped", "tapped under an opponent's control"),),
    )
    db.execute("UPDATE card SET oracle_id='id-good' WHERE card_id='second'")
    db.execute("INSERT INTO card_mark VALUES ('marked',1)")
    db.commit()
    db.close()
    before = path.read_bytes()
    options = diag.diagnose(folder, _revision())["ramp_options"]
    assert isinstance(options, dict)
    assert [c["card_id"] for c in options["sources"]] == ["ramp_bf"]
    assert [c["card_id"] for c in options["options"]] == ["good"]
    assert path.read_bytes() == before
    db = sqlite3.connect(path)
    db.execute("UPDATE inventory SET available_lower_bound=0 WHERE card_id='ramp_bf'")
    db.commit()
    db.close()
    assert diag.diagnose(folder, _revision())["ramp_options"] is None
