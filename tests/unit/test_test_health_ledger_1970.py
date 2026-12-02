"""Unit tests for EFF-04 (#1970) JUnit->SQLite flake telemetry ledger & quarantine SLA."""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import test_health_ledger as ledger  # noqa: E402


def _write_junit(path: Path, cases: list[tuple[str, str, str, str]]) -> None:
    parts = ['<?xml version="1.0" encoding="utf-8"?>', "<testsuites><testsuite>"]
    for classname, name, outcome, secs in cases:
        parts.append(f'<testcase classname="{classname}" name="{name}" time="{secs}">')
        if outcome == "failed":
            parts.append('<failure message="boom">assert False</failure>')
        elif outcome == "error":
            parts.append('<error message="err">RuntimeError</error>')
        elif outcome == "skipped":
            parts.append('<skipped message="skip"/>')
        parts.append("</testcase>")
    parts.append("</testsuite></testsuites>")
    path.write_text("\n".join(parts), encoding="utf-8")


def test_ingest_junit_xml_records_all_outcomes(tmp_path: Path) -> None:
    db_path = tmp_path / "health.db"
    xml_path = tmp_path / "junit.xml"
    _write_junit(
        xml_path,
        [
            ("tests.unit.test_a", "test_ok", "passed", "0.125"),
            ("tests.unit.test_a", "test_fail", "failed", "0.500"),
            ("tests.unit.test_a", "test_err", "error", "0.050"),
            ("tests.unit.test_a", "test_skip", "skipped", "0.000"),
        ],
    )
    inserted = ledger.ingest_junit_xml(
        db_path,
        xml_path,
        commit_sha="abc123",
        host="runner-1",
        recorded_at="2026-12-01T10:00:00+00:00",
    )
    assert inserted == 4
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT test_id, outcome, duration_ms, host FROM test_runs ORDER BY id"
        ).fetchall()
    assert rows == [
        ("tests.unit.test_a::test_ok", "passed", 125.0, "runner-1"),
        ("tests.unit.test_a::test_fail", "failed", 500.0, "runner-1"),
        ("tests.unit.test_a::test_err", "error", 50.0, "runner-1"),
        ("tests.unit.test_a::test_skip", "skipped", 0.0, "runner-1"),
    ]


def test_compute_flaky_tests_detects_same_sha_flip_and_ignores_cross_sha_and_old_runs(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "health.db"
    xml_pass = tmp_path / "pass.xml"
    xml_fail = tmp_path / "fail.xml"
    xml_old_pass = tmp_path / "old_pass.xml"
    xml_old_fail = tmp_path / "old_fail.xml"
    _write_junit(
        xml_pass,
        [
            ("suite", "test_flaky", "passed", "0.1"),
            ("suite", "test_cross_sha", "passed", "0.1"),
        ],
    )
    _write_junit(
        xml_fail,
        [
            ("suite", "test_flaky", "failed", "0.1"),
        ],
    )
    _write_junit(xml_old_pass, [("suite", "test_old_flaky", "passed", "0.1")])
    _write_junit(xml_old_fail, [("suite", "test_old_flaky", "error", "0.1")])
    _write_junit(tmp_path / "cross_fail.xml", [("suite", "test_cross_sha", "failed", "0.1")])

    ledger.ingest_junit_xml(
        db_path, xml_pass, commit_sha="sha-1", host="ci", recorded_at="2026-12-01T00:00:00+00:00"
    )
    ledger.ingest_junit_xml(
        db_path, xml_fail, commit_sha="sha-1", host="ci", recorded_at="2026-12-01T01:00:00+00:00"
    )
    ledger.ingest_junit_xml(
        db_path,
        tmp_path / "cross_fail.xml",
        commit_sha="sha-2",
        host="ci",
        recorded_at="2026-12-01T02:00:00+00:00",
    )
    # Outside 14-day window relative to 2026-12-02:
    ledger.ingest_junit_xml(
        db_path,
        xml_old_pass,
        commit_sha="sha-old",
        host="ci",
        recorded_at="2026-11-01T00:00:00+00:00",
    )
    ledger.ingest_junit_xml(
        db_path,
        xml_old_fail,
        commit_sha="sha-old",
        host="ci",
        recorded_at="2026-11-01T01:00:00+00:00",
    )

    report = ledger.compute_flaky_tests(
        db_path, window_days=14, now=datetime(2026, 12, 2, tzinfo=UTC)
    )
    assert report["flaky_count"] == 1
    assert report["distinct_tests"] == 2
    flaky_list = report["flaky_tests"]
    assert isinstance(flaky_list, list)
    assert flaky_list[0]["test_id"] == "suite::test_flaky"
    assert flaky_list[0]["flaky_commits"] == ["sha-1"]


def test_quarantine_sla_passes_on_clean_and_fresh_within_budget(tmp_path: Path) -> None:
    lines = ["import pytest", ""]
    for i in range(99):
        lines.append(f"def test_ok_{i}():\n    assert True\n")
    lines.append(
        '@pytest.mark.quarantine(issue="#1970", date="2026-11-25")\n'
        "def test_q_fresh():\n    assert True\n"
    )
    (tmp_path / "test_sample.py").write_text("\n".join(lines), encoding="utf-8")

    res = ledger.check_quarantine_sla(tmp_path, today=date(2026, 12, 2))
    assert res["ok"] is True
    assert res["total_tests"] == 100
    assert res["quarantined_count"] == 1
    assert res["violations"] == []


def test_quarantine_sla_fails_closed_on_expired_missing_metadata_and_ratio_breach(
    tmp_path: Path,
) -> None:
    (tmp_path / "test_bad.py").write_text(
        "import pytest\n\n"
        '@pytest.mark.quarantine(issue="#1970", date="2026-11-01")\n'
        "def test_expired():\n    assert True\n\n"
        "@pytest.mark.quarantine\n"
        "def test_missing_meta():\n    assert True\n\n"
        "def test_normal():\n    assert True\n",
        encoding="utf-8",
    )
    res = ledger.check_quarantine_sla(tmp_path, today=date(2026, 12, 2))
    assert res["ok"] is False
    violations = res["violations"]
    assert isinstance(violations, list)
    joined = "\n".join(str(v) for v in violations)
    assert "exceeds 14d SLA" in joined
    assert "missing issue or YYYY-MM-DD date metadata" in joined
    assert "exceeds 0.0100" in joined


def test_cli_subcommands_ingest_report_and_check_quarantine(tmp_path: Path, capsys: object) -> None:
    db_path = tmp_path / "cli.db"
    xml_path = tmp_path / "cli.xml"
    _write_junit(xml_path, [("s", "test_one", "passed", "0.2")])
    tests_dir = tmp_path / "suite"
    tests_dir.mkdir()
    (tests_dir / "test_clean.py").write_text(
        "def test_clean():\n    assert True\n", encoding="utf-8"
    )

    rc_ingest = ledger.main(
        ["ingest", "--db", str(db_path), "--xml", str(xml_path), "--sha", "deadbeef"]
    )
    rc_report = ledger.main(["report", "--db", str(db_path), "--window-days", "14"])
    rc_quar = ledger.main(["check-quarantine", "--tests-root", str(tests_dir)])

    assert rc_ingest == 0
    assert rc_report == 0
    assert rc_quar == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    last_json = json.loads(captured.out.strip().splitlines()[-1])
    assert last_json["ok"] is True


def test_repo_tests_currently_pass_quarantine_sla() -> None:
    res = ledger.check_quarantine_sla(ROOT / "tests")
    assert res["ok"] is True
    assert res["quarantined_count"] == 0
