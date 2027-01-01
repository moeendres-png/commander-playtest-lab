"""Self-contained unit tests for PR DB-C (#1404 op. 6 paired series & C-3 readiness audit)."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient

from commander_lab.agents.card_knowledge import CardCatalogError
from commander_lab.models import RulesDeckInput
from commander_lab.qualification.current_boundary.bridge_launcher import (
    canonical_xmage_engine_pin,
)
from commander_lab.studio import (
    StudioStore,
    builder,
    card_outcomes,
    games,
    launch,
    paired_comparison,
    paired_series,
    strength_view,
)
from commander_lab.studio.decks import RevisionCard, create_revision
from commander_lab.studio.paired_series import PairedSeriesManager
from commander_lab.studio.store import now_utc
from commander_lab.studio.strength import StrengthSettings
from commander_lab.studio.web import create_app

COMMANDER = "Chulane, Teller of Tales"
REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"


def _ensure_source(store: StudioStore, source_id: str, data_class: str, title: str) -> None:
    store.connection.execute(
        "INSERT OR IGNORE INTO source (source_id, data_class, title, sha256, imported_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (source_id, data_class, title, "0" * 64, now_utc()),
    )


def _add_card(
    store: StudioStore,
    card_id: str,
    name: str,
    *,
    identity: str = "G,U,W",
    mana_cost: str = "{1}{G}",
    mana_value: float = 2.0,
    type_line: str = "Creature — Elf Druid",
    oracle_text: str = "Tap: Add {G}.",
    legal: int = 1,
    owned: int = 1,
    available: int = 1,
    roles: tuple[str, ...] = (),
    is_basic: int = 0,
    oracle_id: str | None = None,
) -> None:
    oid = oracle_id or f"oid-{card_id}"
    src_id = "src-card-fixture"
    with store.connection:
        _ensure_source(store, src_id, "ORIGINAL_SOURCE", "Test Card Fixture")
        store.connection.execute(
            "INSERT OR REPLACE INTO card "
            "(card_id, oracle_id, oracle_name, color_identity, mana_cost, mana_value, "
            "type_line, oracle_text, is_basic_land, commander_legal, source_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                card_id,
                oid,
                name,
                identity,
                mana_cost,
                mana_value,
                type_line,
                oracle_text,
                is_basic,
                legal,
                src_id,
            ),
        )
        store.connection.execute(
            "INSERT OR REPLACE INTO inventory "
            "(card_id, observed, owned_lower_bound, reserved, available_lower_bound, "
            "quantity_exact, source_id) "
            "VALUES (?, 1, ?, 0, ?, ?, ?)",
            (card_id, owned, available, owned, src_id),
        )
        for role in roles:
            store.connection.execute(
                "INSERT OR IGNORE INTO card_role (oracle_id, role, source_id) VALUES (?, ?, ?)",
                (oid, role, src_id),
            )
        store.connection.execute(
            "INSERT OR REPLACE INTO scryfall_card "
            "(oracle_id, scryfall_id, name, front_name, layout, mana_cost, mana_value, "
            "type_line, oracle_text, color_identity, commander_legality, keywords, "
            "produced_mana, source_id) "
            "VALUES (?, ?, ?, ?, 'normal', ?, ?, ?, ?, ?, ?, '[]', '[]', ?)",
            (
                oid,
                f"scry-{card_id}",
                name,
                name,
                mana_cost,
                mana_value,
                type_line,
                oracle_text,
                identity,
                "legal" if legal else "not_legal",
                src_id,
            ),
        )


def _seed_signal(
    store: StudioStore,
    card_name: str,
    *,
    edhrec_pct: float = 0.50,
    cohort_pct: float = 0.60,
) -> None:
    with store.connection:
        _ensure_source(store, "src-sig-edhrec", "PUBLIC_AGGREGATED", "EDHREC Fixture")
        _ensure_source(store, "src-sig-corpus", "PUBLIC_AGGREGATED", "Corpus Fixture")
        store.connection.execute(
            "INSERT OR REPLACE INTO card_signal "
            "(commander_name, card_name, signal, value, numerator, denominator, source_id) "
            "VALUES ('', ?, 'edhrec_global_inclusion', ?, ?, 100, 'src-sig-edhrec')",
            (card_name, edhrec_pct, round(edhrec_pct * 100)),
        )
        store.connection.execute(
            "INSERT OR REPLACE INTO card_signal "
            "(commander_name, card_name, signal, value, numerator, denominator, source_id) "
            "VALUES (?, ?, 'edhrec_commander_inclusion', ?, ?, 100, 'src-sig-corpus')",
            (COMMANDER, card_name, cohort_pct, round(cohort_pct * 100)),
        )


def _make_store(tmp_path: Path) -> tuple[StudioStore, Path]:
    folder = tmp_path / "studio_data"
    store = StudioStore.open(folder)
    _add_card(
        store,
        "cid-chulane",
        COMMANDER,
        identity="G,U,W",
        mana_cost="{2}{G}{W}{U}",
        mana_value=5.0,
        type_line="Legendary Creature — Human Druid",
        roles=("card_draw",),
    )
    _add_card(
        store,
        "cid-forest",
        "Forest",
        identity="G",
        mana_cost="",
        mana_value=0.0,
        type_line="Basic Land — Forest",
        is_basic=1,
        owned=120,
        available=120,
    )
    _add_card(
        store,
        "cid-sol-ring",
        "Sol Ring",
        identity="",
        mana_cost="{1}",
        mana_value=1.0,
        type_line="Artifact",
        roles=("ramp", "mana_rock"),
        owned=2,
        available=2,
    )
    _add_card(
        store,
        "cid-llanowar",
        "Llanowar Elves",
        identity="G",
        mana_cost="{G}",
        mana_value=1.0,
        type_line="Creature — Elf Druid",
        roles=("ramp", "mana_dork"),
        owned=2,
        available=2,
    )
    _add_card(
        store,
        "cid-signet",
        "Arcane Signet",
        identity="",
        mana_cost="{2}",
        mana_value=2.0,
        type_line="Artifact",
        roles=("ramp", "mana_rock"),
        owned=2,
        available=2,
    )
    return store, folder


def _wait_job(manager: PairedSeriesManager, folder: Path, series_id: str) -> dict[str, object]:
    # The limit only catches a hung job. It was two seconds, and a job that writes some 160 files
    # once missed that in CI; the last state in the message tells a slow job from a stuck one.
    deadline = time.monotonic() + 60
    data: dict[str, object] | None = None
    while time.monotonic() < deadline:
        data = manager.get_series(folder, series_id)
        if data is not None and data.get("status") in {"completed", "failed", "cancelled"}:
            return data
        time.sleep(0.02)
    raise AssertionError(f"paired job {series_id} still runs after 60 s: {data}")


def _mock_exposure(
    game_id: str,
    *,
    seed: int,
    seat: int,
    tested_deck_id: str,
    won: bool,
    opponents: list[str] | None = None,
) -> dict[str, object]:
    # The real planned pod (#2226): opponent seats name the planned decks in
    # the pod_decks rotation (default: the precon preset these series play).
    pod = opponents if opponents is not None else list(paired_series.POD_PRESETS["precon"])
    table = len(pod) + 1
    order = [tested_deck_id, *pod]
    seats = []
    for s in range(table):
        did = order[(s - seat) % table]
        w_credit = (
            1.0
            if (s == seat and won) or (s != seat and not won and s == (seat + 1) % table)
            else 0.0
        )
        seats.append({"seat": s, "deck_id": did, "win_credit": w_credit})
    return {
        "game_id": game_id,
        "seed": seed,
        "engine_commit": canonical_xmage_engine_pin(),
        "bridge_jar_sha256": None,
        "bridge_qualification_state": "UNKNOWN",
        "covered_by_sealed_epoch": False,
        "pilot": "GenericCommanderPilot 1.0.0",
        "decision_policy": "heuristic",
        "seats": seats,
    }


def test_estimate_series_duration_is_a_floor_at_the_measured_batch_rate() -> None:
    est = paired_series.estimate_series_duration(20)
    assert est["budget_pairs"] == 20
    assert est["max_games"] == 40
    # the one measured rate: 541.2 games/hour for a whole 6-worker batch series (#1251)
    assert est["measured_batch_games_per_hour"] == 541.2
    assert est["minimum_seconds"] == round(40 * 3600.0 / 541.2)
    assert est["minimum_minutes"] == round(est["minimum_seconds"] / 60.0, 1)
    assert (est["estimated_seconds"], est["estimated_minutes"]) == (
        est["minimum_seconds"],
        est["minimum_minutes"],
    )
    assert est["minimum_is_lower_bound"] is True
    assert str(est["basis"]).startswith("mindestens ~")
    assert "estimated_games_per_hour" not in est
    # throughput of paired series is unmeasured
    assert "ungemessen" in str(est["throughput_source"])
    assert "ungemessen" in str(est["basis"])


def test_series_plan_names_the_detectable_difference_and_its_assumptions() -> None:
    from commander_lab.engine.rules.full_game_comparison import (
        PLANNED_PAIR_SD,
        difference_quantiles,
    )

    plan = paired_series.estimate_series_duration(40)["planning"]
    assert isinstance(plan, dict)
    # the evaluation's arithmetic: t at seeds - 1 = 9 df, (t95 + t80) * 0.63 / sqrt(40) = 31.3 pp,
    # with the design effect 1.75 of four seats per seed 41.5 pp (normal quantiles: 27.9 / 36.9)
    t95, t80 = difference_quantiles(9)
    expected = (t95 + t80) * PLANNED_PAIR_SD / 40**0.5 * 100
    assert plan["detectable_pp_low"] == round(expected, 1) == 31.3
    assert plan["detectable_pp_high"] == round(expected * 1.75**0.5, 1) == 41.5
    # 5 pp needs about 1254 pairs (independent seeds) up to 2195 (design effect 1.75)
    assert (plan["pairs_needed_low"], plan["pairs_needed_high"]) == (1254, 2195)
    assumptions = plan["assumptions"]
    assert assumptions["confidence"] == 0.95 and assumptions["power"] == 0.80
    assert assumptions["degrees_of_freedom"] == 9
    assert assumptions["pair_sd_independent_exact"] == 0.6124
    assert "unmeasured" in assumptions["pair_sd_basis"]
    one_seat = paired_series.estimate_series_duration(40, seats_per_seed=1)["planning"]
    assert one_seat["detectable_pp_high"] == one_seat["detectable_pp_low"] == 28.6
    assert one_seat["assumptions"]["degrees_of_freedom"] == 39
    # cross-check with the methods paper: about 5.5 pp at 1000 pairs
    assert paired_series.planned_detectable_difference_pp(1000, 1)["detectable_pp_low"] == 5.6
    # a job plans with its own seats per seed, not a fixed four
    assert (
        paired_series.estimate_series_duration(40, seats_per_seed=3)["planning"]["assumptions"][
            "seats_per_seed"
        ]
        == 3
    )


def test_validate_series_id_rejects_upper_case_that_no_game_id_may_hold() -> None:
    with pytest.raises(ValueError):
        paired_series.validate_series_id("scr-A")


def test_the_longest_series_id_still_makes_a_valid_game_id() -> None:
    longest = "a" * 60
    assert paired_series.validate_series_id(longest) == longest
    assert games._checked_id(f"{longest}-variant-s1234567-t7")
    with pytest.raises(ValueError, match="lower-case letters"):
        paired_series.validate_series_id("a" * 61)


def test_validate_series_id_rejects_path_traversal() -> None:
    assert paired_series.validate_series_id("paired-123-1-abcd") == "paired-123-1-abcd"
    for bad in ["../etc/passwd", "foo/bar", "a b", ".hidden", ""]:
        with pytest.raises(ValueError, match="invalid series_id"):
            paired_series.validate_series_id(bad)


def test_paired_series_decided_early_stop_and_tier_invariance(tmp_path: Path) -> None:
    store, folder = _make_store(tmp_path)
    try:
        for name in ("Sol Ring", "Llanowar Elves", "Arcane Signet"):
            _seed_signal(store, name, edhrec_pct=0.5, cohort_pct=0.6)
        tier_before = strength_view.compute(store, COMMANDER, StrengthSettings())

        rev_base = create_revision(
            store,
            deck_id="chulane-test",
            name="Chulane Test",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-llanowar", 1, "main"),
                RevisionCard("cid-forest", 97, "main"),
            ],
        )
        rev_var = create_revision(
            store,
            deck_id="chulane-test",
            name="Chulane Test",
            branch="variant",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 97, "main"),
            ],
        )

        # Deterministic mock where variant always wins and base always loses -> decides early
        def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "chulane-test--base" if arm == "base" else "chulane-test--variant"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=did,
                    won=(arm == "variant"),
                ),
                "failure_class": None,
            }

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=40,
            look_every_pairs=8,
            base_seed=2000,
            rotate_seats=True,
            play_override=_play,
        )
        # Same deck_id on both revisions must be automatically disambiguated
        assert job.base_deck.deck_id != job.variant_deck.deck_id

        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "completed"
        res = finished["result"]
        assert isinstance(res, dict)
        assert res["status"] == "DECIDED"
        assert res["answer"] == "ABOVE"
        assert res["pairs_completed"] < 40
        assert res["difference_pp"] == pytest.approx(100.0)
        assert res["data_class"] == "SIMULATED_RESULT"

        disk_file = folder / "games" / f"{job.series_id}.paired.json"
        assert disk_file.is_file()
        assert len(mgr.list_series(folder)) == 1

        # Simulation results NEVER touch strength_view weights or tiers (weight stays 0)
        tier_after = strength_view.compute(store, COMMANDER, StrengthSettings())
        assert tier_after["cards"] == tier_before["cards"]
    finally:
        store.close()


def test_paired_series_not_decided_and_preflight_same_revision_rejected(tmp_path: Path) -> None:
    store, folder = _make_store(tmp_path)
    try:
        rev_a = create_revision(
            store,
            deck_id="deck-a",
            name="Deck A",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        rev_b = create_revision(
            store,
            deck_id="deck-b",
            name="Deck B",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )

        def _noop_play(_arm: str, _seed: int, _seat: int) -> paired_comparison.PlayedGame:
            return {"exposure": None, "failure_class": "noop"}

        mgr = PairedSeriesManager()
        with pytest.raises(ValueError, match="verschiedene"):
            mgr.start_series(
                store,
                folder,
                base_revision_id=rev_a,
                variant_revision_id=rev_a,
                play_override=_noop_play,
            )

        # Tied outcomes -> exhausts budget and reports NOT_DECIDED
        def _tied(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "deck-a" if arm == "base" else "deck-b"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=did,
                    won=False,
                ),
                "failure_class": None,
            }

        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            budget_pairs=8,
            look_every_pairs=4,
            rotate_seats=False,
            play_override=_tied,
        )
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "completed"
        assert finished["result"]["status"] == "NOT_DECIDED"  # type: ignore[index]
        assert finished["result"]["pairs_completed"] == 8  # type: ignore[index]
    finally:
        store.close()


def test_paired_series_counts_only_games_that_did_not_fail_as_played(tmp_path: Path) -> None:
    store, folder = _make_store(tmp_path)
    try:
        rev_a = create_revision(
            store,
            deck_id="deck-a",
            name="Deck A",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        rev_b = create_revision(
            store,
            deck_id="deck-b",
            name="Deck B",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        failed: list[tuple[str, int, int]] = []

        def _one_failure(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            if not failed:
                failed.append((arm, seed, seat))
                return {"exposure": None, "failure_class": "EngineError"}
            did = "deck-a" if arm == "base" else "deck-b"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}", seed=seed, seat=seat, tested_deck_id=did, won=False
                ),
                "failure_class": None,
            }

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            budget_pairs=8,
            look_every_pairs=8,
            rotate_seats=False,
            play_override=_one_failure,
        )
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "completed" and len(failed) == 1
        # sixteen games were attempted; the one that failed is not a played game
        assert finished["games_played"] == 15 and finished["games_planned_max"] == 16
        # extra progress outside the budget-bound plan is rejected (#2226),
        # never recorded or counted back
        with pytest.raises(ValueError, match="außerhalb des Plans"):
            job.mark_game_played("base", 999, 0)
        assert job.to_dict()["games_played"] == 15
        with pytest.raises(ValueError, match="außerhalb des Plans"):
            job._append_game_result(
                "base", 999, 0, {"exposure": None, "failure_class": "EngineError"}
            )
        assert ("base", 999, 0) not in job._live_games
    finally:
        store.close()


def test_paired_series_plays_the_variant_in_the_baseline_library_slots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A one-card swap reaches the engine in the baseline's slots, not re-sorted.

    Studio snapshots list their cards by name, so a swap that crosses the alphabet shifts
    every card in between to another library slot and the paired games of one seed share
    no shuffle. The engine reads the deck files, so the files themselves must hold the
    aligned order.
    """
    from collections import Counter

    from commander_lab.engine.rules.project import load_rules_deck_snapshot

    # synthetic card names: the engine/pilot card preflight is not under test here
    monkeypatch.setattr(builder, "sim_readiness_available", lambda: False)
    store, folder = _make_store(tmp_path)
    try:
        named = [f"Middle Card {letter}" for letter in "BCDEFGHIJK"]
        for index, name in enumerate([*named, "Zephyr Card", "Aardvark Card"]):
            _add_card(store, f"cid-slot-{index}", name)
        shared = [RevisionCard(f"cid-slot-{index}", 1, "main") for index in range(len(named))]
        commander = RevisionCard("cid-chulane", 1, "commander")
        forests = RevisionCard("cid-forest", 88, "main")
        rev_base = create_revision(
            store,
            deck_id="slot-base",
            name="Slot Base",
            cards=[commander, *shared, RevisionCard("cid-slot-10", 1, "main"), forests],
        )
        rev_var = create_revision(
            store,
            deck_id="slot-variant",
            name="Slot Variant",
            cards=[commander, *shared, RevisionCard("cid-slot-11", 1, "main"), forests],
        )

        def _noop(_arm: str, _seed: int, _seat: int) -> paired_comparison.PlayedGame:
            return {"exposure": None, "failure_class": "noop"}

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            budget_pairs=4,
            look_every_pairs=4,
            rotate_seats=False,
            play_override=_noop,
        )
        finished = _wait_job(mgr, folder, job.series_id)
        base_file = job.paths_by_deck_id[job.base_deck.deck_id]
        variant_file = job.paths_by_deck_id[job.variant_deck.deck_id]
        base_main = load_rules_deck_snapshot(base_file).mainboard
        variant_main = load_rules_deck_snapshot(variant_file).mainboard
        differing = [
            (index, b, v)
            for index, (b, v) in enumerate(zip(base_main, variant_main, strict=True))
            if b != v
        ]
        assert differing == [(base_main.index("Zephyr Card"), "Zephyr Card", "Aardvark Card")]
        # the variant still plays exactly its own cards
        revision_cards = Counter([*named, "Aardvark Card", *(["Forest"] * 88)])
        assert Counter(variant_main) == revision_cards
        assert job.variant_deck.mainboard == variant_main

        alignment = finished["slot_alignment"]
        assert isinstance(alignment, dict)
        assert alignment["swapped_slots"] == 1
        assert alignment["appended"] == 0 and alignment["dropped"] == 0
        assert (
            alignment["played_mainboard_sha256"]
            == hashlib.sha256("\n".join(variant_main).encode()).hexdigest()
        )
        result = finished["result"]
        assert isinstance(result, dict)
        assert result["execution"]["slot_alignment"] == alignment
        # consecutive seeds on purpose: the starting seat is seed % players
        assert finished["seed_plan"] == {
            "purpose": "unspecified",
            "first_seed": 1000,
            "last_seed": 1003,
            "seeds_planned": 4,
            "seed_rule": "consecutive",
            "player_count": 4,
            "starting_seat_rule": "seed % player_count",
            # the stop rule is fixed before the first game (#2490)
            "look_design": paired_series.current_look_design(
                4, seats_per_seed=1, table_size=4, purpose="unspecified"
            ).to_dict(),
        }
        assert result["execution"]["seed_plan"] == finished["seed_plan"]
        with pytest.raises(ValueError, match="purpose"):
            mgr.start_series(
                store,
                folder,
                base_revision_id=rev_base,
                variant_revision_id=rev_var,
                play_override=_noop,
                purpose="whatever",
            )
    finally:
        store.close()


