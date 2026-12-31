"""FAIL-before / PASS-after tests for P1 BUILD Tam parity & unowned Zukauf support."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from commander_lab.studio import (
    DataClass,
    StudioStore,
    builder,
    combos,
    corpus_audit,
    cut_lab,
    deck_diff,
    deck_evidence,
    deck_facts,
    deck_spread,
    decks,
    land_advisor,
    queries,
    rating_board,
    ratings,
    swap,
)
from commander_lab.studio.decks import RevisionCard
from commander_lab.studio.web import create_app

TAM_NAME = "Tam, the Possibility"
TAM_OID = "11111111-1111-4111-8111-111111111111"
TAM_CID = f"scryfall:{TAM_OID}"

CHULANE_NAME = "Chulane, Teller of Tales"
CHULANE_OID = "22222222-2222-4222-8222-222222222222"

# Unowned Zukauf cards (ONLY in scryfall_card, NEVER in card / inventory)
UNOWNED_GC_OID = "33333333-3333-4333-8333-333333333333"
UNOWNED_GC_CID = f"scryfall:{UNOWNED_GC_OID}"
UNOWNED_TUTOR_OID = "44444444-4444-4444-8444-444444444444"
UNOWNED_TUTOR_CID = f"scryfall:{UNOWNED_TUTOR_OID}"
UNOWNED_SWAP_OID = "55555555-5555-4555-8555-555555555555"
UNOWNED_SWAP_CID = f"scryfall:{UNOWNED_SWAP_OID}"
UNOWNED_LAND_OID = "66666666-6666-4666-8666-666666666666"
UNOWNED_LAND_CID = f"scryfall:{UNOWNED_LAND_OID}"
BANNED_OID = "77777777-7777-4777-8777-777777777777"

# Owned collection cards
OWNED_RAMP_OID = "88888888-8888-4888-8888-888888888888"
OWNED_RAMP_CID = "card:test:ramp"
OWNED_RED_OID = "99999999-9999-4999-8999-999999999999"
OWNED_RED_CID = "card:test:red"
OWNED_BLACK_OID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OWNED_BLACK_CID = "card:test:black"
OWNED_FOREST_OID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
OWNED_FOREST_CID = "card:test:forest"

TODAY = date(2026, 12, 30)


def _seed_tam_store(tmp_path: Path) -> StudioStore:
    """Seed a synthetic store where Tam is ONLY in scryfall_card (not in collection)."""
    store = StudioStore.open(tmp_path / "studio")
    src = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title="synthetic-p1",
        sha256="a" * 64,
        snapshot_date="2026-12-20",
    )
    with store.connection as db:
        scryfall_rows = [
            (
                TAM_OID,
                "scry-tam",
                TAM_NAME,
                TAM_NAME,
                "normal",
                "{W}{U}{B}{R}{G}",
                5.0,
                "Legendary Creature — Human Wizard",
                "Proliferate.",
                "WUBRG",
                "legal",
                "[]",
                "",
                0,
            ),
            (
                CHULANE_OID,
                "scry-chulane",
                CHULANE_NAME,
                CHULANE_NAME,
                "normal",
                "{2}{G}{W}{U}",
                5.0,
                "Legendary Creature — Human Druid",
                "Whenever you cast a creature spell, draw a card.",
                "WUG",
                "legal",
                "[]",
                "",
                0,
            ),
            (
                UNOWNED_GC_OID,
                "scry-gc",
                "Rhystic Study",
                "Rhystic Study",
                "normal",
                "{2}{U}",
                3.0,
                "Enchantment",
                "Whenever an opponent casts a spell, you may draw a card.",
                "U",
                "legal",
                "[]",
                "",
                1,
            ),
            (
                UNOWNED_TUTOR_OID,
                "scry-tutor",
                "Demonic Tutor",
                "Demonic Tutor",
                "normal",
                "{1}{B}",
                2.0,
                "Sorcery",
                "Search your library for a card.",
                "B",
                "legal",
                "[]",
                "",
                1,
            ),
            (
                UNOWNED_SWAP_OID,
                "scry-swap",
                "Arcane Signet",
                "Arcane Signet",
                "normal",
                "{2}",
                2.0,
                "Artifact",
                "{T}: Add one mana of any color in your commander's color identity.",
                "",
                "legal",
                "[]",
                "WUBRG",
                0,
            ),
            (
                UNOWNED_LAND_OID,
                "scry-land",
                "Exotic Orchard",
                "Exotic Orchard",
                "normal",
                "",
                0.0,
                "Land",
                "{T}: Add one mana of any color that a land an opponent controls could produce.",
                "",
                "legal",
                "[]",
                "WUBRG",
                0,
            ),
            (
                BANNED_OID,
                "scry-banned",
                "Black Lotus",
                "Black Lotus",
                "normal",
                "{0}",
                0.0,
                "Artifact",
                "{T}, Sacrifice Black Lotus: Add three mana of any one color.",
                "",
                "banned",
                "[]",
                "WUBRG",
                0,
            ),
            (
                OWNED_RAMP_OID,
                "scry-owned-ramp",
                "Cultivate",
                "Cultivate",
                "normal",
                "{2}{G}",
                3.0,
                "Sorcery",
                "Search your library for up to two basic land cards.",
                "G",
                "legal",
                "[]",
                "",
                0,
            ),
            (
                OWNED_RED_OID,
                "scry-owned-red",
                "Blasphemous Act",
                "Blasphemous Act",
                "normal",
                "{8}{R}",
                9.0,
                "Sorcery",
                "Blasphemous Act deals 13 damage to each creature.",
                "R",
                "legal",
                "[]",
                "",
                0,
            ),
            (
                OWNED_BLACK_OID,
                "scry-owned-black",
                "Vampiric Tutor",
                "Vampiric Tutor",
                "normal",
                "{B}",
                1.0,
                "Instant",
                "Search your library for a card.",
                "B",
                "legal",
                "[]",
                "",
                1,
            ),
            (
                OWNED_FOREST_OID,
                "scry-owned-forest",
                "Forest",
                "Forest",
                "normal",
                "",
                0.0,
                "Basic Land — Forest",
                "",
                "G",
                "legal",
                "[]",
                "G",
                0,
            ),
        ]
        for row in scryfall_rows:
            db.execute(
                "INSERT INTO scryfall_card("
                "oracle_id, scryfall_id, name, front_name, layout, mana_cost, mana_value, "
                "type_line, oracle_text, color_identity, commander_legality, keywords, "
                "produced_mana, game_changer, source_id"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*row, src),
            )

        # Collection cards ONLY (Tam and UNOWNED_* are intentionally absent from card & inventory!)
        owned_cards = [
            (
                OWNED_RAMP_CID,
                OWNED_RAMP_OID,
                "Cultivate",
                "G",
                "{2}{G}",
                3.0,
                "Sorcery",
                "Search your library for up to two basic land cards.",
                0,
                1,
            ),
            (
                OWNED_RED_CID,
                OWNED_RED_OID,
                "Blasphemous Act",
                "R",
                "{8}{R}",
                9.0,
                "Sorcery",
                "Blasphemous Act deals 13 damage to each creature.",
                0,
                1,
            ),
            (
                OWNED_BLACK_CID,
                OWNED_BLACK_OID,
                "Vampiric Tutor",
                "B",
                "{B}",
                1.0,
                "Instant",
                "Search your library for a card.",
                0,
                1,
            ),
            (
                OWNED_FOREST_CID,
                OWNED_FOREST_OID,
                "Forest",
                "G",
                "",
                0.0,
                "Basic Land — Forest",
                "",
                1,
                1,
            ),
        ]
        for cid, oid, name, colors, mc, mv, tl, txt, basic, legal in owned_cards:
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, mana_cost, "
                "mana_value, type_line, oracle_text, is_basic_land, commander_legal, "
                "legality_verified_at, identity_evidence, source_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2026-12-20', 'scryfall', ?)",
                (cid, oid, name, colors, mc, mv, tl, txt, basic, legal, src),
            )
            db.execute(
                "INSERT INTO inventory VALUES (?, 2, 2, 0, 2, 1, 1, '2026-12-20', ?)",
                (cid, src),
            )

        # Roles for both owned and unowned cards
        role_rows = [
            (UNOWNED_GC_OID, "card_draw"),
            (UNOWNED_TUTOR_OID, "tutor"),
            (UNOWNED_SWAP_OID, "ramp"),
            (OWNED_RAMP_OID, "ramp"),
            (OWNED_RED_OID, "board_wipe"),
            (OWNED_BLACK_OID, "tutor"),
        ]
        for oid, role in role_rows:
            db.execute("INSERT INTO card_role VALUES (?, ?, ?)", (oid, role, src))

        # Playgroup atlas for unowned Rhystic Study
        db.execute(
            "INSERT INTO playgroup_card_atlas("
            "oracle_id, format_mode, card_name, slug, observed_winrate_gap_pp, "
            "ci_95_lower_pp, ci_95_upper_pp, winrate_when_cast_n, fetch_status, "
            "insufficient_sample, source_id, created_at, updated_at"
            ") VALUES (?, 'multiplayer', 'Rhystic Study', 'rhystic-study', 4.5, 2.0, 7.0, 120, 'OK', 0, ?, '2026-12-20', '2026-12-20')",
            (UNOWNED_GC_OID, src),
        )

        # Signals for Tam (including unowned Rhystic Study)
        db.execute(
            "INSERT INTO card_signal(commander_name, signal, card_name, value, numerator, denominator, source_id) "
            "VALUES (?, 'edhrec_commander_inclusion', 'Rhystic Study', 0.65, 65, 100, ?)",
            (TAM_NAME, src),
        )
        db.execute(
            "INSERT INTO card_signal(commander_name, signal, card_name, value, numerator, denominator, source_id) "
            "VALUES (?, 'spellbook_shells', 'Rhystic Study', 4, NULL, NULL, ?)",
            (TAM_NAME, src),
        )

        # Corpus decks for Tam across two SEPARATE cohorts: tam:active_91 (2 decks) and tam:curated_b2_4 (1 deck)
        tam_decks = [
            (
                "tam-active-1",
                "tam:active_91",
                [
                    (TAM_OID, TAM_NAME, "commander", 1),
                    (UNOWNED_GC_OID, "Rhystic Study", "main", 1),
                    (UNOWNED_SWAP_OID, "Arcane Signet", "main", 1),
                    (UNOWNED_LAND_OID, "Exotic Orchard", "main", 1),
                    (OWNED_RAMP_OID, "Cultivate", "main", 1),
                    (OWNED_FOREST_OID, "Forest", "main", 95),
                ],
            ),
            (
                "tam-active-2",
                "tam:active_91",
                [
                    (TAM_OID, TAM_NAME, "commander", 1),
                    (UNOWNED_SWAP_OID, "Arcane Signet", "main", 1),
                    (UNOWNED_LAND_OID, "Exotic Orchard", "main", 1),
                    (OWNED_FOREST_OID, "Forest", "main", 96),  # 99 total -> card_count_not_100
                ],
            ),
            (
                "tam-curated-1",
                "tam:curated_b2_4",
                [
                    (TAM_OID, TAM_NAME, "commander", 1),
                    (UNOWNED_TUTOR_OID, "Demonic Tutor", "main", 1),
                    (OWNED_FOREST_OID, "Forest", "main", 98),
                ],
            ),
        ]
        for did, cohort, card_entries in tam_decks:
            db.execute(
                "INSERT INTO corpus_deck VALUES (?, ?, '', 'moxfield', 'community', '2026-12-15', '[]', ?, NULL, 'not_audited', ?)",
                (did, cohort, f"fp-{did}", src),
            )
            db.execute(
                "INSERT INTO commander_binding(kind, key, commander_name, basis) VALUES ('corpus_deck', ?, ?, 'TEST')",
                (did, TAM_NAME),
            )
            db.execute("INSERT INTO corpus_cohort VALUES (?, ?)", (cohort, did))
            for oid, name, section, qty in card_entries:
                db.execute(
                    "INSERT INTO corpus_deck_card VALUES (?, ?, ?, ?, ?, 'exact')",
                    (did, name, oid, qty, section),
                )

        # Corpus deck for Chulane (must NEVER bleed into Tam's corpus audit!)
        db.execute(
            "INSERT INTO corpus_deck VALUES ('chulane-1', 'bracket:4', '', 'edhrec', 'community', '2026-12-10', '[]', 'fp-c1', NULL, 'not_audited', ?)",
            (src,),
        )
        db.execute(
            "INSERT INTO commander_binding(kind, key, commander_name, basis) VALUES ('corpus_deck', 'chulane-1', ?, 'TEST')",
            (CHULANE_NAME,),
        )
        db.execute("INSERT INTO corpus_cohort VALUES ('bracket:4', 'chulane-1')")
        db.execute(
            "INSERT INTO corpus_deck_card VALUES ('chulane-1', ?, ?, 1, 'commander', 'exact')",
            (CHULANE_NAME, CHULANE_OID),
        )
        db.execute(
            "INSERT INTO corpus_deck_card VALUES ('chulane-1', 'Forest', ?, 99, 'main', 'exact')",
            (OWNED_FOREST_OID,),
        )
    return store


def test_unowned_scryfall_draft_cards_resolve_across_all_6_endpoints_without_writing(
    tmp_path: Path,
) -> None:
    store = _seed_tam_store(tmp_path)
    cards = [
        RevisionCard(TAM_CID, 1, "commander"),
        RevisionCard(UNOWNED_GC_CID, 1, "main"),
        RevisionCard(UNOWNED_TUTOR_CID, 1, "main"),
        RevisionCard(OWNED_RAMP_CID, 1, "main"),
        RevisionCard(OWNED_FOREST_CID, 10, "main"),
    ]
    before_card_count = store.connection.execute("SELECT COUNT(*) FROM card").fetchone()[0]
    rows = decks.list_rows(store, cards)

    # 1. cut_lab resolves roles for unowned scryfall:<oracle_id>
    cuts = cut_lab.cut_suggestions(store, cards, cohort="tam:active_91")
    by_id = {str(item["card_id"]): item for item in cuts["suggestions"]}  # type: ignore[attr-defined]
    assert by_id[UNOWNED_GC_CID]["roles"] == ["card_draw"]
    assert by_id[UNOWNED_TUTOR_CID]["roles"] == ["tutor"]

    # 2. deck_facts resolves game_changer, fact_source, and roles for unowned scryfall:<oracle_id>
    facts = deck_facts.deck_facts(store, rows)
    gc = facts["bracket"]["game_changers"]  # type: ignore[index]
    assert gc["count"] == 2  # Rhystic Study + Demonic Tutor
    assert gc["unknown"] == 0
    assert {c["card_id"] for c in gc["cards"]} == {UNOWNED_GC_CID, UNOWNED_TUTOR_CID}
    tutors = facts["bracket"]["tutors"]  # type: ignore[index]
    assert tutors["count"] == 1
    assert [c["card_id"] for c in tutors["cards"]] == [UNOWNED_TUTOR_CID]
    gaps = facts["data_gaps"]
    assert gaps["by_reason"]["no_card_data"]["count"] == 0  # type: ignore[index]
    assert gaps["by_reason"]["no_role"]["count"] == 0  # type: ignore[index]

    # 3. deck_diff resolves roles and mana_value for added unowned scryfall:<oracle_id>
    base_cards = [
        RevisionCard(TAM_CID, 1, "commander"),
        RevisionCard(OWNED_RAMP_CID, 1, "main"),
        RevisionCard(OWNED_FOREST_CID, 10, "main"),
    ]
    diff = deck_diff.diff_impact(store, base_cards, cards, cohort="tam:active_91")
    added = {str(item["card_id"]): item for item in diff["added"]}  # type: ignore[attr-defined]
    assert added[UNOWNED_GC_CID]["roles"] == ["card_draw"]
    assert added[UNOWNED_GC_CID]["mana_value"] == 3.0
    assert added[UNOWNED_TUTOR_CID]["roles"] == ["tutor"]
    assert added[UNOWNED_TUTOR_CID]["mana_value"] == 2.0

    # 4. deck_evidence resolves roles, playgroup, edhrec, and signals for unowned scryfall:<oracle_id>
    ev = deck_evidence.deck_evidence(store, rows, cohort="tam:active_91")
    ev_by_id = {str(c["card_id"]): c for c in ev["cards"]}  # type: ignore[attr-defined]
    rhystic_cells = ev_by_id[UNOWNED_GC_CID]["cells"]
    assert rhystic_cells["roles"]["roles"] == ["card_draw"]
    assert rhystic_cells["role_count"]["n"] == 1
    assert rhystic_cells["playgroup"] is not None
    assert rhystic_cells["playgroup"]["gap_pp"] == 4.5
    assert rhystic_cells["edhrec"] is not None
    assert rhystic_cells["edhrec"]["pct"] == 65.0
    assert rhystic_cells["shells"]["count"] == 4

    # 5. swap cut finds unowned scryfall:<oracle_id> in deck; replace with include_unowned=True finds unowned legal pool
    cut_swap = swap.swap_candidates(
        store,
        commander=TAM_NAME,
        deck_card_ids=[TAM_CID, UNOWNED_GC_CID, UNOWNED_TUTOR_CID, OWNED_RAMP_CID],
        card_id=OWNED_BLACK_CID,  # role 'tutor'
        mode="cut",
        cohort="all",
    )
    assert [c["card_id"] for c in cut_swap["candidates"]] == [UNOWNED_TUTOR_CID]  # type: ignore[attr-defined]

    replace_owned_only = swap.swap_candidates(
        store,
        commander=TAM_NAME,
        deck_card_ids=[TAM_CID, OWNED_RAMP_CID],
        card_id=OWNED_RAMP_CID,  # role 'ramp'
        mode="replace",
        cohort="tam:active_91",
        include_unowned=False,
    )
    assert replace_owned_only["candidates"] == []

    replace_with_unowned = swap.swap_candidates(
        store,
        commander=TAM_NAME,
        deck_card_ids=[TAM_CID, OWNED_RAMP_CID],
        card_id=OWNED_RAMP_CID,  # role 'ramp'
        mode="replace",
        cohort="tam:active_91",
        include_unowned=True,
    )
    rep_ids = [c["card_id"] for c in replace_with_unowned["candidates"]]  # type: ignore[attr-defined]
    assert UNOWNED_SWAP_CID in rep_ids
    # Strictly no prices in swap candidates
    assert "eur" not in str(replace_with_unowned).casefold()
    assert "price" not in str(replace_with_unowned).casefold()

    # Zero SQLite writes to card table during all read-only operations
    after_card_count = store.connection.execute("SELECT COUNT(*) FROM card").fetchone()[0]
    assert after_card_count == before_card_count
    store.close()

    # 6. /api/castability resolves hand_roles for unowned scryfall:<oracle_id>
    client = TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"})
    payload_cards = [{"card_id": c.card_id, "quantity": c.quantity, "zone": c.zone} for c in cards]
    cast_res = client.post("/api/castability", json={"cards": payload_cards})
    assert cast_res.status_code == 200, cast_res.text
    hand_roles = cast_res.json()["hand_roles"]
    by_role = {str(r["role"]): r for r in hand_roles["roles"]}
    assert by_role["card_draw"]["cards"] == 1
    assert by_role["tutor"]["cards"] == 1
    assert by_role["ramp"]["cards"] == 1


def test_commander_lookup_without_collection_requirement(tmp_path: Path) -> None:
    store = _seed_tam_store(tmp_path)
    # 1. queries.legal_pool works for Tam even when Tam is not in card_fact/collection
    pool = queries.legal_pool(store, [TAM_NAME])
    pool_names = {str(r["oracle_name"]) for r in pool}
    assert {"Cultivate", "Blasphemous Act", "Vampiric Tutor", "Forest"} <= pool_names

    # 2. combos._catalog_rows resolves Tam's full WUBRG color identity
    identity, _rows = combos._catalog_rows(store, [TAM_NAME])
    assert identity == frozenset("WUBRG")

    # 3. deck_spread.spread_candidates resolves WUBRG identity when Tam is a scryfall: draft commander
    with store.connection as db:
        db.execute("INSERT INTO deck VALUES ('tam-draft-deck', 'Tam Draft', '2026-12-20')")
        db.execute(
            "INSERT INTO deck_revision VALUES ('tam-rev-1', 'tam-draft-deck', NULL, 'h1', '', NULL, '2026-12-20')"
        )
        db.execute("INSERT INTO deck_branch VALUES ('tam-draft-deck', 'main', 'tam-rev-1')")
    builder.write_draft(
        store,
        "tam-draft-deck",
        "main",
        [RevisionCard(TAM_CID, 1, "commander"), RevisionCard(OWNED_FOREST_CID, 1, "main")],
        "tam-rev-1",
    )
    spread = deck_spread.spread_candidates(store, "tam-draft-deck", "main")
    spread_names = {str(c["name"]) for c in spread["cards"]}  # type: ignore[attr-defined]
    assert {"Cultivate", "Blasphemous Act", "Vampiric Tutor"} <= spread_names
    store.close()

    # 4. GET /api/deck-filter works for Tam without collection requirement
    client = TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"})
    res = client.get("/api/deck-filter", params={"commander": TAM_NAME, "card": ["Cultivate"]})
    assert res.status_code == 200, res.text


def test_corpus_audit_parameterized_by_commander_and_tam_cohorts_separate(tmp_path: Path) -> None:
    store = _seed_tam_store(tmp_path)
    tam_report = corpus_audit.corpus_audit(store.connection, today=TODAY, commander=TAM_NAME)
    assert tam_report["binding"] == {
        "commander": TAM_NAME,
        "bound_decks": 3,
        "other_commander_decks": 1,  # Chulane
        "unbound_decks": 0,
        "of": 4,
    }
    assert tam_report["status"] == {"befund": 1, "unbekannt": 0, "ohne_befund": 2, "of": 3}
    # Tam cohorts MUST stay separate (never blended!)
    tam_dim = tam_report["by_cohort_dimension"]["tam"]  # type: ignore[index]
    assert tam_dim["active_91"]["decks"] == 2
    assert tam_dim["curated_b2_4"]["decks"] == 1
    assert "commander_not_chulane" not in tam_report["by_reason"]  # type: ignore[operator]
    assert "commander_missing" in tam_report["by_reason"]  # type: ignore[operator]

    # Commander with 0 corpus decks: honestly reports 0/0, NEVER Chulane's corpus!
    empty_report = corpus_audit.corpus_audit(
        store.connection, today=TODAY, commander="Unknown Planeswalker"
    )
    assert empty_report["decks_counted"] == {"count": 0, "of": 0}
    assert empty_report["status"] == {"befund": 0, "unbekannt": 0, "ohne_befund": 0, "of": 0}
    assert empty_report["binding"]["commander"] == "Unknown Planeswalker"  # type: ignore[index]
    assert empty_report["binding"]["bound_decks"] == 0  # type: ignore[index]
    store.close()

    client = TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"})
    r_tam = client.get("/api/corpus-audit", params={"commander": TAM_NAME})
    assert r_tam.status_code == 200
    assert r_tam.json()["binding"]["commander"] == TAM_NAME
    assert r_tam.json()["status"]["of"] == 3

    r_chulane = client.get("/api/corpus-audit")
    assert r_chulane.status_code == 200
    assert r_chulane.json()["binding"]["commander"] == CHULANE_NAME
    assert r_chulane.json()["status"]["of"] == 1


def test_tam_default_comparison_cohort_in_evidence_facts_and_swap(tmp_path: Path) -> None:
    store = _seed_tam_store(tmp_path)
    cards = [
        RevisionCard(TAM_CID, 1, "commander"),
        RevisionCard(UNOWNED_GC_CID, 1, "main"),
        RevisionCard(OWNED_RAMP_CID, 1, "main"),
    ]
    rows = decks.list_rows(store, cards)

    # deck_evidence picks tam:active_91 (2 decks) instead of empty tuned (0 decks)
    ev = deck_evidence.deck_evidence(store, rows, cohort="all")
    assert ev["compare_group"] == "tam:active_91"
    assert ev["groups"]["tam:active_91"]["decks"] == 2  # type: ignore[index]
    assert ev["footer"]["decks_tuned"]["of"] == 2  # type: ignore[index]
    ev_by_id = {str(c["card_id"]): c for c in ev["cards"]}  # type: ignore[attr-defined]
    assert ev_by_id[UNOWNED_GC_CID]["cells"]["decks_tuned"]["n"] == 1
    assert ev_by_id[UNOWNED_GC_CID]["cells"]["decks_tuned"]["of"] == 2

    # deck_facts reports thin_in_cohort against tam:active_91 (separate from all, never blended with curated_b2_4)
    facts = deck_facts.deck_facts(store, rows)
    rhystic_gap = next(
        g
        for g in facts["data_gaps"]["gaps"]
        if g["card_id"] == UNOWNED_GC_CID  # type: ignore[index]
    )
    thin_cohorts = {entry["cohort"]: (entry["n"], entry["of"]) for entry in rhystic_gap["thin"]}
    assert thin_cohorts["tam:active_91"] == (1, 2)
    assert thin_cohorts["all"] == (1, 3)

    # swap uses tam:active_91 as secondary compare_group instead of empty tuned
    sw = swap.swap_candidates(
        store,
        commander=TAM_NAME,
        deck_card_ids=[TAM_CID, OWNED_RAMP_CID],
        card_id=OWNED_RAMP_CID,
        mode="replace",
        cohort="all",
        include_unowned=True,
    )
    compare_keys = [g["key"] for g in sw["compare_groups"]]  # type: ignore[attr-defined]
    assert compare_keys == ["all", "tam:active_91"]
    assert "all/tam:active_91" in str(sw["order_rule"])
    signet = next(c for c in sw["candidates"] if c["card_id"] == UNOWNED_SWAP_CID)  # type: ignore[attr-defined]
    assert signet["groups"]["tam:active_91"]["decks"] == 2
    assert signet["groups"]["tam:active_91"]["of"] == 2
    store.close()


def test_parse_decklist_and_land_advisor_support_include_unowned_and_ratings_en(
    tmp_path: Path,
) -> None:
    store = _seed_tam_store(tmp_path)
    # Seed unowned Wastes and Snow-Covered Wastes in scryfall_card to ensure basic lands are excluded
    with store.connection:
        src = store.connection.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0]
        for oid, sid, name, tl in (
            ("99999991-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "scry-wastes", "Wastes", "Basic Land"),
            (
                "99999992-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                "scry-snow-wastes",
                "Snow-Covered Wastes",
                "Basic Snow Land",
            ),
        ):
            store.connection.execute(
                "INSERT INTO scryfall_card("
                "oracle_id, scryfall_id, name, front_name, layout, mana_cost, mana_value, "
                "type_line, oracle_text, color_identity, commander_legality, keywords, "
                "produced_mana, game_changer, source_id"
                ") VALUES (?, ?, ?, ?, 'normal', '', 0.0, ?, '{T}: Add {C}.', '', 'legal', '[]', 'C', 0, ?)",
                (oid, sid, name, name, tl, src),
            )
    text = "1 Rhystic Study\n1 Cultivate\n1 Black Lotus\n"

    # Without include_unowned: Rhystic Study is not_in_collection
    owned_only = decks.parse_decklist_text(store, [TAM_NAME], text, include_unowned=False)
    assert [c["card_id"] for c in owned_only["in_collection"]] == [OWNED_RAMP_CID]  # type: ignore[attr-defined]
    assert [c["name"] for c in owned_only["not_in_collection"]] == ["Rhystic Study"]  # type: ignore[attr-defined]
    assert [c["name"] for c in owned_only["outside_color_identity"]] == ["Black Lotus"]  # type: ignore[attr-defined]
    assert owned_only["summary"]["in_collection_cards"] == 1  # type: ignore[index]

    # With include_unowned=True: Rhystic Study appears in matched (NOT in_collection),
    # and summary.in_collection_cards counts ONLY owned cards while matched_cards counts all matched.
    with_unowned = decks.parse_decklist_text(store, [TAM_NAME], text, include_unowned=True)
    matched_by_id = {c["card_id"]: c for c in with_unowned["matched"]}  # type: ignore[attr-defined]
    assert set(matched_by_id) == {OWNED_RAMP_CID, UNOWNED_GC_CID}
    assert matched_by_id[UNOWNED_GC_CID]["in_collection"] is False
    assert [c["card_id"] for c in with_unowned["in_collection"]] == [OWNED_RAMP_CID]  # type: ignore[attr-defined]
    assert with_unowned["summary"]["in_collection_cards"] == 1  # type: ignore[index]
    assert with_unowned["summary"]["matched_cards"] == 2  # type: ignore[index]
    assert with_unowned["summary"]["unowned_matched_cards"] == 1  # type: ignore[index]
    assert with_unowned["not_in_collection"] == []
    assert [c["name"] for c in with_unowned["outside_color_identity"]] == ["Black Lotus"]  # type: ignore[attr-defined]

    # land_advisor.land_candidates with include_unowned=True returns unowned Exotic Orchard (2/2 in tam:active_91)
    # and excludes Wastes / Snow-Covered Wastes (Basic Land / Basic Snow Land) even with min_share=0.
    cands_owned = land_advisor.land_candidates(
        store, [TAM_NAME], [RevisionCard(TAM_CID, 1, "commander")], cohort="tam:active_91"
    )
    assert cands_owned == []
    cands_unowned = land_advisor.land_candidates(
        store,
        [TAM_NAME],
        [RevisionCard(TAM_CID, 1, "commander")],
        cohort="tam:active_91",
        include_unowned=True,
    )
    assert [c["card_id"] for c in cands_unowned] == [UNOWNED_LAND_CID]
    assert cands_unowned[0]["in_collection"] is False
    cands_all_lands = land_advisor.land_candidates(
        store,
        [TAM_NAME],
        [RevisionCard(TAM_CID, 1, "commander")],
        cohort="tam:active_91",
        min_share=0.0,
        include_unowned=True,
    )
    land_names = {c["name"] for c in cands_all_lands}
    assert "Exotic Orchard" in land_names
    assert "Wastes" not in land_names
    assert "Snow-Covered Wastes" not in land_names
    store.close()

    # /api/ratings/tam exposes roles_en in English for every role key, and attach_pool_ratings attaches rating_part_labels
    client = TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"})
    board = client.get("/api/ratings/tam").json()
    assert "roles_en" in board
    assert set(board["roles_en"]) == set(ratings.ROLES)
    assert board["roles_en"]["kartenvorteil"] == "Card advantage"
    assert board["roles_en"]["massenentfernung"] == "Board wipe"

    payload: dict[str, object] = {"cards": []}
    rating_board.attach_pool_ratings(payload, [TAM_NAME], players=6)
    assert isinstance(payload.get("rating_part_labels"), dict)
    assert set(payload["rating_part_labels"]) == set(rating_board.PART_LABELS)  # type: ignore[arg-type]


def test_combos_catalog_rows_without_scryfall_card_table(tmp_path: Path) -> None:
    store = _seed_tam_store(tmp_path)
    store.connection.execute("DROP TABLE scryfall_card")
    store.connection.commit()
    try:
        # Unknown commander without scryfall_card yields empty identity instead of OperationalError.
        identity, rows = combos._catalog_rows(store, [TAM_NAME])
        assert identity == frozenset()
        assert isinstance(rows, tuple)
        # Commander present in card still resolves its identity without scryfall_card.
        src_id = store.connection.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0]
        store.connection.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, commander_legal, source_id) "
            "VALUES ('cmd_g', 'oid_g', 'Forest Guide', 'G', 1, ?)",
            (src_id,),
        )
        store.connection.commit()
        g_identity, _rows = combos._catalog_rows(store, ["Forest Guide"])
        assert g_identity == frozenset({"G"})
    finally:
        store.close()
