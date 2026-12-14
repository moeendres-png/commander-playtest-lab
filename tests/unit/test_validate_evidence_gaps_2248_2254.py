import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "validate_evidence_gaps_2248_2254",
    ROOT / "scripts/analysis/validate_evidence_gaps_2248_2254.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def row(**overrides):
    base = {
        "row_type": "cohort",
        "commander": "Tam, the Possibility",
        "source": "archidekt",
        "bracket": "B4",
        "decktype": "planeswalker_superfriends",
        "status": "sample_too_small",
        "evidence_date": "2026-12-14",
        "n": None,
        "N": 2,
    }
    base.update(overrides)
    return base


def test_missing_is_not_zero():
    assert MODULE.validate_rows([row(status="source_missing", n=0, N=None)])


def test_threshold_requires_plan_and_complete_lists():
    assert MODULE.validate_rows([row(status="recorded", N=20, threshold_qualified=True)])


def test_lift_support_and_formula():
    good = row(status="recorded", N=20, lift_A=10, lift_B=5, lift_AB=5, lift=2.0)
    assert MODULE.validate_rows([good]) == []
    weak = row(status="recorded", N=20, lift_A=10, lift_B=5, lift_AB=1, lift=0.4)
    assert MODULE.validate_rows([weak])


def test_price_guards():
    chulane = row(
        row_type="price",
        commander="Chulane, Teller of Tales",
        source="scryfall",
        bracket=None,
        decktype="ramp_landfall_card_advantage",
        status="unknown",
        N=None,
        display_price=1.0,
    )
    assert MODULE.validate_rows([chulane])