def test_opponent_resolution_all_pods_and_fail_closed() -> None:
    for pod_name, expected_ids in launch.POD_PRESETS.items():
        paths = paired_series.resolve_opponent_paths(pod_name, None)
        assert len(paths) == len(expected_ids) == 3
        assert all(p.is_file() for p in paths)

    with pytest.raises(ValueError, match="Unbekannter Gegnertisch"):
        paired_series.resolve_opponent_paths("nonexistent-pod", None)

    with pytest.raises(ValueError, match="Unbekanntes Gegner-Deck"):
        paired_series.resolve_opponent_paths("precon", ["missing/deck-id"])

    with pytest.raises(ValueError, match="doppelt"):
        paired_series.resolve_opponent_paths("precon", ["kaervek/current", "kaervek/current"])

    with pytest.raises(ValueError, match="zwischen 1 und 7"):  # 2..8 seats since #1672
        paired_series.resolve_opponent_paths("precon", [])
    with pytest.raises(ValueError, match="zwischen 1 und 7"):
        paired_series.resolve_opponent_paths("precon", [f"precon/x{i}" for i in range(8)])


def test_simulator_readiness_audit_fail_closed_gaps_and_real_chulane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, _folder = _make_store(tmp_path)
    try:
        for name in ("Sol Ring", "Llanowar Elves", "Arcane Signet"):
            _seed_signal(store, name, edhrec_pct=0.8, cohort_pct=0.8)
        _add_card(store, "cid-mystery", "Mystery Card Not In Engine", roles=("removal",))
        _seed_signal(store, "Mystery Card Not In Engine", edhrec_pct=0.95, cohort_pct=0.95)

        # DFC card in deck with separate front_name so engine_name != oracle_name
        with store.connection:
            _ensure_source(store, "src-card-fixture", "ORIGINAL_SOURCE", "Test Card Fixture")
            oid_dfc = "oid-cid-dfc"
            store.connection.execute(
                "INSERT OR REPLACE INTO card "
                "(card_id, oracle_id, oracle_name, color_identity, mana_cost, mana_value, "
                "type_line, oracle_text, is_basic_land, commander_legal, source_id) "
                "VALUES ('cid-dfc', ?, 'Bala Ged Recovery // Bala Ged Sanctuary', 'G', '{2}{G}', 3.0, "
                "'Sorcery // Land', '', 0, 1, 'src-card-fixture')",
                (oid_dfc,),
            )
            store.connection.execute(
                "INSERT OR REPLACE INTO inventory "
                "(card_id, observed, owned_lower_bound, reserved, available_lower_bound, quantity_exact, source_id) "
                "VALUES ('cid-dfc', 1, 1, 0, 1, 1, 'src-card-fixture')"
            )
            store.connection.execute(
                "INSERT OR REPLACE INTO scryfall_card "
                "(oracle_id, scryfall_id, name, front_name, layout, mana_cost, mana_value, "
                "type_line, oracle_text, color_identity, commander_legality, keywords, produced_mana, source_id) "
                "VALUES (?, 'scry-cid-dfc', 'Bala Ged Recovery // Bala Ged Sanctuary', "
                "'Bala Ged Recovery', 'modal_dfc', '{2}{G}', 3.0, 'Sorcery // Land', '', 'G', 'legal', '[]', '[]', 'src-card-fixture')",
                (oid_dfc,),
            )
        _seed_signal(
            store,
            "Bala Ged Recovery // Bala Ged Sanctuary",
            edhrec_pct=0.9,
            cohort_pct=0.9,
        )

        deck_cards = [
            RevisionCard("cid-chulane", 1, "commander"),
            RevisionCard("cid-sol-ring", 1, "main"),
            RevisionCard("cid-dfc", 1, "main"),
            RevisionCard("cid-forest", 97, "main"),
        ]

        # 1. Fail closed when catalogs unavailable
        unk = paired_series.simulator_readiness_audit(
            store,
            [COMMANDER],
            cards=deck_cards,
            available_check=lambda: False,
        )
        assert unk["available"] is False
        assert unk["status"] == "UNKNOWN"

        # 1b. Fail closed when CardCatalogError is raised during pilot catalog probe/lookup
        monkeypatch.setattr(
            paired_series,
            "card_facts",
            lambda _name: (_ for _ in ()).throw(CardCatalogError("corrupt pilot catalog")),
        )
        unk_corrupt = paired_series.simulator_readiness_audit(
            store,
            [COMMANDER],
            cards=deck_cards,
            available_check=lambda: True,
        )
        assert unk_corrupt["available"] is False
        assert unk_corrupt["status"] == "UNKNOWN"
        monkeypatch.undo()

        # 2. Reports missing engine status & missing pilot knowledge; excludes DFC in deck
        looked_up_names: list[str] = []

        def _status_lookup(name: str) -> str:
            looked_up_names.append(name)
            return "MISSING" if "Mystery" in name else "OK"

        audit = paired_series.simulator_readiness_audit(
            store,
            [COMMANDER],
            cards=deck_cards,
            tiers=("S", "A"),
            available_check=lambda: True,
            status_lookup=_status_lookup,
            pilot_known=lambda name: "Mystery" not in name,
        )
        assert audit["available"] is True
        assert audit["status"] == "GAPS_FOUND"
        assert audit["deck"]["total"] == 4  # type: ignore[index]
        assert audit["deck"]["ready"] == 4  # type: ignore[index]
        assert "Bala Ged Recovery" in looked_up_names
        free = audit["free_top_candidates"]
        assert isinstance(free, dict)
        cand_names = {item["name"] for item in free["items"]}
        assert "Bala Ged Recovery // Bala Ged Sanctuary" not in cand_names
        issue_names = [i["name"] for i in free["issues"]]
        assert "Mystery Card Not In Engine" in issue_names

        # 3. Clean audit passes when all deck + Tier-S/A candidates are OK
        clean = paired_series.simulator_readiness_audit(
            store,
            [COMMANDER],
            cards=deck_cards,
            tiers=("S", "A"),
            available_check=lambda: True,
            status_lookup=lambda _: "OK",
            pilot_known=lambda _: True,
        )
        assert clean["status"] == "OK"

        # 4. cards=None falls back cleanly to repo baseline when present
        fallback = paired_series.simulator_readiness_audit(
            store,
            [COMMANDER],
            cards=None,
            tiers=("S", "A"),
            available_check=lambda: True,
            status_lookup=lambda _: "OK",
            pilot_known=lambda _: True,
        )
        assert fallback["available"] is True
        assert fallback["deck"]["total"] >= 1  # type: ignore[index]

        # 5. Live catalog sanity check (skipped only if local catalogs absent)
        if builder.sim_readiness_available():
            live_chulane = paired_series.simulator_readiness_audit(
                store, [COMMANDER], cards=deck_cards
            )
            assert live_chulane["available"] is True
            assert live_chulane["deck"]["total"] == 4  # type: ignore[index]
    finally:
        store.close()


def test_paired_manager_isolates_distinct_data_folders(tmp_path: Path) -> None:
    folder_a = tmp_path / "a"
    folder_b = tmp_path / "b"
    store_a, _ = _make_store(folder_a)
    store_b, _ = _make_store(folder_b)
    try:
        rev_a = create_revision(
            store_a,
            deck_id="iso-a",
            name="Iso A",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-forest", 99, "main"),
            ],
        )
        rev_b = create_revision(
            store_a,
            deck_id="iso-a",
            name="Iso A",
            branch="var",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )

        def _tied(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "iso-a--base" if arm == "base" else "iso-a--variant"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}", seed=seed, seat=seat, tested_deck_id=did, won=False
                ),
                "failure_class": None,
            }

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store_a,
            folder_a / "studio_data",
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            budget_pairs=4,
            look_every_pairs=4,
            rotate_seats=False,
            play_override=_tied,
        )
        _wait_job(mgr, folder_a / "studio_data", job.series_id)
        assert len(mgr.list_series(folder_a / "studio_data")) == 1
        assert mgr.list_series(folder_b / "studio_data") == []
        assert mgr.get_series(folder_b / "studio_data", job.series_id) is None
    finally:
        store_a.close()
        store_b.close()


