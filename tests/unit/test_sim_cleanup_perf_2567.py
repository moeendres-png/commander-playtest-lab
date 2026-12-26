"""Tests for PR 2D cleanup and redundant-read removal (Refs #2567, #2564)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from commander_lab.studio import card_outcomes, control_campaign, deck_series, simulations
from commander_lab.studio.store import StudioStore
from tests.unit.test_control_campaign_1927 import _register, _run_controls, lab, store

__all__ = ["lab", "store"]

pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")


def test_wilson_unrounded_delegates_to_shared_implementation() -> None:
    assert simulations.wilson_interval_unrounded(0, 0) == (0.0, 0.0)
    assert card_outcomes.wilson_unrounded(0, 0) == (0.0, 0.0)
    for wins, total in ((-3, 10), (0, 10), (3, 10), (10, 10), (15, 10), (7.5, 25)):
        unrounded = simulations.wilson_interval_unrounded(wins, total)
        assert card_outcomes.wilson_unrounded(wins, total) == unrounded
        rounded = simulations.wilson_score_interval(wins, total)
        assert rounded == (round(unrounded[0], 4), round(unrounded[1], 4))
    unrounded_99 = simulations.wilson_interval_unrounded(3, 10, confidence=0.99)
    assert simulations.wilson_score_interval(3, 10, confidence=0.99) == (
        round(unrounded_99[0], 4),
        round(unrounded_99[1], 4),
    )


def test_control_campaign_loads_exposures_once_per_gate_evaluation(
    lab: dict[str, object], store: StudioStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path(str(lab["folder"]))
    campaign_id = _register(lab, store)
    _run_controls(lab, store, campaign_id)

    calls = 0

    def counting_load_exposures(_games_dir: Path) -> dict[str, object]:
        nonlocal calls
        calls += 1
        return {"exposures": []}

    monkeypatch.setattr(card_outcomes, "load_exposures", counting_load_exposures)
    control_campaign.evaluate_gate(store, folder, campaign_id)
    assert calls == 1


def test_deck_series_reads_plan_record_once_per_entry_and_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store_obj = StudioStore.open(tmp_path)
    try:
        plan_sha = "a" * 64
        with store_obj.connection as db:
            db.execute(
                "INSERT INTO experiment(experiment_id, deck_id, question, question_kind, "
                "purpose, base_revision_id, plan_sha, table_hash, first_seed, last_seed, "
                "series_id, decision, status, created_at) "
                "VALUES ('exp-cache', 'chulane', 'q', 'single_swap', 'exploration', "
                "'rev-a', ?, 'th-1', 1, 2, NULL, 'open', 'active', '2026-01-01')",
                (plan_sha,),
            )
            db.execute(
                "INSERT INTO experiment_arm(experiment_id, role, revision_id, deck_hash) "
                "VALUES ('exp-cache', 'base', 'rev-a', ?)",
                ("b" * 64,),
            )
        row = store_obj.connection.execute(
            f"{deck_series.EXPERIMENT_SELECT} WHERE e.experiment_id = 'exp-cache'"
        ).fetchone()
        assert isinstance(row, sqlite3.Row)

        plan_payload: dict[str, object] = {
            "plan_sha": plan_sha,
            "plan": {"budget_pairs": 10},
            "resolved": {"seeds": [1, 2]},
            "provenance": {"fingerprint_deviation": ["note-1"]},
        }
        calls = 0

        def counting_plan_record(_folder: str | Path, _exp_id: str) -> dict[str, object]:
            nonlocal calls
            calls += 1
            return json.loads(json.dumps(plan_payload))

        monkeypatch.setattr(deck_series, "plan_record", counting_plan_record)

        entry = deck_series.entry_for_experiment(tmp_path, row, store=store_obj)
        assert entry["experiment"] is not None
        assert calls == 1

        calls = 0
        detail = deck_series.experiment_detail(store_obj, tmp_path, "exp-cache")
        assert detail is not None
        assert calls == 1

        # Missing plan (plan_record -> None) must still be read only once (_UNSET vs None)
        missing_calls = 0

        def missing_plan_record(_folder: str | Path, _exp_id: str) -> None:
            nonlocal missing_calls
            missing_calls += 1
            return None

        monkeypatch.setattr(deck_series, "plan_record", missing_plan_record)
        assert deck_series.entry_for_experiment(tmp_path, row, store=store_obj) is not None
        assert missing_calls == 1
        missing_calls = 0
        assert deck_series.experiment_detail(store_obj, tmp_path, "exp-cache") is not None
        assert missing_calls == 1
    finally:
        store_obj.close()
