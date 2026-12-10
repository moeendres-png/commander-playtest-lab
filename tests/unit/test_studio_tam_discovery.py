"""TAM discovery uses the real local schema and the exact Finder scope readers."""

from __future__ import annotations

import sqlite3
from functools import partial

import pytest

from commander_lab.studio import tam_discovery as discovery
from commander_lab.studio import tam_finder_evidence as evidence
from commander_lab.studio.store import _SCHEMA
from commander_lab.studio.tam_guides import load_notes
from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME
from commander_lab.studio.tam_shortlist_store import discovery_authority

DATE = "2026-11-29"
SOURCE = "src:1111111111111111"
SCOPE = discovery.Scope("d", "main", "r", "")
_query = partial(discovery.query_local, authorize=discovery_authority)


def _id(n: int) -> str:
    return f"00000000-0000-0000-0000-{n:012x}"


def _card(
    db: sqlite3.Connection,
    n: int,
    name: str,
    kind: str,
    printed: str,
    *,
    mana: str = "",
    legal: str = "legal",
    source: str = SOURCE,
) -> str:
    oid = _id(n)
    db.execute(
        "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
        "type_line, oracle_text, color_identity, commander_legality, keywords, "
        "produced_mana, source_id) VALUES (?, ?, ?, ?, 'normal', ?, ?, '', ?, '[]', ?, ?)",
        (oid, oid, name, name.split(" // ")[0], kind, printed, legal, mana, source),
    )
    return oid


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as connection:
        connection.executescript(_SCHEMA)
        connection.execute(
            "INSERT INTO source VALUES (?, 'ORIGINAL_SOURCE', 'PRIVATE TITLE', ?, ?, ?, ?)",
            (SOURCE, "1" * 64, DATE, "https://example.invalid/private", DATE),
        )
        tam = _card(
            connection, 1, TAM_COMMANDER_NAME, "Legendary Planeswalker — Tam", "+1: Draw a card."
        )
        connection.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "VALUES ('tam', ?, ?, 'WUBRG', ?)",
            (tam, TAM_COMMANDER_NAME, SOURCE),
        )
        connection.execute("INSERT INTO deck VALUES ('d', 'synthetic', ?)", (DATE,))
        connection.execute(
            "INSERT INTO deck_revision(revision_id, deck_id, deck_hash, created_at) "
            "VALUES ('r', 'd', 'hash', ?)",
            (DATE,),
        )
        connection.execute("INSERT INTO deck_branch VALUES ('d', 'main', 'r')")
        connection.execute("INSERT INTO deck_revision_card VALUES ('r', 'tam', 'commander', 1)")
        connection.commit()
        yield connection
    connection.close()


def _guide(oid: str, name: str, *, link: str = "https://example.invalid/guide#fixing"):
    return discovery.GuideNote(
        oid,
        name,
        "fixing",
        "Guide option.",
        "Guide-Option.",
        "Test guide",
        link,
        DATE,
        "Its guide context, not measured at eight seats.",
        "Kontext des Guides, keine Messung am Achtertisch.",
    )


def test_groups_and_printed_land_facts(db):
    land = _card(
        db, 2, "Harbour", "Land", "Harbour enters tapped unless you control an Island.", mana="WUC"
    )
    walker = _card(db, 3, "Idea", "Planeswalker — Idea", "+1: Draw a card.")
    support = _card(db, 4, "Thrive", "Sorcery", "Proliferate.")
    _card(db, 5, "Wrong walker", "Planeswalker", "0: Draw a card.", legal="banned")
    _card(db, 6, "Land Fan", "Creature — Land Artist", "Vigilance.")
    _card(db, 7, "Bad split // Hidden", "Land // Sorcery", "Malformed.")
    assert [r["oracle_id"] for r in _query(db, SCOPE)["rows"]] == [walker]
    assert [r["oracle_id"] for r in _query(db, SCOPE, group="support")["rows"]] == [support]
    (row,) = _query(db, SCOPE, group="lands", facet="fixing")["rows"]
    assert row["oracle_id"] == land
    assert row["facts"] == ["fixing", "tapped_text"]
    assert row["produced_colors"] == ["W", "U"]
    assert "oracle_text" not in row
    detail = _query(db, SCOPE, oracle_id=land)
    assert detail["oracle_text"] == "Harbour enters tapped unless you control an Island."
    assert detail["catalog_date"] == DATE


def test_owned_counts_reserved_copies_as_owned_but_unknown_stays_unknown(db):
    owned = _card(db, 7, "Owned", "Land", "{T}: Add {G}.")
    _card(db, 8, "Unknown", "Land", "{T}: Add {W}.")
    db.execute(
        "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
        "VALUES ('printing', ?, 'Owned', 'G', ?)",
        (owned, SOURCE),
    )
    db.execute(
        "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, available_lower_bound, "
        "quantity_exact, source_id) VALUES ('printing', 1, 1, 1, 0, 1, ?)",
        (SOURCE,),
    )
    rows = _query(db, SCOPE, group="lands")["rows"]
    assert {row["name"]: row["ownership"] for row in rows} == {
        "Owned": "owned",
        "Unknown": "unknown",
    }
    assert len(_query(db, SCOPE, group="lands", owned=True)["rows"]) == 1
    assert all("available" not in row and "reserved" not in row for row in rows)


