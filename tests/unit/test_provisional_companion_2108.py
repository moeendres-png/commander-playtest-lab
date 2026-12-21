"""Provisional tier for working rows whose scaling is the rules-verified companion (#2108).

All data is synthetic. A nonland single/reviewed row with a valid H and no scaling of its own
falls back to the rules-verified companion scaling by card name. Such a row gets a provisional
tier from its effective H and a visible marker; H, status, version and source stay.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.studio import finder_pool_filter, player_scaling, rating_release_gate
from tests.unit.test_finder_pool_filter_2108 import (
    DYRAD_ARBOR_OID,
    OID_OWNED_EXPENSIVE,
    SOL_RING_OID,
    _install_synthetic_l3,
    _seed_synthetic_studio,
)
from tests.unit.test_provisional_board_2108 import (
    _assert_gate_closed,
    _board,
    _provision_raw,
    _prow,
    _rows,
)
from tests.unit.test_provisional_scaling_2108 import (
    ZEPHYR_BOOTS_OID,
    ZEPHYR_SENTINEL_OID,
    _patch_scores,
    _scale,
    _srow,
)

NAME = "Smothering Tithe"  # verified companion deltas: 4P -5, 6P 0, 8P +5
CHULANE = "Chulane, Teller of Tales"


def _companion_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **change: object) -> Path:
    """Studio with one companion-scaled working row (H 70) and a provisional lane via Sol Ring."""
    data = _seed_synthetic_studio(tmp_path)
    base: dict[str, object] = {"name": NAME, "h_base": 70, "h": 70, "status": "single"}
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {**base, **change}})
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    return data


def test_companion_row_gets_provisional_tier_from_effective_h_at_4_6_8_seats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert player_scaling.companion_scaling_for_name(NAME) is not None
    data = _companion_data(tmp_path, monkeypatch)
    expected = {4: (65, "B"), 6: (70, "B"), 8: (75, "A")}
    for players, (h, tier) in expected.items():
        board = _board(data, players=players)
        _assert_gate_closed(board)
        assert board["provisional_sf_tiers_enabled"] is True
        row = _rows(board)[ZEPHYR_BOOTS_OID]
        assert row["scaling_status"] == "verified_rules_companion"
        assert (row["h"], row["tier_provisional"]) == (h, tier)
        assert row["tier_provisional"] == rating_release_gate.h_to_sf_tier(row["h"])  # type: ignore[arg-type]
        assert row["provisional"] is True and row["provisional_companion_scaling"] is True
        assert row["provisional_scaling_only"] is False and row["tier"] is None
        assert row["h_base"] == 70 and row["status"] == "single"
        assert row["version"] == "rc2"


def test_companion_rows_are_excluded_from_provisional_row_count_and_counted_on_their_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {"name": NAME, "h_base": 70, "h": 70}})
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    board = _board(data)
    rows = board["rows"]  # type: ignore[assignment]
    marked = [r for r in rows if r["provisional_companion_scaling"]]  # type: ignore[attr-defined]
    assert ZEPHYR_BOOTS_OID in {r["oracle_id"] for r in marked}
    assert all(r["scaling_status"] == "verified_rules_companion" for r in marked)
    # The import/scaling-only count keeps its meaning; companion rows are counted on their own.
    assert board["provisional_row_count"] == 1  # the scaling-only Sol Ring
    assert board["provisional_companion_scaling_count"] == len(marked)
    # Older working lands join the open lane as lands (#2462), counted on their own as well.
    assert board["provisional_row_count"] + len(marked) == sum(
        1
        for r in rows
        if r["provisional"] and not r["provisional_land"]  # type: ignore[attr-defined]
    )
    assert board["provisional_land_count"] > 0
    assert board["provisional_scaling_only_count"] == 1
    # Without any provisional file the lane stays closed and no row is marked.
    plain = _seed_synthetic_studio(tmp_path / "plain")
    row = _rows(_board(plain))[ZEPHYR_BOOTS_OID]
    assert row["provisional_companion_scaling"] is False and row["tier_provisional"] is None


def test_rows_with_real_scaling_or_other_names_are_unaffected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _companion_data(tmp_path, monkeypatch)
    rows = _rows(_board(data))
    sol = rows[SOL_RING_OID]  # supplement scaling, not companion
    assert sol["provisional_scaling_only"] is True and sol["provisional_companion_scaling"] is False
    other = rows[ZEPHYR_SENTINEL_OID]  # no scaling, no companion name
    assert other["provisional"] is False and other["provisional_companion_scaling"] is False
    assert other["tier_provisional"] is None and other["scaling_status"] == "unassessed"


def test_companion_row_with_own_scaling_is_not_marked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = {
        "anchor_players": 6,
        "direction": "neutral",
        "mechanism": "none",
        "deltas": {"4": 0, "5": 0, "6": 0, "7": 0, "8": 0},
        "note": "Synthetic own scaling.",
        "confidence": "working_single",
    }
    data = _companion_data(tmp_path, monkeypatch, player_scaling=own)
    row = _rows(_board(data))[ZEPHYR_BOOTS_OID]
    assert row["scaling_status"] == "working_single"
    assert row["provisional_companion_scaling"] is False and row["tier_provisional"] is None


def test_companion_land_gets_no_companion_marker_only_the_land_tier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Changed with #2462: a land with an older working H (70) now gets a provisional land tier
    # in the open lane. It never gets the companion marker, the companion scaling or a ``tier``.
    data = _companion_data(tmp_path, monkeypatch, land=True)
    row = _rows(_board(data))[ZEPHYR_BOOTS_OID]
    assert row["land"] is True and row["tier"] is None
    assert row["provisional_companion_scaling"] is False
    assert row["provisional_land"] is True and row["provisional"] is True
    assert row["tier_provisional"] == "B" and row["h"] == 70


def test_companion_hold_row_gets_no_tier_and_no_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _companion_data(tmp_path, monkeypatch, status="hold")
    row = _rows(_board(data))[ZEPHYR_BOOTS_OID]
    assert row["status"] == "hold"
    assert row["tier_provisional"] is None
    assert row["provisional_companion_scaling"] is False and row["provisional"] is False


def test_companion_row_without_valid_h_gets_no_tier_and_no_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _companion_data(tmp_path, monkeypatch, h_base=None, h=None)
    row = _rows(_board(data))[ZEPHYR_BOOTS_OID]
    assert row["h"] is None and row["tier_provisional"] is None
    assert row["provisional_companion_scaling"] is False and row["provisional"] is False


def test_live_gate_ignores_companion_marker_and_keeps_qualified_rows(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    baseline = {p: _board(data, players=p) for p in (4, 6, 8)}
    board = baseline[6]
    assert board["release_gate"]["live_sf_tiers_enabled"] is True  # type: ignore[index]
    assert board["provisional_sf_tiers_enabled"] is False
    assert _rows(board)[OID_OWNED_EXPENSIVE]["tier"] == "A"
    for players, expected in baseline.items():
        for r in expected["rows"]:  # type: ignore[attr-defined]
            assert r["provisional_companion_scaling"] is False
            assert r["tier_provisional"] is None and r["provisional"] is False
        assert _board(data, players=players) == expected


def test_live_gate_with_companion_name_row_has_no_provisional_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {"name": NAME, "h_base": 70, "h": 70}})
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    board = _board(data)
    assert board["release_gate"]["live_sf_tiers_enabled"] is True  # type: ignore[index]
    row = _rows(board)[ZEPHYR_BOOTS_OID]
    assert row["provisional_companion_scaling"] is False and row["provisional"] is False
    assert row["tier_provisional"] is None


def test_attach_pool_ratings_carries_companion_marker_and_keeps_base_h(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _companion_data(tmp_path, monkeypatch)
    pool = {
        "cards": [
            {"oracle_id": ZEPHYR_BOOTS_OID, "name": NAME},
            {"oracle_id": ZEPHYR_SENTINEL_OID, "name": "Zephyr Sentinel"},
        ],
        "unowned": [],
    }
    out = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], players=8, folder=data)
    comp, other = out["cards"]  # type: ignore[index]
    assert comp["rating_h_base"] == 70 and comp["rating_h"] == 75
    assert (
        comp["rating_tier"] is None and comp["rating_scaling_status"] == "verified_rules_companion"
    )
    assert comp["rating_provisional"] is True
    assert comp["rating_provisional_companion_scaling"] is True
    assert other["rating_provisional_companion_scaling"] is False
    assert other["rating_provisional"] is False
    assert out["rating_live_sf_enabled"] is False


def _add_tam_companion_row(monkeypatch: pytest.MonkeyPatch) -> None:
    """The synthetic TAM scores lack the Zephyr Boots row: add a working companion-named row."""
    original = finder_pool_filter._load_working_scores

    def patched(*args: object, **kwargs: object) -> dict[str, dict[str, object]]:
        scores = original(*args, **kwargs)  # type: ignore[arg-type]
        scores[ZEPHYR_BOOTS_OID] = {
            "oracle_id": ZEPHYR_BOOTS_OID,
            "name": NAME,
            "land": False,
            "role": "synthetic role",
            "reason": "Synthetic reason.",
            "limit": None,
            "h_base": 70,
            "h": 70,
            "player_scaling": None,
            "tier": None,
            "status": "single",
            "version": "rc2",
            "source": "comparison_rc2",
        }
        return scores

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", patched)


def _closed_lane_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """TAM studio: the only provisional row claims land=False but is land-typed in the store.

    The land guard drops it, so no real provisional row survives and the lane closes. A working
    H 70 Smothering Tithe row with companion scaling is present beside it.
    """
    data = _seed_synthetic_studio(tmp_path)
    _add_tam_companion_row(monkeypatch)
    _provision_raw(data, "tam", [_prow(DYRAD_ARBOR_OID, "Dryad Arbor", 80)])
    return data


def _attach(data: Path, players: int = 8) -> dict[str, dict[str, object]]:
    pool = {
        "cards": [
            {"oracle_id": ZEPHYR_BOOTS_OID, "name": NAME},
            {"oracle_id": DYRAD_ARBOR_OID, "name": "Dryad Arbor", "group": "Land"},
        ],
        "unowned": [],
    }
    out = finder_pool_filter.attach_pool_ratings(
        pool, ["Tam, the Possibility"], players=players, folder=data
    )
    return {str(c["oracle_id"]): c for c in out["cards"]}  # type: ignore[attr-defined,index]


def test_companion_rows_lose_marker_when_the_lane_has_no_provisional_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _closed_lane_data(tmp_path, monkeypatch)
    board = _board(data, "tam", players=8)
    _assert_gate_closed(board)
    assert _rows(board)[DYRAD_ARBOR_OID]["land"] is True  # the store type, not the claimed flag
    assert board["provisional_sf_tiers_enabled"] is False
    assert board["provisional_row_count"] == 0
    assert board["provisional_companion_scaling_count"] == 0
    row = _rows(board)[ZEPHYR_BOOTS_OID]
    assert row["scaling_status"] == "verified_rules_companion"
    assert row["provisional"] is False and row["provisional_companion_scaling"] is False
    assert row["tier_provisional"] is None and row["h"] == 75


def test_attach_closes_the_companion_lane_like_the_board(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _closed_lane_data(tmp_path, monkeypatch)
    cards = _attach(data)
    comp = cards[ZEPHYR_BOOTS_OID]
    assert comp["rating_scaling_status"] == "verified_rules_companion"
    assert comp["rating_provisional"] is False
    assert comp["rating_provisional_companion_scaling"] is False
    assert comp["rating_tier"] is None
    land = cards[DYRAD_ARBOR_OID]
    assert land["rating_provisional"] is False and land["rating_h_base"] is None


def test_attach_and_board_agree_on_the_companion_marker_when_the_lane_is_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _closed_lane_data(tmp_path, monkeypatch)
    _scale(data, "tam", [_srow(SOL_RING_OID, "Sol Ring")])  # a real provisional row opens the lane
    board_row = _rows(_board(data, "tam", players=8))[ZEPHYR_BOOTS_OID]
    comp = _attach(data)[ZEPHYR_BOOTS_OID]
    assert board_row["provisional_companion_scaling"] is True
    assert comp["rating_provisional_companion_scaling"] is True
    assert comp["rating_provisional"] is True and comp["rating_h"] == 75


def test_attach_ignores_companion_marker_when_the_gate_is_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {"name": NAME, "h_base": 70, "h": 70}})
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    pool = {"cards": [{"oracle_id": ZEPHYR_BOOTS_OID, "name": NAME}], "unowned": []}
    out = finder_pool_filter.attach_pool_ratings(pool, [CHULANE], players=8, folder=data)
    assert out["rating_live_sf_enabled"] is True
    card = out["cards"][0]  # type: ignore[index]
    assert card["rating_provisional"] is False
    assert card["rating_provisional_companion_scaling"] is False


def test_companion_predicate_needs_a_delta_and_an_h() -> None:
    """Direct predicate check: dropping the delta or H requirement must fail here."""
    args = (True, False, False, "single", "verified_rules_companion")
    pred = finder_pool_filter._is_companion_provisional
    assert pred(*args, 70, -5) is True
    assert pred(*args, 70, 0) is True  # a proved zero delta still counts
    assert pred(*args, 70, None) is False
    assert pred(*args, None, -5) is False
    assert pred(*args, None, None) is False