def test_web_paired_and_readiness_routes_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, folder = _make_store(tmp_path)
    try:
        for name in ("Sol Ring", "Llanowar Elves", "Arcane Signet"):
            _seed_signal(store, name, edhrec_pct=0.7, cohort_pct=0.7)
        rev_a = create_revision(
            store,
            deck_id="chulane-web",
            name="Chulane Web",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        rev_b = create_revision(
            store,
            deck_id="chulane-web",
            name="Chulane Web",
            branch="var",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
    finally:
        store.close()

    # Pre-seed one persisted .paired.json file on disk to test list/get routes cleanly
    persisted_id = "paired-999999-1-abcd1234"
    games_dir = folder / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    (games_dir / f"{persisted_id}.paired.json").write_text(
        json.dumps(
            {
                "schema": paired_series.SCHEMA_PAIRED_JOB,
                "series_id": persisted_id,
                "status": "completed",
                "base_ref": rev_a,
                "variant_ref": rev_b,
                "pod": "precon",
                "budget_pairs": 4,
                "pairs_attempted": 4,
                "created_at": now_utc(),
                "result": {"status": "NOT_DECIDED", "difference_pp": 0.0},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("STUDIO_GAMES_DIR", str(games_dir))
    app = create_app(folder)
    client = TestClient(app)
    hdr = {"x-studio": "1"}

    listed = client.get("/api/simulations/paired")
    assert listed.status_code == 200
    assert any(item["series_id"] == persisted_id for item in listed.json())

    one = client.get(f"/api/simulations/paired/{persisted_id}")
    assert one.status_code == 200
    assert one.json()["status"] == "completed"

    missing_get = client.get("/api/simulations/paired/paired-unknown-1")
    assert missing_get.status_code == 404

    missing_cancel = client.post("/api/simulations/paired/paired-unknown-1/cancel", headers=hdr)
    assert missing_cancel.status_code == 404

    bad_id = client.get("/api/simulations/paired/invalid!id")
    assert bad_id.status_code == 422

    # Same revision must return 422
    same_err = client.post(
        "/api/simulations/paired",
        json={"base_revision_id": rev_a, "variant_revision_id": rev_a},
        headers=hdr,
    )
    assert same_err.status_code == 422

    # Readiness audit route
    audit_resp = client.post(
        "/api/simulations/readiness-audit",
        json={"commander": COMMANDER, "tiers": ["S", "A"]},
        headers=hdr,
    )
    assert audit_resp.status_code == 200
    payload = audit_resp.json()
    assert payload["schema"] == paired_series.SCHEMA_READINESS_AUDIT
    assert payload["commander"] == [COMMANDER]


def test_paired_js_csp_and_in_place_slot_refresh() -> None:
    paired_js = (STATIC_DIR / "paired.js").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert '<script src="paired.js"></script>' in index_html
    assert ".innerHTML" not in paired_js
    assert ".outerHTML" not in paired_js
    assert "eval(" not in paired_js
    assert "style:" not in paired_js
    assert "style =" not in paired_js
    assert "paired-monitor-slot" in paired_js
    assert "paired-history-slot" in paired_js
    assert "refreshPairedSlots(" in app_js


def test_paired_js_games_per_jvm_input_default_follows_the_launch_default() -> None:
    """#1587: the page's field and its fallback show the same default as the server."""
    import re

    from commander_lab.studio.launch import DEFAULT_GAMES_PER_JVM, MAX_GAMES_PER_JVM

    paired_js = (STATIC_DIR / "paired.js").read_text(encoding="utf-8")
    field = re.search(r'const gamesPerJvmInput = h\("input", \{([^}]*)\}', paired_js)
    assert field is not None
    assert f'value: "{DEFAULT_GAMES_PER_JVM}"' in field.group(1)
    assert f'max: "{MAX_GAMES_PER_JVM}"' in field.group(1)
    assert f"parseInt(gamesPerJvmInput.value, 10) || {DEFAULT_GAMES_PER_JVM})" in paired_js
    assert f"Math.min({MAX_GAMES_PER_JVM}," in paired_js


def _paired_js(calls: str) -> object:
    """Run paired.js under node with a German number stub and return ``calls`` as JSON."""
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed: paired.js rendering NOT RUN, not a pass")
    script = (
        "const StudioUI = {num: (v, d = 0) => Number(v).toLocaleString('de-DE', "
        "{minimumFractionDigits: d, maximumFractionDigits: d})};\n"
        + (STATIC_DIR / "paired.js").read_text(encoding="utf-8")
        + f"\n(async () => {{ const out = {calls}; "
        "process.stdout.write(JSON.stringify(out)); })();\n"
    )
    # on stdin: the script is longer than one command line argument may be
    out = subprocess.run(
        [node, "-"], input=script, capture_output=True, text=True, timeout=30, check=True
    )
    return json.loads(out.stdout)


def test_paired_js_renders_the_backend_plan_and_honest_sentences() -> None:
    """The dialog shows the backend's plan numbers; the sentences depend on the question."""
    plan = json.dumps(paired_series.planned_detectable_difference_pp(40, 4))
    single = json.dumps(paired_series.planned_detectable_difference_pp(4, 4))
    out = _paired_js(
        "{"
        f"zero: planPairedLines({plan}, 0), above: planPairedLines({plan}, 2.5),"
        "nd0: notDecidedText({pairs_completed: 40, detectable_difference_pp: 31.25,"
        " question: {threshold_pp: 0}}),"
        "nd5: notDecidedText({pairs_completed: 40, detectable_difference_pp: null,"
        " question: {threshold_pp: 5}}),"
        "same: pairedAlignmentText({swapped_slots: 1, appended: 0, dropped: 0}),"
        "uneven: pairedAlignmentText({swapped_slots: 1, appended: 2, dropped: 0}),"
        "legacy: pairedAlignmentText(null),"
        "short: [pairedAlignmentShort(null), pairedAlignmentShort({appended: 0, dropped: 1}),"
        " pairedAlignmentShort({appended: 0, dropped: 0})],"
        "est: estimatePairedText(40, 4), est8: estimatePairedText(40, 8),"
        f"single: planPairedLines({single}, 0)}}"
    )
    assert isinstance(out, dict)
    zero, above = out["zero"], out["above"]
    assert "ab etwa 31,3 bis 41,5 Prozentpunkten (95 %, Power 80 %)" in zero[0]
    assert "das heißt nie, dass eine Karte egal ist" in zero[0]
    assert "etwa 1.254 bis 2.195 Paare" in zero[1]
    assert "rund 800 Partien für ±3 pp" in zero[1]
    assert "0,63 als vorsichtiger Planungswert (exakt 0,612" in zero[2]
    assert "gepaart: Korrelation ungemessen" in zero[2]
    assert "Student-t mit 9 Freiheitsgraden" in zero[2]
    assert "Design-Effekt 1,75" in zero[2]
    # a question with a threshold never reads as "no difference"
    assert "Schwelle von 2,5 pp" in above[0] and "kein Unterschied" not in above[0]
    assert out["nd0"] == (
        "Kein Unterschied nachweisbar bei n = 40 Paaren; nachweisbar wären mindestens 31,3 pp "
        "(95 %, Power 80 %, aus der gemessenen Paar-Streuung). Das heißt nicht, dass die Karte "
        "egal ist."
    )
    assert "nicht entschieden bei n = 40" in out["nd5"] and "unbekannt" in out["nd5"]
    assert "Kein Unterschied" not in out["nd5"]
    assert out["same"] == "an Basis ausgerichtet: 1 getauscht, 0 angehängt, 0 entfallen"
    assert out["uneven"].endswith("nicht deckungsgleich (Kartenzahl verschieden)")
    assert out["legacy"] == "nicht ausgerichtet (ältere Serie)"
    assert out["short"] == ["nicht ausgerichtet (älter)", "nicht deckungsgleich", "ausgerichtet"]
    # the duration is a floor at the measured whole-series rate, never a maximum
    assert out["est"].startswith("Dauer: mindestens ~8,9 min für bis zu 80 Partien")
    assert "Für gepaarte Serien ist der Durchsatz ungemessen" in out["est"]
    assert "max." not in out["est"] and "keine sichere Untergrenze" not in out["est"]
    assert "keine sichere Untergrenze" in out["est8"]
    # one seed: no detectable difference can be planned (unknown, as in the evaluation)
    assert "unbekannt (nur ein Seed" in out["single"][0]
    paired_js = (STATIC_DIR / "paired.js").read_text(encoding="utf-8")
    assert "/api/simulations/paired-plan?" in paired_js
    assert 'res.stop_reason === "BUDGET_EXHAUSTED"' in paired_js
    # the history table carries the slot column for every stored series
    assert 'h("th", {}, pairedCopy("Slots", "Plätze"))' in paired_js
    assert "pairedAlignmentShort(item.slot_alignment)" in paired_js
    assert "loadPairedTablePlan(deps.api," in paired_js


def test_series_progress_text_counts_played_games_and_says_unknown_when_absent() -> None:
    out = _paired_js(
        "{"
        "batch: seriesPlayedText(7, 10, 4, false, true),"
        "paired: seriesPlayedText(12, 80, null, true, true),"
        "zero: seriesPlayedText(0, 10, 0, false),"
        "absent: seriesPlayedText(undefined, 10, 4, false),"
        "nul: seriesPlayedText(null, 80, null, true),"
        "unplanned: seriesPlayedText(3, null, null, false), "
        "running: seriesPlayedText(7, 10, 4, false, true),"
        "done: seriesPlayedText(10, 10, 10, false, false)}"
    )
    assert isinstance(out, dict)
    assert out["batch"] == (
        "Gespielt: 7 von 10 Partien · abgeschlossen: 4. Der Zwischenstand der abgeschlossenen "
        "Partien steht darunter."
    )
    assert out["paired"].startswith("Gespielt: 12 von höchstens 80 Partien.")  # type: ignore[union-attr]
    # since #1828 Paket 3 a running paired series announces its descriptive interim below without deciding early
    assert out["paired"].endswith(  # type: ignore[union-attr]
        "Der vorläufige Zwischenstand der abgeschlossenen Paare steht darunter (kein Entscheid)."
    )
    assert "Das Ergebnis folgt" not in out["paired"]  # type: ignore[operator]
    # the notes belong to a running series only
    assert out["running"] == out["batch"]
    assert out["done"] == "Gespielt: 10 von 10 Partien · abgeschlossen: 10."
    assert out["zero"].startswith("Gespielt: 0 von 10 Partien")  # type: ignore[union-attr]
    # an older record has no count: unknown, never 0
    for key in ("absent", "nul"):
        assert out[key] == "Gespielt: unbekannt (ältere Serie ohne Zählung je Partie)."
    assert out["unplanned"].startswith("Gespielt: 3 von unbekannt vielen Partien")  # type: ignore[union-attr]
    paired_js = (STATIC_DIR / "paired.js").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert (
        "seriesPlayedText(job.games_played, job.games_planned_max, null, true, isRunning)"
        in paired_js
    )
    assert (
        "seriesPlayedText(b.games_played, b.games_planned, b.games_completed, false, isRunning)"
        in app_js
    )
    assert "games_played: 0" not in app_js  # the optimistic stub must not claim a count


def test_paired_plan_route_serves_the_python_plan(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "studio_data"))
    response = client.get(
        "/api/simulations/paired-plan", params={"budget_pairs": 40, "seats_per_seed": 4}
    )
    assert response.status_code == 200
    assert response.json() == paired_series.planned_detectable_difference_pp(40, 4)
    for params in (
        {"budget_pairs": 1},
        {"budget_pairs": 1001},
        {"budget_pairs": "abc"},
        {"budget_pairs": 40, "seats_per_seed": 0},
        {"budget_pairs": 40, "seats_per_seed": 9},  # 2..8 seats since #1672
    ):
        bad = client.get("/api/simulations/paired-plan", params=params)
        assert bad.status_code == 422, params
    edge = client.get("/api/simulations/paired-plan", params={"budget_pairs": 1000}).json()
    assert edge["budget_pairs"] == 1000
    one_seed = client.get(
        "/api/simulations/paired-plan", params={"budget_pairs": 4, "seats_per_seed": 4}
    ).json()
    assert one_seed["detectable_pp_low"] is None and one_seed["detectable_pp_high"] is None


def test_aligned_variant_file_keeps_other_zones_and_refuses_a_wrong_reload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.engine.rules.project import load_rules_deck_snapshot
    from commander_lab.models import RulesDeckInput

    fillers = tuple(f"Filler {index:02d}" for index in range(96))

    def _deck(deck_id: str, main: tuple[str, ...]) -> RulesDeckInput:
        return RulesDeckInput(
            deck_id=deck_id,
            name=deck_id,
            commander_names=(COMMANDER,),
            mainboard=(*main, *fillers),
        )

    snap: dict[str, object] = {
        "deck_id": "v",
        "name": "v",
        "commander": {"commanders": [COMMANDER]},
        "cards": [
            {"oracle_name": "Aardvark", "quantity": 1, "zone": "main"},
            {"oracle_name": COMMANDER, "quantity": 1, "zone": "commander"},
            {"oracle_name": "Forest", "quantity": 2, "zone": "main"},
            {"oracle_name": "Spare", "quantity": 1, "zone": "sideboard"},
        ],
    }
    path = tmp_path / "variant.json"
    base = _deck("b", ("Forest", "Zephyr", "Forest"))
    variant = _deck("v", ("Aardvark", "Forest", "Forest"))
    aligned, alignment = paired_series.align_variant_file(base, variant, snap, path)
    assert aligned.mainboard == ("Forest", "Aardvark", "Forest", *fillers)
    assert alignment.swapped_slots == 1
    written = json.loads(path.read_text(encoding="utf-8"))
    zones = {(c["oracle_name"], c["zone"]) for c in written["cards"]}
    assert (COMMANDER, "commander") in zones and ("Spare", "sideboard") in zones
    assert load_rules_deck_snapshot(path).sideboard == ("Spare",)

    # a file that does not reload in the aligned order is refused, never played
    def _wrong(_path: object) -> RulesDeckInput:
        return _deck("v", ("Aardvark", "Forest", "Forest"))

    monkeypatch.setattr(paired_series, "load_rules_deck_snapshot", _wrong)
    with pytest.raises(ValueError, match="aligned order"):
        paired_series.align_variant_file(base, variant, snap, path)


# ---- Serien im Deck-Verlauf (#1404): studio/deck_series.py, GET /api/decks/{id}/series ----


def _stored_series(
    series_id: str,
    base: str,
    variant: str,
    *,
    status: str = "completed",
    budget: int = 40,
    played: int = 40,
    stop_reason: str = "BUDGET_EXHAUSTED",
    with_result: bool = True,
    created_at: str = "2026-11-10T10:00:00Z",
) -> dict[str, object]:
    """A job file in the shape ``PairedSeriesJob.to_dict`` writes."""
    result: dict[str, object] | None = None
    if with_result:
        result = {
            "status": "NOT_DECIDED",
            "stop_reason": stop_reason,
            "pairs_completed": played,
            "pairs_censored": 0,
            "pairs_played": played,
            "difference_pp": 2.5,
            "difference_ci95_pp": [-4.0, 9.0],
            "decision_level_pct": 95.0,
            "decision_ci_pp": [-5.5, 10.5],
            "seeds": [1000, 1001, 1002],
            "tested_seats": [0, 1, 2, 3],
            "pilots": ["pilot-1"],
            "bridge_jar_sha256s": ["a" * 64],
            "bridge_qualification_states": ["BRIDGE_ALIGNED"],
            "covered_by_sealed_epoch": True,
        }
    return {
        "schema": paired_series.SCHEMA_PAIRED_JOB,
        "series_id": series_id,
        "status": status,
        "base_ref": base,
        "variant_ref": variant,
        "pod": "precon",
        "budget_pairs": budget,
        "pairs_attempted": played,
        "tested_seats": [0, 1, 2, 3],
        "created_at": created_at,
        "error": None,
        "result": result,
    }


def _write_series(games: Path, payload: dict[str, object]) -> None:
    games.mkdir(parents=True, exist_ok=True)
    (games / f"{payload['series_id']}.paired.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )


def test_deck_series_filter_status_and_skips(tmp_path: Path) -> None:
    from commander_lab.studio import deck_series

    games = tmp_path / "games"
    wanted = ["rev@mine-1", "rev@mine-2"]
    _write_series(games, _stored_series("paired-1-1-aaaaaaaa", "rev@mine-1", "rev@other"))
    _write_series(
        games,
        _stored_series(
            "paired-2-1-bbbbbbbb",
            "repo:x",
            "rev@mine-2",
            played=12,
            stop_reason="DECIDED_ABOVE",
            created_at="2026-11-11T10:00:00Z",
        ),
    )
    _write_series(
        games,
        _stored_series(
            "paired-3-1-cccccccc",
            "rev@mine-1",
            "rev@other",
            status="cancelled",
            played=7,
            with_result=False,
            created_at="2026-11-12T10:00:00Z",
        ),
    )
    _write_series(
        games,
        _stored_series(
            "paired-4-1-dddddddd",
            "rev@mine-1",
            "rev@other",
            status="running",
            played=3,
            with_result=False,
            created_at="2026-11-13T10:00:00Z",
        ),
    )
    _write_series(games, _stored_series("paired-5-1-eeeeeeee", "rev@x", "rev@y"))
    (games / "paired-6-1-ffffffff.paired.json").write_text("{not json", encoding="utf-8")
    foreign = _stored_series("paired-7-1-99999999", "rev@mine-1", "rev@other")
    foreign["schema"] = "something-else"
    _write_series(games, foreign)
    mismatch = _stored_series("paired-8-1-88888888", "rev@mine-1", "rev@other")
    (games / "paired-9-1-77777777.paired.json").write_text(json.dumps(mismatch), encoding="utf-8")

    out = deck_series.deck_series(tmp_path, wanted)
    series = out["series"]
    assert isinstance(series, list)
    assert [item["series_id"] for item in series] == [
        "paired-4-1-dddddddd",
        "paired-3-1-cccccccc",
        "paired-2-1-bbbbbbbb",
        "paired-1-1-aaaaaaaa",
    ]
    assert out["skipped"] == 3
    status = {item["series_id"]: item for item in series}
    assert status["paired-1-1-aaaaaaaa"]["status"] == "completed"
    assert status["paired-2-1-bbbbbbbb"]["status"] == "stopped_early"
    assert status["paired-3-1-cccccccc"]["status"] == "cancelled"
    assert status["paired-4-1-dddddddd"]["status"] == "incomplete"
    done = status["paired-1-1-aaaaaaaa"]
    assert done["counts_as_result"] is True
    assert (done["pairs_completed"], done["pairs_planned"]) == (40, 40)
    assert done["difference_pp"] == 2.5
    assert done["difference_ci95_pp"] == [-4.0, 9.0]
    assert (done["seeds"], done["tested_seats"]) == ([1000, 1001, 1002], [0, 1, 2, 3])
    for sid in ("paired-3-1-cccccccc", "paired-4-1-dddddddd"):
        item = status[sid]
        assert item["counts_as_result"] is False
        assert item["difference_pp"] is None
        assert item["difference_ci95_pp"] is None
        assert item["pairs_completed"] is None
    by_rev = out["by_revision"]
    assert isinstance(by_rev, dict)
    assert {entry["role"] for entry in by_rev["rev@mine-2"]} == {"variant"}
    assert {entry["role"] for entry in by_rev["rev@mine-1"]} == {"base"}
    assert by_rev["rev@mine-2"][0]["counterpart_ref"] == "repo:x"
    # series written before the alignment carry no slot_alignment: marked, never pooled
    assert done["slot_alignment"] is None
    assert done["slot_alignment_state"] == "not_aligned_legacy"
    aligned = _stored_series("paired-10-1-12121212", "rev@mine-2", "rev@other")
    aligned["slot_alignment"] = {"swapped_slots": 1, "appended": 0, "dropped": 0}
    uneven = _stored_series("paired-11-1-34343434", "rev@mine-2", "rev@other")
    uneven["slot_alignment"] = {"swapped_slots": 0, "appended": 1, "dropped": 0}
    _write_series(games, aligned)
    _write_series(games, uneven)
    again = {
        item["series_id"]: item for item in deck_series.deck_series(tmp_path, wanted)["series"]
    }
    assert again["paired-10-1-12121212"]["slot_alignment_state"] == "aligned"
    assert again["paired-11-1-34343434"]["slot_alignment_state"] == "not_congruent"


def test_deck_series_empty_and_missing_folder(tmp_path: Path) -> None:
    from commander_lab.studio import deck_series

    out = deck_series.deck_series(tmp_path / "nowhere", ["rev@a"])
    assert out["series"] == []
    assert out["by_revision"] == {}
    assert out["skipped"] == 0
    assert out["data_class"] == "SIMULATED_RESULT"


def test_deck_series_route_filters_revisions_404_and_403(tmp_path: Path) -> None:
    store, folder = _make_store(tmp_path)
    try:
        cards = [
            RevisionCard("cid-chulane", 1, "commander"),
            RevisionCard("cid-forest", 99, "main"),
        ]
        rev_a = create_revision(store, deck_id="chulane-s", name="Chulane S", cards=cards)
        rev_b = create_revision(
            store,
            deck_id="chulane-s",
            name="Chulane S",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-forest", 98, "main"),
            ],
            parent_revision_id=rev_a,
        )
        assert rev_a != rev_b
        other = create_revision(store, deck_id="other-deck", name="Other", cards=cards)
    finally:
        store.close()
    _write_series(folder / "games", _stored_series("paired-1-1-aaaaaaaa", rev_a, rev_b))
    _write_series(folder / "games", _stored_series("paired-2-1-bbbbbbbb", other, "repo:z"))
    client = TestClient(create_app(folder))

    got = client.get("/api/decks/chulane-s/series")
    assert got.status_code == 200
    body = got.json()
    assert [item["series_id"] for item in body["series"]] == ["paired-1-1-aaaaaaaa"]
    assert {entry["role"] for entry in body["by_revision"][rev_a]} == {"base"}
    assert {entry["role"] for entry in body["by_revision"][rev_b]} == {"variant"}
    none_yet = client.get("/api/decks/other-deck/series").json()
    assert [item["series_id"] for item in none_yet["series"]] == ["paired-2-1-bbbbbbbb"]
    assert client.get("/api/decks/unknown-deck/series").status_code == 404
    foreign = client.get("/api/decks/chulane-s/series", headers={"host": "evil.example"})
    assert foreign.status_code == 403


def test_deck_series_js_csp_and_history_hook() -> None:
    js = (STATIC_DIR / "deckseries.js").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert '<script src="deckseries.js"></script>' in index_html
    assert "renderDeckSeries(" in app_js
    for forbidden in (".innerHTML", ".outerHTML", "eval(", "style:", "style =", "toLocaleString"):
        assert forbidden not in js
    assert "keine gespeicherte Serie" in js
    assert "DECK_SERIES_ALIGNMENT_TEXT[item.slot_alignment_state]" in js
    assert "nicht ausgerichtet (ältere Serie" in js


def test_deck_series_survives_hostile_files_and_malformed_results(tmp_path: Path) -> None:
    from commander_lab.studio import deck_series

    games = tmp_path / "games"
    _write_series(games, _stored_series("paired-1-1-aaaaaaaa", "rev@m", "rev@o"))
    (games / "paired-2-1-bbbbbbbb.paired.json").write_text("[" * 100000, encoding="utf-8")
    (games / "paired-3-1-cccccccc.paired.json").write_text(
        " " * (deck_series.MAX_FILE_BYTES + 1), encoding="utf-8"
    )
    (games / "paired-7-1-11111111.paired.json").mkdir()  # not a regular file
    special = 1
    if hasattr(os, "mkfifo"):  # a FIFO without a writer must be skipped, not opened
        os.mkfifo(games / "paired-8-1-22222222.paired.json")
        special += 1
    for sid, result in (
        ("paired-4-1-dddddddd", "not-a-dict"),
        ("paired-5-1-eeeeeeee", {"pairs_completed": "40", "pairs_played": "x", "seeds": "s"}),
        ("paired-6-1-ffffffff", {"pairs_completed": 0, "stop_reason": "NO_PAIRS"}),
    ):
        payload = _stored_series(sid, "rev@m", "rev@o")
        payload["result"] = result
        _write_series(games, payload)

    out = deck_series.deck_series(tmp_path, ["rev@m"])
    series = out["series"]
    assert isinstance(series, list)
    assert len(series) == 4
    assert out["skipped"] == 2 + special
    status = {item["series_id"]: item["status"] for item in series}
    assert status["paired-1-1-aaaaaaaa"] == "completed"
    for sid in ("paired-4-1-dddddddd", "paired-5-1-eeeeeeee", "paired-6-1-ffffffff"):
        assert status[sid] == "incomplete"


def test_deck_series_limits_are_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from commander_lab.studio import deck_series

    games = tmp_path / "games"
    for number in range(1, 6):
        _write_series(
            games,
            _stored_series(
                f"paired-{number}-1-aaaaaaa{number}",
                "rev@m",
                "rev@o",
                created_at=f"2026-11-0{number}T10:00:00Z",
            ),
        )
    monkeypatch.setattr(deck_series, "SCAN_LIMIT", 4)
    out = deck_series.deck_series(tmp_path, ["rev@m"])
    assert out["scan_truncated"] == 1
    assert out["scan_limit"] == 4
    # n/N of the cut, never silent (#1658 B2b): 4 of 5 files read
    assert (out["scan_files_read"], out["scan_files_total"]) == (4, 5)
    assert (out["legacy_series_shown"], out["legacy_series_found"]) == (4, 4)
    assert out["legacy_series_found_lower_bound"] is True  # one file unread: N unknown
    assert len(cast(list[object], out["series"])) == 4
    monkeypatch.setattr(deck_series, "SCAN_LIMIT", 10)
    monkeypatch.setattr(deck_series, "SERIES_LIMIT", 2)
    capped = deck_series.deck_series(tmp_path, ["rev@m"])
    assert capped["truncated"] is True
    assert capped["scan_truncated"] == 0
    assert (capped["legacy_series_shown"], capped["legacy_series_found"]) == (2, 5)
    assert (capped["scan_files_read"], capped["scan_files_total"]) == (5, 5)
    assert capped["legacy_series_found_lower_bound"] is False
    assert len(cast(list[object], capped["series"])) == 2


def test_deck_series_uncounted_seats_are_planned_only() -> None:
    from commander_lab.studio import deck_series

    raw = _stored_series("paired-1-1-aaaaaaaa", "rev@m", "rev@o", status="cancelled")
    raw["result"] = {"tested_seats": [9], "seeds": [1]}
    entry = deck_series._entry(raw, deck_series.series_status(raw))
    assert entry["counts_as_result"] is False
    assert entry["seats_planned"] is True
    assert entry["tested_seats"] == [0, 1, 2, 3]


def test_estimate_series_duration_scales_with_workers_and_api_validates_parallel_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    est_4 = paired_series.estimate_series_duration(40, workers=4, games_per_jvm=6)
    assert est_4["workers"] == 4
    assert est_4["games_per_jvm"] == 6
    # #1513's 540/h per worker stays visible, but only as an unmeasured assumption; the
    # duration is the floor at the measured whole-series rate (#1251)
    assert est_4["assumed_games_per_hour_unmeasured"] == 540 * 4
    assert est_4["estimated_seconds"] == round(80 * 3600.0 / 541.2)
    many = paired_series.estimate_series_duration(40, workers=8)
    assert many["minimum_is_lower_bound"] is False
    assert "keine sichere Untergrenze" in str(many["basis"])

    store, folder = _make_store(tmp_path)
    try:
        rev_a = create_revision(
            store,
            deck_id="chulane-par",
            name="Chulane Par",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        rev_b = create_revision(
            store,
            deck_id="chulane-par",
            name="Chulane Par",
            branch="var",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )

        def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "chulane-par--base" if arm == "base" else "chulane-par--variant"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=did,
                    won=(arm == "variant"),
                ),
                "failure_class": None,
            }

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            budget_pairs=40,
            look_every_pairs=8,
            workers=4,
            games_per_jvm=6,
            play_override=_play,
        )
        assert job.workers == 4
        assert job.games_per_jvm == 6
        assert job.to_dict()["execution"] == {
            "workers": 4,
            "games_per_jvm": 6,
            "serial_gc": False,
            "appcds": False,
            "record_pilot_audit": False,
            "reuse_baseline": False,
        }
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "completed"
        assert finished["result"]["status"] == "DECIDED"  # type: ignore[index]
        # progress per game: every game of the played windows was counted, never more than planned
        assert finished["games_planned_max"] == 80
        assert 2 * int(finished["pairs_attempted"]) <= finished["games_played"] <= 80  # type: ignore[arg-type,operator]

        app = create_app(folder)
        client = TestClient(app)
        bad_workers = client.post(
            "/api/simulations/paired",
            json={
                "base_revision_id": rev_a,
                "variant_revision_id": rev_b,
                "workers": 17,
            },
            headers={"x-studio": "1"},
        )
        assert bad_workers.status_code == 422
        bad_batch = client.post(
            "/api/simulations/paired",
            json={
                "base_revision_id": rev_a,
                "variant_revision_id": rev_b,
                "games_per_jvm": 25,
            },
            headers={"x-studio": "1"},
        )
        assert bad_batch.status_code == 422

        monkeypatch.setattr(
            paired_series.paired_series_manager, "start_series", lambda *_a, **_k: job
        )
        ok_resp = client.post(
            "/api/simulations/paired",
            json={
                "base_revision_id": rev_a,
                "variant_revision_id": rev_b,
                "workers": 3,
                "games_per_jvm": 5,
            },
            headers={"x-studio": "1"},
        )
        assert ok_resp.status_code == 200
    finally:
        store.close()


def test_orphaned_running_series_is_reported_as_interrupted_and_resumed_identically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, folder = _make_store(tmp_path)
    try:
        rev_a = create_revision(
            store,
            deck_id="chulane",
            name="Chulane",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        rev_b = create_revision(
            store,
            deck_id="chulane",
            name="Chulane",
            branch="var",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)

        def _make_deterministic_player(
            called: list[tuple[str, int, int]],
        ) -> paired_comparison.PairPlayer:
            def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
                called.append((arm, seed, seat))
                if arm == "variant" and seed == 500 and seat == 1:
                    return {"exposure": None, "failure_class": "BRIDGE_TIMEOUT"}
                deck_id = "chulane--base" if arm == "base" else "chulane--variant"
                winner = [seat] if (arm == "variant" or seed % 2 == 0) else [(seat + 1) % 4]
                return {
                    "exposure": {
                        "game_id": f"g-{arm}-{seed}-{seat}",
                        "seed": seed,
                        "engine_commit": "5bd29ab6f318",
                        "pilot": "GenericCommanderPilot 1.0.0",
                        "decision_policy": "xmage-full-game-policy-1.0.0",
                        "winner_seats": winner,
                        # the real planned pod (#2226): precon preset in rotation
                        "seats": [
                            {
                                "seat": s,
                                "deck_id": [deck_id, *paired_series.POD_PRESETS["precon"]][
                                    (s - seat) % 4
                                ],
                                "win_credit": 1.0 if s in winner else 0.0,
                                "first_hand": [],
                                "seen_by_turn_3": [],
                            }
                            for s in range(4)
                        ],
                    },
                    "failure_class": None,
                }

            return _play

        # 1. Uninterrupted baseline run
        uninterrupted_calls: list[tuple[str, int, int]] = []
        mgr_full = paired_series.PairedSeriesManager()
        full_job = mgr_full.start_series(
            store,
            folder / "full",
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            base_seed=500,
            workers=1,
            games_per_jvm=1,
            play_override=_make_deterministic_player(uninterrupted_calls),
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and full_job.status in {"pending", "running"}:
            time.sleep(0.02)
        assert full_job.status == "completed"
        assert full_job.result is not None

        # 2. Simulate an interrupted series on disk (first 3 pairs in progress.jsonl, status="running")
        mgr_init = paired_series.PairedSeriesManager()
        res_dir = folder / "resumed"

        class _CrashAfterThreePairs(RuntimeError):
            pass

        crash_calls: list[tuple[str, int, int]] = []
        base_player = _make_deterministic_player(crash_calls)

        def _crashing_player(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            if len(crash_calls) >= 6:
                raise _CrashAfterThreePairs("simulated power loss")
            return base_player(arm, seed, seat)

        crashed_job = mgr_init.start_series(
            store,
            res_dir,
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            base_seed=500,
            workers=1,
            games_per_jvm=1,
            play_override=_crashing_player,
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and crashed_job.status in {"pending", "running"}:
            time.sleep(0.02)
        assert crashed_job.status == "failed"

        # Overwrite on-disk status to "running" to simulate a hard process kill without finally block
        disk_path = crashed_job.series_file()
        disk_payload = json.loads(disk_path.read_text(encoding="utf-8"))
        disk_payload["status"] = "running"
        disk_payload["ended_at"] = None
        disk_payload["error"] = None
        disk_payload["pairs_attempted"] = 3
        disk_path.write_text(json.dumps(disk_payload), encoding="utf-8")

        # 3. Fresh manager (no in-memory jobs) must report "interrupted" with 3/8 pairs
        mgr_fresh = paired_series.PairedSeriesManager()
        seen_one = mgr_fresh.get_series(res_dir, crashed_job.series_id)
        assert seen_one is not None
        assert seen_one["status"] == "interrupted"
        assert seen_one["pairs_attempted"] == 3
        assert seen_one["budget_pairs"] == 8
        assert seen_one["resumable"] is True
        listed = mgr_fresh.list_series(res_dir)
        assert any(
            row["series_id"] == crashed_job.series_id and row["status"] == "interrupted"
            for row in listed
        )

        # 4. Resume and verify only missing pairs play & final result matches uninterrupted run
        resumed_calls: list[tuple[str, int, int]] = []
        resumed_job = mgr_fresh.resume_series(
            res_dir,
            crashed_job.series_id,
            workers=1,
            games_per_jvm=1,
            play_override=_make_deterministic_player(resumed_calls),
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and resumed_job.status in {"pending", "running"}:
            time.sleep(0.02)
        assert resumed_job.status == "completed", resumed_job.error
        assert resumed_job.result is not None

        # Already-played 3 pairs (6 games) were NOT re-played
        assert len(resumed_calls) == len(uninterrupted_calls) - 6
        assert set(resumed_calls).isdisjoint(set(crash_calls))

        # Outcomes & O'Brien-Fleming looks are identical; censored failure class preserved
        for key in (
            "status",
            "answer",
            "stop_reason",
            "pairs_played",
            "pairs_completed",
            "pairs_censored",
            "difference_pp",
            "sign_test_p_value",
            "failure_classes",
        ):
            assert resumed_job.result[key] == full_job.result[key], key
        assert resumed_job.result["failure_classes"]["variant"].get("BRIDGE_TIMEOUT") == 1
        assert resumed_job.result["looks_planned"] == full_job.result["looks_planned"]
        assert resumed_job.result["looks_used"] == full_job.result["looks_used"]
        assert resumed_job.result["pairs"] == full_job.result["pairs"]
    finally:
        store.close()


def test_paired_resume_route_returns_updated_job_and_rejects_completed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, folder = _make_store(tmp_path)
    try:
        app = create_app(folder)
        client = TestClient(app)
        headers = {"x-studio": "1"}

        assert (
            client.post(
                "/api/simulations/paired/paired-missing-1/resume", headers=headers
            ).status_code
            == 404
        )

        # Write a completed series on disk -> 409 Conflict
        games_dir = folder / "games"
        games_dir.mkdir(parents=True, exist_ok=True)
        (games_dir / "paired-done-1.paired.json").write_text(
            json.dumps({"series_id": "paired-done-1", "status": "completed"}),
            encoding="utf-8",
        )
        assert (
            client.post("/api/simulations/paired/paired-done-1/resume", headers=headers).status_code
            == 409
        )

        # Mock resume_series on an interrupted series -> 200
        class _FakeJob:
            def to_dict(self) -> dict[str, object]:
                return {"series_id": "paired-int-1", "status": "running", "pairs_attempted": 3}

        monkeypatch.setattr(
            paired_series.paired_series_manager,
            "resume_series",
            lambda *_a, **_k: _FakeJob(),
        )
        ok = client.post("/api/simulations/paired/paired-int-1/resume", headers=headers)
        assert ok.status_code == 200
        assert ok.json()["series_id"] == "paired-int-1"
        assert ok.json()["status"] == "running"
    finally:
        store.close()


def test_paired_resume_persists_custom_opponents_and_rejects_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, folder = _make_store(tmp_path)
    try:
        rev_a = create_revision(
            store,
            deck_id="chulane",
            name="Chulane",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        rev_b = create_revision(
            store,
            deck_id="chulane",
            name="Chulane",
            branch="var",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 98, "main"),
            ],
        )
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)

        custom_opponents = list(paired_series.POD_PRESETS["mixed"][:2])
        calls: list[tuple[str, int, int]] = []

        def _player(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            calls.append((arm, seed, seat))
            if len(calls) >= 2:
                raise RuntimeError("stop mid-pair")
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id="chulane--base",
                    won=False,
                    opponents=custom_opponents,
                ),
                "failure_class": None,
            }

        mgr = paired_series.PairedSeriesManager()
        res_dir = folder / "opp_resume"
        job = mgr.start_series(
            store,
            res_dir,
            base_revision_id=rev_a,
            variant_revision_id=rev_b,
            pod="precon",
            opponent_ids=custom_opponents,
            budget_pairs=3,
            look_every_pairs=3,
            base_seed=700,
            workers=1,
            games_per_jvm=1,
            play_override=_player,
        )
        _wait_job(mgr, res_dir, job.series_id)
        assert job.status == "failed"

        disk_payload = json.loads(job.series_file().read_text(encoding="utf-8"))
        assert disk_payload["opponent_ids"] == custom_opponents
        assert len(disk_payload["opponent_deck_ids"]) == 2
        assert disk_payload["seed_plan"]["player_count"] == 3

        # Append a truncated line without trailing newline to progress.jsonl to verify crash guard
        prog_path = job.progress_file()
        with prog_path.open("ab") as handle:
            handle.write(b'{"arm":"variant","seed":700,"seat":0,"played":')

        # 1. Tampering opponent_ids to drop custom table must be rejected on resume
        tampered = dict(disk_payload)
        tampered["opponent_ids"] = None
        job.series_file().write_text(json.dumps(tampered), encoding="utf-8")
        mgr2 = paired_series.PairedSeriesManager()
        with pytest.raises(ValueError, match=r"weichen ab|Sitzanzahl"):
            mgr2.resume_series(
                res_dir,
                job.series_id,
                workers=1,
                games_per_jvm=1,
                play_override=lambda a, s, t: _player(a, s, t),
            )

        # 1b. Legacy series without opponent_deck_ids must NOT silently fall back to preset pod
        legacy = dict(disk_payload)
        legacy["opponent_ids"] = None
        legacy.pop("opponent_deck_ids", None)
        job.series_file().write_text(json.dumps(legacy), encoding="utf-8")
        legacy_view = mgr2.get_series(res_dir, job.series_id)
        assert legacy_view is not None and legacy_view["resumable"] is False
        with pytest.raises(ValueError, match="opponent_deck_ids fehlt"):
            mgr2.resume_series(
                res_dir,
                job.series_id,
                workers=1,
                games_per_jvm=1,
                play_override=lambda a, s, t: _player(a, s, t),
            )

        # 2. Restoring valid payload resumes mid-pair (base 700/0 skipped, variant 700/0 played)
        job.series_file().write_text(json.dumps(disk_payload), encoding="utf-8")
        resumed_calls: list[tuple[str, int, int]] = []

        def _resume_ok(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            resumed_calls.append((arm, seed, seat))
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=f"chulane--{arm}",
                    won=(arm == "variant"),
                    opponents=custom_opponents,
                ),
                "failure_class": None,
            }

        resumed = mgr2.resume_series(
            res_dir,
            job.series_id,
            workers=1,
            games_per_jvm=1,
            play_override=_resume_ok,
        )
        _wait_job(mgr2, res_dir, resumed.series_id)
        assert resumed.status == "completed", resumed.error
        assert ("base", 700, 0) not in resumed_calls
        assert ("variant", 700, 0) in resumed_calls
        assert len(resumed_calls) == 5  # 3 pairs * 2 arms - 1 already played base game
    finally:
        store.close()


def test_paired_resume_live_lockfile_and_engine_chunk_filtering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Live running.lock prevents interrupted misclassification and double resume
    games_dir = tmp_path / "games"
    sid = "paired-999999-1-locktest"
    deck_dir = games_dir / "paired_decks" / sid
    deck_dir.mkdir(parents=True, exist_ok=True)
    (deck_dir / "base-a.json").write_text("{}", encoding="utf-8")
    (deck_dir / "variant-b.json").write_text("{}", encoding="utf-8")
    (games_dir / f"{sid}.paired.json").write_text(
        json.dumps(
            {
                "series_id": sid,
                "status": "running",
                "pod": "precon",
                "opponent_deck_ids": ["opp-a", "opp-b", "opp-c"],
                "budget_pairs": 4,
                "look_every_pairs": 2,
                "tested_seats": [0, 1],
                "threshold_pp": 0.0,
                "significance_level": 0.05,
                "seed_plan": {"first_seed": 100, "seeds_planned": 2, "player_count": 4},
            }
        ),
        encoding="utf-8",
    )
    (deck_dir / "running.lock").write_text(
        json.dumps({"series_id": sid, "pid": os.getpid(), "heartbeat": time.time()}),
        encoding="utf-8",
    )
    mgr = paired_series.PairedSeriesManager()
    live = mgr.get_series(tmp_path, sid)
    assert live is not None
    assert live["status"] == "running"
    assert live["resumable"] is False
    with pytest.raises(RuntimeError, match=r"running\.lock|läuft bereits"):
        mgr.resume_series(
            tmp_path, sid, play_override=lambda *_a: {"exposure": None, "failure_class": None}
        )

    # Stale heartbeat with live PID (e.g., during a long engine chunk) must stay running
    (deck_dir / "running.lock").write_text(
        json.dumps({"series_id": sid, "pid": os.getpid(), "heartbeat": time.time() - 600.0}),
        encoding="utf-8",
    )
    stale = mgr.get_series(tmp_path, sid)
    assert stale is not None
    assert stale["status"] == "running"
    assert stale["resumable"] is False

    # Windows PID check must use WinDLL("kernel32", use_last_error=True) and never os.kill
    import ctypes
    import sys

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(
        os, "kill", lambda *_a: pytest.fail("os.kill must not be called on Windows")
    )
    win_state = {"alive": True, "last_err": 0}

    class _FakeFn:
        def __init__(self, fn: object) -> None:
            self._fn = fn
            self.argtypes: list[object] = []
            self.restype: object = None

        def __call__(self, *args: object) -> object:
            return self._fn(*args)  # type: ignore[operator]

    class _FakeK32:
        def __init__(self) -> None:
            self.OpenProcess = _FakeFn(self._open_process)
            self.GetExitCodeProcess = _FakeFn(self._get_exit_code)
            self.CloseHandle = _FakeFn(lambda _h: 1)

        def _open_process(self, _access: int, _inherit: int, pid: int) -> int:
            return 111 if pid == 4242 else 0

        def _get_exit_code(self, _handle: int, out: object) -> int:
            out._obj.value = 259 if win_state["alive"] else 0  # type: ignore[attr-defined]
            return 1

    fake_k32 = _FakeK32()
    monkeypatch.setattr(
        ctypes,
        "WinDLL",
        lambda name, use_last_error=False: (
            fake_k32
            if name == "kernel32" and use_last_error
            else pytest.fail(f"unexpected WinDLL({name!r}, use_last_error={use_last_error})")
        ),
        raising=False,
    )
    monkeypatch.setattr(ctypes, "get_last_error", lambda: win_state["last_err"], raising=False)
    (deck_dir / "running.lock").write_text(
        json.dumps({"series_id": sid, "pid": 4242, "heartbeat": time.time()}),
        encoding="utf-8",
    )
    win_live = mgr.get_series(tmp_path, sid)
    assert win_live is not None and win_live["status"] == "running"
    win_state["alive"] = False
    win_dead = mgr.get_series(tmp_path, sid)
    assert win_dead is not None and win_dead["status"] == "interrupted" and win_dead["resumable"]
    # Access denied (ERROR_ACCESS_DENIED = 5) on foreign PID counts as alive
    (deck_dir / "running.lock").write_text(
        json.dumps({"series_id": sid, "pid": 9999}), encoding="utf-8"
    )
    win_state["last_err"] = 5
    win_denied = mgr.get_series(tmp_path, sid)
    assert win_denied is not None and win_denied["status"] == "running"
    monkeypatch.undo()
    # Engine chunk filtering is a property of the chunked path; the pool is on by default (#1652).
    monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", "0")

    # Dead lockfile -> reported as interrupted & resumable
    (deck_dir / "running.lock").write_text(
        json.dumps({"series_id": sid, "pid": 99999999}), encoding="utf-8"
    )
    dead = mgr.get_series(tmp_path, sid)
    assert dead is not None
    assert dead["status"] == "interrupted"
    assert dead["resumable"] is True

    # Missing seed_plan -> not resumable
    (games_dir / f"{sid}.paired.json").write_text(
        json.dumps({"series_id": sid, "status": "failed", "pod": "precon"}), encoding="utf-8"
    )
    no_plan = mgr.get_series(tmp_path, sid)
    assert no_plan is not None
    assert no_plan["resumable"] is False

    # 2. Engine-path chunk filtering skips already-preloaded arm+seed+seat
    from commander_lab.models import RulesDeckInput

    base_deck = RulesDeckInput(
        deck_id="chulane--base",
        name="Base",
        commander_names=(COMMANDER,),
        mainboard=("Forest",) * 99,
    )
    var_deck = RulesDeckInput(
        deck_id="chulane--variant",
        name="Var",
        commander_names=(COMMANDER,),
        mainboard=("Island",) * 99,
    )
    opp_decks = [
        RulesDeckInput(
            deck_id=f"opp-{i}",
            name=f"Opp {i}",
            commander_names=(COMMANDER,),
            mainboard=("Plains",) * 99,
        )
        for i in range(3)
    ]
    paths_by_id = {
        d.deck_id: tmp_path / f"{d.deck_id}.json" for d in [base_deck, var_deck, *opp_decks]
    }
    recorded_calls: list[tuple[str, list[int]]] = []

    def _fake_play_recorded_games(
        _data_folder: Path,
        _deck_paths: list[Path],
        series_games: list[paired_comparison.SeriesGame],
        **_kwargs: object,
    ) -> list[dict[str, object]]:
        seeds = [g.seed for g in series_games]
        arm = "variant" if any("--variant" in str(p) for p in _deck_paths) else "base"
        recorded_calls.append((arm, seeds))
        return [
            {
                "game_id": g.game_id,
                "seed": g.seed,
                "winner_seats": [0],
                "seats": [],
            }
            for g in series_games
        ]

    from commander_lab.studio import play_batch as studio_play_batch

    monkeypatch.setattr(studio_play_batch, "play_recorded_games", _fake_play_recorded_games)
    monkeypatch.setattr(
        paired_comparison,
        "_summary_to_played_game",
        lambda summary: {
            "exposure": _mock_exposure(
                str(summary["game_id"]),
                seed=int(summary["seed"]),  # type: ignore[arg-type]
                seat=0,
                tested_deck_id="chulane--variant"
                if "-variant-" in str(summary["game_id"])
                else "chulane--base",
                won=False,
                opponents=[d.deck_id for d in opp_decks],
            ),
            "failure_class": None,
        },
    )

    preloaded: dict[tuple[str, int, int], paired_comparison.PlayedGame] = {
        ("base", 100, 0): {
            "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                # the planned game id of this series (#2226): a preloaded game
                # under a foreign id is not this plan unit and would replay
                "paired-chunk-test-base-s100-t0",
                seed=100,
                seat=0,
                tested_deck_id="chulane--base",
                won=False,
                opponents=[d.deck_id for d in opp_decks],
            ),
            "failure_class": None,
        }
    }
    player = paired_comparison.parallel_window_player(
        tmp_path,
        series_id="paired-chunk-test",
        base_deck=base_deck,
        variant_deck=var_deck,
        opponents=opp_decks,
        paths_by_deck_id=paths_by_id,
        seeds=[100],
        tested_seats=[0],
        budget_pairs=1,
        look_every_pairs=1,
        workers=1,
        games_per_jvm=1,
        preloaded=preloaded,
    )
    res_base = player("base", 100, 0)
    res_var = player("variant", 100, 0)
    assert res_base["exposure"] is not None
    assert res_var["exposure"] is not None
    assert recorded_calls == [("variant", [100])]


def test_a_paired_series_ends_its_worker_pool_and_records_what_the_pool_did(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The series owns the worker processes of its player: they end with it, after a result, a
    failure or a cancel, and the result says what the pool did (#1585)."""
    store, folder = _make_store(tmp_path)
    try:
        cards = [
            RevisionCard("cid-chulane", 1, "commander"),
            RevisionCard("cid-sol-ring", 1, "main"),
            RevisionCard("cid-forest", 98, "main"),
        ]
        rev_base = create_revision(
            store, deck_id="chulane-test", name="C", branch="main", cards=cards
        )
        rev_var = create_revision(
            store,
            deck_id="chulane-test",
            name="C",
            branch="variant",
            cards=[cards[0], RevisionCard("cid-signet", 1, "main"), cards[2]],
        )

        def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "chulane-test--base" if arm == "base" else "chulane-test--variant"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=did,
                    won=(arm == "variant"),
                ),
                "failure_class": None,
            }

        class _Pool:
            closed = 0

            def summary(self) -> dict[str, object]:
                return {"executor": "studio-game-pool-1", "games_finished": 0}

            def close(self) -> None:
                _Pool.closed += 1

        pool = _Pool()
        monkeypatch.setenv("COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD", "/opt/wrapper full-game")
        monkeypatch.setattr(
            paired_comparison,
            "parallel_window_player",
            lambda *_a, **_k: paired_comparison.WindowPlayer(_play, [pool]),  # type: ignore[list-item]
        )
        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            base_seed=2000,
        )
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "completed"
        result = finished["result"]
        assert isinstance(result, dict)
        assert result["execution"]["pool"] == {  # type: ignore[index]
            "executor": "studio-game-pool-1",
            "games_finished": 0,
        }
        assert _Pool.closed == 1
    finally:
        store.close()


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled"])
def test_paired_job_publishes_terminal_status_only_after_close_unlock_and_persist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    """Terminal status must only become visible after player.close(), lock release and disk write
    complete (Refs #1767, #1745)."""
    store, folder = _make_store(tmp_path)
    final_write_entered = threading.Event()
    final_write_continue = threading.Event()
    pool_closed = threading.Event()
    lock_released = threading.Event()
    wait_returned = threading.Event()
    order: list[str] = []
    writes_after_wait: list[dict[str, object]] = []

    try:
        cards = [
            RevisionCard("cid-chulane", 1, "commander"),
            RevisionCard("cid-sol-ring", 1, "main"),
            RevisionCard("cid-forest", 98, "main"),
        ]
        rev_base = create_revision(
            store, deck_id="chulane-order", name="C", branch="main", cards=cards
        )
        rev_var = create_revision(
            store,
            deck_id="chulane-order",
            name="C",
            branch="variant",
            cards=[cards[0], RevisionCard("cid-signet", 1, "main"), cards[2]],
        )
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)

        def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            if outcome == "failed":
                raise RuntimeError("boom during play")
            if outcome == "cancelled":
                raise paired_series.SeriesCancelledError("cancelled during play")
            did = "chulane-order--base" if arm == "base" else "chulane-order--variant"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=did,
                    won=(arm == "variant"),
                ),
                "failure_class": None,
            }

        class _TrackingPool:
            def summary(self) -> dict[str, object]:
                return {"executor": "studio-game-pool-1", "games_finished": 0}

            def close(self) -> None:
                order.append("player.close")
                pool_closed.set()

        pool = _TrackingPool()
        monkeypatch.setattr(
            paired_comparison,
            "parallel_window_player",
            lambda *_a, **_k: paired_comparison.WindowPlayer(_play, [pool]),  # type: ignore[list-item]
        )

        orig_release_lock = paired_series.PairedSeriesJob._release_lock
        status_at_unlock: list[str] = []

        def _wrapped_release_lock(self: paired_series.PairedSeriesJob) -> None:
            status_at_unlock.append(self.status)
            orig_release_lock(self)
            order.append("release_lock")
            lock_released.set()

        monkeypatch.setattr(paired_series.PairedSeriesJob, "_release_lock", _wrapped_release_lock)

        orig_write = paired_series._write_json_atomic

        def _wrapped_write(path: Path, payload: dict[str, object]) -> None:
            if path.name.endswith(".paired.json") and wait_returned.is_set():
                writes_after_wait.append(dict(payload))
            if path.name.endswith(".paired.json") and payload.get("status") == outcome:
                final_write_entered.set()
                final_write_continue.wait(timeout=5.0)
                orig_write(path, payload)
                order.append("final_write_done")
                return
            orig_write(path, payload)

        monkeypatch.setattr(paired_series, "_write_json_atomic", _wrapped_write)

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=4,
            look_every_pairs=4,
            base_seed=2100,
            rotate_seats=False,
            play_override=_play,
        )

        # (a) While the final disk write is blocked, cleanup ran, but in-memory status is still running
        assert final_write_entered.wait(timeout=5.0), "final _write_json_atomic was not reached"
        assert pool_closed.is_set()
        assert lock_released.is_set()
        assert status_at_unlock == ["running"]
        assert not job.lock_file().exists()
        assert job.status == "running"
        in_flight = mgr.get_series(folder, job.series_id)
        assert in_flight is not None and in_flight["status"] == "running"

        # Unblock the final write and wait for terminal status
        final_write_continue.set()
        finished = _wait_job(mgr, folder, job.series_id)
        wait_returned.set()

        # (b) Once _wait_job returns, close/unlock/persist are all finished; immediate edit sticks
        assert finished["status"] == outcome
        assert job.status == outcome
        assert order == ["player.close", "release_lock", "final_write_done"]
        assert not job.lock_file().exists()

        disk_payload = json.loads(job.series_file().read_text(encoding="utf-8"))
        assert disk_payload["status"] == outcome
        tampered = dict(disk_payload)
        tampered["status"] = "running"
        tampered["post_wait_marker"] = "kept"
        job.series_file().write_text(json.dumps(tampered), encoding="utf-8")

        reloaded = json.loads(job.series_file().read_text(encoding="utf-8"))
        assert reloaded["post_wait_marker"] == "kept"
        assert reloaded["status"] == "running"
        assert writes_after_wait == []
    finally:
        final_write_continue.set()
        store.close()


