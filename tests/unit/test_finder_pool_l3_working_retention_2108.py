"""Regressions for scoped Studio qualification (Refs #2108)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from commander_lab.studio import finder_pool_filter, rating_release_gate
from tests.unit.test_rating_release_gate_2108 import _passing_receipt

_QUALIFIED = "bd48302e-4ab9-4572-8d28-7af9f4abfd01"
_WORKING = "bd48302e-4ab9-4572-8d28-7af9f4abfd02"
_LAND = "bd48302e-4ab9-4572-8d28-7af9f4abfd03"


def _row(name: str, h: int, *, land: bool = False) -> dict[str, object]:
    return {"name": name, "h_base": h, "status": "reviewed", "land": land, "version": "fixture"}


@pytest.mark.parametrize(("players", "h", "tier"), [(4, 80, "A"), (6, 85, "A"), (8, 90, "S")])
def test_l3_preserves_working_evidence_without_promoting_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, players: int, h: int, tier: str
) -> None:
    working = {
        _QUALIFIED: _row("Existing anchor", 75),
        _WORKING: _row("Working only", 80),
        _LAND: _row("Working land", 90, land=True),
    }
    qualified = _row("Qualified", 85)
    qualified["player_scaling"] = {
        "deltas": {"4": -5, "5": -5, "6": 0, "7": 5, "8": 5},
        "direction": "positive",
        "mechanism": "direct",
        "note": "Fixture, not live qualification",
        "confidence": "qualified",
    }
    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", lambda *_: dict(working))
    monkeypatch.setattr(
        rating_release_gate,
        "evaluate_release_gate",
        lambda *_, **__: {
            "release_status": "RELEASED_NONLAND_L3_LAND_HOLD",
            "live_sf_tiers_enabled": True,
            "nonland_sf_tiers_enabled": True,
            "land_sf_tiers_enabled": False,
        },
    )
    monkeypatch.setattr(
        rating_release_gate, "load_qualified_ratings", lambda *_, **__: {_QUALIFIED: qualified}
    )

    _seed_current_eligibility(tmp_path, working)
    board = finder_pool_filter.finder_pool_board("tam", players, tmp_path)
    rows = {r["oracle_id"]: r for r in board["rows"]}  # type: ignore[attr-defined]
    assert set(rows) == {_QUALIFIED, _WORKING, _LAND}
    assert (rows[_QUALIFIED]["h"], rows[_QUALIFIED]["tier"]) == (h, tier)
    assert rows[_QUALIFIED]["qualification_status"] == "qualified"
    for oid, anchor in ((_WORKING, 80), (_LAND, 90)):
        assert rows[oid]["h_base"] == anchor
        assert rows[oid]["tier"] is None
        assert rows[oid]["qualification_status"] == "working_only"

    pool: dict[str, object] = {
        "cards": [
            {"oracle_id": oid, "name": row["name"], "group": "Land" if row["land"] else "Spell"}
            for oid, row in rows.items()
        ]
    }
    result = finder_pool_filter.attach_pool_ratings(
        pool, ["Tam, the Possibility"], players=players, folder=tmp_path
    )
    for card in result["cards"]:  # type: ignore[attr-defined]
        reference = rows[card["oracle_id"]]
        assert (card["rating_h"], card["rating_tier"]) == (reference["h"], reference["tier"])


_INCOMING_EVIDENCE_LAND = "bd48302e-4ab9-4572-8d28-7af9f4abfd04"
_INCOMING_HOLD_SPELL = "bd48302e-4ab9-4572-8d28-7af9f4abfd05"
_INCOMING_WRONG_LANE = "bd48302e-4ab9-4572-8d28-7af9f4abfd06"
_IMPORTED_WITHOUT_TYPE_EVIDENCE = "bd48302e-4ab9-4572-8d28-7af9f4abfd07"
_QUALIFIED_UNASSESSED = "bd48302e-4ab9-4572-8d28-7af9f4abfd08"


def _standalone_l3_fixture(
    workdir: Path, data: Path, deck: str, rows: list[dict[str, object]]
) -> None:
    """Run the actual validation and durable loader on synthetic data only."""
    data.mkdir(exist_ok=True, parents=True)
    inputs = workdir / f"synthetic-inputs-{deck}"
    inputs.mkdir()
    content = "".join(json.dumps({**row, "deck": deck}) + "\n" for row in rows).encode()
    dataset = inputs / "ratings.jsonl"
    dataset.write_bytes(content)
    receipt = _passing_receipt(deck=deck, dataset_sha256=hashlib.sha256(content).hexdigest())
    receipt.update(
        qualification_scope=rating_release_gate.SCOPE_NONLAND_L3,
        owner_l3_decision_ref="synthetic-regression-only",
        land_lane_hold=True,
    )
    gates = receipt["gates"]
    assert isinstance(gates, dict)
    gates["fresh_land_panels_qualified"] = {
        "status": "EXHAUSTED_0_OF_8",
        "detail": "Synthetic L3 regression, not a real receipt.",
    }
    receipt_path = inputs / "receipt.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    disposition = rating_release_gate.production_import_dataset(
        data, deck, dataset_path=dataset, receipt_path=receipt_path, repo_root=workdir / "repo"
    )
    assert disposition["nonland_sf_tiers_enabled"] is True
    assert disposition["land_sf_tiers_enabled"] is False


@pytest.mark.parametrize("deck", ["chulane", "tam"])
@pytest.mark.parametrize("players", [4, 5, 6, 7, 8])
def test_l3_replays_same_id_collisions_without_destroying_anchor(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, deck: str, players: int
) -> None:
    def make(oid: str, name: str, h: int | None, *, land: bool, status: str):
        return {
            "oracle_id": oid,
            "name": name,
            "h_base": h,
            "version": "working-anchor-v1",
            "source": "working-source-v1",
            "land": land,
            "status": status,
            "role": "",
            "reason": "Synthetic historical evidence, not the current release.",
        }

    # Same Oracle-ID in the retained working record and the hashed L3 import.
    working = {
        _QUALIFIED: make(_QUALIFIED, "Qualified fixture", 75, land=False, status="single"),
        _LAND: make(_LAND, "Working land", 75, land=True, status="reviewed"),
        _QUALIFIED_UNASSESSED: make(
            _QUALIFIED_UNASSESSED, "Unassessed scaling", 95, land=False, status="single"
        ),
        _INCOMING_EVIDENCE_LAND: make(
            _INCOMING_EVIDENCE_LAND, "Working evidence land", 70, land=True, status="single"
        ),
        _INCOMING_HOLD_SPELL: make(
            _INCOMING_HOLD_SPELL, "Working spell", 80, land=False, status="reviewed"
        ),
        _INCOMING_WRONG_LANE: make(
            _INCOMING_WRONG_LANE, "Working wrong-lane land", 85, land=True, status="reviewed"
        ),
    }
    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", lambda *_: dict(working))
    incoming = [
        {
            **make(_QUALIFIED, "Qualified fixture", 85, land=False, status="reviewed"),
            "version": "synthetic-approved",
            "player_scaling": {
                "deltas": {"4": -5, "5": -5, "6": 0, "7": 5, "8": 5},
                "direction": "positive",
                "mechanism": "direct",
                "note": "Synthetic verified shift",
                "confidence": "qualified",
            },
        },
        make(_LAND, "Working land", None, land=True, status="hold"),
        make(_QUALIFIED_UNASSESSED, "Unassessed scaling", 95, land=False, status="reviewed"),
        make(_INCOMING_EVIDENCE_LAND, "Working evidence land", 95, land=True, status="reviewed"),
        make(_INCOMING_HOLD_SPELL, "Working spell", None, land=False, status="hold"),
        make(_INCOMING_WRONG_LANE, "Working wrong-lane land", 100, land=False, status="reviewed"),
        make(
            _IMPORTED_WITHOUT_TYPE_EVIDENCE,
            "Import-only unknown",
            100,
            land=False,
            status="reviewed",
        ),
    ]
    data = tmp_path / "synthetic-profile"
    _standalone_l3_fixture(tmp_path, data, deck, incoming)
    _seed_current_eligibility(data, working)
    board = finder_pool_filter.finder_pool_board(deck, players, data)
    rows = {r["oracle_id"]: r for r in board["rows"]}  # type: ignore[attr-defined]
    assert set(rows) == set(working)
    expected_h = {4: 80, 5: 80, 6: 85, 7: 90, 8: 90}[players]
    assert rows[_QUALIFIED]["h"] == expected_h
    assert rows[_QUALIFIED]["tier"] == ("S" if players >= 7 else "A")
    assert rows[_QUALIFIED]["qualification_status"] == "qualified"
    imported = rating_release_gate.load_qualified_ratings(data, deck, players)
    assert imported is not None
    archived_anchor = imported[_QUALIFIED_UNASSESSED]
    assert archived_anchor["h_base"] == 95
    assert archived_anchor["h"] == (95 if players == 6 else None)
    assert archived_anchor["tier"] == ("S" if players == 6 else None)
    anchor_only = rows[_QUALIFIED_UNASSESSED]
    assert anchor_only["h_base"] == anchor_only["h"] == 95
    assert anchor_only["scaling_delta"] == (0 if players == 6 else None)
    assert anchor_only["tier"] == ("S" if players == 6 else None)
    for oid in working.keys() - {_QUALIFIED, _QUALIFIED_UNASSESSED}:
        row = rows[oid]
        old = working[oid]
        assert row["h_base"] == row["h"] == old["h_base"]
        assert row["status"] == old["status"]
        assert row["version"] == old["version"]
        assert row["land"] == old["land"]
        assert row["tier"] is None
        assert row["qualification_status"] == "working_only"

    pool: dict[str, object] = {
        "cards": [
            {
                "oracle_id": oid,
                "name": raw["name"],
                "type_line": "Land" if raw["land"] else "Instant",
            }
            for oid, raw in working.items()
        ]
    }
    finder_pool_filter.attach_pool_ratings(
        pool, [finder_pool_filter.COMMANDERS[deck]], players=players, folder=data
    )
    for card in pool["cards"]:  # type: ignore[attr-defined]
        reference = rows[card["oracle_id"]]
        assert (
            card["rating_h_base"],
            card["rating_h"],
            card["rating_tier"],
            card["rating_status"],
        ) == (
            reference["h_base"],
            reference["h"],
            reference["tier"],
            reference["status"],
        )


@pytest.mark.parametrize("deck", ["chulane", "tam"])
@pytest.mark.parametrize("players", [4, 6, 8])
@pytest.mark.parametrize(
    "confidence", ["unassessed", "working_single", "verified_rules_companion", None, "no_scaling"]
)
def test_only_explicitly_qualified_scaling_can_rank_an_off_anchor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deck: str, players: int, confidence: str | None
) -> None:
    from tests.unit.test_finder_pool_filter_2108 import OID_OWNED_EXPENSIVE

    name = "Drumbellower" if confidence == "no_scaling" else "Synthetic provisional scale"
    base = {
        "oracle_id": OID_OWNED_EXPENSIVE,
        "name": name,
        "land": False,
        "h_base": 85,
        "status": "reviewed",
        "version": "synthetic",
    }
    challenger = dict(base)
    if confidence != "no_scaling":
        scaling: dict[str, object] = {
            "deltas": {"4": -5, "5": -5, "6": 0, "7": 5, "8": 5},
            "direction": "positive",
            "mechanism": "direct",
            "note": "Synthetic",
        }
        if confidence is not None:
            scaling["confidence"] = confidence
        challenger["player_scaling"] = scaling
    positive = dict(base, oracle_id=_QUALIFIED, name="Synthetic confirmed neutral")
    positive["player_scaling"] = {
        "deltas": {"4": 0, "5": 0, "6": 0, "7": 0, "8": 0},
        "direction": "neutral",
        "mechanism": "none",
        "confidence": "qualified",
    }
    monkeypatch.setattr(
        finder_pool_filter,
        "_load_working_scores",
        lambda *_: {OID_OWNED_EXPENSIVE: base, _QUALIFIED: positive},
    )
    path = tmp_path / "only-synthetic"
    _standalone_l3_fixture(tmp_path, path, deck, [challenger, positive])
    _seed_current_eligibility(path, {OID_OWNED_EXPENSIVE: base, _QUALIFIED: positive})
    assert rating_release_gate.load_qualified_ratings(path, deck, players) is not None
    incoming = rating_release_gate.load_qualified_ratings(path, deck, players)
    assert incoming is not None
    assert incoming[OID_OWNED_EXPENSIVE]["h_base"] == 85
    assert incoming[OID_OWNED_EXPENSIVE]["tier"] == ("A" if players == 6 else None)

    finder = finder_pool_filter.finder_pool_board(deck, players, path)
    public = {item["oracle_id"]: item for item in finder["rows"]}  # type: ignore[attr-defined]
    for oid, expected in ((OID_OWNED_EXPENSIVE, "A" if players == 6 else None), (_QUALIFIED, "A")):
        assert public[oid]["tier"] == expected
        assert public[oid]["qualification_status"] == ("qualified" if expected else "working_only")
        assert public[oid]["anchor_qualification_status"] == "qualified"
    assert public[OID_OWNED_EXPENSIVE]["h_base"] == 85
    pool = finder_pool_filter.attach_pool_ratings(
        {
            "cards": [
                {"oracle_id": row["oracle_id"], "name": row["name"], "type_line": "Creature"}
                for row in (base, positive)
            ]
        },
        [finder_pool_filter.COMMANDERS[deck]],
        players=players,
        folder=path,
    )
    for row in pool["cards"]:  # type: ignore[attr-defined]
        canonical = public[row["oracle_id"]]
        assert row["rating_tier"] == canonical["tier"]
        assert row["rating_qualification_status"] == canonical["qualification_status"]


@pytest.mark.parametrize("deck", ["chulane", "tam"])
def test_current_official_land_type_disagreement_preserves_nonland_working_anchor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deck: str
) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio import store, web
    from tests.unit.test_finder_pool_filter_2108 import OID_OWNED_EXPENSIVE, _seed_synthetic_studio

    data = _seed_synthetic_studio(tmp_path / "only-synthetic")
    conn = store.StudioStore.open(data)
    try:
        local = conn.connection
        local.execute(
            "UPDATE scryfall_card SET type_line='Land' WHERE oracle_id=?",
            (OID_OWNED_EXPENSIVE,),
        )
        local.commit()
    finally:
        conn.close()
    work = {
        "oracle_id": OID_OWNED_EXPENSIVE,
        "name": "Owned Expensive Relic",
        "land": False,
        "h_base": 75,
        "status": "reviewed",
    }
    monkeypatch.setattr(
        finder_pool_filter, "_load_working_scores", lambda *_: {OID_OWNED_EXPENSIVE: work}
    )
    _standalone_l3_fixture(tmp_path, data, deck, [{**work, "h_base": 95}])
    with TestClient(web.create_app(data)) as client:
        board = client.get(f"/api/finder-pool/{deck}?players=6").json()
        row = next(item for item in board["rows"] if item["oracle_id"] == OID_OWNED_EXPENSIVE)
        assert row["h_base"] == 75
        assert row["tier"] is None
        assert row["qualification_status"] == "working_only"
        owned = client.get(
            "/api/pool", params={"commander": finder_pool_filter.COMMANDERS[deck]}
        ).json()
        row = next(item for item in owned["cards"] if item["oracle_id"] == OID_OWNED_EXPENSIVE)
        assert row["rating_h_base"] == 75 and row["rating_tier"] is None
        assert row["rating_qualification_status"] == "working_only"


def _seed_current_eligibility(
    data: Path, rows: dict[str, dict[str, object]], *, explicit_paper: bool = True
) -> None:
    """Small real SQLite fixture, independent of the evidence JSON/receipt."""
    data.mkdir(exist_ok=True, parents=True)
    conn = sqlite3.connect(data / finder_pool_filter.DATABASE_NAME)
    try:
        conn.execute(
            "CREATE TABLE scryfall_card (oracle_id TEXT, name TEXT, type_line TEXT, "
            "mana_cost TEXT, keywords TEXT, image_front TEXT, image_back TEXT, layout TEXT, "
            "color_identity TEXT, commander_legality TEXT, source_id TEXT)"
        )
        conn.execute("CREATE TABLE scryfall_card_paper(oracle_id TEXT, in_paper INTEGER)")
        conn.execute(
            "CREATE TABLE scryfall_card_color_evidence(oracle_id TEXT, source_id TEXT, color_identity TEXT)"
        )
        for oid, row in rows.items():
            conn.execute(
                "INSERT INTO scryfall_card VALUES (?, ?, ?, '', '[]', NULL, NULL, 'normal', 'U', "
                "'legal', 'synthetic')",
                (oid, row["name"], "Land" if row["land"] else "Creature"),
            )
            conn.execute(
                "INSERT INTO scryfall_card_color_evidence VALUES (?, 'synthetic', 'U')", (oid,)
            )
            if explicit_paper:
                conn.execute("INSERT INTO scryfall_card_paper VALUES (?, 1)", (oid,))
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("deck", ["chulane", "tam"])
@pytest.mark.parametrize("condition", ["sqlite_error", "no_database", "no_paper_fact"])
def test_unconfirmed_current_eligibility_never_promotes_working_h(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deck: str, condition: str
) -> None:
    work = {
        "oracle_id": _QUALIFIED,
        "name": "Synthetic historical candidate",
        "land": False,
        "h_base": 70,
        "status": "reviewed",
        "version": "synthetic-historical",
    }
    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", lambda *_: {_QUALIFIED: work})
    data = tmp_path / "sample"
    _standalone_l3_fixture(tmp_path, data, deck, [{**work, "h_base": 95}])
    if condition != "no_database":
        _seed_current_eligibility(
            data, {_QUALIFIED: work}, explicit_paper=condition != "no_paper_fact"
        )
    if condition == "sqlite_error":

        def fail(*_, **__):
            raise sqlite3.OperationalError("synthetic evidence read failure")

        monkeypatch.setattr(finder_pool_filter, "classify_store_pool", fail)

    stats = {
        "new_relevant_total": 1,
        "budget_unknown_unowned": 5,
        "non_pool_excluded_samples": {"banned": [{"name": "private sentinel", "h_working": 75}]},
    }
    overlay = data / "finder_pool_2108"
    overlay.mkdir()
    (overlay / "gesamtauswertung_kartenpool_2108.json").write_text(
        json.dumps({"commanders": {deck: stats}})
    )
    board = finder_pool_filter.finder_pool_board(deck, 6, data)
    expected = "unknown" if condition == "no_paper_fact" else "unavailable"
    row = next(r for r in board["rows"] if r["oracle_id"] == _QUALIFIED)  # type: ignore[attr-defined]
    assert row["h_base"] == 70 and row["tier"] is None
    assert row["eligibility_status"] == expected
    assert row["qualification_status"] == "working_only"
    assert board["overlay_summary"] == {"relevant_total": 1, "budget_unknown_unowned": 5}
    # Even a cached raw-pool record must not confer eligibility.
    payload = finder_pool_filter.attach_pool_ratings(
        {"cards": [{"oracle_id": _QUALIFIED, "name": work["name"], "type_line": "Creature"}]},
        [finder_pool_filter.COMMANDERS[deck]],
        players=6,
        folder=data,
    )
    selected = payload["cards"][0]  # type: ignore[index]
    assert selected["rating_h_base"] == 70 and selected["rating_tier"] is None
    assert selected["rating_eligibility_status"] == expected
