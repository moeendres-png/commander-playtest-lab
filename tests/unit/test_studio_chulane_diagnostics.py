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
CREATE TABLE inventory (
    card_id TEXT PRIMARY KEY, available_lower_bound INTEGER NOT NULL,
    reserved INTEGER NOT NULL DEFAULT 0);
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
    folder.mkdir(parents=True)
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
        db.execute("INSERT INTO inventory VALUES (?, 99, 0)", (card_id,))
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
    assert same["slot_deltas"] == [] and same["identical"] is True
    assert same["manabase_delta"]["lands"] == 0
    assert same["manabase_delta"]["reason"] is None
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


def _slot(card_id: str, text: str | None, type_line: str = "Creature — Fixture", **over: object):
    slot: dict[str, object] = {
        "card_id": card_id,
        "zone": "main",
        "quantity": 1,
        "resolved": True,
        "name": f"Fixture {card_id}",
        "engine_name": f"Fixture {card_id}",
        "oracle_id": f"oracle-{card_id}",
        "color_identity": "GWU",
        "is_basic_land": 0,
        "commander_legal": 1,
        "type_line": type_line,
        "oracle_text": text,
        "mana_cost": "{1}{G}",
        "mana_value": 2,
        "produced_mana": "",
        "layout": "normal",
        "fact_source": "scryfall",
        "game_changer": 0,
        "available_lower_bound": 99,
        "reserved": 0,
        "roles": None,
    }
    slot.update(over)
    return slot


def _snapshot(cards: list[dict[str, object]]) -> dict[str, object]:
    commander = _slot(
        "cmd",
        "Whenever you cast a creature spell, draw a card. Then you may put a land card "
        "from your hand onto the battlefield.",
        "Legendary Creature — Human Druid",
        zone="commander",
        name=CHULANE,
        mana_cost="{2}{G}{W}{U}",
        mana_value=5,
    )
    lands = _slot(
        "forest",
        "",
        "Basic Land — Forest",
        quantity=38,
        is_basic_land=1,
        mana_cost="",
        mana_value=0,
        produced_mana="G",
    )
    slots = [commander, lands, *cards]
    total = sum(int(str(slot["quantity"])) for slot in slots)
    return {
        "schema": diag.SCHEMA,
        "scope": _revision().echo(),
        "deck_hash": "a" * 64,
        "coverage": {
            "total_copies": total,
            "resolved_copies": total,
            "unresolved_copies": 0,
            "complete": True,
            "commander": CHULANE,
            "unresolved_slots": [],
        },
        "fact_fingerprint": "b" * 64,
        "roles_fingerprint": "c" * 64,
        "slots": slots,
    }


def test_empty_oracle_text_is_assessed_and_commander_counted(tmp_path: Path) -> None:
    # Known blank text (vanilla/basic land, public card data) is assessed
    # negative, not unknown; the commander is part of the whole deck.
    folder = _make_store(tmp_path)
    payload = diag.diagnose(folder, _revision())
    for row in payload["engine"]:
        assert row["total_copies"] == 100
        assert row["assessed_copies"] == 100
        assert row["unassessed_copies"] == 0
        assert row["complete"] is True
        assert isinstance(row["positive_copies"], int)
    rows = {row["id"]: row for row in payload["engine"]}
    assert "cmd" in {card["card_id"] for card in rows["creature_cast_trigger"]["cards"]}
    assert "cmd" in {card["card_id"] for card in rows["draw_repeatable"]["cards"]}
    assert "cmd" in {card["card_id"] for card in rows["put_land_from_hand"]["cards"]}
    assert "cmd" not in {card["card_id"] for card in rows["extra_land_drop"]["cards"]}
    for cell in payload["protection"]:
        assert cell["assessed_copies"] == cell["total_copies"] == 100
        assert isinstance(cell["positive_copies"], int)