def _failing_job(tmp_path: Path) -> paired_series.PairedSeriesJob:
    """A two-pair series whose every game raises."""
    from commander_lab.models import RulesDeckInput

    base_deck = RulesDeckInput(
        deck_id="chulane-ioerr--base",
        name="Base",
        commander_names=(COMMANDER,),
        mainboard=("Forest",) * 99,
    )
    var_deck = RulesDeckInput(
        deck_id="chulane-ioerr--variant",
        name="Var",
        commander_names=(COMMANDER,),
        mainboard=("Island",) * 99,
    )
    opp_decks = [
        RulesDeckInput(
            deck_id=f"opp-{i}",
            name=f"Opp {i}",
            commander_names=(COMMANDER,),
            mainboard=("Plains",) * 99,
        )
        for i in range(3)
    ]
    paths_by_id = {
        d.deck_id: tmp_path / f"{d.deck_id}.json" for d in [base_deck, var_deck, *opp_decks]
    }

    def _fail_play(_arm: str, _seed: int, _seat: int) -> paired_comparison.PlayedGame:
        raise RuntimeError("play failure")

    return paired_series.PairedSeriesJob(
        series_id="paired-999999-1-ioerr",
        data_folder=tmp_path,
        base_ref="rev-base",
        variant_ref="rev-var",
        base_deck=base_deck,
        variant_deck=var_deck,
        opponents=opp_decks,
        paths_by_deck_id=paths_by_id,
        pod_name="precon",
        seeds=[2200, 2201],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        threshold_pp=0.0,
        workers=1,
        games_per_jvm=1,
        play_override=_fail_play,
    )


