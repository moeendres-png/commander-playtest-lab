"""#1927 phase 2a: control campaign (model, registration, gate, persistence, CLI).

Fake boundary only: the paired series runs with ``play_override`` (synthetic exposures from a
policy per control) and the hands come from an injected reader. Real-engine control runs are
NOT_RUN here; nothing in this file measures the engine or proves a pilot property.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast

import pytest

from commander_lab.studio import (
    control_campaign as cc,
)
from commander_lab.studio import (
    control_stats as cs,
)
from commander_lab.studio import (
    deck_series,
    experiments,
    launch,
    paired_comparison,
    paired_series,
)
from commander_lab.studio.decks import RevisionCard, create_revision
from commander_lab.studio.store import DataClass, StudioStore

pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")

JAR = "f" * 64
REPO = Path(__file__).resolve().parents[2]
Policy = Callable[[int, int], bool | None]


def _precons() -> list[str]:
    return list(launch.pod_opponent_ids("precon", 3))


def _base_win(seed: int, seat: int) -> bool:
    return (seed * 31 + seat * 17) % 7 < 2


# variant win policy per variant revision tag: (seed, seat) -> variant wins?
POLICIES: dict[str, Callable[[int, int], bool]] = {
    "same": _base_win,
    "worse": lambda seed, seat: False,
    "better": lambda seed, seat: True,
    "weak": lambda seed, seat: _base_win(seed, seat) and seed % 5 != 0,
}


def _seed_cards(store: StudioStore) -> None:
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="ctl_1927_source", sha256="2" * 64
    )
    rows = (
        ("c_chulane", "Chulane, Teller of Tales", "WUG", "Legendary Creature — Human Druid"),
        ("c_forest", "Forest", "G", "Basic Land — Forest"),
        ("c_island", "Island", "U", "Basic Land — Island"),
        ("c_plains", "Plains", "W", "Basic Land — Plains"),
        ("c_sol_ring", "Sol Ring", "C", "Artifact"),
        ("c_bear", "Grizzly Bears", "G", "Creature — Bear"),
    )
    for card_id, name, ci, type_line in rows:
        store.connection.execute(
            "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, type_line, "
            "source_id) VALUES (?, ?, ?, ?, ?)",
            (card_id, name, ci, type_line, src),
        )
    for deck_id in ("chulane-ctl", "chulane-ctl-neg", "other-ctl"):
        store.connection.execute(
            "INSERT OR IGNORE INTO deck(deck_id, name, created_at) VALUES (?, ?, ?)",
            (deck_id, deck_id, "2026-11-29T00:00:00Z"),
        )
    store.connection.commit()


def _cards(lands: int) -> list[RevisionCard]:
    """A 100-card deck: commander, Sol Ring, ``lands`` basics, the rest creatures."""
    plains, forest = lands // 4, (lands - lands // 4) // 2
    island = lands - plains - forest
    return [
        RevisionCard("c_chulane", 1, "commander"),
        RevisionCard("c_sol_ring", 1, "main"),
        RevisionCard("c_plains", plains, "main"),
        RevisionCard("c_forest", forest, "main"),
        RevisionCard("c_island", island, "main"),
        RevisionCard("c_bear", 98 - lands, "main"),
    ]


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    store = StudioStore.open(tmp_path)
    revs: dict[str, str] = {}
    try:
        _seed_cards(store)
        revs["base"] = create_revision(store, deck_id="chulane-ctl", name="B36", cards=_cards(36))
        revs["neg"] = create_revision(
            store, deck_id="chulane-ctl-neg", name="N36", cards=_cards(36)
        )
        revs["pos"] = create_revision(
            store, deck_id="chulane-ctl", name="P27", cards=_cards(27), branch="p27"
        )
        revs["v38"] = create_revision(
            store, deck_id="chulane-ctl", name="V38", cards=_cards(38), branch="v38"
        )
        revs["v40"] = create_revision(
            store, deck_id="chulane-ctl", name="V40", cards=_cards(40), branch="v40"
        )
        revs["other"] = create_revision(store, deck_id="other-ctl", name="O", cards=_cards(36))
    finally:
        store.close()
    tags = {revs["neg"]: "same", revs["pos"]: "worse"}
    monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *a, **k: None)
    manager = paired_series.paired_series_manager
    original = manager.start_series
    started: list[str] = []
    fail: set[tuple[str, int]] = set()
    # The fake player blocks while play_gate is cleared, so a test can hold a
    # control deterministically in flight (set = play freely, the default).
    play_gate = threading.Event()
    play_gate.set()
    play_entered = threading.Event()

    def start(*args: object, **kwargs: object) -> paired_series.PairedSeriesJob:
        variant = str(kwargs["variant_revision_id"])
        started.append(variant)
        base_deck = str(kwargs["base_revision_id"]).split("@", 1)[0]
        variant_deck = variant.split("@", 1)[0]
        if base_deck == variant_deck:  # one deck on both sides: the job names the arms apart
            base_deck, variant_deck = f"{base_deck}--base", f"{variant_deck}--variant"
        kwargs["play_override"] = _player(
            POLICIES[tags.get(variant, "better")],
            base_deck,
            variant_deck,
            fail,
            play_gate,
            play_entered,
        )
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(manager, "start_series", start)
    return {
        "folder": tmp_path,
        "revs": revs,
        "tags": tags,
        "started": started,
        "fail": fail,
        "play_gate": play_gate,
        "play_entered": play_entered,
    }


def _player(
    policy: Callable[[int, int], bool],
    base_deck: str,
    variant_deck: str,
    fail: set[tuple[str, int]],
    play_gate: threading.Event,
    play_entered: threading.Event,
) -> paired_comparison.PairPlayer:
    def play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        play_entered.set()
        play_gate.wait()  # a cleared gate holds the job in flight (see lab)
        if (arm, seed) in fail:  # a game that never finished: its pair is censored
            return {"exposure": None, "failure_class": "FakeFailure"}
        own = base_deck if arm == "base" else variant_deck
        wins = _base_win(seed, seat) if arm == "base" else policy(seed, seat)
        winners = [seat] if wins else [(seat + 1) % 4]
        order = [own, *_precons()]  # the real planned pod (#2226)
        return {
            "exposure": {
                "game_id": f"ctl-{arm}-{seed}-{seat}",
                "seed": seed,
                "engine_commit": "5bd29ab6f318",
                "bridge_jar_sha256": JAR,
                "pilot": "GenericCommanderPilot 1.0.0",
                "decision_policy": "xmage-full-game-policy-1.0.0",
                "winner_seats": winners,
                "seats": [
                    {
                        "seat": s,
                        "deck_id": order[(s - seat) % 4],
                        "win_credit": 1.0 if s in winners else 0.0,
                        "first_hand": [],
                        "seen_by_turn_3": [],
                    }
                    for s in range(4)
                ],
            },
            "failure_class": None,
        }

    return play


@pytest.fixture
def store(lab: dict[str, object]) -> StudioStore:
    opened = StudioStore.open(Path(str(lab["folder"])))
    try:
        yield opened
    finally:
        opened.close()


def _wait_series(folder: Path, series_id: str) -> dict[str, object]:
    path = folder / "games" / f"{series_id}.paired.json"
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw.get("status") in {"completed", "failed", "cancelled"}:
                return raw
        time.sleep(0.05)
    pytest.fail(f"series {series_id} did not finish")


def _member(revs: dict[str, str], variant: str, **over: object) -> dict[str, object]:
    plan: dict[str, object] = {
        "schema": "studio-experiment-plan-1",
        "question": "36 vs variant",
        "question_kind": "axis",
        "deck_id": "chulane-ctl",
        "base": {"revision_id": revs["base"]},
        "variants": [{"revision_id": revs[variant]}],
        "table": {"seats": 4, "opponents": _precons()},
        "purpose": "control",
        "budget_pairs": 8,
        "look_every_pairs": 8,
        "first_seed": 10000,
    }
    plan.update(over)
    return plan


# -- experiments.py hooks ---------------------------------------------------------------------


def test_resolve_plan_accepts_a_foreign_variant_deck_for_control_members_only(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = lab["revs"]
    assert isinstance(revs, dict)
    plan = experiments.ExperimentPlan.model_validate(_member(revs, "neg"))
    with pytest.raises(ValueError, match="kein Stand des Decks"):
        experiments.resolve_plan(store, plan)  # default: a foreign deck is refused
    resolved = experiments.resolve_plan(store, plan, allow_foreign_variant_deck=True)
    arms = resolved["arms"]
    assert isinstance(arms, list)
    assert arms[0]["deck_hash"] == arms[1]["deck_hash"]  # the copy has the base's cards


@pytest.mark.parametrize("purpose", ["exploration", "confirmation"])
def test_a_non_control_member_with_a_foreign_deck_is_still_refused(
    lab: dict[str, object], store: StudioStore, purpose: str
) -> None:
    revs = lab["revs"]
    assert isinstance(revs, dict)
    plan = experiments.ExperimentPlan.model_validate(_member(revs, "neg", purpose=purpose))
    with pytest.raises(ValueError, match="kein Stand des Decks"):
        experiments.resolve_plan(store, plan, allow_foreign_variant_deck=True)


def test_the_foreign_deck_relaxation_never_reaches_the_base(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = lab["revs"]
    assert isinstance(revs, dict)
    plan = experiments.ExperimentPlan.model_validate(
        _member(revs, "pos", base={"revision_id": revs["other"]})
    )
    with pytest.raises(ValueError, match="kein Stand des Decks"):
        experiments.resolve_plan(store, plan, allow_foreign_variant_deck=True)


def test_a_single_look_budget_above_100_is_a_valid_plan() -> None:
    plan = experiments.ExperimentPlan.model_validate(
        {
            "question": "q",
            "question_kind": "axis",
            "deck_id": "d",
            "base": {"revision_id": "a"},
            "variants": [{"revision_id": "b"}],
            "table": {"seats": 4, "opponents": _precons()},
            "purpose": "control",
            "budget_pairs": 360,
            "look_every_pairs": 360,
            "first_seed": 0,
        }
    )
    assert plan.look_every_pairs == 360


def test_start_experiment_records_the_campaign_outside_the_plan_sha(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = lab["revs"]
    folder = Path(str(lab["folder"]))
    assert isinstance(revs, dict)
    plan = experiments.ExperimentPlan.model_validate(_member(revs, "pos"))
    plain = experiments.start_experiment(store, folder, plan)
    _wait_series(folder, str(plain["series_id"]))
    other = plan.model_copy(update={"first_seed": 20000})
    marker = {"campaign_id": "camp-x", "block_id": "P27", "role": "control"}
    tagged = experiments.start_experiment(store, folder, other, campaign=marker)
    series = _wait_series(folder, str(tagged["series_id"]))
    record = deck_series.plan_record(folder, str(tagged["experiment_id"]))
    assert record is not None
    assert record["provenance"]["campaign"] == marker
    assert series["experiment"]["campaign"] == marker
    untagged = deck_series.plan_record(folder, str(plain["experiment_id"]))
    assert untagged is not None
    assert "campaign" not in untagged["provenance"]
    assert deck_series.recorded_campaign(record) == marker
    assert deck_series.recorded_campaign(untagged) is None
    # the marker never enters the plan SHA: only the plan and the resolved plan do
    assert record["plan_sha"] == deck_series.plan_sha(record["plan"], record["resolved"])


# -- campaign flow ----------------------------------------------------------------------------


def _hands(counts: dict[str, list[int]]) -> cc.HandReader:
    """A hand reader over fixtures: per variant revision tag a list of lands-in-hand values."""

    def read(_folder: Path, raw: Mapping[str, object]) -> list[cc.HandSample]:
        out: list[cc.HandSample] = []
        base, variant = str(raw["base_ref"]), str(raw["variant_ref"])
        for rev in (base, variant):
            for index, lands in enumerate(counts.get(rev, [])):
                hand = tuple(["Forest"] * lands + ["Grizzly Bears"] * (7 - lands))
                out.append(cc.HandSample(100 + index // 4, index % 4, rev, hand))
        return out

    return read


def _campaign(revs: dict[str, str], **over: object) -> dict[str, object]:
    """The #1528 shape, small: negative, positive, analytic, two main arms."""
    plan: dict[str, object] = {
        "question": "36 vs 38 vs 40 lands",
        "question_kind": "axis",
        "deck_id": "chulane-ctl",
        "base": {"revision_id": revs["base"]},
        "table": {"seats": 4, "opponents": _precons()},
        "gate_mode": "hold_main_until_controls_pass",
        "controls": [
            {
                "block_id": "N36",
                "type": "negative",
                "variant": {"revision_id": revs["neg"]},
                "budget_pairs": 16,
                "first_seed": 10000,
            },
            {
                "block_id": "P27",
                "type": "positive",
                "variant": {"revision_id": revs["pos"]},
                "budget_pairs": 40,
                "first_seed": 11000,
                "expect_direction": "variant_worse",
                "contrast_pp": 25.0,
                "acknowledge_below_detection_limit": True,
            },
            {"block_id": "HYP", "type": "analytic", "sources": ["N36", "P27"]},
        ],
        "main": [
            {
                "block_id": "V38",
                "variant": {"revision_id": revs["v38"]},
                "budget_pairs": 8,
                "first_seed": 12000,
            },
            {
                "block_id": "V40",
                "variant": {"revision_id": revs["v40"]},
                "budget_pairs": 8,
                "first_seed": 12000,
            },
        ],
    }
    plan.update(over)
    return plan


