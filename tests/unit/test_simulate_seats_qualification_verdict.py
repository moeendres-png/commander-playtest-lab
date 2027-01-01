"""FAIL-before regression tests for SIMULATE 2-8 seats, qualification gate, preflights & verdict."""

from __future__ import annotations

import gzip
import hashlib
import itertools
import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab import bridge_qualification as bq
from commander_lab.engine.rules.full_game import FullGameConformanceResult
from commander_lab.models import RulesDeckInput
from commander_lab.studio import (
    deck_book,
    deck_series,
    game_pool,
    launch,
    maturity,
    paired_comparison,
    paired_series,
    play,
    simulations,
    table_spec,
)
from commander_lab.studio.decks import RevisionCard, create_revision
from commander_lab.studio.games import GameRecorder
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.web import create_app

HEADERS = {"X-Studio": "1"}


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _init_aligned_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "config").mkdir(parents=True)
    (repo / "engine-bridge" / "src").mkdir(parents=True)
    (repo / "engine-bridge" / "src" / "Main.java").write_text("// bridge v1\n", encoding="utf-8")
    pin = "e" * 40
    config = {
        "primary_engine": {"commit": pin},
        "architecture_freeze": {
            "engine_commit": pin,
            "current_qualification": {
                "evidence_epoch": "test-epoch-1",
                "lab_commit": "0" * 40,
                "engine_commit": pin,
                "freeze_eligible": True,
            },
        },
    }
    (repo / "config" / "rules_engines.json").write_text(json.dumps(config), encoding="utf-8")
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "sealed")
    sealed_sha = _git(repo, "rev-parse", "HEAD")
    config["architecture_freeze"]["current_qualification"]["lab_commit"] = sealed_sha
    (repo / "config" / "rules_engines.json").write_text(json.dumps(config), encoding="utf-8")
    _git(repo, "add", "config/rules_engines.json")
    _git(repo, "commit", "-m", "record sealed lab commit")
    return repo


def _make_deck(deck_id: str, commander: str = "Chulane, Teller of Tales") -> RulesDeckInput:
    return RulesDeckInput(
        deck_id=deck_id,
        name=deck_id,
        deck_hash=hashlib.sha256(deck_id.encode()).hexdigest(),
        commander_names=(commander,),
        mainboard=("Forest",) * 99,
        sideboard=(),
    )


def _write_aligned_log(
    folder: Path,
    game_id: str,
    *,
    decks: list[str],
    winners: list[int],
    seed: int,
    sha: str = "a" * 64,
) -> Path:
    games_dir = folder / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    path = games_dir / f"{game_id}.jsonl.gz"
    fp = hashlib.sha256(b"pilot").hexdigest()
    header = {
        "kind": "header",
        "schema": "studio-game-log-1",
        "game_id": game_id,
        "seed": seed,
        "engine_commit": "e" * 40,
        "bridge_jar_sha256": sha,
        "bridge_qualification_state": bq.BRIDGE_ALIGNED,
        "covered_by_sealed_epoch": True,
        "pilot": "GenericCommanderPilot 1.0.0",
        "pilot_fingerprint": fp,
        "decision_policy": "xmage-full-game-policy-1.0.0",
        "seats": [
            {
                "seat": i,
                "deck_id": d,
                "deck_hash": hashlib.sha256(d.encode()).hexdigest(),
                "commanders": ["Chulane, Teller of Tales"],
            }
            for i, d in enumerate(decks)
        ],
    }
    frame = {
        "kind": "frame",
        "n": 1,
        "seat": 0,
        "turn": 1,
        "decision_class": "mulligan",
        "players": [{"seat": i, "hand": ["Forest"] if i == 0 else []} for i in range(len(decks))],
    }
    result = {
        "kind": "result",
        "status": "finished",
        "winner_seats": winners,
        "frames": 1,
        "decision_count": 5,
        "bridge_jar_sha256": sha,
        "bridge_qualification_state": bq.BRIDGE_ALIGNED,
        "covered_by_sealed_epoch": True,
    }
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for entry in (header, frame, result):
            handle.write(json.dumps(entry) + "\n")
    return path


