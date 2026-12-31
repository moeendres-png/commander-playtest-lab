"""Unit and integration tests for Studio batch simulations (M5).

Verifies:
- Wilson score interval calculation (no false certainty for small samples).
- Telemetry extraction from recorded game logs.
- Batch results aggregation (win rate, denominator, confidence intervals, mean rounds, card stats).
- BatchSimulationManager execution with deterministic seeds and process isolation.
- Cancellation and graceful shutdown.
- Store persistence into simulation_run and simulation_card tables.
- Web API endpoints (/api/simulations/batch, /api/simulations/batch/{id}, etc.).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import types
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import builder, games, play
from commander_lab.studio import simulations as simulations_module
from commander_lab.studio import store as store_module
from commander_lab.studio.decks import RevisionCard, create_revision
from commander_lab.studio.launch import POD_PRESETS, SeriesEngine
from commander_lab.studio.simulations import (
    BatchSimulation,
    GameSummary,
    SimulationBatchManager,
    aggregate_batch_results,
    extract_game_log_telemetry,
    opponent_table,
    wilson_score_interval,
)
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.web import create_app

HEADER: dict[str, object] = {
    "engine_commit": "31e529117a",
    "pilot": "GenericCommanderPilot 1.0.0",
    "decision_policy": "xmage-full-game-policy-1.0.0",
    "strategy": "generic",
    "seats": [
        {"seat": 0, "deck_id": "chulane", "commanders": ["Chulane, Teller of Tales"]},
        {"seat": 1, "deck_id": "opp1", "commanders": ["Osgir, the Reconstructor"]},
        {"seat": 2, "deck_id": "opp2", "commanders": ["Bello, Bard of the Brambles"]},
        {"seat": 3, "deck_id": "opp3", "commanders": ["Emmara, Soul of the Accord"]},
    ],
}


def _mock_decision(
    turn: int = 1,
    seat: int = 0,
    hand: list[str] | None = None,
    dc: str = "play_land",
    chosen: list[str] | None = None,
) -> dict[str, object]:
    hand_cards = hand if hand is not None else ["Forest", "Sol Ring"]
    players = [
        {
            "seat": 0,
            "player_id": "p0",
            "life": 40,
            "hand": [{"name": c} for c in hand_cards],
        },
        {"seat": 1, "player_id": "p1", "life": 40, "hand_count": 7},
        {"seat": 2, "player_id": "p2", "life": 40, "hand_count": 7},
        {"seat": 3, "player_id": "p3", "life": 40, "hand_count": 7},
    ]
    return {
        "seat": seat,
        "decision_class": dc,
        "pilot_state": {
            "turn_number": turn,
            "phase": "main1",
            "active_player_id": f"p{seat}",
            "players": players,
            "stack": [],
        },
        "legal_options": [
            {"option_id": "o1", "label": "Pass priority"},
            {"option_id": "o2", "label": (chosen[0] if chosen else "Forest")},
        ],
    }


def _seed_test_deck(store: StudioStore, deck_id: str = "chulane") -> str:
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE,
        title="test_seed_source",
        sha256="0" * 64,
    )
    store.connection.execute(
        "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) "
        "VALUES ('c_chulane', 'Chulane, Teller of Tales', 'WUG', ?)",
        (src,),
    )
    store.connection.execute(
        "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) "
        "VALUES ('c_sol_ring', 'Sol Ring', 'C', ?)",
        (src,),
    )
    store.connection.execute(
        "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) "
        "VALUES ('c_forest', 'Forest', 'G', ?)",
        (src,),
    )
    cards = [
        RevisionCard("c_chulane", 1, "commander"),
        RevisionCard("c_sol_ring", 1, "main"),
        RevisionCard("c_forest", 35, "main"),
    ]
    return create_revision(store, deck_id=deck_id, name="Test Chulane Deck", cards=cards)


def test_wilson_score_interval_properties() -> None:
    # 0 games: 0.0, 0.0
    assert wilson_score_interval(0.0, 0) == (0.0, 0.0)

    # 0 wins out of 10: non-zero upper bound (reflects uncertainty!)
    lower, upper = wilson_score_interval(0.0, 10)
    assert lower == 0.0
    assert 0.20 <= upper <= 0.35

    # 10 wins out of 10: non-one lower bound
    lower, upper = wilson_score_interval(10.0, 10)
    assert 0.65 <= lower <= 0.80
    assert upper == 1.0

    # 10 wins out of 20 (50%): symmetric around 0.5
    lower, upper = wilson_score_interval(10.0, 20)
    assert 0.29 <= lower <= 0.35
    assert 0.65 <= upper <= 0.71
    assert abs((lower + upper) / 2.0 - 0.5) < 0.01


def test_extract_game_log_telemetry(tmp_path: Path) -> None:
    recorder = games.GameRecorder(tmp_path, "game-telemetry", {**HEADER, "seed": 42})
    dec1 = _mock_decision(
        turn=1, seat=0, hand=["Sol Ring", "Forest"], dc="play_land", chosen=["Forest"]
    )
    recorder.record(dec1, {"selected_option_ids": ["o2"]})
    dec2 = _mock_decision(turn=2, seat=0, hand=["Sol Ring"], dc="cast_spell", chosen=["Sol Ring"])
    recorder.record(dec2, {"selected_option_ids": ["o2"]})
    recorder.close({"status": "finished", "winner_seats": [0], "decision_count": 2})

    summary = extract_game_log_telemetry(tmp_path, "game-telemetry", candidate_seat=0)
    assert summary.game_id == "game-telemetry"
    assert summary.seed == 42
    assert summary.status == "finished"
    assert summary.candidate_won is True
    assert summary.winner_seats == [0]
    assert summary.rounds == 2
    assert "Sol Ring" in summary.observed_cards
    assert summary.observed_cards["Sol Ring"]["offered"] is True
    assert summary.observed_cards["Sol Ring"]["cast"] is True
    assert summary.observed_cards["Sol Ring"]["first_cast_round"] == 2
    assert "Forest" in summary.observed_cards
    assert summary.observed_cards["Forest"]["first_cast_round"] == 1


def test_aggregate_batch_results() -> None:
    g1 = GameSummary(
        game_id="g1",
        seed=1001,
        status="finished",
        winner_seats=[0],
        rounds=10,
        candidate_won=True,
        observed_cards={
            "Sol Ring": {"offered": True, "cast": True, "cast_count": 1, "first_cast_round": 1},
            "Forest": {"offered": True, "cast": True, "cast_count": 1, "first_cast_round": 1},
            "Counterspell": {
                "offered": True,
                "cast": False,
                "cast_count": 0,
                "first_cast_round": None,
            },
        },
    )
    g2 = GameSummary(
        game_id="g2",
        seed=1002,
        status="finished",
        winner_seats=[1],
        rounds=12,
        candidate_won=False,
        observed_cards={
            "Forest": {"offered": True, "cast": True, "cast_count": 2, "first_cast_round": 1},
            "Counterspell": {"offered": True, "cast": True, "cast_count": 1, "first_cast_round": 4},
        },
    )
    g3 = GameSummary(
        game_id="g3",
        seed=1003,
        status="failed",
        failure_class="EngineError",
    )

    summary = aggregate_batch_results([g1, g2, g3])
    assert summary["games_planned"] == 3
    assert summary["games_completed"] == 2
    assert summary["games_failed"] == 1
    assert summary["wins_fractional"] == 1.0
    assert summary["win_rate"] == 0.5
    assert summary["win_rate_percent"] == 50.0
    assert summary["mean_rounds"] == 11.0

    cards = {c["card_name"]: c for c in summary["cards"]}  # type: ignore[union-attr]
    assert cards["Sol Ring"]["games_completed"] == 2
    assert cards["Sol Ring"]["games_offered"] == 1
    assert cards["Sol Ring"]["games_cast_after_offer"] == 1
    assert cards["Sol Ring"]["games_rotted"] == 0

    assert cards["Counterspell"]["games_offered"] == 2
    assert cards["Counterspell"]["games_cast_after_offer"] == 1
    assert cards["Counterspell"]["games_rotted"] == 1
    assert cards["Counterspell"]["cast_count"] == 1
    assert cards["Counterspell"]["mean_first_cast_round"] == 4.0
    # the mean covers only the games in which the card was cast: n/N travels with it
    assert cards["Counterspell"]["first_cast_round_games_reached"] == 1
    assert cards["Counterspell"]["first_cast_round_games_not_reached"] == 1
    assert cards["Counterspell"]["first_cast_round_quartiles"] == {
        "q1": 4,
        "median": 4,
        "q3": None,
    }
    assert cards["Forest"]["first_cast_round_games_reached"] == 2
    # the denominator is every finished game, not the games in which the card was offered
    assert cards["Sol Ring"]["first_cast_round_games_reached"] == 1
    assert cards["Sol Ring"]["first_cast_round_games_not_reached"] == 1
    assert cards["Forest"]["first_cast_round_quartiles"] == {"q1": 1, "median": 1, "q3": 1}


def test_censored_round_quartiles_keep_not_reached_games_in_the_denominator() -> None:
    from commander_lab.studio.simulations import censored_round_quartiles

    # cast in 1 of 4 games: early in that game, but the median game never cast it
    assert censored_round_quartiles([3], 4) == {"q1": 3, "median": None, "q3": None}
    assert censored_round_quartiles([7, 2, 5], 3) == {"q1": 2, "median": 5, "q3": 7}
    assert censored_round_quartiles([], 0) == {"q1": None, "median": None, "q3": None}
    assert censored_round_quartiles([], 5) == {"q1": None, "median": None, "q3": None}


def test_save_batch_to_store(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        mgr = SimulationBatchManager()

        # Dummy mock game executor
        def mock_executor(**kwargs: object) -> dict[str, object]:
            seed = int(kwargs.get("seed") or 0)
            return {
                "status": "finished",
                "winner_seats": [0] if seed % 2 == 0 else [1],
                "decision_count": 50,
                "rounds": 10,
            }

        batch = mgr.start_batch(
            store,
            tmp_path,
            revision_id=rev_id,
            pod="precon",
            games_count=4,
            base_seed=100,
            game_executor=mock_executor,
        )

        # Wait for worker thread to finish
        deadline = time.monotonic() + 5.0
        while batch.status in {"pending", "running"} and time.monotonic() < deadline:
            time.sleep(0.05)

        assert batch.status == "completed"
        assert batch.run_id is not None

        # Verify saved in simulation_run
        run = store.connection.execute(
            "SELECT * FROM simulation_run WHERE run_id = ?", (batch.run_id,)
        ).fetchone()
        assert run is not None
        assert run["deck_id"] == "chulane"
        assert run["pod"] == "precon"
        assert run["games_completed"] == 4
        assert run["games_failed"] == 0
        assert json.loads(run["seeds"]) == [100, 101, 102, 103]
        assert run["wins_fractional"] == 2.0
        assert run["win_rate"] == 0.5
        assert run["mean_rounds"] == 10.0
        # #1657: the revision the series played; this 37-card test deck cannot be loaded as a
        # Commander deck, so its played deck state is unknown (NULL), never guessed
        assert run["revision_id"] == rev_id
        assert run["deck_hash"] is None

        # Verify list_simulations readback
        # the series is bound to the commander of the deck revision it played
        assert builder.list_simulations(store, ["Another Commander"]) == []
        sim_list = builder.list_simulations(store, ["Chulane, Teller of Tales"])
        assert len(sim_list) == 1
        assert sim_list[0]["run_id"] == batch.run_id
        assert sim_list[0]["pod"] == "precon"
    finally:
        store.close()


def test_batch_cancellation(tmp_path: Path) -> None:
    store = StudioStore.in_memory()
    try:
        rev_id = _seed_test_deck(store)
        mgr = SimulationBatchManager()

        def slow_executor(**kwargs: object) -> dict[str, object]:
            time.sleep(0.1)
            return {"status": "finished", "winner_seats": [0], "rounds": 8}

        batch = mgr.start_batch(
            store,
            tmp_path,
            revision_id=rev_id,
            pod="precon",
            games_count=20,
            base_seed=500,
            game_executor=slow_executor,
        )

        # Wait until first game starts, then cancel
        time.sleep(0.15)
        mgr.cancel_batch(batch.batch_id)

        deadline = time.monotonic() + 3.0
        while batch.status in {"pending", "running"} and time.monotonic() < deadline:
            time.sleep(0.05)

        assert batch.status == "cancelled"
        assert batch.current_index < 20
        assert len(batch._games) < 20
    finally:
        store.close()


def test_simulation_web_endpoints(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
    finally:
        store.close()

    app = create_app(tmp_path)
    client = TestClient(app)

    # List empty batches initially
    res = client.get("/api/simulations/batches", headers={"X-Studio": "1"})
    assert res.status_code == 200
    assert isinstance(res.json(), list)

    # Start a batch via API (fails 409 if engine not installed without mock, which confirms preflight check!)
    res = client.post(
        "/api/simulations/batch",
        headers={"X-Studio": "1"},
        json={"revision_id": rev_id, "pod": "precon", "games_count": 5, "base_seed": 100},
    )
    # Since Java/XMage JAR might not be in tmp_path, it properly raises 409 or starts
    assert res.status_code in {200, 409}

    # If 409, message explains missing engine
    if res.status_code == 409:
        assert "Engine" in res.json()["detail"] or "Java" in res.json()["detail"]


def test_batch_series_rejects_five_and_six_seats_via_api_and_manager_while_the_lock_is_four(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import launch
    from commander_lab.studio.web import BatchSimulationBody

    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the old lock, set back in memory
    assert "allow_unreleased_seats" not in BatchSimulationBody.model_fields

    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
    finally:
        store.close()

    app = create_app(tmp_path)
    client = TestClient(app)

    for opp_count in (4, 5):
        seats = 1 + opp_count
        opps = [f"precon/d{i}" for i in range(opp_count)]
        res = client.post(
            "/api/simulations/batch",
            headers={"X-Studio": "1"},
            json={
                "revision_id": rev_id,
                "opponent_ids": opps,
                "games_count": 2,
                "base_seed": 100,
            },
        )
        assert res.status_code == 422
        assert f"tables of {seats} seats are locked" in res.json()["detail"]


def test_batch_never_seats_a_stand_in_opponent_and_refuses_seed_step(tmp_path: Path) -> None:
    """B2 (#1658): an unknown opponent or pod is an error, never another precon in its seat;
    the preset seats exactly its three named decks; ``seed_step`` is no longer accepted."""
    from commander_lab.studio import launch

    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        mgr = SimulationBatchManager()

        def executor(**kwargs: object) -> dict[str, object]:
            return {"status": "finished", "winner_seats": [0], "decision_count": 5, "rounds": 3}

        for pod, opponents, message in (
            ("precon", ["precon/does-not-exist"], "Unbekanntes Gegner-Deck"),
            ("precon", ["lorehold"], "Unbekanntes Gegner-Deck"),  # no substring match
            ("no-such-pod", None, "Unbekannter Gegnertisch"),
        ):
            with pytest.raises(ValueError, match=message):
                mgr.start_batch(
                    store,
                    tmp_path,
                    revision_id=rev_id,
                    pod=pod,
                    opponent_ids=opponents,
                    games_count=1,
                    game_executor=executor,
                )
        batch = mgr.start_batch(
            store, tmp_path, revision_id=rev_id, pod="precon", games_count=1, game_executor=executor
        )
        _wait(batch)
        by_id = {deck_id: path for deck_id, *_r, path in launch._precons()}
        assert batch.opponent_paths == [by_id[oid] for oid in launch.POD_PRESETS["precon"]]
        assert batch.seeds == [1000]
        # the record names its table, so a resume plays exactly this table again
        assert batch.to_dict()["opponent_ids"] == list(launch.POD_PRESETS["precon"])
    finally:
        store.close()

    client = TestClient(create_app(tmp_path))
    res = client.post(
        "/api/simulations/batch",
        headers={"X-Studio": "1"},
        json={"revision_id": rev_id, "games_count": 2, "base_seed": 100, "seed_step": 4},
    )
    assert res.status_code == 422
    assert "seed_step" in res.text


def test_paired_series_rejects_five_and_six_seats_via_api_and_manager_while_the_lock_is_four(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import launch
    from commander_lab.studio.paired_series import PairedSeriesManager
    from commander_lab.studio.web import PairedSeriesBody

    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the old lock, set back in memory
    assert "allow_unreleased_seats" not in PairedSeriesBody.model_fields

    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        app = create_app(tmp_path)
        client = TestClient(app)

        for opp_count in (4, 5):
            seats = 1 + opp_count
            opps = [f"precon/d{i}" for i in range(opp_count)]
            res = client.post(
                "/api/simulations/paired",
                headers={"X-Studio": "1"},
                json={
                    "base_revision_id": rev_id,
                    "variant_revision_id": "rev@other",
                    "opponent_ids": opps,
                },
            )
            assert res.status_code == 422
            assert f"tables of {seats} seats are locked" in res.json()["detail"]

        mgr = PairedSeriesManager()
        with pytest.raises(ValueError, match="tables of 5 seats are locked"):
            mgr.start_series(
                store,
                tmp_path,
                base_revision_id=rev_id,
                variant_revision_id="rev@other",
                opponent_ids=["a", "b", "c", "d"],
            )
    finally:
        store.close()


def test_compare_decks_cli_accepts_five_and_six_seats_under_the_shipped_lock(
    tmp_path: Path,
) -> None:
    """The seat check passes without the switch (the files are missing, so the run stops later)."""
    from commander_lab.studio.__main__ import main as studio_main

    for opp_count in (4, 5):
        argv = [
            "--data", str(tmp_path), "compare-decks",
            "--base-deck", str(tmp_path / "missing_base.json"),
            "--variant-deck", str(tmp_path / "missing_var.json"),
        ]  # fmt: skip
        for idx in range(opp_count):
            argv.extend(["--opponent", str(tmp_path / f"opp{idx}.json")])
        with pytest.raises(FileNotFoundError):
            studio_main(argv)


def test_opponent_paths_follow_the_simulate_lock_in_both_states(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from commander_lab.studio import launch

    ids = list(launch.pod_opponent_ids("precon", 5))
    for count in (4, 5):  # shipped lock (six): the table resolves
        assert len(launch.resolve_opponent_paths("precon", ids[:count])) == count
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the old lock, set back in memory
    for count in (4, 5):
        with pytest.raises(ValueError, match=f"tables of {count + 1} seats are locked"):
            launch.resolve_opponent_paths("precon", ids[:count])
        paths = launch.resolve_opponent_paths("precon", ids[:count], allow_unreleased_seats=True)
        assert len(paths) == count


def test_compare_decks_cli_rejects_five_and_six_seats_while_the_lock_is_four(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import launch
    from commander_lab.studio.__main__ import main as studio_main

    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the old lock, set back in memory
    for opp_count in (4, 5):
        seats = 1 + opp_count
        argv = [
            "--data",
            str(tmp_path),
            "compare-decks",
            "--base-deck",
            str(tmp_path / "base.json"),
            "--variant-deck",
            str(tmp_path / "var.json"),
        ]
        for idx in range(opp_count):
            argv.extend(["--opponent", str(tmp_path / f"opp{idx}.json")])
        rc = studio_main(argv)
        captured = capsys.readouterr()
        assert rc != 0
        assert f"tables of {seats} seats are locked" in captured.err

    # Explicit opt-in flag passes the seat check (fails later when reading missing deck files)
    argv_opt = [
        "--data",
        str(tmp_path),
        "compare-decks",
        "--base-deck",
        str(tmp_path / "missing_base.json"),
        "--variant-deck",
        str(tmp_path / "missing_var.json"),
        "--allow-unreleased-seats",
    ]
    for idx in range(4):
        argv_opt.extend(["--opponent", str(tmp_path / f"opp{idx}.json")])
    with pytest.raises(FileNotFoundError):
        studio_main(argv_opt)


# --- deck state of a series (#1657) ------------------------------------------------------


def _wait(batch: object) -> None:
    deadline = time.monotonic() + 5.0
    while batch.status in {"pending", "running"} and time.monotonic() < deadline:
        time.sleep(0.05)


def test_save_batch_to_store_records_the_revision_and_deck_state(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        _seed_test_deck(store)
        rev_id = create_revision(
            store,
            deck_id="chulane",
            name="Test Chulane Deck",
            cards=[
                RevisionCard("c_chulane", 1, "commander"),
                RevisionCard("c_sol_ring", 1, "main"),
                RevisionCard("c_forest", 98, "main"),
            ],
        )

        def executor(**kwargs: object) -> dict[str, object]:
            return {"status": "finished", "winner_seats": [0], "decision_count": 5, "rounds": 3}

        batch = SimulationBatchManager().start_batch(
            store,
            tmp_path,
            revision_id=rev_id,
            pod="precon",
            games_count=2,
            base_seed=7,
            game_executor=executor,
        )
        _wait(batch)
        assert batch.status == "completed" and batch.run_id is not None
        run = store.connection.execute(
            "SELECT revision_id, deck_hash FROM simulation_run WHERE run_id = ?", (batch.run_id,)
        ).fetchone()
        own = games.games_folder(tmp_path) / "decks" / (rev_id.replace("@", "-") + ".json")
        assert run["revision_id"] == rev_id
        # the hash the game log headers name for this snapshot (``play.load_decks``)
        assert re.fullmatch(r"[0-9a-f]{64}", str(run["deck_hash"]))
        assert run["deck_hash"] == play.snapshot_deck_hash(own)
    finally:
        store.close()


def test_schema_21_store_without_state_columns_gains_them_and_stays_21(tmp_path: Path) -> None:
    """A schema-21 store of before #1657: the columns are added, old rows stay NULL."""
    path = tmp_path / store_module.DATABASE_NAME
    raw = sqlite3.connect(path)
    raw.executescript(store_module._SCHEMA)
    columns = {row[1] for row in raw.execute("PRAGMA table_info(simulation_run)")}
    table_columns = {"opponent_ids", "opponent_set_hash", "table_size"}
    assert not columns & {"revision_id", "deck_hash", *table_columns}  # the old layout
    raw.execute("INSERT INTO meta(key, value) VALUES ('schema_version', '21')")
    raw.execute(
        "INSERT INTO source(source_id, data_class, title, sha256, imported_at) "
        "VALUES ('src:old', 'SIMULATED_RESULT', 'old', ?, '2026-01-01T00:00:00Z')",
        ("0" * 64,),
    )
    raw.execute(
        "INSERT INTO simulation_run(run_id, deck_id, pod, engine_pin, pilot_policy, seeds, "
        "games_planned, games_completed, games_failed, wins_fractional, hand_dwell_status, "
        "source_id) VALUES ('old-run', 'chulane', 'precon', 'pin', 'p', '[]', 1, 1, 0, 1.0, "
        "'NOT_MEASURED', 'src:old')"
    )
    raw.commit()
    raw.close()
    # Schema 22a: the version moves 21 -> 22 (Owner decision 2026-11-28, #1703/#1856)
    assert store_module.SCHEMA_VERSION == 22
    for _ in range(2):  # the second open finds the columns and changes nothing
        store = StudioStore.open(tmp_path)
        try:
            columns = [
                str(row["name"])
                for row in store.connection.execute("PRAGMA table_info(simulation_run)")
            ]
            assert columns.count("revision_id") == 1 and columns.count("deck_hash") == 1
            # #1688: the table the series played, added the same way, old rows NULL
            assert all(columns.count(name) == 1 for name in table_columns)
            types = {
                str(row["name"]): str(row["type"])
                for row in store.connection.execute("PRAGMA table_info(simulation_run)")
            }
            assert types["table_size"] == "INTEGER" and types["opponent_ids"] == "TEXT"
            unknown = store.connection.execute(
                "SELECT opponent_ids, opponent_set_hash, table_size FROM simulation_run "
                "WHERE run_id = 'old-run'"
            ).fetchone()
            assert tuple(unknown) == (None, None, None)  # "Gegnersatz unbekannt", no backfill
            version = store.connection.execute(
                "SELECT value FROM meta WHERE key = 'schema_version'"
            ).fetchone()
            # Schema 22a: the version moves 21 -> 22 (Owner decision 2026-11-28, #1703/#1856)
            assert version["value"] == "22"
            old = store.connection.execute(
                "SELECT revision_id, deck_hash FROM simulation_run WHERE run_id = 'old-run'"
            ).fetchone()
            assert (old["revision_id"], old["deck_hash"]) == (None, None)
        finally:
            store.close()


def test_a_column_added_by_another_process_between_check_and_alter_is_no_error() -> None:
    """Two processes opening one store for the first time: the second ALTER finds the column."""
    store = StudioStore.in_memory()
    try:

        class StalePragma:
            def __init__(self, inner: sqlite3.Connection) -> None:
                self.inner = inner

            def execute(self, sql: str, *args: object) -> object:
                if sql.startswith("PRAGMA table_info"):
                    return []  # what the other process saw before its own ALTER
                return self.inner.execute(sql, *args)

        store_module._ensure_simulation_run_state_columns(StalePragma(store.connection))  # type: ignore[arg-type]
        columns = [
            str(row["name"])
            for row in store.connection.execute("PRAGMA table_info(simulation_run)")
        ]
        assert columns.count("revision_id") == 1 and columns.count("deck_hash") == 1
        assert columns.count("opponent_set_hash") == 1 and columns.count("table_size") == 1
    finally:
        store.close()


# --- #1688: the opponent set is a feature of the series, the evidence never adds two up ------

PRESET_IDS = list(POD_PRESETS["precon"])


def _cards_runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
    for seed in seeds:
        yield GameSummary(
            game_id=f"g-{seed}",
            seed=seed,
            status="finished",
            winner_seats=[0],
            rounds=5,
            observed_cards={
                "Forest": {"offered": True, "cast": seed % 2 == 0, "cast_count": seed % 2},
            },
        )


def _next_second() -> None:
    # the batch id carries the start second; two series in one second would share a run id
    start = int(time.time())
    while int(time.time()) == start:
        time.sleep(0.02)


def test_opponent_table_keeps_the_seat_order_and_knows_unknown() -> None:
    encoded, set_hash, size = opponent_table(PRESET_IDS)
    assert json.loads(str(encoded)) == PRESET_IDS and size == 4
    assert re.fullmatch(r"[0-9a-f]{64}", str(set_hash))
    assert opponent_table(list(reversed(PRESET_IDS)))[1] != set_hash  # another seat order
    assert opponent_table(PRESET_IDS[:2])[2] == 3
    assert opponent_table(None) == (None, None, None)


def test_two_series_under_one_pod_name_with_different_tables_stay_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Saved series carry their opponent set; evidence and pod matrix never add two tables up,
    and the remembered evidence answer is renewed by the declared series write."""
    from commander_lab.studio import cache, simulations
    from tests.unit.test_studio_builder import _deck, _fill

    monkeypatch.setattr(cache, "CHECK", True)  # an undeclared write fails the series
    monkeypatch.setattr(simulations, "_preflight_snapshot_cards", lambda *_a, **_k: None)
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    client = TestClient(create_app(tmp_path / "studio"))
    commander = {"commander": "Test Commander"}
    try:
        rev_id = create_revision(store, deck_id="test", name="Test Deck", cards=_deck())
        before = client.get("/api/evidence", params=commander).json()  # remembered answer
        sol = next(c for c in before["cards"] if c["name"] == "Forest")
        assert sol["layers"]["simulated_result"]["groups"] == []
        manager = SimulationBatchManager()
        for opponents, base in ((None, 10), (list(reversed(PRESET_IDS)), 20)):
            _next_second()
            batch = manager.start_batch(
                store,
                tmp_path,
                revision_id=rev_id,
                pod="precon",
                opponent_ids=opponents,
                games_count=4,
                base_seed=base,
                chunk_runner=_cards_runner,
            )
            _wait(batch)
            assert batch.status == "completed" and batch.run_id is not None
        rows = store.connection.execute(
            "SELECT pod, opponent_ids, opponent_set_hash, table_size FROM simulation_run "
            "ORDER BY run_id"
        ).fetchall()
        assert [r["pod"] for r in rows] == ["precon", "precon"]
        assert [json.loads(r["opponent_ids"]) for r in rows] == [
            PRESET_IDS,
            list(reversed(PRESET_IDS)),
        ]
        assert [r["opponent_set_hash"] for r in rows] == [
            opponent_table(PRESET_IDS)[1],
            opponent_table(list(reversed(PRESET_IDS)))[1],
        ]
        assert [r["table_size"] for r in rows] == [4, 4]

        after = client.get("/api/evidence", params=commander).json()
        sol = next(c for c in after["cards"] if c["name"] == "Forest")
        groups = sol["layers"]["simulated_result"]["groups"]
        assert len(groups) == 2  # one pod name, two tables
        assert [(g["runs"], g["games_offered"], g["games_cast_after_offer"]) for g in groups] == [
            (1, 4, 2),
            (1, 4, 2),
        ]
        assert {tuple(g["opponent_ids"]) for g in groups} == {
            tuple(PRESET_IDS),
            tuple(reversed(PRESET_IDS)),
        }

        listed = builder.list_simulations(store, ["Test Commander"])
        assert sorted(tuple(run["opponent_ids"]) for run in listed) == sorted(
            [tuple(PRESET_IDS), tuple(reversed(PRESET_IDS))]
        )
    finally:
        store.close()


# --- #1707: two series in one second never share a run id ------------------------------------

FROZEN_SECOND = 1_800_000_000.0


def _freeze_second(monkeypatch: pytest.MonkeyPatch) -> None:
    """The batch id carries the start second: hold the clock still, as a fast double start does."""
    monkeypatch.setattr(
        simulations_module, "time", types.SimpleNamespace(time=lambda: FROZEN_SECOND)
    )


def _start(
    manager: SimulationBatchManager, store: StudioStore, folder: Path, rev_id: str, base: int
) -> BatchSimulation:
    return manager.start_batch(
        store,
        folder,
        revision_id=rev_id,
        pod="precon",
        games_count=4,
        base_seed=base,
        chunk_runner=_cards_runner,
    )


def test_two_series_started_in_one_second_keep_two_run_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before #1707 the second start took the first one's id: one run row, one record survived."""
    from commander_lab.studio import cache

    monkeypatch.setattr(cache, "CHECK", True)  # an undeclared write fails the series
    _freeze_second(monkeypatch)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        manager = SimulationBatchManager()
        first = _start(manager, store, tmp_path, rev_id, 10)
        second = _start(manager, store, tmp_path, rev_id, 20)  # same second, same deck slug
        _wait(first)
        _wait(second)
        _wait_for_record(tmp_path, first)  # the record is written after the status flips
        _wait_for_record(tmp_path, second)
        assert first.status == "completed" and second.status == "completed"
        # the first id of a second keeps its old form, the later one only gains a suffix
        assert first.batch_id == "batch-1800000000-chulane"
        assert second.batch_id == "batch-1800000000-chulane-2"
        assert first.run_id != second.run_id and first.run_id and second.run_id
        rows = store.connection.execute(
            "SELECT run_id, seeds FROM simulation_run ORDER BY run_id"
        ).fetchall()
        assert {r["run_id"]: json.loads(r["seeds"]) for r in rows} == {
            first.run_id: [10, 11, 12, 13],
            second.run_id: [20, 21, 22, 23],
        }
        assert (
            store.connection.execute("SELECT COUNT(*) FROM simulation_card").fetchone()[0] == 2
        )  # Forest, one row per series
        records = sorted(p.name for p in games.games_folder(tmp_path).glob("*.series.json"))
        assert records == sorted(
            [f"{first.batch_id}.series.json", f"{second.batch_id}.series.json"]
        )
        stored = json.loads(
            (games.games_folder(tmp_path) / f"{second.batch_id}.series.json").read_text("utf-8")
        )
        assert stored["seeds"] == [20, 21, 22, 23] and stored["run_id"] == second.run_id
        assert [b["batch_id"] for b in manager.list_batches()] == [
            second.batch_id,
            first.batch_id,
        ]
    finally:
        store.close()


def _wait_for_record(folder: Path, batch: BatchSimulation) -> Path:
    """The series record of an ended batch, once written: it is written after the status flips."""
    path = games.games_folder(folder) / f"{batch.batch_id}.series.json"
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        with contextlib.suppress(OSError, ValueError):
            if json.loads(path.read_text("utf-8")).get("status") == batch.status:
                return path
        time.sleep(0.05)
    raise AssertionError(f"series record of {batch.batch_id} not written")


def _unlink_when_free(path: Path) -> None:
    """Windows refuses to delete a file another thread still holds open (WinError 32)."""
    deadline = time.monotonic() + 5.0
    while True:
        try:
            path.unlink()
            return
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.05)


