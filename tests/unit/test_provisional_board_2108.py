"""Finder board and deck-builder overlay for PROVISIONAL working ratings (#2108).

The provisional lane never touches the qualified gate: ``tier`` stays ``None`` for provisional
rows, ``live_sf_tiers_enabled`` and ``evidence_only`` keep the values the receipt path gives.
All fixtures are synthetic; no receipt, custody or isolation flag is ever created here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import (
    answer_models,
    finder_pool_filter,
    provisional_ratings,
    rating_release_gate,
    web,
)
from tests.unit.test_finder_pool_filter_2108 import (
    CARPET_OID,
    DYRAD_ARBOR_OID,
    OID_CREATURE_500,
    OID_OWNED_EXPENSIVE,
    OID_SPELL_200,
    OID_UNKNOWN_PRICE,
    SOL_RING_OID,
    _install_synthetic_l3,
    _seed_synthetic_studio,
)

BAND_OF_H = {
    **{h: "S" for h in (90, 95, 100)},
    **{h: "A" for h in (75, 80, 85)},
    **{h: "B" for h in (60, 65, 70)},
    **{h: "C" for h in (45, 50, 55)},
    **{h: "D" for h in (25, 30, 35, 40)},
    **{h: "F" for h in (0, 5, 10, 15, 20)},
}
SCALING = {
    "anchor_players": 6,
    "direction": "positive",
    "mechanism": "direct",
    "deltas": {"4": -10, "5": -5, "6": 0, "7": 5, "8": 10},
    "note": "Synthetic delta.",
    "confidence": "working_single",
}


def _prow(oid: str, name: str, h: int | None, **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "oracle_id": oid,
        "name": name,
        "h_base": h,
        "status": "ok" if h is not None else "hold",
        "player_scaling": None,
        "role": "synthetic role",
        "reason": "Synthetic reason.",
        "limit": None,
        "basis": "synthetic",
        "land": False,
    }
    row.update(over)
    return row


def _provision(data: Path, deck: str, rows: list[dict[str, object]]) -> None:
    provisional_ratings.write_provisional_ratings(data, {deck: rows}, repo_root=data / "no-repo")


def _provision_raw(data: Path, deck: str, rows: list[dict[str, object]]) -> None:
    """Write files the writer would refuse (land rows) with an honest manifest."""
    folder = data / provisional_ratings.FOLDER_NAME
    folder.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(r) + "\n" for r in rows).encode("utf-8")
    (folder / f"{deck}.jsonl").write_bytes(payload)
    (folder / "manifest.json").write_text(
        json.dumps(
            {
                "schema": provisional_ratings.SCHEMA,
                "qualified": False,
                "provisional": True,
                "decks": {
                    deck: {"sha256": hashlib.sha256(payload).hexdigest(), "row_count": len(rows)}
                },
            }
        ),
        encoding="utf-8",
    )


def _rows(board: dict[str, object]) -> dict[str, dict[str, object]]:
    return {str(r["oracle_id"]): r for r in board["rows"]}  # type: ignore[attr-defined]


def _board(data: Path, deck: str = "chulane", players: int = 6) -> dict[str, object]:
    return finder_pool_filter.finder_pool_board(deck, players, data, include_hidden=True)


def _assert_gate_closed(board: dict[str, object]) -> None:
    gate = board["release_gate"]
    assert isinstance(gate, dict)
    assert gate["live_sf_tiers_enabled"] is False
    assert gate["nonland_sf_tiers_enabled"] is False
    assert gate["land_sf_tiers_enabled"] is False
    assert gate["evidence_only"] is True
    assert gate["release_status"] == "STOP"
    assert gate["receipt_sha256"] is None
    assert board["evidence_only"] is True
    assert all(r["tier"] is None for r in board["rows"])  # type: ignore[attr-defined]


def test_provisional_rows_get_provisional_tier_never_tier_and_gate_stays_closed(
    tmp_path: Path,
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(
        data,
        "chulane",
        [
            _prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 80, player_scaling=SCALING),
            _prow(OID_SPELL_200, "Spell At 200", 45),
        ],
    )
    board = _board(data)
    _assert_gate_closed(board)
    assert board["provisional_sf_tiers_enabled"] is True
    assert board["provisional_row_count"] == 2
    assert board["context_status"] == "provisional_working_sf"
    rows = _rows(board)
    relic = rows[OID_OWNED_EXPENSIVE]
    assert relic["provisional"] is True
    assert relic["tier_provisional"] == "A"
    assert relic["tier"] is None
    assert relic["h_base"] == 80 and relic["h"] == 80
    assert relic["scaling_status"] == "working_single"
    assert relic["version"] == "provisional"
    assert rows[OID_SPELL_200]["tier_provisional"] == "C"
    assert rows[OID_SPELL_200]["tier"] is None


def test_without_provisional_files_board_has_inert_provisional_keys(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    board = _board(data)
    _assert_gate_closed(board)
    assert board["provisional_sf_tiers_enabled"] is False
    assert board["provisional_row_count"] == 0
    assert board["context_status"] == "working_evidence_6p_anchor_4_8p_scaling"
    rows = list(_rows(board).values())
    assert rows
    assert all(r["provisional"] is False and r["tier_provisional"] is None for r in rows)


@pytest.mark.parametrize("h", sorted(BAND_OF_H))
def test_tier_provisional_follows_the_h_band_exactly(tmp_path: Path, h: int) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(data, "chulane", [_prow(OID_SPELL_200, "Spell At 200", h)])
    row = _rows(_board(data))[OID_SPELL_200]
    assert row["tier_provisional"] == BAND_OF_H[h]
    assert row["tier_provisional"] == rating_release_gate.h_to_sf_tier(h)
    assert row["tier"] is None


def test_tier_provisional_uses_effective_h_per_seat_and_none_without_delta(
    tmp_path: Path,
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(
        data,
        "chulane",
        [
            _prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 85, player_scaling=SCALING),
            _prow(OID_SPELL_200, "Spell At 200", 85),
        ],
    )
    expected = {4: (75, "A"), 5: (80, "A"), 6: (85, "A"), 7: (90, "S"), 8: (95, "S")}
    assert len(expected) == 5
    for players, (h, tier) in expected.items():
        rows = _rows(_board(data, players=players))
        scaled = rows[OID_OWNED_EXPENSIVE]
        assert (scaled["h"], scaled["tier_provisional"]) == (h, tier)
        assert scaled["tier"] is None
        unscaled = rows[OID_SPELL_200]
        assert unscaled["h"] == 85
        if players == 6:
            assert unscaled["scaling_delta"] == 0 and unscaled["tier_provisional"] == "A"
        else:
            # No scaling record off-anchor: the delta is unknown, so no tier is claimed.
            assert unscaled["scaling_delta"] is None and unscaled["tier_provisional"] is None


def test_provisional_never_overwrites_an_existing_working_score(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    before = _rows(_board(data))[SOL_RING_OID]
    assert before["h_base"] == 95 and before["provisional"] is False
    _provision(
        data,
        "chulane",
        [_prow(SOL_RING_OID, "Sol Ring", 10), _prow(OID_SPELL_200, "Spell At 200", 50)],
    )
    after = _rows(_board(data))
    assert after[SOL_RING_OID]["h_base"] == 95
    assert after[SOL_RING_OID]["version"] == before["version"]
    assert after[SOL_RING_OID]["provisional"] is False
    assert after[SOL_RING_OID]["tier_provisional"] is None
    assert after[OID_SPELL_200]["provisional"] is True


def test_land_rows_are_ignored_by_flag_and_by_store_type(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    # TAM: Dryad Arbor is an unrated land in the store; the provisional row claims land=False.
    _provision_raw(
        data,
        "tam",
        [
            _prow(OID_SPELL_200, "Spell At 200", 80, land=True),
            _prow(DYRAD_ARBOR_OID, "Dryad Arbor", 80),
        ],
    )
    board = _board(data, "tam")
    rows = _rows(board)
    for oid in (OID_SPELL_200, DYRAD_ARBOR_OID):
        assert rows[oid]["provisional"] is False
        assert rows[oid]["h_base"] is None
        assert rows[oid]["tier_provisional"] is None
        assert rows[oid]["tier"] is None
    assert rows[DYRAD_ARBOR_OID]["land"] is True
    assert board["provisional_sf_tiers_enabled"] is False
    assert board["provisional_row_count"] == 0


def test_carpet_of_flowers_stays_hold_even_with_a_provisional_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    original = finder_pool_filter._load_working_scores

    def without_carpet(*args: object, **kwargs: object) -> dict[str, dict[str, object]]:
        rows = original(*args, **kwargs)  # type: ignore[arg-type]
        rows.pop(CARPET_OID, None)
        return rows

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", without_carpet)
    _provision(
        data,
        "chulane",
        [_prow(CARPET_OID, "Carpet of Flowers", 80), _prow(OID_SPELL_200, "Spell At 200", 50)],
    )
    carpet = _rows(_board(data))[CARPET_OID]
    assert carpet["status"] == "hold"
    assert carpet["h_base"] is None and carpet["h"] is None
    assert carpet["provisional"] is False
    assert carpet["tier_provisional"] is None and carpet["tier"] is None
    assert carpet["reason"] == "" or "Synthetic" not in str(carpet["reason"])
    pool = {"cards": [{"oracle_id": CARPET_OID, "name": "Carpet of Flowers"}], "unowned": []}
    attached = finder_pool_filter.attach_pool_ratings(
        pool, ["Chulane, Teller of Tales"], folder=data
    )
    card = attached["cards"][0]  # type: ignore[index]
    assert card["rating_status"] == "hold" and card["rating_h_base"] is None
    assert card["rating_provisional"] is False


def test_provisional_hold_row_is_marked_but_has_no_score_or_tier(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(data, "chulane", [_prow(OID_SPELL_200, "Spell At 200", None)])
    row = _rows(_board(data))[OID_SPELL_200]
    assert row["status"] == "hold"
    assert row["h_base"] is None and row["h"] is None
    assert row["tier_provisional"] is None and row["tier"] is None


def test_other_deck_provisional_rows_never_cross_commanders(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(data, "tam", [_prow(OID_SPELL_200, "Spell At 200", 90)])
    chulane = _rows(_board(data, "chulane"))[OID_SPELL_200]
    assert chulane["provisional"] is False and chulane["h_base"] is None
    tam = _rows(_board(data, "tam"))[OID_SPELL_200]
    assert tam["provisional"] is True and tam["tier_provisional"] == "S"


def test_broken_provisional_store_changes_nothing(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    baseline = _board(data)
    _provision(data, "chulane", [_prow(OID_SPELL_200, "Spell At 200", 50)])
    path = data / provisional_ratings.FOLDER_NAME / "chulane.jsonl"
    path.write_bytes(path.read_bytes() + b" \n")
    assert _board(data) == baseline


def test_qualified_receipt_scenario_is_unchanged_by_provisional_files(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    baseline = {p: _board(data, players=p) for p in (4, 6, 8)}
    qualified_tiers = _rows(baseline[6])
    assert qualified_tiers[OID_OWNED_EXPENSIVE]["tier"] == "A"
    assert baseline[6]["context_status"] == "qualified_nonland_l3_land_hold"

    # Provisional rows try to displace qualified rows (relic, hold row) and add a new card.
    _provision(
        data,
        "chulane",
        [
            _prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 10),
            _prow(OID_CREATURE_500, "Creature At 500", 95),
            _prow(OID_UNKNOWN_PRICE, "Unpriced TRC Card", 95),
        ],
    )
    for players, expected in baseline.items():
        assert _board(data, players=players) == expected
    board = _board(data)
    assert board["provisional_sf_tiers_enabled"] is False
    assert board["provisional_row_count"] == 0
    assert board["release_gate"]["live_sf_tiers_enabled"] is True  # type: ignore[index]
    assert _rows(board)[OID_UNKNOWN_PRICE]["provisional"] is False
    assert _rows(board)[OID_OWNED_EXPENSIVE]["tier"] == "A"
    pool = {"cards": [{"oracle_id": OID_UNKNOWN_PRICE, "name": "x"}], "unowned": []}
    attached = finder_pool_filter.attach_pool_ratings(
        pool, ["Chulane, Teller of Tales"], folder=data
    )
    assert attached["cards"][0]["rating_provisional"] is False  # type: ignore[index]


def test_failed_qualified_dataset_integrity_does_not_unlock_the_provisional_lane(
    tmp_path: Path,
) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    _provision(data, "chulane", [_prow(OID_UNKNOWN_PRICE, "Unpriced TRC Card", 95)])
    (data / "qualified_ratings" / "chulane.jsonl").unlink()
    board = _board(data)
    assert "qualified_dataset_integrity" in board["release_gate"]["blocking_gates"]  # type: ignore[index]
    assert board["provisional_sf_tiers_enabled"] is False
    assert _rows(board)[OID_UNKNOWN_PRICE]["provisional"] is False
    assert all(r["tier"] is None for r in board["rows"])  # type: ignore[attr-defined]


def test_attach_pool_ratings_carries_provisional_h_with_marker_and_no_tier(
    tmp_path: Path,
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(
        data,
        "chulane",
        [_prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 80, player_scaling=SCALING)],
    )
    pool = {
        "cards": [{"oracle_id": OID_OWNED_EXPENSIVE, "name": "Owned Expensive Relic"}],
        "unowned": [{"oracle_id": OID_SPELL_200, "name": "Spell At 200"}],
    }
    out = finder_pool_filter.attach_pool_ratings(
        pool, ["Chulane, Teller of Tales"], players=8, folder=data
    )
    card = out["cards"][0]  # type: ignore[index]
    assert card["rating_h_base"] == 80 and card["rating_h"] == 90
    assert card["rating_provisional"] is True
    assert card["rating_tier"] is None
    other = out["unowned"][0]  # type: ignore[index]
    assert other["rating_provisional"] is False and other["rating_h_base"] is None
    assert out["rating_live_sf_enabled"] is False
    assert out["rating_release_status"] == "STOP"


def test_http_routes_expose_provisional_lane_and_validate_pool_answer(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _provision(data, "chulane", [_prow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic", 80)])
    with TestClient(web.create_app(data)) as client:
        board = client.get("/api/finder-pool/chulane?players=6").json()
        assert board["provisional_sf_tiers_enabled"] is True
        assert board["release_gate"]["live_sf_tiers_enabled"] is False
        row = _rows(board)[OID_OWNED_EXPENSIVE]
        assert row["tier_provisional"] == "A" and row["tier"] is None
        gate = client.get("/api/rating-release-gate/chulane?players=6").json()
        assert gate["live_sf_tiers_enabled"] is False and gate["evidence_only"] is True
        pool = client.get(
            "/api/pool?commander=Chulane%2C+Teller+of+Tales&include_unowned=true"
            "&relevant_pool=true&players=6"
        ).json()
        answer_models.PoolAnswer.model_validate(pool)
        assert pool["rating_live_sf_enabled"] is False
        cards = [c for c in pool["cards"] if c["oracle_id"] == OID_OWNED_EXPENSIVE]
        assert cards and cards[0]["rating_provisional"] is True
        assert all(c["rating_tier"] is None for c in pool["cards"])