def _register(lab: dict[str, object], store: StudioStore, **over: object) -> str:
    revs = cast(dict[str, str], lab["revs"])
    plan = cc.CampaignPlan.model_validate(_campaign(revs, **over))
    return str(cc.register_campaign(store, Path(str(lab["folder"])), plan)["campaign_id"])


def _finish(folder: Path, series_id: str) -> None:
    _wait_series(folder, series_id)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        job = paired_series.paired_series_manager.get_job(series_id)
        if job is None or job.status not in ("pending", "running"):
            return
        time.sleep(0.05)


def _run_controls(lab: dict[str, object], store: StudioStore, campaign_id: str) -> list[str]:
    folder = Path(str(lab["folder"]))
    ran: list[str] = []
    while (block := cc.start_next_control(store, folder, campaign_id)) is not None:
        ran.append(block)
        series = cc.member_series_id(folder, campaign_id, block)
        assert series is not None
        _finish(folder, series)
    return ran


def _passing_reader(lab: dict[str, object]) -> cc.HandReader:
    revs = cast(dict[str, str], lab["revs"])
    # 160 hands of the base deck in the exact 0-1 / 2-4 / 5+ proportions of 36 lands (K = 36)
    base = [1] * 32 + [3] * 119 + [5] * 9
    pos = [1] * 126 + [3] * 199 + [5] * 5  # 330 hands in the exact proportions of 27 lands
    return _hands({revs["base"]: base, revs["neg"]: base, revs["pos"]: pos})


