"""Validated TAM evidence datasets import as separated cohort observations (Refs #2248)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from uuid import UUID

import pytest

from commander_lab.studio import (
    StudioStore,
    tam_discovery,
    tam_evidence_import,
    tam_finder_evidence,
)
from commander_lab.studio.store import DataClass
from commander_lab.studio.tam_evidence_import import (
    _deck_fingerprint,
    import_tam_evidence_datasets,
)
from commander_lab.studio.tam_import import TAM_COMMANDER_NAME

REPO_DATA = Path(__file__).resolve().parents[2] / "data" / "research" / "tam_evidence_20261211"
WALKER = str(UUID(int=171))  # hex letters: uppercase spelling differs
TAM = str(UUID(int=102))


def _write(folder: Path, name: str, payload: dict[str, object]) -> None:
    if name.startswith("tam_archidekt_decks_"):
        decks = payload.get("decks")
        payload = {
            **payload,
            "summary": {
                "archidekt": {"detail_captured": len(decks) if isinstance(decks, list) else 0}
            },
        }
    (folder / name).write_text(json.dumps(payload), encoding="utf-8")


def _dataset(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "provenance.txt").write_text("provenance\n", encoding="utf-8")
    _write(
        folder,
        "tam_bracket_signals_b3.json",
        {
            "rows": [
                {
                    "card": "Synthetic Walker",
                    "num_decks": 30,
                    "potential_decks": 60,
                    "snapshot_date": "2026-11-17",
                },
                {
                    "card": "Synthetic Walker",
                    "num_decks": 31,
                    "potential_decks": 60,
                    "snapshot_date": "2026-11-17",
                },
                {
                    "card": "Broken Row",
                    "num_decks": 70,
                    "potential_decks": 60,
                    "snapshot_date": "2026-11-17",
                },
            ]
        },
    )
    _write(
        folder,
        "tam_bracket_signals_b5.json",
        {
            "rows": [
                {
                    "card": "Synthetic Walker",
                    "num_decks": 1,
                    "potential_decks": 10,
                    "snapshot_date": "2026-11-17",
                }
            ]
        },
    )
    deck = {
        "bracket_reported": 3,
        "valid_100": True,
        "valid": True,
        "commander_category_cards": [TAM_COMMANDER_NAME],
        "not_legal_commander_archidekt": [],
        "fingerprint": "fp-1",
        "cards": [
            {"name": TAM_COMMANDER_NAME, "quantity": 1},
            {"name": "Synthetic Walker", "quantity": 1},
            {"name": "Forest", "quantity": 98},
        ],
    }
    _write(
        folder,
        "tam_archidekt_decks_1.json",
        {
            "part": 1,
            "collected_on": "2026-12-11",
            "decks": [
                deck,
                dict(deck),  # exact duplicate fingerprint: dropped
                {**deck, "fingerprint": "fp-2", "valid": False},  # invalid: excluded
                {
                    **deck,
                    "fingerprint": "fp-3",
                    "bracket_reported": None,
                    "cards": [{"name": "Forest", "quantity": 100}],
                },  # no Tam: rejected despite true flags
                {
                    **deck,
                    "id": 7,
                    "fingerprint": "fp-4",
                    "bracket_reported": None,
                    "cards": [
                        {"name": TAM_COMMANDER_NAME, "quantity": 1},
                        {"name": "Forest", "quantity": 99},
                    ],
                },
            ],
        },
    )
    _write(
        folder,
        "tam_curated_references.json",
        {
            "collected_on": "2026-12-11",
            "curated_references": [
                {
                    "complete": True,
                    "source_reported_bracket": 4,
                    "commander": TAM_COMMANDER_NAME,
                    "cards": [
                        {"name": "Synthetic Walker", "quantity": 1},
                        {"name": "Forest", "quantity": 98},
                    ],
                },
                {
                    "complete": True,
                    "source_reported_bracket": 2,
                    "commander": TAM_COMMANDER_NAME,
                    "cards": [{"name": "Synthetic Walker", "quantity": 1}],
                },  # 1-card board: rejected
                {
                    "complete": False,
                    "source_reported_bracket": 3,
                    "cards": [{"name": "Synthetic Walker", "quantity": 1}],
                },
            ],
            "topdeck_tournament_decks": {
                "tam_tournament_decks": [
                    {
                        "complete": True,
                        "commander": TAM_COMMANDER_NAME,
                        "cards": [
                            {"name": TAM_COMMANDER_NAME, "quantity": 1},
                            {"name": "Forest", "quantity": 99},
                        ],
                    },
                    {
                        "complete": True,
                        "commander": TAM_COMMANDER_NAME,
                        "cards": [{"name": "Forest", "quantity": 100}],
                    },  # no Tam in cards: rejected
                ]
            },
        },
    )
    for part, recommendations in (
        (
            1,
            [
                {
                    "card": "Synthetic Walker",
                    "source": "guide_a",
                    "kind": "recommended",
                    "url": "https://example.invalid/guide",
                    "oracle_id": WALKER,
                    "name_status": "exact",
                    "legalities_commander": "legal",
                    "bracket_reported": [3, 4],
                    "role": "protection",
                },
                {
                    "card": "Synthetic Walker",
                    "source": "guide_a",
                    "kind": "mention",
                    "url": "https://example.invalid/guide",
                },
            ],
        ),
        (
            2,
            [
                {
                    "card": "Cut Card",
                    "source": "guide_a",
                    "kind": "recommended_cut",
                    "url": "https://example.invalid/guide",
                }
            ],
        ),
    ):
        _write(
            folder,
            f"tam_guide_evidence_{part}.json",
            {
                "schema": "tam-guide-evidence-1",
                "part": part,
                "retrieved_at": "2026-12-11",
                "sources": [{"id": "guide_a"}],
                "recommendations": recommendations,
            },
        )
    return folder


def _observations(store: StudioStore) -> list[tuple[object, ...]]:
    return store.connection.execute(
        "SELECT cohort, card_name, metric, numerator, denominator FROM observation "
        "ORDER BY cohort, card_name, metric"
    ).fetchall()


def test_import_writes_separated_cohorts_without_pooling(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        result = import_tam_evidence_datasets(store, _dataset(tmp_path / "data"))
        rows = _observations(store)
    finally:
        store.close()

    archidekt = result["archidekt"]
    assert archidekt["captured"] == 5
    assert archidekt["valid_unique"] == 2
    assert archidekt["duplicates_dropped"] == 1
    assert archidekt["rejected_invalid"] == 2
    assert archidekt["snapshot"] == "2026-12-11"
    # Duplicate + broken signal rows are counted, not silently dropped.
    assert result["cohorts"]["tam:edhrec_bracket:3"]["skipped_rows"] == 2
    by_cohort = {(row[0], row[1], row[2]): (row[3], row[4]) for row in rows}
    # Conflicting duplicate signal rows are quarantined, never first-wins.
    assert ("tam:edhrec_bracket:3", "Synthetic Walker", "inclusion_pct") not in by_cohort
    assert by_cohort[("tam:edhrec_bracket:5", "Synthetic Walker", "inclusion_pct")] == (1, 10)
    assert not any(row[1] == "Broken Row" for row in rows)
    # Archidekt: one valid B3 list and one valid unbracketed list, never summed.
    assert by_cohort[("tam:archidekt_bracket:3", "Synthetic Walker", "inclusion_pct")] == (1, 1)
    assert by_cohort[("tam:archidekt_bracket:none", "Forest", "inclusion_pct")] == (1, 1)
    # Absence from a captured sample is not written as a recorded zero.
    assert ("tam:archidekt_bracket:none", "Synthetic Walker", "inclusion_pct") not in by_cohort
    # Curated complete lists only; the incomplete reference contributes nothing.
    assert by_cohort[("tam:curated_bracket:4", "Synthetic Walker", "inclusion_pct")] == (1, 1)
    assert not any(row[0] == "tam:curated_bracket:3" for row in rows)
    assert by_cohort[("tam:topdeck_tournament", "Forest", "inclusion_pct")] == (1, 1)
    # Guide recommendations are their own metric without a deck denominator;
    # mentions and cuts are not recommendations.
    assert by_cohort[("tam:guide:guide_a", "Synthetic Walker", "guide_recommendation")] == (
        None,
        None,
    )
    # Non-positive relations are preserved as their own metrics, never n/N.
    assert by_cohort[("tam:guide:guide_a", "Synthetic Walker", "guide_mention")] == (None, None)
    assert by_cohort[("tam:guide:guide_a", "Cut Card", "guide_recommended_cut")] == (None, None)
    # The commander herself never becomes an inclusion row.
    assert not any(row[1] == TAM_COMMANDER_NAME for row in rows)


def test_import_is_idempotent_and_replaces_prior_rows(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        first = import_tam_evidence_datasets(store, folder)
        second = import_tam_evidence_datasets(store, folder)
        rows = _observations(store)
    finally:
        store.close()
    assert first["observations_written"] == second["observations_written"] == len(rows)


def test_import_rejects_missing_or_empty_folder(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        with pytest.raises(ValueError):
            import_tam_evidence_datasets(store, tmp_path / "missing")
        empty = tmp_path / "empty"
        empty.mkdir()
        with pytest.raises(ValueError):
            import_tam_evidence_datasets(store, empty)
    finally:
        store.close()


def test_finder_observations_surface_evidence_cohorts(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        db = store.connection
        source_id = store.register_source(
            data_class=DataClass.ORIGINAL_SOURCE,
            title="Synthetic cards",
            sha256="3" * 64,
            snapshot_date="2026-12-11",
        )
        for oracle_id, name in [(TAM, TAM_COMMANDER_NAME), (WALKER, "Synthetic Walker")]:
            db.execute(
                "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
                "type_line, oracle_text, color_identity, commander_legality, keywords, "
                "produced_mana, source_id) VALUES (?, ?, ?, ?, 'normal', "
                "'Legendary Planeswalker', '+1: Draw.', 'WUBRG', 'legal', '[]', '[]', ?)",
                (oracle_id, oracle_id, name, name, source_id),
            )
        db.commit()
        import_tam_evidence_datasets(store, _dataset(tmp_path / "data"))
        rows, limited = tam_finder_evidence._observations(db, WALKER)
        evidence = tam_discovery.project_evidence(db, WALKER)
    finally:
        store.close()

    assert not limited
    by_cohort = {row["cohort"]: row for row in rows}
    assert "tam:edhrec_bracket:3" not in by_cohort  # conflicting rows quarantined
    assert "tam:edhrec_bracket:5" not in by_cohort
    assert "tam:archidekt_bracket:3" not in by_cohort
    assert evidence is not None
    assert {(row["source"], row["bracket"]) for row in evidence["cohorts"]} >= {
        ("edhrec", 5),
        ("archidekt", 3),
    }
    assert all(row["n"] is None and row["total"] is None for row in evidence["cohorts"])
    assert by_cohort["tam:curated_bracket:4"]["status"] == "recorded"
    # Guide rows are not inclusion evidence and never surface as n/N.
    assert not any(cohort.startswith("tam:guide:") for cohort in by_cohort)


@pytest.mark.skipif(not REPO_DATA.is_dir(), reason="evidence datasets not in this checkout")
def test_import_real_datasets_matches_checkpoint_counts(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        result = import_tam_evidence_datasets(store, REPO_DATA)
        cohorts = result["cohorts"]
        assert isinstance(cohorts, dict)
        assert cohorts["tam:edhrec_bracket:2"]["denominators"] == [266, 267]
        assert cohorts["tam:edhrec_bracket:3"]["denominators"] == [763, 769]
        assert cohorts["tam:edhrec_bracket:4"]["denominators"] == [209]
        assert cohorts["tam:edhrec_bracket:5"]["denominators"] == [10]
        assert cohorts["tam:edhrec_overall"]["denominators"] == [9017, 9094]
        assert result["archidekt"]["valid_unique"] == 139
        assert cohorts["tam:archidekt_bracket:3"]["decks"] == 61
        assert cohorts["tam:archidekt_bracket:4"]["decks"] == 24
        assert cohorts["tam:archidekt_bracket:5"]["decks"] == 3
        assert cohorts["tam:archidekt_bracket:none"]["decks"] == 32
        assert cohorts["tam:archidekt_bracket:1"]["decks"] == 1
        assert cohorts["tam:archidekt_bracket:2"]["decks"] == 18
        assert result["archidekt"]["snapshot"] == "2026-12-11"
        assert cohorts["tam:curated_bracket:2"]["decks"] == 1
        assert cohorts["tam:curated_bracket:3"]["decks"] == 2
        assert cohorts["tam:curated_bracket:4"]["decks"] == 2
        assert cohorts["tam:topdeck_tournament"]["decks"] == 5
        assert {
            cohort: entry["recommended_cards"]
            for cohort, entry in cohorts.items()
            if cohort.startswith("tam:guide:")
        } == {
            "tam:guide:deckcortex": 5,
            "tam:guide:draftsim": 35,
            "tam:guide:foiltilt": 41,
            "tam:guide:gametyrant": 18,
            "tam:guide:nerd_leagues": 39,
            "tam:guide:possibility_engine": 36,
            "tam:guide:shielded_lotus": 10,
        }
        guide_total = sum(
            entry["recommended_cards"]
            for cohort, entry in cohorts.items()
            if cohort.startswith("tam:guide:")
        )
        assert guide_total == 184
        # Re-import replaces instead of doubling.
        again = import_tam_evidence_datasets(store, REPO_DATA)
        assert again["observations_written"] == result["observations_written"]
    finally:
        store.close()


def test_import_rejects_foreign_commander_binding(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        with pytest.raises(ValueError, match="can only bind"):
            import_tam_evidence_datasets(
                store,
                _dataset(tmp_path / "data"),
                commander_name="Chulane, Teller of Tales",
            )
        assert _observations(store) == []
    finally:
        store.close()


def test_partial_import_never_deletes_cohorts_it_did_not_bring(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        import_tam_evidence_datasets(store, _dataset(tmp_path / "data"))
        partial = tmp_path / "partial"
        partial.mkdir()
        _write(
            partial,
            "tam_bracket_signals_b4.json",
            {
                "bracket": 4,
                "rows": [
                    {
                        "card": "Synthetic Walker",
                        "num_decks": 5,
                        "potential_decks": 20,
                        "snapshot_date": "2026-11-17",
                    }
                ],
            },
        )
        import_tam_evidence_datasets(store, partial)
        cohorts = {row[0] for row in _observations(store)}
    finally:
        store.close()
    assert "tam:edhrec_bracket:4" in cohorts
    assert "tam:archidekt_bracket:3" in cohorts  # not silently deleted
    assert "tam:guide:guide_a" in cohorts


def test_import_rejects_mislabeled_bracket_file(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = tmp_path / "data"
        folder.mkdir()
        _write(folder, "tam_bracket_signals_b3.json", {"bracket": 4, "rows": []})
        with pytest.raises(ValueError, match="declares bracket"):
            import_tam_evidence_datasets(store, folder)
    finally:
        store.close()


def test_missing_guide_part_fails_and_preserves_existing_evidence(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        import_tam_evidence_datasets(store, folder)
        before = _observations(store)
        (folder / "tam_guide_evidence_2.json").unlink()
        with pytest.raises(ValueError, match="manifest incomplete"):
            import_tam_evidence_datasets(store, folder)
        assert _observations(store) == before
    finally:
        store.close()


def test_conflicting_bracket_quarantines_both_sides(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        conflict = dict(payload["decks"][0])
        conflict["bracket_reported"] = 4
        payload["decks"] = [payload["decks"][0], conflict]
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        rows = _observations(store)
    finally:
        store.close()
    assert result["archidekt"]["quarantined_conflicts"] == 2
    assert result["archidekt"]["valid_unique"] == 0
    assert not any(row[0].startswith("tam:archidekt_bracket:") for row in rows)


def test_deck_validation_rejects_illegal_and_commander_category_variants(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        base = payload["decks"][0]
        variants = [
            {**base, "id": 11, "not_legal_commander_archidekt": ["Synthetic Walker"]},
            {**base, "id": 12, "commander_category_cards": [TAM_COMMANDER_NAME, "Other"]},
            {**base, "id": 13, "commander_category_cards": []},
            {k: v for k, v in {**base, "id": 14}.items() if k != "commander_category_cards"},
        ]
        payload["decks"] = variants
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
    finally:
        store.close()
    assert result["archidekt"]["valid_unique"] == 0
    assert result["archidekt"]["rejected_invalid"] == 4


def test_split_basic_entries_deduplicate_by_aggregated_multiset(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        base = payload["decks"][0]
        split = {
            **base,
            "id": 21,
            "cards": [
                {"name": TAM_COMMANDER_NAME, "quantity": 1},
                {"name": "Synthetic Walker", "quantity": 1},
                {"name": "Forest", "quantity": 49},
                {"name": "Forest", "quantity": 49},
            ],
        }
        payload["decks"] = [base, split]
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
    finally:
        store.close()
    assert result["archidekt"]["valid_unique"] == 1
    assert result["archidekt"]["duplicates_dropped"] == 1


def test_fully_excluded_carried_cohort_clears_stale_rows(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        import_tam_evidence_datasets(store, folder)
        assert any(row[0] == "tam:archidekt_bracket:3" for row in _observations(store))
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        for deck in payload["decks"]:
            deck["valid"] = False
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        rows = _observations(store)
    finally:
        store.close()
    # The carried Archidekt family was replaced even though every deck was
    # excluded: no stale B3 evidence survives as current.
    assert not any(row[0].startswith("tam:archidekt_bracket:") for row in rows)
    assert result["cohorts"]["tam:archidekt_bracket:3"]["decks"] == 0
    assert any(row[0] == "tam:guide:guide_a" for row in rows)  # other families kept


def test_transitive_duplicate_conflict_quarantines_whole_component(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        base = payload["decks"][0]
        other_list = {
            **base,
            "cards": [
                {"name": TAM_COMMANDER_NAME, "quantity": 1},
                {"name": "Forest", "quantity": 99},
            ],
        }
        payload["decks"] = [
            {**base, "id": 1},
            {**other_list, "id": 1},  # same id, different list: conflict
            {**other_list, "id": 2},  # copy of the quarantined list, new id
        ]
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        rows = _observations(store)
    finally:
        store.close()
    assert result["archidekt"]["quarantined_conflicts"] == 3
    assert result["archidekt"]["valid_unique"] == 0
    assert not any(row[0].startswith("tam:archidekt_bracket:") for row in rows)


def test_guide_context_and_oracle_identity_survive_storage(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        result = import_tam_evidence_datasets(store, _dataset(tmp_path / "data"))
        rows = store.connection.execute(
            "SELECT card_name, metric, card_id, oracle_id, bracket_reported, role "
            "FROM observation WHERE cohort = 'tam:guide:guide_a' ORDER BY metric"
        ).fetchall()
    finally:
        store.close()
    by_metric = {row[1]: row for row in rows}
    recommended = by_metric["guide_recommendation"]
    # No catalog in this store: the declared UUID is unattested, so the
    # identity stays unassigned (never resolved on syntax alone), while
    # reported brackets and role are stored, not dropped.
    assert recommended[2] is None
    assert recommended[3] is None
    assert recommended[4] == "3,4"
    assert recommended[5] == "protection"
    guide = result["cohorts"]["tam:guide:guide_a"]
    assert guide["unattested_identity"] == 1
    assert guide["unresolved_identity"] == 1
    assert "oracle-unattested" in guide["classification"]
    # Unresolved identity stays explicitly unassigned.
    assert by_metric["guide_recommended_cut"][3] is None


def test_structurally_invalid_present_file_raises_and_preserves_evidence(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        import_tam_evidence_datasets(store, folder)
        before = _observations(store)
        for payload in ('["not", "a", "dict"]', '{"rows": "broken"}', "{broken json"):
            (folder / "tam_bracket_signals_b3.json").write_text(payload, encoding="utf-8")
            with pytest.raises(ValueError):
                import_tam_evidence_datasets(store, folder)
            assert _observations(store) == before
    finally:
        store.close()


def test_archidekt_without_summary_attestation_fails_closed(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        del payload["summary"]
        (folder / "tam_archidekt_decks_1.json").write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(ValueError, match="summary attestation missing"):
            import_tam_evidence_datasets(store, folder)
    finally:
        store.close()


def test_guide_oracle_id_bound_to_two_cards_fails(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_guide_evidence_1.json").read_text())
        rows = payload["recommendations"]
        rows[0]["oracle_id"] = WALKER
        rows.append({**rows[0], "card": "Other Card", "canonical": "Other Card"})
        _write(folder, "tam_guide_evidence_1.json", payload)
        with pytest.raises(ValueError, match="bound to two cards"):
            import_tam_evidence_datasets(store, folder)
    finally:
        store.close()


def _seed_full_catalog(store: StudioStore, extra: tuple[tuple[str, str], ...] = ()) -> None:
    source_id = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE, title="catalog", sha256="9" * 64
    )
    rows = (
        [
            (TAM, TAM_COMMANDER_NAME),
            (WALKER, "Synthetic Walker"),
            (str(UUID(int=103)), "Forest"),
            (str(UUID(int=104)), "Fire // Ice"),
        ]
        + [(str(UUID(int=1000 + i)), f"Filler Card {i}") for i in range(1000)]
        + list(extra)
    )
    with store.connection as db:
        db.executemany(
            "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
            "type_line, oracle_text, color_identity, commander_legality, keywords, "
            "produced_mana, source_id) VALUES (?, ?, ?, ?, 'normal', 'Card', '', '', "
            "'legal', '[]', '[]', ?)",
            [(oid, oid, name, name.split(" // ")[0], source_id) for oid, name in rows],
        )


def test_singleton_spelling_variants_do_not_bypass_validation(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        _seed_full_catalog(store)
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        # Front-face + full-name spellings of one card, plus a case variant:
        # aggregated by Oracle identity this is a singleton violation.
        payload["decks"] = [
            {
                "id": 42,
                "bracket_reported": 3,
                "valid_100": True,
                "valid": True,
                "commander_category_cards": [TAM_COMMANDER_NAME],
                "not_legal_commander_archidekt": [],
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Fire", "quantity": 1},
                    {"name": "Fire // Ice", "quantity": 1},
                    {"name": "Synthetic Walker", "quantity": 1},
                    {"name": "synthetic walker", "quantity": 1},
                    {"name": "Forest", "quantity": 95},
                ],
            }
        ]
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        assert result["archidekt"]["valid_unique"] == 0
    finally:
        store.close()


def test_guide_false_oracle_id_rejected_against_catalog(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        _seed_full_catalog(store)
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_guide_evidence_1.json").read_text())
        # Syntactically valid UUID, but not this card's catalog identity.
        payload["recommendations"][0]["oracle_id"] = str(UUID(int=999999))
        _write(folder, "tam_guide_evidence_1.json", payload)
        with pytest.raises(ValueError, match="not attested by the local catalog"):
            import_tam_evidence_datasets(store, folder)
    finally:
        store.close()


def test_identical_curated_and_tournament_list_keeps_both_attributions(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_curated_references.json").read_text())
        curated = payload["curated_references"][0]
        tournament_deck = {
            "id": "topdeck-same-list",
            "complete": True,
            "commander": TAM_COMMANDER_NAME,
            "cards": [
                {"name": TAM_COMMANDER_NAME, "quantity": 1},
                *curated["cards"],
            ],
        }
        payload["topdeck_tournament_decks"] = {"tam_tournament_decks": [tournament_deck]}
        _write(folder, "tam_curated_references.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        cohorts = result["cohorts"]
        assert cohorts["tam:topdeck_tournament"]["decks"] == 1
        assert any(
            cohort.startswith("tam:curated_bracket:") and entry["decks"] >= 1
            for cohort, entry in cohorts.items()
        )
        lineage = result["curated"]["duplicate_lineage"]
        assert lineage and lineage[0]["tournament"] is True
        assert len(lineage[0]["sources"]) == 2
        # Kept in both cohorts: nothing was dropped.
        assert result["curated"]["duplicates_dropped"] == 0
    finally:
        store.close()


def test_singleton_bypass_without_catalog_is_rejected(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_archidekt_decks_1.json").read_text())
        base = {
            "bracket_reported": 3,
            "valid_100": True,
            "valid": True,
            "commander_category_cards": [TAM_COMMANDER_NAME],
            "not_legal_commander_archidekt": [],
        }
        payload["decks"] = [
            # Bare face + full split name + slash spelling: one card x3.
            {
                **base,
                "id": 51,
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Fire", "quantity": 1},
                    {"name": "Fire // Ice", "quantity": 1},
                    {"name": "Fire/Ice", "quantity": 1},
                    {"name": "Forest", "quantity": 96},
                ],
            },
            # Punctuation/case respelling of one card.
            {
                **base,
                "id": 52,
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Synthetic Walker", "quantity": 1},
                    {"name": "synthetic walker\u2019", "quantity": 1},
                    {"name": "Forest", "quantity": 97},
                ],
            },
            # A single split card stays valid without a catalog.
            {
                **base,
                "id": 53,
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Fire // Ice", "quantity": 1},
                    {"name": "Forest", "quantity": 98},
                ],
            },
            # A back-face name that is also an independent card stays a
            # second card, not a singleton violation.
            {
                **base,
                "id": 54,
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Joined Researchers // Secret Rendezvous", "quantity": 1},
                    {"name": "Secret Rendezvous", "quantity": 1},
                    {"name": "Forest", "quantity": 97},
                ],
            },
            # Bare face + single-slash full name, with no "//" spelling
            # anywhere in the list: still one card x2, not a bypass.
            {
                **base,
                "id": 55,
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Fire", "quantity": 1},
                    {"name": "Fire/Ice", "quantity": 1},
                    {"name": "Forest", "quantity": 97},
                ],
            },
            # The single-slash spelling alone stays valid (kept distinct
            # from deck 53, whose list it would otherwise duplicate).
            {
                **base,
                "id": 56,
                "cards": [
                    {"name": TAM_COMMANDER_NAME, "quantity": 1},
                    {"name": "Fire / Ice", "quantity": 1},
                    {"name": "Synthetic Walker", "quantity": 1},
                    {"name": "Forest", "quantity": 97},
                ],
            },
        ]
        _write(folder, "tam_archidekt_decks_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        assert result["archidekt"]["valid_unique"] == 3
        assert result["archidekt"]["rejected_invalid"] == 3
    finally:
        store.close()


def test_fingerprint_single_slash_spelling_matches_double_slash() -> None:
    # The same list respelled with a single slash must hash identically,
    # and a bare face beside the single-slash full name aggregates into
    # the same bucket the singleton check sees (one card x2).
    def deck(split_name: str) -> list[dict[str, object]]:
        return [
            {"name": TAM_COMMANDER_NAME, "quantity": 1},
            {"name": split_name, "quantity": 1},
            {"name": "Forest", "quantity": 98},
        ]

    assert _deck_fingerprint(deck("Fire/Ice")) == _deck_fingerprint(deck("Fire // Ice"))
    assert _deck_fingerprint(deck("Fire / Ice")) == _deck_fingerprint(deck("Fire // Ice"))
    bypass = [
        {"name": TAM_COMMANDER_NAME, "quantity": 1},
        {"name": "Fire", "quantity": 1},
        {"name": "Fire/Ice", "quantity": 1},
        {"name": "Forest", "quantity": 97},
    ]
    doubled = [
        {"name": TAM_COMMANDER_NAME, "quantity": 1},
        {"name": "Fire // Ice", "quantity": 2},
        {"name": "Forest", "quantity": 97},
    ]
    assert _deck_fingerprint(bypass) == _deck_fingerprint(doubled)


def test_guide_uppercase_uuid_attests_and_stores_lowercase(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        _seed_full_catalog(store)
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_guide_evidence_1.json").read_text())
        payload["recommendations"][0]["oracle_id"] = WALKER.upper()
        _write(folder, "tam_guide_evidence_1.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        stored = store.connection.execute(
            "SELECT oracle_id FROM observation WHERE metric = 'guide_recommendation'"
        ).fetchone()
        assert stored[0] == WALKER
        guide = result["cohorts"]["tam:guide:guide_a"]
        assert guide["unattested_identity"] == 0
        assert guide["unresolved_identity"] == 0
    finally:
        store.close()


def test_guide_false_uuid_with_partial_catalog_stays_unattested(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        # Partial catalog (<1000 rows) cannot attest: a false UUID must
        # not be stored as a resolved identity.
        source_id = store.register_source(
            data_class=DataClass.ORIGINAL_SOURCE, title="partial", sha256="8" * 64
        )
        store.connection.execute(
            "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
            "type_line, oracle_text, color_identity, commander_legality, keywords, "
            "produced_mana, source_id) VALUES (?, ?, 'Synthetic Walker', "
            "'Synthetic Walker', 'normal', 'Card', '', '', 'legal', '[]', '[]', ?)",
            (str(UUID(int=555)), str(UUID(int=555)), source_id),
        )
        store.connection.commit()
        result = import_tam_evidence_datasets(store, _dataset(tmp_path / "data"))
        stored = store.connection.execute(
            "SELECT oracle_id FROM observation WHERE metric = 'guide_recommendation'"
        ).fetchone()
        assert stored[0] is None
        assert result["oracle_attested"] is False
        assert result["cohorts"]["tam:guide:guide_a"]["unattested_identity"] == 1
    finally:
        store.close()


def test_finder_ambiguous_front_name_surfaces_as_unknown(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        db = store.connection
        source_id = store.register_source(
            data_class=DataClass.ORIGINAL_SOURCE, title="cards", sha256="7" * 64
        )
        for oracle_id, name in [
            (TAM, TAM_COMMANDER_NAME),
            (WALKER, "Synthetic Walker // Other Face"),
            (str(UUID(int=105)), "Synthetic Walker // Second Face"),
        ]:
            db.execute(
                "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
                "type_line, oracle_text, color_identity, commander_legality, keywords, "
                "produced_mana, source_id) VALUES (?, ?, ?, ?, 'transform', "
                "'Legendary Planeswalker', '+1: Draw.', 'WUBRG', 'legal', '[]', '[]', ?)",
                (oracle_id, oracle_id, name, name.split(" // ")[0], source_id),
            )
        db.commit()
        folder = tmp_path / "data"
        folder.mkdir()
        _write(
            folder,
            "tam_bracket_signals_b3.json",
            {
                "rows": [
                    {
                        "card": "Synthetic Walker",
                        "num_decks": 30,
                        "potential_decks": 60,
                        "snapshot_date": "2026-11-17",
                    }
                ]
            },
        )
        import_tam_evidence_datasets(store, folder)
        rows, limited = tam_finder_evidence._observations(db, WALKER)
        evidence = tam_discovery.project_evidence(db, WALKER)
    finally:
        store.close()
    assert not limited
    assert rows == []
    assert evidence is not None
    (row,) = evidence["cohorts"]
    assert (row["source"], row["bracket"]) == ("edhrec", 3)
    assert row["status"] == "unknown"
    assert row["n"] is row["total"] is None
    assert row["classification"] == "Ambiguous front-face name"


def test_curated_bracket_conflict_keeps_tournament_attribution(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        payload = json.loads((folder / "tam_curated_references.json").read_text())
        curated = payload["curated_references"][0]
        payload["curated_references"] = [
            {**curated, "id": "curated-b3", "source_reported_bracket": 3},
            {**curated, "id": "curated-b4", "source_reported_bracket": 4},
        ]
        payload["topdeck_tournament_decks"] = {
            "tam_tournament_decks": [
                {
                    "id": "topdeck-same-list",
                    "complete": True,
                    "commander": TAM_COMMANDER_NAME,
                    "cards": [{"name": TAM_COMMANDER_NAME, "quantity": 1}, *curated["cards"]],
                }
            ]
        }
        _write(folder, "tam_curated_references.json", payload)
        result = import_tam_evidence_datasets(store, folder)
        cohorts = result["cohorts"]
        # Curated sides quarantined, bracket-free tournament copy retained.
        assert cohorts["tam:topdeck_tournament"]["decks"] == 1
        assert cohorts["tam:curated_bracket:3"]["decks"] == 0
        assert cohorts["tam:curated_bracket:4"]["decks"] == 0
        assert result["curated"]["quarantined_conflicts"] == 2
        assert result["curated"]["duplicates_dropped"] == 0
        lineage = result["curated"]["duplicate_lineage"]
        assert lineage and lineage[0]["curated_quarantined"] is True
        assert lineage[0]["tournament"] is True
    finally:
        store.close()


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("names", "source_name"),
    [
        (("Ambiguous Card", "Ambiguous Card"), "Ambiguous Card"),
        (("Ambiguous-Card", "Ambiguous Card"), "ambiguous card"),
        (("Ambiguous Card // Ice", "Ambiguous-Card // Bolt"), "ambiguous card"),
    ],
)
def test_catalog_collisions_never_bind_a_deck_or_manufacture_a_count(
    tmp_path: Path, reverse: bool, names: tuple[str, str], source_name: str
) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        extra = tuple(zip((str(UUID(int=601)), str(UUID(int=602))), names, strict=True))
        _seed_full_catalog(store, extra[::-1] if reverse else extra)
        folder = _dataset(tmp_path / "data")
        deck_file = "tam_archidekt_decks_1.json"
        payload = json.loads((folder / deck_file).read_text())
        good_deck = payload["decks"][0]
        bad_deck = {
            **good_deck,
            "id": 12,
            "cards": [
                {"name": TAM_COMMANDER_NAME, "quantity": 1},
                {"name": source_name, "quantity": 1},
                {"name": "Forest", "quantity": 98},
            ],
        }
        payload["decks"] = [bad_deck, good_deck] if reverse else [good_deck, bad_deck]
        _write(folder, deck_file, payload)
        _write(
            folder,
            "tam_bracket_signals_b4.json",
            {
                "rows": [
                    {"card": source_name, "num_decks": 6, "potential_decks": 9},
                    {"card": "Synthetic Walker", "num_decks": 3, "potential_decks": 9},
                ]
            },
        )
        result = import_tam_evidence_datasets(store, folder)
        assert result["archidekt"]["valid_unique"] == 1
        rows = store.connection.execute(
            "SELECT card_name, oracle_id, card_id, numerator, denominator, value "
            "FROM observation WHERE cohort = 'tam:edhrec_bracket:4'"
        ).fetchall()
        found = {row[0]: tuple(row[1:]) for row in rows}
        assert found[source_name] == (None, None, None, 9, None)
        assert found["Synthetic Walker"] == (WALKER, None, 3, 9, 33.3333)
    finally:
        store.close()


@pytest.mark.parametrize("raw_card", ["Forest", "Missing Catalog Name"])
def test_guide_canonical_cannot_override_the_source_spelling(tmp_path: Path, raw_card: str) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        _seed_full_catalog(store)
        folder = _dataset(tmp_path / "data")
        import_tam_evidence_datasets(store, folder)
        before = store.connection.execute(
            "SELECT * FROM observation ORDER BY observation_id"
        ).fetchall()
        path = "tam_guide_evidence_1.json"
        payload = json.loads((folder / path).read_text())
        payload["recommendations"][0].update(card=raw_card, canonical="Synthetic Walker")
        _write(folder, path, payload)
        with pytest.raises(ValueError, match="not attested by the local catalog"):
            import_tam_evidence_datasets(store, folder)
        assert (
            store.connection.execute("SELECT * FROM observation ORDER BY observation_id").fetchall()
            == before
        )
    finally:
        store.close()


def test_guide_agreeing_alias_and_duplicate_stay_attested(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        _seed_full_catalog(store)
        folder = _dataset(tmp_path / "data")
        path = "tam_guide_evidence_1.json"
        payload = json.loads((folder / path).read_text())
        positive = payload["recommendations"][0]
        positive.update(card="Fire", canonical="Fire // Ice", oracle_id=str(UUID(int=104)))
        payload["recommendations"].append(dict(positive))
        _write(folder, path, payload)
        result = import_tam_evidence_datasets(store, folder)
        rows = store.connection.execute(
            "SELECT card_name, oracle_id FROM observation WHERE metric = 'guide_recommendation'"
        ).fetchall()
        assert [tuple(row) for row in rows] == [("Fire", str(UUID(int=104)))]
        assert result["cohorts"]["tam:guide:guide_a"]["unresolved_identity"] == 0
    finally:
        store.close()


def test_replacement_at_write_boundary_cannot_relabel_parsed_evidence(tmp_path: Path) -> None:
    folder = _dataset(tmp_path / "data")
    single = folder / "tam_bracket_signals_b5.json"
    guide = folder / "tam_guide_evidence_1.json"
    first = folder / "tam_archidekt_decks_1.json"
    # Split into genuinely separate parts. The established digest order is lexical (1,10,2).
    payload = json.loads(first.read_bytes())
    payload["decks"] *= 2
    payload["summary"]["archidekt"]["detail_captured"] = len(payload["decks"])
    parts = {}
    for part, deck in enumerate(payload["decks"], 1):
        path = folder / f"tam_archidekt_decks_{part}.json"
        raw = json.dumps({**payload, "part": part, "decks": [deck]}).encode()
        path.write_bytes(raw)
        parts[path.name] = raw
    single.write_bytes(single.read_bytes() + b"\r\n")
    expected = {
        single.name: hashlib.sha256(single.read_bytes()).hexdigest(),
        guide.name: hashlib.sha256(guide.read_bytes()).hexdigest(),
        "tam_archidekt_decks": hashlib.sha256(
            b"".join(name.encode() + parts[name] for name in sorted(parts))
        ).hexdigest(),
    }
    changed = False

    def replace_before_registration(statement: str) -> None:
        nonlocal changed
        if not changed and statement.startswith("DELETE FROM observation"):
            single.write_bytes(single.read_bytes().replace(b'"num_decks": 1', b'"num_decks": 2'))
            guide.write_bytes(b"{}")
            first.write_bytes(b"{}")
            (folder / "tam_archidekt_decks_11.json").write_bytes(b"{}")
            changed = True

    store = StudioStore.open(tmp_path / "store")
    try:
        db = store.connection
        db.set_trace_callback(replace_before_registration)
        result = import_tam_evidence_datasets(store, folder)
        assert changed
        assert result["archidekt"]["captured"] == 10
        observations = [tuple(row) for row in _observations(store)]
        assert ("tam:edhrec_bracket:5", "Synthetic Walker", "inclusion_pct", 1, 10) in observations
        assert (
            "tam:guide:guide_a",
            "Synthetic Walker",
            "guide_recommendation",
            None,
            None,
        ) in observations
        bindings = {
            title: (source_id, digest)
            for title, source_id, digest in db.execute(
                "SELECT DISTINCT s.title, s.source_id, s.sha256 "
                "FROM source s JOIN observation o USING(source_id)"
            )
            if title in expected
        }
        assert bindings == {key: ("src:" + digest[:16], digest) for key, digest in expected.items()}
    finally:
        store.close()


@pytest.mark.parametrize(
    "problem",
    [
        "extra_part",
        "mismatched_part",
        "mixed_date",
        "conflicting_summary",
        "damaged_guide",
        "malformed_archidekt",
        "missing_part",
        "duplicate_field",
        "date_on_duplicate",
        "invalid_guide_row",
        "invalid_signal_row",
        "missing_source_manifest",
        "unreadable_part",
        "source_alias",
        "missing_summary_date",
        "mixed_guide_date",
        "byte_budget",
        "file_budget",
    ],
)
def test_bad_evidence_snapshot_fails_before_writes(
    tmp_path: Path, problem: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _dataset(tmp_path / "data")
    store = StudioStore.open(tmp_path / "store")
    try:
        import_tam_evidence_datasets(store, folder)
        before = _observations(store)
        changes = store.connection.total_changes
        first = folder / "tam_archidekt_decks_1.json"
        second = folder / "tam_archidekt_decks_2.json"
        payload = json.loads(first.read_bytes())
        if problem == "extra_part":
            second.write_text(json.dumps({**payload, "part": 2, "decks": []}))
        elif problem == "mismatched_part":
            first.rename(second)
        elif problem in {"mixed_date", "date_on_duplicate"}:
            signal = folder / "tam_bracket_signals_b5.json"
            data = json.loads(signal.read_bytes())
            name = "Other" if problem == "mixed_date" else "Synthetic Walker"
            data["rows"].append({**data["rows"][0], "card": name, "snapshot_date": "2026-11-18"})
            signal.write_text(json.dumps(data))
        elif problem == "conflicting_summary":
            other = payload["decks"].pop()
            second.write_text(json.dumps({**payload, "part": 2, "decks": [other]}))
            payload["summary"]["archidekt"]["detail_captured"] = 4
            first.write_text(json.dumps(payload))
        elif problem == "damaged_guide":
            (folder / "tam_guide_evidence_1.json").write_bytes(b"{}")
        elif problem == "malformed_archidekt":
            _write(folder, first.name, {**payload, "decks": "broken"})
        elif problem == "missing_part":
            (folder / "tam_guide_evidence_2.json").unlink()
        elif problem == "invalid_signal_row":
            _write(folder, "tam_bracket_signals_b5.json", {"rows": [None]})
        elif problem == "missing_source_manifest":
            guide = folder / "tam_guide_evidence_1.json"
            payload = json.loads(guide.read_bytes())
            del payload["sources"]
            _write(folder, guide.name, payload)
        elif problem == "unreadable_part":
            second.mkdir()
        elif problem == "source_alias":
            # Byte-identical files would share a source ID even though their titles conflict.
            (folder / "tam_bracket_signals_b4.json").write_bytes(
                (folder / "tam_bracket_signals_b5.json").read_bytes()
            )
        elif problem == "missing_summary_date":
            del payload["collected_on"]
            _write(folder, first.name, payload)
        elif problem in {"invalid_guide_row", "mixed_guide_date"}:
            guide = folder / "tam_guide_evidence_2.json"
            payload = json.loads(guide.read_bytes())
            if problem == "mixed_guide_date":
                payload["retrieved_at"] = "2026-12-10"
            else:
                payload["recommendations"][0]["kind"] = "unsupported"
            _write(folder, guide.name, payload)
        elif problem == "byte_budget":
            size = sum(path.stat().st_size for path in folder.glob("*.json"))
            monkeypatch.setattr(tam_evidence_import, "_MAX_INPUT_BYTES", size - 1)
        elif problem == "file_budget":
            monkeypatch.setattr(tam_evidence_import, "_MAX_INPUT_FILES", 2)
        elif problem == "duplicate_field":
            (folder / "tam_bracket_signals_b5.json").write_bytes(b'{"rows":[{}],"rows":[]}')
        with pytest.raises(ValueError):
            import_tam_evidence_datasets(store, folder)
        assert store.connection.total_changes == changes
        assert _observations(store) == before
    finally:
        store.close()


def test_existing_source_lock_is_not_silently_relabelled(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "store")
    try:
        folder = _dataset(tmp_path / "data")
        digest = hashlib.sha256((folder / "tam_bracket_signals_b5.json").read_bytes()).hexdigest()
        store.register_source(
            data_class=DataClass.ORIGINAL_SOURCE,
            title="Different historical attribution",
            sha256=digest,
        )
        store.connection.commit()
        changes = store.connection.total_changes
        with pytest.raises(ValueError, match="conflicting evidence source"):
            import_tam_evidence_datasets(store, folder)
        assert store.connection.total_changes == changes
        assert _observations(store) == []
    finally:
        store.close()


def test_concurrent_source_collision_preserves_both_cohorts(tmp_path: Path) -> None:
    """Another importer may commit after preflight but before the first main write."""
    b5 = tmp_path / "five"
    b4 = tmp_path / "four"
    b5.mkdir()
    b4.mkdir()
    five = "tam_bracket_signals_b5.json"
    four = "tam_bracket_signals_b4.json"
    previous = {"card": "Synthetic Walker", "num_decks": 1, "potential_decks": 10}
    _write(b5, five, {"rows": [previous]})
    store = StudioStore.open(tmp_path / "store")
    other = StudioStore.open(tmp_path / "store")
    try:
        import_tam_evidence_datasets(store, b5)
        db = store.connection
        sql = "SELECT * FROM observation WHERE cohort = 'tam:edhrec_bracket:5'"
        before = db.execute(sql).fetchall()
        assert len(before) == 1
        # The optional bracket is absent: the same new bytes can validly belong
        # to either cohort, but the digest-prefixed source ID has only one title.
        _write(b5, five, {"rows": [{**previous, "num_decks": 2}]})
        (b4 / four).write_bytes((b5 / five).read_bytes())
        interleaved = False

        def import_other(statement: str) -> None:
            nonlocal interleaved
            if not interleaved and statement.startswith(
                "CREATE TEMP TABLE IF NOT EXISTS import_commander"
            ):
                import_tam_evidence_datasets(other, b4)
                interleaved = True

        db.set_trace_callback(import_other)
        with pytest.raises(ValueError, match="conflicting evidence source"):
            import_tam_evidence_datasets(store, b5)
        db.set_trace_callback(None)
        assert interleaved
        assert not db.in_transaction
        assert other.connection.execute(sql).fetchall() == before
        assert [
            tuple(row)
            for row in other.connection.execute(
                "SELECT o.cohort, o.numerator, s.title FROM observation o "
                "JOIN source s USING(source_id) ORDER BY o.cohort"
            )
        ] == [("tam:edhrec_bracket:4", 2, four), ("tam:edhrec_bracket:5", 1, five)]
    finally:
        other.close()
        store.close()


@pytest.mark.parametrize("display_layout", ("front_card", "reversible_card"))
def test_nonlegal_display_object_does_not_make_canonical_name_ambiguous(
    tmp_path: Path, display_layout: str
) -> None:
    store = StudioStore.open(tmp_path / "store")
    legal_id, display_id, other_id = (str(UUID(int=n)) for n in (601, 602, 603))
    try:
        _seed_full_catalog(store, ((legal_id, "Savage Lands"), (display_id, "Savage Lands")))
        with store.connection as db:
            db.execute(
                "UPDATE scryfall_card SET layout=?, commander_legality='not_legal' "
                "WHERE oracle_id=?",
                (display_layout, display_id),
            )
        catalog = tam_evidence_import._oracle_catalog(store)
        entry = tam_evidence_import._catalog_entry(catalog, "Savage Lands")
        assert entry is not None and entry[2] == legal_id

        with store.connection as db:
            source = db.execute(
                "SELECT source_id FROM scryfall_card WHERE oracle_id=?", (legal_id,)
            ).fetchone()[0]
            db.execute(
                "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
                "type_line, oracle_text, color_identity, commander_legality, keywords, "
                "produced_mana, source_id) VALUES (?, ?, 'Savage Lands', 'Savage Lands', "
                "'normal', 'Land', '', '', 'not_legal', '[]', '[]', ?)",
                (other_id, other_id, source),
            )
        catalog = tam_evidence_import._oracle_catalog(store)
        entry = tam_evidence_import._catalog_entry(catalog, "Savage Lands")
        assert entry is not None and entry[2] == ""
    finally:
        store.close()
