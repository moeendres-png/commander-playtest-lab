import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "validate_evidence_gaps_2248_2254",
    ROOT / "scripts/analysis/validate_evidence_gaps_2248_2254.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
ORACLE = "00000000-0000-4000-8000-000000000001"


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
        "oracle_id": None,
        "stable_id": "archidekt-b4-cohort",
        "source_url": "https://example.invalid/cohort",
        "metric": None,
        "pooled": False,
        "strength_claim": False,
        "threshold_qualified": False,
        "primary_plan_evidence": False,
        "complete_lists": False,
        "dedupe_evidence": False,
        "independent_attestation": False,
    }
    base.update(overrides)
    return base


def admitted(**overrides):
    base = row(
        status="recorded",
        N=20,
        primary_plan_evidence=True,
        complete_lists=True,
        dedupe_evidence=True,
        independent_attestation=True,
    )
    base.update(overrides)
    return base


def test_empty_register_rejected():
    assert MODULE.validate_rows([])


def test_missing_is_not_zero():
    assert MODULE.validate_rows([row(status="source_missing", n=0, N=None)])
    assert MODULE.validate_rows([row(status="unknown", n=0, N=20)])
    assert MODULE.validate_rows([row(status="source_missing", n=None, N=6)])
    assert MODULE.validate_rows([row(status="measured_zero", n=0, N=None)])
    assert MODULE.validate_rows([row(status="measured_zero", n=0, N=20)]) == []


def test_threshold_requires_every_gate():
    assert MODULE.validate_rows([admitted(threshold_qualified=True)]) == []
    assert MODULE.validate_rows([row(status="recorded", N=20, threshold_qualified=True)])
    assert MODULE.validate_rows([admitted(threshold_qualified=True, status="excluded")])
    assert MODULE.validate_rows([admitted(threshold_qualified=True, source="playgroup")])
    assert MODULE.validate_rows([admitted(threshold_qualified=True, dedupe_evidence=False)])
    assert MODULE.validate_rows([admitted(threshold_qualified=True, independent_attestation=False)])
    assert MODULE.validate_rows([admitted(threshold_qualified=True, row_type="deck")])


def test_card_admission_requires_n_at_least_two():
    card = admitted(
        row_type="card_evidence_summary",
        metric="inclusion",
        oracle_id=ORACLE,
        n=2,
        card_level_rows_admitted=True,
    )
    assert MODULE.validate_rows([card]) == []
    assert MODULE.validate_rows([dict(card, n=1)])
    assert MODULE.validate_rows([dict(card, oracle_id=None)])
    assert MODULE.validate_rows([admitted(n=1, contribution_applied=True)])


def test_lift_support_bounds_and_formula():
    good = admitted(lift_A=10, lift_B=5, lift_AB=5, lift=2.0, lift_cohort_id="archidekt-b4-cohort")
    assert MODULE.validate_rows([good]) == []
    assert MODULE.validate_rows([dict(good, lift_AB=1, lift=0.4)])
    assert MODULE.validate_rows([dict(good, lift_A=4, lift_AB=5, lift=5.0)])
    assert MODULE.validate_rows([dict(good, lift_A=25, lift=0.8)])
    assert MODULE.validate_rows([dict(good, lift_cohort_id=None)])
    assert MODULE.validate_rows([dict(good, dedupe_evidence=False)])


def test_duplicate_marking():
    deck = row(row_type="deck", status="unknown", N=None, stable_id="1", content_hash_prefix="abc")
    copy_row = row(
        row_type="deck", source="edhrec", status="duplicate", N=None, stable_id="2",
        content_hash_prefix="abc", duplicate_group="abc",
    )
    assert MODULE.validate_rows([deck, copy_row]) == []
    assert MODULE.validate_rows([deck, dict(copy_row, status="unknown")])
    assert MODULE.validate_rows([dict(copy_row, duplicate_group=None)])
    assert MODULE.validate_rows([deck, dict(deck, metric="other")])


def test_pooled_and_strength_rejected():
    assert MODULE.validate_rows([row(pooled=True)])
    assert MODULE.validate_rows([row(strength_claim=True)])


def test_price_guards():
    chulane = row(
        row_type="price",
        commander="Chulane, Teller of Tales",
        source="scryfall",
        bracket=None,
        decktype="ramp_landfall_card_advantage_nonprimary_loop",
        status="unknown",
        N=None,
        display_price=None,
        display_amount=None,
        budget_highlight=False,
        dedupe_basis="oracle_id",
    )
    assert MODULE.validate_rows([chulane]) == []
    assert MODULE.validate_rows([dict(chulane, display_price=1.0)])
    assert MODULE.validate_rows([dict(chulane, display_amount=5, native_amount_eur=5, budget_highlight=True)])
    tam_native = dict(chulane, commander="Tam, the Possibility", source="cardmarket", native_amount_eur=5)
    assert MODULE.validate_rows([tam_native])
    assert MODULE.validate_rows([dict(tam_native, native_amount_eur=None, display_amount=0)])


def test_manifest_completeness():
    manifest_path = ROOT / "docs/analysis-reports/evidence-gaps-2248-2254-20261214/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(manifest, manifest_path.parent) == []
    broken = copy.deepcopy(manifest)
    broken["files"] = broken["files"][:-1]
    assert MODULE.validate_manifest(broken, manifest_path.parent)
    broken = copy.deepcopy(manifest)
    broken["activation"] = True
    assert MODULE.validate_manifest(broken, manifest_path.parent)
    broken = copy.deepcopy(manifest)
    broken["sources"] = [s for s in broken["sources"] if s["id"] != "edhtuner_chulane"]
    assert MODULE.validate_manifest(broken, manifest_path.parent)