def test_a_registered_campaign_is_a_file_before_the_first_game(
    lab: dict[str, object], store: StudioStore
) -> None:
    campaign_id = _register(lab, store)
    folder = Path(str(lab["folder"]))
    base = cc.campaigns_folder(folder) / campaign_id
    assert sorted(p.name for p in base.iterdir()) == ["campaign.json", "gate.json"]
    assert lab["started"] == []  # registration starts no series
    loaded = cc._load(folder, campaign_id)
    assert loaded.campaign["campaign_sha"] == cc._campaign_sha(loaded.campaign)
    assert loaded.gate["members"] == {} and loaded.gate["released"] == {}
    members = {m["block_id"]: m for m in loaded.campaign["registered"]["members"]}
    assert set(members) == {"N36", "P27", "V38", "V40"}
    assert members["N36"]["base_deck_hash"] == members["N36"]["variant_deck_hash"]
    assert members["N36"]["seeds"] == {"first": 10000, "last": 10003}
    # an experiment index never sees a campaign: nothing under exp-*
    assert not list(deck_series.experiments_folder(folder).glob("exp-*"))


def _view(
    lab: dict[str, object],
    store: StudioStore,
    campaign_id: str,
    reader: cc.HandReader | None = None,
) -> dict[str, object]:
    return cc.evaluate_gate(
        store, Path(str(lab["folder"])), campaign_id, hand_reader=reader or _passing_reader(lab)
    )


def _states(view: dict[str, object]) -> dict[str, str]:
    return {
        str(c["block_id"]): str(c["state"]) for c in cast(list[dict[str, object]], view["controls"])
    }


def _finish_main(folder: Path, started: list[dict[str, object]]) -> None:
    for item in started:
        _finish(folder, str(item["series_id"]))


# -- the happy path and the pull gate ---------------------------------------------------------


