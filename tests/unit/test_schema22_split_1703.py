"""Tests for #1703 Schema-22 split migration CLI and #1533 from-zero startup verifier."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import migrate_schema22_split  # noqa: E402
import verify_studio_from_zero_1533  # noqa: E402


def test_1703_split_migration_creates_three_dbs_backup_and_roundtrips(tmp_path: Path) -> None:
    """#1703: export migrates to reference/studio/simulate DBs with backup and count parity."""
    export_path = tmp_path / "studio-state.json.gz"
    payload = {
        "format": "studio-user-state-1",
        "records": [{"id": "d1", "name": "Chulane"}, {"id": "d2", "name": "Tam"}],
    }
    export_path.write_bytes(gzip.compress(json.dumps(payload).encode("utf-8")))
    target = tmp_path / "split"
    first = migrate_schema22_split.migrate_export_to_split_dbs(export_path, target)
    assert first["status"] == "PASS"
    assert first["records_imported"] == 2
    assert first["backup_dir"] is None
    assert (target / "reference.sqlite3").exists()
    assert (target / "studio.sqlite3").exists()
    assert (target / "simulate.sqlite3").exists()

    second = migrate_schema22_split.migrate_export_to_split_dbs(export_path, target)
    assert second["status"] == "PASS"
    assert second["backup_dir"] is not None
    assert second["records_sha256"] == first["records_sha256"]


def test_1533_from_zero_startup_verifier_passes_on_empty_dir(tmp_path: Path) -> None:
    """#1533: StudioStore opens cleanly from an empty folder and reports qualification state."""
    res = verify_studio_from_zero_1533.verify_from_zero(tmp_path / "fresh_studio")
    assert res["status"] == "PASS"
    assert res["db_exists"] is True
    assert res["bridge_qualification_label"] == "BRIDGE_AHEAD_OF_QUALIFICATION"
