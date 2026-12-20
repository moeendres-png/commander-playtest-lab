"""Provisional star tier for lands in the Studio's provisional lane (#2108, #2462).

Owner decision 2026-12-21: lands get a provisional S*-F* tier in the provisional lane, shown with
a land marker; the qualified path stays locked. All data is synthetic. The land tier comes from
the working H alone; ``tier`` stays ``None``, the gate stays closed, a HOLD never gets a tier and
nothing is shown without an open lane.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from commander_lab.studio import finder_pool_filter, provisional_ratings
from tests.unit.test_finder_pool_filter_2108 import (
    OID_SPELL_200,
    _seed_synthetic_studio,
)
from tests.unit.test_provisional_board_2108 import (
    BAND_OF_H,
    SCALING,
    _assert_gate_closed,
    _board,
    _prow,
    _rows,
)
from tests.unit.test_provisional_corrections_2108 import _correct, _crow
from tests.unit.test_provisional_scaling_2108 import (
    OID_A,
    OID_B,
    ZOETIC_CAVERN_OID,
    _add_store_land,
)

CHULANE = "Chulane, Teller of Tales"
OIDS = [f"30000000-0000-4000-8000-00000000000{i}" for i in range(1, 6)]

_SCRIPT = (
    Path(__file__).resolve().parents[2] / "scripts/analysis/provisional_ratings_import_2108.py"
)
_spec = importlib.util.spec_from_file_location("provisional_import_lands_2462", _SCRIPT)
assert _spec is not None and _spec.loader is not None
importer = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = importer
_spec.loader.exec_module(importer)


def _lrow(oid: str, name: str, h: int | None, **over: object) -> dict[str, object]:
    return _prow(oid, name, h, land=True, **over)


def _provision_lands(data: Path, rows: list[dict[str, object]], *, nonland: bool = False) -> None:
    extra = [_prow(OID_SPELL_200, "Spell At 200", 45)] if nonland else []
    provisional_ratings.write_provisional_ratings(
        data, {"chulane": extra + rows}, repo_root=data / "no-repo", allow_lands=True
    )


def _land_data(tmp_path: Path, h: int | None = 70, **over: object) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    data = _seed_synthetic_studio(tmp_path)
    _add_store_land(data, OID_A, "Synthetic Land")
    _provision_lands(data, [_lrow(OID_A, "Synthetic Land", h, **over)])
    return data


def _older_land_data(tmp_path: Path) -> Path:
    """Lane open by one non-land row; the sealed single land (H 55) has no provisional row."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    data = _seed_synthetic_studio(tmp_path)
    provisional_ratings.write_provisional_ratings(
        data, {"chulane": [_prow(OID_SPELL_200, "Spell At 200", 45)]}, repo_root=data / "no-repo"
    )
    return data


def _attach(data: Path, oid: str, players: int = 6) -> dict[str, object]:
    pool = {"cards": [{"oracle_id": oid, "name": "x", "group": "Land"}]}
    out = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], players=players, folder=data)
    card: dict[str, object] = out["cards"][0]  # type: ignore[index]
    return card


# ------------------------------------------------------------------------ store and writer


def test_writer_rejects_land_rows_by_default_and_accepts_them_explicitly(tmp_path: Path) -> None:
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    with pytest.raises(provisional_ratings.ProvisionalRatingsError, match="land rows"):
        provisional_ratings.write_provisional_ratings(
            data, {"chulane": [_lrow(OID_A, "L", 70)]}, repo_root=repo
        )
    assert not (data / provisional_ratings.FOLDER_NAME).exists()
    written = provisional_ratings.write_provisional_ratings(
        data, {"chulane": [_lrow(OID_A, "L", 70), _prow(OID_B, "S", 50)]}, repo, allow_lands=True
    )
    assert written == {"chulane": 2}
    loaded = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo)
    assert loaded is not None and loaded[OID_A]["land"] is True and loaded[OID_B]["land"] is False
    manifest = json.loads((data / "provisional_ratings/manifest.json").read_text(encoding="utf-8"))
    assert manifest["qualified"] is False and manifest["provisional"] is True
    assert manifest["decks"]["chulane"]["row_count"] == 2