def _seed_store_deck(
    store: StudioStore,
    *,
    deck_id: str = "test-deck",
    cards: list[tuple[str, str, int, str]],
    branch: str = "main",
) -> str:
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE,
        title="test_seed",
        sha256="0" * 64,
    )
    rev_cards: list[RevisionCard] = []
    for cid, name, qty, zone in cards:
        store.connection.execute(
            "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) "
            "VALUES (?, ?, 'WUG', ?)",
            (cid, name, src),
        )
        rev_cards.append(RevisionCard(cid, qty, zone))
    store.connection.commit()
    return create_revision(store, deck_id=deck_id, name=deck_id, branch=branch, cards=rev_cards)


# ---------------------------------------------------------------------------
# 1. P1 Qualification gate: covered_by_sealed_epoch respects 4-seat range
# ---------------------------------------------------------------------------


def test_bridge_qualification_gates_covered_by_sealed_epoch_by_table_size(tmp_path: Path) -> None:
    repo = _init_aligned_repo(tmp_path)
    four = bq.bridge_qualification(repo, table_size=4)
    assert four["status"] == bq.BRIDGE_ALIGNED
    assert four["covered_by_sealed_epoch"] is True
    assert four["seat_range_qualified"] is True
    assert four["outside_qualified_seat_range"] is False
    assert four["qualification_reason"] is None

    for seats in (2, 3, 5, 6, 7, 8):
        non_four = bq.bridge_qualification(repo, table_size=seats)
        assert non_four["status"] == bq.BRIDGE_ALIGNED  # bridge alignment preserved
        assert non_four["covered_by_sealed_epoch"] is False
        assert non_four["seat_range_qualified"] is False
        assert non_four["outside_qualified_seat_range"] is True
        assert non_four["qualification_reason"] == "OUTSIDE_QUALIFIED_SEAT_RANGE"


@pytest.mark.parametrize("seats", [2, 3, 4, 5, 6, 7, 8])
def test_play_prepare_and_close_gate_covered_by_sealed_epoch(tmp_path: Path, seats: int) -> None:
    jar_dir = tmp_path / "engine"
    jar_dir.mkdir()
    jar = jar_dir / "bridge.jar"
    jar.write_bytes(b"aligned-bridge-jar")
    cmd = ("/usr/bin/java", "-jar", str(jar), "full-game")
    decks = tuple(_make_deck(f"d{i}") for i in range(seats))
    aligned = {
        "status": bq.BRIDGE_ALIGNED,
        "ahead_of_sealed_epoch": False,
        "covered_by_sealed_epoch": True,
        "sealed_epoch": "test-epoch",
    }
    prepared = play.prepare_game(
        decks,
        seed=42,
        game_id=f"game-{seats}p",
        command=cmd,
        data_folder=tmp_path,
        qualification=aligned,
    )
    expected_covered = seats == 4
    assert prepared.header["bridge_qualification_state"] == bq.BRIDGE_ALIGNED
    assert prepared.header["covered_by_sealed_epoch"] is expected_covered
    assert prepared.header["seat_range_qualified"] is expected_covered
    assert prepared.header["outside_qualified_seat_range"] is (not expected_covered)
    assert prepared.header["qualification_reason"] == (
        None if expected_covered else "OUTSIDE_QUALIFIED_SEAT_RANGE"
    )

    recorder = GameRecorder(tmp_path, f"game-{seats}p", prepared.header)
    summary = play.close_recorded_game(
        recorder,
        FullGameConformanceResult(
            scenario=prepared.scenario,
            engine_version="1.0",
            xmage_commit=prepared.scenario.xmage_commit,
            decision_protocol_version="1.0",
            decision_count=3,
            terminal=True,
            winner_seats=(1,),
            result_payload={"ok": True},
            semantic_transcript_sha256="b" * 64,
            raw_result_sha256="c" * 64,
            shutdown_disposition="graceful_shutdown",
        ),
    )
    assert summary["covered_by_sealed_epoch"] is expected_covered
    assert summary["outside_qualified_seat_range"] is (not expected_covered)


