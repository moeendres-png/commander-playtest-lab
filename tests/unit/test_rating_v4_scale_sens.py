"""The scale sensitivity of H_v4 reported for the first stage P-A and for adjustment round 1
(Refs #2108): report only, no gate. The committed numbers are recomputed from the frozen outputs
through the evaluator's own placement and must match byte for byte."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
OLD = ROOT / "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl"
SENS = V4 / "pilot/scale_sens"

CASES = {
    "r0": ("pilot", "erste_runde_pilot_a.json", "9c18aae8f4d234c9f21f94e6e52c0e90eea7b32f4f8418d1ff2a09db3cebb46d"),
    "r1": ("pilot/r1", "runde1_pilot_a.json", "2994c2409983c956a219fc2a329875375c612f3e763f8e2462390f076a056999"),
}  # fmt: skip


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ss = _load("rating_v4_scale_sens_under_test", ROOT / "scripts/analysis/rating_v4_scale_sens.py")


@pytest.mark.parametrize("rnd", sorted(CASES))
@pytest.mark.parametrize("split_evaluator", [False, True])
def test_committed_sensitivity_is_recomputed_byte_identical(
    rnd: str, split_evaluator: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = ss
    if split_evaluator:
        # A previous test can replace the canonical import while the already-loaded
        # round wrapper still holds the original evaluator object (Refs #2159).
        duplicate = ModuleType("rating_v4_eval")
        duplicate.__dict__.update(vars(ss.rw.ev))
        monkeypatch.setitem(sys.modules, "rating_v4_eval", duplicate)
        monkeypatch.setattr(sys, "path", list(sys.path))
        report_name = "rating_v4_scale_sens_split_evaluator_test"
        monkeypatch.setitem(sys.modules, report_name, ss)
        report = _load(report_name, ROOT / "scripts/analysis/rating_v4_scale_sens.py")
        assert report.rw.ev is not duplicate
    base, name, cls_sha = CASES[rnd]
    inputs = V4 / base / "pilot_a_inputs"
    run = V4 / base / "pilot_a_run"
    out = tmp_path / name
    code = report.main(
        [
            "--sens-out", str(out), "--round", rnd, "pilot",
            "--manifest", str(inputs / "v4_manifest_pilot_a.json"),
            "--inputs-dir", str(inputs),
            "--rater-dir", str(run / "raterdir"),
            "--checksums", str(run / "SHA256SUMS_freeze"),
            "--hits", str(run / "hits_pilot_a.json"),
            "--classification", str(run / "classification_pilot_a.json"),
            "--classification-sha256", cls_sha,
            "--run-log", str(run / "run_log_pilot_a_public.json"),
            "--old-ratings", str(OLD),
            "--out", str(tmp_path / "result.json"), "--report", str(tmp_path / "report.md"),
            "--h-out", str(tmp_path / "h.jsonl"), "--sums-out", str(tmp_path / "SHA256SUMS"),
        ]
    )  # fmt: skip
    assert code == 0
    assert out.read_bytes() == (SENS / name).read_bytes()


def test_reported_figures_are_the_committed_ones() -> None:
    first = json.loads((SENS / CASES["r0"][1]).read_text("utf-8"))
    one = json.loads((SENS / CASES["r1"][1]).read_text("utf-8"))
    for d in (first, one):
        assert d["n_karten"] == 89
        assert set(d["sd_h_v4"]) == {"A", "B", "C"}
    assert [one["sd_h_v4"][r]["pop"] for r in "ABC"] == [16.52, 16.61, 14.47]
    assert [one["sd_h_v4"][r]["sample"] for r in "ABC"] == [16.62, 16.7, 14.55]
    assert [one["sd_h_frei"][r]["pop"] for r in "ABC"] == [19.5, 20.62, 15.15]
    assert [one["paare"][p]["anteil_skaliert"] for p in ("A-B", "A-C", "B-C")] == [
        0.034,
        0.067,
        0.09,
    ]
    assert [first["paare"][p]["anteil_skaliert"] for p in ("A-B", "A-C", "B-C")] == [
        0.022,
        0.157,
        0.157,
    ]
    assert (first["mittel_anteil_skaliert"], one["mittel_anteil_skaliert"]) == (0.112, 0.064)
    # at the plan's absolute threshold the shares are the S2a values of the gate
    assert [one["paare"][p]["grosse_spruenge_15"] for p in ("A-B", "A-C", "B-C")] == [0, 5, 8]
