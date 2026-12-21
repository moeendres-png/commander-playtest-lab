"""Provisional scaling supplement: store, loader, board and deck-builder overlay (#2108).

All data is synthetic. The supplement gives an older working judgment (a valid H, no scaling) a
provisional 4-8P scaling from a separate owner-local file. It never changes the H, status,
version or source of that row and never touches the qualified path.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path

import pytest

from commander_lab.studio import (
    finder_pool_filter,
    player_scaling,
    provisional_ratings,
    rating_release_gate,
)
from tests.unit.test_finder_pool_filter_2108 import (
    CARPET_OID,
    OID_OWNED_EXPENSIVE,
    OID_SPELL_200,
    SOL_RING_OID,
    _install_synthetic_l3,
    _seed_synthetic_studio,
)
from tests.unit.test_provisional_board_2108 import (
    SCALING,
    _assert_gate_closed,
    _board,
    _provision,
    _prow,
    _rows,
)

OID_A = "20000000-0000-4000-8000-000000000001"
OID_B = "20000000-0000-4000-8000-000000000002"
ZEPHYR_BOOTS_OID = "02f3b9c3-f611-4f05-ab3e-b296916efdad"  # sealed single, H 30, no scaling
ZEPHYR_SENTINEL_OID = "dcddd143-a7d9-4a38-a2da-dd6bd2e48205"  # sealed reviewed, H 70
ZOETIC_CAVERN_OID = "3763de30-28e1-4689-a71c-07d2fea3a466"  # sealed single land
REPO = Path("/nonexistent-repo-root")


def _srow(oid: str, name: str = "Synthetic Card", **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "oracle_id": oid,
        "name": name,
        "player_scaling": copy.deepcopy(SCALING),
        "basis": "synthetic scaling basis",
    }
    row.update(over)
    return row


def _scale(data: Path, deck: str, rows: list[dict[str, object]]) -> None:
    provisional_ratings.write_provisional_scaling(data, {deck: rows}, repo_root=data / "no-repo")


def _folder(data: Path) -> Path:
    return data / provisional_ratings.FOLDER_NAME


def _manifest(data: Path) -> dict[str, object]:
    return json.loads((_folder(data) / "manifest.json").read_text(encoding="utf-8"))


def _tamper(data: Path, deck: str, lines: list[str], *, repin: bool = True) -> None:
    payload = "".join(line + "\n" for line in lines).encode("utf-8")
    (_folder(data) / f"{deck}_scaling.jsonl").write_bytes(payload)
    if repin:
        manifest = _manifest(data)
        entry = manifest["decks"][deck]  # type: ignore[index]
        entry["scaling"] = {"sha256": hashlib.sha256(payload).hexdigest(), "row_count": len(lines)}
        (_folder(data) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


# --------------------------------------------------------------------------- store


def test_scaling_roundtrip_manifest_entry_and_loader(tmp_path: Path) -> None:
    data = tmp_path / "data"
    written = provisional_ratings.write_provisional_scaling(
        data, {"chulane": [_srow(OID_A), _srow(OID_B)]}, repo_root=tmp_path / "repo"
    )
    assert written == {"chulane": 2}
    manifest = _manifest(data)
    assert manifest["schema"] == provisional_ratings.SCHEMA
    assert manifest["qualified"] is False and manifest["provisional"] is True
    entry = manifest["decks"]["chulane"]["scaling"]  # type: ignore[index]
    payload = (_folder(data) / "chulane_scaling.jsonl").read_bytes()
    assert entry == {"sha256": hashlib.sha256(payload).hexdigest(), "row_count": 2}
    loaded = provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=tmp_path / "r")
    assert loaded is not None and sorted(loaded) == [OID_A, OID_B]
    assert loaded[OID_A]["player_scaling"]["deltas"]["8"] == 10  # type: ignore[index]
    assert loaded[OID_A]["basis"] == "synthetic scaling basis"
    assert "h_base" not in loaded[OID_A] and "tier" not in loaded[OID_A]
    assert (
        provisional_ratings.load_provisional_scaling(data, "tam", repo_root=tmp_path / "r") is None
    )


def test_scaling_writer_keeps_rows_file_and_other_deck_entries(tmp_path: Path) -> None:
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    provisional_ratings.write_provisional_ratings(
        data, {"chulane": [_prow(OID_A, "A", 80)], "tam": [_prow(OID_B, "B", 60)]}, repo_root=repo
    )
    rows_bytes = (_folder(data) / "chulane.jsonl").read_bytes()
    before = _manifest(data)["decks"]
    _scale(data, "chulane", [_srow(OID_A)])
    after = _manifest(data)["decks"]
    assert (_folder(data) / "chulane.jsonl").read_bytes() == rows_bytes
    assert after["tam"] == before["tam"]  # type: ignore[index]
    assert after["chulane"]["sha256"] == before["chulane"]["sha256"]  # type: ignore[index]
    assert after["chulane"]["row_count"] == 1 and "scaling" in after["chulane"]  # type: ignore[index]
    # Rewriting the rows later keeps the scaling pin; the rows loader still verifies.
    provisional_ratings.write_provisional_ratings(
        data, {"chulane": [_prow(OID_A, "A", 85)]}, repo_root=repo
    )
    assert "scaling" in _manifest(data)["decks"]["chulane"]  # type: ignore[index]
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=repo) is not None
    rows = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo)
    assert rows is not None and rows[OID_A]["h_base"] == 85


def test_scaling_loader_rejects_hash_mismatch_and_count_mismatch(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _scale(data, "chulane", [_srow(OID_A)])
    path = _folder(data) / "chulane_scaling.jsonl"
    original = path.read_bytes()
    path.write_bytes(original + b"\n ")
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=REPO) is None
    path.write_bytes(original)
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=REPO) is not None
    manifest = _manifest(data)
    manifest["decks"]["chulane"]["scaling"]["row_count"] = 5  # type: ignore[index]
    (_folder(data) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=REPO) is None


def test_scaling_loader_rejects_duplicate_oracle_id_never_partial(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _scale(data, "chulane", [_srow(OID_A)])
    line = json.dumps(_srow(OID_A))
    _tamper(data, "chulane", [line, line])
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=REPO) is None
    with pytest.raises(provisional_ratings.ProvisionalRatingsError, match="duplicate"):
        provisional_ratings.write_provisional_scaling(
            data, {"chulane": [_srow(OID_A), _srow(OID_A)]}, repo_root=tmp_path / "repo"
        )


@pytest.mark.parametrize("key", ["h_base", "h", "tier", "status", "land", "bracket", "price"])
def test_scaling_rows_with_score_or_forbidden_keys_are_refused(tmp_path: Path, key: str) -> None:
    data = tmp_path / "data"
    _scale(data, "chulane", [_srow(OID_A)])
    line = json.dumps({**_srow(OID_A), key: 80 if key != "tier" else "S"})
    _tamper(data, "chulane", [line])
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=REPO) is None
    with pytest.raises(provisional_ratings.ProvisionalRatingsError):
        provisional_ratings.write_provisional_scaling(
            data, {"chulane": [{**_srow(OID_B), key: 80}]}, repo_root=tmp_path / "repo"
        )


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "text",
        {**SCALING, "confidence": "qualified"},
        {**SCALING, "deltas": {"4": -10, "5": -5, "6": 5, "7": 5, "8": 10}},
        {**SCALING, "deltas": {"4": -20, "5": -5, "6": 0, "7": 5, "8": 10}},
        {**SCALING, "deltas": {"4": -3, "5": -5, "6": 0, "7": 5, "8": 10}},
        {**SCALING, "deltas": {"4": -10, "5": -5, "6": 0, "7": 5}},
        {**SCALING, "direction": "sideways"},
        {**SCALING, "direction": "neutral", "mechanism": "direct"},
    ],
)
def test_scaling_writer_and_loader_reject_bad_scaling(tmp_path: Path, bad: object) -> None:
    data = tmp_path / "data"
    with pytest.raises(provisional_ratings.ProvisionalRatingsError):
        provisional_ratings.write_provisional_scaling(
            data, {"chulane": [_srow(OID_A, player_scaling=bad)]}, repo_root=tmp_path / "repo"
        )
    assert not (_folder(data) / "chulane_scaling.jsonl").exists()
    _scale(data, "chulane", [_srow(OID_A)])
    _tamper(data, "chulane", [json.dumps(_srow(OID_A, player_scaling=bad))])
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=REPO) is None


def test_scaling_writer_refuses_empty_unknown_deck_and_repo_inside(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    with pytest.raises(provisional_ratings.ProvisionalRatingsError, match="repository"):
        provisional_ratings.write_provisional_scaling(
            repo / "data", {"chulane": [_srow(OID_A)]}, repo_root=repo
        )
    assert not (repo / "data").exists()
    with pytest.raises(provisional_ratings.ProvisionalRatingsError):
        provisional_ratings.write_provisional_scaling(
            tmp_path / "d", {"chulane": []}, repo_root=repo
        )
    with pytest.raises(ValueError):
        provisional_ratings.write_provisional_scaling(
            tmp_path / "d", {"nobody": [_srow(OID_A)]}, repo_root=repo
        )
    assert not (tmp_path / "d").exists()


def test_scaling_loader_rejects_repo_inside_and_symlinks(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _scale(data, "chulane", [_srow(OID_A)])
    inside = provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=tmp_path)
    assert inside is None
    other = tmp_path / "repo2"
    assert (
        provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=other) is not None
    )
    path = _folder(data) / "chulane_scaling.jsonl"
    real = tmp_path / "real.jsonl"
    path.rename(real)
    os.symlink(real, path)
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=other) is None


def test_scaling_loader_ignores_unpinned_file_and_old_manifest_stays_readable(
    tmp_path: Path,
) -> None:
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    provisional_ratings.write_provisional_ratings(
        data, {"chulane": [_prow(OID_A, "A", 80)]}, repo_root=repo
    )
    # A scaling file that the manifest does not pin is never read.
    (_folder(data) / "chulane_scaling.jsonl").write_text(
        json.dumps(_srow(OID_A)) + "\n", encoding="utf-8"
    )
    assert provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=repo) is None
    assert provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo) is not None


# --------------------------------------------------------------------------- board


def test_supplement_gives_scaling_without_touching_h_status_version_source(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    before = _rows(_board(data))
    _scale(
        data,
        "chulane",
        [_srow(SOL_RING_OID, "Sol Ring"), _srow(ZEPHYR_BOOTS_OID, "Zephyr Boots")],
    )
    board = _board(data)
    _assert_gate_closed(board)
    rows = _rows(board)
    for oid, h in ((SOL_RING_OID, 95), (ZEPHYR_BOOTS_OID, 30)):
        old, new = before[oid], rows[oid]
        assert new["h_base"] == old["h_base"] == h
        assert new["status"] == old["status"]
        assert new["version"] == old["version"] == "rc2"
        assert new["reason"] == old["reason"] and new["role"] == old["role"]
        assert new["scaling_status"] == "working_single"
        assert new["provisional"] is True and new["provisional_scaling_only"] is True
        assert new["tier"] is None and new["land"] is old["land"]
        assert new["h"] == h  # anchor seat
    assert board["provisional_scaling_only_count"] == 2
    assert board["provisional_row_count"] == 2
    assert board["provisional_sf_tiers_enabled"] is True
    assert board["context_status"] == "provisional_working_sf"
    # Untouched rows are inert.
    other = rows[ZEPHYR_SENTINEL_OID]
    assert other["provisional"] is False and other["provisional_scaling_only"] is False
    assert other["scaling_status"] == before[ZEPHYR_SENTINEL_OID]["scaling_status"]


def test_supplement_tier_provisional_follows_effective_h_at_4_and_8_seats(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    # Sealed Sol Ring H 95 (S): delta -10 at 4 seats -> 85 (A); +10 at 8 seats stays 100 (S).
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    seen = {}
    for players, (h, tier) in {
        4: (85, "A"),
        5: (90, "S"),
        6: (95, "S"),
        7: (100, "S"),
        8: (100, "S"),
    }.items():
        row = _rows(_board(data, players=players))[SOL_RING_OID]
        seen[players] = (row["h"], row["tier_provisional"])
        assert row["h_base"] == 95 and row["tier"] is None
        assert row["tier_provisional"] == rating_release_gate.h_to_sf_tier(row["h"])  # type: ignore[arg-type]
        assert (row["h"], row["tier_provisional"]) == (h, tier)
    assert len(seen) == 5
    # Boots H 30 with the same deltas: 4 seats 20 (F), 8 seats 40 (D); anchor 30 (D).
    _scale(data, "chulane", [_srow(ZEPHYR_BOOTS_OID, "Zephyr Boots")])
    rows4 = _rows(_board(data, players=4))[ZEPHYR_BOOTS_OID]
    rows8 = _rows(_board(data, players=8))[ZEPHYR_BOOTS_OID]
    assert (rows4["h"], rows4["tier_provisional"]) == (20, "F")
    assert (rows8["h"], rows8["tier_provisional"]) == (40, "D")


def test_supplement_never_applies_to_provisional_rows_lands_holds_or_existing_scaling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    own = copy.deepcopy(SCALING)
    own["deltas"] = {"4": -5, "5": -5, "6": 0, "7": 5, "8": 5}
    original = finder_pool_filter._load_working_scores

    def patched(*args: object, **kwargs: object) -> dict[str, dict[str, object]]:
        scores = original(*args, **kwargs)  # type: ignore[arg-type]
        scores[SOL_RING_OID] = {**scores[SOL_RING_OID], "player_scaling": own}
        scores[ZEPHYR_SENTINEL_OID] = {
            **scores[ZEPHYR_SENTINEL_OID],
            "h_base": None,
            "h": None,
            "status": "hold",
        }
        return scores

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", patched)
    _provision(data, "chulane", [_prow(OID_SPELL_200, "Spell At 200", 50)])
    _scale(
        data,
        "chulane",
        [
            _srow(OID_SPELL_200, "Spell At 200"),  # provisional row: untouched
            _srow(ZOETIC_CAVERN_OID, "Zoetic Cavern"),  # land
            _srow(ZEPHYR_SENTINEL_OID, "Zephyr Sentinel"),  # hold / h None
            _srow(CARPET_OID, "Carpet of Flowers"),
            _srow(SOL_RING_OID, "Sol Ring"),  # already has scaling
            _srow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic"),  # unrated, no h
        ],
    )
    board = _board(data, players=8)
    rows = _rows(board)
    assert rows[OID_SPELL_200]["provisional_scaling_only"] is False
    assert (
        rows[OID_SPELL_200]["scaling_status"] == "unassessed"
        or rows[OID_SPELL_200]["scaling_delta"] is None
    )
    assert rows[OID_SPELL_200]["h"] == 50 and rows[OID_SPELL_200]["tier_provisional"] is None
    for oid in (ZOETIC_CAVERN_OID, ZEPHYR_SENTINEL_OID, CARPET_OID, OID_OWNED_EXPENSIVE):
        if oid == ZOETIC_CAVERN_OID:
            # Changed with #2462: an older working land H joins the open lane as a land (own
            # marker and star tier) and takes the scaling supplement like any older judgment.
            assert rows[oid]["provisional_scaling_only"] is True
            assert rows[oid]["provisional"] is True and rows[oid]["provisional_land"] is True
            assert rows[oid]["tier_provisional"] == "B" and rows[oid]["tier"] is None
            continue
        assert rows[oid]["provisional_scaling_only"] is False
        assert rows[oid]["provisional"] is False and rows[oid]["tier_provisional"] is None
    zoetic = rows[ZOETIC_CAVERN_OID]  # the land keeps its older working H and status
    assert (zoetic["h_base"], zoetic["status"]) == (55, "single")
    assert zoetic["version"] == "rc2"
    # Changed with #2462 (land scaling): an older land H takes the supplement; H stays 55 at the
    # anchor and only the 4-8P delta moves it (8P delta +10 of the synthetic supplement).
    assert zoetic["player_scaling"] is not None and zoetic["h"] == 65
    assert rows[ZEPHYR_SENTINEL_OID]["status"] == "hold" and rows[ZEPHYR_SENTINEL_OID]["h"] is None
    assert rows[CARPET_OID]["status"] == "hold" and rows[CARPET_OID]["h"] is None
    assert rows[SOL_RING_OID]["provisional_scaling_only"] is False
    assert rows[SOL_RING_OID]["player_scaling"]["deltas"]["8"] == 5  # type: ignore[index]
    assert board["provisional_scaling_only_count"] == 1  # the land
    assert board["provisional_row_count"] == 1


def test_land_with_older_h_takes_scaling_supplement_and_keeps_its_h(
    tmp_path: Path,
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _scale(data, "chulane", [_srow(ZOETIC_CAVERN_OID, "Zoetic Cavern")])
    by_players = {p: _rows(_board(data, players=p))[ZOETIC_CAVERN_OID] for p in (4, 6, 8)}
    for players, row in by_players.items():
        assert row["land"] is True and row["tier"] is None
        assert (row["h_base"], row["status"], row["version"]) == (55, "single", "rc2")
        assert row["provisional"] is True and row["provisional_land"] is True
        assert row["provisional_scaling_only"] is True and row["player_scaling"] is not None
        assert row["scaling_status"] != "unassessed", players
    h4, h6, h8 = (by_players[p]["h"] for p in (4, 6, 8))
    assert (h6 == 55 and h4 != h6) or h8 != h6  # the supplement moves the land off its anchor
    assert by_players[6]["scaling_delta"] == 0
    assert all(r["tier_provisional"] is not None for r in by_players.values())
    board = _board(data)
    assert board["provisional_scaling_only_count"] == 1
    assert board["provisional_row_count"] == 0  # a land is counted as a land, not as a row
    _assert_gate_closed(board)


def test_supplement_covers_overlay_singles_and_reviewed_with_provisional_flag_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    original = finder_pool_filter._load_working_scores

    def patched(*args: object, **kwargs: object) -> dict[str, dict[str, object]]:
        scores = original(*args, **kwargs)  # type: ignore[arg-type]
        scores[OID_SPELL_200] = {
            "oracle_id": OID_SPELL_200, "name": "Spell At 200", "land": False, "role": "r",
            "reason": "", "limit": None, "h_base": 60, "h": 60, "player_scaling": None,
            "tier": None, "status": "single", "version": "local-overlay", "source": "local_overlay",
        }  # fmt: skip
        return scores

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", patched)
    _scale(data, "chulane", [_srow(OID_SPELL_200, "Spell At 200")])
    row = _rows(_board(data, players=8))[OID_SPELL_200]
    assert (row["h_base"], row["h"], row["status"], row["version"]) == (
        60,
        70,
        "single",
        "local-overlay",
    )
    assert row["provisional_scaling_only"] is True and row["tier_provisional"] == "B"
    assert row["tier"] is None


def test_broken_scaling_file_changes_nothing(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    baseline = _board(data)
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    assert _board(data) != baseline
    path = _folder(data) / "chulane_scaling.jsonl"
    path.write_bytes(path.read_bytes() + b" \n")
    assert _board(data) == baseline
    assert baseline["provisional_scaling_only_count"] == 0


def test_other_deck_scaling_never_crosses_commanders(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _scale(data, "tam", [_srow(SOL_RING_OID, "Sol Ring")])
    row = _rows(_board(data, "chulane"))[SOL_RING_OID]
    assert row["provisional_scaling_only"] is False and row["provisional"] is False


def test_qualified_receipt_scenario_unchanged_with_scaling_file_present(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_l3(tmp_path, data)
    baseline = {p: _board(data, players=p) for p in (4, 6, 8)}
    _scale(
        data,
        "chulane",
        [_srow(SOL_RING_OID, "Sol Ring"), _srow(OID_OWNED_EXPENSIVE, "Owned Expensive Relic")],
    )
    for players, expected in baseline.items():
        assert _board(data, players=players) == expected
    board = _board(data)
    assert board["provisional_sf_tiers_enabled"] is False
    assert board["provisional_scaling_only_count"] == 0
    assert board["release_gate"]["live_sf_tiers_enabled"] is True  # type: ignore[index]
    assert all(r["provisional_scaling_only"] is False for r in board["rows"])  # type: ignore[attr-defined]
    pool = {"cards": [{"oracle_id": SOL_RING_OID, "name": "Sol Ring"}], "unowned": []}
    card = finder_pool_filter.attach_pool_ratings(pool, ["Chulane, Teller of Tales"], folder=data)[
        "cards"
    ][0]  # type: ignore[index]
    assert card["rating_provisional_scaling_only"] is False and card["rating_provisional"] is False


def test_attach_pool_ratings_marks_scaling_only_and_keeps_base_h(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    plain = finder_pool_filter.attach_pool_ratings(
        {"cards": [{"oracle_id": SOL_RING_OID, "name": "Sol Ring"}], "unowned": []},
        ["Chulane, Teller of Tales"], players=8, folder=data,
    )["cards"][0]  # type: ignore[index]  # fmt: skip
    assert plain["rating_provisional_scaling_only"] is False and plain["rating_h"] == 95
    _scale(data, "chulane", [_srow(SOL_RING_OID, "Sol Ring")])
    pool = {
        "cards": [{"oracle_id": SOL_RING_OID, "name": "Sol Ring"}],
        "unowned": [{"oracle_id": OID_SPELL_200, "name": "Spell At 200"}],
    }
    out = finder_pool_filter.attach_pool_ratings(
        pool, ["Chulane, Teller of Tales"], players=4, folder=data
    )
    card = out["cards"][0]  # type: ignore[index]
    assert card["rating_h_base"] == 95 and card["rating_h"] == 85
    assert card["rating_status"] == "reviewed" and card["rating_tier"] is None
    assert card["rating_provisional"] is True and card["rating_provisional_scaling_only"] is True
    other = out["unowned"][0]  # type: ignore[index]
    assert other["rating_provisional_scaling_only"] is False
    assert out["rating_live_sf_enabled"] is False


# ------------------------------------------------------- supplement guards (land, hold, ...)


def _patch_scores(monkeypatch: pytest.MonkeyPatch, changes: dict[str, dict[str, object]]) -> None:
    original = finder_pool_filter._load_working_scores

    def patched(*args: object, **kwargs: object) -> dict[str, dict[str, object]]:
        scores = original(*args, **kwargs)  # type: ignore[arg-type]
        for oid, change in changes.items():
            scores[oid] = {**scores[oid], **change}
        return scores

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", patched)


def _add_store_land(data: Path, oid: str, name: str) -> None:
    """Put a card with the type line Land into the synthetic store."""
    from commander_lab.studio.store import StudioStore

    store = StudioStore.open(data)
    try:
        conn = store.connection
        src = conn.execute("SELECT source_id FROM scryfall_card LIMIT 1").fetchone()[0]
        conn.execute(
            "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, "
            "mana_cost, mana_value, type_line, oracle_text, color_identity, commander_legality, "
            "keywords, produced_mana, image_front, source_id) VALUES "
            "(?, ?, ?, ?, 'normal', '', 0.0, 'Land', 'Synthetic text.', '', 'legal', '[]', '', "
            "NULL, ?)",
            (oid, oid, name, name, src),
        )
        conn.execute(
            "INSERT INTO scryfall_card_paper(oracle_id, source_id, in_paper) VALUES (?, ?, 1)",
            (oid, src),
        )
        conn.commit()
    finally:
        store.close()


def test_land_flag_mismatch_keeps_older_h_and_drops_only_the_supplement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _add_store_land(data, ZOETIC_CAVERN_OID, "Zoetic Cavern")
    # The older working row says "not a land", the store type line says Land.
    _patch_scores(monkeypatch, {ZOETIC_CAVERN_OID: {"land": False}})
    _scale(data, "chulane", [_srow(ZOETIC_CAVERN_OID, "Zoetic Cavern")])
    for players in (4, 6, 8):
        row = _rows(_board(data, players=players))[ZOETIC_CAVERN_OID]
        assert row["land"] is True
        assert (row["h_base"], row["h"], row["status"]) == (55, 55, "single")
        assert row["version"] == "rc2" and row["scaling_status"] == "unassessed"
        assert row["provisional"] is False and row["provisional_scaling_only"] is False
        assert row["tier_provisional"] is None and row["tier"] is None
        assert row["player_scaling"] is None
    board = _board(data)
    assert board["provisional_scaling_only_count"] == 0
    assert board["provisional_row_count"] == 0
    assert board["provisional_sf_tiers_enabled"] is False
    pool = {"cards": [{"oracle_id": ZOETIC_CAVERN_OID, "name": "Zoetic Cavern", "group": "Land"}]}
    out = finder_pool_filter.attach_pool_ratings(
        pool, ["Chulane, Teller of Tales"], players=4, folder=data
    )
    card = out["cards"][0]  # type: ignore[index]
    assert (card["rating_h_base"], card["rating_h"], card["rating_status"]) == (55, 55, "single")
    assert card["rating_provisional"] is False
    assert card["rating_provisional_scaling_only"] is False
    assert card["rating_scaling_status"] == "unassessed" and card["rating_tier"] is None


def test_land_guard_still_drops_real_provisional_land_rows(tmp_path: Path) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _add_store_land(data, OID_A, "Synthetic Land")
    _provision(data, "chulane", [_prow(OID_A, "Synthetic Land", 70)])
    row = _rows(_board(data))[OID_A]
    assert row["land"] is True and row["status"] == "unrated" and row["h"] is None
    assert row["provisional"] is False and row["tier_provisional"] is None
    pool = {"cards": [{"oracle_id": OID_A, "name": "Synthetic Land", "group": "Land"}]}
    card = finder_pool_filter.attach_pool_ratings(
        pool, ["Chulane, Teller of Tales"], players=6, folder=data
    )["cards"][0]  # type: ignore[index]
    assert card["rating_status"] == "unrated" and card["rating_h"] is None
    assert card["rating_provisional"] is False


def test_supplement_skips_hold_row_even_with_an_h(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    _patch_scores(monkeypatch, {ZEPHYR_SENTINEL_OID: {"status": "hold", "h_base": 40, "h": 40}})
    _scale(data, "chulane", [_srow(ZEPHYR_SENTINEL_OID, "Zephyr Sentinel")])
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert scores[ZEPHYR_SENTINEL_OID]["status"] == "hold"
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert "provisional" not in scores[ZEPHYR_SENTINEL_OID]
    assert scores[ZEPHYR_SENTINEL_OID]["player_scaling"] is None
    row = _rows(_board(data, players=8))[ZEPHYR_SENTINEL_OID]
    assert row["status"] == "hold" and row["provisional"] is False
    assert row["provisional_scaling_only"] is False and row["tier_provisional"] is None


def test_supplement_skips_verified_companion_scaling_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    name = "Smothering Tithe"
    assert player_scaling.companion_scaling_for_name(name) is not None
    _patch_scores(monkeypatch, {ZEPHYR_BOOTS_OID: {"name": name}})
    _scale(data, "chulane", [_srow(ZEPHYR_BOOTS_OID, name)])
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert scores[ZEPHYR_BOOTS_OID]["h_base"] == 30 and scores[ZEPHYR_BOOTS_OID]["name"] == name
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert scores[ZEPHYR_BOOTS_OID]["player_scaling"] is None
    assert "provisional" not in scores[ZEPHYR_BOOTS_OID]
    assert _board(data)["provisional_scaling_only_count"] == 0


def test_supplement_skips_carpet_of_flowers_for_chulane_with_working_h(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    working = {"h_base": 50, "h": 50, "status": "single", "land": False, "player_scaling": None}
    _patch_scores(monkeypatch, {CARPET_OID: working})
    _scale(data, "chulane", [_srow(CARPET_OID, "Carpet of Flowers")])
    scores = finder_pool_filter._load_working_scores(
        "chulane", {}, finder_pool_filter.source.STUDIO
    )
    assert scores[CARPET_OID]["h_base"] == 50 and scores[CARPET_OID]["status"] == "single"
    assert finder_pool_filter._add_provisional_scaling(scores, data, "chulane") == 0
    assert "provisional" not in scores[CARPET_OID] and scores[CARPET_OID]["player_scaling"] is None
    row = _rows(_board(data, players=8))[CARPET_OID]
    assert row["status"] == "hold" and row["h"] is None and row["h_base"] is None
    assert row["provisional"] is False and row["provisional_scaling_only"] is False
    assert row["tier_provisional"] is None
    assert _board(data)["provisional_scaling_only_count"] == 0
