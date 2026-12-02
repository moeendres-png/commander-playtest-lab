#!/usr/bin/env python3
"""Flake telemetry ledger (JUnit -> SQLite) and 14-day quarantine SLA guard (EFF-04, #1970)."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

_ISSUE_RE = re.compile(r"#\d+")
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def init_db(db_path: Path) -> None:
    """Create the SQLite test_runs schema if it does not yet exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS test_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                commit_sha TEXT NOT NULL,
                test_id TEXT NOT NULL,
                outcome TEXT NOT NULL,
                duration_ms REAL NOT NULL,
                host TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_test_runs_sha_id ON test_runs (commit_sha, test_id)"
        )
        conn.commit()


def _testcase_outcome(case: ET.Element) -> str:
    if case.find("failure") is not None:
        return "failed"
    if case.find("error") is not None:
        return "error"
    if case.find("skipped") is not None:
        return "skipped"
    return "passed"


def _testcase_id(case: ET.Element) -> str:
    classname = (case.attrib.get("classname") or "").strip()
    name = (case.attrib.get("name") or "").strip()
    if classname and name:
        return f"{classname}::{name}"
    return name or classname or "<unknown>"


def ingest_junit_xml(
    db_path: Path,
    xml_path: Path,
    commit_sha: str,
    host: str,
    recorded_at: str | None = None,
) -> int:
    """Parse one JUnit XML file and store its testcase rows in SQLite."""
    init_db(db_path)
    ts = recorded_at or datetime.now(tz=UTC).isoformat()
    root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    cases = list(root.iter("testcase"))
    rows: list[tuple[str, str, str, float, str, str]] = []
    for case in cases:
        raw_time = case.attrib.get("time") or "0"
        try:
            duration_ms = max(0.0, float(raw_time) * 1000.0)
        except ValueError:
            duration_ms = 0.0
        rows.append(
            (
                commit_sha,
                _testcase_id(case),
                _testcase_outcome(case),
                duration_ms,
                host,
                ts,
            )
        )
    if not rows:
        return 0
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO test_runs (commit_sha, test_id, outcome, duration_ms, host, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    return len(rows)


def compute_flaky_tests(
    db_path: Path,
    window_days: int = 14,
    now: datetime | None = None,
) -> dict[str, object]:
    """Return rolling window flakiness: tests that both passed and failed on identical SHA."""
    init_db(db_path)
    ref_now = now or datetime.now(tz=UTC)
    cutoff = (ref_now - timedelta(days=window_days)).isoformat()
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT commit_sha, test_id, outcome
            FROM test_runs
            WHERE recorded_at >= ?
            """,
            (cutoff,),
        ).fetchall()

    by_test_sha: dict[tuple[str, str], set[str]] = {}
    runs_by_test: dict[str, int] = {}
    failures_by_test: dict[str, int] = {}
    distinct_tests: set[str] = set()
    for commit_sha, test_id, outcome in rows:
        distinct_tests.add(test_id)
        runs_by_test[test_id] = runs_by_test.get(test_id, 0) + 1
        if outcome in {"failed", "error"}:
            failures_by_test[test_id] = failures_by_test.get(test_id, 0) + 1
        by_test_sha.setdefault((test_id, commit_sha), set()).add(outcome)

    flaky_commits_by_test: dict[str, list[str]] = {}
    for (test_id, commit_sha), outcomes in by_test_sha.items():
        if "passed" in outcomes and bool(outcomes & {"failed", "error"}):
            flaky_commits_by_test.setdefault(test_id, []).append(commit_sha)

    flaky_tests: list[dict[str, object]] = []
    for test_id in sorted(flaky_commits_by_test):
        flaky_tests.append(
            {
                "test_id": test_id,
                "flaky_commits": sorted(flaky_commits_by_test[test_id]),
                "total_runs": runs_by_test.get(test_id, 0),
                "failures": failures_by_test.get(test_id, 0),
            }
        )

    distinct_count = len(distinct_tests)
    flaky_count = len(flaky_tests)
    flake_rate = (flaky_count / distinct_count) if distinct_count > 0 else 0.0
    return {
        "window_days": window_days,
        "total_runs": len(rows),
        "distinct_tests": distinct_count,
        "flaky_count": flaky_count,
        "flake_rate": flake_rate,
        "flaky_tests": flaky_tests,
    }


def _extract_quarantine_call(decorator: ast.expr) -> ast.Call | None:
    """Match @pytest.mark.quarantine or @pytest.mark.quarantine(...)."""
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if (
        isinstance(target, ast.Attribute)
        and target.attr == "quarantine"
        and isinstance(target.value, ast.Attribute)
        and target.value.attr == "mark"
        and isinstance(target.value.value, ast.Name)
        and target.value.value.id == "pytest"
    ):
        return (
            decorator
            if isinstance(decorator, ast.Call)
            else ast.Call(func=target, args=[], keywords=[])
        )
    return None


def _parse_quarantine_metadata(call: ast.Call) -> tuple[str | None, date | None]:
    issue: str | None = None
    q_date: date | None = None
    strings: list[str] = []
    for arg in call.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            strings.append(arg.value)
    for kw in call.keywords:
        if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            val = kw.value.value
            if kw.arg == "issue":
                issue = val
            elif kw.arg == "date":
                try:
                    q_date = date.fromisoformat(val)
                except ValueError:
                    q_date = None
            else:
                strings.append(val)
    for text in strings:
        if issue is None and _ISSUE_RE.search(text):
            m_issue = _ISSUE_RE.search(text)
            if m_issue is not None:
                issue = m_issue.group(0)
        if q_date is None:
            m_date = _DATE_RE.search(text)
            if m_date is not None:
                try:
                    q_date = date.fromisoformat(m_date.group(1))
                except ValueError:
                    q_date = None
    return issue, q_date


def check_quarantine_sla(
    tests_root: Path,
    today: date | None = None,
    max_age_days: int = 14,
    max_ratio: float = 0.01,
) -> dict[str, object]:
    """Audit @pytest.mark.quarantine decorators against 14-day SLA and 1% suite cap."""
    ref_today = today or datetime.now(tz=UTC).date()
    total_tests = 0
    quarantined: list[dict[str, object]] = []
    violations: list[str] = []

    for py_file in sorted(tests_root.rglob("test_*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test_"):
                continue
            total_tests += 1
            for dec in node.decorator_list:
                call = _extract_quarantine_call(dec)
                if call is None:
                    continue
                issue, q_date = _parse_quarantine_metadata(call)
                rel = str(py_file.relative_to(tests_root))
                fq_name = f"{rel}::{node.name}"
                age_days = (ref_today - q_date).days if q_date is not None else None
                quarantined.append(
                    {
                        "test_id": fq_name,
                        "issue": issue,
                        "date": q_date.isoformat() if q_date is not None else None,
                        "age_days": age_days,
                    }
                )
                if issue is None or q_date is None:
                    violations.append(f"{fq_name}: missing issue or YYYY-MM-DD date metadata")
                elif age_days is not None and age_days > max_age_days:
                    violations.append(
                        f"{fq_name}: quarantine age {age_days}d exceeds {max_age_days}d SLA"
                    )

    q_count = len(quarantined)
    ratio = (q_count / total_tests) if total_tests > 0 else 0.0
    if q_count > 0 and ratio > max_ratio:
        violations.append(
            f"quarantine ratio {q_count}/{total_tests} ({ratio:.4f}) exceeds {max_ratio:.4f}"
        )

    return {
        "ok": len(violations) == 0,
        "total_tests": total_tests,
        "quarantined_count": q_count,
        "quarantine_ratio": ratio,
        "max_age_days": max_age_days,
        "max_ratio": max_ratio,
        "quarantined": quarantined,
        "violations": violations,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test health telemetry ledger and quarantine SLA.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Ingest a JUnit XML report into SQLite.")
    p_ingest.add_argument("--db", type=Path, required=True)
    p_ingest.add_argument("--xml", type=Path, required=True)
    p_ingest.add_argument("--sha", required=True)
    p_ingest.add_argument("--host", default="ci")
    p_ingest.add_argument("--recorded-at", default=None)

    p_report = sub.add_parser("report", help="Report rolling flaky tests from SQLite.")
    p_report.add_argument("--db", type=Path, required=True)
    p_report.add_argument("--window-days", type=int, default=14)

    p_quar = sub.add_parser("check-quarantine", help="Enforce 14-day / 1 percent quarantine SLA.")
    p_quar.add_argument("--tests-root", type=Path, default=Path("tests"))
    p_quar.add_argument("--max-age-days", type=int, default=14)
    p_quar.add_argument("--max-ratio", type=float, default=0.01)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "ingest":
        inserted = ingest_junit_xml(
            args.db, args.xml, args.sha, args.host, recorded_at=args.recorded_at
        )
        print(json.dumps({"inserted": inserted, "commit_sha": args.sha}))
        return 0
    if args.command == "report":
        print(json.dumps(compute_flaky_tests(args.db, window_days=args.window_days)))
        return 0
    if args.command == "check-quarantine":
        result = check_quarantine_sla(
            args.tests_root, max_age_days=args.max_age_days, max_ratio=args.max_ratio
        )
        print(json.dumps(result))
        return 0 if result["ok"] else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