def test_paired_job_still_reaches_terminal_status_when_final_persist_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even if the final atomic disk write raises OSError, in-memory status must not stay running."""
    orig_write = paired_series._write_json_atomic

    def _failing_final_write(path: Path, payload: dict[str, object]) -> None:
        if path.name.endswith(".paired.json") and payload.get("status") == "failed":
            raise OSError("simulated disk full")
        orig_write(path, payload)

    monkeypatch.setattr(paired_series, "_write_json_atomic", _failing_final_write)

    job = _failing_job(tmp_path)
    with pytest.raises(OSError, match="simulated disk full"):
        job.run()
    assert job.status == "failed"
    assert job.error == "play failure"
    assert job.ended_at is not None
    assert not job.lock_file().exists()


@pytest.mark.parametrize("broken", ["lock", "player"])
def test_a_series_that_fails_before_its_first_game_does_not_stay_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str
) -> None:
    """#2492: status, error text and lock used to stay as if the series ran for ever."""

    def _refuse(*_args: object, **_kwargs: object) -> None:
        raise ValueError("kein Start")

    job = _failing_job(tmp_path)
    if broken == "lock":
        monkeypatch.setattr(job, "_write_lock", _refuse)
    else:
        monkeypatch.setattr(paired_comparison, "parallel_window_player", _refuse)
    with pytest.raises(ValueError, match="kein Start"):
        job.run()
    stored = json.loads(job.series_file().read_text("utf-8"))
    for shown in (job.to_dict(live=False), stored):
        assert (shown["status"], shown["error"]) == ("failed", "kein Start")
        assert shown["ended_at"] is not None
    assert not job.lock_file().exists()


