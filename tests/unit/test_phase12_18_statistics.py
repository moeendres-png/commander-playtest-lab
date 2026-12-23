from __future__ import annotations

from commander_lab.decision_statistics import holm_adjust


def test_holm_adjustment_is_monotone_and_never_above_one() -> None:
    assert holm_adjust((0.01, 0.04, 0.20)) == (0.03, 0.08, 0.2)
    assert holm_adjust((0.6, 0.7)) == (1.0, 1.0)