@pytest.mark.parametrize("seats", [2, 3, 4, 5, 6, 7, 8])
def test_simulations_and_paired_and_maturity_gate_covered_by_sealed_epoch(
    tmp_path: Path, seats: int
) -> None:
    decks = [f"d{i}" for i in range(seats)]
    _write_aligned_log(tmp_path, f"g-{seats}", decks=decks, winners=[0], seed=10)
    telemetry = simulations.extract_game_log_telemetry(tmp_path, f"g-{seats}")
    expected_covered = seats == 4
    assert telemetry.table_size == seats
    assert telemetry.covered_by_sealed_epoch is expected_covered
    assert telemetry.seat_range_qualified is expected_covered
    assert telemetry.outside_qualified_seat_range is (not expected_covered)

    agg = simulations.aggregate_batch_results([telemetry], games_planned=1, table_size=seats)
    assert agg["covered_by_sealed_epoch"] is expected_covered
    assert agg["seat_range_qualified"] is expected_covered
    assert agg["outside_qualified_seat_range"] is (not expected_covered)
    assert agg["qualification_reason"] == (
        None if expected_covered else "OUTSIDE_QUALIFIED_SEAT_RANGE"
    )

    batch = simulations.BatchSimulation(
        batch_id=f"b-{seats}",
        data_folder=tmp_path,
        deck_id="d0",
        revision_id="rev@d0",
        pod_name="precon",
        opponent_paths=[tmp_path / f"opp{i}.json" for i in range(seats - 1)],
        opponent_ids=[f"opp{i}" for i in range(seats - 1)],
        seeds=[10],
        initial_games=[telemetry],
        bridge_jar_sha256="a" * 64,
        qualification={
            "status": bq.BRIDGE_ALIGNED,
            "ahead_of_sealed_epoch": False,
            "covered_by_sealed_epoch": True,
            "sealed_epoch": "test-epoch",
        },
    )
    payload = batch.to_dict()
    assert payload["covered_by_sealed_epoch"] is expected_covered
    assert payload["outside_qualified_seat_range"] is (not expected_covered)
    assert payload["bridge_qualification"]["covered_by_sealed_epoch"] is expected_covered  # type: ignore[index]

    # Paired comparison gate (even when logs claim covered_by_sealed_epoch=True!)
    _write_aligned_log(tmp_path, f"pb-{seats}", decks=["base", *decks[1:]], winners=[1], seed=20)
    _write_aligned_log(tmp_path, f"pv-{seats}", decks=["var", *decks[1:]], winners=[0], seed=20)
    from commander_lab.studio import card_outcomes

    report = card_outcomes.load_exposures(tmp_path / "games")
    pairs, _, _, _ = paired_comparison.pair_exposures(
        report["exposures"], base_deck_id="base", variant_deck_id="var"
    )
    cmp_res, _ = paired_comparison._summarize(
        pairs,
        base_deck_id="base",
        variant_deck_id="var",
        threshold_pp=0.0,
        significance_level=0.05,
        alpha=0.05,
        exposures=report["exposures"],
        allow_mixed=False,
        series=False,
    )
    assert cmp_res["covered_by_sealed_epoch"] is expected_covered
    assert cmp_res["seat_range_qualified"] is expected_covered
    assert cmp_res["outside_qualified_seat_range"] is (not expected_covered)

    # deck_series._entry fail-closed on stored series claiming covered=True outside 4 seats
    stored_raw: dict[str, object] = {
        "schema": paired_series.SCHEMA_PAIRED_JOB,
        "series_id": f"paired-1-1-{'a' * 8}",
        "status": "completed",
        "base_ref": "rev-a",
        "variant_ref": "rev-b",
        "pod": "precon",
        "budget_pairs": 10,
        "pairs_attempted": 10,
        "tested_seats": [0],
        "seed_plan": {"player_count": seats, "run_mode": "decide"},
        "result": {
            "status": "NOT_DECIDED",
            "stop_reason": "BUDGET_EXHAUSTED",
            "pairs_completed": 10,
            "pairs_played": 10,
            "pairs_censored": 0,
            "difference_pp": 0.0,
            "difference_ci95_pp": [-10.0, 10.0],
            "bridge_jar_sha256s": ["a" * 64],
            "bridge_qualification_states": [bq.BRIDGE_ALIGNED],
            "covered_by_sealed_epoch": True,
            "pods": [{"opponents": [f"o{i}" for i in range(seats - 1)], "pairs": 10}],
        },
    }
    ds_entry = deck_series._entry(stored_raw, deck_series.STATUS_COMPLETED)
    assert ds_entry["covered_by_sealed_epoch"] is expected_covered
    assert ds_entry["outside_qualified_seat_range"] is (not expected_covered)

    # maturity R3 gate: non-4-seat finding must NOT satisfy R3 sealed-bridge condition
    r3_checks = maturity.Checks(
        positive_control=True,
        negative_control=True,
        card_competence=True,
        pilot_audit=True,
        owner_accepts_bridge=None,
    )
    pairs_list = [
        {"seed": s, "seat": 0, "difference": 1.0 if s <= 8 else 0.0} for s in range(1, 11)
    ]
    finding = maturity.Finding(
        series_id="s1",
        entry={
            "series_id": "s1",
            "base_ref": "rev-a",
            "variant_ref": "rev-b",
            "counts_as_result": True,
            "pairs_completed": 10,
            "pairs_planned": 10,
            "difference_pp": 80.0,
            "difference_ci95_pp": [40.0, 100.0],
            "table_size": seats,
            "table_size_check": "consistent",
            "bridge_jar_sha256s": ["a" * 64],
            "covered_by_sealed_epoch": True,  # even if legacy record claimed True!
            "experiment": {
                "purpose": "confirmation",
                "status": "active",
                "table_hash": "th1",
                "seeds": [1, 10],
                "pilot_fingerprint": "fp1",
            },
        },
        result={
            "pairs": pairs_list,
            "seeds": list(range(1, 11)),
            "decision_alpha": 0.05,
            "detectable_difference_pp": 30.0,
            "stop_reason": "DECIDED_ABOVE",
        },
        plan_ok=True,
        pilot_fingerprint_now="fp1",
    )
    assessed = maturity.assess(
        [finding],
        explorations=[],
        hashes={"rev-a": "ha", "rev-b": "hb"},
        current=maturity.Current("rev-a", None, "a" * 64),
        checks={"s1": r3_checks},
    )
    befund = assessed["befunde"]["s1"]  # type: ignore[index]
    assert befund["stufe"] == (maturity.R3 if expected_covered else maturity.R2)
    assert befund["outside_qualified_seat_range"] is (not expected_covered)


