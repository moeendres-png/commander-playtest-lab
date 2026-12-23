from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_p5_holdout_is_sealed_and_untouched() -> None:
    data = (ROOT / "data/evals/holdout/J_P5_OPTIMIZER_HOLDOUT_v1.json").read_bytes()
    import hashlib

    assert (
        hashlib.sha256(data).hexdigest()
        == "b75e8622097221b00ad51322e2ad13fe5158cfd8647e92d2cb21a0d65b447203"
    )
    payload = json.loads(data)
    assert payload["status"] == "sealed_untouched"
    assert payload["outcomes_evaluated_at_seal"] is False
    assert payload["scenario_count"] == 24


def test_current_challenge_set_preserves_classes_and_truth_boundary() -> None:
    payload = json.loads(
        (ROOT / "data/evals/golden/J_P5_OPTIMIZER_CHALLENGE_SET_v1.json").read_text()
    )
    assert {row["class"] for row in payload["variants"]} == {"good", "neutral", "bad"}
    assert payload["evidence_boundary"] == "structural_model_estimates"
    assert payload["canonical_mutation_allowed"] is False
    assert {row["deck_id"] for row in payload["variants"]} == {"rogshai/current"}