def test_writer_still_rejects_duplicates_among_land_rows(tmp_path: Path) -> None:
    with pytest.raises(provisional_ratings.ProvisionalRatingsError, match="duplicate"):
        provisional_ratings.write_provisional_ratings(
            tmp_path / "data",
            {"chulane": [_lrow(OID_A, "L", 70), _lrow(OID_A, "L again", 50)]},
            tmp_path / "repo",
            allow_lands=True,
        )


# ------------------------------------------------------------------------------- importer


def _import(
    tmp_path: Path,
    rows: list[dict[str, object]],
    capsys: pytest.CaptureFixture[str],
    *flags: str,
) -> tuple[int, str]:
    source = tmp_path / "private" / "working.jsonl"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    code = importer.main(
        [
            "--input",
            str(source),
            "--data-folder",
            str(tmp_path / "data"),
            "--repo-root",
            str(tmp_path / "repo"),
            *flags,
        ]
    )
    return code, capsys.readouterr().out


def _in(oid: str, **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "alias_id": "A-0001",
        "h_base": 70,
        "status": "ok",
        "player_scaling": None,
        "role": "ramp",
        "reason": "Synthetic reason.",
        "limit": None,
        "commander": "chulane",
        "oracle_id": oid,
        "name": "Synthetic Card",
        "basis": "synthetic",
    }
    row.update(over)
    return row


def test_importer_default_drops_lands_and_the_flag_writes_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        _in(OIDS[0]),
        _in(OIDS[1], land=True),
        _in(OIDS[2], type_line="Land — Forest"),
        _in(OIDS[3], status="hold", h_base=None),
        _in(OIDS[4], land=True, status="hold", h_base=None),
    ]
    code, out = _import(tmp_path / "a", rows, capsys)
    assert code == 0 and "dropped_land=3" in out and "included_land" not in out
    default = provisional_ratings.load_provisional_ratings(
        tmp_path / "a/data", "chulane", repo_root=tmp_path / "a/repo"
    )
    assert default is not None and sorted(default) == [OIDS[0]]

    code, out = _import(tmp_path / "b", rows, capsys, "--include-lands")
    assert code == 0 and "included_land=2" in out and "dropped_land=0" in out
    assert "dropped_hold=2" in out  # a HOLD row never enters, land or not
    flagged = provisional_ratings.load_provisional_ratings(
        tmp_path / "b/data", "chulane", repo_root=tmp_path / "b/repo"
    )
    assert flagged is not None and sorted(flagged) == sorted(OIDS[:3])
    assert flagged[OIDS[1]]["land"] is True and flagged[OIDS[0]]["land"] is False


def test_importer_flag_keeps_rejecting_duplicates_of_land_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [_in(OIDS[0], land=True), _in(OIDS[0], land=True)]
    code, out = _import(tmp_path / "c", rows, capsys, "--include-lands")
    assert code != 0 and "invalid_rows=1" in out
    assert not (tmp_path / "c/data/provisional_ratings").exists()


# ------------------------------------------------------------------------------- the board


@pytest.mark.parametrize("h", sorted(BAND_OF_H))
def test_provisional_land_row_gets_the_band_tier_and_never_the_qualified_tier(
    tmp_path: Path, h: int
) -> None:
    data = _land_data(tmp_path, h)
    board = _board(data)
    _assert_gate_closed(board)
    assert board["provisional_sf_tiers_enabled"] is True
    land = _rows(board)[OID_A]
    assert land["land"] is True and land["provisional"] is True
    assert land["provisional_land"] is True
    assert land["tier_provisional"] == BAND_OF_H[h]
    assert land["tier"] is None and land["h"] == h and land["status"] == "single"
    assert land["version"] == "provisional" and land["provisional_scaling_only"] is False
    assert board["provisional_row_count"] == 1 and board["provisional_land_count"] >= 1


@pytest.mark.parametrize("players", [4, 8])
def test_land_without_scaling_keeps_its_tier_at_four_and_eight_players(
    tmp_path: Path, players: int
) -> None:
    data = _land_data(tmp_path, 85)
    land = _rows(_board(data, players=players))[OID_A]
    assert land["scaling_delta"] is None and land["player_scaling"] is None
    assert land["h"] == 85 and land["tier_provisional"] == "A"
    assert land["provisional_land"] is True and land["tier"] is None


