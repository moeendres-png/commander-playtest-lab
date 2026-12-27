"""Regression tests for remaining R2-simulate bugs (Refs #2567, #2564)."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from commander_lab.studio import (
    chulane_diagnostics,
    deck_series,
    experiments,
    maturity,
    number_contract,
    pilot_audit,
    series_reservation,
    simulate_export,
    simulations,
)
from commander_lab.studio.games import games_folder
from commander_lab.studio.paired_series import PairedSeriesManager
from commander_lab.studio.pilot_fingerprint import pilot_fingerprint
from commander_lab.studio.play import POLICY_VERSION
from commander_lab.studio.simulations import opponent_table
from commander_lab.studio.store import StudioStore
from tests.unit.test_studio_evidence import COMMANDER, PRESET, _cards, _fill, _layer

STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"


# --- R2-simulate-10: running.lock PID reuse & ancient heartbeat ---------------------------


def test_lock_detects_pid_reuse_and_ancient_heartbeat(tmp_path: Path) -> None:
    now = time.time()
    pid = os.getpid()
    current_start = series_reservation.process_start_time(pid)
    assert current_start is not None

    # Live PID with mismatched pid_start_time is treated as dead (PID reuse)
    reused = {"pid": pid, "pid_start_time": current_start + 1, "heartbeat": now}
    assert series_reservation.is_lock_data_alive(reused, clock=lambda: now) is False

    # Live PID with matching pid_start_time and 600s heartbeat stays alive
    recent = {"pid": pid, "pid_start_time": current_start, "heartbeat": now - 600.0}
    assert series_reservation.is_lock_data_alive(recent, clock=lambda: now) is True

    # Live PID with 104-day-old heartbeat (no pid_start_time) is stale
    ancient = {"pid": pid, "heartbeat": now - 104 * 86400.0}
    assert series_reservation.is_lock_data_alive(ancient, clock=lambda: now) is False

    # Missing heartbeat stays allowed for compatibility with older lock files
    assert series_reservation.is_lock_data_alive({"pid": pid}, clock=lambda: now) is True

    # Corrupt heartbeat or pid_start_time or invalid PID must fail closed
    for bad_lock in (
        {"pid": True},
        {"pid": 0},
        {"pid": -5},
        {"pid": pid, "heartbeat": True},
        {"pid": pid, "heartbeat": "bad"},
        {"pid": pid, "heartbeat": float("nan")},
        {"pid": pid, "heartbeat": float("inf")},
        {"pid": pid, "heartbeat": now + 10**9},
        {"pid": pid, "pid_start_time": True, "heartbeat": now},
        {"pid": pid, "pid_start_time": "bad", "heartbeat": now},
        {"pid": pid, "pid_start_time": 0, "heartbeat": now},
        {"pid": pid, "pid_start_time": -1, "heartbeat": now},
    ):
        assert series_reservation.is_lock_data_alive(bad_lock, clock=lambda: now) is False, bad_lock

    # PairedSeriesManager and deck_series agree on stale/reused locks
    lock = tmp_path / "running.lock"
    lock.write_text(json.dumps(reused), encoding="utf-8")
    assert PairedSeriesManager._is_lock_alive(lock) is False
    assert deck_series._lock_active_or_unreadable(lock) is False

    lock.write_text(json.dumps(ancient), encoding="utf-8")
    assert PairedSeriesManager._is_lock_alive(lock) is False
    assert deck_series._lock_active_or_unreadable(lock) is False

    lock.write_text(json.dumps(recent), encoding="utf-8")
    assert PairedSeriesManager._is_lock_alive(lock) is True
    assert deck_series._lock_active_or_unreadable(lock) is True


# --- R2-simulate-12: confirmation seed overlap with controls and legacy series -----------


def test_check_seed_register_blocks_controls_and_unindexed_legacy_series(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        with store.connection as db:
            db.execute(
                "INSERT INTO experiment(experiment_id, deck_id, question, purpose, "
                "base_revision_id, first_seed, last_seed, status, created_at) "
                "VALUES ('exp-ctrl', 'chulane', 'q', 'control', 'rev-a', 100, 110, 'active', '2026-01-01')"
            )
            db.execute(
                "INSERT INTO experiment(experiment_id, deck_id, question, purpose, "
                "base_revision_id, first_seed, last_seed, status, created_at) "
                "VALUES ('exp-wd', 'chulane', 'q', 'control', 'rev-a', 200, 210, 'withdrawn', '2026-01-01')"
            )

        with pytest.raises(experiments.SeedOverlap, match="Kontrolle"):
            experiments.check_seed_register(store, "chulane", "confirmation", 105, 115)

        # Withdrawn control must not block confirmation
        experiments.check_seed_register(store, "chulane", "confirmation", 200, 210)
        # Non-overlapping confirmation succeeds
        experiments.check_seed_register(store, "chulane", "confirmation", 300, 310)

        # Unindexed legacy *.paired.json blocks confirmation when data_folder is supplied
        folder = games_folder(tmp_path)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "paired-12345-1-old.paired.json").write_text(
            json.dumps(
                {
                    "series_id": "paired-12345-1-old",
                    "base_deck_id": "chulane",
                    "plan_units": [[500, 0], [501, 0]],
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(experiments.SeedOverlap, match="Alt-Serie"):
            experiments.check_seed_register(
                store, "chulane", "confirmation", 501, 510, data_folder=tmp_path
            )

        # Indexed non-confirmation with NULL bounds still falls through to file scan
        with store.connection as db:
            db.execute(
                "INSERT INTO experiment(experiment_id, deck_id, question, purpose, "
                "base_revision_id, series_id, first_seed, last_seed, status, created_at) "
                "VALUES ('exp-null', 'chulane', 'q', 'exploration', 'rev-a', "
                "'paired-12345-1-old', NULL, NULL, 'active', '2026-01-01')"
            )
        with pytest.raises(experiments.SeedOverlap, match="Alt-Serie"):
            experiments.check_seed_register(
                store, "chulane", "confirmation", 500, 505, data_folder=tmp_path
            )

        # result.seeds and huge seed_plan ranges (without materializing) are caught
        result_file = folder / "paired-12345-2-res.paired.json"
        result_file.write_text(
            json.dumps(
                {
                    "series_id": "paired-12345-2-res",
                    "base_deck_id": "chulane",
                    "result": {"seeds": [700, 701]},
                    "seed_plan": {"first": 1000, "last": 10_000_000},
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(experiments.SeedOverlap, match="Alt-Serie"):
            experiments.check_seed_register(
                store, "chulane", "confirmation", 701, 705, data_folder=tmp_path
            )
        with pytest.raises(experiments.SeedOverlap, match="Alt-Serie"):
            experiments.check_seed_register(
                store, "chulane", "confirmation", 500_000, 500_005, data_folder=tmp_path
            )
        result_file.unlink()

        # Corrupt legacy JSON fails closed
        corrupt_file = folder / "paired-12345-3-bad.paired.json"
        corrupt_file.write_text("{corrupt", encoding="utf-8")
        with pytest.raises(experiments.SeedOverlap, match=r"unlesbar|beschädigt"):
            experiments.check_seed_register(
                store, "chulane", "confirmation", 900, 910, data_folder=tmp_path
            )
        corrupt_file.unlink()

        # maturity._explorations uses the same non-confirmation filter
        ranges = maturity._explorations(store.connection, "chulane")
        assert ranges == [(100, 110)]
    finally:
        store.close()


# --- R2-simulate-13: simulate_export plan_mismatch must FAIL -----------------------------


def test_export_controls_fail_on_entry_plan_mismatch(tmp_path: Path) -> None:
    controls = simulate_export._controls(
        {"plan_state": "intact"},
        {"status": "plan_mismatch"},
        tmp_path,
        "s-1",
    )
    row = next(item for item in controls if item["key"] == "plan_integrity")
    assert row["status"] == "FAIL"
    assert "plan_mismatch" in str(row["detail"])


# --- R2-simulate-14: experiments.js verify-replay positional POST args -------------------


def test_experiments_verify_replay_calls_api_with_positional_post_args() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = (
        f"const exp = require({json.dumps(str(STATIC_DIR / 'experiments.js'))});\n"
        "let captured = null;\n"
        "const fakeEl = (tag, props, ...children) => ({ tag, props: props || {}, children, textContent: '', className: '', disabled: false });\n"
        "const ctx = { api: async (...args) => { captured = args; return { status: 'REPRODUZIERT', label: 'ok' }; } };\n"
        "const row = exp.experimentVerification(fakeEl, { experiment_id: 'exp-1' }, ctx);\n"
        "const btn = row.children.find((c) => c && c.tag === 'button');\n"
        "(async () => { await btn.props.onclick(); console.log(JSON.stringify(captured)); })();\n"
    )
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout) == ["/api/experiments/exp-1/verify-replay", "POST", {}]


# --- R2-simulate-16: protection regexes ignore self-only keywords and "loses" ------------


def test_protection_regexes_match_granted_forms_only() -> None:
    by_effect = {item.effect: item.pattern for item in chulane_diagnostics.PROTECTION}
    hexproof = by_effect["hexproof"]
    indestructible = by_effect["indestructible"]

    # Should match granted protection
    for text in (
        "Creatures you control gain hexproof and indestructible until end of turn.",
        "Other creatures you control have hexproof.",
        "Target permanent you control gains hexproof and indestructible until end of turn.",
        "Target creature you control gets +1/+1 and gains hexproof until end of turn.",
        "Equipped creature has hexproof and haste.",
        "Target creature gets +2/+2 until end of turn. It gains hexproof until end of turn.",
        "Target creature you control gets +1/+1 until end of turn. It gains reach, trample, hexproof, and indestructible until end of turn.",
        "You and permanents you control gain hexproof until end of turn.",
        "Target artifact or creature gains hexproof and indestructible until end of turn.",
    ):
        assert hexproof.search(text), text

    for text in (
        "Creatures you control gain hexproof and indestructible until end of turn.",
        "Target permanent you control gains hexproof and indestructible until end of turn.",
        "Equipped permanent has indestructible.",
        "Creatures you control gain lifelink, indestructible, and protection from all colors until end of turn.",
        "Target permanent gains hexproof, indestructible, and vigilance until end of turn.",
        "If a card was gifted, permanents you control also gain indestructible until end of turn.",
        "Creatures you control get +1/+0 and gain indestructible until end of turn.",
        "Commander creatures you control get +2/+2 and have indestructible.",
        "Creatures you control get +1/+1 and have flying and indestructible.",
        "Target artifact or creature gains hexproof and indestructible until end of turn.",
    ):
        assert indestructible.search(text), text

    for keyword, pattern in (("hexproof", hexproof), ("indestructible", indestructible)):
        for form in (
            "Creature tokens you control have {}.",
            "Creatures you control with flying have {}.",
            "Each creature you control with a +1/+1 counter on it has {}.",
            "Up to two target creatures you control each gain {} until end of turn.",
            "That creature gains {} until end of turn.",
            "As long as it's your turn, creatures you control have {}.",
        ):
            assert pattern.search(form.format(keyword)), form.format(keyword)
        for form in (
            "If that creature has {}, draw a card.",
            "Sacrifice a creature you control with flying: This creature gains {}.",
            "Sacrifice a creature you control with flying this creature gains {}.",
            "Sacrifice a creature you control with flying it gains {}.",
            "As long as a creature you control with flying has {}, draw a card.",
            "As long as another creature you control has {}, draw a card.",
        ):
            assert not pattern.search(form.format(keyword)), form.format(keyword)

    # Must NOT match self-only keywords or "loses"
    for text in (
        "Hexproof\n{T}: Add one mana of any color.",
        "Target creature loses hexproof until end of turn.",
        "All creatures lose hexproof and indestructible until end of turn.",
        "Target creature gains flying and target opponent loses hexproof.",
    ):
        assert not hexproof.search(text), text

    for text in (
        "Indestructible\nTrample",
        "Target creature loses indestructible until end of turn.",
        "All creatures lose hexproof and indestructible until end of turn.",
        "Target creature gains vigilance and target opponent loses indestructible.",
    ):
        assert not indestructible.search(text), text


# --- R2-simulate-17: maturity._plan_fingerprint includes style ---------------------------


def test_plan_fingerprint_includes_style() -> None:
    styled = {
        "plan": {
            "table": {
                "pilot": {"strength": "standard", "style": 0.7},
            }
        }
    }
    unstyled = {
        "plan": {
            "table": {
                "pilot": {"strength": "standard"},
            }
        }
    }
    assert maturity._plan_fingerprint(styled) == pilot_fingerprint(
        policy_version=POLICY_VERSION, strength="standard", style=0.7
    )
    assert maturity._plan_fingerprint(styled) != maturity._plan_fingerprint(unstyled)
    for bad_style in (float("nan"), float("inf"), True, "0.7"):
        bad = {"plan": {"table": {"pilot": {"strength": "standard", "style": bad_style}}}}
        assert maturity._plan_fingerprint(bad) == maturity._plan_fingerprint(unstyled), bad_style


# --- R2-simulate-27: PilotAuditRecorder removes stale .gz before writing plain -----------


def test_audit_recorder_removes_stale_gz_on_start(tmp_path: Path) -> None:
    header = {
        "data_class": "SIMULATED_RESULT",
        "human_seats": [],
        "seats": [
            {"seat": 0, "deck_id": "d0", "pilot": "p0"},
            {"seat": 1, "deck_id": "d1", "pilot": "p1"},
        ],
    }
    first = pilot_audit.PilotAuditRecorder(tmp_path, "g-repeat", header)
    gz_path, _ = first.close(status="finished", winner_seats=[0], decision_count=0)
    assert gz_path.is_file()
    assert pilot_audit.audit_log_path(tmp_path, "g-repeat") == gz_path

    # Second run starts and crashes before close(): stale .gz must be gone
    second = pilot_audit.PilotAuditRecorder(tmp_path, "g-repeat", header)
    try:
        assert not gz_path.exists()
        assert second.plain_path.is_file()
        assert pilot_audit.audit_log_path(tmp_path, "g-repeat") == second.plain_path
    finally:
        second.discard()


# --- R2-simulate-02 remainder: evidence._simulations deduplicates repeated runs ----------


def _add_complete_run(
    store: StudioStore,
    run_id: str,
    *,
    seeds: list[int],
    offered: int,
    cast: int,
    deck_hash: str = "a" * 64,
    engine_pin: str | None = "pin-1",
    jar_sha: str | None = "jar-1",
    pilot_fp: str | None = "fp-1",
    completed: int | None = None,
    failed: int = 0,
) -> None:
    source = store.connection.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0]
    encoded, set_hash, size = opponent_table(PRESET)
    done = len(seeds) if completed is None else completed
    with store.connection as db:
        db.execute(
            "INSERT INTO simulation_run(run_id, deck_id, deck_hash, opponent_ids, "
            "opponent_set_hash, table_size, pilot_fingerprint, pod, engine_pin, "
            "bridge_jar_sha256, pilot_policy, seeds, games_planned, games_completed, "
            "games_failed, wins_fractional, hand_dwell_status, source_id) "
            "VALUES (?, 'x', ?, ?, ?, ?, ?, 'precon', ?, ?, 'tuned', ?, ?, ?, ?, 1.0, 'OK', ?)",
            (
                run_id,
                deck_hash,
                encoded,
                set_hash,
                size,
                pilot_fp,
                engine_pin,
                jar_sha,
                json.dumps(seeds),
                len(seeds),
                done,
                failed,
                source,
            ),
        )
        db.execute(
            "INSERT INTO simulation_card(run_id, card_id, card_name, games_completed, "
            "games_offered, games_cast_after_offer, games_rotted, offered_castable, cast_count) "
            "VALUES (?, 'card:project:0002', 'Forest', ?, ?, ?, 0, ?, ?)",
            (run_id, done, offered, cast, offered, cast),
        )
    store.bind_unbound(COMMANDER[0])


def test_evidence_simulations_deduplicate_identical_complete_runs(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        # Earlier run_id is partial; complete run must win and NOT be flagged as repeated
        _add_complete_run(
            store, "r-0-partial", seeds=[10, 11], offered=1, cast=0, completed=1, failed=1
        )
        _add_complete_run(store, "r-1", seeds=[10, 11], offered=4, cast=2)
        _add_complete_run(store, "r-2-dup", seeds=[11, 10], offered=4, cast=2)
        _add_complete_run(store, "r-3-diff-seeds", seeds=[12, 13], offered=3, cast=1)
        _add_complete_run(store, "r-4-incomplete", seeds=[10, 11], offered=2, cast=1, jar_sha=None)
        sim = _layer(_cards(store)["Forest"], "simulated_result")
        (group,) = sim["groups"]  # type: ignore[misc]
        assert group["runs"] == 3
        assert group["repeated_runs"] == 1
        assert group["games_offered"] == 9
        assert group["games_cast_after_offer"] == 4
        zahl = group["zahl"]
        assert isinstance(zahl, dict) and number_contract.check(zahl) == []
        assert any(
            "1 identisch wiederholter Serienlauf nicht doppelt gezählt." in str(h)
            for h in zahl["hinweise"]  # type: ignore[union-attr]
        )
    finally:
        store.close()


def test_evidence_simulations_keep_conflicting_complete_runs_with_caveat(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        _add_complete_run(store, "r-a", seeds=[20, 21], offered=2, cast=1)
        _add_complete_run(store, "r-b-conflict", seeds=[20, 21], offered=2, cast=2)
        sim = _layer(_cards(store)["Forest"], "simulated_result")
        (group,) = sim["groups"]  # type: ignore[misc]
        assert group["runs"] == 2
        assert group["repeated_runs"] == 0
        assert group["games_offered"] == 4
        assert group["games_cast_after_offer"] == 3
        zahl = group["zahl"]
        assert isinstance(zahl, dict)
        assert any("abweichenden Zahlen" in str(h) for h in zahl["hinweise"])  # type: ignore[union-attr]
    finally:
        store.close()


def test_evidence_simulations_never_call_runs_on_an_unknown_engine_a_repeat(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        _add_complete_run(store, "r-1", seeds=[30, 31], offered=4, cast=2, engine_pin="UNKNOWN")
        _add_complete_run(store, "r-2", seeds=[30, 31], offered=4, cast=2, engine_pin="UNKNOWN")
        sim = _layer(_cards(store)["Forest"], "simulated_result")
        (group,) = sim["groups"]  # type: ignore[misc]
        assert group["runs"] == 2
        assert group["repeated_runs"] == 0
        assert group["games_offered"] == 8
    finally:
        store.close()


def test_evidence_simulations_count_games_of_overlapping_seed_ranges_once(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        _add_complete_run(store, "r-1-small", seeds=list(range(1000, 1010)), offered=5, cast=3)
        _add_complete_run(store, "r-2-large", seeds=list(range(1000, 1020)), offered=9, cast=6)
        _add_complete_run(store, "r-3-across", seeds=list(range(1015, 1025)), offered=4, cast=4)
        _add_complete_run(
            store, "r-4-partial", seeds=[1001, 1002], offered=1, cast=1, completed=1, failed=1
        )
        sim = _layer(_cards(store)["Forest"], "simulated_result")
        (group,) = sim["groups"]  # type: ignore[misc]
        assert (group["runs"], group["repeated_runs"]) == (1, 2)
        assert (group["games_offered"], group["games_cast_after_offer"]) == (9, 6)
        zahl = group["zahl"]
        assert isinstance(zahl, dict) and number_contract.check(zahl) == []
        hints = " ".join(str(h) for h in zahl["hinweise"])  # type: ignore[union-attr]
        assert "vollständig" in hints and "teilweise gleichen Seeds" in hints
    finally:
        store.close()


def test_a_reused_pid_does_not_keep_a_dead_series_running(tmp_path: Path) -> None:
    other = subprocess.Popen(["sleep", "60"] if os.name != "nt" else ["timeout", "60"])
    try:
        start = series_reservation.process_start_time(other.pid)
        if start is None:
            pytest.skip("this OS gives no process start time")
        claim = series_reservation.reservation_path(tmp_path, "batch-1-x")
        own = {"pid": other.pid, "status": "running"}
        cases = (
            # recorded start time of the dead owner differs: the PID was reused
            ({"pid_start_time": start + 1}, None, False),
            ({"pid_start_time": start}, None, True),
            # old files without it: the process is younger than what was written
            ({}, time.time() - 3600, False),
            ({}, time.time(), True),
            ({}, None, True),
        )
        for extra, written, alive in cases:
            stamp = {} if written is None else {"created_epoch": written}
            claim.write_text(json.dumps({**own, **extra, **stamp}), encoding="utf-8")
            assert simulations._claim_abandoned(tmp_path, "batch-1-x") is not alive
            record = {"owner_pid": other.pid, "status": "running", **extra}
            shown = simulations.normalize_disk_batch(record, written_epoch=written)
            assert shown["status"] == ("running" if alive else "interrupted"), (extra, written)
            assert "pid_start_time" not in shown
    finally:
        other.kill()
        other.wait()
    claim.unlink()
    assert series_reservation.try_reserve(tmp_path, "batch-1-x")
    held = json.loads(claim.read_text(encoding="utf-8"))
    assert held["pid_start_time"] == series_reservation.process_start_time(os.getpid())


def test_claims_are_removed_only_when_their_process_is_gone(tmp_path: Path) -> None:
    old = time.time() - 2 * series_reservation.STALE_AFTER_SECONDS
    assert series_reservation.try_reserve(tmp_path, "mine")  # a live series running for days
    os.utime(series_reservation.reservation_path(tmp_path, "mine"), (old, old))
    assert series_reservation.reap_stale(tmp_path) == []

    # killed between create and write, and a guard of a killed takeover: neither blocks a day
    claim = series_reservation.reservation_path(tmp_path, "batch-1-x")
    claim.write_text("", encoding="utf-8")
    assert simulations._claim_for_resume(tmp_path, "batch-1-x") is False, "may still be written"
    (tmp_path / "batch-1-x.takeover.reserve").write_text("", encoding="utf-8")
    grace = time.time() - 2 * simulations.UNREADABLE_CLAIM_GRACE_SECONDS
    os.utime(claim, (grace, grace))
    assert simulations._claim_for_resume(tmp_path, "batch-1-x") is True
    simulations._release_claim(tmp_path, "batch-1-x")


def test_reap_stale_keeps_a_claim_recreated_before_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claim = series_reservation.reservation_path(tmp_path, "batch-1-x")
    claim.write_text("", encoding="utf-8")
    old = time.time() - 2 * series_reservation.STALE_AFTER_SECONDS
    os.utime(claim, (old, old))
    real_lock = series_reservation.takeover_lock

    @contextlib.contextmanager
    def late_lock(folder: Path) -> Iterator[None]:
        claim.unlink()  # another process reaped it and a third one claimed the id anew
        claim.write_text("", encoding="utf-8")  # not yet written
        with real_lock(folder):
            yield

    monkeypatch.setattr(series_reservation, "takeover_lock", late_lock)

    assert series_reservation.reap_stale(tmp_path) == []
    assert claim.exists()


def test_a_claim_recreated_while_it_is_judged_counts_as_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claim = series_reservation.reservation_path(tmp_path, "batch-1-x")
    claim.write_text("", encoding="utf-8")
    old = time.time() - 2 * simulations.UNREADABLE_CLAIM_GRACE_SECONDS
    os.utime(claim, (old, old))
    real_read = Path.read_text

    def recreated(self: Path, *args: Any, **kwargs: Any) -> str:
        if self == claim:
            claim.unlink()
            claim.write_text("", encoding="utf-8")
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", recreated)

    assert simulations._claim_abandoned(tmp_path, "batch-1-x") is False


def test_a_takeover_lock_that_cannot_be_opened_raises_nothing(tmp_path: Path) -> None:
    (tmp_path / series_reservation.TAKEOVER_LOCK_NAME).mkdir()  # open() now fails with OSError
    claim = series_reservation.reservation_path(tmp_path, "batch-1-x")
    claim.write_text("", encoding="utf-8")
    old = time.time() - 2 * series_reservation.STALE_AFTER_SECONDS
    os.utime(claim, (old, old))

    assert series_reservation.reap_stale(tmp_path) == []
    assert simulations._claim_for_resume(tmp_path, "batch-1-x") is False
    assert claim.exists()


def _sim_group(store: StudioStore) -> tuple[dict[str, object], str]:
    sim = _layer(_cards(store)["Forest"], "simulated_result")
    (group,) = sim["groups"]  # type: ignore[misc]
    zahl = group["zahl"]
    assert isinstance(zahl, dict) and number_contract.check(zahl) == []
    return group, " ".join(str(h) for h in zahl["hinweise"])  # type: ignore[union-attr]


def test_evidence_simulations_count_games_of_incomplete_runs_once(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        _add_complete_run(store, "r-1", seeds=list(range(10)), offered=5, cast=3)
        _add_complete_run(
            store, "r-2", seeds=list(range(100)), offered=40, cast=20, completed=99, failed=1
        )
        _add_complete_run(
            store, "r-3", seeds=list(range(95, 105)), offered=4, cast=2, completed=9, failed=1
        )
        group, hints = _sim_group(store)
        assert (group["runs"], group["games_offered"], group["repeated_runs"]) == (1, 40, 2)
        assert "vollständig" in hints and "teilweise gleichen Seeds" in hints
        assert "widersprechen" not in hints
    finally:
        store.close()


def test_evidence_simulations_name_a_contained_run_that_contradicts(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        _add_complete_run(store, "r-1-large", seeds=list(range(20)), offered=9, cast=6)
        _add_complete_run(store, "r-2-small", seeds=list(range(10)), offered=10, cast=6)
        group, hints = _sim_group(store)
        assert (group["runs"], group["games_offered"], group["repeated_runs"]) == (1, 9, 1)
        assert "widersprechen" in hints
    finally:
        store.close()
