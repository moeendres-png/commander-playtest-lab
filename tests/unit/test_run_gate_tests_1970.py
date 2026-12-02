"""Unit tests for EFF-03 (#1970) authoritative Gate-(a) test wrapper."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_gate_tests as gate  # noqa: E402


def test_build_pytest_command_forces_no_testmon_and_rejects_testmon(tmp_path: Path) -> None:
    xml_path = tmp_path / "gate.xml"
    cmd = gate.build_pytest_command(
        python_exe="/usr/bin/python3",
        junit_xml=xml_path,
        extra_args=["-q", "tests/unit/test_a.py"],
    )
    assert "--no-testmon" in cmd
    assert f"--junitxml={xml_path}" in cmd
    assert cmd[-2:] == ["-q", "tests/unit/test_a.py"]

    with pytest.raises(ValueError, match="--testmon is forbidden"):
        gate.build_pytest_command(
            python_exe="/usr/bin/python3",
            junit_xml=xml_path,
            extra_args=["--testmon"],
        )


def test_evaluate_gate_run_enforces_min_tests_floor_and_exit_code(tmp_path: Path) -> None:
    xml_path = tmp_path / "gate.xml"
    xml_path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<testsuites><testsuite><testcase classname="a" name="test_1" time="0.1"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    ok_res = gate.evaluate_gate_run(returncode=0, xml_path=xml_path, min_tests=1)
    floor_fail = gate.evaluate_gate_run(returncode=0, xml_path=xml_path, min_tests=5)
    rc_fail = gate.evaluate_gate_run(returncode=1, xml_path=xml_path, min_tests=1)

    assert ok_res["ok"] is True
    assert floor_fail["ok"] is False
    assert "required minimum 5" in str(floor_fail["reason"])
    assert rc_fail["ok"] is False
    assert "exited with code 1" in str(rc_fail["reason"])


def test_cli_dry_run_and_testmon_rejection(tmp_path: Path, capsys: object) -> None:
    xml_path = tmp_path / "dry.xml"
    rc_ok = gate.main(["--dry-run", "--junit-xml", str(xml_path), "--", "-q"])
    rc_bad = gate.main(["--dry-run", "--junit-xml", str(xml_path), "--", "--testmon"])
    assert rc_ok == 0
    assert rc_bad == 2
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    first = json.loads(captured.out.strip().splitlines()[0])
    assert "--no-testmon" in first["command"]


def test_cli_ingests_junit_into_ledger_on_real_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    xml_path = tmp_path / "run.xml"
    db_path = tmp_path / "ledger.db"

    def _fake_run(cmd: list[str], check: bool = False) -> object:
        xml_path.write_text(
            '<?xml version="1.0" encoding="utf-8"?>'
            '<testsuites><testsuite><testcase classname="s" name="test_x" time="0.05"/>'
            "</testsuite></testsuites>",
            encoding="utf-8",
        )
        return type("Proc", (), {"returncode": 0})()

    monkeypatch.setattr(subprocess, "run", _fake_run)
    rc = gate.main(
        [
            "--junit-xml",
            str(xml_path),
            "--min-tests",
            "1",
            "--ledger-db",
            str(db_path),
            "--sha",
            "cafebabe",
            "--host",
            "local",
        ]
    )
    assert rc == 0
    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM test_runs WHERE commit_sha='cafebabe'"
        ).fetchone()[0]
    assert count == 1
