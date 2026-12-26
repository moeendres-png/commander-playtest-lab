"""Regression tests for remaining R2-simulate bugs (Refs #2567, #2564)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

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
    ):
        assert hexproof.search(text), text

    for text in (
        "Creatures you control gain hexproof and indestructible until end of turn.",
        "Target permanent you control gains hexproof and indestructible until end of turn.",
        "Equipped permanent has indestructible.",
    ):
        assert indestructible.search(text), text

    # Must NOT match self-only keywords or "loses"
    for text in (
        "Hexproof\n{T}: Add one mana of any color.",
        "Target creature loses hexproof until end of turn.",
        "All creatures lose hexproof and indestructible until end of turn.",
    ):
        assert not hexproof.search(text), text

    for text in (
        "Indestructible\nTrample",
        "Target creature loses indestructible until end of turn.",
        "All creatures lose hexproof and indestructible until end of turn.",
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
) -> None:
    source = store.connection.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0]
    encoded, set_hash, size = opponent_table(PRESET)
    with store.connection as db:
        db.execute(
            "INSERT INTO simulation_run(run_id, deck_id, deck_hash, opponent_ids, "
            "opponent_set_hash, table_size, pilot_fingerprint, pod, engine_pin, "
            "bridge_jar_sha256, pilot_policy, seeds, games_planned, games_completed, "
            "games_failed, wins_fractional, hand_dwell_status, source_id) "
            "VALUES (?, 'x', ?, ?, ?, ?, ?, 'precon', ?, ?, 'tuned', ?, ?, ?, 0, 1.0, 'OK', ?)",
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
                len(seeds),
                source,
            ),
        )
        db.execute(
            "INSERT INTO simulation_card(run_id, card_id, card_name, games_completed, "
            "games_offered, games_cast_after_offer, games_rotted, offered_castable, cast_count) "
            "VALUES (?, 'card:project:0002', 'Forest', ?, ?, ?, 0, ?, ?)",
            (run_id, len(seeds), offered, cast, offered, cast),
        )
    store.bind_unbound(COMMANDER[0])


def test_evidence_simulations_deduplicate_identical_complete_runs(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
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
        assert any("1 identisch wiederholte" in str(h) for h in zahl["hinweise"])  # type: ignore[union-attr]
    finally:
        store.close()