def test_guides_need_identity_source_and_scope_not_fuzzy_match(db):
    land = _card(db, 2, "Harbour", "Land", "{T}: Add {W} or {U}.", mana="WU")
    candidates = [
        _guide(land, "Harbour"),
        _guide(land, "harbour"),
        _guide(land, "Harbour", link="javascript:alert(1)"),
        _guide(_id(3), "Harbour"),
    ]
    rows = _query(db, SCOPE, group="lands", facet="guide", guide_notes=candidates)["rows"]
    (row,) = rows
    (note,) = row["guide_notes"]
    assert note["source_url"] == "https://example.invalid/guide#fixing"
    assert "not measured" in note["scope_en"]
    assert "oracle_id" not in note


def test_paging_and_partial_scan_never_relabel_as_complete(db, monkeypatch):
    for n in range(2, 24):
        _card(db, n, f"Land {n:03}", "Land", "{T}: Add {G}.")
    first = _query(db, SCOPE, group="lands")
    second = _query(db, SCOPE, group="lands", offset=first["next_offset"])
    assert len(first["rows"]) == 20 and len(second["rows"]) == 2
    assert {x["oracle_id"] for x in first["rows"]}.isdisjoint(
        x["oracle_id"] for x in second["rows"]
    )
    monkeypatch.setattr(discovery, "SCAN_LIMIT", 3)
    short = _query(db, SCOPE, group="lands")
    assert short["limited"] is True
    assert len(short["rows"]) == 3


def test_studied_evidence_remains_scoped_and_detail_keeps_separate_cohorts(db):
    card = _card(db, 3, "Repeat", "Planeswalker — Echo", "\u22122: Each opponent draws a card.")
    for cohort, n, total in [("tam:edhrec_view:p1", 3, 7), ("tam:edhrec_view:p2", 0, 20)]:
        db.execute(
            "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'synthetic')",
            (cohort, TAM_COMMANDER_NAME),
        )
        db.execute(
            "INSERT INTO observation(card_name, metric, cohort, numerator, denominator, "
            "data_class, snapshot, source_id) VALUES ('Repeat', 'inclusion_pct', ?, ?, ?, ?, ?, ?)",
            (cohort, n, total, OBSERVED_THEME_DATA_CLASS, DATE, SOURCE),
        )
    (row,) = _query(db, SCOPE, facet="studied")["rows"]
    assert row["oracle_id"] == card and row["sample"]["n"] == 3 and row["sample"]["total"] == 7
    assert row["facts"] == ["opponents_text"]
    detail = _query(db, SCOPE, oracle_id=card)
    assert [(o["n"], o["total"]) for o in detail["inclusion"]] == [(3, 7), (0, 20)]
    assert "PRIVATE TITLE" not in str(detail) and "example.invalid/private" not in str(detail)
    assert "price" not in detail and "rating" not in detail


def test_forged_revision_and_unproven_card_fail_without_writes(db):
    irrelevant = _card(db, 9, "Fight", "Sorcery", "Target creature fights another target creature.")
    eligible = _card(db, 10, "Land", "Land", "{T}: Add {G}.")
    total = db.total_changes
    with pytest.raises(evidence.ScopeError):
        _query(db, discovery.Scope("d", "main", "foreign", ""), oracle_id=eligible)
    with pytest.raises(evidence.ScopeError):
        _query(db, SCOPE, oracle_id=irrelevant)
    with pytest.raises(evidence.ScopeError):
        _query(db, SCOPE, oracle_id=_id(1))
    assert db.total_changes == total


def test_packaged_guides_use_exact_catalog_ids_and_do_not_read_on_rejected_scope(db):
    land = _card(db, 2, "Command Tower", "Land", "{T}: Add one mana of any color.")
    _card(db, 3, "command tower", "Land", "{T}: Add {W}.")
    notes = load_notes(db)
    (note,) = notes
    assert note.oracle_id == land
    assert note.relationship == "discussed"
    assert note.mechanics_url.startswith("https://magic.wizards.com/")
    (row,) = _query(db, SCOPE, group="lands", facet="guide", guide_loader=load_notes)["rows"]
    assert row["oracle_id"] == land

    def must_not_run(_db):
        raise AssertionError("guide loader ran before scope")

    with pytest.raises(evidence.ScopeError):
        _query(db, discovery.Scope("d", "main", "foreign", ""), guide_loader=must_not_run)
    _card(db, 4, "Command Tower", "Land", "{T}: Add {U}.")
    assert load_notes(db) == ()


def test_packaged_bytes_and_five_attributed_tips():
    from hashlib import sha256

    from commander_lab.studio._tam_guide import JSON_TEXT
    from commander_lab.studio.tam_guides import load_tips

    assert sha256(JSON_TEXT.encode("utf-8")).hexdigest() == (
        "dab4a3dce30361e34d7c13b8a12d98eb7e364f8ea2a5043d9b11c7016dd0e17b"
    )
    tips = load_tips()
    assert len(tips) == 5
    assert tips[0]["title_en"] == "Cast Tam, then pay for Tam"
    assert tips[0]["title_de"] == "Tam wirken, dann Tam bezahlen"
    assert all(
        tip["sources"] and all(s["url"].startswith("https://") for s in tip["sources"])
        for tip in tips
    )


def test_sort_orders_apply_before_paging(db):
    for n in range(2, 24):
        _card(db, n, f"Land {n:03}", "Land", "{T}: Add {G}.")
    ascending = _query(db, SCOPE, group="lands")
    descending = _query(db, SCOPE, group="lands", sort="name_desc")
    tail = _query(db, SCOPE, group="lands", sort="name_desc", offset=20)
    assert ascending["rows"][0]["name"] == "Land 002"
    assert descending["rows"][0]["name"] == "Land 023"
    assert [row["name"] for row in tail["rows"]] == ["Land 003", "Land 002"]
