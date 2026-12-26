"""TAM discovery uses the real local schema and the exact Finder scope readers."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
from functools import partial
from pathlib import Path

import pytest

from commander_lab.studio import tam_abilities, tam_shortlist_store
from commander_lab.studio import tam_discovery as discovery
from commander_lab.studio import tam_evidence_projection as projection
from commander_lab.studio import tam_finder_evidence as evidence
from commander_lab.studio.store import _SCHEMA
from commander_lab.studio.tam_guides import load_notes
from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME
from commander_lab.studio.tam_shortlist import ShortlistRefused
from commander_lab.studio.tam_shortlist_store import discovery_authority
from tests.unit.test_tam_evidence_order_2254 import FOILTILT, seed_order_source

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
        relationship="recommended_for_role",
        roles=("fixing",),
        pick_roles=("fixing",),
        why_en="Cover missing colours.",
        why_de="Decke fehlende Farben ab.",
    )


def test_groups_and_printed_land_facts(db):
    land = _card(
        db,
        2,
        "Harbour",
        "Land",
        "Harbour enters tapped unless you control an Island.\n{T}: Add {W} or {U}.",
        mana="WUC",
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
    assert detail["oracle_text"] == (
        "Harbour enters tapped unless you control an Island.\n{T}: Add {W} or {U}."
    )
    assert detail["catalog_date"] == DATE


def test_legacy_meld_result_is_not_a_native_finder_card(db):
    urza = "759406d7-44ae-4260-9ef5-3bb2c92f751a"
    stale = _card(db, 2, "Urza, Planeswalker", "Legendary Planeswalker — Urza", "+2: Draw a card.")
    front = _card(
        db,
        3,
        "Urza, Lord Protector",
        "Legendary Creature — Human Artificer",
        "Meld them into Urza, Planeswalker.",
    )
    back = _card(
        db,
        4,
        "Quiet Scholar // Awakened Sage",
        "Legendary Creature — Human Wizard // Legendary Planeswalker — Sage",
        "Draw a card.\n//\n+1: Draw a card.",
    )
    db.execute(
        "UPDATE scryfall_card SET oracle_id = ?, layout = 'meld', mana_cost = NULL WHERE oracle_id = ?",
        (urza, stale),
    )
    db.execute(
        "UPDATE scryfall_card SET layout = 'meld', mana_cost = '{1}{W}{U}' WHERE oracle_id = ?",
        (front,),
    )
    db.execute("UPDATE scryfall_card SET layout = 'transform' WHERE oracle_id = ?", (back,))
    before = db.total_changes
    assert [row["oracle_id"] for row in _query(db, SCOPE)["rows"]] == [back]
    assert _query(db, SCOPE, group="planeswalkers", query="Urza")["rows"] == []
    with pytest.raises(evidence.ScopeError):
        _query(db, SCOPE, oracle_id=urza)
    with pytest.raises(ShortlistRefused, match="card_unavailable"):
        tam_shortlist_store._confirmed_card(db, urza)
    assert not evidence._finder_card(db, urza)
    assert tam_abilities._find(db, "Urza", "", 0)["rows"] == []
    assert evidence._finder_card(db, back)
    assert tam_shortlist_store._confirmed_card(db, back).oracle_id == back
    assert _query(db, SCOPE, oracle_id=front)["oracle_id"] == front
    assert tam_shortlist_store._confirmed_card(db, front).oracle_id == front
    assert db.execute(
        "SELECT commander_legality FROM scryfall_card WHERE oracle_id = ?", (urza,)
    ).fetchone() == ("legal",)
    assert db.total_changes == before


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


def test_catalog_blank_short_query_and_complete_pagination(db, monkeypatch):
    for n in range(2, 2055):
        _card(db, n, f"Card {n:04}", "Creature", "Printed text.")
    monkeypatch.setattr(discovery, "SCAN_LIMIT", 3)
    before = db.total_changes
    rows = []
    offset = 0
    while offset is not None:
        page = _query(db, SCOPE, group="catalog", offset=offset)
        rows.extend(page["rows"])
        offset = page["next_offset"]
    assert len(rows) == 2053
    assert len({row["oracle_id"] for row in rows}) == 2053
    assert _query(db, SCOPE, group="catalog", offset=2040)["rows"]
    assert len(_query(db, SCOPE, group="catalog", query="C")["rows"]) == discovery.PAGE_SIZE
    assert db.total_changes == before


def test_catalog_exact_names_precede_substrings_and_duplicate_ids_resolve(db):
    a = _card(db, 2, "Echo", "Creature", "Printed text.")
    b = _card(db, 3, "Echo", "Creature", "Other text.")
    face = _card(db, 4, "Echo // Other", "Creature // Creature", "Front.\n//\nBack.")
    db.execute("UPDATE scryfall_card SET layout='modal_dfc' WHERE oracle_id=?", (face,))
    _card(db, 5, "Z echo", "Creature", "Printed text.")
    _card(db, 6, "A echo", "Creature", "Printed text.")
    before = db.total_changes
    for order, suffix in (("name_asc", ["A echo", "Z echo"]), ("name_desc", ["Z echo", "A echo"])):
        rows = _query(db, SCOPE, group="catalog", query="echo", sort=order)["rows"]
        assert [row["oracle_id"] for row in rows[:3]] == [a, b, face]
        assert [row["name"] for row in rows[3:]] == suffix
    assert _query(db, SCOPE, oracle_id=a)["oracle_id"] == a
    assert _query(db, SCOPE, oracle_id=b)["oracle_id"] == b
    assert db.total_changes == before


def test_catalog_media_availability_is_source_bound_and_uses_same_admission(db):
    paper = _card(db, 2, "Paper", "Creature", "Printed text.")
    digital = _card(db, 3, "Digital", "Planeswalker", "+1: Draw a card.")
    unknown = _card(db, 4, "Legacy", "Creature", "Printed text.")
    db.executemany(
        "INSERT INTO scryfall_card_paper VALUES (?, ?, ?)",
        ((paper, SOURCE, 1), (digital, SOURCE, 0), (unknown, "old-source", 1)),
    )
    rows = _query(db, SCOPE, group="catalog")["rows"]
    assert {row["oracle_id"]: row["paper"] for row in rows} == {
        paper: "verified",
        # A source with one printing per card names an online set for paper cards too: a card
        # legal in Commander is shown as unproven, never dropped (#2548).
        digital: "unknown",
        unknown: "unknown",
    }
    assert _query(db, SCOPE, oracle_id=paper)["paper"] == "verified"
    assert _query(db, SCOPE, oracle_id=unknown)["paper"] == "unknown"
    assert _query(db, SCOPE, oracle_id=digital)["paper"] == "unknown"


def test_catalog_rejects_invalid_rows_and_scope_before_work(db):
    mdfc = _card(db, 2, "Front // Back", "Creature // Land", "Front text.\n//\nBack text.")
    db.execute("UPDATE scryfall_card SET layout='modal_dfc' WHERE oracle_id=?", (mdfc,))
    token = _card(db, 3, "Token", "Creature", "Token text.")
    db.execute("UPDATE scryfall_card SET layout='token' WHERE oracle_id=?", (token,))
    banned = _card(db, 4, "Banned", "Creature", "Banned text.", legal="banned")
    malformed = _card(db, 5, "Bad // Face", "Creature // Land", "Missing face text.")
    meld = _card(db, 6, "Brisela, Voice of Nightmares", "Creature", "Meld text.")
    db.execute("UPDATE scryfall_card SET layout='meld' WHERE oracle_id=?", (meld,))
    before = db.total_changes
    rows = _query(db, SCOPE, group="catalog")["rows"]
    assert [row["oracle_id"] for row in rows] == [mdfc]
    assert _query(db, SCOPE, group="catalog", query="Back")["rows"][0]["oracle_id"] == mdfc
    assert "Back text." in _query(db, SCOPE, oracle_id=mdfc)["oracle_text"]
    for oid in (token, banned, malformed, meld):
        with pytest.raises(evidence.ScopeError):
            _query(db, SCOPE, oracle_id=oid)

    def forbidden_loader(_db):
        pytest.fail("catalog work occurred before scope authorization")

    with pytest.raises(evidence.ScopeError):
        _query(
            db,
            discovery.Scope("d", "main", "foreign", ""),
            group="catalog",
            guide_loader=forbidden_loader,
        )
    assert db.total_changes == before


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


def test_exact_catalog_card_read_does_not_accept_a_forged_scope(db):
    irrelevant = _card(db, 9, "Fight", "Sorcery", "Target creature fights another target creature.")
    eligible = _card(db, 10, "Land", "Land", "{T}: Add {G}.")
    total = db.total_changes
    with pytest.raises(evidence.ScopeError):
        _query(db, discovery.Scope("d", "main", "foreign", ""), oracle_id=eligible)
    generic = _query(db, SCOPE, oracle_id=irrelevant)
    assert generic["oracle_id"] == irrelevant and generic["groups"] == []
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
    assert _query(db, SCOPE, group="lands", facet="guide", guide_loader=load_notes)["rows"] == []
    (row,) = _query(db, SCOPE, group="lands", facet="fixing", guide_loader=load_notes)["rows"]
    assert row["oracle_id"] == land

    def must_not_run(_db):
        raise AssertionError("guide loader ran before scope")

    with pytest.raises(evidence.ScopeError):
        _query(db, discovery.Scope("d", "main", "foreign", ""), guide_loader=must_not_run)
    _card(db, 4, "Command Tower", "Land", "{T}: Add {U}.")
    assert load_notes(db) == ()


def test_packaged_guides_skip_a_name_another_card_carries_as_a_face(db):
    _card(db, 2, "Command Tower", "Land", "{T}: Add one mana of any color.")
    _card(db, 3, "Dusk // Command Tower", "Sorcery // Sorcery", "Draw.\n//\nDraw.")
    assert load_notes(db) == ()


def test_packaged_guides_read_the_catalog_faces_once_per_call(db):
    _card(db, 2, "Command Tower", "Land", "{T}: Add one mana of any color.")
    _card(db, 3, "Onakke Oathkeeper", "Creature", "Vigilance.")
    statements: list[str] = []
    db.set_trace_callback(statements.append)
    assert len(load_notes(db)) == 2
    db.set_trace_callback(None)
    assert sum("instr(" in statement for statement in statements) == 1


def test_packaged_bytes_and_five_attributed_tips():
    import json
    from hashlib import sha256

    from commander_lab.studio._tam_guide import JSON_TEXT
    from commander_lab.studio.tam_guides import load_tips

    assert sha256(JSON_TEXT.encode("utf-8")).hexdigest() == (
        "842aff54a51c9b08fbd7988a1599c0353c838634d953b41e1152d639a926cf7b"
    )
    assert {row["group"] for row in json.loads(JSON_TEXT)["cards"]} == {
        "planeswalker",
        "land",
        "support",
    }
    tips = load_tips()
    assert len(tips) == 5
    assert tips[0]["title_en"] == "Cast Tam, then pay for Tam"
    assert tips[0]["title_de"] == "Tam wirken, dann Tam bezahlen"
    assert all(
        tip["sources"] and all(s["url"].startswith("https://") for s in tip["sources"])
        for tip in tips
    )


def test_forest_tutors_only_extend_the_existing_bounded_pack():
    import json
    from hashlib import sha256

    from commander_lab.studio._tam_guide import JSON_TEXT
    from commander_lab.studio.tam_guides import _MAX_BYTES, _MAX_CARDS

    document = json.loads(JSON_TEXT)
    assert len(JSON_TEXT.encode("utf-8")) <= _MAX_BYTES == 60_000
    assert len(document["cards"]) == 34 <= _MAX_CARDS == 40
    for name, source in (
        ("Three Visits", "three_visits_print"),
        ("Nature's Lore", "natures_lore_print"),
    ):
        assert document["cards"].pop()["oracle_name"] == name
        assert document["mechanics_sources"].pop(source)["url"].startswith("https://")
    # Compact whitespace is allowed; no previously known value, source, or card-order changed.
    original = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert sha256(original.encode("utf-8")).hexdigest() == (
        "81320d11a7faa41ada9afc63f28c153d8482036413da3149eb46589795519f09"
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


@pytest.mark.parametrize(
    ("name", "group", "roles", "picked"),
    [
        ("Elspeth, Sun's Champion", "planeswalkers", ["protection", "board_control"], True),
        (
            "The Theorist, Jace Beleren",
            "planeswalkers",
            ["card_advantage", "interaction", "protection"],
            False,
        ),
        ("Commodore Guff", "planeswalkers", ["finisher", "card_advantage", "counters"], True),
        ("Vronos, Masked Inquisitor", "planeswalkers", ["protection", "interaction"], True),
        ("Chandra, Legacy of Fire", "planeswalkers", ["finisher", "red_mana"], False),
        ("Command Tower", "lands", ["fixing"], False),
        ("Exotic Orchard", "lands", ["conditional_fixing"], False),
        (
            "Plaza of Heroes",
            "lands",
            ["restricted_fixing", "conditional_fixing", "protection"],
            False,
        ),
        ("Interplanar Beacon", "lands", ["restricted_fixing", "colorless_mana"], False),
        ("Karn's Bastion", "lands", ["colorless_mana", "counters"], True),
        ("Evolving Wilds", "lands", ["conditional_fixing"], True),
        ("Onakke Oathkeeper", "support", ["protection", "recovery"], True),
        ("Ripples of Potential", "support", ["protection", "counters"], True),
        ("Arcane Signet", "support", ["fixing"], True),
        ("Farseek", "support", ["conditional_fixing"], True),
    ],
)
def test_curated_roles_overlap_without_promoting_discussion_or_mana_options(
    db, name, group, roles, picked
):
    kind = {"planeswalkers": "Planeswalker", "lands": "Land", "support": "Artifact"}[group]
    oracle_id = _card(db, 2, name, kind, "{T}: Add one mana of any color.", mana="WUBRG")
    catalogue = {"group": group, "guide_loader": load_notes}
    (row,) = _query(db, SCOPE, **catalogue)["rows"]
    assert row["guide_roles"] == roles
    (note,) = row["guide_notes"]
    assert (note["relationship"] == "recommended_for_role") is picked
    assert (note["recommendation"] is not None) is picked
    assert bool(_query(db, SCOPE, facet="guide", **catalogue)["rows"]) is picked
    assert bool(_query(db, SCOPE, facet="fixing", **catalogue)["rows"]) == ("fixing" in roles)
    for role in roles:
        (match,) = _query(db, SCOPE, facet=role, **catalogue)["rows"]
        assert match["oracle_id"] == oracle_id
    if picked:
        recommendation = note["recommendation"]
        assert recommendation["why_en"] and recommendation["why_de"]
        assert set(recommendation["roles"]) <= set(roles)
        assert "6\u20138" in note["scope_en"]
        assert note["source_url"].startswith("https://")
        assert note["mechanics_url"].startswith("https://")
    detail = _query(db, SCOPE, oracle_id=oracle_id, guide_loader=load_notes)
    assert detail["guide_notes"] == row["guide_notes"]
    assert detail["ownership"] == "unknown"
    assert detail["inclusion"] == []
    assert not ({"price", "eur_cents", "tier", "rank"} & detail.keys())


def test_unreviewed_restricted_mana_text_is_not_generic_fixing(db):
    restricted = _card(
        db,
        2,
        "Unreviewed Beacon",
        "Land",
        "{T}: Add one mana of any color. Spend this mana only to cast a planeswalker spell.",
        mana="WUBRG",
    )
    ordinary = _card(db, 3, "Open Harbour", "Land", "{T}: Add {U} or {W}.", mana="WU")
    assert [r["oracle_id"] for r in _query(db, SCOPE, group="lands", facet="fixing")["rows"]] == [
        ordinary
    ]
    detail = _query(db, SCOPE, oracle_id=restricted)
    assert "fixing" not in detail["facts"]
    assert "restricted_colored_mana" in detail["facts"]
    assert detail["guide_roles"] == []


def test_recommendation_requires_exact_role_reason_source_and_context(db, tmp_path):
    import json

    from commander_lab.studio._tam_guide import JSON_TEXT

    name = "Elspeth, Sun's Champion"
    oracle_id = _card(db, 2, name, "Planeswalker", "+1: Create three tokens.")
    pack = json.loads(JSON_TEXT)
    card = next(row for row in pack["cards"] if row["oracle_name"] == name)
    bad = {
        "source": "gametyrant",
        "locator": "Build a Team of Planeswalkers",
        "relationship": "recommended_for_role",
        "recommendation": {"tags": ["unrestricted_fixing"], "why": {"en": "x", "de": "y"}},
    }
    # Even though a different source can discuss the card, misattribution must
    # not let it into Guide Picks or erase that legitimate discussion.
    card["guide"] = [
        bad,
        {
            "source": "nerd_leagues",
            "locator": "How Tam runs a Superfriends deck",
            "relationship": "discussed",
        },
    ]
    path = tmp_path / "guide.json"
    path.write_text(json.dumps(pack), encoding="utf-8")
    (note,) = load_notes(db, path=path)
    assert note.oracle_id == oracle_id
    assert note.relationship == "discussed"
    assert "nerdleagues" in note.source_url
    assert _query(db, SCOPE, facet="guide", guide_notes=(note,))["rows"] == []


def test_reading_candidate_roles_never_changes_variant_or_marks(db):
    _card(db, 2, "Onakke Oathkeeper", "Creature", "Defender.")
    before = db.total_changes
    assert (
        len(_query(db, SCOPE, group="support", facet="recovery", guide_loader=load_notes)["rows"])
        == 1
    )
    assert db.total_changes == before
    assert (
        _query(db, SCOPE, group="support", facet="guide", owned=True, guide_loader=load_notes)[
            "rows"
        ]
        == []
    )


def test_mixed_mana_abilities_preserve_proven_independent_uses(db):
    # These first two texts match the tracked Oracle snapshot. Wizards' Edge of
    # Eternities release notes corroborate Sunken Citadel's distinct modes.
    sunken = _card(
        db,
        20,
        "Sunken Citadel",
        "Land — Cave",
        "This land enters tapped. As it enters, choose a color.\n"
        "{T}: Add one mana of the chosen color.\n"
        "{T}: Add two mana of the chosen color. Spend this mana only to activate abilities of land sources.",
        mana="BGRUW",
    )
    depot = _card(
        db,
        21,
        "Power Depot",
        "Artifact Land",
        "This land enters tapped.\n{T}: Add {C}.\n"
        "{T}: Add one mana of any color. Spend this mana only to cast artifact spells or activate abilities of artifacts.\n"
        "Modular 1",
        mana="BCGRUW",
    )
    dual = _card(
        db,
        22,
        "Independent Dual",
        "Land",
        "{T}: Add {U} or {R}.\n"
        "{T}: Add one mana of any color. Spend this mana only to cast planeswalker spells.",
        mana="WUBRG",
    )
    _card(
        db,
        23,
        "Ambiguous Restriction",
        "Land",
        "{T}: Add one mana of any color.\nSpend this mana only to cast planeswalker spells.",
        mana="WUBRG",
    )
    unknown = _card(
        db,
        24,
        "Unproven Chosen Colour",
        "Land",
        "{T}: Add one mana of the chosen color.\n"
        "{T}: Add one mana of any color. Spend this mana only to cast planeswalker spells.",
        mana="WUBRG",
    )
    # Tracked Avatar Oracle and the Wizards release notes corroborate the
    # separate cost: the Lesson or Shrine restriction is not on the paid mode.
    lotus = _card(
        db,
        25,
        "White Lotus Hideout",
        "Land",
        "{T}: Add {C}.\n"
        "{T}: Add one mana of any color. Spend this mana only to cast a Lesson or Shrine spell.\n"
        "{1}, {T}: Add one mana of any color.",
        mana="BCGRUW",
    )
    variable = _card(
        db,
        26,
        "Unproven Variable Payment",
        "Land",
        "{T}: Add one mana of any color. Spend this mana only to cast a Lesson or Shrine spell.\n"
        "{X}, {T}: Add one mana of any color.",
        mana="WUBRG",
    )
    additional_condition = _card(
        db,
        27,
        "Unproven Additional Condition",
        "Land",
        "{T}: Add one mana of any color. Spend this mana only to cast a Lesson or Shrine spell.\n"
        "{1}, {T}: Add one mana of any color. Activate only during your turn.",
        mana="WUBRG",
    )
    paid_restricted = _card(
        db,
        28,
        "Still Restricted",
        "Land",
        "{T}: Add {C}.\n"
        "{1}, {T}: Add one mana of any color. Spend this mana only to cast a Lesson or Shrine spell.",
        mana="BCGRUW",
    )
    expected = {
        "fixing": {sunken, dual, lotus},
        "conditional_fixing": {sunken, lotus},
        "restricted_fixing": {
            sunken,
            depot,
            dual,
            unknown,
            lotus,
            variable,
            additional_condition,
            paid_restricted,
        },
        "colorless_mana": {depot, lotus, paid_restricted},
    }
    for facet, ids in expected.items():
        listing = _query(db, SCOPE, group="lands", facet=facet)
        assert {row["oracle_id"] for row in listing["rows"]} == ids
        assert all(not row["guide_notes"] for row in listing["rows"])

    detail = _query(db, SCOPE, oracle_id=sunken)
    assert "tapped_text" in detail["facts"]
    assert "chosen_color_on_entry" in detail["facts"]
    assert "restricted_colored_mana" in detail["facts"]
    assert detail["produced_colors"] == []
    assert detail["guide_roles"] == []
    depot_detail = _query(db, SCOPE, oracle_id=depot)
    assert "restricted_colored_mana" in depot_detail["facts"]
    assert depot_detail["produced_colors"] == []
    assert _query(db, SCOPE, oracle_id=dual)["produced_colors"] == ["U", "R"]
    lotus_detail = _query(db, SCOPE, oracle_id=lotus)
    assert "paid_color_fixing" in lotus_detail["facts"]
    assert "chosen_color_on_entry" not in lotus_detail["facts"]
    assert lotus_detail["produced_colors"] == []


def test_opt_in_explicit_guide_order_is_global_before_pagination(db):
    pick = _card(db, 2, "Vronos, Masked Inquisitor", "Planeswalker", "+1: Draw a card.")
    for i in range(10, 36):
        _card(db, i, f"Alphabetical card {i}", "Planeswalker", "+1: Draw a card.")
    before = db.total_changes
    default = _query(db, SCOPE, guide_loader=load_notes)
    page_one = _query(db, SCOPE, sort="guide_first", guide_loader=load_notes)
    page_two = _query(db, SCOPE, sort="guide_first", guide_loader=load_notes, offset=20)

    assert default["rows"][0]["oracle_id"] == _id(10)
    assert "evidence_order" not in default
    assert page_one["rows"][0]["oracle_id"] == pick
    assert page_one["rows"][0]["guide_notes"][0]["recommendation"] is not None
    assert [row["oracle_id"] for row in page_one["rows"][1:]] == [_id(i) for i in range(10, 29)]
    assert [row["oracle_id"] for row in page_two["rows"]] == [_id(i) for i in range(29, 36)]
    assert page_one["next_offset"] == 20
    assert page_two["next_offset"] is None
    assert page_one["evidence_order"] == page_two["evidence_order"] == "attributed_guide_only"
    assert db.total_changes == before


@pytest.mark.parametrize(
    ("variant", "same_citation"),
    [
        ("identical", True),
        ("uppercase_host", True),
        ("https_default_port", True),
        ("zero_padded_default_port", True),
        ("empty_port", True),
        ("path", False),
        ("query", False),
        ("fragment", False),
        ("empty_query", False),
        ("empty_fragment", False),
        ("invalid_port", False),
        ("invalid_credentials", False),
    ],
)
@pytest.mark.parametrize(
    "negative_relation", ["conditional", "discussed", "mention", "listed_in_example"]
)
def test_guides_sort_suppresses_only_equivalent_conflicting_citation(
    db, tmp_path, variant, same_citation, negative_relation
):
    import json

    from commander_lab.studio._tam_guide import JSON_TEXT

    earlier = _card(db, 2, "A standard alternative", "Land", "{T}: Add {C}.")
    pick = _card(db, 3, "Evolving Wilds", "Land", "Printed effect.")
    pack = json.loads(JSON_TEXT)
    card = next(row for row in pack["cards"] if row["oracle_name"] == "Evolving Wilds")
    (positive,) = card["guide"]
    source = pack["guide_sources"][positive["source"]]
    shown_url = source["url"]
    scheme, _separator, tail = shown_url.partition("://")
    authority, _slash, path = tail.partition("/")
    alias = {
        "identical": shown_url,
        "uppercase_host": f"{scheme}://{authority.upper()}/{path}",
        "https_default_port": f"{scheme}://{authority}:443/{path}",
        "zero_padded_default_port": f"{scheme}://{authority}:0443/{path}",
        "empty_port": f"{scheme}://{authority}:/{path}",
        "path": shown_url + "/another-section",
        "query": shown_url + "?edition=other",
        "fragment": shown_url + "#another-section",
        "empty_query": shown_url + "?",
        "empty_fragment": shown_url + "#",
        "invalid_port": f"{scheme}://{authority}:444/{path}",
        "invalid_credentials": f"{scheme}://not-authorized@{authority}/{path}",
    }[variant]
    duplicate_source = "same-publication-under-alias"
    pack["guide_sources"][duplicate_source] = {**source, "url": alias}
    negative = {
        "source": duplicate_source,
        "relationship": negative_relation,
        "locator": positive["locator"] + " ",
    }
    file = tmp_path / "guide.json"
    source_pairs = (
        [(shown_url, alias), (alias, shown_url)] if same_citation else [(shown_url, alias)]
    )
    # Equivalent spellings must each be tested as the displayed, positive citation.
    assert [shown for shown, _ in source_pairs] == (
        [shown_url, alias] if same_citation else [shown_url]
    )
    for displayed, conflicting in source_pairs:
        source["url"] = displayed
        pack["guide_sources"][duplicate_source]["url"] = conflicting
        for notes in ((positive, negative), (negative, positive)):
            card["guide"] = list(notes)
            file.write_text(json.dumps(pack), encoding="utf-8")
            rows = _query(
                db,
                SCOPE,
                group="lands",
                sort="guide_first",
                guide_loader=partial(load_notes, path=file),
            )["rows"]
            assert [row["oracle_id"] for row in rows] == (
                [earlier, pick] if same_citation else [pick, earlier]
            )
            # Normalization only changes evidence identity, never the displayed source.
            (recommendation,) = next(row["guide_notes"] for row in rows if row["oracle_id"] == pick)
            assert recommendation["source_url"] == displayed
            assert recommendation["recommendation"] is not None


def test_evidence_first_order_is_global_before_pagination(db, monkeypatch):
    weak = _card(db, 2, "A weak evidence", "Planeswalker", "+1: Draw a card.")
    strong = _card(db, 3, "Z strong evidence", "Planeswalker", "+1: Draw a card.")
    for n in range(10, 30):
        _card(db, n, f"Alphabetical card {n}", "Planeswalker", "+1: Draw a card.")
    cohort = "tam:edhrec_bracket:4"
    spec = projection._EDHREC_SOURCES[4]
    source_id = seed_order_source(db, spec)
    db.execute(
        "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'synthetic')",
        (cohort, TAM_COMMANDER_NAME),
    )
    for name, oid, numerator in [
        ("A weak evidence", weak, 2),
        ("Z strong evidence", strong, 199),
    ]:
        db.execute(
            "INSERT INTO observation(card_name, metric, cohort, numerator, denominator, "
            "data_class, snapshot, source_id, oracle_id) "
            "VALUES (?, 'inclusion_pct', ?, ?, 209, ?, ?, ?, ?)",
            (name, cohort, numerator, OBSERVED_THEME_DATA_CLASS, spec.day, source_id, oid),
        )
    before = db.total_changes
    default = _query(db, SCOPE)
    page_one = _query(db, SCOPE, sort="evidence_first")
    page_two = _query(db, SCOPE, sort="evidence_first", offset=20)

    assert default["rows"][0]["oracle_id"] == weak
    assert page_one["evidence_order"] == "evidence_first"
    assert page_one["rows"][0]["oracle_id"] == strong
    assert page_one["rows"][0]["evidence"]["winning_bracket"] == 4
    assert page_one["rows"][0]["evidence"]["winning_source"] == "edhrec"
    assert any(
        row["selected"] and row["n"] == 199 and row["total"] == 209
        for row in page_one["rows"][0]["evidence"]["cohorts"]
    )
    # Weak recorded evidence still outranks unknown evidence on page one.
    assert page_one["rows"][1]["oracle_id"] == weak
    assert len(page_two["rows"]) == 2
    assert page_one["next_offset"] == 20
    assert page_two["next_offset"] is None
    assert db.total_changes == before

    # The scan cap bounds the checked subset and is reported, never hidden.
    monkeypatch.setattr(discovery, "SCAN_LIMIT", 3)
    limited = _query(db, SCOPE, sort="evidence_first")
    assert limited["limited"] is True
    assert len(limited["rows"]) == 3


def test_detail_displays_exact_registered_bracket_evidence_once(db):
    chandra = _card(db, 2, "Chandra, Torch of Defiance", "Planeswalker", "+1: Add {R}{R}.")
    tomik = _card(db, 3, "Tomik, Orzhov Lawmage", "Creature", "Flying.")
    for bracket, name, oid, n, total in (
        (4, "Chandra, Torch of Defiance", chandra, 109, 209),
        (3, "Tomik, Orzhov Lawmage", tomik, 272, 763),
    ):
        cohort = f"tam:edhrec_bracket:{bracket}"
        spec = projection._EDHREC_SOURCES[bracket]
        source = seed_order_source(db, spec)
        db.execute(
            "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'synthetic')",
            (cohort, TAM_COMMANDER_NAME),
        )
        db.execute(
            "INSERT INTO observation(card_name, metric, cohort, numerator, denominator, "
            "data_class, snapshot, source_id, oracle_id) VALUES (?, 'inclusion_pct', ?, ?, ?, ?, ?, ?, ?)",
            (name, cohort, n, total, OBSERVED_THEME_DATA_CLASS, spec.day, source, oid),
        )
    before = db.total_changes
    for oid, bracket, n, total in ((chandra, 4, 109, 209), (tomik, 3, 272, 763)):
        detail = _query(db, SCOPE, oracle_id=oid)
        assert any(
            row["source"] == "edhrec"
            and row["bracket"] == bracket
            and row["n"] == n
            and row["total"] == total
            for row in detail["evidence"]["cohorts"]
        )
        assert not any(
            row["cohort"]
            in {
                f"tam:{source}_bracket:{b}" for source in ("edhrec", "archidekt") for b in (3, 4, 5)
            }
            for row in detail["inclusion"]
        )
    assert db.total_changes == before


@pytest.mark.parametrize("damage", ("wrong_name", "unregistered", "wrong_date", "duplicate"))
def test_detail_never_displays_or_credits_unverified_bracket_fractions(db, damage):
    oid = _card(db, 2, "Chandra, Torch of Defiance", "Planeswalker", "+1: Add {R}{R}.")
    cohort = "tam:edhrec_bracket:4"
    spec = projection._EDHREC_SOURCES[4]
    source = seed_order_source(db, spec)
    db.execute(
        "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'synthetic')",
        (cohort, TAM_COMMANDER_NAME),
    )
    name = "Different canonical name" if damage == "wrong_name" else "Chandra, Torch of Defiance"
    record_source = SOURCE if damage == "unregistered" else source
    day = "2026-01-01" if damage == "wrong_date" else spec.day
    values = (name, cohort, 109, 209, OBSERVED_THEME_DATA_CLASS, day, record_source, oid)
    sql = (
        "INSERT INTO observation(card_name, metric, cohort, numerator, denominator, "
        "data_class, snapshot, source_id, oracle_id) VALUES (?, 'inclusion_pct', ?, ?, ?, ?, ?, ?, ?)"
    )
    db.execute(sql, values)
    if damage == "duplicate":
        db.execute(sql, (name, cohort, 110, 209, OBSERVED_THEME_DATA_CLASS, day, source, oid))
    before = db.total_changes
    detail = _query(db, SCOPE, oracle_id=oid)
    assert not any(
        row.get("n") is not None or row.get("total") is not None
        for row in (detail["evidence"] or {}).get("cohorts", [])
    )
    assert not any(row["cohort"] == cohort for row in detail["inclusion"])
    listing = _query(db, SCOPE, sort="evidence_first")
    row = next(row for row in listing["rows"] if row["oracle_id"] == oid)
    assert row["evidence"] is None or row["evidence"]["winning_bracket"] is None
    assert db.total_changes == before


def test_discovery_detail_retains_guide_conditions_and_source_stamp(db):
    oid = _card(db, 2, "Contextual pick", "Enchantment", "Proliferate.")
    cohort = "tam:guide:foiltilt"
    spec = projection._GUIDE_PACKS[2]
    source_id = seed_order_source(db, spec)
    db.execute(
        "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'synthetic')",
        (cohort, TAM_COMMANDER_NAME),
    )
    db.executemany(
        "INSERT INTO observation(card_name, metric, cohort, data_class, url, snapshot, "
        "source_id, oracle_id, bracket_reported, role, condition) "
        "VALUES ('Contextual pick', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                "guide_recommendation",
                cohort,
                OBSERVED_THEME_DATA_CLASS,
                "https://DECKS.FOILTILT.COM:443/treaty-violation/",
                spec.day,
                source_id,
                oid,
                "4",
                "protection",
                None,
            ),
            (
                "guide_recommended_cut",
                cohort,
                OBSERVED_THEME_DATA_CLASS,
                FOILTILT,
                spec.day,
                source_id,
                oid,
                None,
                "cut",
                "B2-floor experiment",
            ),
        ],
    )
    before = db.total_changes
    obj = _query(db, SCOPE, oracle_id=oid)
    rendered = obj["evidence"]
    assert rendered["available"] and rendered["guide_conflict"]
    assert not rendered["guide_recommended"]
    rows = {row["kind"]: row for row in rendered["guides"]}
    assert set(rows) == {"recommended", "recommended_cut"}
    assert rows["recommended"]["bracket_reported"] == "4"
    assert rows["recommended"]["url"] == rows["recommended_cut"]["url"] == FOILTILT
    assert rows["recommended_cut"]["condition"] == "B2-floor experiment"
    assert rows["recommended_cut"]["retrieved_at"] == spec.day
    assert rows["recommended_cut"]["snapshot_ref"] == evidence._snapshot_ref(source_id, spec.digest)
    assert "PRIVATE TITLE" not in repr(rows) and spec.digest not in repr(rows)
    assert db.total_changes == before


def test_guide_preference_never_infers_brackets_or_promotes_a_listing(db):
    earlier = _card(db, 2, "A standard alternative", "Land", "{T}: Add {C}.")
    listed = _card(db, 3, "Exotic Orchard", "Land", "{T}: Add one mana of any color.")
    discussed = _card(db, 4, "Command Tower", "Land", "{T}: Add one mana of any color.")
    listing = _query(db, SCOPE, group="lands", sort="guide_first", guide_loader=load_notes)
    assert [row["oracle_id"] for row in listing["rows"]] == [earlier, discussed, listed]
    assert [row["guide_notes"][0]["relationship"] for row in listing["rows"][1:]] == [
        "discussed",
        "listed_in_example",
    ]
    assert listing["evidence_order"] == "attributed_guide_only"
    assert all(row["sample"] is None for row in listing["rows"])


def test_guide_preference_never_counts_repeated_positive_citations_twice(db, tmp_path):
    import json

    from commander_lab.studio._tam_guide import JSON_TEXT

    earlier = _card(db, 2, "A standard alternative", "Planeswalker", "+1: Draw a card.")
    elspeth = _card(db, 3, "Elspeth, Sun's Champion", "Planeswalker", "+1: Draw a card.")
    vronos = _card(db, 4, "Vronos, Masked Inquisitor", "Planeswalker", "+1: Draw a card.")
    pack = json.loads(JSON_TEXT)
    card = next(row for row in pack["cards"] if row["oracle_name"] == "Vronos, Masked Inquisitor")
    (positive,) = card["guide"]
    repeated = dict(positive, locator=positive["locator"] + " ")
    card["guide"].extend([repeated, repeated])
    file = tmp_path / "guide.json"
    file.write_text(json.dumps(pack), encoding="utf-8")
    guide_loader = partial(load_notes, path=file)
    default = _query(db, SCOPE, guide_loader=guide_loader)
    preferred = _query(db, SCOPE, guide_loader=guide_loader, sort="guide_first")
    assert [row["oracle_id"] for row in default["rows"]] == [earlier, elspeth, vronos]
    assert [row["oracle_id"] for row in preferred["rows"]] == [elspeth, vronos, earlier]
    assert preferred["evidence_order"] == "attributed_guide_only"


def test_guide_order_requires_a_checked_date_without_removing_a_published_note(db, tmp_path):
    import json

    from commander_lab.studio._tam_guide import JSON_TEXT

    earlier = _card(db, 2, "A standard alternative", "Land", "{T}: Add {C}.")
    pick = _card(db, 3, "Evolving Wilds", "Land", "Printed effect.")
    pack = json.loads(JSON_TEXT)
    card = next(row for row in pack["cards"] if row["oracle_name"] == "Evolving Wilds")
    (positive,) = card["guide"]
    source = pack["guide_sources"][positive["source"]]
    source["published_on"], source["observed_on"] = "2026-10-12", None
    file = tmp_path / "guide.json"
    file.write_text(json.dumps(pack), encoding="utf-8")
    rows = _query(
        db,
        SCOPE,
        group="lands",
        sort="guide_first",
        guide_loader=partial(load_notes, path=file),
    )["rows"]
    assert [row["oracle_id"] for row in rows] == [earlier, pick]
    (note,) = rows[1]["guide_notes"]
    assert note["source_date"] == "2026-10-12"
    assert note["recommendation"] is not None


@pytest.mark.parametrize(
    ("name", "oid", "kind", "group", "yes", "no", "recommended"),
    [
        (
            "Gideon's Memorial",
            "c8f08704-7330-4fa9-b456-2e96aa252a2c",
            "Artifact",
            "support",
            "walker_cast_only",
            "tam_symbol",
            False,
        ),
        (
            "Chromatic Lantern",
            "539f5396-d99a-417d-a84c-dff7930b5900",
            "Artifact",
            "support",
            "tam_symbol",
            "walker_cast_only",
            True,
        ),
        (
            "Terramorphic Expanse",
            "1bd3e453-aa21-4ee6-95c2-d6d920ee8e7a",
            "Land",
            "lands",
            "delayed_fixing",
            "tam_symbol",
            True,
        ),
        (
            "The Eternal Wanderer",
            "20a1671d-e8a4-4cf1-87a7-f2f6319f4b9e",
            "Legendary Planeswalker",
            "planeswalkers",
            "self_combat",
            "team_combat",
            False,
        ),
        (
            "The Eternal Wanderer",
            "20a1671d-e8a4-4cf1-87a7-f2f6319f4b9e",
            "Legendary Planeswalker",
            "planeswalkers",
            "blocker_now",
            "blocker_later",
            False,
        ),
        (
            "Saheeli, Sublime Artificer",
            "ab655810-f67e-4576-9174-35b16f5e3235",
            "Planeswalker",
            "planeswalkers",
            "blocker_later",
            "blocker_now",
            False,
        ),
        (
            "Blasphemous Act",
            "7a2484a9-04fd-41a0-8224-610c1c07ed10",
            "Sorcery",
            "support",
            "board_density",
            "opponent_turns",
            False,
        ),
        (
            "Birds of Paradise",
            "d3a0b660-358c-41bd-9cd2-41fbf3491b1a",
            "Creature",
            "support",
            "tam_symbol",
            "conditional_symbol",
            True,
        ),
        (
            "Teferi's Protection",
            "0d4ecdb1-ec90-497f-a7a4-1c68092b8757",
            "Instant",
            "support",
            "wipe_response",
            "grave_rebuild",
            False,
        ),
        (
            "Delighted Halfling",
            "f9d3b046-0b95-4103-a630-4b3fb88bb60b",
            "Creature",
            "support",
            "legendary_cast_only",
            "tam_symbol",
            False,
        ),
        (
            "Wrenn and Realmbreaker",
            "4566fb92-448e-4b3f-9045-9d74323c35d1",
            "Planeswalker",
            "planeswalkers",
            "grave_rebuild",
            "wipe_response",
            True,
        ),
    ],
)
def test_reviewed_job_filters_use_pinned_id_and_do_not_create_recommendations(
    db, name, oid, kind, group, yes, no, recommended
):
    synthetic_id = _card(db, 2, name, kind, "Synthetic catalog row.")
    options = {"group": group, "guide_loader": load_notes}
    assert _query(db, SCOPE, facet=yes, **options)["rows"] == []
    db.execute("UPDATE scryfall_card SET oracle_id = ? WHERE oracle_id = ?", (oid, synthetic_id))
    baseline = db.total_changes
    (row,) = _query(db, SCOPE, facet=yes, **options)["rows"]
    assert row["oracle_id"] == oid and row["ownership"] == "unknown" and row["sample"] is None
    (note,) = row["guide_notes"]
    assert yes in note["jobs"] and no not in note["jobs"]
    if name == "Gideon's Memorial":
        assert "noncombat damage" in note["note_en"]
        assert "kein Kampfschaden" in note["note_de"]
    assert note["mechanics_url"].startswith("https://scryfall.com/card/")
    assert _query(db, SCOPE, oracle_id=oid, **options)["guide_notes"] == [note]
    assert _query(db, SCOPE, facet=no, **options)["rows"] == []
    assert bool(_query(db, SCOPE, facet="guide", **options)["rows"]) is recommended
    assert (note["recommendation"] is not None) is recommended
    assert db.total_changes == baseline
    _card(db, 3, name, kind, "Separate identity with the same name.")
    assert _query(db, SCOPE, facet=yes, **options)["rows"] == []


@pytest.mark.parametrize(
    "damage", ["wrong_id", "unknown_job", "no_mechanics_url", "duplicate_card"]
)
def test_invalid_mechanical_profile_never_grants_a_job(db, tmp_path, damage):
    import json

    from commander_lab.studio._tam_guide import JSON_TEXT

    pack = json.loads(JSON_TEXT)
    card = next(row for row in pack["cards"] if row["oracle_name"] == "Chromatic Lantern")
    pack["cards"] = [card]
    fake = _card(db, 2, card["oracle_name"], "Artifact", "Printed effect.")
    db.execute("UPDATE scryfall_card SET oracle_id=? WHERE oracle_id=?", (card["oracle_id"], fake))
    if damage == "wrong_id":
        card["job_profile"]["oracle_id"] = fake
    elif damage == "unknown_job":
        card["job_profile"]["jobs"].append("suggested_purchase")
    elif damage == "no_mechanics_url":
        pack["mechanics_sources"][card["mechanics"]["source"]]["url"] = ""
    else:
        pack["cards"].append(card)
    path = tmp_path / "guide.json"
    path.write_text(json.dumps(pack, ensure_ascii=False))
    notes = load_notes(db, path=path)
    assert notes and not any(note.jobs for note in notes)


@pytest.mark.parametrize("blank_locales", [("en",), ("de",), ("en", "de")])
def test_reviewed_job_rejects_whitespace_only_mechanics_in_either_locale(
    db, tmp_path, blank_locales
):
    import json
    from dataclasses import replace

    from commander_lab.studio._tam_guide import JSON_TEXT

    pack = json.loads(JSON_TEXT)
    card = next(row for row in pack["cards"] if row["oracle_name"] == "Chromatic Lantern")
    pack["cards"] = [card]
    oid = card["oracle_id"]
    fake = _card(db, 2, card["oracle_name"], "Artifact", "Printed effect.")
    db.execute("UPDATE scryfall_card SET oracle_id=? WHERE oracle_id=?", (oid, fake))
    authentic = load_notes(db)
    (note,) = authentic
    assert "tam_symbol" in note.jobs
    for locale in blank_locales:
        card["mechanics"]["text"][locale] = " \t "
    path = tmp_path / "guide.json"
    path.write_text(json.dumps(pack, ensure_ascii=False))
    loaded = load_notes(db, path=path)
    assert _query(db, SCOPE, group="support", facet="tam_symbol", guide_notes=loaded)["rows"] == []
    malformed = (replace(note, **{f"note_{locale}": " \t " for locale in blank_locales}),)
    assert (
        _query(db, SCOPE, group="support", facet="tam_symbol", guide_notes=malformed)["rows"] == []
    )


def test_non_land_mana_rock_fixing_is_proven_not_unknown(db):
    rock = _card(
        db,
        40,
        "Prism Rock",
        "Artifact",
        "Proliferate. {T}: Add one mana of any color.",
        mana="WUBRG",
    )
    detail = _query(db, SCOPE, oracle_id=rock)
    assert "fixing" in detail["facts"]
    assert detail["decision"]["cast_planeswalkers"] == {
        "status": "proven",
        "colors": ["W", "U", "B", "R", "G"],
    }
    assert detail["decision"]["tam_activation"]["status"] == "proven"


@pytest.mark.parametrize("locale", ("en", "de"))
def test_detail_ordering_copy_depends_on_actual_delivered_evidence(locale):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    static = (
        Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static/tam_discovery.js"
    )
    source = static.read_text(encoding="utf-8")
    assert 'answer.evidence_order === "evidence_first" ? item.evidence : null' in source
    assert "loadDetail(item.oracle_id, event.currentTarget, listedEvidence)" in source
    assert "evidenceSources(h, item, listedEvidence)" in source
    start, stop = source.index("  function evidenceSources("), source.index("  function mount(")
    script = r"""
