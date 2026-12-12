"""Portable V2 archive verification against public, immutable diagnostic data."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from scripts.analysis import rating_v2_verify as verifier

ARCHIVE = Path(__file__).resolve().parents[2] / "data/card_understanding/v2_provisional_2026-12-12"
TAM = "tam-provisional-v2.jsonl"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    path = tmp_path / "archive"
    shutil.copytree(ARCHIVE, path)
    return path


def _rehash(path: Path, changed: str | None = None) -> str:
    manifest_path = path / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if changed:
        data = (path / changed).read_bytes()
        manifest["files"][changed]["sha256"] = _digest(data)
        manifest["files"][changed]["bytes"] = len(data)
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    sums = path / "SHA256SUMS"
    lines = []
    for line in sums.read_text(encoding="utf-8").splitlines():
        _, name = line.split("  ", 1)
        lines.append(f"{_digest((path / name).read_bytes())}  {name}")
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return _digest(manifest_path.read_bytes())


def _change_row(path: Path, predicate, mutate) -> None:
    file = path / TAM
    lines = file.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        row = json.loads(line)
        if predicate(row):
            mutate(row)
            lines[i] = json.dumps(row, ensure_ascii=False)
            break
    else:
        pytest.fail("synthetic mutation target absent")
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _failure_code(path: Path, pin: str | None = None) -> str:
    with pytest.raises(verifier.VerificationError) as error:
        if pin is None:
            verifier.verify(path)
        else:
            verifier.verify(path, expected_manifest_sha256=pin)
    return error.value.code


def test_published_archive_is_diagnostic_and_never_a_release() -> None:
    result = verifier.verify(ARCHIVE)
    assert result["production_release"] == "BLOCKED"
    assert result["pilot"]["raw_sessions_verified"] is False
    assert {
        key: result["coverage"][key]
        for key in ("total_rows", "rated", "hold", "distinct_oracle_ids")
    } == {"total_rows": 7978, "rated": 7971, "hold": 7, "distinct_oracle_ids": 7163}


def test_pin_and_payload_digest_fail_closed(archive: Path) -> None:
    assert _failure_code(archive, "0" * 64) == "manifest_digest"
    with (archive / TAM).open("ab") as output:
        output.write(b" ")
    assert _failure_code(archive) == "file_digest"


@pytest.mark.parametrize(
    ("deck", "components", "expected"),
    [
        ("tam", {"K1": 5, "K2": 0, "K3": 0, "K4": 0}, 5),
        ("chulane", {"K1": 50, "K2": 0, "K3": 0, "K4": 0}, 25),
        ("tam", {"K1": 0, "K2": 0, "K3": -40, "K4": 0}, 0),
        ("chulane", {"K1": 100, "K2": 100, "K3": 40, "K4": 100}, 100),
    ],
)
def test_formula_uses_exact_half_up_grid_and_clamps(deck, components, expected):
    assert verifier.formula_score(deck, components) == expected


@pytest.mark.parametrize("bad", [True, None, 2, 101, -5, 5.0])
def test_formula_rejects_malformed_or_off_grid_component(bad):
    with pytest.raises(verifier.VerificationError) as error:
        verifier.formula_score("tam", {"K1": bad, "K2": 0, "K3": 0, "K4": 0})
    assert error.value.code == "score_input"


def test_rehashed_wrong_formula_is_not_trusted(archive: Path) -> None:
    _change_row(archive, lambda row: row["status"] == "RATED", lambda row: row.update(H=100))
    assert _failure_code(archive, _rehash(archive, TAM)) == "score_arithmetic"


def test_hold_is_unknown_not_zero_even_with_matching_hashes(archive: Path) -> None:
    _change_row(archive, lambda row: row["status"] == "HOLD_RULES", lambda row: row.update(H=0))
    assert _failure_code(archive, _rehash(archive, TAM)) == "schema"


def test_rehashed_duplicate_identity_is_refused(archive: Path) -> None:
    file = archive / TAM
    lines = file.read_text(encoding="utf-8").splitlines()
    first, second = json.loads(lines[0]), json.loads(lines[1])
    second["oracle_id"] = first["oracle_id"]
    lines[1] = json.dumps(second, ensure_ascii=False)
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert _failure_code(archive, _rehash(archive, TAM)) == "identity"


def test_rehashed_contradictory_manifest_count_is_refused(archive: Path) -> None:
    file = archive / "manifest.json"
    manifest = json.loads(file.read_bytes())
    manifest["counts"]["total"]["hold"] = 0
    file.write_text(json.dumps(manifest), encoding="utf-8")
    assert _failure_code(archive, _rehash(archive)) == "coverage"