def test_builder_list_simulations_gates_covered_by_sealed_epoch_by_table_size(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path)
    try:
        src = store.register_source(
            data_class=DataClass.SIMULATED_RESULT, title="s", sha256="1" * 64
        )
        for seats in (3, 4, 6):
            rid = f"run-{seats}p"
            store.connection.execute(
                "INSERT INTO simulation_run("
                "run_id, deck_id, pod, table_size, engine_pin, bridge_jar_sha256, "
                "bridge_qualification_state, pilot_policy, seeds, games_planned, "
                "games_completed, games_failed, wins_fractional, win_rate, mean_rounds, "
                "hand_dwell_status, source_id"
                ") VALUES (?, 'd1', 'precon', ?, 'pin', ?, ?, 'pilot', '[1]', 1, 1, 0, 1.0, 1.0, 8.0, 'NOT_MEASURED', ?)",
                (rid, seats, "a" * 64, bq.BRIDGE_ALIGNED, src),
            )
            store.connection.execute(
                "INSERT INTO commander_binding(kind, key, commander_name, basis) "
                "VALUES ('simulation_run', ?, 'Chulane, Teller of Tales', 'TEST')",
                (rid,),
            )
        store.connection.commit()
        listed = {
            r["run_id"]: r for r in deck_book.list_simulations(store, ["Chulane, Teller of Tales"])
        }
        assert listed["run-4p"]["covered_by_sealed_epoch"] is True
        assert listed["run-3p"]["covered_by_sealed_epoch"] is False
        assert listed["run-3p"]["outside_qualified_seat_range"] is True
        assert listed["run-6p"]["covered_by_sealed_epoch"] is False
        assert listed["run-6p"]["outside_qualified_seat_range"] is True
    finally:
        store.close()