def test_a_saved_series_of_the_same_second_is_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a restart the manager is empty: the saved run row and record still hold the id."""
    _freeze_second(monkeypatch)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        first = _start(SimulationBatchManager(), store, tmp_path, rev_id, 10)
        _wait(first)
        before = store.connection.execute("SELECT * FROM simulation_run").fetchall()
        record = _wait_for_record(tmp_path, first)
        record_before = record.read_text("utf-8")

        later = _start(SimulationBatchManager(), store, tmp_path, rev_id, 20)  # fresh manager
        _wait(later)
        _wait_for_record(tmp_path, later)
        assert later.batch_id == f"{first.batch_id}-2"
        assert record.read_text("utf-8") == record_before
        old_row = store.connection.execute(
            "SELECT * FROM simulation_run WHERE run_id = ?", (first.run_id,)
        ).fetchone()
        assert tuple(old_row) == tuple(before[0])  # untouched: no rename, no rewrite

        # only the series record exists (the run row was lost): the id is still taken
        store.connection.execute("DELETE FROM simulation_card WHERE run_id = ?", (first.run_id,))
        store.connection.execute("DELETE FROM simulation_run WHERE run_id = ?", (first.run_id,))
        store.connection.commit()
        again = _start(SimulationBatchManager(), store, tmp_path, rev_id, 30)
        _wait(again)
        assert again.batch_id == f"{first.batch_id}-3"

        # only the run row exists (the record file was lost): the id is still taken
        _unlink_when_free(_wait_for_record(tmp_path, again))
        row_only = _start(SimulationBatchManager(), store, tmp_path, rev_id, 40)
        _wait(row_only)
        assert row_only.batch_id == f"{first.batch_id}-4"
    finally:
        store.close()


def test_a_taken_batch_id_is_refused_and_nothing_is_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_second(monkeypatch)
    monkeypatch.setattr(simulations_module, "BATCH_ID_ATTEMPTS", 2)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        manager = SimulationBatchManager()
        for base in (10, 20):
            started = _start(manager, store, tmp_path, rev_id, base)
            _wait(started)
            # the record is written after the status flips: wait for it before the snapshot
            _wait_for_record(tmp_path, started)
        records = {
            p.name: p.read_text("utf-8") for p in games.games_folder(tmp_path).glob("*.series.json")
        }
        rows = [tuple(r) for r in store.connection.execute("SELECT * FROM simulation_run")]
        with pytest.raises(RuntimeError, match="no series was started"):
            _start(manager, store, tmp_path, rev_id, 30)
        assert len(manager.list_batches()) == 2  # the refused start left no batch behind
        assert records == {
            p.name: p.read_text("utf-8") for p in games.games_folder(tmp_path).glob("*.series.json")
        }
        assert rows == [tuple(r) for r in store.connection.execute("SELECT * FROM simulation_run")]
    finally:
        store.close()


def test_a_new_second_keeps_the_plain_id_and_resume_reads_the_stored_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Equivalence: ids of other seconds are unchanged; resume takes the saved id, never a new one."""
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        manager = SimulationBatchManager()
        clock = {"now": FROZEN_SECOND}
        monkeypatch.setattr(
            simulations_module, "time", types.SimpleNamespace(time=lambda: clock["now"])
        )
        first = _start(manager, store, tmp_path, rev_id, 10)
        clock["now"] += 1
        second = _start(manager, store, tmp_path, rev_id, 20)
        _wait(first)
        _wait(second)
        assert (first.batch_id, second.batch_id) == (
            "batch-1800000000-chulane",
            "batch-1800000001-chulane",
        )
        # a series that collided in its second keeps its suffixed id when read back from disk
        clock["now"] = FROZEN_SECOND
        third = _start(manager, store, tmp_path, rev_id, 30)
        _wait(third)
        assert third.batch_id == "batch-1800000000-chulane-2"
        _wait_for_record(tmp_path, third)  # the record is written after the status flips
        resumed = BatchSimulation.from_saved_series(
            tmp_path, third.batch_id, chunk_runner=_cards_runner
        )
        assert resumed.batch_id == third.batch_id and resumed.seeds == [30, 31, 32, 33]
    finally:
        store.close()


