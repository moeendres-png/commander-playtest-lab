"""Tests for #1746: Studio Data Gate for schema, migration, and export-format changes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_studio_data_gate  # noqa: E402


def test_clean_change_passes_without_triggering_data_gate() -> None:
    """Changes outside schema/migration/export pass without triggering the gate."""
    res = check_studio_data_gate.evaluate_studio_data_gate(
        ["src/commander_lab/studio/web.py"],
        "+def helper(): pass",
    )
    assert res.status == "PASS"
    assert res.triggered is False
    assert res.missing == []


def test_schema_change_without_evidence_fails_closed() -> None:
    """Modifying _SCHEMA or SCHEMA_EXPORT without required evidence fails closed."""
    res = check_studio_data_gate.evaluate_studio_data_gate(
        ["src/commander_lab/studio/store.py"],
        "+_SCHEMA = 22",
    )
    assert res.status == "FAIL_CLOSED"
    assert res.triggered is True
    assert "round_trip_or_migration_tests" in res.missing
    assert "owner_export_migration_checklist" in res.missing
    assert "forced_backup_evidence" in res.missing
    assert "before_after_answer_manifest" in res.missing


def test_schema_change_with_all_required_evidence_passes() -> None:
    """Modifying _SCHEMA with migration tests, backup, checklist, and manifest passes."""
    res = check_studio_data_gate.evaluate_studio_data_gate(
        [
            "src/commander_lab/studio/store.py",
            "tests/unit/test_studio_schema22a.py",
        ],
        "+_SCHEMA = 22",
        has_owner_migration_check=True,
        has_backup_evidence=True,
        has_manifest_diff=True,
    )
    assert res.status == "PASS"
    assert res.triggered is True
    assert res.missing == []


def test_cli_outputs_json_and_returns_zero_on_clean_diff(
    monkeypatch: object, tmp_path: Path, capsys: object
) -> None:
    """CLI exits 0 and emits valid JSON when no schema files changed."""
    monkeypatch.setattr(  # type: ignore[attr-defined]
        check_studio_data_gate,
        "_git_changed",
        lambda _root, _ref: (["src/commander_lab/studio/web.py"], ""),
    )
    rc = check_studio_data_gate.main(["--repo-root", str(tmp_path)])
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    payload = json.loads(captured.out)
    assert rc == 0
    assert payload["status"] == "PASS"