# ---------------------------------------------------------------------------
# 2. 2-8 Seats end-to-end consistency
# ---------------------------------------------------------------------------


def test_api_table_returns_full_7_opponent_preset_lists(tmp_path: Path) -> None:
    StudioStore.open(tmp_path).close()
    client = TestClient(create_app(tmp_path))
    resp = client.get("/api/table")
    assert resp.status_code == 200, resp.text
    pods = resp.json()["pods"]
    for name in launch.POD_PRESETS:
        expected = list(launch.pod_opponent_ids(name, launch.MAX_SEATS - 1))
        assert pods[name] == expected
        assert len(pods[name]) == 7


def test_wall_limits_and_pool_support_2_to_8_seats_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(game_pool.SERIES_POOL_ENV, raising=False)
    limits = [table_spec.game_wall_limit_seconds(n) for n in range(2, 9)]
    assert limits[:3] == [1800.0, 1800.0, 1800.0]
    assert all(left <= right for left, right in itertools.pairwise(limits))
    assert limits[-1] > 1800.0
    for seats in range(2, 9):
        assert game_pool.series_pool_enabled(seats) is True
        paired_series._preflight_pool_wall_limit(seats - 1)
    for bad in (1, 9):
        with pytest.raises(ValueError, match=f"keine Wandzeit-Grenze für {bad} Sitze"):
            table_spec.game_wall_limit_seconds(bad)


# ---------------------------------------------------------------------------
# 3. Preflights: unsupported/unknown cards, missing deck_id, 100-card paired
# ---------------------------------------------------------------------------


def test_start_batch_preflights_unsupported_cards_and_missing_deck_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = StudioStore.open(tmp_path)
    try:
        rev_bad_card = _seed_store_deck(
            store,
            deck_id="bad-card-deck",
            cards=[
                ("c_cmd", "Chulane, Teller of Tales", 1, "commander"),
                ("c_fake", "Nonexistent Fake Card 99999", 1, "main"),
                ("c_forest", "Forest", 98, "main"),
            ],
        )
        mgr = simulations.SimulationBatchManager()
        with pytest.raises(
            ValueError,
            match=r"unterstützt diese Karten noch nicht|kennt diese Karten noch nicht",
        ):
            mgr.start_batch(
                store,
                tmp_path,
                revision_id=rev_bad_card,
                pod="precon",
                games_count=1,
                game_executor=lambda **_kw: {"status": "finished", "winner_seats": [0]},
            )

        # Missing deck_id must fail closed with ValueError (never default to "chulane")
        rev_ok = _seed_store_deck(
            store,
            deck_id="real-deck",
            cards=[
                ("c_cmd2", "Chulane, Teller of Tales", 1, "commander"),
                ("c_sol", "Sol Ring", 1, "main"),
                ("c_for2", "Forest", 98, "main"),
            ],
        )
        orig_snapshot = simulations.lab_snapshot

        def _missing_id(s: StudioStore, rid: str) -> dict[str, object]:
            snap = orig_snapshot(s, rid)
            snap["deck_id"] = ""
            return snap

        monkeypatch.setattr(simulations, "lab_snapshot", _missing_id)
        with pytest.raises(ValueError, match="deck_id"):
            mgr.start_batch(
                store,
                tmp_path,
                revision_id=rev_ok,
                pod="precon",
                games_count=1,
                game_executor=lambda **_kw: {"status": "finished", "winner_seats": [0]},
            )
    finally:
        store.close()