def test_startup_failure_preserves_original_error_when_persist_also_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _refuse(*_args: object, **_kwargs: object) -> None:
        raise ValueError("ursprünglicher Startfehler")

    job = _failing_job(tmp_path)
    orig_persist = job.persist

    def _disk_full_on_fail() -> None:
        if job.status == "failed":
            raise OSError("disk full during error persist")
        orig_persist()

    monkeypatch.setattr(paired_comparison, "parallel_window_player", _refuse)
    monkeypatch.setattr(job, "persist", _disk_full_on_fail)
    with pytest.raises(ValueError, match="ursprünglicher Startfehler"):
        job.run()
    assert job.status == "failed"
    assert job.error == "ursprünglicher Startfehler"
    assert job.ended_at is not None
    assert not job.lock_file().exists()


def test_clear_look_resets_interim_and_last_look(tmp_path: Path) -> None:
    job = _failing_job(tmp_path)
    job._last_look = {"pairs_completed": 4}  # type: ignore[assignment]
    job.interim = {"pairs_completed": 4}
    job.clear_look()
    assert job._last_look is None
    assert job.interim is None


def test_two_paired_managers_in_same_second_get_distinct_ids_and_release_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Punkt 5 (#1737): two managers starting identical inputs in one second never collide."""
    from commander_lab.studio import games, series_reservation

    store, folder = _make_store(tmp_path)
    gate = threading.Event()
    first_entered = threading.Event()
    try:
        cards = [
            RevisionCard("cid-chulane", 1, "commander"),
            RevisionCard("cid-sol-ring", 1, "main"),
            RevisionCard("cid-forest", 98, "main"),
        ]
        rev_base = create_revision(
            store, deck_id="chulane-collide", name="C", branch="main", cards=cards
        )
        rev_var = create_revision(
            store,
            deck_id="chulane-collide",
            name="C",
            branch="variant",
            cards=[cards[0], RevisionCard("cid-signet", 1, "main"), cards[2]],
        )
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)
        monkeypatch.setattr(paired_series.time, "time", lambda: 1_800_000_000.0)

        def _make_play(*, block_first: bool) -> paired_comparison.PairPlayer:
            def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
                if block_first:
                    first_entered.set()
                    gate.wait(timeout=5.0)
                did = "chulane-collide--base" if arm == "base" else "chulane-collide--variant"
                return {
                    "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                        f"{arm}-{seed}-{seat}",
                        seed=seed,
                        seat=seat,
                        tested_deck_id=did,
                        won=(arm == "variant"),
                    ),
                    "failure_class": None,
                }

            return _play

        mgr1 = PairedSeriesManager()
        mgr2 = PairedSeriesManager()
        job1 = mgr1.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=2,
            look_every_pairs=2,
            base_seed=3000,
            rotate_seats=False,
            play_override=_make_play(block_first=True),
        )
        assert first_entered.wait(timeout=5.0)
        gdir = games.games_folder(folder)
        assert (gdir / f"{job1.series_id}{series_reservation.RESERVATION_SUFFIX}").is_file()

        # Second separate manager (simulating a second process) in the exact same frozen second
        job2 = mgr2.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=2,
            look_every_pairs=2,
            base_seed=3000,
            rotate_seats=False,
            play_override=_make_play(block_first=False),
        )
        assert job1.series_id != job2.series_id

        # Let both finish and verify neither overwrote the other's record or snapshots
        gate.set()
        done1 = _wait_job(mgr1, folder, job1.series_id)
        done2 = _wait_job(mgr2, folder, job2.series_id)
        assert done1["status"] == "completed"
        assert done2["status"] == "completed"
        assert job1.series_file().is_file()
        assert job2.series_file().is_file()
        assert json.loads(job1.series_file().read_text(encoding="utf-8"))["series_id"] == (
            job1.series_id
        )
        assert json.loads(job2.series_file().read_text(encoding="utf-8"))["series_id"] == (
            job2.series_id
        )
        assert list((gdir / "paired_decks" / job1.series_id).glob("base-*.json"))
        assert list((gdir / "paired_decks" / job2.series_id).glob("base-*.json"))
        assert sorted(p.name for p in gdir.glob(f"*{series_reservation.RESERVATION_SUFFIX}")) == []

        # A third manager in the same second AFTER claims were released still avoids disk ids
        mgr3 = PairedSeriesManager()
        job3 = mgr3.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=2,
            look_every_pairs=2,
            base_seed=3000,
            rotate_seats=False,
            play_override=_make_play(block_first=False),
        )
        assert job3.series_id not in {job1.series_id, job2.series_id}
        done3 = _wait_job(mgr3, folder, job3.series_id)
        assert done3["status"] == "completed"
        assert sorted(p.name for p in gdir.glob(f"*{series_reservation.RESERVATION_SUFFIX}")) == []
    finally:
        gate.set()
        store.close()


