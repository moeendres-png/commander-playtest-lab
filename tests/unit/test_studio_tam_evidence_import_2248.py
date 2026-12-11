"""Validated TAM evidence datasets import as separated cohort observations (Refs #2248)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

import pytest

from commander_lab.studio import StudioStore, tam_finder_evidence
from commander_lab.studio.store import DataClass
from commander_lab.studio.tam_evidence_import import import_tam_evidence_datasets
from commander_lab.studio.tam_import import TAM_COMMANDER_NAME

REPO_DATA = Path(__file__).resolve().parents[2] / "data" / "research" / "tam_evidence_20261211"
WALKER = str(UUID(int=101))
TAM = str(UUID(int=102))


def _write(folder: Path, name: str, payload: dict[str, object]) -> None:
    (folder / name).write_text(json.dumps(payload), encoding="utf-8")


def _dataset(folder: Path) -> Path:
    folder.mkdir(parents=True)
    _write(folder, "README.md", {})  # placeholder replaced below
    (folder / "README.md").write_text("provenance\n", encoding="utf-8")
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
        "fingerprint": "fp-1",
        "cards": [
            {"name": TAM_COMMANDER_NAME, "quantity": 1},
            {"name": "Synthetic Walker", "quantity": 1},
            {"name": "Synthetic Basic", "quantity": 98},
        ],
    }
    _write(
        folder,
        "tam_archidekt_decks_1.json",
        {
            "collected_on": "2026-12-11",
            "decks": [
                deck,
                dict(deck),  # exact duplicate fingerprint: dropped
                {**deck, "fingerprint": "fp-2", "valid": False},  # invalid: excluded
                {
                    **deck,
                    "fingerprint": "fp-3",
                    "bracket_reported": None,
                    "cards": [{"name": "Synthetic Basic", "quantity": 100}],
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
                    "cards": [{"name": "Synthetic Walker", "quantity": 1}],
                },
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
                        "cards": [{"name": "Synthetic Basic", "quantity": 100}],
                    }
                ]
            },
        },
    )
    _write(
        folder,
        "tam_guide_evidence_1.json",
        {
            "retrieved_at": "2026-12-11",
            "recommendations": [
                {
                    "card": "Synthetic Walker",
                    "source": "guide_a",
                    "kind": "recommended",
                    "url": "https://example.invalid/guide",
                },
                {"card": "Synthetic Walker", "source": "guide_a", "kind": "mention"},
                {"card": "Cut Card", "source": "guide_a", "kind": "recommended_cut"},
            ],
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

    assert result["archidekt"] == {
        "captured": 4,
        "valid_unique": 2,
        "duplicates_dropped": 1,
        "snapshot": "2026-12-11",
    }
    # Duplicate + broken signal rows are counted, not silently dropped.
    assert result["cohorts"]["tam:edhrec_bracket:3"]["skipped_rows"] == 2
    by_cohort = {(row[0], row[1], row[2]): (row[3], row[4]) for row in rows}
    # Bracket signals stay separate; the duplicate and broken rows never land.
    assert by_cohort[("tam:edhrec_bracket:3", "Synthetic Walker", "inclusion_pct")] == (30, 60)
    assert by_cohort[("tam:edhrec_bracket:5", "Synthetic Walker", "inclusion_pct")] == (1, 10)
    assert not any(row[1] == "Broken Row" for row in rows)
    # Archidekt: one valid B3 list and one valid unbracketed list, never summed.
    assert by_cohort[("tam:archidekt_bracket:3", "Synthetic Walker", "inclusion_pct")] == (1, 1)
    assert by_cohort[("tam:archidekt_bracket:none", "Synthetic Basic", "inclusion_pct")] == (1, 1)
    # Absence from a captured sample is not written as a recorded zero.
    assert ("tam:archidekt_bracket:none", "Synthetic Walker", "inclusion_pct") not in by_cohort
    # Curated complete lists only; the incomplete reference contributes nothing.
    assert by_cohort[("tam:curated_bracket:4", "Synthetic Walker", "inclusion_pct")] == (1, 1)
    assert not any(row[0] == "tam:curated_bracket:3" for row in rows)
    assert by_cohort[("tam:topdeck_tournament", "Synthetic Basic", "inclusion_pct")] == (1, 1)
    # Guide recommendations are their own metric without a deck denominator;
    # mentions and cuts are not recommendations.
    assert by_cohort[("tam:guide:guide_a", "Synthetic Walker", "guide_recommendation")] == (
        None,
        None,
    )
    assert not any(row[1] == "Cut Card" for row in rows)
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
    finally:
        store.close()

    assert not limited
    by_cohort = {row["cohort"]: row for row in rows}
    assert by_cohort["tam:edhrec_bracket:3"]["n"] == 30
    assert by_cohort["tam:edhrec_bracket:3"]["total"] == 60
    assert by_cohort["tam:edhrec_bracket:5"]["total"] == 10
    assert by_cohort["tam:archidekt_bracket:3"]["source"] == "imported_tam_evidence"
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
            "tam:guide:possibility_engine": 35,
            "tam:guide:shielded_lotus": 10,
        }
        guide_total = sum(
            entry["recommended_cards"]
            for cohort, entry in cohorts.items()
            if cohort.startswith("tam:guide:")
        )
        assert guide_total == 183
        # Re-import replaces instead of doubling.
        again = import_tam_evidence_datasets(store, REPO_DATA)
        assert again["observations_written"] == result["observations_written"]
    finally:
        store.close()
