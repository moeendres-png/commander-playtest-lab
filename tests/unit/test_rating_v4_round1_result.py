"""The recorded result of adjustment round 1, stage P-A (Refs #2108, plan section 5 no. 3, Nachtrag 2).

Reads only committed files. The evaluation is rerun through the round wrapper on the committed
outputs and must give the committed result byte for byte; the posted SHA-256 values (hits,
classification) must match."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

import rating_v4_eval as ev  # noqa: E402

V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
IN = V4 / "pilot/r1/pilot_a_inputs"
RUN = V4 / "pilot/r1/pilot_a_run"
OUT = RUN / "auswertung"
OLD = ROOT / "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl"
REPORT = ROOT / "docs/analysis-reports/rating_v4_round1_bericht_20261205.md"

# Posted on #2108 before the evaluation (comment 7440162097: run log and hits, comment 7440163759:
# classification).
HITS_SHA256 = "474c291b4e82637f8e51f7028260cb5c7dd6133c861de87b5b79c784cb8619f0"
CLASSIFICATION_SHA256 = "2994c2409983c956a219fc2a329875375c612f3e763f8e2462390f076a056999"
FORBIDDEN = re.compile(r"claude|opus|sonnet|haiku|anthropic|gemini|gpt|moritz", re.IGNORECASE)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rw = _load("rating_v4_round_eval_round1_result", ROOT / "scripts/analysis/rating_v4_round_eval.py")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_posted_hashes_match_committed_files() -> None:
    assert _sha(RUN / "hits_pilot_a.json") == HITS_SHA256
    assert _sha(RUN / "classification_pilot_a.json") == CLASSIFICATION_SHA256
    cls = json.loads((RUN / "classification_pilot_a.json").read_text("utf-8"))
    assert cls["hits_sha256"] == HITS_SHA256
    assert cls["einstufung"] == {}  # stage 1 found no hit: nothing to classify


def test_freeze_list_matches_the_frozen_files() -> None:
    sums = ev.parse_checksums((RUN / "SHA256SUMS_freeze").read_text("utf-8"))
    files = sorted(p.name for p in (RUN / "raterdir").iterdir())
    assert len(files) == 36, "18 outputs and 18 meta files expected"
    assert sorted(sums) == files
    for name in files:
        assert sums[name] == [_sha(RUN / "raterdir" / name)], name


def test_evaluation_reruns_byte_identical_through_the_round_wrapper(tmp_path: Path) -> None:
    names = ("result_pilot_a.json", "report_pilot_a.md", "h_v4_pilot_a.jsonl", "SHA256SUMS")
    out = {n: tmp_path / n for n in names}
    code = rw.main(
        [
            "--round", "r1", "pilot",
            "--manifest", str(IN / "v4_manifest_pilot_a.json"),
            "--inputs-dir", str(IN),
            "--rater-dir", str(RUN / "raterdir"),
            "--checksums", str(RUN / "SHA256SUMS_freeze"),
            "--hits", str(RUN / "hits_pilot_a.json"),
            "--classification", str(RUN / "classification_pilot_a.json"),
            "--classification-sha256", CLASSIFICATION_SHA256,
            "--run-log", str(RUN / "run_log_pilot_a_public.json"),
            "--old-ratings", str(OLD),
            "--out", str(out[names[0]]), "--report", str(out[names[1]]),
            "--h-out", str(out[names[2]]), "--sums-out", str(out[names[3]]),
        ]
    )  # fmt: skip
    assert code == 0
    for name in names:
        assert out[name].read_bytes() == (OUT / name).read_bytes(), name


def test_recorded_decision_is_not_a_pass_and_only_s3_is_missed() -> None:
    res = json.loads((OUT / "result_pilot_a.json").read_text("utf-8"))
    dec = res["entscheidung"]
    assert dec["pilot_bestanden"] is False
    assert dec["stufe_a"]["sperren"] == []
    assert dec["stufe_a"]["verfehlt"] == ["S3"]
    assert dec["stufe_a"]["unbekannt"] == []
    assert dec["stufe_a"]["muss"] == {
        "FM": "erfuellt", "K1": "erfuellt", "S1": "erfuellt", "S2a": "erfuellt", "S2b": "erfuellt",
        "S3": "verfehlt", "S5": "erfuellt", "S6": "erfuellt", "S8": "erfuellt", "S9": "erfuellt",
    }  # fmt: skip
    assert res["verweis_treffer"]["n"] == 0
    s3 = res["stufe_a"]["gates"]["S3"]["paare"]
    assert [k for k, v in s3.items() if v["verfehlt"]] == ["A-B"]


def test_run_log_has_no_deviation_and_marks_exactly_the_restarted_wave() -> None:
    log = json.loads((RUN / "run_log_pilot_a_public.json").read_text("utf-8"))
    assert log["a8_abweichungen"] == []
    assert len(log["instanzen"]) == 18
    assert all(v["modell_id"].startswith("stufe-") for v in log["instanzen"].values())
    restarted = set()
    for path in sorted((RUN / "raterdir").glob("v4_meta_*.json")):
        meta = json.loads(path.read_text("utf-8"))
        if meta["frisch_wiederholt"]:
            restarted.add(path.stem.removeprefix("v4_meta_"))
        assert meta["guard_verstoss"] is False
        assert meta["werkzeuge"] <= 12
    assert restarted == {f"B_{k}" for k in range(1, 7)}


def test_no_model_name_or_owner_name_in_committed_run_files_and_report() -> None:
    files = [p for p in RUN.rglob("*") if p.is_file()]
    assert len(files) == 44, "round 1 run files missing"
    for path in [*files, REPORT]:
        hit = FORBIDDEN.search(path.read_text("utf-8"))
        assert hit is None, f"{path.name}: {hit and hit.group(0)}"


def test_report_states_the_decision_the_limits_and_the_erratum() -> None:
    text = REPORT.read_text("utf-8")
    for needle in (
        "nicht bestanden",
        "Anpassungsrunde 1 von höchstens 2",
        "FM2 wurde nicht geprüft",
        "Erratum zu `rating_v4_phase1_bestand_20261204.md`",
        "S3",
        "0,912",
    ):
        assert needle in text, needle
