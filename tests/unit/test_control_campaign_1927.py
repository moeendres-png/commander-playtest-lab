"""#1927 phase 2a: control campaign (model, registration, gate, persistence, CLI).

Fake boundary only: the paired series runs with ``play_override`` (synthetic exposures from a
policy per control) and the hands come from an injected reader. Real-engine control runs are
NOT_RUN here; nothing in this file measures the engine or proves a pilot property.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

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

    def start(*args: object, **kwargs: object) -> paired_series.PairedSeriesJob:
        variant = str(kwargs["variant_revision_id"])
        started.append(variant)
        kwargs["play_override"] = _player(POLICIES[tags.get(variant, "better")])
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(manager, "start_series", start)
    return {"folder": tmp_path, "revs": revs, "tags": tags, "started": started}


def _player(policy: Callable[[int, int], bool]) -> paired_comparison.PairPlayer:
    def play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        wins = _base_win(seed, seat) if arm == "base" else policy(seed, seat)
        winners = [seat] if wins else [(seat + 1) % 4]
        return {
            "exposure": {
                "game_id": f"ctl-{arm}-{seed}-{seat}",
                "seed": seed,
                "engine_commit": "5bd29ab6f318",
                "pilot": "GenericCommanderPilot 1.0.0",
                "decision_policy": "xmage-full-game-policy-1.0.0",
                "winner_seats": winners,
                "seats": [
                    {
                        "seat": s,
                        "deck_id": f"deck--{arm}" if s == seat else f"opp-{s}",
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
