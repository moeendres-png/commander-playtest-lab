"""Provisional scaling supplement applied to older lands (#2108, #2462).

Owner decision 2026-12-21: lands are rated provisionally with a star tier, and the older lands
with a working H need a provisional 4-8P scaling from the supplement. The supplement applies to a
land row under the same preconditions as to a non-land row; H, status, version, source stay, the
qualified tier stays ``None`` and the gate stays closed. All data is synthetic.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.studio import finder_pool_filter
from tests.unit.test_finder_pool_filter_2108 import (
    OID_SPELL_200,
    SOL_RING_OID,
    _seed_synthetic_studio,
)
from tests.unit.test_provisional_board_2108 import _assert_gate_closed, _board, _rows
from tests.unit.test_provisional_lands_2462 import _attach, _older_land_data
from tests.unit.test_provisional_scaling_2108 import (
    ZEPHYR_BOOTS_OID,
    ZOETIC_CAVERN_OID,
    _add_store_land,
    _patch_scores,
    _scale,
    _srow,
)

CHULANE = "Chulane, Teller of Tales"
# SCALING of the board tests: deltas 4P -10, 6P 0, 8P +10; the sealed land Zoetic Cavern has H 55.
# Synthetic store: every land with an older working H joins the open lane (Zoetic Cavern included).
_EXPECTED_LAND_COUNT = 425
_EXPECT = {4: (45, "C"), 6: (55, "C"), 8: (65, "B")}


def _scaled_land_data(tmp_path: Path) -> Path:
    data = _older_land_data(tmp_path)
    _scale(data, "chulane", [_srow(ZOETIC_CAVERN_OID, "Zoetic Cavern")])
    return data


@pytest.mark.parametrize("players", [4, 6, 8])
def test_supplement_scales_an_older_land_and_keeps_its_row_otherwise(
    tmp_path: Path, players: int
) -> None:
    board = _board(_scaled_land_data(tmp_path), players=players)
    row = _rows(board)[ZOETIC_CAVERN_OID]
    eff_h, tier = _EXPECT[players]
    assert row["land"] is True and row["provisional"] is True
    assert row["provisional_scaling_only"] is True and row["provisional_land"] is True
    assert (row["h_base"], row["h"], row["status"]) == (55, eff_h, "single")
    assert row["version"] == "rc2" and row["tier"] is None
    assert row["tier_provisional"] == tier
    assert row["scaling_status"] == "working_single"
    assert row["scaling_delta"] == eff_h - 55
    _assert_gate_closed(board)


def test_older_land_scaling_only_is_counted_as_scaling_only_never_as_a_real_provisional_row(
    tmp_path: Path,
) -> None:
    board = _board(_scaled_land_data(tmp_path))
    # Only the non-land provisional row is a real provisional row; the land is scaling-only.
    assert board["provisional_row_count"] == 1
    assert board["provisional_scaling_only_count"] == 1
    assert board["provisional_land_count"] == _EXPECTED_LAND_COUNT
    assert _rows(board)[OID_SPELL_200]["provisional_land"] is False


def test_land_scaling_alone_never_opens_the_lane(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _scale(data, "chulane", [_srow(ZOETIC_CAVERN_OID, "Zoetic Cavern")])
    for players in (4, 8):
        board = _board(data, players=players)
        row = _rows(board)[ZOETIC_CAVERN_OID]
        assert board["provisional_sf_tiers_enabled"] is False
        assert board["provisional_scaling_only_count"] == 0
        assert row["provisional"] is False and row["provisional_scaling_only"] is False
        assert row["provisional_land"] is False and row["tier_provisional"] is None
        assert row["player_scaling"] is None and (row["h_base"], row["h"]) == (55, 55)
        assert row["scaling_status"] == "unassessed" and row["tier"] is None
    card = _attach(data, ZOETIC_CAVERN_OID, 8)
    assert card["rating_provisional"] is False and card["rating_provisional_scaling_only"] is False
    assert card["rating_h"] == 55 and card["rating_scaling_status"] == "unassessed"


def test_nonland_scaling_only_row_still_opens_the_lane(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _scale(data, "chulane", [_srow(ZEPHYR_BOOTS_OID, "Zephyr Boots")])
    board = _board(data, players=8)
    assert board["provisional_sf_tiers_enabled"] is True
    assert board["provisional_row_count"] == 1
    assert _rows(board)[ZEPHYR_BOOTS_OID]["provisional_scaling_only"] is True


def test_hold_land_gets_no_scaling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _scaled_land_data(tmp_path)
    # A HOLD that still carries an H: the status alone must keep the supplement away.
    _patch_scores(monkeypatch, {ZOETIC_CAVERN_OID: {"status": "hold", "h_base": 55, "h": 55}})
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert scores[ZOETIC_CAVERN_OID]["status"] == "hold"
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert scores[ZOETIC_CAVERN_OID]["player_scaling"] is None
    row = _rows(_board(data, players=8))[ZOETIC_CAVERN_OID]
    assert row["status"] == "hold" and row["tier_provisional"] is None
    assert row["provisional"] is False and row["provisional_scaling_only"] is False
    assert row["player_scaling"] is None


def test_land_with_scaling_of_its_own_or_without_h_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _scaled_land_data(tmp_path)
    own = {"anchor_players": 6, "direction": "neutral", "mechanism": "none", "deltas": {}}
    _patch_scores(monkeypatch, {ZOETIC_CAVERN_OID: {"player_scaling": own}})
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert scores[ZOETIC_CAVERN_OID].get("provisional_scaling_only") is None
    monkeypatch.undo()
    _patch_scores(monkeypatch, {ZOETIC_CAVERN_OID: {"h_base": None, "h": None}})
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0


def test_supplement_applies_to_a_land_score_at_loader_level(tmp_path: Path) -> None:
    data = _scaled_land_data(tmp_path)
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert scores[ZOETIC_CAVERN_OID]["land"] is True
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 1
    applied = scores[ZOETIC_CAVERN_OID]
    assert applied["provisional_scaling_only"] is True and applied["provisional"] is True
    assert (applied["h_base"], applied["status"], applied["version"]) == (55, "single", "rc2")
    assert applied["tier"] is None


def test_land_flag_true_on_a_nonland_card_withdraws_the_supplement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The working row says land, the card's resolved type says it is not: fail closed.
    data = _seed_synthetic_studio(tmp_path)
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {"land": True}})
    _scale(data, "chulane", [_srow(ZEPHYR_BOOTS_OID, "Zephyr Boots")])
    pool = {"cards": [{"oracle_id": ZEPHYR_BOOTS_OID, "name": "Zephyr Boots", "group": "Artifact"}]}
    card = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], players=8, folder=data)["cards"][
        0
    ]  # type: ignore[index]
    assert card["rating_h"] == 30 and card["rating_provisional_scaling_only"] is False
    assert card["rating_provisional"] is False and card["rating_provisional_land"] is False


def test_land_flag_false_on_a_land_card_withdraws_the_supplement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The working row says nonland, the store type line says Land: fail closed, both paths. The
    # lane is open, so the land stays what an older land without any supplement is (the baseline).
    base = _older_land_data(tmp_path / "base")
    _add_store_land(base, ZOETIC_CAVERN_OID, "Zoetic Cavern")
    data = _older_land_data(tmp_path / "scaled")
    _add_store_land(data, ZOETIC_CAVERN_OID, "Zoetic Cavern")
    _scale(data, "chulane", [_srow(ZOETIC_CAVERN_OID, "Zoetic Cavern")])
    _patch_scores(monkeypatch, {ZOETIC_CAVERN_OID: {"land": False}})
    for players in (4, 8):
        row = _rows(_board(data, players=players))[ZOETIC_CAVERN_OID]
        base_row = _rows(_board(base, players=players))[ZOETIC_CAVERN_OID]
        assert row["land"] is True and row["provisional_scaling_only"] is False
        assert row["player_scaling"] is None and (row["h_base"], row["h"]) == (55, 55)
        assert row["status"] == "single" and row["tier"] is None
        assert row["scaling_status"] == "unassessed" and row["scaling_delta"] is None
        assert row["tier_provisional"] == base_row["tier_provisional"] == "C"
        assert row["provisional"] is base_row["provisional"]
        assert row["provisional_land"] is base_row["provisional_land"]
        card = _attach(data, ZOETIC_CAVERN_OID, players)
        assert card["rating_provisional_scaling_only"] is False
        assert card["rating_h"] == 55 and card["rating_status"] == "single"
        assert card["rating_scaling_status"] == "unassessed" and card["rating_tier"] is None
        assert card["rating_tier_provisional"] == "C"


@pytest.mark.parametrize("h_value", [57, -5, 105])
def test_land_with_an_off_scale_h_gets_no_supplement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h_value: int
) -> None:
    data = _scaled_land_data(tmp_path)
    _patch_scores(monkeypatch, {ZOETIC_CAVERN_OID: {"h_base": h_value, "h": h_value}})
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert scores[ZOETIC_CAVERN_OID]["player_scaling"] is None
    assert scores[ZOETIC_CAVERN_OID].get("provisional_scaling_only") is None
    assert scores[ZOETIC_CAVERN_OID].get("provisional") is not True


@pytest.mark.parametrize("h_value", [37, -5, 105])
def test_nonland_with_an_off_scale_h_gets_no_supplement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h_value: int
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _scale(data, "chulane", [_srow(ZEPHYR_BOOTS_OID, "Zephyr Boots")])
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {"h_base": h_value, "h": h_value}})
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert scores[ZEPHYR_BOOTS_OID]["player_scaling"] is None
    assert scores[ZEPHYR_BOOTS_OID].get("provisional_scaling_only") is None
    assert scores[ZEPHYR_BOOTS_OID].get("provisional") is not True


@pytest.mark.parametrize("players", [4, 6, 8])
def test_attach_marks_a_scaled_land_as_land_and_scaling_only(tmp_path: Path, players: int) -> None:
    data = _scaled_land_data(tmp_path)
    card = _attach(data, ZOETIC_CAVERN_OID, players)
    eff_h, tier = _EXPECT[players]
    assert card["rating_provisional"] is True and card["rating_provisional_land"] is True
    assert card["rating_provisional_scaling_only"] is True
    assert card["rating_h_base"] == 55 and card["rating_h"] == eff_h
    assert card["rating_tier_provisional"] == tier and card["rating_tier"] is None
    assert card["rating_scaling_delta"] == eff_h - 55


def test_sol_ring_style_nonland_scaling_unchanged_next_to_a_scaled_land(tmp_path: Path) -> None:
    data = _older_land_data(tmp_path)
    _scale(
        data,
        "chulane",
        [_srow(ZOETIC_CAVERN_OID, "Zoetic Cavern"), _srow(ZEPHYR_BOOTS_OID, "Zephyr Boots")],
    )
    board = _board(data, players=8)
    rows = _rows(board)
    assert rows[ZEPHYR_BOOTS_OID]["provisional_scaling_only"] is True
    assert rows[ZOETIC_CAVERN_OID]["provisional_scaling_only"] is True
    assert board["provisional_scaling_only_count"] == 2
    assert rows[SOL_RING_OID]["provisional_scaling_only"] is False
    _assert_gate_closed(board)