def test_paired_start_series_releases_claim_on_startup_failure_and_handles_mkdir_race(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Punkt 5 (#1737): startup error releases claim; FileExistsError on deck_dir retries safely."""
    from commander_lab.studio import games, series_reservation

    store, folder = _make_store(tmp_path)
    try:
        cards = [
            RevisionCard("cid-chulane", 1, "commander"),
            RevisionCard("cid-sol-ring", 1, "main"),
            RevisionCard("cid-forest", 98, "main"),
        ]
        rev_base = create_revision(
            store, deck_id="chulane-race", name="C", branch="main", cards=cards
        )
        rev_var = create_revision(
            store,
            deck_id="chulane-race",
            name="C",
            branch="variant",
            cards=[cards[0], RevisionCard("cid-signet", 1, "main"), cards[2]],
        )
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)
        monkeypatch.setattr(paired_series.time, "time", lambda: 1_800_000_000.0)
        gdir = games.games_folder(folder)

        def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "chulane-race--base" if arm == "base" else "chulane-race--variant"
            return {
                "exposure": _mock_exposure(  # type: ignore[typeddict-item]
                    f"{arm}-{seed}-{seat}",
                    seed=seed,
                    seat=seat,
                    tested_deck_id=did,
                    won=(arm == "variant"),
                ),
                "failure_class": None,
            }

        # (a) Failure during thread.start() must release reservation and clean up job entry
        orig_start = threading.Thread.start

        def _boom_start(_self: threading.Thread) -> None:
            raise RuntimeError("cannot start thread")

        monkeypatch.setattr(threading.Thread, "start", _boom_start)
        mgr_fail = PairedSeriesManager()
        with pytest.raises(RuntimeError, match="cannot start thread"):
            mgr_fail.start_series(
                store,
                folder,
                base_revision_id=rev_base,
                variant_revision_id=rev_var,
                pod="precon",
                budget_pairs=2,
                look_every_pairs=2,
                base_seed=3100,
                rotate_seats=False,
                play_override=_play,
            )
        assert mgr_fail._jobs == {}
        assert sorted(p.name for p in gdir.glob(f"*{series_reservation.RESERVATION_SUFFIX}")) == []
        monkeypatch.setattr(threading.Thread, "start", orig_start)

        # (b) Exclusive deck_dir creation: if another process creates seq=1 dir in the race window,
        # start_series releases seq=1's claim, preserves the pre-existing snapshot, and picks seq=2.
        expected_digest1 = hashlib.sha256(f"{rev_base}|{rev_var}|3100|1".encode()).hexdigest()[:8]
        first_id = f"paired-1800000000-1-{expected_digest1}"
        first_dir = gdir / "paired_decks" / first_id
        sentinel = first_dir / "keep-me.json"
        orig_mkdir = Path.mkdir
        raced = False

        def _racy_mkdir(
            self: Path, mode: int = 0o777, parents: bool = False, exist_ok: bool = False
        ) -> None:
            nonlocal raced
            if self == first_dir and not exist_ok and not raced:
                raced = True
                orig_mkdir(self, mode=mode, parents=True, exist_ok=True)
                sentinel.write_text('{"existing": true}\n', encoding="utf-8")
                raise FileExistsError(str(self))
            orig_mkdir(self, mode=mode, parents=parents, exist_ok=exist_ok)

        monkeypatch.setattr(Path, "mkdir", _racy_mkdir)
        mgr_race = PairedSeriesManager()
        job = mgr_race.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=2,
            look_every_pairs=2,
            base_seed=3100,
            rotate_seats=False,
            play_override=_play,
        )
        assert raced is True
        assert job.series_id != first_id
        assert sentinel.read_text(encoding="utf-8") == '{"existing": true}\n'
        done = _wait_job(mgr_race, folder, job.series_id)
        assert done["status"] == "completed"
        assert sorted(p.name for p in gdir.glob(f"*{series_reservation.RESERVATION_SUFFIX}")) == []
    finally:
        store.close()


def test_paired_comparison_and_deck_series_include_validity_block_and_consistency_table(
    tmp_path: Path,
) -> None:
    """#1527: paired series results and deck_series entries carry validity_block (seat curve
    with 95% Wilson CI + Playgroup 4-seat ref + unknown pilot_omissions + fixed statement)
    and 3-class consistency_table."""
    from commander_lab.studio import deck_series as deck_series_mod
    from commander_lab.studio.simulations import wilson_score_interval

    store, folder = _make_store(tmp_path)
    try:
        rev_base = create_revision(
            store,
            deck_id="chulane-vb",
            name="Chulane VB",
            branch="main",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-llanowar", 1, "main"),
                RevisionCard("cid-forest", 97, "main"),
            ],
        )
        rev_var = create_revision(
            store,
            deck_id="chulane-vb",
            name="Chulane VB",
            branch="variant",
            cards=[
                RevisionCard("cid-chulane", 1, "commander"),
                RevisionCard("cid-sol-ring", 1, "main"),
                RevisionCard("cid-signet", 1, "main"),
                RevisionCard("cid-forest", 97, "main"),
            ],
        )

        def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            did = "chulane-vb--base" if arm == "base" else "chulane-vb--variant"
            exp = _mock_exposure(
                f"{arm}-{seed}-{seat}",
                seed=seed,
                seat=seat,
                tested_deck_id=did,
                won=(arm == "variant"),
            )
            exp["pilot_fingerprint"] = "fp-paired-test-1527"
            exp["table_size"] = 4
            return {"exposure": exp, "failure_class": None}  # type: ignore[typeddict-item]

        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            base_seed=4000,
            rotate_seats=True,
            play_override=_play,
        )
        done = _wait_job(mgr, folder, job.series_id)
        assert done["status"] == "completed"
        res = done["result"]
        assert isinstance(res, dict)

        vb = res["validity_block"]
        assert isinstance(vb, dict)
        assert vb["data_class"] == "SIMULATED_RESULT"
        assert vb["pilot_fingerprint"] == "fp-paired-test-1527"
        assert vb["pilot_omissions"]["status"] == "unbekannt"
        assert vb["pilot_omissions"]["series"] is None
        assert vb["pilot_omissions"]["by_seat"] is None
        assert vb["validity_statement"].startswith(
            "Gilt für diese Piloten (Fingerabdruck: fp-paired-test-1527), diese Pods ("
        )
        assert vb["validity_statement"].endswith("; keine Aussage über menschliches Spiel.")

        sc = vb["seat_curve"]
        assert sc["table_size"] == 4
        assert sc["reference_comparable"] is True
        assert sc["reference"]["n"] == 300240
        assert len(sc["seats"]) == 4
        for seat_row in sc["seats"]:
            expected_ci = list(
                wilson_score_interval(seat_row["wins"], seat_row["games"], confidence=0.95)
            )
            assert seat_row["ci95"] == expected_ci
            assert seat_row["reference_win_rate_pct"] is not None

        ct = res["consistency_table"]
        assert [c["key"] for c in ct["origin_classes"]] == [
            "exact_calculated",
            "engine_pilot_independent",
            "engine_pilot_dependent",
        ]
        assert len(ct["by_origin_class"]["exact_calculated"]) >= 1
        assert len(ct["by_origin_class"]["engine_pilot_independent"]) >= 1
        assert len(ct["by_origin_class"]["engine_pilot_dependent"]) >= 1

        # deck_series exposes validity_block & consistency_table for stored series
        ds = deck_series_mod.deck_series(
            folder, [rev_base, rev_var], store=store, deck_id="chulane-vb"
        )
        assert len(ds["series"]) == 1
        entry = ds["series"][0]
        assert isinstance(entry["validity_block"], dict)
        assert entry["validity_block"]["data_class"] == "SIMULATED_RESULT"
        assert entry["validity_block"]["pilot_omissions"]["status"] == "unbekannt"
        assert isinstance(entry["consistency_table"], dict)
    finally:
        store.close()