def test_all_controls_pass_then_start_main_releases_each_main_arm_exactly_once(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    assert _run_controls(lab, store, campaign_id) == ["N36", "P27"]
    view = _view(lab, store, campaign_id)
    assert _states(view) == {"N36": cs.PASS, "P27": cs.PASS, "HYP": cs.PASS}
    assert view["state"] == cs.PASS and view["blocking"] is False
    assert [m["state"] for m in cast(list[dict[str, object]], view["main"])] == ["READY", "READY"]
    started = cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    _finish_main(folder, started)
    assert [s["experiment_id"] for s in started] and len(started) == 2
    after = _view(lab, store, campaign_id)
    assert [m["state"] for m in cast(list[dict[str, object]], after["main"])] == [
        "RELEASED",
        "RELEASED",
    ]
    # exactly once: a second pull neither starts nor re-releases a main arm
    with pytest.raises(cc.CampaignRefused, match="already released"):
        cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    with pytest.raises(cc.CampaignRefused, match="already released"):
        cc.start_main(
            store, folder, campaign_id, block_ids=["V38"], hand_reader=_passing_reader(lab)
        )
    assert len(lab["started"]) == 4  # type: ignore[arg-type]


def test_a_released_main_arm_carries_the_gate_snapshot_in_plan_record_series_file_and_gate(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    started = cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    _finish_main(folder, started)
    item = started[0]
    record = deck_series.plan_record(folder, str(item["experiment_id"]))
    assert record is not None
    marker = deck_series.recorded_campaign(record)
    assert marker is not None and marker["role"] == "main" and marker["block_id"] == "V38"
    snapshot = marker["gate_snapshot"]
    assert snapshot["state"] == cs.PASS
    assert set(snapshot["controls"]) == {"N36", "P27", "HYP"}
    assert all(c["state"] == cs.PASS for c in snapshot["controls"].values())
    series = json.loads(
        (folder / "games" / f"{item['series_id']}.paired.json").read_text(encoding="utf-8")
    )
    assert series["experiment"]["campaign"]["gate_snapshot"]["state"] == cs.PASS
    gate = cc._load(folder, campaign_id).gate
    assert set(gate["released"]) == {"V38", "V40"}
    assert gate["released"]["V38"]["gate_snapshot"]["state"] == cs.PASS
    assert gate["history"][0]["event"] == "registered"
    assert "main V38 released" in [e["event"] for e in gate["history"]]
    # controls are indexed as controls, the mains as confirmations sharing one family key
    purposes = {
        r["experiment_id"]: r["purpose"]
        for r in store.connection.execute("SELECT experiment_id, purpose FROM experiment")
    }
    assert sorted(purposes.values()) == ["confirmation", "confirmation", "control", "control"]


def test_start_main_refuses_while_a_control_is_pending_and_writes_nothing(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    before = (cc.campaigns_folder(folder) / campaign_id / "gate.json").read_text(encoding="utf-8")
    with pytest.raises(cc.GateRefused, match="PENDING"):
        cc.start_main(store, folder, campaign_id)
    assert lab["started"] == []
    after = (cc.campaigns_folder(folder) / campaign_id / "gate.json").read_text(encoding="utf-8")
    assert before == after
    assert not list(deck_series.experiments_folder(folder).glob("exp-*"))


def test_a_failed_control_stops_the_plan_visibly_and_the_main_arms_never_start(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    tags = cast(dict[str, str], lab["tags"])
    revs = cast(dict[str, str], lab["revs"])
    tags[revs["neg"]] = "better"  # a manipulated arm: the "identical" copy wins every game
    campaign_id = _register(lab, store)
    assert cc.start_next_control(store, folder, campaign_id) == "N36"
    series = cc.member_series_id(folder, campaign_id, "N36")
    assert series is not None
    _finish(folder, series)
    view = _view(lab, store, campaign_id)
    assert _states(view)["N36"] == cs.FAIL
    assert view["state"] == cs.FAIL_CLOSED and view["blocking"] is True
    assert any(str(r).startswith("N36: ") for r in cast(list[str], view["reasons"]))
    with pytest.raises(cc.GateRefused, match="FAIL_CLOSED"):
        cc.start_next_control(store, folder, campaign_id)  # P27 never starts either
    with pytest.raises(cc.GateRefused, match="FAIL_CLOSED"):
        cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    assert lab["started"] == [revs["neg"]]
    assert cc.campaign_status(store, folder, campaign_id)["state"] == cs.FAIL_CLOSED


def test_an_underpowered_positive_control_is_fail_closed_and_blocks_the_main_arms(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    tags = cast(dict[str, str], lab["tags"])
    revs = cast(dict[str, str], lab["revs"])
    tags[revs["pos"]] = "weak"  # the contrast exists but is too small for the budget
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    view = _view(lab, store, campaign_id)
    assert _states(view)["P27"] == cs.FAIL_CLOSED
    assert view["state"] == cs.FAIL_CLOSED
    with pytest.raises(cc.GateRefused):
        cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))


def test_controls_run_one_at_a_time(lab: dict[str, object], store: StudioStore) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    # Hold N36 deterministically in flight: the gated fake player cannot finish
    # a game, so the job cannot complete during the second start's gate
    # evaluation (the old timing race) and the refusal is asserted always.
    play_gate = cast(threading.Event, lab["play_gate"])
    play_entered = cast(threading.Event, lab["play_entered"])
    play_gate.clear()
    series: str | None = None
    try:
        assert cc.start_next_control(store, folder, campaign_id) == "N36"
        series = cc.member_series_id(folder, campaign_id, "N36")
        assert series is not None
        assert play_entered.wait(timeout=10), "the fake player never entered a game"
        job = paired_series.paired_series_manager.get_job(series)
        assert job is not None and job.status in ("pending", "running")
        with pytest.raises(cc.CampaignRefused, match="one at a time"):
            cc.start_next_control(store, folder, campaign_id)
    finally:
        play_gate.set()  # release even when an assertion above fails
    assert series is not None
    _finish(folder, series)
    assert cc.start_next_control(store, folder, campaign_id) == "P27"


# -- UNKNOWN / NOT_RUN / empty results are never PASS -----------------------------------------


def test_a_gate_cannot_pass_from_an_absent_or_empty_result(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    view = _view(lab, store, campaign_id)
    assert set(_states(view).values()) == {cs.PENDING}  # nothing ran: no PASS from nothing
    _run_controls(lab, store, campaign_id)
    assert _view(lab, store, campaign_id)["state"] == cs.PASS
    series = cc.member_series_id(folder, campaign_id, "N36")
    assert series is not None
    path = folder / "games" / f"{series}.paired.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**raw, "result": {}}), encoding="utf-8")  # an empty result
    emptied = _view(lab, store, campaign_id)
    assert _states(emptied)["N36"] == cs.NOT_RUN
    assert emptied["state"] != cs.PASS and emptied["blocking"] is True
    path.unlink()  # an absent result
    absent = _view(lab, store, campaign_id)
    assert _states(absent)["N36"] == cs.NOT_RUN
    with pytest.raises(cc.GateRefused):
        cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    assert len(lab["started"]) == 2  # type: ignore[arg-type]


def test_a_control_result_of_another_plan_never_counts(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    series = cc.member_series_id(folder, campaign_id, "P27")
    assert series is not None
    path = folder / "games" / f"{series}.paired.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["experiment"]["plan_sha"] = "0" * 64
    path.write_text(json.dumps(raw), encoding="utf-8")
    view = _view(lab, store, campaign_id)
    assert _states(view)["P27"] == cs.NOT_RUN
    assert view["state"] != cs.PASS


def test_a_tampered_campaign_file_is_not_trusted(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    path = cc.campaigns_folder(folder) / campaign_id / "campaign.json"
    body = json.loads(path.read_text(encoding="utf-8"))
    body["plan"]["gate_mode"] = "off"  # someone switches the gate off after the fact
    path.write_text(json.dumps(body), encoding="utf-8")
    view = _view(lab, store, campaign_id)
    assert view["state"] == cs.UNKNOWN and view["blocking"] is True
    assert "not trusted" in str(view["reasons"])
    with pytest.raises(cc.CampaignRefused, match="SHA"):
        cc.start_main(store, folder, campaign_id)
    gate_path = cc.campaigns_folder(folder) / campaign_id / "gate.json"
    path.write_text(
        json.dumps(
            {**body, "plan": {**body["plan"], "gate_mode": "hold_main_until_controls_pass"}}
        ),
        encoding="utf-8",
    )
    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    gate["campaign_sha"] = "1" * 64
    gate_path.write_text(json.dumps(gate), encoding="utf-8")
    assert _view(lab, store, campaign_id)["state"] == cs.UNKNOWN


def test_the_analytic_control_with_too_few_hands_even_after_merging_keeps_the_gate_closed(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    few = _hands({revs["base"]: [1] * 2 + [3] * 6, revs["pos"]: [1] * 3 + [3] * 5})
    view = _view(lab, store, campaign_id, few)
    assert _states(view)["HYP"] == cs.UNKNOWN
    assert view["state"] == cs.UNKNOWN and view["blocking"] is True
    with pytest.raises(cc.GateRefused, match="UNKNOWN"):
        cc.start_main(store, folder, campaign_id, hand_reader=few)


def test_the_view_reports_the_merged_binning_df_and_the_applied_rule(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    small = _hands({revs["base"]: [1] * 32 + [3] * 119 + [5] * 9, revs["pos"]: [1] * 28 + [3] * 52})
    view = _view(lab, store, campaign_id, small)
    assert _states(view)["HYP"] == cs.PASS  # 80 hands at K = 27 are tested on 0-1 / 2+
    hyp = next(
        c for c in cast(list[dict[str, object]], view["controls"]) if c["type"] == "analytic"
    )
    arms = cast(list[dict[str, object]], cast(dict[str, object], hyp["details"])["arms"])
    merged = [a for a in arms if cast(dict[str, object], a["details"])["merged"]]
    assert len(merged) == 1
    assert cast(dict[str, object], merged[0]["details"])["df"] == 1
    assert cast(dict[str, object], merged[0]["details"])["bins"] == [[0, 1], [2, 7]]
    assert "adjacent bins" in str(view["criteria_notes"])
    assert "alpha from plan A1" in str(view["criteria_notes"])


def test_hands_that_contradict_the_exact_law_close_the_gate(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    skewed = _hands(
        {revs["base"]: [1] * 90 + [3] * 70, revs["pos"]: [1] * 126 + [3] * 199 + [5] * 5}
    )
    view = _view(lab, store, campaign_id, skewed)
    assert _states(view)["HYP"] == cs.FAIL
    assert view["state"] == cs.FAIL_CLOSED


def test_missing_or_short_hands_leave_the_analytic_control_unknown(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)

    def no_hands(_folder: Path, raw: Mapping[str, object]) -> list[cc.HandSample]:
        return [
            cc.HandSample(1, 0, str(raw["base_ref"]), None),
            cc.HandSample(1, 1, str(raw["base_ref"]), ("Forest",)),
        ]

    view = _view(lab, store, campaign_id, no_hands)
    assert _states(view)["HYP"] == cs.UNKNOWN
    detail = next(
        c for c in cast(list[dict[str, object]], view["controls"]) if c["block_id"] == "HYP"
    )
    arms = cast(list[dict[str, object]], cast(dict[str, object], detail["details"])["arms"])
    assert all(a["hands_usable"] == 0 and a["state"] == cs.UNKNOWN for a in arms)
    assert revs["base"]


# -- evidence binding -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field", ["engine_pin", "pilot_fingerprint", "table_hash", "base_deck_hash"]
)
def test_a_control_that_does_not_cover_the_setup_now_is_unknown_never_pass(
    lab: dict[str, object], store: StudioStore, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    assert _view(lab, store, campaign_id)["state"] == cs.PASS
    if field == "engine_pin":
        monkeypatch.setattr(cc, "engine_state", lambda _p: {"pin": "other-pin"})
    elif field == "pilot_fingerprint":
        monkeypatch.setattr(experiments, "pilot_fingerprint", lambda **_k: "9" * 64)
    elif field == "table_hash":
        monkeypatch.setattr(experiments, "table_hash", lambda _t: "8" * 64)
    else:
        real = experiments._revision_deck

        def moved(st: StudioStore, rev: str) -> tuple[str, str] | None:
            found = real(st, rev)
            return (
                None if found is None else (found[0], "7" * 64 if rev == revs["base"] else found[1])
            )

        monkeypatch.setattr(experiments, "_revision_deck", moved)
    view = _view(lab, store, campaign_id)
    engine = [c for c in cast(list[dict[str, object]], view["controls"]) if c["type"] != "analytic"]
    assert {c["state"] for c in engine} == {cs.UNKNOWN}
    assert all(field in cast(list[str], c["binding_mismatch"]) for c in engine)
    assert view["state"] == cs.UNKNOWN and view["blocking"] is True
    with pytest.raises(cc.GateRefused):
        cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    assert len(lab["started"]) == 2  # type: ignore[arg-type]


@pytest.mark.parametrize("now", ["e" * 64, None])
def test_a_different_or_unknown_bridge_jar_blocks_unless_confirmed_and_recorded(
    lab: dict[str, object], store: StudioStore, monkeypatch: pytest.MonkeyPatch, now: str | None
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    assert _view(lab, store, campaign_id)["jar"]["status"] == cc.JAR_PASS  # type: ignore[index]
    monkeypatch.setattr(experiments, "current_bridge_sha", lambda _p: now)
    view = _view(lab, store, campaign_id)
    assert view["state"] == cs.PASS  # the controls themselves still pass
    assert view["jar"]["status"] in (cc.JAR_FAIL, cc.JAR_UNKNOWN)  # type: ignore[index]
    with pytest.raises(cc.GateRefused, match="bridge JAR"):
        cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    assert len(lab["started"]) == 2  # type: ignore[arg-type]
    started = cc.start_main(
        store,
        folder,
        campaign_id,
        block_ids=["V38"],
        confirm_jar_deviation=True,
        hand_reader=_passing_reader(lab),
    )
    _finish_main(folder, started)
    record = deck_series.plan_record(folder, str(started[0]["experiment_id"]))
    assert record is not None
    assert record["provenance"]["campaign"]["gate_snapshot"]["jar_deviation_confirmed"] is True
    assert any("bridge_jar_sha256" in n for n in deck_series.recorded_deviation(record))


def test_a_changed_deck_since_registration_stops_every_start(
    lab: dict[str, object], store: StudioStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    monkeypatch.setattr(experiments, "pilot_fingerprint", lambda **_k: "6" * 64)
    with pytest.raises(cc.CampaignRefused, match="changed since registration"):
        cc.start_next_control(store, folder, campaign_id)
    assert lab["started"] == []


# -- gate off ---------------------------------------------------------------------------------


def test_with_the_gate_off_the_main_arms_start_and_the_report_says_so(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store, gate_mode="off")
    status = cc.campaign_status(store, folder, campaign_id)
    assert status["mode_text"] == "gate off" and status["blocking"] is False
    assert status["state"] == cs.PENDING  # still shown: nothing ran yet
    started = cc.start_main(store, folder, campaign_id, block_ids=["V38"])
    _finish_main(folder, started)
    record = deck_series.plan_record(folder, str(started[0]["experiment_id"]))
    assert record is not None
    snapshot = record["provenance"]["campaign"]["gate_snapshot"]
    assert snapshot["gate_mode"] == "off" and snapshot["state"] == cs.PENDING


# -- registration checks ----------------------------------------------------------------------


def _refused(lab: dict[str, object], store: StudioStore, match: str, **over: object) -> None:
    revs = cast(dict[str, str], lab["revs"])
    with pytest.raises((cc.CampaignRefused, ValueError), match=match):
        plan = cc.CampaignPlan.model_validate(_campaign(revs, **over))
        cc.register_campaign(store, Path(str(lab["folder"])), plan)
    assert not list(cc.campaigns_folder(Path(str(lab["folder"]))).glob("camp-*"))


def _controls(revs: dict[str, str]) -> list[dict[str, object]]:
    return cast(list[dict[str, object]], _campaign(revs)["controls"])


def test_a_negative_control_whose_copy_is_not_identical_is_refused_before_any_game(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    controls = _controls(revs)
    controls[0] = {**controls[0], "variant": {"revision_id": revs["pos"]}}  # a manipulated arm
    _refused(lab, store, "not identical", controls=controls)
    assert lab["started"] == []


def test_overlapping_control_seed_blocks_are_refused_and_shared_main_blocks_are_fine(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    controls = _controls(revs)
    controls[1] = {**controls[1], "first_seed": 10002}  # inside the block of N36 (10000..10003)
    _refused(lab, store, "overlap", controls=controls)
    main = cast(list[dict[str, object]], _campaign(revs)["main"])
    main[0] = {**main[0], "first_seed": 11005}  # inside the block of P27
    _refused(lab, store, "overlap", main=main)
    assert _register(lab, store)  # V38 and V40 share 12000 on purpose (common random numbers)


def test_a_positive_control_below_its_detection_limit_shows_the_limit_and_needs_the_acknowledgement(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    controls = _controls(revs)
    controls[1] = {**controls[1], "contrast_pp": 7.5, "acknowledge_below_detection_limit": False}
    _refused(lab, store, "detect about", controls=controls)
    controls[1] = {**controls[1], "acknowledge_below_detection_limit": True}
    plan = cc.CampaignPlan.model_validate(_campaign(revs, controls=controls))
    registered = cc.register_campaign(store, Path(str(lab["folder"])), plan)
    limit = registered["detection_limits"]["P27"]  # type: ignore[index]
    assert limit["below_detection_limit"] is True and limit["acknowledged"] is True
    assert limit["pairs_needed_low"] and limit["budget_detectable_pp_low"]
    stored = cc._load(Path(str(lab["folder"])), str(registered["campaign_id"]))
    assert stored.campaign["registered"]["detection_limits"]["P27"]["acknowledged"] is True


def test_a_foreign_deck_is_only_allowed_for_a_control_copy_never_for_a_main_arm(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    main = cast(list[dict[str, object]], _campaign(revs)["main"])
    main[0] = {**main[0], "variant": {"revision_id": revs["other"]}}
    _refused(lab, store, "kein Stand des Decks", main=main)
    assert lab["started"] == []  # refused at registration, before any game


@pytest.mark.parametrize(
    ("mutation", "match"),
    [
        ("duplicate", "unique"),
        ("unknown_source", "not an engine control"),
        ("negative_contrast", "negative control declares"),
        ("analytic_arm", "no arm, budget"),
        ("positive_without_direction", "expect_direction"),
        ("no_engine_control", "names its source controls"),
        ("bad_block_id", "invalid block id"),
    ],
)
def test_malformed_campaign_plans_are_refused(
    lab: dict[str, object], store: StudioStore, mutation: str, match: str
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    plan = _campaign(revs)
    controls = cast(list[dict[str, object]], plan["controls"])
    if mutation == "duplicate":
        controls[1]["block_id"] = "N36"
    elif mutation == "unknown_source":
        controls[2]["sources"] = ["N36", "NOPE"]
    elif mutation == "negative_contrast":
        controls[0]["contrast_pp"] = 5.0
    elif mutation == "analytic_arm":
        controls[2]["budget_pairs"] = 10
    elif mutation == "positive_without_direction":
        controls[1].pop("expect_direction")
    elif mutation == "no_engine_control":
        plan["controls"] = [{"block_id": "HYP", "type": "analytic", "sources": []}]
    else:
        controls[0]["block_id"] = "../x"
    with pytest.raises(ValueError, match=match):
        cc.CampaignPlan.model_validate(plan)


# -- persistence ------------------------------------------------------------------------------


def test_the_campaign_survives_a_restart_and_the_index_ignores_its_folder(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    assert cc.start_next_control(store, folder, campaign_id) == "N36"
    series = cc.member_series_id(folder, campaign_id, "N36")
    assert series is not None
    _finish(folder, series)
    store.close()
    reopened = StudioStore.open(folder)  # a new process would start from the files
    try:
        assert cc.start_next_control(reopened, folder, campaign_id) == "P27"
        _finish(folder, str(cc.member_series_id(folder, campaign_id, "P27")))
        assert cc.start_next_control(reopened, folder, campaign_id) is None
        counts = experiments.rebuild_index(reopened, folder)
        assert counts["experiments"] == 2 and counts["skipped"] == 0
        rows = reopened.connection.execute(
            "SELECT purpose, series_id FROM experiment ORDER BY first_seed"
        ).fetchall()
        assert [r["purpose"] for r in rows] == ["control", "control"]
        assert all(r["series_id"] for r in rows)
        detail = deck_series.experiment_detail(
            reopened,
            folder,
            str(cc._load(folder, campaign_id).gate["members"]["P27"]),
        )
        assert detail is not None
        assert detail["campaign"]["block_id"] == "P27"  # type: ignore[index]
        assert detail["campaign"]["campaign_id"] == campaign_id  # type: ignore[index]
        assert _view(lab, reopened, campaign_id)["state"] == cs.PASS
    finally:
        reopened.close()


def test_a_plan_outside_a_campaign_records_no_campaign_key(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    plan = experiments.ExperimentPlan.model_validate(_member(revs, "v38", purpose="exploration"))
    started = experiments.start_experiment(store, folder, plan)
    _finish(folder, str(started["series_id"]))
    detail = deck_series.experiment_detail(store, folder, str(started["experiment_id"]))
    assert detail is not None and detail["campaign"] is None


# -- the #1528 plan, rebuilt from the blocks --------------------------------------------------


def _plan_1528(revs: dict[str, str]) -> dict[str, object]:
    """The blocks of the #1528 plan (docs/analysis-reports/chulane_land_axis_plan_1528_20261124.md,
    sections 2 and 4): budgets 80/80/240/240, seeds 10000/11000/12000/12000, V38 and V40 one
    confirmation family on one seed block, hypergeometric check of both controls."""
    return _campaign(
        revs,
        controls=[
            {
                "block_id": "N36",
                "type": "negative",
                "variant": {"revision_id": revs["neg"]},
                "budget_pairs": 80,
                "first_seed": 10000,
            },
            {
                "block_id": "P27",
                "type": "positive",
                "variant": {"revision_id": revs["pos"]},
                "budget_pairs": 80,
                "first_seed": 11000,
                "expect_direction": "variant_worse",
                "contrast_pp": 7.5,
                "acknowledge_below_detection_limit": True,
            },
            {"block_id": "HYP", "type": "analytic", "sources": ["N36", "P27"]},
        ],
        main=[
            {
                "block_id": "V38",
                "variant": {"revision_id": revs["v38"]},
                "budget_pairs": 240,
                "first_seed": 12000,
            },
            {
                "block_id": "V40",
                "variant": {"revision_id": revs["v40"]},
                "budget_pairs": 240,
                "first_seed": 12000,
            },
        ],
    )


STRUCTURE_1528: dict[str, object] = {
    "gate_mode": "hold_main_until_controls_pass",
    "table_seats": 4,
    "controls": [
        {
            "block_id": "N36",
            "type": "negative",
            "purpose": "control",
            "budget_pairs": 80,
            "fixed_budget": True,
            "expect_direction": None,
            "sources": [],
        },
        {
            "block_id": "P27",
            "type": "positive",
            "purpose": "control",
            "budget_pairs": 80,
            "fixed_budget": True,
            "expect_direction": "variant_worse",
            "sources": [],
        },
        {
            "block_id": "HYP",
            "type": "analytic",
            "purpose": None,
            "budget_pairs": None,
            "fixed_budget": None,
            "expect_direction": None,
            "sources": ["N36", "P27"],
        },
    ],
    "main": [
        {"block_id": "V38", "purpose": "confirmation", "budget_pairs": 240},
        {"block_id": "V40", "purpose": "confirmation", "budget_pairs": 240},
    ],
    "holm_family": ["V38", "V40"],
    "shared_main_seed_block": True,
}


def test_the_1528_plan_is_rebuilt_one_to_one_from_the_blocks(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    folder = Path(str(lab["folder"]))
    plan = cc.CampaignPlan.model_validate(_plan_1528(revs))
    assert cc.structure(plan) == STRUCTURE_1528
    registered = cc.register_campaign(store, folder, plan)
    members = {m["block_id"]: m for m in cast(list[dict[str, object]], registered["members"])}
    # the control arms are fixed-budget ordinary experiments: one look at the full budget
    for block_id, budget in (("N36", 80), ("P27", 80)):
        member = cc.member_plan(plan, plan.controls[0 if block_id == "N36" else 1])
        assert (member.purpose, member.budget_pairs, member.look_every_pairs) == (
            "control",
            budget,
            budget,
        )
    # seeds as in the plan (the structure is compared without them above): 80 pairs = 20 seeds
    assert members["N36"]["seeds"] == {"first": 10000, "last": 10019}
    assert members["P27"]["seeds"] == {"first": 11000, "last": 11019}
    assert members["V38"]["seeds"] == members["V40"]["seeds"] == {"first": 12000, "last": 12059}
    # deck relations: N36 identical, P27 with 9 lands fewer, V38 +2, V40 +4 (K of 99 cards)
    lands = {
        name: cc.default_land_counter(store, revs[rev])
        for name, rev in (
            ("B36", "base"),
            ("N36", "neg"),
            ("P27", "pos"),
            ("V38", "v38"),
            ("V40", "v40"),
        )
    }
    assert {k: (v.lands, v.library) for k, v in lands.items() if v} == {
        "B36": (36, 99),
        "N36": (36, 99),
        "P27": (27, 99),
        "V38": (38, 99),
        "V40": (40, 99),
    }
    assert members["N36"]["base_deck_hash"] == members["N36"]["variant_deck_hash"]
    assert members["P27"]["base_deck_hash"] != members["P27"]["variant_deck_hash"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["controls"][0].update(budget_pairs=81),
        lambda p: p["controls"][1].update(expect_direction="variant_better"),
        lambda p: p["main"][1].update(purpose="exploration"),
        lambda p: p.update(gate_mode="off"),
        lambda p: p["controls"][2].update(sources=["N36"]),
        lambda p: p["main"][1].update(first_seed=13000),
    ],
)
def test_any_changed_block_changes_the_structure(
    lab: dict[str, object], mutate: Callable[[dict[str, object]], object]
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    plan = _plan_1528(revs)
    mutate(plan)
    assert cc.structure(cc.CampaignPlan.model_validate(plan)) != STRUCTURE_1528


# -- default readers --------------------------------------------------------------------------


def test_the_default_land_counter_reads_k_and_n_from_the_resolved_deck(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    arm = cc.default_land_counter(store, revs["base"])
    assert arm is not None
    assert (arm.library, arm.lands) == (99, 36)
    assert arm.land_names == {"Forest", "Island", "Plains"}
    assert cc.default_land_counter(store, "chulane-ctl@missing") is None


def test_the_default_hand_reader_maps_game_ids_to_the_tested_seat(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path(str(lab["folder"]))
    game = {
        "game_id": "g-base",
        "seats": [
            {"seat": 0, "first_dealt_hand": ["Forest"] * 7},
            {"seat": 1, "first_dealt_hand": None},
        ],
    }
    monkeypatch.setattr(cc.card_outcomes, "load_exposures", lambda _folder: {"exposures": [game]})
    raw = {
        "base_ref": "rev-b",
        "variant_ref": "rev-v",
        "result": {
            "pairs": [
                {"seed": 5, "seat": 0, "base_game_id": "g-base", "variant_game_id": "g-gone"},
                {"seed": 6, "seat": 1, "base_game_id": "g-base", "variant_game_id": "g-base"},
            ]
        },
    }
    samples = cc.default_hand_reader(folder, raw)
    assert samples == [
        cc.HandSample(5, 0, "rev-b", ("Forest",) * 7),
        cc.HandSample(5, 0, "rev-v", None),
        cc.HandSample(6, 1, "rev-b", None),
        cc.HandSample(6, 1, "rev-v", None),
    ]


# -- CLI --------------------------------------------------------------------------------------


def _cli(args: list[str], folder: Path) -> int:
    from commander_lab.studio.__main__ import main as cli_main

    return cli_main(["--data", str(folder), *args])


def test_cli_registers_runs_the_controls_and_refuses_the_main_arms_without_readable_hands(
    lab: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    plan_file = folder / "campaign-plan.json"
    plan_file.write_text(json.dumps(_campaign(revs)), encoding="utf-8")
    assert _cli(["create-campaign", "--plan", str(plan_file)], folder) == 0
    out = capsys.readouterr().out
    registered = json.loads(out[: out.index("\n}\n") + 2])
    campaign_id = registered["campaign_id"]
    assert len(lab["started"]) == 2  # type: ignore[arg-type]
    assert _cli(["campaign-status", "--campaign-id", campaign_id], folder) == 0
    status = json.loads(capsys.readouterr().out)
    states = _states(status)
    assert states["N36"] == cs.PASS and states["P27"] == cs.PASS
    # no game log exists in this fake run: the analytic control cannot pass from nothing
    assert states["HYP"] != cs.PASS
    assert _cli(["campaign-start-main", "--campaign-id", campaign_id], folder) == 2
    assert "main arms not started" in capsys.readouterr().err
    assert len(lab["started"]) == 2  # type: ignore[arg-type]


def test_cli_with_the_gate_off_starts_the_main_arms_and_unknown_ids_exit_2(
    lab: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    plan_file = folder / "campaign-plan.json"
    plan_file.write_text(json.dumps(_campaign(revs, gate_mode="off")), encoding="utf-8")
    assert _cli(["create-campaign", "--plan", str(plan_file), "--register-only"], folder) == 0
    out = capsys.readouterr().out
    campaign_id = json.loads(out)["campaign_id"]
    assert lab["started"] == []
    assert (
        _cli(["campaign-start-main", "--campaign-id", campaign_id, "--block", "V38"], folder) == 0
    )
    assert json.loads(capsys.readouterr().out)[0]["experiment_id"].startswith("exp-")
    assert _cli(["campaign-status", "--campaign-id", "camp-0-0-none"], folder) == 2
    assert _cli(["campaign-start-main", "--campaign-id", "../x"], folder) == 2
    capsys.readouterr()


def test_a_control_without_a_usable_result_blocks_the_next_control(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    assert cc.start_next_control(store, folder, campaign_id) == "N36"
    series = cc.member_series_id(folder, campaign_id, "N36")
    assert series is not None
    _finish(folder, series)
    (folder / "games" / f"{series}.paired.json").unlink()
    with pytest.raises(cc.CampaignRefused, match="N36: NOT_RUN"):
        cc.start_next_control(store, folder, campaign_id)
    assert lab["started"] == [cast(dict[str, str], lab["revs"])["neg"]]


# -- review findings: provenance, integrity, mutants -------------------------------------------


def _rewrite_gate(
    folder: Path, campaign_id: str, change: Callable[[dict[str, object]], None], *, rehash: bool
) -> None:
    path = cc.campaigns_folder(folder) / campaign_id / "gate.json"
    gate = json.loads(path.read_text(encoding="utf-8"))
    change(gate)
    if rehash:
        gate["integrity_sha"] = cc._gate_sha(gate)
    path.write_text(json.dumps(gate), encoding="utf-8")


def _twin(lab: dict[str, object], store: StudioStore) -> tuple[str, str]:
    """The same plan file registered twice (two campaigns, identical member plan SHAs)."""
    first, second = _register(lab, store), _register(lab, store)
    assert first != second
    a = cc._load(Path(str(lab["folder"])), first).campaign["registered"]["members"]
    b = cc._load(Path(str(lab["folder"])), second).campaign["registered"]["members"]
    assert [m["plan_sha"] for m in a] == [m["plan_sha"] for m in b]
    return first, second


def test_a_twin_campaign_cannot_borrow_the_controls_of_the_other_even_with_a_valid_checksum(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    one, two = _twin(lab, store)
    _run_controls(lab, store, one)
    assert _view(lab, store, one)["state"] == cs.PASS
    borrowed = cc._load(folder, one).gate["members"]

    def point(gate: dict[str, object]) -> None:
        gate["members"] = dict(borrowed)

    _rewrite_gate(folder, two, point, rehash=True)  # even a consistent file is not enough
    view = _view(lab, store, two)
    states = _states(view)
    assert states["N36"] == cs.NOT_RUN and states["P27"] == cs.NOT_RUN
    assert "another campaign" in str(view["controls"])
    assert view["state"] != cs.PASS and view["blocking"] is True
    with pytest.raises(cc.GateRefused):
        cc.start_main(store, folder, two, hand_reader=_passing_reader(lab))
    assert len(lab["started"]) == 2  # type: ignore[arg-type]


def test_a_hand_edited_gate_file_is_not_trusted(lab: dict[str, object], store: StudioStore) -> None:
    folder = Path(str(lab["folder"]))
    one, two = _twin(lab, store)
    _run_controls(lab, store, one)
    borrowed = cc._load(folder, one).gate["members"]
    _rewrite_gate(folder, two, lambda g: g.update(members=dict(borrowed)), rehash=False)
    view = _view(lab, store, two)
    assert view["state"] == cs.UNKNOWN and "not trusted" in str(view["reasons"])
    with pytest.raises(cc.CampaignRefused, match="checksum"):
        cc.start_main(store, folder, two)
    with pytest.raises(cc.CampaignRefused, match="checksum"):
        cc.start_next_control(store, folder, two)
    # a released entry written by hand is caught the same way
    _rewrite_gate(
        folder, one, lambda g: g.update(released={"V38": {"experiment_id": "exp-x"}}), rehash=False
    )
    assert _view(lab, store, one)["state"] == cs.UNKNOWN


def test_the_gate_checksum_follows_every_legitimate_change(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    assert cc._load(folder, campaign_id).gate["integrity_sha"]
    _run_controls(lab, store, campaign_id)
    started = cc.start_main(store, folder, campaign_id, hand_reader=_passing_reader(lab))
    _finish_main(folder, started)
    gate = cc._load(folder, campaign_id).gate  # loads: the checksum matches members and released
    assert set(gate["released"]) == {"V38", "V40"} and set(gate["members"]) == {"N36", "P27"}


def test_a_member_of_another_plan_never_counts(lab: dict[str, object], store: StudioStore) -> None:
    """Plan file and series file changed consistently, marker intact: only the registered plan
    SHA tells that this is not the control that was registered."""
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    assert _view(lab, store, campaign_id)["state"] == cs.PASS
    exp_id = str(cc._load(folder, campaign_id).gate["members"]["N36"])
    plan_path = deck_series.experiments_folder(folder) / exp_id / "plan.json"
    record = json.loads(plan_path.read_text(encoding="utf-8"))
    record["plan"]["budget_pairs"] = 4  # a different plan
    record["plan_sha"] = deck_series.plan_sha(record["plan"], record["resolved"])
    plan_path.write_text(json.dumps(record), encoding="utf-8")
    series = cc.member_series_id(folder, campaign_id, "N36")
    series_path = folder / "games" / f"{series}.paired.json"
    raw = json.loads(series_path.read_text(encoding="utf-8"))
    raw["experiment"]["plan_sha"] = record["plan_sha"]
    series_path.write_text(json.dumps(raw), encoding="utf-8")
    view = _view(lab, store, campaign_id)
    assert _states(view)["N36"] == cs.NOT_RUN
    assert "registered plan" in str(view["controls"])
    assert view["state"] != cs.PASS


def test_one_experiment_cannot_stand_for_two_blocks(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    controls = _controls(revs)
    twin = {**controls[0], "block_id": "N36b", "first_seed": 10010}
    controls = [controls[0], twin, *controls[1:]]
    controls[3]["sources"] = ["N36", "N36b", "P27"]
    campaign_id = _register(lab, store, controls=controls)
    assert _run_controls(lab, store, campaign_id) == ["N36", "N36b", "P27"]
    assert _states(_view(lab, store, campaign_id))["N36b"] == cs.PASS
    first = cc._load(folder, campaign_id).gate["members"]["N36"]
    _rewrite_gate(folder, campaign_id, lambda g: g["members"].update(N36b=first), rehash=True)
    view = _view(lab, store, campaign_id)
    assert _states(view)["N36b"] == cs.NOT_RUN  # counted once, under its own block only
    assert _states(view)["N36"] == cs.PASS
    assert view["state"] != cs.PASS


def test_a_completed_series_with_censored_pairs_never_passes_the_negative_control(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    cast(set[tuple[str, int]], lab["fail"]).add(("variant", 10001))  # one game never finishes
    campaign_id = _register(lab, store)
    assert cc.start_next_control(store, folder, campaign_id) == "N36"
    series = cc.member_series_id(folder, campaign_id, "N36")
    assert series is not None
    _finish(folder, series)
    raw = json.loads((folder / "games" / f"{series}.paired.json").read_text(encoding="utf-8"))
    assert raw["status"] == "completed"
    assert raw["result"]["pairs_completed"] < 16  # a pair was censored
    view = _view(lab, store, campaign_id)
    engine = next(
        c for c in cast(list[dict[str, object]], view["controls"]) if c["block_id"] == "N36"
    )
    assert engine["state"] == cs.UNKNOWN
    assert "differs from the planned" in str(engine["reason"])
    assert view["state"] != cs.PASS


def test_an_analytic_fold_over_zero_arms_is_unknown_never_pass() -> None:
    assert cs.fold_arms([]) == cs.UNKNOWN
    assert cs.fold_arms([cs.PASS, cs.PASS]) == cs.PASS
    assert cs.fold_arms([cs.PASS, cs.FAIL, cs.UNKNOWN]) == cs.FAIL
    assert cs.fold_arms([cs.PASS, cs.UNKNOWN]) == cs.UNKNOWN


def test_the_analytic_control_without_any_hand_is_unknown(
    lab: dict[str, object], store: StudioStore
) -> None:
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    view = _view(lab, store, campaign_id, lambda _folder, _raw: [])
    assert _states(view)["HYP"] == cs.UNKNOWN
    assert view["state"] == cs.UNKNOWN and view["blocking"] is True


def test_every_registered_deck_needs_its_arm_or_the_analytic_control_is_unknown(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    only_base = _hands({revs["base"]: [1] * 32 + [3] * 119 + [5] * 9})  # no hand of the P27 deck
    view = _view(lab, store, campaign_id, only_base)
    hyp = next(
        c for c in cast(list[dict[str, object]], view["controls"]) if c["type"] == "analytic"
    )
    arms = cast(list[dict[str, object]], cast(dict[str, object], hyp["details"])["arms"])
    assert len(arms) == 2  # one per registered deck hash
    assert sorted(a["state"] for a in arms) == [cs.PASS, cs.UNKNOWN]
    assert hyp["state"] == cs.UNKNOWN
    assert "registered deck" in str(hyp["reason"])


def test_a_foreign_deck_in_the_hands_is_ignored_not_counted(
    lab: dict[str, object], store: StudioStore
) -> None:
    revs = cast(dict[str, str], lab["revs"])
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)
    reader = _passing_reader(lab)

    def with_other(folder: Path, raw: Mapping[str, object]) -> list[cc.HandSample]:
        extra = [cc.HandSample(1, 0, revs["other"], ("Forest",) * 7)] * 5
        return [*reader(folder, raw), *extra]

    view = _view(lab, store, campaign_id, with_other)
    hyp = next(
        c for c in cast(list[dict[str, object]], view["controls"]) if c["type"] == "analytic"
    )
    arms = cast(list[dict[str, object]], cast(dict[str, object], hyp["details"])["arms"])
    assert {a["revision_id"] for a in arms} <= {revs["base"], revs["pos"], revs["neg"]}
    assert hyp["state"] == cs.PASS


def test_a_repeated_main_block_is_rejected_before_anything_starts(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store, gate_mode="off")
    before = (cc.campaigns_folder(folder) / campaign_id / "gate.json").read_text(encoding="utf-8")
    with pytest.raises(cc.CampaignRefused, match="more than once"):
        cc.start_main(store, folder, campaign_id, block_ids=["V38", "V38"])
    assert lab["started"] == []
    assert (cc.campaigns_folder(folder) / campaign_id / "gate.json").read_text(
        encoding="utf-8"
    ) == before


def test_cli_rejects_a_repeated_block_with_exit_2_and_starts_nothing(
    lab: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    folder = Path(str(lab["folder"]))
    revs = cast(dict[str, str], lab["revs"])
    plan_file = folder / "campaign-plan.json"
    plan_file.write_text(json.dumps(_campaign(revs, gate_mode="off")), encoding="utf-8")
    assert _cli(["create-campaign", "--plan", str(plan_file), "--register-only"], folder) == 0
    campaign_id = json.loads(capsys.readouterr().out)["campaign_id"]
    args = ["campaign-start-main", "--campaign-id", campaign_id, "--block", "V38", "--block", "V38"]
    assert _cli(args, folder) == 2
    assert "more than once" in capsys.readouterr().err
    assert lab["started"] == []


def test_the_confirmation_flag_is_not_dropped_when_the_gate_is_off(
    lab: dict[str, object], store: StudioStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store, gate_mode="off")
    monkeypatch.setattr(experiments, "current_bridge_sha", lambda _p: "e" * 64)
    with pytest.raises(experiments.StartGateRefused, match="bridge_jar_sha256"):
        cc.start_main(store, folder, campaign_id, block_ids=["V38"])  # JAR differs from the plan
    assert lab["started"] == []
    started = cc.start_main(
        store, folder, campaign_id, block_ids=["V38"], confirm_jar_deviation=True
    )
    _finish_main(folder, started)
    record = deck_series.plan_record(folder, str(started[0]["experiment_id"]))
    assert record is not None
    assert any("bridge_jar_sha256" in n for n in deck_series.recorded_deviation(record))
    snapshot = record["provenance"]["campaign"]["gate_snapshot"]
    assert snapshot["confirm_flag_given"] is True


def test_a_stale_release_marker_names_the_manual_recovery(
    lab: dict[str, object], store: StudioStore
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store, gate_mode="off")
    marker = cc.campaigns_folder(folder) / campaign_id / "release-V38.lock"
    marker.write_text("", encoding="utf-8")  # what a crash between marker and start leaves
    with pytest.raises(
        cc.CampaignRefused, match=re.escape("delete release-V38.lock by hand")
    ) as caught:
        cc.start_main(store, folder, campaign_id, block_ids=["V38"])
    assert "gate.json" in str(caught.value) and "per-process" in str(caught.value)
    assert lab["started"] == []
    marker.unlink()
    assert cc.start_main(store, folder, campaign_id, block_ids=["V38"])


def test_the_look_limit_of_the_plain_series_body_matches_the_plan_model() -> None:
    from commander_lab.studio.web import PairedSeriesBody

    field = PairedSeriesBody.model_fields["look_every_pairs"]
    limits = [m for m in field.metadata if hasattr(m, "le")]
    assert [m.le for m in limits] == [paired_comparison.MAX_BUDGET_PAIRS]
    assert experiments.ExperimentPlan.model_fields["look_every_pairs"].metadata[-1].le == (
        paired_comparison.MAX_BUDGET_PAIRS
    )


def test_the_module_documents_its_trust_limits() -> None:
    doc = " ".join((cc.__doc__ or "").split())
    assert "per-process" in doc and "not a signature" in doc and "by hand" in doc