const assert = require("node:assert/strict");
const locale = process.argv[1];
const copy = (en, de) => locale === "de" ? de : en;
const h = (tag, attrs, ...parts) => parts.filter(Boolean).join(" ");
const B3 = {source:"edhrec", bracket:3, selected:true, reason:"eligible", n:40, total:100, snapshot_ref:"A"};
const B4 = {...B3, bracket:4, n:50, snapshot_ref:"B"};
const view = {available:true, winning_source:"edhrec", winning_bracket:4, guide_recommended:true,
  cohorts:[B3,B4], guides:[]};
const item = {evidence:view};
const actuallyUsed = copy("Used for ordering", "Für Sortierung verwendet");
const topBracket = copy("Ordering input if Evidence first is selected", "Sortiergrundlage bei Auswahl von Evidenz zuerst");
const otherBracket = copy("Eligible, not used", "Zulässig, nicht verwendet");
const usedGuide = copy("Guide credit applied once.", "Guide-Bonus einmal berücksichtigt.");
const availableGuide = copy("Guide credit counts once in Evidence first.", "Bei Evidenz zuerst zählt der Guide-Bonus einmal.");
const ordinary = evidenceSources(h, item, null);
assert.ok(!ordinary.includes(actuallyUsed) && !ordinary.includes(usedGuide));
assert.ok(ordinary.includes(topBracket) && ordinary.includes(availableGuide));
const ordered = evidenceSources(h, item, view);
assert.ok(ordered.includes(actuallyUsed) && ordered.includes(usedGuide));
assert.ok(ordered.includes(otherBracket) && !ordered.includes(topBracket));
assert.equal(ordered.split(actuallyUsed).length, 2);
const stale = evidenceSources(h, item, {...view, cohorts:[B3, {...B4,n:41}], guide_recommended:false});
assert.ok(!stale.includes(actuallyUsed) && !stale.includes(usedGuide));
assert.ok(stale.includes(topBracket) && stale.includes(availableGuide));
const scope = copy("strategy, card role or table size", "Strategie, Kartenrolle oder Tischgröße");
assert.ok(ordinary.includes(scope) && ordered.includes(scope));
const detail = cohorts => evidenceSources(h, {evidence:{...view, cohorts, winning_bracket:null,
  guide_recommended:false, guides:[{kind:"mention", source:"Sample", role:"Protection", url:"https://example.org/"}]}}, null);
