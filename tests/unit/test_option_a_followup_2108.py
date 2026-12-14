"""Synthetic escalation checks only. Refs #2108."""

import pytest
from scripts.analysis.option_a_followup_2108 import escalation

PLAIN = (50, 50, 50, False, False, False)


def run(a=PLAIN, b=PLAIN, systematic=False, custody=True):
    return escalation(
        dict(zip("abcdef", [a, b] + [PLAIN] * 4, strict=True)),
        custody_verified=custody,
        systematic=systematic,
    )


def test_boundaries_and_disputes():
    assert run()["status"] == "NO_TRIGGER"
    assert run((50, 40, 60, False, False, False))["status"] == "ADJUDICATE"
    assert run((65, 65, 70, True, False, False))["crosses"] == 1
    assert run((75, 80, 75, False, False, False))["crosses"] == 1
    assert run((65, 80, 75, True, True, False))["distinct_flagged"] == 1
    assert run((50, 50, 50, False, True, False))["status"] == "ADJUDICATE"
    assert run((50, 50, 50, False, False, True))["status"] == "HOLD"
    assert (
        run((50, 35, 50, False, False, False), (50, 45, 65, False, False, False))["status"]
        == "HOLD"
    )
    assert run(systematic=True)["status"] == "HOLD"


@pytest.mark.parametrize(
    "bad",
    [
        (50, 100, True, True, False, False),
        (70, 65, 70, True, False, False),
        (50, 50, 50, False, None, False),
        (25, 53, 55, True, False, False),
        (25, 105, 55, True, False, False),
        (),
    ],
)
def test_reject_bad_row(bad):
    with pytest.raises(ValueError):
        run(bad)


def test_reject_missing_attestation_or_incomplete_cell():
    with pytest.raises(ValueError):
        run(custody=1)
    with pytest.raises(ValueError):
        run(systematic=1)
    with pytest.raises(ValueError):
        escalation({}, custody_verified=True, systematic=False)
