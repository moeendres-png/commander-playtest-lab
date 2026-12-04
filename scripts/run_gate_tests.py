#!/usr/bin/env python3
"""Test wrapper enforcing --no-testmon and a minimum test count (EFF-03, #1970).

Not wired into any workflow: run it by hand. #1970 was closed as not planned on 2026-12-03, and
this wrapper is not one of the required checks (`quality`, `security`, `infrastructure`).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import test_health_ledger as ledger

DEFAULT_MIN_TESTS = 1


def build_pytest_command(
    *,
    python_exe: str,
    junit_xml: Path,
    extra_args: list[str] | None = None,
) -> list[str]:
    """Build an authoritative pytest command that forces --no-testmon and JUnit XML output."""
    args = list(extra_args or [])
    for tok in args:
        if tok == "--testmon" or tok.startswith("--testmon="):
            raise ValueError("--testmon is forbidden in authoritative Gate-(a) runs")
    return [
        python_exe,
        "-m",
        "pytest",
        "--no-testmon",
        f"--junitxml={junit_xml}",
        *args,
    ]


def count_junit_tests(xml_path: Path) -> int:
    """Count testcase elements recorded in a JUnit XML report."""
    root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    return sum(1 for _ in root.iter("testcase"))


def evaluate_gate_run(
    *,
    returncode: int,
    xml_path: Path,
    min_tests: int,
) -> dict[str, object]:
    """Evaluate a finished Gate-(a) pytest run fail-closed."""
    executed_count = count_junit_tests(xml_path) if xml_path.is_file() else 0
    meets_floor = executed_count >= min_tests
    ok = returncode == 0 and meets_floor
    reason = "ok"
    if returncode != 0:
        reason = f"pytest exited with code {returncode}"
    elif not meets_floor:
        reason = f"executed {executed_count} tests < required minimum {min_tests}"
    return {
        "ok": ok,
        "returncode": returncode,
        "executed_count": executed_count,
        "min_tests": min_tests,
        "reason": reason,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run authoritative Gate-(a) pytest suite (--no-testmon) with min-count guard."
    )
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--junit-xml", type=Path, default=Path("artifacts/junit-gate.xml"))
    parser.add_argument("--min-tests", type=int, default=DEFAULT_MIN_TESTS)
    parser.add_argument("--ledger-db", type=Path, default=None)
    parser.add_argument("--sha", default="local")
    parser.add_argument("--host", default="local")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    extra = list(args.pytest_args)
    if extra and extra[0] == "--":
        extra = extra[1:]
    try:
        cmd = build_pytest_command(
            python_exe=args.python,
            junit_xml=args.junit_xml,
            extra_args=extra,
        )
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    if args.dry_run:
        print(
            json.dumps({"ok": True, "dry_run": True, "command": cmd, "min_tests": args.min_tests})
        )
        return 0

    args.junit_xml.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, check=False)
    verdict = evaluate_gate_run(
        returncode=proc.returncode,
        xml_path=args.junit_xml,
        min_tests=args.min_tests,
    )
    if args.ledger_db is not None and args.junit_xml.is_file():
        verdict["ledger_inserted"] = ledger.ingest_junit_xml(
            args.ledger_db,
            args.junit_xml,
            commit_sha=args.sha,
            host=args.host,
        )
    print(json.dumps(verdict))
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