const thin = {...B3, bracket:5, total:10, n:null, reason:"unknown", snapshot_ref:"B5"};
for (const n of [763, 769]) {
  const text = detail([{...B3, n:12, total:n, snapshot_date:"2026-11-17"}, thin]);
  assert.ok(text.includes("12/" + n) && text.includes("2026-11-17"));
  assert.ok(!text.includes("12/" + (n === 763 ? 769 : 763)));
  assert.ok(text.includes(copy("Unknown / 10", "Unbekannt / 10")) && !text.includes("0/10"));
  assert.ok(text.includes("EDHREC B5") && text.includes("Protection") && text.includes(scope));
}
assert.ok(!detail([]).includes(scope));
assert.ok(!ordinary.includes(copy("Top qualifying bracket", "Stärkster zulässiger Bracket-Beleg")));
"""
    subprocess.run([node, "-e", source[start:stop] + script, locale], check=True, timeout=15)


def test_all_walkers_use_exact_cards_and_faces_without_requiring_a_guide(db):
    back_walker = _card(
        db,
        43,
        "Quiet Scholar // Awakened Sage",
        "Legendary Creature — Human Wizard // Legendary Planeswalker — Sage",
        "Draw a card, then discard a card.\n//\n+1: Draw a card.",
    )
    db.execute("UPDATE scryfall_card SET layout = 'transform' WHERE oracle_id = ?", (back_walker,))
    guide_pick = _card(db, 44, "First Walker", "Legendary Planeswalker — First", "+1: Draw a card.")
    _card(db, 45, "Walker Fan", "Creature — Human", "Whenever a planeswalker enters, draw a card.")
    _card(db, 46, "Wrong type", "Creature — Planeswalker Fan", "Draw a card.")
    _card(
        db, 47, "Not legal", "Legendary Planeswalker — Excluded", "+1: Draw a card.", legal="banned"
    )
    _card(
        db,
        48,
        "Missing face // False Sage",
        "Creature — Human // Legendary Planeswalker — Sage",
        "Draw a card.",
    )
    guide_notes = (_guide(guide_pick, "First Walker"),)
    before = db.total_changes
    full = _query(db, SCOPE, group="planeswalkers", facet="all", guide_notes=guide_notes)
    assert [row["oracle_id"] for row in full["rows"]] == [guide_pick, back_walker]
    assert full["rows"][1]["guide_notes"] == [] and full["next_offset"] is None
    curated = _query(db, SCOPE, group="planeswalkers", facet="guide", guide_notes=guide_notes)
    assert [row["oracle_id"] for row in curated["rows"]] == [guide_pick]
    found = _query(db, SCOPE, group="planeswalkers", facet="all", query="AWAKENED SAGE")
    assert [row["oracle_id"] for row in found["rows"]] == [back_walker]
    detail = _query(db, SCOPE, oracle_id=back_walker)
    assert detail["oracle_id"] == back_walker and detail["groups"] == ["planeswalkers"]
    assert "Awakened Sage" in detail["name"] and "+1: Draw a card." in detail["oracle_text"]
    assert db.total_changes == before


@pytest.mark.parametrize("locale", ("en", "de"))
def test_all_walkers_shortcut_mount_preserves_scope_owned_and_sort(locale):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    static = (
        Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static/tam_discovery.js"
    )
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const [static, locale] = process.argv.slice(1);
const copy = (en, de) => locale === "de" ? de : en;
const currentScope = {deck_id:"tam", branch:"B", revision_id:"R", draft_stamp:"stamp", epoch:9};
const document = {activeElement:null};
const engine = vm.runInNewContext(fs.readFileSync(static, "utf8") + "\nStudioTamDiscovery",
  {document, URLSearchParams, StudioLocale:{text:copy}});
function h(tag, attrs, ...children) {
  return {tag, attrs, children, isConnected:true, events:{},
    value:attrs.value ?? (tag === "select" ? children[0].attrs.value : ""), checked:false,
    get textContent() {return this.children.filter(Boolean).map(part =>
      typeof part === "string" ? part : part.textContent).join(" ");},
    set textContent(value) {this.replaceChildren(value);},
    replaceChildren(...parts) {this.children=parts;},
    append(...parts) {this.children.push(...parts);},
    contains(child) {return this === child || this.children.some(part => part?.contains?.(child));},
    setAttribute(key,value) {this.attrs[key]=value;},
    removeAttribute(key) {delete this.attrs[key];},
    focus() {document.activeElement=this;},
    addEventListener(key,listener) {this.events[key]=listener;}};
}
const find = (node, match) => !node?.tag ? null : match(node) ? node
  : node.children.map(child => find(child, match)).find(Boolean);
const calls = [];
let live = true, empty = false;
const tick = () => new Promise(resolve => setImmediate(resolve));
const app = engine.mount({h, scope:() => currentScope, live:() => live, api:async url => {
  const request = new URL(url, "http://localhost");
  assert.equal(request.pathname, "/api/tam/discovery");
  calls.push(Object.fromEntries(request.searchParams));
  if (empty) return {rows:[], next_offset:null, limited:true};
  return {rows:[{oracle_id:"oid", name:"Local Walker", type_line:"Planeswalker",
    ownership:"owned", guide_notes:[]}], next_offset:null, limited:true};
}});
const button = (en,de) => find(app.panel, n => n.tag === "button" && n.textContent === copy(en,de));
const controls = n => find(app.panel, n);
const group = controls(n => n.tag === "select" && n.attrs["aria-label"] === copy("Card group","Kartengruppe"));
const facet = controls(n => n.tag === "select" &&
  n.attrs["aria-label"] === copy("Evidence or role filter","Beleg- oder Rollenfilter"));
const sort = controls(n => n.tag === "select" && n.attrs["aria-label"] === copy("Result order","Treffersortierung"));
const all = button("All Planeswalkers", "Alle Planeswalker");
const guide = button("Guide walker picks", "Planeswalker aus Guides");
const owned = button("My collection", "Meine Sammlung");
const search = controls(n => n.attrs.id === "tam-discovery-query");
const status = controls(n => n.attrs.class === "tam-result-status");
const press = async n => {n.attrs.onclick({currentTarget:n}); await tick();};
(async () => {
  assert.ok(all && guide && owned);
  const quick = controls(n => n.attrs.class === "tam-quick");
  assert.equal(quick.children[0], all);
  assert.match(all.attrs.class, /\bprimary\b/);
  const hint = controls(n => n.attrs.id === all.attrs["aria-describedby"]);
  assert.match(hint.textContent, copy(/local Commander-legal catalog.*without guide/i,
    /lokaler Commander-legaler Katalog.*ohne Guide/i));
  app.open(); await tick();
  await press(guide);
  assert.equal(guide.attrs["aria-pressed"], "true");
  await press(owned);
  sort.value="name_desc"; sort.events.change(); await tick();
  search.value="previous query";
  await press(all);
  assert.equal(group.value,"planeswalkers");
  assert.equal(facet.value,"all");
  assert.equal(search.value,"");
  assert.equal(owned.attrs["aria-pressed"], "true");
  assert.equal(all.attrs["aria-pressed"],"true");
  assert.equal(guide.attrs["aria-pressed"],"false");
  assert.deepEqual(calls.at(-1), {deck_id:"tam", branch:"B", revision_id:"R", draft_stamp:"stamp",
    group:"planeswalkers", facet:"all", owned:"true", query:"", sort:"name_desc", offset:"0"});
  assert.match(status.textContent,copy(/on this page.*Coverage is limited/, /auf dieser Seite.*Abdeckung ist begrenzt/));
  assert.doesNotMatch(status.textContent, /catalog total|insgesamt/i);
  await press(button("Mana lands","Farbländer"));
  assert.equal(calls.at(-1).group,"lands");
  assert.equal(calls.at(-1).facet,"fixing");
  await press(button("Table support","Unterstützung für große Tische"));
  assert.equal(calls.at(-1).group,"support");
  assert.equal(calls.at(-1).facet,"multiplayer");
  const catalog = button("All Legal Cards", "Alle legalen Karten");
  const catalogNote = controls(n => n.attrs.id === "tam-all-catalog-note");
  const start = calls.length;
  sort.value="evidence_first";
  await press(catalog);
  assert.equal(group.value,"catalog");
  assert.equal(facet.value,"all");
  assert.equal(facet.disabled,true);
  assert.equal(sort.value,"name_asc");
  assert.equal(catalogNote.hidden,false);
  assert.doesNotMatch(status.textContent,copy(/at least two characters/,/mindestens zwei Zeichen/));
  assert.equal(calls.length,start + 1);
  assert.deepEqual(calls.at(-1), {deck_id:"tam", branch:"B", revision_id:"R", draft_stamp:"stamp",
    group:"catalog", facet:"all", owned:"true", query:"", sort:"name_asc", offset:"0"});
  search.value="Ordinary Witness";
  controls(n => n.tag==="form").events.submit({preventDefault(){}});
  await tick();
  assert.deepEqual(calls.at(-1), {deck_id:"tam", branch:"B", revision_id:"R", draft_stamp:"stamp",
    group:"catalog", facet:"all", owned:"true", query:"Ordinary Witness", sort:"name_asc", offset:"0"});
  assert.equal(catalog.attrs["aria-pressed"],"true");
  assert.match(status.textContent,copy(/Coverage is limited/,/Abdeckung ist begrenzt/));
  await press(all);
  assert.equal(catalogNote.hidden,true);
  assert.equal(facet.disabled,false);
  assert.equal(calls.at(-1).group,"planeswalkers");
  empty=true;
  await press(guide);
  search.value="Ordinary Witness";
  controls(n => n.tag==="form").events.submit({preventDefault(){}});
  await tick();
  assert.match(status.textContent,copy(/current filters.*Coverage is limited/, /aktuellen Filtern.*Abdeckung ist begrenzt/));
  const broaden = button("Search all card names, including unowned", "Alle Kartennamen durchsuchen, auch ohne Besitz");
  assert.equal(broaden.hidden,false);
  assert.equal(calls.at(-1).owned,"true");
  await press(broaden);
  assert.deepEqual(calls.at(-1), {deck_id:"tam", branch:"B", revision_id:"R", draft_stamp:"stamp",
    group:"catalog", facet:"all", owned:"false", query:"Ordinary Witness", sort:"name_asc", offset:"0"});
  assert.equal(document.activeElement,search);
  assert.equal(broaden.hidden,true);
  assert.match(status.textContent,copy(/imported catalog/, /importierten Katalogs/));
  await press(owned);
  assert.equal(broaden.hidden,false);
  assert.match(status.textContent,copy(/current filters/, /aktuellen Filtern/));
  currentScope.epoch++;
  app.recheck();
  assert.equal(broaden.hidden,true);
  const count = calls.length;
  live=false;
  await press(all);
  assert.equal(calls.length,count);
  console.log("All Planeswalkers mounted checks complete: " + locale);
})().catch(error => {console.error(error); process.exitCode=1;});
"""
    result = subprocess.run(
        [node, "-e", script, str(static), locale],
        check=False,
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"All Planeswalkers mounted checks complete: {locale}"