def test_land_with_scaling_uses_it(tmp_path: Path) -> None:
    data = _land_data(tmp_path, 70, player_scaling=SCALING)
    low = _rows(_board(data, players=4))[OID_A]
    high = _rows(_board(data, players=8))[OID_A]
    assert (low["h"], low["tier_provisional"]) == (60, "B")
    assert (high["h"], high["tier_provisional"]) == (80, "A")


def test_land_hold_row_gets_no_tier(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _add_store_land(data, OID_A, "Synthetic Land")
    _provision_lands(data, [_lrow(OID_A, "Synthetic Land", None)], nonland=True)
    land = _rows(_board(data))[OID_A]
    assert land["status"] == "hold" and land["h"] is None
    assert land["tier_provisional"] is None and land["tier"] is None


def test_older_stored_land_h_gets_a_tier_without_changing_the_row(tmp_path: Path) -> None:
    data = _older_land_data(tmp_path)
    board = _board(data)
    row = _rows(board)[ZOETIC_CAVERN_OID]
    assert row["land"] is True and row["provisional"] is True
    assert row["provisional_land"] is True
    assert (row["h_base"], row["h"], row["status"]) == (55, 55, "single")
    assert row["version"] == "rc2" and row["tier"] is None
    assert row["tier_provisional"] == "C" and row["provisional_scaling_only"] is False
    _assert_gate_closed(board)
    # the older land is no real provisional row; it only counts as a land
    assert board["provisional_row_count"] == 1 and board["provisional_land_count"] >= 1
    at4 = _rows(_board(data, players=4))[ZOETIC_CAVERN_OID]
    assert at4["h"] == 55 and at4["tier_provisional"] == "C"


def test_land_tier_needs_an_open_lane(tmp_path: Path) -> None:
    # No provisional file at all: lands keep "H n" without a star and without a marker.
    data = _seed_synthetic_studio(tmp_path)
    board = _board(data)
    row = _rows(board)[ZOETIC_CAVERN_OID]
    assert board["provisional_sf_tiers_enabled"] is False
    assert row["provisional"] is False and row["provisional_land"] is False
    assert row["tier_provisional"] is None and row["h"] == 55
    assert board["provisional_land_count"] == 0


def test_older_land_hold_gets_no_tier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _older_land_data(tmp_path)
    original = finder_pool_filter._load_working_scores

    def patched(*args: object, **kwargs: object) -> dict[str, dict[str, object]]:
        scores = original(*args, **kwargs)  # type: ignore[arg-type]
        scores[ZOETIC_CAVERN_OID] = {
            **scores[ZOETIC_CAVERN_OID],
            "status": "hold",
            "h_base": None,
            "h": None,
        }
        return scores

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", patched)
    row = _rows(_board(data))[ZOETIC_CAVERN_OID]
    assert row["status"] == "hold" and row["tier_provisional"] is None
    assert row["provisional"] is False and row["provisional_land"] is False


def test_nonland_rows_never_carry_the_land_marker(tmp_path: Path) -> None:
    data = _land_data(tmp_path, 70)
    _provision_lands(data, [_lrow(OID_A, "Synthetic Land", 70)], nonland=True)
    board = _board(data)
    spell = _rows(board)[OID_SPELL_200]
    assert spell["provisional"] is True and spell["provisional_land"] is False
    assert spell["tier_provisional"] == "C"
    assert all(r["provisional_land"] is False for r in board["rows"] if r["land"] is not True)  # type: ignore[attr-defined]


def test_land_flag_must_agree_with_the_store_type(tmp_path: Path) -> None:
    # A land row for a non-land card, or a non-land row for a land, never opens the lane.
    data = _seed_synthetic_studio(tmp_path)
    _add_store_land(data, OID_A, "Synthetic Land")
    provisional_ratings.write_provisional_ratings(
        data,
        {"chulane": [_prow(OID_A, "Synthetic Land", 70), _lrow(OID_SPELL_200, "Spell", 80)]},
        repo_root=data / "no-repo",
        allow_lands=True,
    )
    board = _board(data)
    rows = _rows(board)
    assert board["provisional_sf_tiers_enabled"] is False
    for oid in (OID_A, OID_SPELL_200):
        assert rows[oid]["provisional"] is False and rows[oid]["tier_provisional"] is None


def test_lane_stays_open_on_a_land_row_alone_and_closes_without_any_real_row(
    tmp_path: Path,
) -> None:
    data = _land_data(tmp_path / "open", 40)
    assert _board(data)["provisional_sf_tiers_enabled"] is True
    (tmp_path / "closed").mkdir()
    board = _board(_seed_synthetic_studio(tmp_path / "closed"))
    assert board["provisional_sf_tiers_enabled"] is False
    assert all(r["tier_provisional"] is None for r in board["rows"])  # type: ignore[attr-defined]


def test_correction_on_a_land_row_works_when_h_old_matches(tmp_path: Path) -> None:
    data = _land_data(tmp_path / "ok", 70)
    _correct(data, [_crow(OID_A, 70, 40)])
    board = _board(data)
    land = _rows(board)[OID_A]
    assert land["h"] == 40 and land["provisional_corrected"] is True
    assert land["h_provisional_original"] == 70 and land["tier_provisional"] == "D"
    assert land["provisional_land"] is True and land["tier"] is None
    assert board["provisional_corrected_count"] == 1
    assert board["provisional_correction_stale_count"] == 0
    stale = _land_data(tmp_path / "stale", 70)
    _correct(stale, [_crow(OID_A, 55, 40)])
    assert _rows(_board(stale))[OID_A]["h"] == 70


# ---------------------------------------------------------------- deck builder (attach)


def test_attach_marks_lands_and_carries_the_provisional_tier(tmp_path: Path) -> None:
    data = _land_data(tmp_path / "a", 90)
    for players in (4, 6, 8):
        card = _attach(data, OID_A, players)
        assert card["rating_provisional"] is True and card["rating_provisional_land"] is True
        assert card["rating_h"] == 90 and card["rating_tier_provisional"] == "S"
        assert card["rating_tier"] is None
    (tmp_path / "x").mkdir()
    plain = _attach(_seed_synthetic_studio(tmp_path / "x"), ZOETIC_CAVERN_OID)
    assert plain["rating_provisional_land"] is False and plain["rating_tier_provisional"] is None
    assert plain["rating_provisional"] is False  # no lane, no star


def test_attach_older_land_h_needs_the_open_lane(tmp_path: Path) -> None:
    card = _attach(_older_land_data(tmp_path), ZOETIC_CAVERN_OID, 4)
    assert card["rating_h"] == 55 and card["rating_provisional_land"] is True
    assert card["rating_tier_provisional"] == "C" and card["rating_tier"] is None


# ------------------------------------------------------------- the tier function itself


def test_tier_function_is_closed_without_lane_flag_or_h_and_for_hold() -> None:
    tier = finder_pool_filter._row_tier_provisional
    assert tier(True, True, True, "single", 70, None) == "B"  # a land needs no delta
    assert tier(True, True, False, "single", 70, None) is None  # a nonland does
    assert tier(False, True, True, "single", 70, None) is None  # lane closed
    assert tier(True, False, True, "single", 70, None) is None  # not a provisional row
    assert tier(True, True, True, "hold", 70, None) is None  # a HOLD never gets a tier
    assert tier(True, True, True, "single", None, None) is None  # no valid H


def test_older_land_with_a_hold_status_never_joins_the_lane_even_with_an_h() -> None:
    older = finder_pool_filter._land_from_older_h
    row = {"status": "single", "h_base": 55, "h": 55}
    assert older(True, True, row, False, False) is True
    assert older(False, True, row, False, False) is False  # lane closed
    assert older(True, False, row, False, False) is False  # not a land
    assert older(True, True, {**row, "status": "hold"}, False, False) is False
    assert older(True, True, {**row, "status": "unrated"}, False, False) is False
    assert older(True, True, {**row, "h_base": 52, "h": 52}, False, False) is False
    assert older(True, True, row, True, False) is False  # carpet hold
    assert older(True, True, row, False, True) is False  # qualified rows are not ours
    assert older(True, True, {**row, "provisional": True}, False, False) is False
