from __future__ import annotations

import json
import os
from pathlib import Path

from jsonschema import Draft202012Validator

from commander_lab.meta_qualification import run_meta_verification, surefire_testcase_passed


def _real_tape(repo_root: Path) -> tuple[Path, dict]:
    tape_path = repo_root / "qualification/ws218-semantic-replay-tape-v1/tapes/ws218-tape-4p.json"
    return tape_path, json.loads(tape_path.read_text())


def test_real_xmage_replay_mutations_are_killed_and_runtime_gap_is_visible(
    repo_root: Path,
) -> None:
    tape_path, tape = _real_tape(repo_root)
    report = run_meta_verification(tape, source_tape=str(tape_path.relative_to(repo_root)))

    assert report["attempted"] == 7
    assert report["killed"] == 7
    assert report["survived"] == 0
    assert report["not_run"] == 1
    assert report["kill_rate"] == 1.0
    assert report["catalog_coverage"] == 7 / 8

    by_id = {row["mutation_id"]: row for row in report["results"]}
    assert by_id["MQ-HIDDEN-001"]["status"] == "NOT_RUN"
    assert by_id["MQ-HIDDEN-001"]["observed_detector"] is None
    assert all(by_id[mid]["status"] == "KILLED" for mid in by_id if mid != "MQ-HIDDEN-001")


def test_runtime_hidden_kill_completes_catalogue(repo_root: Path) -> None:
    tape_path, tape = _real_tape(repo_root)
    report = run_meta_verification(
        tape,
        source_tape=str(tape_path.relative_to(repo_root)),
        runtime_kills={"MQ-HIDDEN-001"},
    )

    assert report["attempted"] == 8
    assert report["killed"] == 8
    assert report["survived"] == 0
    assert report["not_run"] == 0
    assert report["kill_rate"] == 1.0
    assert report["catalog_coverage"] == 1.0

    hidden = next(row for row in report["results"] if row["mutation_id"] == "MQ-HIDDEN-001")
    assert hidden["status"] == "KILLED"
    assert (
        hidden["observed_detector"]
        == "XmageFullGameHiddenInformationTest#qualificationOracleKillsInjectedOpponentPrivateIdentity"
    )


def test_meta_verification_report_validates_against_schema(repo_root: Path) -> None:
    tape_path, tape = _real_tape(repo_root)
    report = run_meta_verification(tape, source_tape=str(tape_path.relative_to(repo_root)))
    schema_path = (
        repo_root
        / "qualification/protocol/meta_verification_v1/meta_verification_result_v1.schema.json"
    )
    schema = json.loads(schema_path.read_text())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(report)


def test_catalog_and_runner_denominators_match(repo_root: Path) -> None:
    catalog_path = (
        repo_root / "qualification/protocol/meta_verification_v1/rules_mutation_catalog_v1.json"
    )
    catalog = json.loads(catalog_path.read_text())
    ids = [row["id"] for row in catalog["mutations"]]
    assert len(ids) == len(set(ids)) == 8
    assert ids == [
        "MQ-LEGAL-001",
        "MQ-DECISION-001",
        "MQ-RNG-001",
        "MQ-EVENT-001",
        "MQ-OBS-001",
        "MQ-STATE-001",
        "MQ-TERMINAL-001",
        "MQ-HIDDEN-001",
    ]


_HIDDEN_CLASS = "org.commanderlab.xmage.XmageFullGameHiddenInformationTest"
_HIDDEN_TEST = "qualificationOracleKillsInjectedOpponentPrivateIdentity"


def _surefire(
    path: Path, body: str, *, name: str = _HIDDEN_TEST, classname: str = _HIDDEN_CLASS
) -> Path:
    path.write_text(
        '<?xml version="1.0"?><testsuite name="x" tests="1">'
        f'<testcase name="{name}" classname="{classname}" time="1.0">{body}</testcase>'
        "</testsuite>"
    )
    return path


def test_surefire_evidence_requires_a_clean_testcase(tmp_path: Path) -> None:
    def check(report: Path) -> bool:
        return surefire_testcase_passed(report, classname=_HIDDEN_CLASS, test_name=_HIDDEN_TEST)

    assert check(_surefire(tmp_path / "ok.xml", ""))
    assert not check(tmp_path / "missing.xml")
    assert not check(_surefire(tmp_path / "skipped.xml", "<skipped/>"))
    assert not check(_surefire(tmp_path / "failure.xml", '<failure message="m"/>'))
    assert not check(_surefire(tmp_path / "error.xml", '<error message="m"/>'))
    assert not check(_surefire(tmp_path / "renamed.xml", "", name="otherTest"))
    assert not check(_surefire(tmp_path / "otherclass.xml", "", classname="org.other.SomeTest"))
    duplicate = tmp_path / "duplicate.xml"
    case = f'<testcase name="{_HIDDEN_TEST}" classname="{_HIDDEN_CLASS}"/>'
    duplicate.write_text(f"<testsuite>{case}{case}</testsuite>")
    assert not check(duplicate)
    stale = _surefire(tmp_path / "stale.xml", "")
    os.utime(stale, (1_000_000_000, 1_000_000_000))
    assert check(stale)
    assert not surefire_testcase_passed(
        stale, classname=_HIDDEN_CLASS, test_name=_HIDDEN_TEST, not_before=1_500_000_000
    )
    garbage = tmp_path / "garbage.xml"
    garbage.write_text("not xml")
    assert not check(garbage)


def test_runtime_flag_without_surefire_evidence_fails_closed(
    repo_root: Path, tmp_path: Path
) -> None:
    import subprocess
    import sys

    def run(report: Path) -> tuple[int, dict | None, str]:
        out = tmp_path / "result.json"
        out.unlink(missing_ok=True)
        proc = subprocess.run(
            [
                sys.executable,
                str(repo_root / "scripts/run_meta_verification.py"),
                "--runtime-hidden-killed",
                "--surefire-report",
                str(report),
                "--output",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONPATH": str(repo_root / "src")},
        )
        return (
            proc.returncode,
            (json.loads(out.read_text()) if out.exists() else None),
            proc.stderr,
        )

    def assert_not_credited(report: Path) -> None:
        code, result, stderr = run(report)
        assert code == 4 and "NOT_RUN" in stderr
        assert result is not None and result["not_run"] == 1
        hidden = next(r for r in result["results"] if r["mutation_id"] == "MQ-HIDDEN-001")
        assert hidden["status"] == "NOT_RUN"

    assert_not_credited(tmp_path / "absent.xml")
    assert_not_credited(_surefire(tmp_path / "skipped.xml", "<skipped/>"))
    assert_not_credited(_surefire(tmp_path / "otherclass.xml", "", classname="org.other.T"))
    stale = _surefire(tmp_path / "stale.xml", "")
    os.utime(stale, (1_000_000_000, 1_000_000_000))
    assert_not_credited(stale)
    code, result, _ = run(_surefire(tmp_path / "ok.xml", ""))
    assert code == 0 and result is not None
    assert result["not_run"] == 0 and result["killed"] == 8
