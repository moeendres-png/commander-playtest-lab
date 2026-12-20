"""Provisional corrections layer: store, loader, board and deck-builder overlay (#2108, #2462).

All data is synthetic. A correction is a third owner-local file next to the rows file and the
scaling supplement. It never rewrites a stored row; it only changes the effective provisional H
while the provisional lane is open and the stored H still equals the correction's ``h_old``.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import answer_models, finder_pool_filter, provisional_ratings, web
from tests.unit.test_finder_pool_filter_2108 import (
    CARPET_OID,
    OID_CREATURE_500,
    OID_OWNED_EXPENSIVE,
    OID_SPELL_200,
    _install_synthetic_l3,
    _seed_synthetic_studio,
)
from tests.unit.test_provisional_board_2108 import (
    BAND_OF_H,
    SCALING,
    _assert_gate_closed,
    _board,
    _provision,
    _prow,
    _rows,
)
from tests.unit.test_provisional_scaling_2108 import ZEPHYR_BOOTS_OID, _add_store_land

OID_A = "20000000-0000-4000-8000-000000000001"
OID_B = "20000000-0000-4000-8000-000000000002"
OID_C = "20000000-0000-4000-8000-000000000003"
CHULANE = "Chulane, Teller of Tales"


def _crow(oid: str, h_old: int, h_new: int, **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "commander": "chulane",
        "oracle_id": oid,
        "name": "Synthetic Card",
        "h_old": h_old,
        "h_new": h_new,
        "reason": "Synthetic correction reason.",
        "source": "synthetic adjudication",
        "decided_at": "2026-12-20",
    }
    row.update(over)
    return row


def _correct(data: Path, rows: list[dict[str, object]], deck: str = "chulane") -> None:
    provisional_ratings.write_provisional_corrections(
        data, {deck: rows}, repo_root=data / "no-repo"
    )


def _folder(data: Path) -> Path:
    return data / provisional_ratings.FOLDER_NAME


def _manifest(data: Path) -> dict[str, object]:
    return json.loads((_folder(data) / "manifest.json").read_text(encoding="utf-8"))


def _retag(data: Path, deck: str, lines: list[str], *, repin: bool = True) -> None:
    payload = "".join(line + "\n" for line in lines).encode("utf-8")
    (_folder(data) / f"{deck}_corrections.jsonl").write_bytes(payload)
    if repin:
        manifest = _manifest(data)
        entry = manifest["decks"][deck]  # type: ignore[index]
        entry["corrections"] = {
            "sha256": hashlib.sha256(payload).hexdigest(),
            "row_count": len(lines),
        }
        (_folder(data) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def _load(data: Path, deck: str = "chulane") -> dict[str, dict[str, object]] | None:
    return provisional_ratings.load_provisional_corrections(
        data, deck, repo_root=data.parent / "other-repo"
    )


# --------------------------------------------------------------------------- store


def test_roundtrip_manifest_pin_and_loader(tmp_path: Path) -> None:
    data = tmp_path / "data"
    written = provisional_ratings.write_provisional_corrections(
        data,
        {"chulane": [_crow(OID_A, 50, 70), _crow(OID_B, 80, 60)]},
        repo_root=tmp_path / "repo",
    )
    assert written == {"chulane": 2}
    manifest = _manifest(data)
    assert manifest["schema"] == provisional_ratings.SCHEMA
    assert manifest["qualified"] is False and manifest["provisional"] is True
    payload = (_folder(data) / "chulane_corrections.jsonl").read_bytes()
    entry = manifest["decks"]["chulane"]["corrections"]  # type: ignore[index]
    assert entry == {"sha256": hashlib.sha256(payload).hexdigest(), "row_count": 2}
    loaded = _load(data)
    assert loaded is not None and sorted(loaded) == [OID_A, OID_B]
    assert loaded[OID_A]["h_old"] == 50 and loaded[OID_A]["h_new"] == 70
    assert loaded[OID_A]["decided_at"] == "2026-12-20"
    assert _load(data, "tam") is None


def test_absent_pin_or_file_means_no_corrections(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    assert _load(data) is None  # rows file and manifest, but no corrections pin
    _correct(data, [_crow(OID_A, 50, 70)])
    (_folder(data) / "chulane_corrections.jsonl").unlink()
    assert _load(data) is None
    assert provisional_ratings.load_provisional_corrections(None, "chulane") is None


def test_writer_keeps_rows_scaling_pin_and_other_decks(tmp_path: Path) -> None:
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    provisional_ratings.write_provisional_ratings(
        data, {"chulane": [_prow(OID_A, "A", 50)], "tam": [_prow(OID_B, "B", 60)]}, repo_root=repo
    )
    provisional_ratings.write_provisional_scaling(
        data,
        {"chulane": [{"oracle_id": OID_A, "name": "A", "player_scaling": SCALING, "basis": "x"}]},
        repo_root=repo,
    )
    rows_bytes = (_folder(data) / "chulane.jsonl").read_bytes()
    before = _manifest(data)["decks"]
    _correct(data, [_crow(OID_A, 50, 70)])
    after = _manifest(data)["decks"]
    assert (_folder(data) / "chulane.jsonl").read_bytes() == rows_bytes
    assert after["tam"] == before["tam"]  # type: ignore[index]
    for key in ("sha256", "row_count", "scaling"):
        assert after["chulane"][key] == before["chulane"][key]  # type: ignore[index]
    assert "corrections" in after["chulane"]  # type: ignore[index]


def test_rows_rewrite_keeps_corrections_pin(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    _correct(data, [_crow(OID_A, 50, 70)])
    pin = copy.deepcopy(_manifest(data)["decks"]["chulane"]["corrections"])  # type: ignore[index]
    _provision(data, "chulane", [_prow(OID_A, "A", 50), _prow(OID_B, "B", 60)])
    assert _manifest(data)["decks"]["chulane"]["corrections"] == pin  # type: ignore[index]


def test_corrections_writer_is_atomic_and_keeps_old_pair_on_invalid_batch(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    _correct(data, [_crow(OID_A, 50, 70)])
    before = (_folder(data) / "chulane_corrections.jsonl").read_bytes()
    manifest_before = (_folder(data) / "manifest.json").read_bytes()
    with pytest.raises(provisional_ratings.ProvisionalRatingsError):
        _correct(data, [_crow(OID_B, 60, 65), _crow(OID_C, 60, 60)])
    assert (_folder(data) / "chulane_corrections.jsonl").read_bytes() == before
    assert (_folder(data) / "manifest.json").read_bytes() == manifest_before


def test_corrections_inside_repo_and_symlinks_are_refused(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    with pytest.raises(provisional_ratings.ProvisionalRatingsError):
        provisional_ratings.write_provisional_corrections(
            repo / "data", {"chulane": [_crow(OID_A, 50, 70)]}, repo_root=repo
        )
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    _correct(data, [_crow(OID_A, 50, 70)])
    real = _folder(data) / "chulane_corrections.jsonl"
    moved = tmp_path / "moved.jsonl"
    real.rename(moved)
    real.symlink_to(moved)
    assert _load(data) is None


@pytest.mark.parametrize(
    "over",
    [
        {"h_old": 52},
        {"h_new": 101},
        {"h_new": -5},
        {"h_new": 72},
        {"h_new": 50},  # equal to h_old
        {"h_old": True},
        {"h_new": 70.0},
        {"h_new": "70"},
        {"h_old": None},
        {"reason": ""},
        {"reason": "   "},
        {"reason": 3},
        {"source": ""},
        {"source": None},
        {"decided_at": "20-12-2026"},
        {"decided_at": "2026-13-01"},
        {"decided_at": "20261220"},
        {"decided_at": 20261220},
        {"commander": "nobody"},
        {"commander": "tam"},  # does not match the deck it is written for
        {"oracle_id": "not-a-uuid"},
        {"name": ""},
        {"land": True},
        {"status": "hold"},
        {"player_scaling": None},
        {"h_base": 70},
        {"bracket": 3},
        {"brackets": [3]},
    ],
)
def test_invalid_correction_rows_are_rejected(tmp_path: Path, over: dict[str, object]) -> None:
    with pytest.raises(provisional_ratings.ProvisionalRatingsError):
        provisional_ratings.write_provisional_corrections(
            tmp_path / "data",
            {"chulane": [{**_crow(OID_A, 50, 70), **over}]},
            repo_root=tmp_path / "repo",
        )
    assert not (_folder(tmp_path / "data") / "chulane_corrections.jsonl").exists()


def test_missing_key_duplicate_oracle_id_and_empty_batch_are_rejected(tmp_path: Path) -> None:
    broken = _crow(OID_A, 50, 70)
    del broken["source"]
    for rows in ([broken], [_crow(OID_A, 50, 70), _crow(OID_A, 50, 60)], []):
        with pytest.raises(provisional_ratings.ProvisionalRatingsError):
            _correct(tmp_path / "data", rows)


def test_loader_verifies_sha256_row_count_and_file_content(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    _correct(data, [_crow(OID_A, 50, 70)])
    path = _folder(data) / "chulane_corrections.jsonl"
    good = path.read_bytes()
    assert _load(data) is not None
    # Content changed without a new pin: hash mismatch.
    path.write_bytes(good + b"\n")
    assert _load(data) is None
    path.write_bytes(good.replace(b'"h_new": 70', b'"h_new": 95'))
    assert _load(data) is None
    path.write_bytes(good)
    assert _load(data) is not None
    # Pin with the wrong row count.
    manifest = _manifest(data)
    manifest["decks"]["chulane"]["corrections"]["row_count"] = 2  # type: ignore[index]
    (_folder(data) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert _load(data) is None


def test_loader_rejects_a_repinned_file_with_an_invalid_or_duplicate_row(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    _correct(data, [_crow(OID_A, 50, 70)])
    valid = json.dumps(_crow(OID_A, 50, 70))
    for lines in (
        [json.dumps({**_crow(OID_A, 50, 70), "extra": 1})],
        [json.dumps(_crow(OID_A, 50, 50))],
        [valid, valid],
        [json.dumps(_crow(OID_A, 50, 70, commander="tam"))],
        ['{"oracle_id": "x", "oracle_id": "y"}'],
        [],
    ):
        _retag(data, "chulane", lines)
        assert _load(data) is None


def test_manifest_stays_compatible_for_older_readers(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _provision(data, "chulane", [_prow(OID_A, "A", 50)])
    _correct(data, [_crow(OID_A, 50, 70)])
    rows = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
    assert rows is not None and rows[OID_A]["h_base"] == 50


# --------------------------------------------------------------------------- board


def _seed(tmp_path: Path, rows: list[dict[str, object]]) -> Path:
    data = _seed_synthetic_studio(tmp_path)
    _provision(data, "chulane", rows)
    return data


def test_matching_correction_changes_effective_h_and_recomputes_tier(tmp_path: Path) -> None:
    data = _seed(
        tmp_path,
        [
            _prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 80),
            _prow(OID_SPELL_200, "Spell At 200", 45),
        ],
    )
    baseline = _board(data)
    assert _rows(baseline)[OID_OWNED_EXPENSIVE]["tier_provisional"] == "A"
    _correct(data, [_crow(OID_OWNED_EXPENSIVE, 80, 40)])
    board = _board(data)
    _assert_gate_closed(board)
    row = _rows(board)[OID_OWNED_EXPENSIVE]
    assert (row["h_base"], row["h"]) == (40, 40)
    assert row["provisional"] is True and row["provisional_corrected"] is True
    assert row["h_provisional_original"] == 80
    assert row["tier_provisional"] == "D" == BAND_OF_H[40]
    assert row["tier"] is None
    other = _rows(board)[OID_SPELL_200]
    assert other["provisional_corrected"] is False and other["h_provisional_original"] is None
    assert (other["h"], other["tier_provisional"]) == (45, "C")
    assert board["provisional_corrected_count"] == 1
    assert board["provisional_correction_stale_count"] == 0
    assert board["provisional_row_count"] == baseline["provisional_row_count"] == 2


@pytest.mark.parametrize(("h_new", "tier"), [(95, "S"), (75, "A"), (65, "B"), (50, "C"), (20, "F")])
def test_corrected_tier_follows_the_h_band(tmp_path: Path, h_new: int, tier: str) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 30)])
    _correct(data, [_crow(OID_SPELL_200, 30, h_new)])
    row = _rows(_board(data))[OID_SPELL_200]
    assert row["h"] == h_new and row["tier_provisional"] == tier == BAND_OF_H[h_new]


def test_correction_uses_the_corrected_h_with_the_provisional_scaling(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 50, player_scaling=SCALING)])
    _correct(data, [_crow(OID_SPELL_200, 50, 70)])
    row8 = _rows(_board(data, players=8))[OID_SPELL_200]
    assert (row8["h_base"], row8["h"], row8["scaling_delta"]) == (70, 80, 10)
    assert row8["tier_provisional"] == "A" and row8["provisional_corrected"] is True
    assert row8["h_provisional_original"] == 50


def test_stale_correction_is_not_applied_and_is_counted(tmp_path: Path) -> None:
    data = _seed(
        tmp_path,
        [_prow(OID_SPELL_200, "Spell At 200", 55), _prow(OID_OWNED_EXPENSIVE, "Relic", 80)],
    )
    baseline = _board(data)
    # h_old 50 no longer matches the stored 55; the second correction matches.
    _correct(data, [_crow(OID_SPELL_200, 50, 25), _crow(OID_OWNED_EXPENSIVE, 80, 60)])
    board = _board(data)
    stale = _rows(board)[OID_SPELL_200]
    assert stale["h"] == 55 and stale["h_base"] == 55
    assert stale["provisional_corrected"] is False and stale["h_provisional_original"] is None
    assert stale["tier_provisional"] == _rows(baseline)[OID_SPELL_200]["tier_provisional"]
    assert board["provisional_correction_stale_count"] == 1
    assert board["provisional_corrected_count"] == 1
    assert _rows(board)[OID_OWNED_EXPENSIVE]["h"] == 60


def test_correction_for_an_unknown_or_non_provisional_card_counts_as_stale(
    tmp_path: Path,
) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 55)])
    _correct(data, [_crow(OID_A, 50, 70), _crow(OID_OWNED_EXPENSIVE, 30, 35)])
    board = _board(data)
    assert board["provisional_corrected_count"] == 0
    assert board["provisional_correction_stale_count"] == 2
    assert all(r["provisional_corrected"] is False for r in board["rows"])  # type: ignore[attr-defined]


def test_correction_is_not_applied_to_a_scaling_only_row(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 55)])
    provisional_ratings.write_provisional_scaling(
        data,
        {
            "chulane": [
                {
                    "oracle_id": ZEPHYR_BOOTS_OID,
                    "name": "Zephyr Boots",
                    "player_scaling": SCALING,
                    "basis": "x",
                }
            ]
        },
        repo_root=data / "no-repo",
    )
    _correct(data, [_crow(ZEPHYR_BOOTS_OID, 30, 60)])  # the older working H is 30
    board = _board(data)
    row = _rows(board)[ZEPHYR_BOOTS_OID]
    assert row["provisional_scaling_only"] is True
    assert row["h_base"] == 30 and row["provisional_corrected"] is False
    assert board["provisional_corrected_count"] == 0
    assert board["provisional_correction_stale_count"] == 1


def test_land_guard_wins_over_a_correction(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _add_store_land(data, OID_A, "Synthetic Land")
    _provision(
        data,
        "chulane",
        [_prow(OID_A, "Synthetic Land", 70), _prow(OID_SPELL_200, "Spell At 200", 45)],
    )
    _correct(data, [_crow(OID_A, 70, 30)])
    board = _board(data)
    land = _rows(board)[OID_A]
    assert land["land"] is True and land["h"] is None and land["status"] == "unrated"
    assert land["provisional"] is False and land["provisional_corrected"] is False
    assert land["h_provisional_original"] is None and land["tier_provisional"] is None
    assert board["provisional_corrected_count"] == 0
    assert board["provisional_correction_stale_count"] == 1
    pool = {"cards": [{"oracle_id": OID_A, "name": "Synthetic Land", "group": "Land"}]}
    card = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], players=6, folder=data)["cards"][
        0
    ]  # type: ignore[index]
    assert card["rating_h"] is None and card["rating_provisional"] is False
    assert card["rating_provisional_corrected"] is False
    assert card["rating_h_provisional_original"] is None


def test_hold_row_is_never_corrected(tmp_path: Path) -> None:
    data = _seed(
        tmp_path,
        [_prow(OID_OWNED_EXPENSIVE, "Relic", None), _prow(OID_SPELL_200, "Spell At 200", 45)],
    )
    _correct(data, [_crow(OID_OWNED_EXPENSIVE, 50, 70)])
    board = _board(data)
    assert board["provisional_corrected_count"] == 0
    assert all(r["provisional_corrected"] is False for r in board["rows"])  # type: ignore[attr-defined]


def test_carpet_of_flowers_stays_hold_with_a_correction(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 45)])
    _correct(data, [_crow(CARPET_OID, 50, 70)])
    row = _rows(_board(data))[CARPET_OID]
    assert row["status"] == "hold" and row["h"] is None and row["h_base"] is None
    assert row["provisional_corrected"] is False and row["tier_provisional"] is None


def test_stored_rows_manifest_and_files_are_untouched_by_the_effect(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 45)])
    _correct(data, [_crow(OID_SPELL_200, 45, 80)])
    snapshot = {p.name: p.read_bytes() for p in _folder(data).iterdir()}
    row = _rows(_board(data))[OID_SPELL_200]
    assert row["h"] == 80
    loaded = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
    assert loaded is not None and loaded[OID_SPELL_200]["h_base"] == 45  # stored H unchanged
    assert {p.name: p.read_bytes() for p in _folder(data).iterdir()} == snapshot


@pytest.mark.parametrize("break_how", ["content", "pin", "repin_invalid"])
def test_broken_corrections_file_changes_nothing_on_the_board(
    tmp_path: Path, break_how: str
) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 45)])
    baseline = _board(data)
    _correct(data, [_crow(OID_SPELL_200, 45, 80)])
    path = _folder(data) / "chulane_corrections.jsonl"
    if break_how == "content":
        path.write_bytes(path.read_bytes() + b" \n")
    elif break_how == "pin":
        manifest = _manifest(data)
        manifest["decks"]["chulane"]["corrections"]["sha256"] = "0" * 64  # type: ignore[index]
        (_folder(data) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    else:
        _retag(data, "chulane", [json.dumps(_crow(OID_SPELL_200, 45, 45))])
    board = _board(data)
    assert board == baseline
    assert board["provisional_corrected_count"] == 0
    assert board["provisional_correction_stale_count"] == 0


def test_absent_corrections_leave_the_board_keys_at_zero(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 45)])
    board = _board(data)
    assert board["provisional_corrected_count"] == 0
    assert board["provisional_correction_stale_count"] == 0
    row = _rows(board)[OID_SPELL_200]
    assert row["provisional_corrected"] is False and row["h_provisional_original"] is None


def test_live_gate_ignores_corrections_completely(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    _provision(
        data,
        "chulane",
        [
            _prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 10),
            _prow(OID_CREATURE_500, "Creature At 500", 95),
        ],
    )
    baseline = {p: _board(data, players=p) for p in (4, 6, 8)}
    assert baseline[6]["release_gate"]["live_sf_tiers_enabled"] is True  # type: ignore[index]
    _correct(data, [_crow(OID_CREATURE_500, 95, 20), _crow(OID_OWNED_EXPENSIVE, 10, 90)])
    for players, expected in baseline.items():
        assert _board(data, players=players) == expected
    board = _board(data)
    assert board["provisional_corrected_count"] == 0
    assert board["provisional_correction_stale_count"] == 0
    assert _rows(board)[OID_OWNED_EXPENSIVE]["tier"] == "A"
    pool = {"cards": [{"oracle_id": OID_CREATURE_500, "name": "Creature At 500"}], "unowned": []}
    card = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], folder=data)["cards"][0]  # type: ignore[index]
    assert card["rating_provisional_corrected"] is False


def test_failed_dataset_integrity_does_not_unlock_corrections(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    _provision(data, "chulane", [_prow(OID_CREATURE_500, "Creature At 500", 95)])
    _correct(data, [_crow(OID_CREATURE_500, 95, 20)])
    (data / "qualified_ratings" / "chulane.jsonl").unlink()
    board = _board(data)
    assert board["provisional_sf_tiers_enabled"] is False
    assert board["provisional_corrected_count"] == 0
    assert all(r["provisional_corrected"] is False for r in board["rows"])  # type: ignore[attr-defined]


def test_corrections_are_per_deck(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 45)])
    provisional_ratings.write_provisional_ratings(
        data, {"tam": [_prow(OID_SPELL_200, "Spell At 200", 45)]}, repo_root=data / "no-repo"
    )
    _correct(data, [_crow(OID_SPELL_200, 45, 80, commander="tam")], deck="tam")
    assert _rows(_board(data))[OID_SPELL_200]["h"] == 45  # Chulane has no corrections pin
    assert _load(data, "tam") is not None


# --------------------------------------------------------------------------- deck-builder overlay


def test_attach_pool_ratings_exposes_the_correction_and_original_h(tmp_path: Path) -> None:
    data = _seed(
        tmp_path,
        [
            _prow(OID_OWNED_EXPENSIVE, "Relic", 80, player_scaling=SCALING),
            _prow(OID_SPELL_200, "Spell At 200", 45),
        ],
    )
    _correct(data, [_crow(OID_OWNED_EXPENSIVE, 80, 60), _crow(OID_SPELL_200, 50, 30)])
    pool = {
        "cards": [{"oracle_id": OID_OWNED_EXPENSIVE, "name": "Relic"}],
        "unowned": [{"oracle_id": OID_SPELL_200, "name": "Spell At 200"}],
    }
    out = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], players=8, folder=data)
    corrected = out["cards"][0]  # type: ignore[index]
    assert (corrected["rating_h_base"], corrected["rating_h"]) == (60, 70)
    assert corrected["rating_provisional"] is True
    assert corrected["rating_provisional_corrected"] is True
    assert corrected["rating_h_provisional_original"] == 80
    assert corrected["rating_tier"] is None
    stale = out["unowned"][0]  # type: ignore[index]
    assert stale["rating_h_base"] == 45
    assert stale["rating_provisional_corrected"] is False
    assert stale["rating_h_provisional_original"] is None


def test_attach_pool_ratings_without_corrections_marks_nothing(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_SPELL_200, "Spell At 200", 45)])
    pool = {"cards": [{"oracle_id": OID_SPELL_200, "name": "x"}], "unowned": []}
    card = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], folder=data)["cards"][0]  # type: ignore[index]
    assert card["rating_provisional_corrected"] is False
    assert card["rating_h_provisional_original"] is None


def test_http_routes_carry_the_correction_through_the_validated_answer(tmp_path: Path) -> None:
    data = _seed(tmp_path, [_prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 80)])
    _correct(data, [_crow(OID_OWNED_EXPENSIVE, 80, 40)])
    with TestClient(web.create_app(data)) as client:
        board = client.get("/api/finder-pool/chulane?players=6").json()
        row = _rows(board)[OID_OWNED_EXPENSIVE]
        assert row["h"] == 40 and row["provisional_corrected"] is True
        assert row["h_provisional_original"] == 80 and row["tier"] is None
        assert board["provisional_corrected_count"] == 1
        pool = client.get(
            "/api/pool?commander=Chulane%2C+Teller+of+Tales&include_unowned=true"
            "&relevant_pool=true&players=6"
        ).json()
        answer_models.PoolAnswer.model_validate(pool)
        card = next(c for c in pool["cards"] if c["oracle_id"] == OID_OWNED_EXPENSIVE)
        assert card["rating_h"] == 40 and card["rating_provisional_corrected"] is True
        assert card["rating_h_provisional_original"] == 80 and card["rating_tier"] is None


def test_corrections_are_not_even_read_while_the_live_gate_is_open_or_integrity_failed(
    tmp_path: Path,
) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    _provision(data, "chulane", [_prow(OID_CREATURE_500, "Creature At 500", 95)])
    _correct(data, [_crow(OID_CREATURE_500, 95, 20)])
    studio = finder_pool_filter.source.STUDIO
    live = finder_pool_filter._resolve_release_gate_and_scores(data, "chulane", 6, {}, studio)
    assert live[0]["live_sf_tiers_enabled"] is True and live[4] == 0
    assert live[1][OID_CREATURE_500].get("provisional_corrected") is not True
    (data / "qualified_ratings" / "chulane.jsonl").unlink()
    broken = finder_pool_filter._resolve_release_gate_and_scores(data, "chulane", 6, {}, studio)
    assert broken[4] == 0
    assert broken[1].get(OID_CREATURE_500, {}).get("provisional_corrected") is not True