def test_start_series_validates_100_card_size_for_both_arms(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        rev_100 = _seed_store_deck(
            store,
            deck_id="pair-deck",
            branch="main",
            cards=[
                ("c_cmd", "Chulane, Teller of Tales", 1, "commander"),
                ("c_sol", "Sol Ring", 1, "main"),
                ("c_forest", "Forest", 98, "main"),
            ],
        )
        rev_short = _seed_store_deck(
            store,
            deck_id="pair-deck",
            branch="short",
            cards=[
                ("c_cmd", "Chulane, Teller of Tales", 1, "commander"),
                ("c_sol", "Sol Ring", 1, "main"),
                ("c_forest", "Forest", 60, "main"),
            ],
        )
        mgr = paired_series.PairedSeriesManager()

        def dummy_play(*_args: object) -> dict[str, object]:
            return {"exposure": None, "failure_class": None}

        # Variant arm short -> ValueError before any job starts
        with pytest.raises(ValueError, match="Ungültiges Commander-Deck"):
            mgr.start_series(
                store,
                tmp_path,
                base_revision_id=rev_100,
                variant_revision_id=rev_short,
                pod="precon",
                budget_pairs=4,
                look_every_pairs=4,
                play_override=dummy_play,  # type: ignore[arg-type]
            )
        # Base arm short -> ValueError before any job starts
        with pytest.raises(ValueError, match="Ungültiges Commander-Deck"):
            mgr.start_series(
                store,
                tmp_path,
                base_revision_id=rev_short,
                variant_revision_id=rev_100,
                pod="precon",
                budget_pairs=4,
                look_every_pairs=4,
                play_override=dummy_play,  # type: ignore[arg-type]
            )
        assert not (tmp_path / "games" / "paired_decks").exists()
    finally:
        store.close()


# ---------------------------------------------------------------------------
# 4. Unified symmetric 4-way verdict (BETTER / WORSE / NOT_DECIDABLE / NOT_EVALUABLE)
# ---------------------------------------------------------------------------


def _run_scripted_pairs(
    diffs: list[float], *, budget_pairs: int | None = None
) -> paired_comparison.PairedComparison:
    """Build a real paired comparison via run_comparison_series with scripted per-seed diffs."""
    n = len(diffs)
    budget = budget_pairs if budget_pairs is not None else max(2, n)
    opponents = ["o1", "o2", "o3"]

    def play_fn(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        idx = seed - 1
        diff = diffs[idx]
        if diff > 0:
            won = arm == "variant"
        elif diff < 0:
            won = arm == "base"
        else:
            won = False
        deck_id = "d--base" if arm == "base" else "d--variant"
        winners = [seat] if won else [(seat + 1) % 4]
        order = [deck_id, *opponents]
        return {
            "exposure": {
                "game_id": f"v-{arm}-{seed}-{seat}",
                "seed": seed,
                "engine_commit": "e" * 40,
                "bridge_jar_sha256": "a" * 64,
                "bridge_qualification_state": bq.BRIDGE_ALIGNED,
                "covered_by_sealed_epoch": True,
                "pilot": "GenericCommanderPilot 1.0.0",
                "pilot_fingerprint": "f" * 64,
                "decision_policy": "xmage-full-game-policy-1.0.0",
                "table_size": 4,
                "winner_seats": winners,
                "seats": [
                    {
                        "seat": s,
                        "deck_id": order[(s - seat) % 4],
                        "win_credit": 1.0 if s in winners else 0.0,
                        "first_dealt_hand": [],
                        "seen_by_own_turn_3": [],
                    }
                    for s in range(4)
                ],
            },
            "failure_class": None,
        }

    return paired_comparison.run_comparison_series(
        base_deck_id="d--base",
        variant_deck_id="d--variant",
        seeds=list(range(1, budget + 1)),
        tested_seats=[0],
        budget_pairs=budget,
        look_every_pairs=budget,
        opponent_ids=opponents,
        play=play_fn,
    )


def test_paired_comparison_unified_4_way_verdict() -> None:
    # BETTER (spread > 0: 9 variant wins, 1 base win, 2 ties)
    better = _run_scripted_pairs([1.0] * 9 + [-1.0] + [0.0] * 2)
    v_better = better["verdict"]
    assert v_better["key"] == "BETTER"
    assert v_better["pairs_completed"] == 12
    assert v_better["budget_pairs"] == 12
    assert v_better["difference_pp"] is not None and v_better["difference_pp"] > 0
    assert v_better["difference_ci95_pp"] is not None and v_better["difference_ci95_pp"][0] > 0
    assert v_better["p_value"] is not None and 0 < v_better["p_value"] < 0.05
    assert v_better["y_pp"] is not None and v_better["y_pp"] > 0
    assert "Better" in v_better["label_en"] and "Besser" in v_better["label_de"]

    # WORSE (symmetric: 1 variant win, 9 base wins, 2 ties)
    worse = _run_scripted_pairs([-1.0] * 9 + [1.0] + [0.0] * 2)
    v_worse = worse["verdict"]
    assert v_worse["key"] == "WORSE"
    assert v_worse["pairs_completed"] == 12
    assert v_worse["budget_pairs"] == 12
    assert v_worse["difference_pp"] is not None and v_worse["difference_pp"] < 0
    assert v_worse["difference_ci95_pp"] is not None and v_worse["difference_ci95_pp"][1] < 0
    assert v_worse["p_value"] is not None and 0 < v_worse["p_value"] < 0.05
    assert "Worse" in v_worse["label_en"] and "Schlechter" in v_worse["label_de"]

    # Zero-spread BETTER and WORSE (8 discordant seeds, all same direction -> p = 2/256 < 0.05)
    assert _run_scripted_pairs([1.0] * 8)["verdict"]["key"] == "BETTER"
    assert _run_scripted_pairs([-1.0] * 8)["verdict"]["key"] == "WORSE"

    # NOT_DECIDABLE (CI spans 0: 5 vs 4 + 3 ties)
    inconclusive = _run_scripted_pairs([1.0] * 5 + [-1.0] * 4 + [0.0] * 3)
    v_inc = inconclusive["verdict"]
    assert v_inc["key"] == "NOT_DECIDABLE"
    assert v_inc["pairs_completed"] == 12
    assert v_inc["budget_pairs"] == 12
    assert v_inc["y_pp"] is not None and v_inc["y_pp"] > 0

    # NOT_DECIDABLE (insufficient pairs: 4 discordant seeds -> p = 0.125 >= 0.05)
    assert _run_scripted_pairs([1.0] * 4)["verdict"]["key"] == "NOT_DECIDABLE"

    # NOT_EVALUABLE (0 completed valid pairs)
    no_pairs = paired_comparison.run_comparison_series(
        base_deck_id="d--base",
        variant_deck_id="d--variant",
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        play=lambda *_a: {"exposure": None, "failure_class": "Timeout"},
    )
    v_none = no_pairs["verdict"]
    assert v_none["key"] == "NOT_EVALUABLE"
    assert v_none["pairs_completed"] == 0
    assert v_none["budget_pairs"] == 2
