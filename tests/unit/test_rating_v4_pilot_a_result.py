"""The recorded result of the v4 pilot stage P-A (Refs #2108, plan section 5 and 13 step 3).

Reads only committed files. The evaluation is rerun on the committed outputs and must give the
committed result byte for byte; the posted SHA-256 values (hits, classification) must match."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

import rating_v4_eval as ev  # noqa: E402

V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
IN = V4 / "pilot/pilot_a_inputs"
RUN = V4 / "pilot/pilot_a_run"
OUT = RUN / "auswertung"
OLD = ROOT / "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl"

# Posted on #2108 before the evaluation (comment 7436126807: hits, comment 7436132420: classification).
HITS_SHA256 = "7f5eb819f21b3f502f67980f3871e2e206e1c05903546fdf6bb3fc7d30af05e0"
CLASSIFICATION_SHA256 = "9c18aae8f4d234c9f21f94e6e52c0e90eea7b32f4f8418d1ff2a09db3cebb46d"
FORBIDDEN = re.compile(r"claude|opus|sonnet|haiku|anthropic|gemini|gpt|moritz", re.IGNORECASE)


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
    assert files, "no frozen file committed"
    assert sorted(sums) == files
    for name in files:
        assert sums[name] == [_sha(RUN / "raterdir" / name)], name


def test_evaluation_reruns_byte_identical(tmp_path: Path) -> None:
    out = {
        n: tmp_path / n
        for n in ("result_pilot_a.json", "report_pilot_a.md", "h_v4_pilot_a.jsonl", "SHA256SUMS")
    }
    code = ev.main(
        [
            "pilot",
            "--manifest", str(IN / "v4_manifest_pilot_a.json"),
            "--inputs-dir", str(IN),
            "--rater-dir", str(RUN / "raterdir"),
            "--checksums", str(RUN / "SHA256SUMS_freeze"),
            "--hits", str(RUN / "hits_pilot_a.json"),
            "--classification", str(RUN / "classification_pilot_a.json"),
            "--classification-sha256", CLASSIFICATION_SHA256,
            "--run-log", str(RUN / "run_log_pilot_a_public.json"),
            "--old-ratings", str(OLD),
            "--out", str(out["result_pilot_a.json"]),
            "--report", str(out["report_pilot_a.md"]),
            "--h-out", str(out["h_v4_pilot_a.jsonl"]),
            "--sums-out", str(out["SHA256SUMS"]),
        ]
    )  # fmt: skip
    assert code == 0
    for name, path in out.items():
        assert path.read_bytes() == (OUT / name).read_bytes(), name


def test_recorded_decision_is_not_a_pass() -> None:
    res = json.loads((OUT / "result_pilot_a.json").read_text("utf-8"))
    dec = res["entscheidung"]
    assert dec["pilot_bestanden"] is False
    assert dec["stufe_a"]["sperren"] == ["A8"]
    assert dec["stufe_a"]["verfehlt"] == ["S1", "S2a", "S2b", "S3"]
    assert dec["stufe_a"]["unbekannt"] == []
    assert res["verweis_treffer"]["n"] == 0


def test_no_model_name_or_owner_name_in_committed_run_files() -> None:
    files = [p for p in RUN.rglob("*") if p.is_file()]
    assert len(files) >= 40, "pilot run files missing"
    for path in files:
        hit = FORBIDDEN.search(path.read_text("utf-8"))
        assert hit is None, f"{path.name}: {hit and hit.group(0)}"
    log = json.loads((RUN / "run_log_pilot_a_public.json").read_text("utf-8"))
    assert len(log["instanzen"]) == 18
    assert all(v["modell_id"].startswith("stufe-") for v in log["instanzen"].values())