def test_paired_seat_curve_turn_order_legacy_disk_fallback_and_consistency_failures(
    tmp_path: Path,
) -> None:
    """P1-1, P2-2, P2-3 (#1527):
    - paired_comparison aggregates seat curve by turn-order position (winner - seed % 4) % 4
    - PairedSeriesManager.get_series()/list_series() attach fallback validity_block to legacy files
    - load_exposures() + _build_paired_consistency_table() reflect failed base/variant games.
    """
    from commander_lab.studio.games import games_folder

    # P1-1: paired series where starting player (seed % 4) always wins -> Seat 1 = 100 %
    exposures = []
    for seed in range(1000, 1004):
        start_seat = seed % 4
        for arm, did in (("base", "deck-a"), ("variant", "deck-b")):
            exp = _mock_exposure(
                f"{arm}-{seed}",
                seed=seed,
                seat=0,
                tested_deck_id=did,
                won=(start_seat == 0),
            )
            exp["table_size"] = 4
            exp["winner_seats"] = [start_seat]
            exposures.append(exp)
    pairs, _, _, _ = paired_comparison.pair_exposures(
        exposures,  # type: ignore[arg-type]
        base_deck_id="deck-a",
        variant_deck_id="deck-b",
    )
    res, _ = paired_comparison._summarize(
        pairs,
        base_deck_id="deck-a",
        variant_deck_id="deck-b",
        threshold_pp=0.0,
        significance_level=0.05,
        alpha=0.05,
        exposures=exposures,  # type: ignore[arg-type]
        allow_mixed=False,
        series=False,
    )
    sc_seats = res["validity_block"]["seat_curve"]["seats"]
    assert [s["n_of_N"] for s in sc_seats] == ["8/8", "0/8", "0/8", "0/8"]
    assert [s["win_rate_pct"] for s in sc_seats] == [100.0, 0.0, 0.0, 0.0]

    # P2-2: legacy .paired.json without validity_block on disk
    gdir = games_folder(tmp_path)
    gdir.mkdir(parents=True, exist_ok=True)
    legacy_paired = {
        "schema": "studio-paired-series-job-1",
        "series_id": "paired-legacy-1527",
        "status": "completed",
        "base_ref": "chulane@a",
        "variant_ref": "chulane@b",
        "pod": "precon",
        "opponent_ids": ["o1", "o2", "o3"],
        "result": {"pairs_completed": 4, "engine_pin": "xmage-test-pin"},
    }
    (gdir / "paired-legacy-1527.paired.json").write_text(
        json.dumps(legacy_paired), encoding="utf-8"
    )
    mgr = PairedSeriesManager()
    got = mgr.get_series(tmp_path, "paired-legacy-1527")
    assert got is not None
    assert got["validity_block"]["data_class"] == "SIMULATED_RESULT"
    assert got["validity_block"]["pilot_omissions"]["status"] == "unbekannt"
    assert got["validity_block"]["seat_curve"]["table_size"] == 4
    assert got["result"]["validity_block"]["data_class"] == "SIMULATED_RESULT"
    listed = mgr.list_series(tmp_path)
    assert any(
        item["series_id"] == "paired-legacy-1527"
        and item["validity_block"]["data_class"] == "SIMULATED_RESULT"
        for item in listed
    )

    # P2-3: load_exposures() + _build_paired_consistency_table() reflect Fehler A: 1
    logs_dir = tmp_path / "compare_logs_case"
    logs_dir.mkdir(parents=True, exist_ok=True)
    for seed in (10, 11):
        for arm, did in (("base", "deck-a"), ("variant", "deck-b")):
            header = {
                "kind": "header",
                "schema": "studio-game-log-1",
                "game_id": f"{arm}-{seed}",
                "seed": seed,
                "cohort": "simulated",
                "engine_commit": "eng-1",
                "pilot_fingerprint": "fp-1",
                "seats": [
                    {"seat": 0, "deck_id": did, "pilot": "ai"},
                    {"seat": 1, "deck_id": "opp-1", "pilot": "ai"},
                    {"seat": 2, "deck_id": "opp-2", "pilot": "ai"},
                    {"seat": 3, "deck_id": "opp-3", "pilot": "ai"},
                ],
            }
            result_line = {
                "kind": "result",
                "status": "finished",
                "winner_seats": [0 if arm == "variant" else 1],
            }
            (logs_dir / f"{arm}-{seed}.jsonl").write_text(
                json.dumps(header) + "\n" + json.dumps(result_line) + "\n",
                encoding="utf-8",
            )
    # Add one failed base game
    failed_header = {
        "kind": "header",
        "schema": "studio-game-log-1",
        "game_id": "base-failed-99",
        "seed": 99,
        "cohort": "simulated",
        "engine_commit": "eng-1",
        "pilot_fingerprint": "fp-1",
        "seats": [
            {"seat": 0, "deck_id": "deck-a", "pilot": "ai"},
            {"seat": 1, "deck_id": "opp-1", "pilot": "ai"},
            {"seat": 2, "deck_id": "opp-2", "pilot": "ai"},
            {"seat": 3, "deck_id": "opp-3", "pilot": "ai"},
        ],
    }
    failed_result = {"kind": "result", "status": "failed", "failure_class": "Timeout"}
    (logs_dir / "base-failed-99.jsonl").write_text(
        json.dumps(failed_header) + "\n" + json.dumps(failed_result) + "\n",
        encoding="utf-8",
    )
    report = card_outcomes.load_exposures(logs_dir)
    pairs, _, _, _ = paired_comparison.pair_exposures(
        report["exposures"], base_deck_id="deck-a", variant_deck_id="deck-b"
    )
    compared, _ = paired_comparison._summarize(
        pairs,
        base_deck_id="deck-a",
        variant_deck_id="deck-b",
        threshold_pp=paired_comparison.DEFAULT_THRESHOLD_PP,
        significance_level=paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL,
        alpha=paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL,
        exposures=report["exposures"],
        allow_mixed=False,
        series=False,
    )
    failed_base = report["skipped_with_deck"].get("deck-a", 0)
    failed_variant = report["skipped_with_deck"].get("deck-b", 0)
    compared["games_failed_base"] = failed_base
    compared["consistency_table"] = paired_comparison._build_paired_consistency_table(
        pairs_completed=compared["pairs_completed"],
        pairs_censored=compared["pairs_censored"],
        games_failed_base=failed_base,
        games_failed_variant=failed_variant,
        seeds_completed_count=len(compared["seeds_completed"]),
        seeds_attempted_count=len(compared["seeds_completed"]),
        base_wins=sum(pair["base_credit"] for pair in pairs),
        variant_wins=sum(pair["variant_credit"] for pair in pairs),
        base_rate=compared["base_rate"],
        variant_rate=compared["variant_rate"],
        variant_only_wins=compared["variant_only_wins"],
        baseline_only_wins=compared["baseline_only_wins"],
        discordant_share=compared["discordant_share"],
        tested_seats=sorted({pair["seat"] for pair in pairs}),
    )
    assert compared["games_failed_base"] == 1
    pair_row = next(
        r
        for r in compared["consistency_table"]["rows"]
        if r["metric_id"] == "pairs_completed_vs_censored"
    )
    assert "Fehler A: 1" in str(pair_row["display"])
    # P3: integer win count formatted as "2/2", not "2.0/2"
    var_row = next(
        r for r in compared["consistency_table"]["rows"] if r["metric_id"] == "variant_win_rate"
    )
    assert var_row["n_of_N"] == "2/2"


# --- #1828 Paket 3: interim from the planned looks, partial result after a cancel -----------


def _interim_series_revisions(store: StudioStore) -> tuple[str, str]:
    cards = [
        RevisionCard("cid-chulane", 1, "commander"),
        RevisionCard("cid-sol-ring", 1, "main"),
        RevisionCard("cid-forest", 98, "main"),
    ]
    base = create_revision(store, deck_id="chulane-int", name="C", branch="main", cards=cards)
    variant = create_revision(
        store,
        deck_id="chulane-int",
        name="C",
        branch="variant",
        cards=[cards[0], RevisionCard("cid-signet", 1, "main"), cards[2]],
    )
    return base, variant


def _sweep_play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
    did = "chulane-int--base" if arm == "base" else "chulane-int--variant"
    return {
        "exposure": _mock_exposure(  # type: ignore[typeddict-item]
            f"{arm}-{seed}-{seat}",
            seed=seed,
            seat=seat,
            tested_deck_id=did,
            won=(arm == "variant"),
        ),
        "failure_class": None,
    }


def test_paired_job_exposes_the_last_look_as_interim_while_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, folder = _make_store(tmp_path)
    reached_fifth_pair = threading.Event()
    release = threading.Event()
    calls: list[tuple[str, int, int]] = []

    def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        calls.append((arm, seed, seat))
        if len(calls) == 9:  # the first game of pair 5: look 1 (4 pairs) is behind us
            reached_fifth_pair.set()
            assert release.wait(timeout=10.0)
        return _sweep_play(arm, seed, seat)

    try:
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)
        rev_base, rev_var = _interim_series_revisions(store)
        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            rotate_seats=False,
            workers=1,
            games_per_jvm=1,
            play_override=_play,
        )
        assert reached_fifth_pair.wait(timeout=10.0)
        live = job.to_dict()
        assert live["status"] == "running" and live["result"] is None
        interim = live["interim"]
        assert isinstance(interim, dict)
        assert interim["partial"] is True and interim["data_class"] == "SIMULATED_RESULT"
        assert (interim["look_index"], interim["looks_planned"]) == (1, 2)
        assert (interim["pairs_completed"], interim["pairs_attempted"]) == (4, 4)
        assert interim["pairs_budget"] == 8
        assert interim["difference_pp"] == 100.0
        assert (interim["variant_only_wins"], interim["baseline_only_wins"]) == (4, 0)
        assert interim["tied_pairs"] == 0
        # 4 discordant pairs: p = 2 * 0.5**4 = 0.125, no deciding look; look 1 of 2 spends
        # an O'Brien-Fleming level far below 0.05, which the interim names
        assert interim["sign_test_p_value"] == 0.125
        assert interim["look_decides"] is False and interim["decision_ci_pp"] is None
        level = interim["decision_level_pct"]
        assert isinstance(level, float) and 99.0 < level < 100.0
        assert interim["observed_at"] and live["result_partial"] is None
        # the series file on disk never holds the interim
        saved = json.loads((folder / "games" / f"{job.series_id}.paired.json").read_text("utf-8"))
        assert "interim" not in saved and "result_partial" not in saved
        release.set()
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "completed"
        done = job.to_dict()
        # a finished series has its result; the interim of a look is gone
        assert done["result"] is not None and done["interim"] is None
        assert done["result_partial"] is None
    finally:
        release.set()
        store.close()


def test_a_cancelled_paired_job_keeps_its_last_look_as_a_partial_never_as_a_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import deck_series

    store, folder = _make_store(tmp_path)
    calls: list[tuple[str, int, int]] = []

    def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        calls.append((arm, seed, seat))
        if len(calls) == 11:  # pair 6, base game: after look 1 (4 pairs), before look 2
            raise paired_series.SeriesCancelledError("Serie vom Benutzer abgebrochen")
        return _sweep_play(arm, seed, seat)

    try:
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)
        rev_base, rev_var = _interim_series_revisions(store)
        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            rotate_seats=False,
            workers=1,
            games_per_jvm=1,
            play_override=_play,
        )
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "cancelled" and finished["result"] is None
        partial = finished["result_partial"]
        assert isinstance(partial, dict)
        assert partial["partial"] is True and partial["partial_reason"] == "cancelled"
        # the last look: 4 of the planned 8 pairs; the pairs played after it are not in it
        assert partial["look_index"] == 1 and partial["pairs_completed"] == 4
        assert partial["pairs_attempted"] == 4 and len(partial["pairs"]) == 4
        assert partial["difference_pp"] == 100.0 and partial["sign_test_p_value"] == 0.125
        assert partial["data_class"] == "SIMULATED_RESULT"
        # the partial carries the budget it was cut from, in the production shape (this job
        # really ran and was cancelled — no fixture injection): the partial-result title
        # renders "4 von 8 Paaren" from pairs_completed and this field alone
        assert partial["pairs_budget"] == 8
        assert finished["interim"] is not None and finished["summary_partial"] is True
        assert finished["pairs_attempted"] == 5  # more pairs finished than the last look saw

        # on disk: no result, no partial, no interim; the readers see a cancelled series only
        path = folder / "games" / f"{job.series_id}.paired.json"
        saved = json.loads(path.read_text("utf-8"))
        assert saved["status"] == "cancelled" and saved["result"] is None
        for key in ("interim", "result_partial", "interim_comparison", "seed_pairs"):
            assert key not in saved
        assert deck_series.series_status(saved) == deck_series.STATUS_CANCELLED
        # even a record that carried the partial could never count: the readers take "result" only
        with_partial = {**saved, "result_partial": partial, "interim": finished["interim"]}
        assert deck_series.series_status(with_partial) == deck_series.STATUS_CANCELLED
        completed_without_result = {**with_partial, "status": "completed"}
        assert deck_series.series_status(completed_without_result) == deck_series.STATUS_INCOMPLETE
        # progress and series id are untouched: the journal holds every game that finished
        assert saved["series_id"] == job.series_id
        journal = job.progress_file().read_text("utf-8").splitlines()
        assert len(journal) == len(calls) - 1  # all games but the one that was cancelled
        # a stopped series stays resumable (the stored record, not the live view, says so)
        disk = paired_series.PairedSeriesManager._normalize_disk_series(saved, folder)
        assert disk["resumable"] is True
    finally:
        store.close()


def test_a_cancel_before_the_first_look_has_no_partial_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, folder = _make_store(tmp_path)

    def _play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        if seed >= 3:
            raise paired_series.SeriesCancelledError("Serie vom Benutzer abgebrochen")
        return _sweep_play(arm, seed, seat)

    try:
        monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *_a, **_k: None)
        rev_base, rev_var = _interim_series_revisions(store)
        mgr = PairedSeriesManager()
        job = mgr.start_series(
            store,
            folder,
            base_revision_id=rev_base,
            variant_revision_id=rev_var,
            pod="precon",
            budget_pairs=8,
            look_every_pairs=4,
            rotate_seats=False,
            workers=1,
            games_per_jvm=1,
            play_override=_play,
        )
        finished = _wait_job(mgr, folder, job.series_id)
        assert finished["status"] == "cancelled"
        # no look reached: nothing to show as a look interval, and nothing invented
        assert finished["result_partial"] is None and finished["interim"] is None
    finally:
        store.close()


def test_the_job_series_result_is_identical_with_the_observer_wired_in(tmp_path: Path) -> None:
    """Differential: run_comparison_series with the job's own observer equals the plain call."""

    def _series(
        on_look: object,
    ) -> paired_comparison.PairedComparison:
        return paired_comparison.run_comparison_series(
            base_deck_id="chulane-int--base",
            variant_deck_id="chulane-int--variant",
            seeds=list(range(100, 108)),
            tested_seats=[0],
            budget_pairs=8,
            look_every_pairs=4,
            play=_sweep_play,
            on_look=on_look,  # type: ignore[arg-type]
        )

    job = paired_series.PairedSeriesJob(
        series_id="p-diff",
        data_folder=tmp_path,
        base_ref="repo:main",
        variant_ref="rev@x",
        base_deck=_rules_deck("chulane-int--base"),
        variant_deck=_rules_deck("chulane-int--variant"),
        opponents=[_rules_deck("o1"), _rules_deck("o2"), _rules_deck("o3")],
        paths_by_deck_id={},
        pod_name="precon",
        seeds=list(range(100, 108)),
        tested_seats=[0],
        budget_pairs=8,
        look_every_pairs=4,
        threshold_pp=0.0,
        significance_level=0.05,
    )
    with_observer = _series(job.on_look)
    without = _series(None)
    assert json.dumps(with_observer, sort_keys=True) == json.dumps(without, sort_keys=True)
    # the job kept the last look it saw, and it is the look the series ended at or before
    assert job.interim is not None and job.interim["pairs_attempted"] in (4, 8)


def _rules_deck(deck_id: str) -> RulesDeckInput:
    return RulesDeckInput(
        deck_id=deck_id,
        name=deck_id,
        commander_names=("Chulane, Teller of Tales",),
        mainboard=("Forest",) * 99,
    )