def test_parallel_starts_in_one_second_all_get_their_own_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_second(monkeypatch)
    in_use = simulations_module.batch_id_in_use

    def slow_in_use(store: StudioStore, folder: Path, batch_id: str) -> bool:
        taken = in_use(store, folder, batch_id)
        time.sleep(0.02)  # widen the window between choosing an id and registering it
        return taken

    monkeypatch.setattr(simulations_module, "batch_id_in_use", slow_in_use)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        manager = SimulationBatchManager()
        ids: list[str] = []
        errors: list[str] = []
        gate = threading.Barrier(8)

        def go(base: int) -> None:
            gate.wait()
            own_store = StudioStore.open(
                tmp_path
            )  # one store per request thread, as the route does
            try:
                ids.append(_start(manager, own_store, tmp_path, rev_id, base).batch_id)
            except Exception as exc:  # reported below, never swallowed
                errors.append(repr(exc))
            finally:
                own_store.close()

        threads = [threading.Thread(target=go, args=(100 * i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        assert errors == []
        assert len(ids) == 8 and len(set(ids)) == 8
        for batch in manager.list_batches():
            deadline = time.monotonic() + 10
            while batch["status"] in {"pending", "running"} and time.monotonic() < deadline:
                time.sleep(0.05)
                batch = next(
                    b for b in manager.list_batches() if b["batch_id"] == batch["batch_id"]
                )
    finally:
        store.close()


# --- #1707 (rest): the id is also unique across processes -----------------------------------


def _hold_runner(release: threading.Event) -> object:
    """A chunk runner that keeps its series running until ``release`` is set."""

    def run(seeds: Sequence[int]) -> Iterator[GameSummary]:
        assert release.wait(10), "the series was never released"
        yield from _cards_runner(seeds)

    return run


def _start_held(
    manager: SimulationBatchManager,
    store: StudioStore,
    folder: Path,
    rev_id: str,
    base: int,
    release: threading.Event,
) -> BatchSimulation:
    return manager.start_batch(
        store,
        folder,
        revision_id=rev_id,
        pod="precon",
        games_count=4,
        base_seed=base,
        chunk_runner=_hold_runner(release),  # type: ignore[arg-type]
    )


def _reservations(folder: Path) -> list[str]:
    return sorted(p.name for p in games.games_folder(folder).glob("*.reserve"))


def test_two_managers_in_one_second_while_the_first_still_runs_get_two_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A CLI ``simulate`` has its own manager: a running series has no run row and no record yet."""
    _freeze_second(monkeypatch)
    release = threading.Event()
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        server = _start_held(SimulationBatchManager(), store, tmp_path, rev_id, 10, release)
        assert server.status in {"pending", "running"}  # no run row, no record: only in memory
        assert store.connection.execute("SELECT COUNT(*) FROM simulation_run").fetchone()[0] == 0
        assert _reservations(tmp_path) == [f"{server.batch_id}.reserve"]
        cli = _start_held(SimulationBatchManager(), store, tmp_path, rev_id, 20, release)
        assert (server.batch_id, cli.batch_id) == (
            "batch-1800000000-chulane",
            "batch-1800000000-chulane-2",
        )
        release.set()
        _wait(server)
        _wait(cli)
        _wait_for_record(tmp_path, server)
        _wait_for_record(tmp_path, cli)
        assert server.status == "completed" and cli.status == "completed"
        rows = store.connection.execute(
            "SELECT run_id, seeds FROM simulation_run ORDER BY run_id"
        ).fetchall()
        assert {r["run_id"]: json.loads(r["seeds"]) for r in rows} == {
            server.run_id: [10, 11, 12, 13],
            cli.run_id: [20, 21, 22, 23],
        }
        assert _reservations(tmp_path) == []  # released when the series ended
    finally:
        release.set()
        store.close()


def test_a_reservation_of_another_process_is_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The claim file of a running series elsewhere holds its id; a start walks on to the next."""
    from commander_lab.studio import series_reservation

    _freeze_second(monkeypatch)
    folder = games.games_folder(tmp_path)
    plain = "batch-1800000000-chulane"
    assert series_reservation.try_reserve(folder, plain)  # "the other process"
    held = (folder / f"{plain}.reserve").read_text("utf-8")
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        batch = _start(SimulationBatchManager(), store, tmp_path, rev_id, 10)
        _wait(batch)
        _wait_for_record(tmp_path, batch)
        assert batch.batch_id == f"{plain}-2"
        assert (folder / f"{plain}.reserve").read_text("utf-8") == held  # untouched
        assert _reservations(tmp_path) == [f"{plain}.reserve"]  # only the other one's remains
    finally:
        store.close()


def test_a_stale_reservation_is_reaped_and_a_fresh_one_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import series_reservation

    folder = games.games_folder(tmp_path)
    old, fresh = folder / "batch-1-old.reserve", folder / "batch-2-fresh.reserve"
    for path in (old, fresh):
        path.write_text("{}", encoding="utf-8")
    now = time.time()
    os.utime(old, (now - series_reservation.STALE_AFTER_SECONDS - 60,) * 2)
    os.utime(fresh, (now - series_reservation.STALE_AFTER_SECONDS + 600,) * 2)
    assert series_reservation.reap_stale(folder) == ["batch-1-old"]
    assert not old.exists() and fresh.exists()
    # a reservation that is not reaped yet still refuses; the reaped id can be claimed again
    assert not series_reservation.try_reserve(folder, "batch-2-fresh")
    assert series_reservation.try_reserve(folder, "batch-1-old")
    series_reservation.release(folder, "batch-1-old")
    series_reservation.release(folder, "batch-1-old")  # twice is fine


def test_start_batch_reaps_a_stale_reservation_of_a_killed_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_second(monkeypatch)
    folder = games.games_folder(tmp_path)
    leftover = folder / "batch-1-killed.reserve"
    leftover.write_text("{}", encoding="utf-8")
    os.utime(leftover, (1.0, 1.0))
    store = StudioStore.open(tmp_path)
    try:
        batch = _start(SimulationBatchManager(), store, tmp_path, _seed_test_deck(store), 10)
        _wait(batch)
        assert not leftover.exists()
    finally:
        store.close()


def test_a_start_that_fails_after_the_claim_gives_the_claim_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_second(monkeypatch)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)

        def broken_thread(*_args: object, **_kwargs: object) -> object:
            raise RuntimeError("no thread")

        monkeypatch.setattr(simulations_module.threading, "Thread", broken_thread)
        manager = SimulationBatchManager()
        with pytest.raises(RuntimeError, match="no thread"):
            _start(manager, store, tmp_path, rev_id, 10)
        assert _reservations(tmp_path) == []
        assert manager.list_batches() == []
    finally:
        store.close()


def test_a_start_that_fails_while_building_the_batch_gives_the_claim_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_second(monkeypatch)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)

        def broken_batch(*_args: object, **_kwargs: object) -> object:
            raise ValueError("cannot build")

        monkeypatch.setattr(simulations_module, "BatchSimulation", broken_batch)
        manager = SimulationBatchManager()
        with pytest.raises(ValueError, match="cannot build"):
            _start(manager, store, tmp_path, rev_id, 10)
        assert _reservations(tmp_path) == [] and manager.list_batches() == []
    finally:
        store.close()


def test_a_denied_create_is_a_taken_id_only_when_the_file_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows answers an exclusive create on an existing (or delete-pending) file with a denial."""
    from commander_lab.studio import series_reservation

    def denied(*_args: object, **_kwargs: object) -> int:
        raise PermissionError("denied")

    monkeypatch.setattr(series_reservation.os, "open", denied)
    (tmp_path / "there.reserve").write_text("{}", encoding="utf-8")
    assert series_reservation.try_reserve(tmp_path, "there") is False
    with pytest.raises(PermissionError):  # a real permission problem is not hidden as "taken"
        series_reservation.try_reserve(tmp_path, "absent")


def test_a_failed_and_a_cancelled_series_release_their_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_second(monkeypatch)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)

        def failing(seeds: Sequence[int]) -> Iterator[GameSummary]:
            raise ValueError("engine down")
            yield  # pragma: no cover

        manager = SimulationBatchManager()
        failed = manager.start_batch(
            store, tmp_path, revision_id=rev_id, games_count=2, chunk_runner=failing
        )
        _wait(failed)
        deadline = time.monotonic() + 5
        while _reservations(tmp_path) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert _reservations(tmp_path) == []
    finally:
        store.close()


def test_the_id_choice_and_the_batch_entry_share_one_lock_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check, the claim and the entry in ``_batches`` run under the manager lock (#1707)."""
    from commander_lab.studio import series_reservation

    _freeze_second(monkeypatch)
    manager = SimulationBatchManager()
    seen: list[tuple[str, bool]] = []
    in_use = simulations_module.batch_id_in_use
    reserve = series_reservation.try_reserve

    def spy_in_use(store: StudioStore, folder: Path, batch_id: str) -> bool:
        seen.append(("check", manager._lock.locked()))
        return in_use(store, folder, batch_id)

    def spy_reserve(folder: Path, series_id: str, **kwargs: object) -> bool:
        seen.append(("claim", manager._lock.locked()))
        return reserve(folder, series_id, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(simulations_module, "batch_id_in_use", spy_in_use)
    monkeypatch.setattr(series_reservation, "try_reserve", spy_reserve)
    store = StudioStore.open(tmp_path)
    try:
        batch = _start(manager, store, tmp_path, _seed_test_deck(store), 10)
        _wait(batch)
        assert seen == [("check", True), ("claim", True), ("check", True)]  # re-check after claim
        assert manager._batches[batch.batch_id] is batch
    finally:
        store.close()


_PROBE = r"""
import sys, time, types, json
from pathlib import Path
from commander_lab.studio import simulations
from commander_lab.studio.simulations import GameSummary, SimulationBatchManager
from commander_lab.studio.store import StudioStore

folder, rev_id, name, other = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
simulations.time = types.SimpleNamespace(time=lambda: 1_800_000_000.0)  # the same second
(folder / f"{name}.ready").write_text("1")
deadline = time.monotonic() + 30
while not (folder / "go").exists():  # start together
    assert time.monotonic() < deadline
    time.sleep(0.01)

def runner(seeds):
    # keep this series running until the other process has started its own: no row, no record yet
    deadline = time.monotonic() + 30
    while not (folder / f"{other}.started").exists():
        assert time.monotonic() < deadline
        time.sleep(0.01)
    for seed in seeds:
        yield GameSummary(game_id=f"{name}-{seed}", seed=seed, status="finished",
                          winner_seats=[0], rounds=5)

store = StudioStore.open(folder)
batch = SimulationBatchManager().start_batch(
    store, folder, revision_id=rev_id, games_count=2,
    base_seed=100 if name == "a" else 200, chunk_runner=runner)
(folder / f"{name}.started").write_text(batch.batch_id)
deadline = time.monotonic() + 30
while batch.status in {"pending", "running"} and time.monotonic() < deadline:
    time.sleep(0.02)
deadline = time.monotonic() + 30
while batch.run_id is None and time.monotonic() < deadline:
    time.sleep(0.02)
# the status flips before the record is written and the id claim is given back: wait for the thread
done = batch.worker_done.wait(30)
store.close()
print(json.dumps({"batch_id": batch.batch_id, "status": batch.status, "done": done}))
"""


def test_two_processes_in_one_second_with_one_deck_get_two_run_rows(
    tmp_path: Path, subprocess_env: dict[str, str]
) -> None:
    """The real probe: two interpreters, one data folder, one frozen second, one deck slug."""
    folder = tmp_path / "data"
    store = StudioStore.open(folder)
    try:
        rev_id = _seed_test_deck(store)
    finally:
        store.close()
    games.games_folder(folder)
    processes = {
        name: subprocess.Popen(
            [sys.executable, "-c", _PROBE, str(folder), rev_id, name, other],
            env=subprocess_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for name, other in (("a", "b"), ("b", "a"))
    }
    try:
        deadline = time.monotonic() + 30
        while not all((folder / f"{n}.ready").exists() for n in processes):
            assert time.monotonic() < deadline, "the probe processes did not come up"
            time.sleep(0.02)
        (folder / "go").write_text("1")
        results = {}
        for name, process in processes.items():
            out, err = process.communicate(timeout=60)
            assert process.returncode == 0, err
            results[name] = json.loads(out)
    finally:
        for process in processes.values():
            if process.poll() is None:
                process.kill()
    assert {r["status"] for r in results.values()} == {"completed"}
    assert all(r["done"] for r in results.values())
    ids = {r["batch_id"] for r in results.values()}
    assert len(ids) == 2  # n=2 processes, n=2 distinct ids
    assert ids == {"batch-1800000000-chulane", "batch-1800000000-chulane-2"}
    reread = StudioStore.open(folder)
    try:
        rows = reread.connection.execute("SELECT run_id, seeds FROM simulation_run").fetchall()
    finally:
        reread.close()
    assert sorted(json.loads(r["seeds"])[0] for r in rows) == [100, 200]  # two rows, none lost
    assert sorted(r["run_id"] for r in rows) == sorted(f"batch-{i}" for i in ids)
    deadline = time.monotonic() + 10.0  # the release may trail the process exit on a slow runner
    while _reservations(folder) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert _reservations(folder) == []


# --- CLI: exhausted ids end in a clear German message, never a traceback ---------------------


def _simulate_argv(folder: Path, rev_id: str) -> list[str]:
    return ["--data", str(folder), "simulate", "--revision", rev_id, "--count", "2"]


def test_simulate_cli_reports_exhausted_ids_in_german_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    _freeze_second(monkeypatch)
    monkeypatch.setattr(simulations_module, "BATCH_ID_ATTEMPTS", 2)
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        manager = SimulationBatchManager()
        for base in (10, 20):
            batch = _start(manager, store, tmp_path, rev_id, base)
            _wait(batch)
            _wait_for_record(tmp_path, batch)
    finally:
        store.close()
    rows_before = StudioStore.open(tmp_path)
    try:
        count = rows_before.connection.execute("SELECT COUNT(*) FROM simulation_run").fetchone()[0]
    finally:
        rows_before.close()
    # the CLI asks for an engine before it picks an id: a stand-in that never plays a game
    stand_in = SeriesEngine(
        command=("engine",), jvm_flags=(), games_per_jvm=1, serial_gc=False, appcds=False
    )
    monkeypatch.setattr(simulations_module, "series_engine", lambda *_a, **_k: stand_in)
    rc = studio_main(_simulate_argv(tmp_path, rev_id))
    captured = capsys.readouterr()
    assert rc == 2
    assert "Keine freie Serien-Kennung" in captured.err
    assert "batch-1800000000-chulane" in captured.err  # names the id that was asked for
    assert "nichts überschrieben" in captured.err
    assert "Traceback" not in captured.err and captured.out == ""
    after = StudioStore.open(tmp_path)
    try:
        assert (
            after.connection.execute("SELECT COUNT(*) FROM simulation_run").fetchone()[0] == count
        )
    finally:
        after.close()
    assert _reservations(tmp_path) == []


# --- cmp-<second> of compare-decks (#1707) ---------------------------------------------------


def test_compare_decks_ids_of_one_second_are_claimed_and_never_shared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two compare-decks in one second shared ``cmp-<second>`` and so the same game log names."""
    from commander_lab.studio import __main__ as studio_main
    from commander_lab.studio import series_reservation

    folder = games.games_folder(tmp_path)
    first = studio_main._claim_compare_id(tmp_path, "cmp-1800000000")
    second = studio_main._claim_compare_id(tmp_path, "cmp-1800000000")  # first still running
    assert (first, second) == ("cmp-1800000000", "cmp-1800000000-2")
    series_reservation.release(folder, first)
    series_reservation.release(folder, second)
    # recorded game logs and a series folder hold their id as well, claim or no claim
    (folder / "cmp-1800000000-base-s1000-t0.jsonl").write_text("{}\n", encoding="utf-8")
    (folder / "series" / "cmp-1800000000-2").mkdir(parents=True)
    assert studio_main._claim_compare_id(tmp_path, "cmp-1800000000") == "cmp-1800000000-3"
    series_reservation.release(folder, "cmp-1800000000-3")
    # an explicit --series-id is the caller's choice and is not touched here
    assert _reservations(tmp_path) == []


def _stub_compare(
    monkeypatch: pytest.MonkeyPatch,
    runs: list[str],
    *,
    fail: bool = False,
    claimed: bool = True,
    plays: bool = False,
) -> list[str]:
    """Replace the engine side of compare-decks; ``runs`` collects the series id of each run."""
    from commander_lab.engine.rules import project
    from commander_lab.studio import __main__ as studio_main
    from commander_lab.studio import paired_comparison, paired_series

    def snapshot(path: Path) -> object:
        return types.SimpleNamespace(deck_id=Path(path).stem)

    def align(_base: object, variant: object, _snap: object, path: Path) -> tuple[object, object]:
        path.write_text("{}\n", encoding="utf-8")
        return variant, types.SimpleNamespace(model_dump=dict)

    def run(**kwargs: object) -> dict[str, object]:
        execution = kwargs["execution"]
        assert isinstance(execution, dict)
        runs.append(str(execution["series_id"]))
        held = [f"{runs[-1]}.reserve"] if claimed else []
        assert _reservations(Path(str(execution["games_dir"])).parent) == held
        if plays:
            log = Path(str(execution["games_dir"])) / f"{runs[-1]}-base-s1-t0.jsonl"
            log.write_text("{}\n", encoding="utf-8")
        if fail:
            raise ValueError("stand-in failure")
        return {}

    monkeypatch.setattr(project, "load_rules_deck_snapshot", snapshot)
    monkeypatch.setattr(studio_main, "_deck_payload", lambda _path: {})
    monkeypatch.setattr(paired_series, "align_variant_file", align)
    monkeypatch.setattr(studio_main, "series_engine", lambda *_a, **_k: None)
    monkeypatch.setattr(paired_comparison, "recorded_game_player", lambda *_a, **_k: None)
    monkeypatch.setattr(paired_comparison, "run_comparison_series", run)
    monkeypatch.setattr(paired_comparison, "format_comparison", lambda _result: "ok")
    monkeypatch.setattr(time, "time", lambda: FROZEN_SECOND)
    return runs


def _compare_argv(folder: Path) -> list[str]:
    argv = ["--data", str(folder), "compare-decks", "--base-deck", "base", "--variant-deck", "var"]
    for index in range(3):
        argv += ["--opponent", f"opp{index}"]
    return argv


def test_compare_decks_holds_its_id_while_it_runs_and_releases_it_at_the_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    runs: list[str] = []
    _stub_compare(monkeypatch, runs)
    assert studio_main(_compare_argv(tmp_path)) == 0
    assert runs == ["cmp-1800000000"]  # the stand-in asserted the claim file exists while running
    assert _reservations(tmp_path) == []
    capsys.readouterr()


def test_compare_decks_with_an_explicit_series_id_makes_no_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    runs: list[str] = []
    _stub_compare(monkeypatch, runs, claimed=False)  # the stand-in checks: no claim file
    assert studio_main([*_compare_argv(tmp_path), "--series-id", "mine"]) == 0
    assert runs == ["mine"] and _reservations(tmp_path) == []


def test_compare_decks_releases_its_id_when_the_run_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    runs: list[str] = []
    _stub_compare(monkeypatch, runs, fail=True)
    assert studio_main(_compare_argv(tmp_path)) == 2
    assert "refused: stand-in failure" in capsys.readouterr().err
    assert _reservations(tmp_path) == []
    # the aligned copy of the variant goes with the refused run
    assert list((games.games_folder(tmp_path) / "paired_decks").iterdir()) == []


def test_compare_decks_writes_only_into_a_new_folder_of_its_own_series_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    runs: list[str] = []
    _stub_compare(monkeypatch, runs, claimed=False)
    data = tmp_path / "data"
    assert studio_main([*_compare_argv(data), "--series-id", "../../../escaped"]) == 2
    assert "invalid series_id" in capsys.readouterr().err
    assert not (tmp_path / "escaped").exists()
    taken = games.games_folder(data) / "paired_decks" / "studio-series"
    taken.mkdir(parents=True)
    (taken / "variant-var.json").write_text("mine", encoding="utf-8")
    assert studio_main([*_compare_argv(data), "--series-id", "studio-series"]) == 2
    assert "already has recorded decks" in capsys.readouterr().err
    assert (taken / "variant-var.json").read_text(encoding="utf-8") == "mine"
    assert runs == []


def _chulane_file(path: Path, deck_id: str, cards: list[str]) -> None:
    path.write_text(
        json.dumps(
            {
                "deck_id": deck_id,
                "name": deck_id,
                "commander": {"commanders": ["Chulane, Teller of Tales"]},
                "cards": [{"oracle_name": name, "quantity": 1, "zone": "main"} for name in cards]
                + [{"oracle_name": "Forest", "quantity": 99 - len(cards), "zone": "main"}],
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("base_id", "neutral"), [("custom/chulane", True), ("custom/chulane-old", False)]
)
def test_compare_decks_plays_both_arms_with_the_same_guide_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    base_id: str,
    neutral: bool,
) -> None:
    """Only ``custom/chulane`` names the handwritten guide, a renamed variant does not."""
    from commander_lab.agents import derive_deck_plan
    from commander_lab.engine.rules.project import load_rules_deck_snapshot
    from commander_lab.studio import __main__ as studio_main
    from commander_lab.studio import paired_comparison

    seen: dict[str, object] = {}

    def player(_folder: object, **kwargs: object) -> None:
        seen.update(kwargs)

    def run(**kwargs: object) -> dict[str, object]:
        seen["run"] = kwargs
        return {}

    monkeypatch.setattr(studio_main, "series_engine", lambda *_a, **_k: None)
    monkeypatch.setattr(paired_comparison, "recorded_game_player", player)
    monkeypatch.setattr(paired_comparison, "run_comparison_series", run)
    monkeypatch.setattr(paired_comparison, "format_comparison", lambda _result: "ok")
    shared = ["Koma, Cosmos Serpent", "Tatyova, Benthic Druid"]
    base_file, variant_file = tmp_path / "base.json", tmp_path / "var.json"
    _chulane_file(base_file, base_id, [*shared, "Rampaging Baloths"])
    _chulane_file(variant_file, "custom/chulane-v1", [*shared, "Sol Ring"])
    before = base_file.read_text(encoding="utf-8")
    argv = ["--data", str(tmp_path / "data"), "compare-decks"]
    argv += ["--base-deck", str(base_file), "--variant-deck", str(variant_file)]
    argv += ["--series-id", "guides", "--workers", "1", "--games-per-jvm", "1"]
    for index in range(3):
        _chulane_file(tmp_path / f"opp{index}.json", f"opp/{index}", [])
        argv += ["--opponent", str(tmp_path / f"opp{index}.json")]

    assert studio_main.main(argv) == 0

    run_kwargs = seen["run"]
    assert isinstance(run_kwargs, dict)
    expected = (
        (f"{base_id}--base", "custom/chulane-v1--variant")
        if neutral
        else (base_id, "custom/chulane-v1")
    )
    assert (run_kwargs["base_deck_id"], run_kwargs["variant_deck_id"]) == expected
    assert run_kwargs["execution"]["neutral_deck_ids"] is neutral
    assert ("different deck guides" in capsys.readouterr().err) is neutral
    paths = seen["paths_by_deck_id"]
    assert isinstance(paths, dict)
    # the files the engine plays carry the same ids, and their plans have the same basis
    played = [load_rules_deck_snapshot(paths[deck_id]) for deck_id in expected]
    assert [deck.deck_id for deck in played] == list(expected)
    assert len({derive_deck_plan(deck).focus for deck in played}) == 1
    assert base_file.read_text(encoding="utf-8") == before


def test_compare_decks_refuses_an_opponent_that_carries_a_neutral_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio import __main__ as studio_main
    from commander_lab.studio import paired_comparison

    monkeypatch.setattr(studio_main, "series_engine", lambda *_a, **_k: None)
    monkeypatch.setattr(paired_comparison, "run_comparison_series", lambda **_k: pytest.fail())
    argv = ["--data", str(tmp_path / "data"), "compare-decks", "--series-id", "clash"]
    ids = ["custom/chulane", "custom/chulane-v1", "custom/chulane--base", "opp/1", "opp/2"]
    options = ["--base-deck", "--variant-deck", "--opponent", "--opponent", "--opponent"]
    for index, (option, deck_id) in enumerate(zip(options, ids, strict=True)):
        _chulane_file(tmp_path / f"{index}.json", deck_id, [])
        argv += [option, str(tmp_path / f"{index}.json")]
    assert studio_main.main(argv) == 2
    assert "distinct deck ids" in capsys.readouterr().err
    assert not (games.games_folder(tmp_path / "data") / "paired_decks" / "clash").exists()


def test_neutral_ids_are_needed_for_equal_ids_and_for_one_sided_guides() -> None:
    from commander_lab.studio.paired_series import arms_need_neutral_ids

    assert arms_need_neutral_ids("chulane-b2", "chulane-b2")
    assert arms_need_neutral_ids("custom/chulane", "custom/chulane-v3")
    assert arms_need_neutral_ids("repo-x", "chulane")  # a Studio id that names the guide file
    assert arms_need_neutral_ids("custom/chulane", "custom/rogshai")
    assert not arms_need_neutral_ids("custom/chulane-b36", "custom/chulane-v40")


def test_a_run_refused_after_games_keeps_its_decks_and_its_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    runs: list[str] = []
    _stub_compare(monkeypatch, runs, fail=True, claimed=False, plays=True)
    argv = [*_compare_argv(tmp_path), "--series-id", "mine"]
    assert studio_main(argv) == 2
    decks = games.games_folder(tmp_path) / "paired_decks" / "mine"
    assert (decks / "variant-var.json").exists()  # the played deck stays beside its game log
    assert studio_main(argv) == 2 and runs == ["mine"]  # never overwritten by a second run
    assert "already has recorded games" in capsys.readouterr().err


def test_a_non_value_error_cleans_decks_only_before_games_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import paired_comparison
    from commander_lab.studio.__main__ import main as studio_main

    def fail_before_games(**_kwargs: object) -> dict[str, object]:
        raise RuntimeError("boom before games")

    _stub_compare(monkeypatch, [], claimed=False)
    monkeypatch.setattr(paired_comparison, "run_comparison_series", fail_before_games)
    with pytest.raises(RuntimeError, match="boom before games"):
        studio_main([*_compare_argv(tmp_path), "--series-id", "clean-me"])
    assert not (games.games_folder(tmp_path) / "paired_decks" / "clean-me").exists()

    def fail_after_games(**kwargs: object) -> dict[str, object]:
        execution = kwargs["execution"]
        assert isinstance(execution, dict)
        log = Path(str(execution["games_dir"])) / f"{execution['series_id']}-base-s1-t0.jsonl"
        log.write_text("{}\n", encoding="utf-8")
        raise RuntimeError("boom after games")

    monkeypatch.setattr(paired_comparison, "run_comparison_series", fail_after_games)
    with pytest.raises(RuntimeError, match="boom after games"):
        studio_main([*_compare_argv(tmp_path), "--series-id", "keep-me"])
    assert (games.games_folder(tmp_path) / "paired_decks" / "keep-me" / "variant-var.json").exists()


def test_compare_decks_reports_exhausted_ids_in_german(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio import series_reservation
    from commander_lab.studio.__main__ import main as studio_main

    runs: list[str] = []
    _stub_compare(monkeypatch, runs)
    monkeypatch.setattr(simulations_module, "BATCH_ID_ATTEMPTS", 2)
    folder = games.games_folder(tmp_path)
    for taken in ("cmp-1800000000", "cmp-1800000000-2"):
        assert series_reservation.try_reserve(folder, taken)  # held by other processes
    assert studio_main(_compare_argv(tmp_path)) == 2
    err = capsys.readouterr().err
    assert "Keine freie Serien-Kennung" in err and "Traceback" not in err
    assert "cmp-1800000000" in err  # names the id that was asked for
    assert runs == []
    assert _reservations(tmp_path) == ["cmp-1800000000-2.reserve", "cmp-1800000000.reserve"]


# --- review round of #1730: re-check after the claim, worker end, vanishing files -------------


def test_the_stale_age_of_a_reservation_is_24_hours() -> None:
    from commander_lab.studio import series_reservation

    assert series_reservation.STALE_AFTER_SECONDS == 24 * 3600.0


def test_a_create_denied_for_a_vanishing_file_is_asked_once_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows denies a create while another process deletes the file; a moment later it is free."""
    from commander_lab.studio import series_reservation

    real_open = os.open
    calls: list[int] = []

    def flaky(*args: object, **kwargs: object) -> int:
        calls.append(1)
        if len(calls) == 1:
            raise PermissionError("delete pending")
        return real_open(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(series_reservation.os, "open", flaky)
    assert series_reservation.try_reserve(tmp_path, "vanishing") is True
    assert len(calls) == 2 and (tmp_path / "vanishing.reserve").is_file()


def test_a_series_that_ends_between_check_and_claim_keeps_its_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other process wrote its record and gave its claim back after our check: id is taken."""
    _freeze_second(monkeypatch)
    plain = "batch-1800000000-chulane"
    in_use = simulations_module.batch_id_in_use
    calls: list[str] = []

    def finishing(store: StudioStore, folder: Path, batch_id: str) -> bool:
        taken = in_use(store, folder, batch_id)
        calls.append(batch_id)
        if len(calls) == 1:  # the other series ends right after this answer ("not taken")
            (games.games_folder(folder) / f"{batch_id}.series.json").write_text("{}", "utf-8")
        return taken

    monkeypatch.setattr(simulations_module, "batch_id_in_use", finishing)
    store = StudioStore.open(tmp_path)
    try:
        batch = _start(SimulationBatchManager(), store, tmp_path, _seed_test_deck(store), 10)
        _wait(batch)
        _wait_for_record(tmp_path, batch)
        assert calls[:3] == [plain, plain, f"{plain}-2"]  # check, re-check after claim, next id
        assert batch.batch_id == f"{plain}-2"
        assert (games.games_folder(tmp_path) / f"{plain}.series.json").read_text("utf-8") == "{}"
        assert _reservations(tmp_path) == []  # the claim on the taken id was given back
    finally:
        store.close()


def test_compare_decks_id_that_gets_a_log_between_check_and_claim_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import __main__ as studio_main
    from commander_lab.studio import series_reservation

    folder = games.games_folder(tmp_path)
    real = os.open
    first = []

    def other_finished_first(*args: object, **kwargs: object) -> int:
        if not first:  # the other run's logs appear and its claim is gone just before our claim
            first.append(1)
            (folder / "cmp-1800000000-base-s1000-t0.jsonl").write_text("{}\n", encoding="utf-8")
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(series_reservation.os, "open", other_finished_first)
    assert studio_main._claim_compare_id(tmp_path, "cmp-1800000000") == "cmp-1800000000-2"
    assert _reservations(tmp_path) == ["cmp-1800000000-2.reserve"]  # nothing left on the base id


def test_compare_decks_reaps_a_stale_reservation_of_a_killed_run(tmp_path: Path) -> None:
    from commander_lab.studio import __main__ as studio_main

    folder = games.games_folder(tmp_path)
    leftover = folder / "cmp-1-killed.reserve"
    leftover.write_text("{}", encoding="utf-8")
    os.utime(leftover, (1.0, 1.0))
    claimed = studio_main._claim_compare_id(tmp_path, "cmp-1800000000")
    assert not leftover.exists() and claimed == "cmp-1800000000"


def test_a_failure_before_the_games_start_still_releases_the_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The deck hash is read at the top of the worker: its failure ends the series, not the claim."""
    _freeze_second(monkeypatch)

    def broken(_path: Path) -> str:
        raise OSError("deck file vanished")

    monkeypatch.setattr(play, "snapshot_deck_hash", broken)
    store = StudioStore.open(tmp_path)
    try:
        batch = _start(SimulationBatchManager(), store, tmp_path, _seed_test_deck(store), 10)
        assert batch.worker_done.wait(10)
        assert batch.status == "failed" and "deck file vanished" in str(batch.error)
        assert _reservations(tmp_path) == []
    finally:
        store.close()


def test_the_worker_is_done_only_after_the_record_is_written_and_the_claim_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A CLI that ends its process on status alone would leave a claim and no record behind."""
    from commander_lab.studio import series_reservation

    _freeze_second(monkeypatch)
    manager = SimulationBatchManager()
    done_at_release: list[bool] = []
    release = series_reservation.release

    def spy(folder: Path, series_id: str) -> None:
        done_at_release.append(manager._batches[series_id].worker_done.is_set())
        release(folder, series_id)

    monkeypatch.setattr(series_reservation, "release", spy)
    store = StudioStore.open(tmp_path)
    try:
        batch = _start(manager, store, tmp_path, _seed_test_deck(store), 10)
        assert batch.worker_done.wait(10)
        assert done_at_release == [False]  # the claim went before "done", not after
        assert (games.games_folder(tmp_path) / f"{batch.batch_id}.series.json").is_file()
        assert _reservations(tmp_path) == []
    finally:
        store.close()


def test_resuming_a_series_with_nothing_left_is_done_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No worker thread runs then; a CLI waiting for the worker must not wait for nothing."""
    _freeze_second(monkeypatch)
    store = StudioStore.open(tmp_path)
    try:
        first = _start(SimulationBatchManager(), store, tmp_path, _seed_test_deck(store), 10)
        assert first.worker_done.wait(10)
        for seed in first.seeds:  # every game of the series has a finished log
            (games.games_folder(tmp_path) / f"batch-{first.batch_id}-s{seed}.jsonl").write_text(
                "{}"
            )

        def finished(_folder: Path, game_id: str, **_kwargs: object) -> GameSummary:
            return GameSummary(
                game_id=game_id, seed=int(game_id.rsplit("-s", 1)[1]), status="finished"
            )

        monkeypatch.setattr(simulations_module, "extract_game_log_telemetry", finished)
        resumed = SimulationBatchManager().resume_batch(
            store, tmp_path, batch_id=first.batch_id, chunk_runner=_cards_runner
        )
        assert resumed.status == "completed" and resumed.worker_done.is_set()
    finally:
        store.close()


def test_simulate_cli_waits_for_the_worker_thread_before_it_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The status flips before the record and the claim: the CLI must not exit on the status."""
    from commander_lab.studio.__main__ import main as studio_main

    order: list[str] = []

    class SlowEnd:
        status = "completed"  # visible while the thread still writes its record
        worker_done = threading.Event()

        def to_dict(self) -> dict[str, object]:
            order.append("printed")
            return {"status": self.status, "worker_done": self.worker_done.is_set()}

    def finish() -> None:
        time.sleep(0.3)
        order.append("worker finished")
        SlowEnd.worker_done.set()

    def fake_start(*_args: object, **_kwargs: object) -> SlowEnd:
        threading.Thread(target=finish, daemon=True).start()
        return SlowEnd()

    monkeypatch.setattr(SimulationBatchManager, "start_batch", fake_start)
    assert studio_main(_simulate_argv(tmp_path, "rev")) == 0
    assert order == ["worker finished", "printed"]
    assert json.loads(capsys.readouterr().out)["worker_done"] is True


# --- #1737: claim cleanup on error, CLI Ctrl-C/timeout, leftover failed batch files -----------


def test_claim_unless_used_releases_claim_immediately_when_in_use_raises(tmp_path: Path) -> None:
    """Punkt 1 (#1737): an SQLite error during re-check must not leave an orphaned .reserve file."""
    from commander_lab.studio import series_reservation

    folder = games.games_folder(tmp_path)
    sid = "batch-1800000000-chulane"

    def broken_in_use(_series_id: str) -> bool:
        raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        series_reservation.claim_unless_used(folder, sid, broken_in_use)

    assert _reservations(tmp_path) == []
    # Because the claim was released immediately, a subsequent caller can claim the same id
    assert series_reservation.claim_unless_used(folder, sid, lambda _s: False) is True
    assert _reservations(tmp_path) == [f"{sid}.reserve"]
    series_reservation.release(folder, sid)
    assert _reservations(tmp_path) == []


def test_simulate_cli_waits_for_worker_done_after_keyboard_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Punkt 2 (#1737): Ctrl-C calls cancel() and waits for worker_done before propagating."""
    from commander_lab.studio.__main__ import main as studio_main

    events: list[str] = []
    real_sleep = time.sleep

    class CancellableBatch:
        def __init__(self) -> None:
            self.status = "running"
            self.worker_done = threading.Event()

        def cancel(self) -> None:
            events.append("cancel")

            def _finish() -> None:
                real_sleep(0.05)
                self.status = "cancelled"
                events.append("worker_done_set")
                self.worker_done.set()

            threading.Thread(target=_finish, daemon=True).start()

    batch = CancellableBatch()
    monkeypatch.setattr(SimulationBatchManager, "start_batch", lambda *_a, **_k: batch)

    def _interrupt(_seconds: float) -> None:
        raise KeyboardInterrupt()

    monkeypatch.setattr(time, "sleep", _interrupt)

    with pytest.raises(KeyboardInterrupt):
        studio_main(_simulate_argv(tmp_path, "rev"))

    assert events == ["cancel", "worker_done_set"]
    assert batch.worker_done.is_set()
    assert capsys.readouterr().err == ""


def test_simulate_cli_handles_second_keyboard_interrupt_during_worker_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Punkt 2 (#1737): a second Ctrl-C while waiting for worker_done breaks cleanly."""
    from commander_lab.studio.__main__ import main as studio_main

    cancelled: list[bool] = []

    class SecondInterruptWait:
        def wait(self, timeout: float | None = None) -> bool:
            assert timeout == 60
            raise KeyboardInterrupt()

    class StubBatch:
        status = "running"
        worker_done = SecondInterruptWait()

        def cancel(self) -> None:
            cancelled.append(True)

    monkeypatch.setattr(SimulationBatchManager, "start_batch", lambda *_a, **_k: StubBatch())
    monkeypatch.setattr(time, "sleep", lambda _s: (_ for _ in ()).throw(KeyboardInterrupt()))

    with pytest.raises(KeyboardInterrupt):
        studio_main(_simulate_argv(tmp_path, "rev"))

    assert cancelled == [True]
    assert "abgebrochen" in capsys.readouterr().err


def test_simulate_cli_warns_and_exits_nonzero_when_worker_done_times_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Punkt 3 (#1737): wait(60) returning False must warn on stderr and exit 1, never 0."""
    from commander_lab.studio.__main__ import main as studio_main

    seen_timeouts: list[float | None] = []

    class TimedOutEvent:
        def wait(self, timeout: float | None = None) -> bool:
            seen_timeouts.append(timeout)
            return False

    class StuckEnd:
        status = "completed"
        worker_done = TimedOutEvent()

        def to_dict(self) -> dict[str, object]:
            return {"status": self.status}

    monkeypatch.setattr(SimulationBatchManager, "start_batch", lambda *_a, **_k: StuckEnd())

    rc = studio_main(_simulate_argv(tmp_path, "rev"))
    captured = capsys.readouterr()
    assert rc == 1
    assert seen_timeouts == [60]
    assert json.loads(captured.out) == {"status": "completed"}
    assert "60 s" in captured.err


def test_batch_id_in_use_detects_leftover_game_logs_and_chunk_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Punkt 6 (#1737): leftover jsonl or chunk .out files of a failed series reserve the id."""
    _freeze_second(monkeypatch)
    base_id = "batch-1800000000-chulane"
    gdir = games.games_folder(tmp_path)
    leftover_log = gdir / f"batch-{base_id}-s1000.jsonl"
    leftover_log.write_text('{"leftover": true}\n', encoding="utf-8")
    leftover_chunk = gdir / f"{base_id}-2-chunk-s1000.out"
    leftover_chunk.write_text("leftover chunk stderr\n", encoding="utf-8")

    store = StudioStore.open(tmp_path)
    try:
        assert simulations_module.batch_id_in_use(store, tmp_path, base_id) is True
        assert simulations_module.batch_id_in_use(store, tmp_path, f"{base_id}-2") is True
        assert simulations_module.batch_id_in_use(store, tmp_path, f"{base_id}-3") is False

        rev_id = _seed_test_deck(store)
        batch = _start(SimulationBatchManager(), store, tmp_path, rev_id, 1000)
        _wait(batch)
        assert batch.worker_done.wait(10)
        assert batch.batch_id == f"{base_id}-3"
        # Leftover files of the earlier failed series are untouched
        assert leftover_log.read_text(encoding="utf-8") == '{"leftover": true}\n'
        assert leftover_chunk.read_text(encoding="utf-8") == "leftover chunk stderr\n"
    finally:
        store.close()


def test_playgroup_seat_curve_reference_constant_and_table_size_gate() -> None:
    """#1527: Playgroup 4-seat reference constant (no network) and Wilson CI per seat."""
    ref = simulations_module.PLAYGROUP_SEAT_CURVE_REFERENCE
    assert ref["source"] == "Playgroup"
    assert ref["as_of"] == "2026-11-16"
    assert ref["n"] == 300240
    assert ref["table_size"] == 4
    assert ref["seats"] == [
        {"seat": 1, "win_rate_pct": 29.1},
        {"seat": 2, "win_rate_pct": 25.7},
        {"seat": 3, "win_rate_pct": 23.6},
        {"seat": 4, "win_rate_pct": 21.5},
    ]
    caveats = str(ref["caveats"]).casefold()
    for word in ("casual", "selbstangabe", "randomisiert", "unentschieden"):
        assert word in caveats

    # 4-seat curve (all starting_player_seat=0 via seed=0): Wilson CI + Playgroup 4-seat ref
    games_4 = [{"winner_seats": ws, "seed": 0} for ws in ([0], [0], [1], [2], [3], [0], [1], [0])]
    curve_4 = simulations_module.compute_seat_curve(games_4, table_size=4)
    assert curve_4["reference_comparable"] is True
    assert curve_4["table_size"] == 4
    assert curve_4["games_completed"] == 8
    assert curve_4["games_without_starting_seat"] == 0
    seats_4 = curve_4["seats"]
    assert isinstance(seats_4, list) and len(seats_4) == 4
    assert seats_4[0]["seat"] == 1
    assert seats_4[0]["wins"] == 4.0
    assert seats_4[0]["games"] == 8
    assert seats_4[0]["n_of_N"] == "4/8"
    assert seats_4[0]["ci95"] == list(wilson_score_interval(4.0, 8, confidence=0.95))
    assert seats_4[0]["reference_win_rate_pct"] == 29.1
    assert seats_4[3]["reference_win_rate_pct"] == 21.5

    # P1-1 Probe 1: consecutive seeds 1000..1003, starting player (seed % 4) wins 4/4 ->
    # Seat 1 MUST be 4/4 (100.0 %), Seats 2-4 MUST be 0/4 (0.0 %), never 25/25/25/25 %.
    probe1_games = [{"winner_seats": [seed % 4], "seed": seed} for seed in range(1000, 1004)]
    probe1 = simulations_module.compute_seat_curve(probe1_games, table_size=4)
    assert [s["n_of_N"] for s in probe1["seats"]] == ["4/4", "0/4", "0/4", "0/4"]
    assert [s["win_rate_pct"] for s in probe1["seats"]] == [100.0, 0.0, 0.0, 0.0]

    # P1-1 Probe 2: batch with consecutive seeds 1000..1003 where raw slot 0 wins 4/4 ->
    # turn-order seats MUST be 1/4 (25.0 %) each, never Seat 1 = 100 %.
    probe2_summaries = [
        GameSummary(
            game_id=f"p2-{seed}",
            seed=seed,
            status="finished",
            winner_seats=[0],
            rounds=8,
            candidate_won=True,
            table_size=4,
        )
        for seed in range(1000, 1004)
    ]
    probe2_batch = aggregate_batch_results(probe2_summaries, table_size=4)
    probe2_seats = probe2_batch["validity_block"]["seat_curve"]["seats"]
    assert [s["n_of_N"] for s in probe2_seats] == ["1/4", "1/4", "1/4", "1/4"]
    assert [s["win_rate_pct"] for s in probe2_seats] == [25.0, 25.0, 25.0, 25.0]

    # Fail-closed when neither starting_player_seat nor integer seed is present
    unmapped = simulations_module.compute_seat_curve(
        [{"winner_seats": [0], "seed": None}], table_size=4
    )
    assert unmapped["games_completed"] == 0
    assert unmapped["games_without_starting_seat"] == 1
    assert all(s["n_of_N"] == "unbekannt" and s["win_rate"] is None for s in unmapped["seats"])

    # 5-seat curve: reference NOT comparable, no fabricated reference values
    curve_5 = simulations_module.compute_seat_curve(games_4, table_size=5)
    assert curve_5["reference_comparable"] is False
    seats_5 = curve_5["seats"]
    assert isinstance(seats_5, list) and len(seats_5) == 5
    assert all(s["reference_win_rate_pct"] is None for s in seats_5)
    assert "4 Sitze" in str(curve_5["reference_note"])
    assert "5 Sitze" in str(curve_5["reference_note"])

    # Unknown table size: no fabricated seats, not comparable
    curve_unknown = simulations_module.compute_seat_curve(games_4, table_size=None)
    assert curve_unknown["reference_comparable"] is False
    assert curve_unknown["seats"] == []

    # P2-4 strict validation: bools, omissions > opportunities, seat < 1, pods=[None]
    for bad_om in (
        {"series": {"omissions": True, "opportunities": 10}},
        {"series": {"omissions": 1, "opportunities": True}},
        {"series": {"omissions": 11, "opportunities": 10}},
        {"by_seat": [{"seat": 0, "omissions": 1, "opportunities": 5}]},
        {"by_seat": [{"seat": True, "omissions": 1, "opportunities": 5}]},
        {"by_seat": [{"seat": 1, "omissions": 6, "opportunities": 5}]},
    ):
        vb_bad = simulations_module.build_validity_block(
            seat_curve=curve_4,
            pods=[None],
            pilot_omissions=bad_om,
        )
        assert vb_bad["pilot_omissions"]["status"] == "unbekannt"
        assert vb_bad["pilot_omissions"]["series"] is None
        assert vb_bad["pilot_omissions"]["by_seat"] is None
        assert vb_bad["pods"] == "unbekannt"
        assert "None" not in str(vb_bad["validity_statement"])

    # P3: empty batch (planned_count == 0) renders rounds_to_finish as "unbekannt"
    empty_summary = aggregate_batch_results([])
    rounds_row = next(
        r
        for r in empty_summary["consistency_table"]["rows"]
        if r["metric_id"] == "rounds_to_finish"
    )
    assert rounds_row["display"] == "unbekannt"


def test_batch_validity_block_consistency_table_and_censored_persistence(tmp_path: Path) -> None:
    """#1527: validity_block, 3-class consistency_table, real pilot_fingerprint and censored
    simulation_card persistence through store/builder without bumping SCHEMA_VERSION (21)."""
    from commander_lab.studio import builder
    from commander_lab.studio import store as store_module

    # Schema 22a: the version moves 21 -> 22 (Owner decision 2026-11-28, #1703/#1856)
    assert store_module.SCHEMA_VERSION == 22

    g1 = GameSummary(
        game_id="b-1",
        seed=1,
        status="finished",
        winner_seats=[0],
        rounds=8,
        candidate_won=True,
        table_size=4,
        pilot_fingerprint="fp-abc123",
        observed_cards={
            "Sol Ring": {"offered": True, "cast": True, "cast_count": 1, "first_cast_round": 1},
            "Arcane Signet": {
                "offered": True,
                "cast": False,
                "cast_count": 0,
                "first_cast_round": None,
            },
        },
    )
    g2 = GameSummary(
        game_id="b-2",
        seed=2,
        status="finished",
        winner_seats=[1],
        rounds=10,
        candidate_won=False,
        table_size=4,
        pilot_fingerprint="fp-abc123",
        observed_cards={
            "Sol Ring": {"offered": True, "cast": True, "cast_count": 1, "first_cast_round": 3},
            "Arcane Signet": {
                "offered": True,
                "cast": True,
                "cast_count": 1,
                "first_cast_round": 2,
            },
        },
    )
    g3 = GameSummary(
        game_id="b-3",
        seed=3,
        status="finished",
        winner_seats=[2],
        rounds=9,
        candidate_won=False,
        table_size=4,
        pilot_fingerprint="fp-abc123",
        observed_cards={
            "Sol Ring": {
                "offered": False,
                "cast": False,
                "cast_count": 0,
                "first_cast_round": None,
            },
            "Arcane Signet": {
                "offered": False,
                "cast": False,
                "cast_count": 0,
                "first_cast_round": None,
            },
        },
    )
    g4 = GameSummary(
        game_id="b-4",
        seed=4,
        status="failed",
        failure_class="Timeout",
    )

    summary = aggregate_batch_results(
        [g1, g2, g3, g4],
        pod_name="precon",
        engine_version="xmage-pin-test",
    )
    vb = summary["validity_block"]
    assert isinstance(vb, dict)
    assert vb["data_class"] == "SIMULATED_RESULT"
    assert vb["pilot_fingerprint"] == "fp-abc123"
    assert vb["pods"] == "precon"
    assert vb["engine_version"] == "xmage-pin-test"
    assert vb["validity_statement"] == (
        "Gilt für diese Piloten (Fingerabdruck: fp-abc123), "
        "diese Pods (precon), "
        "diese Engine-Version (xmage-pin-test); "
        "keine Aussage über menschliches Spiel."
    )
    # Missing pilot_omissions is ALWAYS "unbekannt" / None, NEVER 0
    om = vb["pilot_omissions"]
    assert isinstance(om, dict)
    assert om["status"] == "unbekannt"
    assert om["series"] is None
    assert om["by_seat"] is None
    assert om["display"] == "unbekannt"

    # Measured pilot_omissions when audit data is provided
    vb_measured = simulations_module.build_validity_block(
        seat_curve=vb["seat_curve"],
        pilot_fingerprint="fp-abc123",
        pods="precon",
        engine_version="xmage-pin-test",
        pilot_omissions={
            "series": {"omissions": 2, "opportunities": 10},
            "by_seat": [{"seat": 1, "omissions": 2, "opportunities": 10}],
        },
    )
    assert vb_measured["pilot_omissions"]["status"] == "measured"
    assert vb_measured["pilot_omissions"]["display"] == "2/10"

    # 3-origin-class consistency table
    ct = summary["consistency_table"]
    assert isinstance(ct, dict)
    assert [c["key"] for c in ct["origin_classes"]] == [
        "exact_calculated",
        "engine_pilot_independent",
        "engine_pilot_dependent",
    ]
    by_cls = ct["by_origin_class"]
    assert len(by_cls["exact_calculated"]) >= 1
    assert len(by_cls["engine_pilot_independent"]) >= 1
    assert len(by_cls["engine_pilot_dependent"]) >= 1
    tte_rows = [r for r in ct["rows"] if r.get("is_time_to_event")]
    assert len(tte_rows) >= 1
    assert tte_rows[0]["not_reached_label"] == "nicht erreicht"
    assert tte_rows[0]["not_reached"] == 1

    # Persist through store + read back via builder.list_simulations and builder.card_simulations
    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        batch = BatchSimulation(
            batch_id="censored-persist-1",
            data_folder=tmp_path,
            deck_id="chulane",
            revision_id=rev_id,
            pod_name="precon",
            opponent_paths=[],
            seeds=[1, 2, 3, 4],
            initial_games=[g1, g2, g3, g4],
        )
        assert batch.pilot_fingerprint is not None and len(batch.pilot_fingerprint) == 64
        batch_dict = batch.to_dict()
        assert batch_dict["pilot_fingerprint"] == batch.pilot_fingerprint
        assert isinstance(batch_dict["validity_block"], dict)

        run_id = simulations_module.save_batch_to_store(store, batch, summary)
        runs = builder.list_simulations(store, ["Chulane, Teller of Tales"])
        matching = [r for r in runs if r["run_id"] == run_id]
        assert len(matching) == 1
        assert matching[0]["pilot_fingerprint"] == "fp-abc123"
        by_card = {c["card_name"]: c for c in matching[0]["cards"]}
        assert by_card["Sol Ring"]["first_cast_round_games_reached"] == 2
        assert by_card["Sol Ring"]["first_cast_round_games_not_reached"] == 1
        assert by_card["Sol Ring"]["first_cast_round_quartiles"] == {
            "q1": 1,
            "median": 3,
            "q3": None,
        }
        assert by_card["Arcane Signet"]["first_cast_round_games_reached"] == 1
        assert by_card["Arcane Signet"]["first_cast_round_games_not_reached"] == 2
        assert by_card["Arcane Signet"]["first_cast_round_quartiles"] == {
            "q1": 2,
            "median": None,
            "q3": None,
        }

        # Verify card_simulations also returns the persisted censored columns
        card_sims = builder.card_simulations(store, "c_sol_ring", ["Chulane, Teller of Tales"])
        assert len(card_sims) == 1
        assert card_sims[0]["first_cast_round_games_reached"] == 2
        assert card_sims[0]["first_cast_round_games_not_reached"] == 1
        assert card_sims[0]["first_cast_round_quartiles"] == {"q1": 1, "median": 3, "q3": None}
    finally:
        store.close()


def test_legacy_batch_series_json_gets_fallback_validity_block_via_api(tmp_path: Path) -> None:
    """P2-2 (#1527): legacy {batch_id}.series.json without validity_block gets a fail-closed
    validity_block when read via GET /api/simulations/batch/{batch_id}."""
    store = StudioStore.open(tmp_path)
    store.close()
    gdir = games.games_folder(tmp_path)
    gdir.mkdir(parents=True, exist_ok=True)
    legacy_record = {
        "batch_id": "legacy-batch-1527",
        "deck_id": "chulane",
        "pod": "precon",
        "opponent_ids": ["opp-a", "opp-b", "opp-c"],
        "status": "completed",
        "games": [
            {"game_id": "g0", "seed": 1000, "status": "finished", "winner_seats": [0]},
            {"game_id": "g1", "seed": 1001, "status": "finished", "winner_seats": [1]},
        ],
        "summary": {"games_completed": 2, "games_planned": 2},
    }
    (gdir / "legacy-batch-1527.series.json").write_text(json.dumps(legacy_record), encoding="utf-8")
    client = TestClient(create_app(tmp_path))
    resp = client.get("/api/simulations/batch/legacy-batch-1527")
    assert resp.status_code == 200
    body = resp.json()
    vb = body["validity_block"]
    assert vb["data_class"] == "SIMULATED_RESULT"
    assert vb["pilot_omissions"]["status"] == "unbekannt"
    assert vb["pilot_omissions"]["series"] is None
    assert vb["pilot_fingerprint"] == "unbekannt"
    assert vb["pods"] == "precon"
    assert vb["seat_curve"]["table_size"] == 4
    assert vb["seat_curve"]["reference_comparable"] is True
    # Starting player won both games (seed 1000 -> start 0, winner 0; seed 1001 -> start 1, winner 1)
    assert vb["seat_curve"]["seats"][0]["n_of_N"] == "2/2"
    assert body["summary"]["validity_block"]["data_class"] == "SIMULATED_RESULT"


def _audit_priority_decision(
    *,
    decision_id: str,
    seat: int,
    turn: int,
    options: list[dict[str, object]],
    command_zone: list[dict[str, object]] | None = None,
    active_player_id: str | None = None,
) -> dict[str, object]:
    actor_id = f"p{seat}"
    return {
        "decision_id": decision_id,
        "decision_class": "priority",
        "seat": seat,
        "actor_id": actor_id,
        "prompt": "Play spells and abilities",
        "minimum_selections": 1,
        "maximum_selections": 1,
        "legal_options": options,
        "pilot_state": {
            "seat": seat,
            "actor_id": actor_id,
            "active_player_id": active_player_id if active_player_id is not None else actor_id,
            "turn_number": turn,
            "phase": "precombat_main",
            "step": "precombat_main",
            "xmage_key": "secret-ephemeral-engine-key-123",
            "players": [
                {
                    "player_id": actor_id,
                    "is_actor": True,
                    "command": command_zone or [],
                }
            ],
        },
    }


def test_pilot_audit_recorder_redacts_keys_and_isolates_from_play_routes(tmp_path: Path) -> None:
    """#1524 + AGENTS.md §5: audit logs stay outside games/, redact xmage_key, refuse human
    seats fail-closed, and are never exposed by PLAY routes (/api/games*, /api/play*)."""
    from commander_lab.studio import pilot_audit

    # 1. Fail-closed refusal on human seats / PLAYED_GAME / malformed cohort
    for bad_header in [
        {
            "data_class": "PLAYED_GAME",
            "human_seats": [0],
            "seats": [{"seat": 1, "pilot": "Mensch"}],
        },
        {
            "data_class": "SIMULATED_RESULT",
            "human_seats": [0],
            "seats": [{"seat": 1, "pilot": "AI"}],
        },
        {"data_class": "SIMULATED_RESULT", "seats": [{"seat": 1, "pilot": "Mensch"}]},
        {"data_class": "SIMULATED_RESULT", "seats": [{"seat": 1, "is_human": True}]},
        {"data_class": "UNKNOWN", "seats": [{"seat": 1, "pilot": "AI"}]},
        {},
        {"seed": 1, "seats": [{"seat": 1, "pilot": "AI"}]},
    ]:
        with pytest.raises(ValueError):
            pilot_audit.PilotAuditRecorder(tmp_path, "audit-bad-1", bad_header)
    assert not pilot_audit.pilot_audit_folder(tmp_path, create=False).exists()

    # 2. Valid SIMULATED_RESULT recording + transparent PilotAuditPolicy + xmage_key redaction
    sim_header: dict[str, object] = {
        "data_class": "SIMULATED_RESULT",
        "seed": 1001,
        "pilot_fingerprint": "f" * 64,
        "seats": [{"seat": 1, "pilot": "AI"}, {"seat": 2, "pilot": "AI"}],
    }
    recorder = pilot_audit.PilotAuditRecorder(tmp_path, "audit-sim-1", sim_header)
    sent_response: dict[str, object] = {
        "decision_id": "d-1",
        "actor_id": "p0",
        "selected_option_ids": ["opt-pass"],
    }

    class _EchoPolicy:
        def decide(self, decision: dict[str, object]) -> dict[str, object]:
            return sent_response

    decision = _audit_priority_decision(
        decision_id="d-1",
        seat=0,
        turn=1,
        options=[
            {
                "option_id": "opt-land",
                "option_type": "activated_ability",
                "label": "Play Forest",
                "metadata": {"ability_type": "play_land", "xmage_key": "raw-key-xyz"},
            },
            {"option_id": "opt-pass", "option_type": "pass", "label": "Pass priority"},
        ],
    )
    wrapped = pilot_audit.PilotAuditPolicy(_EchoPolicy(), recorder)
    returned = wrapped.decide(decision)
    assert returned is sent_response
    # Input dict must not be mutated
    assert decision["pilot_state"]["xmage_key"] == "secret-ephemeral-engine-key-123"
    final_path, summary = recorder.close(
        status="finished",
        winner_seats=[0],
        decision_count=1,
        semantic_transcript_sha256="a" * 64,
    )
    assert final_path.is_file()
    assert final_path.parent == tmp_path / "pilot_audit"
    assert final_path.name == "audit-sim-1.audit.jsonl.gz"
    assert summary["series"]["display"] == "1/1"

    entries = list(pilot_audit.read_audit_entries(final_path))
    assert [e["kind"] for e in entries] == ["header", "decision", "end"]
    rec_decision = entries[1]
    assert rec_decision["pilot_state"]["xmage_key"] == pilot_audit.REDACTED_ENGINE_KEY
    assert (
        rec_decision["legal_options"][0]["metadata"]["xmage_key"] == pilot_audit.REDACTED_ENGINE_KEY
    )

    # 3. PLAY routes and games.list_games never expose pilot_audit files or fields
    game_rec = games.GameRecorder(tmp_path, "audit-sim-1", sim_header)
    game_rec.close({"status": "finished", "winner_seats": [0]})
    listed = games.list_games(tmp_path)
    assert [row["game_id"] for row in listed] == ["audit-sim-1"]
    client = TestClient(create_app(tmp_path))
    r_list = client.get("/api/games")
    assert r_list.status_code == 200
    assert "pilot_audit" not in r_list.text
    assert "opt-land" not in r_list.text
    r_game = client.get("/api/games/audit-sim-1")
    assert r_game.status_code == 200
    assert "pilot_audit" not in r_game.text
    assert "opt-land" not in r_game.text
    r_play = client.get("/api/play/audit-sim-1")
    assert r_play.status_code in {200, 404}
    assert "pilot_audit" not in r_play.text
    assert "opt-land" not in r_play.text


def test_pilot_audit_omission_counter_land_and_commander_rules(tmp_path: Path) -> None:
    """#1524 (Owner E3): objective land_play and cast_commander omission counting (n/N),
    handling same-turn spell-before-land, cancelled mana payments, turn-T cutoff, 1-based seats,
    and missing audit files."""
    from commander_lab.studio import pilot_audit

    counter = pilot_audit.OmissionCounter(commander_turn_limit=4)
    cmd_obj = [{"object_id": "cmd-1", "name": "Chulane, Teller of Tales"}]

    # Seat 0, Turn 1: offered land, casts a spell first, then plays land later in same turn -> 0/1
    d1 = _audit_priority_decision(
        decision_id="d1",
        seat=0,
        turn=1,
        options=[
            {"option_id": "land1", "option_type": "play_land", "label": "Play Forest"},
            {"option_id": "spell1", "option_type": "cast_spell", "label": "Cast Sol Ring"},
        ],
    )
    counter.observe(d1, {"decision_id": "d1", "selected_option_ids": ["spell1"]})
    d2 = _audit_priority_decision(
        decision_id="d2",
        seat=0,
        turn=1,
        options=[{"option_id": "land1", "option_type": "play_land", "label": "Play Forest"}],
    )
    counter.observe(d2, {"decision_id": "d2", "selected_option_ids": ["land1"]})

    # Seat 0, Turn 2: offered land and NEVER plays it -> 1/2 land omissions for seat 1
    d3 = _audit_priority_decision(
        decision_id="d3",
        seat=0,
        turn=2,
        options=[
            {"option_id": "land2", "option_type": "play_land", "label": "Play Island"},
            {"option_id": "pass", "option_type": "pass", "label": "Pass"},
        ],
    )
    counter.observe(d3, {"decision_id": "d3", "selected_option_ids": ["pass"]})

    # Seat 0, Turn 3: commander offered and chosen, THEN mana payment CANCELLED -> still omitted (1/1)!
    d4 = _audit_priority_decision(
        decision_id="d4",
        seat=0,
        turn=3,
        command_zone=cmd_obj,
        options=[
            {
                "option_id": "cast-cmd",
                "option_type": "activated_ability",
                "label": "Cast Chulane",
                "metadata": {
                    "ability_type": "spell",
                    "source_object_id": "cmd-1",
                    "source_name": "Chulane, Teller of Tales",
                },
            },
            {"option_id": "pass", "option_type": "pass", "label": "Pass"},
        ],
    )
    counter.observe(d4, {"decision_id": "d4", "selected_option_ids": ["cast-cmd"]})
    counter.observe(
        {
            "decision_id": "d5",
            "decision_class": "mana_payment",
            "seat": 0,
            "legal_options": [{"option_id": "cancel", "option_type": "cancel_mana_payment"}],
            "pilot_state": {"seat": 0, "turn_number": 3},
        },
        {"decision_id": "d5", "selected_option_ids": ["cancel"]},
    )

    # Seat 1, Turn 4 (own turn 1 <= T=4): commander offered and cast cleanly -> 0/1
    d6 = _audit_priority_decision(
        decision_id="d6",
        seat=1,
        turn=4,
        command_zone=[{"object_id": "cmd-2", "name": "Hakbal of the Surging Soul"}],
        options=[
            {
                "option_id": "cast-hakbal",
                "option_type": "activated_ability",
                "label": "Cast Hakbal",
                "metadata": {
                    "ability_type": "spell",
                    "source_object_id": "cmd-2",
                    "source_name": "Hakbal of the Surging Soul",
                },
            },
        ],
    )
    counter.observe(d6, {"decision_id": "d6", "selected_option_ids": ["cast-hakbal"]})

    # Seat 2, own turns 1..5: commander offered ONLY on own turn 5 (> T=4) -> NOT in denominator!
    for own_t in range(1, 6):
        opts: list[dict[str, object]] = [{"option_id": "pass", "option_type": "pass"}]
        if own_t == 5:
            opts.append({"option_id": "cmd-late", "option_type": "cast_commander", "label": "Late"})
        counter.observe(
            _audit_priority_decision(
                decision_id=f"s2-t{own_t}",
                seat=2,
                turn=own_t * 4,
                options=opts,
            ),
            {"decision_id": f"s2-t{own_t}", "selected_option_ids": ["pass"]},
        )

    summary = counter.summary()
    # Seat 1 (seat_0=0): land 1/2 + cmd 1/1 = 2/3; Seat 2 (seat_0=1): cmd 0/1; Seat 3 has 0 opp -> omitted
    assert summary["series"]["display"] == "2/4"
    assert summary["series"]["by_kind"]["land_play"]["display"] == "1/2"
    assert summary["series"]["by_kind"]["cast_commander"]["display"] == "1/2"
    assert [row["seat"] for row in summary["by_seat"]] == [1, 2]
    assert summary["by_seat"][0]["display"] == "2/3"
    assert summary["by_seat"][1]["display"] == "0/1"

    # Normalized via _normalize_pilot_omissions stays valid & preserves by_kind
    norm = simulations_module._normalize_pilot_omissions(summary)
    assert norm["status"] == "measured"
    assert norm["display"] == "2/4"
    assert norm["series"]["by_kind"]["land_play"]["display"] == "1/2"
    assert norm["by_seat"][0]["by_kind"]["cast_commander"]["display"] == "1/1"

    # Missing audit files -> None -> "unbekannt" (never 0/0)
    assert pilot_audit.aggregate_series_omissions(tmp_path, ["missing-game-1"]) is None

    # P2-2 regression (7/8-seat table or skipForcedDecisions): opponent turn before seat's first
    # own turn uses own_turn=0 (NOT global turn=7 > commander_turn_limit=6).
    c8 = pilot_audit.OmissionCounter(commander_turn_limit=6)
    opp_turn_flash = _audit_priority_decision(
        decision_id="s7-t7-opp",
        seat=7,
        turn=7,
        options=[
            {"option_id": "flash-cmd", "option_type": "cast_commander", "label": "Flash Cmd"},
            {"option_id": "pass", "option_type": "pass", "label": "Pass"},
        ],
    )
    opp_turn_flash["pilot_state"]["active_player_id"] = "p0"  # opponent's turn
    c8.observe(opp_turn_flash, {"decision_id": "s7-t7-opp", "selected_option_ids": ["pass"]})
    s8 = c8.summary()
    assert s8["series"]["display"] == "1/1"
    assert s8["series"]["by_kind"]["cast_commander"]["display"] == "1/1"
    assert s8["by_seat"][0]["seat"] == 8
    assert s8["by_seat"][0]["display"] == "1/1"


def test_batch_and_paired_opt_in_pilot_audit_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1524: opt-in record_pilot_audit defaults to False, forwards --record-pilot-audit when
    enabled, populates validity_block.pilot_omissions in batch & paired series, and survives
    from_saved_series."""
    from commander_lab.studio import paired_comparison, pilot_audit

    sim_header: dict[str, object] = {
        "data_class": "SIMULATED_RESULT",
        "seed": 1000,
        "seats": [{"seat": 1, "pilot": "AI"}, {"seat": 2, "pilot": "AI"}],
    }
    rec = pilot_audit.PilotAuditRecorder(tmp_path, "batch-b1524-s1000", sim_header)
    rec.record(
        _audit_priority_decision(
            decision_id="d1",
            seat=0,
            turn=1,
            options=[
                {"option_id": "land", "option_type": "play_land", "label": "Play Forest"},
                {"option_id": "pass", "option_type": "pass", "label": "Pass"},
            ],
        ),
        {"decision_id": "d1", "selected_option_ids": ["pass"]},
    )
    rec.close(status="finished", winner_seats=[0], decision_count=1)

    finished_summary = simulations_module.GameSummary(
        game_id="batch-b1524-s1000",
        seed=1000,
        status="finished",
        winner_seats=[0],
        decision_count=1,
        rounds=5,
        candidate_won=True,
    )

    # Default OFF: pilot_omissions remains "unbekannt" even if an audit file exists on disk
    batch_off = simulations_module.BatchSimulation(
        batch_id="b1524",
        data_folder=tmp_path,
        deck_id="chulane",
        revision_id="rev-1",
        pod_name="precon",
        opponent_paths=[],
        opponent_ids=["opp-a", "opp-b", "opp-c"],
        seeds=[1000],
        initial_games=[finished_summary],
    )
    assert batch_off.record_pilot_audit is False
    assert batch_off.to_dict()["validity_block"]["pilot_omissions"]["status"] == "unbekannt"

    # Opt-in ON: populates validity_block.pilot_omissions and preserves flag on from_saved_series
    batch_on = simulations_module.BatchSimulation(
        batch_id="b1524",
        data_folder=tmp_path,
        deck_id="chulane",
        revision_id="rev-1",
        pod_name="precon",
        opponent_paths=[],
        opponent_ids=["opp-a", "opp-b", "opp-c"],
        seeds=[1000],
        initial_games=[finished_summary],
        record_pilot_audit=True,
    )
    batch_on._write_record()
    d_on = batch_on.to_dict()
    assert d_on["record_pilot_audit"] is True
    assert d_on["execution"]["record_pilot_audit"] is True
    om = d_on["validity_block"]["pilot_omissions"]
    assert om["status"] == "measured"
    assert om["display"] == "1/1"
    assert om["games_audited"] == 1
    assert om["by_seat"][0]["seat"] == 1

    restored = simulations_module.BatchSimulation.from_saved_series(
        tmp_path, "b1524", opponent_paths=[tmp_path / "o1.json"]
    )
    assert restored.record_pilot_audit is True

    # Verify _process_chunk passes --record-pilot-audit ONLY when record_pilot_audit=True
    seen_cmds: list[list[str]] = []

    class _FakeProc:
        def __init__(self, cmd: list[str], **_kwargs: object) -> None:
            seen_cmds.append(list(cmd))
            self.stdout = iter([])

        def wait(self, timeout: float | None = None) -> int:
            return 0

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(simulations_module.subprocess, "Popen", _FakeProc)
    list(batch_off._process_chunk([1000], tmp_path / "own.json"))
    list(batch_on._process_chunk([1000], tmp_path / "own.json"))
    assert "--record-pilot-audit" not in seen_cmds[0]
    assert "--record-pilot-audit" in seen_cmds[1]

    # Paired comparison _summarize aggregates pilot_omissions when audit_data_folder is given
    base_exp: paired_comparison.GameExposure = {
        "game_id": "batch-b1524-s1000",
        "seed": 1000,
        "engine_commit": "abc",
        "bridge_jar_sha256": "e" * 64,
        "bridge_qualification_state": "BRIDGE_AHEAD_OF_QUALIFICATION",
        "covered_by_sealed_epoch": False,
        "pilot": "GenericCommanderPilot",
        "pilot_fingerprint": "f" * 64,
        "decision_policy": "xmage-full-game-policy-1.0.0",
        "seats": [
            {"seat": 0, "deck_id": "base", "win_credit": 1.0},
            {"seat": 1, "deck_id": "opp1", "win_credit": 0.0},
        ],
    }
    var_exp: paired_comparison.GameExposure = {
        **base_exp,
        "game_id": "paired-var-s1000",
        "seats": [
            {"seat": 0, "deck_id": "variant", "win_credit": 0.0},
            {"seat": 1, "deck_id": "opp1", "win_credit": 1.0},
        ],
    }
    pair: paired_comparison.PairRecord = {
        "seed": 1000,
        "seat": 0,
        "opponents": ["opp1"],
        "base_game_id": "batch-b1524-s1000",
        "variant_game_id": "paired-var-s1000",
        "base_credit": 1.0,
        "variant_credit": 0.0,
        "difference": -1.0,
    }
    res_no_audit, _ = paired_comparison._summarize(
        [pair],
        base_deck_id="base",
        variant_deck_id="variant",
        threshold_pp=0.0,
        significance_level=0.05,
        alpha=0.05,
        exposures=[base_exp, var_exp],
        allow_mixed=False,
        series=True,
    )
    assert res_no_audit["validity_block"]["pilot_omissions"]["status"] == "unbekannt"
    res_with_audit, _ = paired_comparison._summarize(
        [pair],
        base_deck_id="base",
        variant_deck_id="variant",
        threshold_pp=0.0,
        significance_level=0.05,
        alpha=0.05,
        exposures=[base_exp, var_exp],
        allow_mixed=False,
        series=True,
        audit_data_folder=tmp_path,
    )
    p_om = res_with_audit["validity_block"]["pilot_omissions"]
    assert p_om["status"] == "measured"
    assert p_om["display"] == "1/1"
    assert p_om["games_audited"] == 1
    assert p_om["games_requested"] == 2


# --- #1828 Paket 1: the interim of a running or stopped series is honest -----------------------


def _interim_games(seeds: Sequence[int], *, wins: int) -> Iterator[GameSummary]:
    """``wins`` games won by seat 0, the rest by seat 1: the shape the interim counts."""
    for index, seed in enumerate(seeds):
        won = index < wins
        yield GameSummary(
            game_id=f"batch-x-s{seed}",
            seed=seed,
            status="finished",
            winner_seats=[0] if won else [1],
            rounds=6,
            candidate_won=won,
            table_size=4,
            starting_player_seat=0,
        )


def _gated_runner(
    played: int, reached: threading.Event, release: threading.Event, *, wins: int
) -> object:
    """Yields ``played`` games, tells the test, then holds the series until ``release``."""

    def run(seeds: Sequence[int]) -> Iterator[GameSummary]:
        yield from _interim_games(list(seeds)[:played], wins=wins)
        reached.set()
        assert release.wait(10), "the series was never released"

    return run


def _runs_in_store(store: StudioStore) -> int:
    return int(store.connection.execute("SELECT COUNT(*) FROM simulation_run").fetchone()[0])


def _start_interim(
    store: StudioStore, folder: Path, runner: object, **kwargs: object
) -> tuple[SimulationBatchManager, BatchSimulation]:
    manager = SimulationBatchManager()
    batch = manager.start_batch(
        store,
        folder,
        revision_id=_seed_test_deck(store),
        pod="precon",
        games_count=10,
        base_seed=700,
        workers=1,
        chunk_runner=runner,  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )
    return manager, batch


def test_a_running_series_shows_the_interim_of_its_finished_games(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()
    try:
        _, batch = _start_interim(
            store, tmp_path, _gated_runner(4, reached, release, wins=3), record_pilot_audit=True
        )
        assert reached.wait(5)
        deadline = time.monotonic() + 5
        while len(batch._games) < 4 and time.monotonic() < deadline:
            time.sleep(0.02)
        # the pilot audit is a scan of the game logs: the interim must never start it
        original = simulations_module.BatchSimulation._aggregate_games

        def forbidden(*args: object, **kwargs: object) -> dict[str, object]:
            raise AssertionError("the interim must not call the final aggregation")

        simulations_module.BatchSimulation._aggregate_games = forbidden  # type: ignore[method-assign]
        try:
            payload = batch.to_dict()
        finally:
            simulations_module.BatchSimulation._aggregate_games = original  # type: ignore[method-assign]
        # the final summary is still absent while the series runs
        assert payload["summary"] is None
        assert payload["status"] == "running"
        assert payload["summary_partial"] is True
        assert payload["games_planned"] == 10
        assert payload["games_completed"] == 4
        interim = payload["interim_summary"]
        assert isinstance(interim, dict)
        assert interim["data_class"] == "SIMULATED_RESULT"
        assert (interim["games_completed"], interim["games_planned"]) == (4, 10)
        assert interim["wins_fractional"] == 3.0
        assert interim["win_rate"] == 0.75
        # Wilson 95 % for 3 of 4, by hand: z = 1.96, centre (0.75 + 3.8416/8) / (1 + 3.8416/4)
        # = 0.6275, half width 1.96 * sqrt(0.046875 + 0.060025) / 1.9604 = 0.3269
        interval = interim["confidence_interval_95"]
        assert isinstance(interval, dict)
        assert interval["lower"] == pytest.approx(0.3006, abs=5e-4)
        assert interval["upper"] == pytest.approx(0.9544, abs=5e-4)
        assert (interval["lower"], interval["upper"]) == wilson_score_interval(3, 4)
        seats = interim["by_seat"]
        assert isinstance(seats, list) and len(seats) == 4
        assert [s["n_of_N"] for s in seats] == ["3/4", "1/4", "0/4", "0/4"]
        assert seats[0]["label"] == "chulane"
        # key figures only: no card table, no audit, no consistency table, no validity block
        assert not {"cards", "validity_block", "consistency_table", "plan_summary"} & set(interim)
        # no run row while the series runs; its record exists so a killed Studio keeps it (#2567),
        # and it never holds an interim figure
        assert _runs_in_store(store) == 0
        assert batch.run_id is None
        record = json.loads(next(tmp_path.rglob("*.series.json")).read_text(encoding="utf-8"))
        assert record["status"] == "running" and record["summary"] is None
        assert "interim_summary" not in record and "summary_partial" not in record
        release.set()
        _wait(batch)
    finally:
        release.set()
        store.close()


def test_a_series_without_a_finished_game_has_an_unknown_interim_not_zero(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()
    try:
        _, batch = _start_interim(store, tmp_path, _gated_runner(0, reached, release, wins=0))
        assert reached.wait(5)
        payload = batch.to_dict()
        interim = payload["interim_summary"]
        assert isinstance(interim, dict)
        assert interim["games_completed"] == 0 and interim["games_planned"] == 10
        assert interim["win_rate"] is None and interim["win_rate_percent"] is None
        assert interim["confidence_interval_95"] == {
            "lower": None,
            "upper": None,
            "lower_percent": None,
            "upper_percent": None,
        }
        seats = interim["by_seat"]
        assert isinstance(seats, list)
        assert all(s["win_rate"] is None and s["n_of_N"] == "unbekannt" for s in seats)
        assert payload["summary"] is None
        release.set()
        _wait(batch)
    finally:
        release.set()
        store.close()


def test_a_stopped_series_keeps_its_partial_flagged_and_is_never_stored(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()

    def runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
        yield from _interim_games(list(seeds)[:4], wins=3)
        yield GameSummary(
            game_id=f"batch-x-s{list(seeds)[4]}",
            seed=list(seeds)[4],
            status="failed",
            failure_class="Cancelled",
            failure_message="cancelled",
        )
        reached.set()
        assert release.wait(10)

    try:
        manager, batch = _start_interim(store, tmp_path, runner)
        assert reached.wait(5)
        assert manager.cancel_batch(batch.batch_id)
        release.set()
        _wait(batch)
        assert batch.status == "cancelled"
        payload = batch.to_dict()
        assert payload["summary_partial"] is True
        # "k von N": k from the finished games, N from the plan, never from the rows so far
        assert (payload["games_completed"], payload["games_planned"]) == (4, 10)
        interim = payload["interim_summary"]
        assert isinstance(interim, dict)
        assert (interim["games_completed"], interim["games_planned"]) == (4, 10)
        # an aborted game is its own class, not a failure of the engine
        assert (interim["games_cancelled"], interim["games_failed"]) == (1, 0)
        assert interim["win_rate"] == 0.75
        summary = payload["summary"]
        assert isinstance(summary, dict) and summary["games_completed"] == 4
        assert summary["win_rate"] == interim["win_rate"]
        # never persisted: no run row, no id, and the saved record has no interim keys
        assert batch.run_id is None
        assert _runs_in_store(store) == 0
        assert batch.worker_done.wait(5)  # the record is written before this is set
        records = list(tmp_path.rglob("*.series.json"))
        assert len(records) == 1
        saved = json.loads(records[0].read_text(encoding="utf-8"))
        assert saved["status"] == "cancelled"
        for key in ("interim_summary", "summary_partial", "observed_at", "run_started_at"):
            assert key not in saved, key
    finally:
        release.set()
        store.close()


def test_a_finished_series_is_not_partial_and_its_summary_is_the_final_one(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()
    try:
        _, batch = _start_interim(store, tmp_path, _gated_runner(10, reached, release, wins=6))
        assert reached.wait(5)
        release.set()
        _wait(batch)
        batch.worker_done.wait(5)
        payload = batch.to_dict()
        assert payload["status"] == "completed"
        assert payload["summary_partial"] is False
        assert payload["interim_summary"] is None
        summary = payload["summary"]
        assert isinstance(summary, dict)
        assert (summary["games_completed"], summary["games_planned"]) == (10, 10)
        assert summary["win_rate"] == 0.6
        assert _runs_in_store(store) == 1 and batch.run_id is not None
        record = json.loads(next(tmp_path.rglob("*.series.json")).read_text(encoding="utf-8"))
        assert "interim_summary" not in record and "summary_partial" not in record
    finally:
        release.set()
        store.close()


def test_the_interim_counts_ties_as_shares_and_failed_games_apart_from_aborted_ones() -> None:
    games = [
        GameSummary("a", 1, "finished", winner_seats=[0, 1], table_size=2),
        GameSummary("b", 2, "finished", winner_seats=[1], table_size=2),
        GameSummary("c", 3, "failed", failure_class="BRIDGE_TIMEOUT"),
        GameSummary("d", 4, "failed", failure_class="Cancelled"),
    ]
    interim = simulations_module.interim_batch_summary(
        games, games_planned=8, table_size=2, seat_labels=["own", None]
    )
    assert interim["wins_fractional"] == 0.5 and interim["win_rate"] == 0.25
    assert (interim["games_completed"], interim["games_planned"]) == (2, 8)
    assert (interim["games_failed"], interim["games_cancelled"]) == (1, 1)
    seats = interim["by_seat"]
    assert isinstance(seats, list)
    assert [(s["n_of_N"], s["label"]) for s in seats] == [("0.5/2", "own"), ("1.5/2", None)]
    # no table size: the per-seat table is unknown (empty), never made up
    unknown = simulations_module.interim_batch_summary(games, games_planned=8, table_size=None)
    assert unknown["by_seat"] == []


def test_a_resumed_series_counts_its_rate_from_the_start_of_this_run(tmp_path: Path) -> None:
    batch = BatchSimulation(
        batch_id="b-resume",
        data_folder=tmp_path,
        deck_id="d",
        revision_id="r",
        pod_name="precon",
        opponent_paths=[],
        seeds=[1, 2, 3, 4],
        initial_games=[
            GameSummary("batch-b-resume-s1", 1, "finished", winner_seats=[0]),
            GameSummary("batch-b-resume-s2", 2, "finished", winner_seats=[1]),
        ],
        chunk_runner=lambda seeds: iter(()),
    )
    before = batch.to_dict()
    assert before["run_started_at"] is None and before["games_played_at_run_start"] is None
    batch.run_worker()
    after = batch.to_dict()
    assert after["run_started_at"] is not None
    assert after["games_played_at_run_start"] == 2


def _stop_after_four(
    store: StudioStore, folder: Path
) -> tuple[SimulationBatchManager, BatchSimulation]:
    """A series of 10 that is stopped after 4 finished games and one ``Cancelled`` row."""
    reached, release = threading.Event(), threading.Event()

    def runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
        yield from _interim_games(list(seeds)[:4], wins=3)
        yield GameSummary(
            game_id=f"batch-x-s{list(seeds)[4]}",
            seed=list(seeds)[4],
            status="failed",
            failure_class="Cancelled",
            failure_message="cancelled",
        )
        reached.set()
        assert release.wait(10)

    manager, batch = _start_interim(store, folder, runner)
    assert reached.wait(5)
    assert manager.cancel_batch(batch.batch_id)
    release.set()
    _wait(batch)
    assert batch.worker_done.wait(5) and batch.status == "cancelled"
    return manager, batch


def test_a_stopped_series_record_served_after_a_restart_is_still_a_stopped_one(
    tmp_path: Path,
) -> None:
    """The record of a stopped series is served again after a restart: it has no live-only keys,
    so only its status tells the page that it is a partial result (#1849 review)."""
    store = StudioStore.open(tmp_path / "studio")
    try:
        _, batch = _stop_after_four(store, tmp_path)
        client = TestClient(create_app(tmp_path))
        body = client.get(f"/api/simulations/batch/{batch.batch_id}").json()
        assert body["status"] == "cancelled"
        assert body["summary"]["games_completed"] == 4
        assert "summary_partial" not in body and "interim_summary" not in body
        assert _runs_in_store(store) == 0
    finally:
        store.close()


def test_a_resumed_series_shows_no_stale_summary_and_counts_the_latest_row_of_a_seed(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()

    def again(seeds: Sequence[int]) -> Iterator[GameSummary]:
        # the first seed of the rest is the one whose row said ``Cancelled``
        yield from _interim_games(list(seeds)[:2], wins=2)
        reached.set()
        assert release.wait(10)
        yield from _interim_games(list(seeds)[2:], wins=0)

    try:
        manager, first = _stop_after_four(store, tmp_path)
        assert first.to_dict()["summary"] is not None  # the stopped series keeps its result
        first.chunk_runner = again  # resume of a series in memory keeps its own runner
        resumed = manager.resume_batch(store, tmp_path, first.batch_id, workers=1)
        assert reached.wait(5)
        deadline = time.monotonic() + 5
        while len(resumed._games) < 7 and time.monotonic() < deadline:
            time.sleep(0.02)
        payload = resumed.to_dict()
        assert payload["status"] == "running"
        # no stale final result of the stopped run next to the interim of this one
        assert payload["summary"] is None
        interim = payload["interim_summary"]
        assert isinstance(interim, dict)
        # 4 + 2 finished games; the old ``Cancelled`` row of the replayed seed is gone
        assert (interim["games_completed"], interim["games_planned"]) == (6, 10)
        assert (interim["games_cancelled"], interim["games_failed"]) == (0, 0)
        release.set()
        _wait(resumed)
    finally:
        release.set()
        store.close()


# --- #1852: batch result integrity (resume row, draws, late cancel, planned N, aborted class) ---


def _rest_runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
    """The replay of a resumed series: every seed it is asked for is won by seat 0."""
    yield from _interim_games(seeds, wins=len(list(seeds)))


def test_a_resumed_series_counts_one_row_per_seed_in_the_final_result_and_the_evidence(
    tmp_path: Path,
) -> None:
    """Stop at 4 of 10, resume, finish: the old ``Cancelled`` row of the replayed seed is history,
    not a game: 10 planned, no failure, and the stored run says the same (#1852 point 1)."""
    store = StudioStore.open(tmp_path / "studio")
    try:
        manager, first = _stop_after_four(store, tmp_path)
        first.chunk_runner = _rest_runner
        resumed = manager.resume_batch(store, tmp_path, first.batch_id, workers=1)
        _wait(resumed)
        assert resumed.worker_done.wait(5) and resumed.status == "completed"
        payload = resumed.to_dict()
        summary = payload["summary"]
        assert isinstance(summary, dict)
        assert (payload["games_planned"], payload["games_failed"]) == (10, 0)
        assert (summary["games_planned"], summary["games_completed"]) == (10, 10)
        assert (summary["games_failed"], summary["games_cancelled"]) == (0, 0)
        assert summary["failure_summary"] == []
        games = payload["games"]
        assert isinstance(games, list) and len(games) == 10
        assert {g["status"] for g in games} == {"finished"}
        assert payload["run_id"] == f"batch-{first.batch_id}"
        # the resume drops the old row of a replayed seed; its trace is the record's
        # ``replayed_failures`` (#1857), never a row next to the new result (#1852)
        assert sum(1 for g in resumed._games if g.failure_class == "Cancelled") == 0
        row = store.connection.execute(
            "SELECT games_planned, games_completed, games_failed FROM simulation_run"
        ).fetchall()
        assert [tuple(r) for r in row] == [(10, 10, 0)]
        record = json.loads(
            (tmp_path / "games" / f"{first.batch_id}.series.json").read_text("utf-8")
        )
        assert record["status"] == "completed" and record["games_failed"] == 0
        assert len(record["games"]) == 10
    finally:
        store.close()


def test_the_final_aggregation_counts_the_latest_row_of_a_seed() -> None:
    games = [
        GameSummary("a", 1, "finished", winner_seats=[0]),
        GameSummary("b", 2, "failed", failure_class="Cancelled"),
        GameSummary("b", 2, "finished", winner_seats=[1]),
        GameSummary("c", 3, "failed", failure_class="BRIDGE_TIMEOUT"),
        GameSummary("c", 3, "failed", failure_class="Cancelled"),
    ]
    summary = simulations_module.aggregate_batch_results(games)
    assert (summary["games_planned"], summary["games_completed"]) == (3, 2)
    assert (summary["games_failed"], summary["games_cancelled"]) == (0, 1)
    assert summary["wins_fractional"] == 1.0 and summary["win_rate"] == 0.5
    latest = simulations_module.latest_row_per_game(games)
    assert [(g.game_id, g.status) for g in latest] == [
        ("a", "finished"),
        ("b", "finished"),
        ("c", "failed"),
    ]
    assert latest[2].failure_class == "Cancelled"


def test_two_failed_rows_with_the_default_seed_are_two_games_not_one() -> None:
    """An unreadable log gives a failed row with seed 0 (a default, not a seed): rows are told
    apart by their game id, so no failure is dropped from the evidence (G-SIM point 2)."""
    games = [
        GameSummary("batch-x-s3", 0, "failed", failure_class="ReadGameError"),
        GameSummary("batch-x-s7", 0, "failed", failure_class="ReadGameError"),
        GameSummary("batch-x-s0", 0, "finished", winner_seats=[0]),
    ]
    summary = simulations_module.aggregate_batch_results(games)
    assert (summary["games_planned"], summary["games_completed"], summary["games_failed"]) == (
        3,
        1,
        2,
    )
    interim = simulations_module.interim_batch_summary(games, games_planned=3, table_size=None)
    assert (interim["games_completed"], interim["games_failed"]) == (1, 2)


def test_a_draw_is_its_own_class_never_a_loss_in_the_aggregation_and_the_interim() -> None:
    """A finished game without a winner is neither won nor lost (G-SIM point 2). Real wins keep
    their share rule (1/k); the win rate base is the games with a winner. Whether the engine ever
    ends a game without a winner is UNKNOWN."""
    games = [
        GameSummary("a", 1, "finished", winner_seats=[0], table_size=2),
        GameSummary("b", 2, "finished", winner_seats=[1], table_size=2),
        GameSummary("c", 3, "finished", winner_seats=[], table_size=2),
        GameSummary("d", 4, "finished", winner_seats=[0, 1], table_size=2),
    ]
    summary = simulations_module.aggregate_batch_results(games, table_size=2)
    assert (summary["games_completed"], summary["games_decided"], summary["games_drawn"]) == (
        4,
        3,
        1,
    )
    assert summary["games_failed"] == 0 and summary["failure_summary"] == []
    assert summary["wins_fractional"] == 1.5 and summary["win_rate"] == 0.5
    table = summary["consistency_table"]
    assert isinstance(table, dict)
    rows = {r["metric_id"]: r for r in table["rows"]}  # type: ignore[union-attr]
    assert rows["win_rate"]["n_of_N"] == "1.5/3"
    assert "1 unentschieden" in str(rows["games_completed"]["display"])
    seats = summary["validity_block"]["seat_curve"]["seats"]  # type: ignore[index]
    assert {s["games"] for s in seats} == {3}
    interim = simulations_module.interim_batch_summary(
        games, games_planned=8, table_size=2, seat_labels=["own", None]
    )
    assert interim["games_drawn"] == 1 and interim["games_decided"] == 3
    assert interim["games_completed"] == 4 and interim["win_rate"] == 0.5
    assert [s["n_of_N"] for s in interim["by_seat"]] == ["1.5/3", "1.5/3"]  # type: ignore[union-attr]
    # only draws: the rate is unknown, never 0 % and never an interval
    only = simulations_module.aggregate_batch_results([games[2]], table_size=2)
    assert only["games_drawn"] == 1 and only["win_rate"] is None
    assert only["confidence_interval_95"] == {
        "lower": None,
        "upper": None,
        "lower_percent": None,
        "upper_percent": None,
    }
    only_interim = simulations_module.interim_batch_summary(
        [games[2]], games_planned=2, table_size=2
    )
    assert only_interim["win_rate"] is None
    assert [s["win_rate"] for s in only_interim["by_seat"]] == [None, None]  # type: ignore[union-attr]


def test_a_series_with_a_draw_reports_it_in_the_monitor_payload(tmp_path: Path) -> None:
    def runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
        for index, seed in enumerate(seeds):
            yield GameSummary(
                game_id=f"batch-x-s{seed}",
                seed=seed,
                status="finished",
                winner_seats=[] if index == 0 else [0],
                table_size=4,
                starting_player_seat=0,
            )

    store = StudioStore.open(tmp_path / "studio")
    try:
        _, batch = _start_interim(store, tmp_path, runner)
        _wait(batch)
        assert batch.worker_done.wait(5)
        payload = batch.to_dict()
        assert payload["games_drawn"] == 1 and payload["games_failed"] == 0
        summary = payload["summary"]
        assert isinstance(summary, dict)
        assert (summary["games_completed"], summary["games_decided"]) == (10, 9)
        assert summary["games_drawn"] == 1 and summary["win_rate"] == 1.0
    finally:
        store.close()


def test_a_cancel_between_the_final_result_and_the_completed_status_is_too_late_not_lost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The cancel arrives while the result is being stored (after the series took it): the series
    ends as ``completed`` with its run id, in memory and in the record, never ``running`` (#1852)."""
    store = StudioStore.open(tmp_path / "studio")
    holder: dict[str, BatchSimulation] = {}
    ready = threading.Event()
    real_save = simulations_module.save_batch_to_store

    def late_cancel(store_: StudioStore, batch: BatchSimulation, summary: dict[str, object]) -> str:
        assert ready.wait(5)
        holder["batch"].cancel()  # the user presses stop at this very moment
        return real_save(store_, batch, summary)

    monkeypatch.setattr(simulations_module, "save_batch_to_store", late_cancel)
    try:
        manager = SimulationBatchManager()
        batch = manager.start_batch(
            store,
            tmp_path,
            revision_id=_seed_test_deck(store),
            pod="precon",
            games_count=4,
            base_seed=900,
            workers=1,
            chunk_runner=_rest_runner,
        )
        holder["batch"] = batch
        ready.set()
        _wait(batch)
        assert batch.worker_done.wait(5)
        assert batch.status == "completed" and not batch.is_cancelled
        assert batch.run_id == f"batch-{batch.batch_id}"
        record = json.loads(
            (tmp_path / "games" / f"{batch.batch_id}.series.json").read_text("utf-8")
        )
        assert record["status"] == "completed" and record["run_id"] == batch.run_id
        assert _runs_in_store(store) == 1
    finally:
        store.close()


def test_a_cancel_before_the_result_is_taken_ends_the_series_as_cancelled_without_a_run(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    holder: dict[str, BatchSimulation] = {}
    ready = threading.Event()

    def runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
        yield from _interim_games(list(seeds)[:2], wins=1)
        assert ready.wait(5)
        holder["batch"].cancel()

    try:
        manager = SimulationBatchManager()
        batch = manager.start_batch(
            store,
            tmp_path,
            revision_id=_seed_test_deck(store),
            pod="precon",
            games_count=4,
            base_seed=910,
            workers=1,
            chunk_runner=runner,
        )
        holder["batch"] = batch
        ready.set()
        _wait(batch)
        assert batch.worker_done.wait(5)
        assert batch.status == "cancelled" and batch.run_id is None
        record = json.loads(
            (tmp_path / "games" / f"{batch.batch_id}.series.json").read_text("utf-8")
        )
        assert record["status"] == "cancelled"
        assert _runs_in_store(store) == 0
    finally:
        store.close()


def test_a_stopped_series_summary_names_the_planned_n_and_counts_aborted_apart(
    tmp_path: Path,
) -> None:
    """4 finished games and one aborted row of 10 seeds: the summary says 4/10 (not 5 rows), and
    the aborted game is its own class, not a failure (#1852 points 4 and 5)."""
    store = StudioStore.open(tmp_path / "studio")
    try:
        _, batch = _stop_after_four(store, tmp_path)
        payload = batch.to_dict()
        summary = payload["summary"]
        assert isinstance(summary, dict)
        assert summary["games_planned"] == 10 and payload["games_planned"] == 10
        assert (summary["games_completed"], summary["games_failed"]) == (4, 0)
        assert summary["games_cancelled"] == 1 and summary["failure_summary"] == []
        assert (payload["games_failed"], payload["games_cancelled"]) == (0, 1)
        table = summary["consistency_table"]
        assert isinstance(table, dict)
        rows = {r["metric_id"]: r for r in table["rows"]}  # type: ignore[union-attr]
        assert rows["games_completed"]["n_of_N"] == "4/10"
        assert rows["games_completed"]["N"] == 10
        assert rows["games_completed"]["display"] == (
            "4/10 abgeschlossen, 0 fehlgeschlagen, 1 abgebrochen, 0 unentschieden"
        )
        assert rows["rounds_to_finish"]["n_of_N"] == "4/5"  # the games that started, see below
        assert rows["rounds_to_finish"]["not_reached"] == 1
        record = json.loads(
            (tmp_path / "games" / f"{batch.batch_id}.series.json").read_text("utf-8")
        )
        assert record["summary"]["games_planned"] == 10
        assert record["games_cancelled"] == 1 and record["games_failed"] == 0
    finally:
        store.close()


def test_a_failed_game_stays_a_failure_next_to_an_aborted_one() -> None:
    games = [
        GameSummary("a", 1, "finished", winner_seats=[0]),
        GameSummary("b", 2, "failed", failure_class="BRIDGE_TIMEOUT"),
        GameSummary("c", 3, "failed", failure_class="Cancelled"),
    ]
    summary = simulations_module.aggregate_batch_results(games, games_planned=5)
    assert (summary["games_failed"], summary["games_cancelled"]) == (1, 1)
    assert summary["failure_summary"] == [{"reason": "BRIDGE_TIMEOUT", "count": 1}]
    assert summary["games_planned"] == 5


def test_the_interim_counts_the_latest_row_of_a_seed_in_every_class_and_seat() -> None:
    games = [
        GameSummary("a", 1, "finished", winner_seats=[0], table_size=2),
        GameSummary("b", 2, "failed", failure_class="Cancelled"),
        GameSummary("b", 2, "finished", winner_seats=[1], table_size=2),
    ]
    interim = simulations_module.interim_batch_summary(
        games, games_planned=3, table_size=2, seat_labels=["own", None]
    )
    assert (interim["games_completed"], interim["games_cancelled"], interim["games_failed"]) == (
        2,
        0,
        0,
    )
    assert [s["n_of_N"] for s in interim["by_seat"]] == ["1/2", "1/2"]  # type: ignore[union-attr]


def test_a_resumed_series_takes_a_stop_again_after_it_completed_with_a_failed_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A completed series with a failed row is resumable; until its worker has the lock a stop
    must count, so the resume clears the ``finalizing`` mark of the first run (#1852)."""

    def runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
        yield from _interim_games(list(seeds)[:-1], wins=1)
        yield GameSummary(
            game_id=f"batch-x-s{list(seeds)[-1]}",
            seed=list(seeds)[-1],
            status="failed",
            failure_class="BRIDGE_TIMEOUT",
        )

    store = StudioStore.open(tmp_path / "studio")
    try:
        manager, batch = _start_interim(store, tmp_path, runner)
        _wait(batch)
        assert batch.worker_done.wait(5) and batch.status == "completed"
        assert batch._finalizing  # the first run took its result
        monkeypatch.setattr(batch, "run_worker", lambda **kwargs: None)
        manager.resume_batch(store, tmp_path, batch.batch_id, workers=1)
        assert not batch._finalizing
        batch.cancel()
        assert batch.is_cancelled
    finally:
        store.close()


def test_a_batch_that_holds_two_rows_of_one_game_counts_the_latest_in_every_view(
    tmp_path: Path,
) -> None:
    """Defence in depth: whatever puts a second row of a game into the series (the resume drops
    the old one), the monitor payload, the summary and the games list read the latest row."""
    batch = BatchSimulation(
        batch_id="dup",
        data_folder=tmp_path,
        deck_id="d",
        revision_id="r",
        pod_name="precon",
        opponent_paths=[],
        seeds=[1, 2],
        chunk_runner=lambda seeds: iter(()),
    )
    batch._add_game(batch._failed(1, "Cancelled", "stopped"))
    batch._add_game(GameSummary("batch-dup-s1", 1, "finished", winner_seats=[0]))
    batch._add_game(GameSummary("batch-dup-s2", 2, "finished", winner_seats=[1]))
    payload = batch.to_dict()
    assert (payload["games_completed"], payload["games_failed"], payload["games_cancelled"]) == (
        2,
        0,
        0,
    )
    assert [g["status"] for g in payload["games"]] == ["finished", "finished"]  # type: ignore[union-attr]
    interim = payload["interim_summary"]
    assert isinstance(interim, dict) and interim["games_cancelled"] == 0
    summary = batch._aggregate_games(batch._games_in_seed_order())
    assert (summary["games_completed"], summary["games_cancelled"], summary["games_planned"]) == (
        2,
        0,
        2,
    )


def test_the_rounds_statistic_of_a_stopped_series_censors_over_the_games_that_started(
    tmp_path: Path,
) -> None:
    """Stop at 4 finished games (6 rounds each) and one aborted game of 10: the median is
    computed over the 5 games that started; the 5 that never started are missing data, not
    censored games, and the text says so (#1854 review P2-1, G-SIM point 2)."""
    store = StudioStore.open(tmp_path / "studio")
    try:
        _, batch = _stop_after_four(store, tmp_path)
        summary = batch.to_dict()["summary"]
        assert isinstance(summary, dict)
        table = summary["consistency_table"]
        assert isinstance(table, dict)
        rows = {r["metric_id"]: r for r in table["rows"]}  # type: ignore[union-attr]
        rounds = rows["rounds_to_finish"]
        assert rounds["quartiles"]["median"] == 6  # not None: the 5 never-started games do not rank
        assert (rounds["n"], rounds["N"], rounds["n_of_N"]) == (4, 5, "4/5")
        assert (rounds["reached"], rounds["not_reached"]) == (4, 1)
        assert (rounds["started"], rounds["not_started"]) == (5, 5)
        assert rounds["display"] == (
            "Median Runde 6 (4/5 erreicht, 1 nicht erreicht; 5 von 10 geplanten nie gestartet "
            "(fehlend, nicht zensiert))"
        )
        # the planned N stays in the counts row and the summary
        assert rows["games_completed"]["n_of_N"] == "4/10" and summary["games_planned"] == 10
    finally:
        store.close()


# --- #1857: a resume keeps the trace of the failed or stopped rows it replaces ------------------


def _replay_start(
    store: StudioStore,
    folder: Path,
    manager: SimulationBatchManager,
    plan: dict[int, list[str]],
    *,
    games: int = 6,
) -> BatchSimulation:
    """A series of ``games`` (seeds 700..): per seed ``plan`` lists the failure classes of its
    next attempts (``Cancelled`` is a stopped row); once the list is empty the seed is won by
    seat 0 (even seeds) or seat 1. Rows carry the real game ids of the batch."""
    holder: list[BatchSimulation] = []
    ready = threading.Event()

    def runner(seeds: Sequence[int]) -> Iterator[GameSummary]:
        assert ready.wait(5)
        yield from _replay_rows(holder[0], plan, seeds)

    batch = manager.start_batch(
        store,
        folder,
        revision_id=_seed_test_deck(store),
        pod="precon",
        games_count=games,
        base_seed=700,
        workers=1,
        chunk_runner=runner,
    )
    holder.append(batch)
    ready.set()
    _wait(batch)
    assert batch.worker_done.wait(5)
    batch.chunk_runner = lambda seeds: _replay_rows(batch, plan, seeds)
    return batch


def _replay_rows(
    batch: BatchSimulation, plan: dict[int, list[str]], seeds: Sequence[int]
) -> Iterator[GameSummary]:
    for seed in seeds:
        attempts = plan.get(seed, [])
        if attempts:
            failure = attempts.pop(0)
            yield GameSummary(
                game_id=batch.game_id_of(seed),
                seed=seed,
                status="failed",
                failure_class=failure,
                failure_message="planned failure",
            )
            continue
        won = seed % 2 == 0
        yield GameSummary(
            game_id=batch.game_id_of(seed),
            seed=seed,
            status="finished",
            winner_seats=[0] if won else [1],
            rounds=6,
            candidate_won=won,
            table_size=4,
            starting_player_seat=0,
        )


def _resume(
    store: StudioStore, folder: Path, manager: SimulationBatchManager, batch: BatchSimulation
) -> BatchSimulation:
    resumed = manager.resume_batch(store, folder, batch.batch_id, workers=1)
    _wait(resumed)
    assert resumed.worker_done.wait(5)
    return resumed


def _replayed(payload: dict[str, object]) -> list[dict[str, object]]:
    value = payload["replayed_failures"]
    assert isinstance(value, list)
    return value  # type: ignore[return-value]


def _record_of(folder: Path, batch: BatchSimulation) -> dict[str, object]:
    return json.loads((folder / "games" / f"{batch.batch_id}.series.json").read_text("utf-8"))  # type: ignore[no-any-return]


def _run_row(store: StudioStore) -> list[tuple[object, ...]]:
    rows = store.connection.execute(
        "SELECT games_planned, games_completed, games_failed, wins_fractional, win_rate "
        "FROM simulation_run"
    ).fetchall()
    return [tuple(r) for r in rows]


def test_a_failed_seed_that_succeeds_after_a_resume_leaves_its_trace_in_the_record(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        manager = SimulationBatchManager()
        batch = _replay_start(store, tmp_path, manager, {702: ["TimeoutExpired"]})
        first = batch.to_dict()
        assert (first["games_completed"], first["games_failed"]) == (5, 1)
        assert first["replayed_failures"] == []  # nothing is replayed yet
        first_run = _run_row(store)
        assert [r[:3] for r in first_run] == [(6, 5, 1)]
        resumed = _resume(store, tmp_path, manager, batch)
        payload = resumed.to_dict()
        assert (payload["games_completed"], payload["games_failed"]) == (6, 0)
        assert _replayed(payload) == [
            {
                "game_id": batch.game_id_of(702),
                "seed": 702,
                "class": "timeout",
                "attempts": 1,
                "last_error_class": "TimeoutExpired",
            }
        ]
        # the figures are the latest row of each game: the failure does not change them
        assert [r[:3] for r in _run_row(store)] == [(6, 6, 0)]
        assert _replayed(_record_of(tmp_path, batch)) == _replayed(payload)
        # the history is not in the summary, the execution identity or the stored run
        assert "replayed" not in json.dumps(payload["summary"])
        assert "replayed" not in json.dumps(payload["execution"])
    finally:
        store.close()


def test_a_stopped_series_that_is_resumed_records_only_the_row_that_existed(
    tmp_path: Path,
) -> None:
    """A stop at 4 finished games and one ``Cancelled`` row: the resume replays that one game;
    the five games that never started have no row and no entry; the class is ``cancelled``."""
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()
    holder: list[BatchSimulation] = []
    ready = threading.Event()

    def stopping(seeds: Sequence[int]) -> Iterator[GameSummary]:
        assert ready.wait(5)
        ordered = list(seeds)
        yield from _replay_rows(holder[0], {}, ordered[:4])
        yield GameSummary(
            game_id=holder[0].game_id_of(ordered[4]),
            seed=ordered[4],
            status="failed",
            failure_class="Cancelled",
            failure_message="cancelled",
        )
        reached.set()
        assert release.wait(10)

    try:
        manager = SimulationBatchManager()
        batch = manager.start_batch(
            store,
            tmp_path,
            revision_id=_seed_test_deck(store),
            pod="precon",
            games_count=10,
            base_seed=700,
            workers=1,
            chunk_runner=stopping,
        )
        holder.append(batch)
        ready.set()
        assert reached.wait(5)
        assert manager.cancel_batch(batch.batch_id)
        release.set()
        _wait(batch)
        assert batch.worker_done.wait(5) and batch.status == "cancelled"
        assert _replayed(batch.to_dict()) == []
        batch.chunk_runner = lambda seeds: _replay_rows(batch, {}, seeds)
        resumed = _resume(store, tmp_path, manager, batch)
        assert resumed.status == "completed"
        assert _replayed(resumed.to_dict()) == [
            {
                "game_id": batch.game_id_of(704),
                "seed": 704,
                "class": "cancelled",
                "attempts": 1,
                "last_error_class": "Cancelled",
            }
        ]
        assert _replayed(_record_of(tmp_path, batch)) == _replayed(resumed.to_dict())
    finally:
        release.set()
        store.close()


def test_two_resumes_add_up_the_attempts_of_a_game_and_a_failure_is_never_downgraded(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        manager = SimulationBatchManager()
        plan = {
            702: ["TimeoutExpired", "BRIDGE_TIMEOUT"],
            703: ["ChunkProcessExited", "Cancelled"],
            705: ["Boom"],
        }
        batch = _replay_start(store, tmp_path, manager, plan)
        _resume(store, tmp_path, manager, batch)  # 702 and 703 fail again, 705 now succeeds
        mid = batch.to_dict()
        assert [(e["seed"], e["attempts"]) for e in _replayed(mid)] == [
            (702, 1),
            (703, 1),
            (705, 1),
        ]
        assert (mid["games_completed"], mid["games_failed"], mid["games_cancelled"]) == (4, 1, 1)
        _resume(store, tmp_path, manager, batch)
        final = batch.to_dict()
        assert (final["games_completed"], final["games_failed"]) == (6, 0)
        assert [
            (e["seed"], e["class"], e["attempts"], e["last_error_class"]) for e in _replayed(final)
        ] == [
            (702, "timeout", 2, "BRIDGE_TIMEOUT"),
            (703, "failed", 2, "Cancelled"),  # the later stop does not turn the failure away
            (705, "failed", 1, "Boom"),
        ]
        assert _replayed(_record_of(tmp_path, batch)) == _replayed(final)
    finally:
        store.close()


def test_the_history_survives_a_restart_in_the_record_and_in_the_route(tmp_path: Path) -> None:
    """In-memory resume, then a restart (a new manager reads the record): the attempts keep
    adding up; the route serves the history from the record."""
    store = StudioStore.open(tmp_path / "studio")
    try:
        manager = SimulationBatchManager()
        plan = {702: ["TimeoutExpired", "TimeoutExpired", "Boom"]}
        batch = _replay_start(store, tmp_path, manager, plan)
        _resume(store, tmp_path, manager, batch)  # 702 fails again: record says attempts 1
        client = TestClient(create_app(tmp_path))
        served = client.get(f"/api/simulations/batch/{batch.batch_id}").json()
        assert served["status"] == "completed" and served["games_failed"] == 1
        assert [(e["seed"], e["attempts"]) for e in served["replayed_failures"]] == [(702, 1)]

        restarted = SimulationBatchManager()  # a new process: nothing in memory
        holder: list[BatchSimulation] = []
        ready = threading.Event()

        def replay(seeds: Sequence[int]) -> Iterator[GameSummary]:
            assert ready.wait(5)  # the runner needs the resumed batch for its game ids
            yield from _replay_rows(holder[0], plan, seeds)

        resumed = restarted.resume_batch(
            store,
            tmp_path,
            batch.batch_id,
            workers=1,
            chunk_runner=replay,
        )
        holder.append(resumed)
        ready.set()
        _wait(resumed)
        assert resumed.worker_done.wait(5)
        # the record's failed row was dropped once more: 2 attempts, the game fails again (Boom)
        assert [(e["seed"], e["attempts"]) for e in _replayed(resumed.to_dict())] == [(702, 2)]
        assert resumed.to_dict()["games_failed"] == 1
        # a third resume of the restarted series (in memory again) succeeds
        again = _resume(store, tmp_path, restarted, resumed)
        final = _replayed(again.to_dict())
        assert [(e["seed"], e["class"], e["attempts"]) for e in final] == [(702, "timeout", 3)]
        served = client.get(f"/api/simulations/batch/{batch.batch_id}").json()
        assert served["replayed_failures"] == final and served["games_failed"] == 0
    finally:
        store.close()


def test_a_record_without_the_key_is_served_without_it_and_loads_as_no_history(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        manager = SimulationBatchManager()
        batch = _replay_start(store, tmp_path, manager, {702: ["Boom"]})
        path = tmp_path / "games" / f"{batch.batch_id}.series.json"
        record = json.loads(path.read_text("utf-8"))
        del record["replayed_failures"]  # a record written before #1857
        path.write_text(json.dumps(record), encoding="utf-8")
        served = TestClient(create_app(tmp_path)).get(f"/api/simulations/batch/{batch.batch_id}")
        assert "replayed_failures" not in served.json()  # unknown, not an empty history
        loaded = BatchSimulation.from_saved_series(
            tmp_path, batch.batch_id, chunk_runner=lambda s: iter(())
        )
        assert loaded.to_dict()["replayed_failures"] == []
        # the failed row of the old record is still dropped by a resume and is not lost
        resumed = SimulationBatchManager().resume_batch(
            store, tmp_path, batch.batch_id, workers=1, chunk_runner=lambda seeds: iter(())
        )
        _wait(resumed)
        assert resumed.worker_done.wait(5)
        entries = _replayed(resumed.to_dict())
        assert [(e["seed"], e["attempts"], e["last_error_class"]) for e in entries] == [
            (702, 1, "Boom")
        ]
    finally:
        store.close()


def test_the_replay_history_changes_no_figure_the_evidence_reads(tmp_path: Path) -> None:
    """A series that failed two seeds and replayed them, against a series with the same final
    games and no failure: the summary, the stored run and the card rows are identical."""
    outcomes: list[tuple[object, ...]] = []
    for index in range(2):
        folder = tmp_path / f"s{index}"
        folder.mkdir()
        store = StudioStore.open(folder / "studio")
        try:
            manager = SimulationBatchManager()
            plan = {702: ["TimeoutExpired"], 704: ["Cancelled"]} if index == 0 else {}
            batch = _replay_start(store, folder, manager, plan)
            final = _resume(store, folder, manager, batch) if plan else batch
            payload = final.to_dict()
            summary = payload["summary"]
            assert isinstance(summary, dict)
            run = store.connection.execute(
                "SELECT games_planned, games_completed, games_failed, wins_fractional, win_rate, "
                "table_size FROM simulation_run"
            ).fetchall()
            cards = store.connection.execute(
                "SELECT card_name, games_completed FROM simulation_card ORDER BY card_name"
            ).fetchall()
            outcomes.append(
                (
                    json.dumps(summary, sort_keys=True, default=str),
                    [tuple(r) for r in run],
                    [tuple(r) for r in cards],
                    (
                        payload["games_completed"],
                        payload["games_failed"],
                        payload["games_cancelled"],
                    ),
                    len(_replayed(payload)),
                )
            )
        finally:
            store.close()
    replayed, clean = outcomes
    assert (replayed[-1], clean[-1]) == (2, 0)
    assert replayed[:-1] == clean[:-1]
    assert replayed[1] == [(6, 6, 0, 3.0, 0.5, 4)]


def test_the_helpers_classify_and_read_a_replay_history_without_trusting_it() -> None:
    classify = simulations_module.replay_class_of
    assert classify("TimeoutExpired", cancelled=False) == "timeout"
    assert classify("BRIDGE_TIMEOUT", cancelled=False) == "timeout"
    assert classify("Cancelled", cancelled=True) == "cancelled"
    assert classify("NotPlayed", cancelled=False) == "failed"
    assert classify(None, cancelled=False) == "failed"
    read = simulations_module.replayed_failures_from_record
    assert read(None) == [] and read({"a": 1}) == []
    entries = read(
        [
            {
                "game_id": "g1",
                "seed": 5,
                "class": "timeout",
                "attempts": 2,
                "last_error_class": "x",
            },
            {"game_id": "g2", "attempts": 1, "class": "weird"},  # unknown class counts as failed
            {"game_id": "g3", "attempts": 0},  # not a replay
            {"game_id": "", "attempts": 1},
            {"game_id": "g4", "attempts": True},
            "not a dict",
        ]
    )
    assert [(e.game_id, e.seed, e.kind, e.attempts, e.last_error_class) for e in entries] == [
        ("g1", 5, "timeout", 2, "x"),
        ("g2", None, "failed", 1, None),
    ]


def test_a_dropped_row_of_a_game_the_plan_does_not_name_keeps_its_entry_with_an_unknown_seed(
    tmp_path: Path,
) -> None:
    """The trace is never skipped for lack of a seed: the seed comes from the plan, else unknown."""
    batch = BatchSimulation(
        batch_id="trace",
        data_folder=tmp_path,
        deck_id="d",
        revision_id="r",
        pod_name="precon",
        opponent_paths=[],
        seeds=[1, 2],
        chunk_runner=lambda seeds: iter(()),
    )
    batch.note_replayed([("batch-trace-s2", "Boom", False), ("batch-other-s9", None, False)])
    batch.note_replayed([("batch-trace-s2", "Cancelled", True)])
    entries = _replayed(batch.to_dict())
    assert [(e["game_id"], e["seed"], e["class"], e["attempts"]) for e in entries] == [
        ("batch-trace-s2", 2, "failed", 2),
        ("batch-other-s9", None, "failed", 1),
    ]
    assert entries[1]["last_error_class"] is None  # unknown stays unknown


def test_a_stopped_series_resumed_after_a_restart_keeps_the_stop_apart_from_failures(
    tmp_path: Path,
) -> None:
    """Stop (4 finished, one ``Cancelled`` row), then a new manager resumes from the record: the
    stop is a ``cancelled`` entry, never a failure (G-SIM point 2); five games never started."""
    store = StudioStore.open(tmp_path / "studio")
    reached, release = threading.Event(), threading.Event()
    holder: list[BatchSimulation] = []
    ready = threading.Event()

    def stopping(seeds: Sequence[int]) -> Iterator[GameSummary]:
        assert ready.wait(5)
        ordered = list(seeds)
        yield from _replay_rows(holder[0], {}, ordered[:4])
        yield GameSummary(
            game_id=holder[0].game_id_of(ordered[4]),
            seed=ordered[4],
            status="failed",
            failure_class="Cancelled",
            failure_message="cancelled",
        )
        reached.set()
        assert release.wait(10)

    try:
        manager = SimulationBatchManager()
        batch = manager.start_batch(
            store,
            tmp_path,
            revision_id=_seed_test_deck(store),
            pod="precon",
            games_count=10,
            base_seed=700,
            workers=1,
            chunk_runner=stopping,
        )
        holder.append(batch)
        ready.set()
        assert reached.wait(5)
        assert manager.cancel_batch(batch.batch_id)
        release.set()
        _wait(batch)
        assert batch.worker_done.wait(5) and batch.status == "cancelled"
        restarted = SimulationBatchManager()
        again: list[BatchSimulation] = []
        ready_again = threading.Event()

        def replay_again(seeds: Sequence[int]) -> Iterator[GameSummary]:
            assert ready_again.wait(5)
            yield from _replay_rows(again[0], {}, seeds)

        resumed = restarted.resume_batch(
            store,
            tmp_path,
            batch.batch_id,
            workers=1,
            chunk_runner=replay_again,
        )
        again.append(resumed)
        ready_again.set()
        _wait(resumed)
        assert resumed.worker_done.wait(5) and resumed.status == "completed"
        assert [
            (e["seed"], e["class"], e["attempts"], e["last_error_class"])
            for e in _replayed(resumed.to_dict())
        ] == [(704, "cancelled", 1, "Cancelled")]
    finally:
        release.set()
        store.close()


# --- #1858: batch table_size 2..8 seats across manager, web API, and CLI ------------------------


@pytest.mark.parametrize("table_size", (2, 3, 4, 5, 6, 7, 8))
def test_batch_start_and_api_support_table_size_two_to_eight(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    table_size: int,
) -> None:
    from commander_lab.studio.launch import pod_opponent_ids

    expected_opponents = list(pod_opponent_ids("precon", table_size - 1))
    seen_deck_counts: list[int] = []

    def mock_executor(**kwargs: object) -> dict[str, object]:
        deck_paths = kwargs.get("deck_paths")
        assert isinstance(deck_paths, list)
        seen_deck_counts.append(len(deck_paths))
        return {"status": "finished", "winner_seats": [0], "decision_count": 8, "rounds": 6}

    # 1. Manager start_batch
    mgr_dir = tmp_path / "mgr"
    mgr_dir.mkdir()
    store = StudioStore.open(mgr_dir)
    try:
        rev_id = _seed_test_deck(store)
        mgr = SimulationBatchManager()
        batch = mgr.start_batch(
            store,
            mgr_dir,
            revision_id=rev_id,
            pod="precon",
            table_size=table_size,
            games_count=2,
            base_seed=100,
            game_executor=mock_executor,
        )
        _wait(batch)
        assert batch.worker_done.wait(5)
        assert batch.status == "completed"
        assert batch.opponent_ids == expected_opponents
        assert len(batch.opponent_paths) == table_size - 1
        payload = batch.to_dict()
        assert payload["table_size"] == table_size
        assert payload["opponent_ids"] == expected_opponents
        assert payload["validity_block"]["seat_curve"]["reference_comparable"] is (  # type: ignore[index]
            table_size == 4
        )
        assert payload["summary"]["validity_block"]["seat_curve"]["reference_comparable"] is (  # type: ignore[index]
            table_size == 4
        )
        row = store.connection.execute(
            "SELECT table_size, opponent_ids FROM simulation_run WHERE run_id = ?",
            (batch.run_id,),
        ).fetchone()
        assert row is not None
        assert row["table_size"] == table_size
        assert json.loads(row["opponent_ids"]) == expected_opponents
    finally:
        store.close()

    # 2. Web API POST /api/simulations/batch
    api_dir = tmp_path / "api"
    api_dir.mkdir()
    api_store = StudioStore.open(api_dir)
    try:
        api_rev_id = _seed_test_deck(api_store)
    finally:
        api_store.close()

    api_mgr = SimulationBatchManager()
    orig_start = api_mgr.start_batch

    def start_with_mock(
        s: StudioStore,
        folder: str | Path,
        **kwargs: object,
    ) -> BatchSimulation:
        kwargs["game_executor"] = mock_executor
        return orig_start(s, folder, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(api_mgr, "start_batch", start_with_mock)
    monkeypatch.setattr(simulations_module, "simulation_manager", api_mgr)
    client = TestClient(create_app(api_dir), headers={"X-Studio": "1"})
    res = client.post(
        "/api/simulations/batch",
        json={
            "revision_id": api_rev_id,
            "pod": "precon",
            "table_size": table_size,
            "games_count": 2,
            "base_seed": 200,
        },
    )
    assert res.status_code == 200, res.text
    started = res.json()
    assert started["table_size"] == table_size
    api_batch = api_mgr.get_batch(started["batch_id"])
    assert api_batch is not None
    _wait(api_batch)
    assert api_batch.worker_done.wait(5)
    got = client.get(f"/api/simulations/batch/{started['batch_id']}").json()
    assert got["table_size"] == table_size
    assert got["opponent_ids"] == expected_opponents
    assert got["validity_block"]["seat_curve"]["reference_comparable"] is (table_size == 4)
    check_store = StudioStore.open(api_dir)
    try:
        api_row = check_store.connection.execute(
            "SELECT table_size FROM simulation_run WHERE run_id = ?",
            (api_batch.run_id,),
        ).fetchone()
        assert api_row is not None and api_row["table_size"] == table_size
    finally:
        check_store.close()
    assert seen_deck_counts == [table_size] * 4


def test_batch_table_size_negative_controls_and_play_stays_at_six(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from commander_lab.studio import launch

    def mock_executor(**kwargs: object) -> dict[str, object]:
        return {"status": "finished", "winner_seats": [0], "decision_count": 5, "rounds": 4}

    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
        mgr = SimulationBatchManager()
        api_mgr = SimulationBatchManager()
        orig_start = api_mgr.start_batch

        def start_with_mock(
            s: StudioStore,
            folder: str | Path,
            **kwargs: object,
        ) -> BatchSimulation:
            kwargs["game_executor"] = mock_executor
            return orig_start(s, folder, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(api_mgr, "start_batch", start_with_mock)
        monkeypatch.setattr(simulations_module, "simulation_manager", api_mgr)
        client = TestClient(create_app(tmp_path), headers={"X-Studio": "1"})

        # Out-of-bounds table_size (1 and 9)
        for bad_size in (1, 9):
            with pytest.raises(ValueError, match="1 to 7 opponents"):
                mgr.start_batch(
                    store,
                    tmp_path,
                    revision_id=rev_id,
                    pod="precon",
                    table_size=bad_size,
                    games_count=1,
                    game_executor=mock_executor,
                )
            res = client.post(
                "/api/simulations/batch",
                json={"revision_id": rev_id, "pod": "precon", "table_size": bad_size},
            )
            assert res.status_code == 422, res.text

        # Opponent count mismatch: table_size=5 with 3 opponents
        three_opps = list(launch.pod_opponent_ids("precon", 3))
        with pytest.raises(ValueError, match="braucht 4 Gegner, angegeben sind 3"):
            mgr.start_batch(
                store,
                tmp_path,
                revision_id=rev_id,
                pod="precon",
                opponent_ids=three_opps,
                table_size=5,
                games_count=1,
                game_executor=mock_executor,
            )
        mismatch = client.post(
            "/api/simulations/batch",
            json={
                "revision_id": rev_id,
                "pod": "precon",
                "opponent_ids": three_opps,
                "table_size": 5,
            },
        )
        assert mismatch.status_code == 422 and "braucht 4 Gegner" in mismatch.text

        # Unknown pod with table_size=6
        with pytest.raises(ValueError, match="Unbekannter Gegnertisch"):
            mgr.start_batch(
                store,
                tmp_path,
                revision_id=rev_id,
                pod="unknown-pod",
                table_size=6,
                games_count=1,
                game_executor=mock_executor,
            )
        bad_pod = client.post(
            "/api/simulations/batch",
            json={"revision_id": rev_id, "pod": "unknown-pod", "table_size": 6},
        )
        assert bad_pod.status_code == 422 and "Unbekannter Gegnertisch" in bad_pod.text

        # Lock rollback to 6: 7 and 8 are blocked, 6 stays allowed
        monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 6)
        for locked_size in (7, 8):
            with pytest.raises(ValueError, match=f"tables of {locked_size} seats are locked"):
                mgr.start_batch(
                    store,
                    tmp_path,
                    revision_id=rev_id,
                    pod="precon",
                    table_size=locked_size,
                    games_count=1,
                    game_executor=mock_executor,
                )
            locked_res = client.post(
                "/api/simulations/batch",
                json={"revision_id": rev_id, "pod": "precon", "table_size": locked_size},
            )
            assert locked_res.status_code == 422
            assert f"tables of {locked_size} seats are locked" in locked_res.json()["detail"]

        six_batch = mgr.start_batch(
            store,
            tmp_path,
            revision_id=rev_id,
            pod="precon",
            table_size=6,
            games_count=1,
            game_executor=mock_executor,
        )
        _wait(six_batch)
        assert six_batch.worker_done.wait(5)
        assert six_batch.status == "completed"
        six_res = client.post(
            "/api/simulations/batch",
            json={"revision_id": rev_id, "pod": "precon", "table_size": 6, "games_count": 1},
        )
        assert six_res.status_code == 200 and six_res.json()["table_size"] == 6
        six_api = api_mgr.get_batch(six_res.json()["batch_id"])
        assert six_api is not None
        _wait(six_api)
        assert six_api.worker_done.wait(5)

        # PLAY stays capped at 6 seats even when SIMULATE lock is 8
        monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 8)
        assert launch.MAX_RELEASED_PLAY_SEATS == 6
        play_seven = client.post(
            "/api/games",
            json={
                "revision_id": rev_id,
                "opponent_ids": list(launch.pod_opponent_ids("precon", 6)),
                "seed": 1,
                "human_seats": [0],
            },
        )
        assert play_seven.status_code == 422, play_seven.text
    finally:
        store.close()


def test_cli_simulate_passes_table_size_and_rejects_invalid_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from commander_lab.studio.__main__ import main as studio_main

    store = StudioStore.open(tmp_path)
    try:
        rev_id = _seed_test_deck(store)
    finally:
        store.close()

    captured_kwargs: list[dict[str, object]] = []
    orig_start = SimulationBatchManager.start_batch

    def fake_start(
        self: SimulationBatchManager,
        s: StudioStore,
        folder: str | Path,
        **kwargs: object,
    ) -> BatchSimulation:
        captured_kwargs.append(dict(kwargs))
        kwargs["game_executor"] = lambda **_kw: {
            "status": "finished",
            "winner_seats": [0],
            "decision_count": 3,
            "rounds": 4,
        }
        return orig_start(self, s, folder, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(SimulationBatchManager, "start_batch", fake_start)
    rc = studio_main(
        [
            "--data",
            str(tmp_path),
            "simulate",
            "--revision",
            rev_id,
            "--pod",
            "precon",
            "--table-size",
            "7",
            "--count",
            "1",
        ]
    )
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert captured_kwargs[-1]["table_size"] == 7
    payload = json.loads(out.out)
    assert payload["table_size"] == 7

    monkeypatch.setattr(SimulationBatchManager, "start_batch", orig_start)
    bad_rc = studio_main(
        [
            "--data",
            str(tmp_path),
            "simulate",
            "--revision",
            rev_id,
            "--table-size",
            "9",
            "--count",
            "1",
        ]
    )
    bad_out = capsys.readouterr()
    assert bad_rc == 2
    assert "1 to 7 opponents" in bad_out.err and "Traceback" not in bad_out.err


def test_a_resume_whose_run_row_check_fails_is_not_listed_as_completed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = StudioStore.open(tmp_path)
    try:
        first = _start(SimulationBatchManager(), store, tmp_path, _seed_test_deck(store), 10)
        _wait(first)
        assert first.worker_done.wait(5)

        for seed in first.seeds:  # every game of the series has a finished log
            (games.games_folder(tmp_path) / f"batch-{first.batch_id}-s{seed}.jsonl").write_text(
                "{}"
            )

        def finished(_folder: Path, game_id: str, **_kwargs: object) -> GameSummary:
            seed = int(game_id.rsplit("-s", 1)[1])
            return GameSummary(game_id=game_id, seed=seed, status="finished")

        def locked(*_args: object) -> bool:
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(simulations_module, "extract_game_log_telemetry", finished)
        monkeypatch.setattr(simulations_module, "_run_row_holds", locked)
        manager = SimulationBatchManager()
        with pytest.raises(sqlite3.OperationalError):
            manager.resume_batch(store, tmp_path, first.batch_id, workers=1)
        assert manager.get_batch(first.batch_id) is None
        assert _reservations(tmp_path) == []
    finally:
        store.close()


def _process_alive(pid: int) -> bool:
    """A zombie (dead, not yet reaped by its new parent) counts as gone."""
    stat = Path(f"/proc/{pid}/stat")
    try:
        return stat.read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc process states")
def test_chunk_timeout_ends_the_play_batch_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The watchdog must end what play-batch started (its bridge JVM), not only play-batch."""
    pid_file = tmp_path / "child.pid"
    fake = tmp_path / "fake-play-batch"
    fake.write_text(
        f"#!{sys.executable}\n"
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],\n"
        "                         stdout=subprocess.DEVNULL)\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    batch = simulations_module.BatchSimulation(
        batch_id="b-timeout",
        data_folder=tmp_path,
        deck_id="chulane",
        revision_id="rev-1",
        pod_name="precon",
        opponent_paths=[],
        opponent_ids=["opp-a", "opp-b", "opp-c"],
        seeds=[1000],
    )
    monkeypatch.setattr(simulations_module, "CHUNK_SECONDS_PER_GAME", 2.0)
    monkeypatch.setattr(simulations_module.sys, "executable", str(fake))
    list(batch._process_chunk([1000], tmp_path / "own.json"))

    child = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    while _process_alive(child) and time.monotonic() < deadline:
        time.sleep(0.05)
    alive = _process_alive(child)
    if alive:
        os.kill(child, 9)
    assert not alive, "the child of the killed play-batch process is still running"


def test_closing_the_studio_ends_a_running_series_and_leaves_it_resumable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No later chunk starts, and the series does not count as completed."""
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    started = tmp_path / "started"
    started.mkdir()
    games = simulations_module.games_folder(tmp_path)
    games.mkdir(parents=True, exist_ok=True)
    fake = tmp_path / "fake_play_batch.py"
    fake.write_text(
        "import os, sys, time\n"
        "game = sys.argv[sys.argv.index('--game') + 1].split(':', 1)[1]\n"
        f"open(os.path.join({str(games)!r}, game + '.jsonl'), 'w').close()\n"
        f"open(os.path.join({str(started)!r}, str(os.getpid())), 'w').close()\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )

    real_popen = subprocess.Popen

    def popen(command: list[str], **kwargs: object) -> object:
        if list(command[1:3]) == ["-m", "commander_lab.studio"]:
            command = [command[0], str(fake), *command[3:]]
        return real_popen(command, **kwargs)

    batch = simulations_module.BatchSimulation(
        batch_id="b-close",
        data_folder=tmp_path,
        deck_id="chulane",
        revision_id="rev-1",
        pod_name="precon",
        opponent_paths=[],
        opponent_ids=["opp-a", "opp-b", "opp-c"],
        seeds=[1000, 1001, 1002],
        workers=1,
        games_per_jvm=1,
    )
    assert len(batch.chunks) == 3
    deck = tmp_path / "deck.json"
    deck.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("commander_lab.studio.play.snapshot_deck_hash", lambda _path: "0" * 64)
    monkeypatch.setitem(simulations_module.simulation_manager._batches, "b-close", batch)
    with TestClient(create_app(tmp_path)):
        monkeypatch.setattr(simulations_module.subprocess, "Popen", popen)
        worker = threading.Thread(
            target=batch.run_worker, kwargs={"own_deck_path": deck}, daemon=True
        )
        worker.start()
        deadline = time.monotonic() + 10
        while not list(started.iterdir()) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert len(list(started.iterdir())) == 1
    worker.join(timeout=10)
    assert not worker.is_alive()
    assert len(list(started.iterdir())) == 1, "a chunk started after the Studio closed"
    assert batch.status == "interrupted"
    # only the game that had started has a row; all three are left for a resume
    assert [(g.seed, g.failure_class) for g in batch._games] == [(1000, "StudioClosed")]
    assert batch._never_started == {1000, 1001, 1002}