def test_missing_oracle_text_makes_positive_total_unknown(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("UPDATE card SET oracle_text = NULL WHERE card_id = 'filler'")
    db.execute("UPDATE scryfall_card SET oracle_text = NULL WHERE oracle_id = 'oracle-filler'")
    db.commit()
    db.close()
    payload = diag.diagnose(folder, _revision())
    for row in payload["engine"]:
        assert row["unassessed_copies"] > 0
        assert row["complete"] is False
        # The whole-deck total is unknown; only the assessed positives are known.
        assert row["positive_copies"] is None
        assert isinstance(row["assessed_positive_copies"], int)
    for cell in payload["protection"]:
        assert cell["positive_copies"] is None
        assert isinstance(cell["assessed_positive_copies"], int)
    # Bracket text-pattern totals are likewise unknown, never the known part.
    bracket = payload["integrity"]["bracket_facts"]
    assert bracket["extra_turns"]["count"] is None
    assert bracket["mass_land_denial"]["count"] is None


def test_workbook_blank_oracle_text_stays_unknown(tmp_path: Path) -> None:
    # Blank text without public card data is missing data, not a vanilla card.
    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("DELETE FROM scryfall_card WHERE oracle_id = 'oracle-filler'")
    db.commit()
    db.close()
    payload = diag.diagnose(folder, _revision())
    assert all(row["positive_copies"] is None for row in payload["engine"])
    assert all(row["unassessed_copies"] > 0 for row in payload["engine"])


def test_mechanism_and_protection_negative_hits() -> None:
    cards = [
        _slot("divination", "Draw two cards.", "Sorcery"),
        _slot("ponder", "Look at the top three cards of your library. Draw a card.", "Sorcery"),
        _slot(
            "natures_lore",
            "Search your library for a Forest card, put that card onto the battlefield, "
            "then shuffle.",
            "Sorcery",
        ),
        _slot(
            "farseek",
            "Search your library for a Plains, Island, Swamp, or Mountain card and put it "
            "onto the battlefield tapped. Then shuffle.",
            "Sorcery",
        ),
        _slot(
            "cultivate",
            "Search your library for up to two basic land cards, reveal those cards, put "
            "one onto the battlefield tapped and the other into your hand, then shuffle.",
            "Sorcery",
        ),
        _slot(
            "flickerwisp",
            "Flying\nWhen this creature enters, exile another target permanent. Return that "
            "card to the battlefield at the beginning of the next end step.",
        ),
        _slot(
            "growth_spiral",
            "Draw a card. You may put a land card from your hand onto the battlefield.",
            "Instant",
        ),
        _slot(
            "explore",
            "You may play an additional land this turn.\nDraw a card.",
            "Sorcery",
        ),
        _slot("opp_token", "Each opponent creates a 1/1 white Soldier creature token.", "Sorcery"),
        _slot(
            "opp_cast",
            "Whenever an opponent casts a creature spell, you gain 1 life.",
            "Enchantment",
        ),
        _slot(
            "opp_landfall",
            "Whenever a land an opponent controls enters, you gain 1 life.",
            "Enchantment",
        ),
        _slot("bogle", "Hexproof (This creature can't be the target of spells or abilities.)"),
        _slot("citadel", "Indestructible\n{T}: Add {C}.", "Land"),
        _slot(
            "heroic",
            "Permanents you control gain hexproof and indestructible until end of turn.",
            "Instant",
        ),
        _slot(
            "avacyn",
            "Flying, vigilance, indestructible\nOther creatures you control have indestructible.",
            "Legendary Creature — Angel",
        ),
        _slot("essence", "Counter target creature spell.", "Instant"),
        _slot("dispel", "Counter target instant spell.", "Instant"),
        _slot("negate", "Counter target noncreature spell.", "Instant"),
        _slot("counterspell", "Counter target spell.", "Instant"),
        _slot("flying_bogle", "Flying, hexproof"),
        _slot("stifle", "Counter target activated or triggered ability.", "Instant"),
        _slot(
            "lose_hexproof",
            "Creatures your opponents control lose hexproof until end of turn.",
            "Instant",
        ),
        _slot("self_bounce", "{1}{U}: Return this creature to its owner's hand."),
        _slot(
            "reanimate",
            "Put target creature card from a graveyard onto the battlefield under your control.",
            "Sorcery",
        ),
    ]
    payload = diag.project(_snapshot(cards))
    engine = {row["id"]: {card["card_id"] for card in row["cards"]} for row in payload["engine"]}
    # One-shot draw is not repeatable draw.
    assert "divination" not in engine["draw_repeatable"]
    assert "ponder" not in engine["draw_repeatable"]
    assert "explore" not in engine["draw_repeatable"]
    assert "cmd" in engine["draw_repeatable"]
    # Named basic land types are land ramp; Cultivate is both destinations.
    assert {"natures_lore", "farseek", "cultivate"} <= engine["ramp_to_battlefield"]
    assert "cultivate" in engine["ramp_to_hand"]
    assert "natures_lore" not in engine["ramp_to_hand"]
    # Blink across sentences; put-land effect is not an extra land play.
    assert "flickerwisp" in engine["blink"]
    assert "growth_spiral" in engine["put_land_from_hand"]
    assert "growth_spiral" not in engine["extra_land_drop"]
    assert "explore" in engine["extra_land_drop"]
    # Opponent effects are not own engine pieces.
    assert "opp_token" not in engine["token_production"]
    assert "opp_cast" not in engine["creature_cast_trigger"]
    assert "opp_landfall" not in engine["landfall_trigger"]
    assert "self_bounce" in engine["bounce_own"]
    assert "reanimate" in engine["recursion"]

    protection = {
        cell["effect"]: {card["card_id"] for card in cell["cards"]}
        for cell in payload["protection"]
    }
    # Self protection is not board protection.
    assert "bogle" not in protection["hexproof"]
    assert "bogle" in protection["hexproof_self_or_one"]
    assert "citadel" not in protection["indestructible"]
    assert "citadel" in protection["indestructible_self_or_one"]
    assert "heroic" in protection["hexproof"]
    assert "heroic" in protection["indestructible"]
    assert "avacyn" in protection["indestructible"]
    # Bare keyword after ", " is self protection too (review blocker #2329).
    assert "avacyn" in protection["indestructible_self_or_one"]
    assert "lose_hexproof" not in protection["hexproof"]
    # Counter scope stays distinct: creature/instant/noncreature != any spell.
    assert protection["counterspell"] == {"counterspell"}
    assert protection["counterspell_creature"] == {"essence"}
    assert protection["counterspell_restricted"] == {"dispel", "negate", "stifle"}
    assert "flying_bogle" in protection["hexproof_self_or_one"]
    assert "flying_bogle" not in protection["hexproof"]


def test_exact_colour_values_unknown_with_unknown_or_search_lands(tmp_path: Path) -> None:
    for mode in ("unknown", "search", "search_unknown"):
        folder = _make_store(tmp_path / mode)
        db = sqlite3.connect(folder / "studio.sqlite3")
        if mode == "unknown":
            db.execute(
                "UPDATE scryfall_card SET type_line = 'Land', produced_mana = NULL "
                "WHERE oracle_id = 'oracle-island'"
            )
            db.execute("UPDATE card SET type_line = 'Land' WHERE card_id = 'island'")
        elif mode == "search":
            text = (
                "{T}, Pay 1 life, Sacrifice this land: Search your library for a Forest "
                "or Island card, put it onto the battlefield, then shuffle."
            )
            db.execute(
                "UPDATE scryfall_card SET type_line = 'Land', produced_mana = '', "
                "oracle_text = ? WHERE oracle_id = 'oracle-island'",
                (text,),
            )
            db.execute(
                "UPDATE card SET type_line = 'Land', oracle_text = ? WHERE card_id = 'island'",
                (text,),
            )
        else:
            text = (
                "{T}, Sacrifice this land: Search your library for a Gate card, put it "
                "onto the battlefield tapped, then shuffle."
            )
            db.execute(
                "UPDATE scryfall_card SET type_line = 'Land', produced_mana = '', "
                "oracle_text = ? WHERE oracle_id = 'oracle-island'",
                (text,),
            )
            db.execute(
                "UPDATE card SET type_line = 'Land', oracle_text = ? WHERE card_id = 'island'",
                (text,),
            )
        db.commit()
        db.close()
        payload = diag.diagnose(folder, _revision())
        mana = payload["mana"]
        # Land-drop figures stay exact (land count is known) ...
        assert all(cell["p_at_least"] is not None for cell in mana["land_drops"]), mode
        # ... but colour figures are not EXAKT while a land's colours are
        # unknown or only reachable through a search assumption.
        assert mana["colour_complete"] is False, mode
        for entry in mana["colour_requirements"]:
            for cell in entry["turns"]:
                assert cell["p_colours_given_lands"] is None, mode
                assert cell["p_on_curve"] is None, mode
                assert all(value is None for value in cell["sources"].values()), mode
        colour_numbers = [n for n in payload["numbers"] if n["id"].startswith("chulane_colours_")]
        assert colour_numbers and all(n["wert"] is None for n in colour_numbers), mode
        land_numbers = [n for n in payload["numbers"] if n["id"].startswith("chulane_land_drops_")]
        assert all(n["wert"] is not None for n in land_numbers), mode


def test_coverage_dependent_sums_are_null(tmp_path: Path) -> None:
    folder = _make_store(tmp_path, extra_unresolved=True)
    payload = diag.diagnose(folder, _revision())
    bracket = payload["integrity"]["bracket_facts"]
    assert bracket["game_changers"]["count"] is None
    assert all(
        limit["status"] == "unbekannt"
        for limit in bracket["game_changers"]["limits"]
        if limit["limit"] is not None
    )
    gaps = payload["integrity"]["data_gaps"]
    assert gaps["complete"] is False
    assert gaps["cards_with_gaps"] is None
    assert all(entry["count"] is None for entry in gaps["by_reason"].values())
    mana = payload["mana"]
    assert mana["lands_unknown_colours"] is None
    assert mana["lands_search"] is None
    assert mana["lands_search_unknown"] is None
    assert mana["modal_land_backs"] is None
    assert mana["curve"]["complete"] is False
    assert all(row["positive_copies"] is None for row in payload["engine"])


def test_bracket_sums_null_when_their_own_inputs_unknown(tmp_path: Path) -> None:
    # Complete slot coverage is not enough: unknown game_changer flags and
    # missing role data make those totals unknown, never the known part.
    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("UPDATE scryfall_card SET game_changer = NULL WHERE oracle_id = 'oracle-filler'")
    db.commit()
    db.close()
    payload = diag.diagnose(folder, _revision())
    bracket = payload["integrity"]["bracket_facts"]
    assert bracket["game_changers"]["count"] is None
    assert bracket["game_changers"]["unknown"] > 0
    assert bracket["tutors"]["count"] is None
    assert bracket["tutors"]["land_search"] is None


def test_compare_unknown_sides_and_identical_hash(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    snapshot = diag.resolve_snapshot(folder, _revision())
    # Same deck_hash but incomplete/different facts: not an empty known compare.
    incomplete = json.loads(json.dumps(snapshot))
    incomplete["coverage"]["complete"] = False
    incomplete["fact_fingerprint"] = "f" * 64
    result = diag.compare(snapshot, incomplete)
    assert result["identical"] is False
    assert result["manabase_delta"]["lands"] is None
    assert result["manabase_delta"]["reason"] == "coverage_incomplete"
    # Unknown type on one side: manabase delta unknown, not a partial delta.
    unknown_type = json.loads(json.dumps(snapshot))
    unknown_type["deck_hash"] = "e" * 64
    for slot in unknown_type["slots"]:
        if slot["card_id"] == "filler":
            slot["type_line"] = ""
    result = diag.compare(snapshot, unknown_type)
    assert result["manabase_delta"]["lands"] is None
    assert result["manabase_delta"]["reason"] == "unknown_type"
    # Search/unknown-colour lands: land count delta known, sources unknown.
    search_side = json.loads(json.dumps(snapshot))
    search_side["deck_hash"] = "d" * 64
    for slot in search_side["slots"]:
        if slot["card_id"] == "island":
            slot["type_line"] = "Land"
            slot["produced_mana"] = ""
            slot["oracle_text"] = (
                "{T}, Sacrifice this land: Search your library for a Forest or Island "
                "card, put it onto the battlefield, then shuffle."
            )
    result = diag.compare(snapshot, search_side)
    assert result["manabase_delta"]["lands"] == 0
    assert all(value is None for value in result["manabase_delta"]["land_sources"].values())
    assert result["manabase_delta"]["reason"] == "colour_unknown_or_search"


def test_missing_commander_is_refused_and_ui_scope_gated(tmp_path: Path) -> None:
    folder = _make_store(tmp_path)
    db = sqlite3.connect(folder / "studio.sqlite3")
    db.execute("DELETE FROM deck_revision_card WHERE zone = 'commander'")
    db.commit()
    db.close()
    with pytest.raises(diag.DiagnosticsRefused) as refused:
        diag.resolve_snapshot(folder, _revision())
    assert refused.value.code == "commander_mismatch"

    static = Path(diag.__file__).parent / "static"
    app_js = (static / "app.js").read_text(encoding="utf-8")
    mount = app_js[app_js.index("StudioChulaneDiagnostics.mount") :]
    mount = mount[: mount.index("\n}\n")]
    # Exact scope only for a fully saved list: unsent edits, conflicts and a
    # stale base must never fall back to the old draft/revision, and the
    # working list must actually carry the commander.
    assert "state.savedSeq !== state.changeSeq" in mount
    assert "state.needsDraftPut" in mount
    assert "state.draftConflict" in mount
    assert "state.baseStale" in mount
    assert "state.commanderIds" in mount
    diag_js = (static / "chulane_diagnostics.js").read_text(encoding="utf-8")
    # A null scope renders the unavailable notice instead of silently
    # showing nothing (or figures for another list).
    assert "if (!requested) return;" not in diag_js
    assert "assessed_positive_copies" in diag_js
