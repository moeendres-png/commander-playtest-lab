"""Tests for #1703 Schema-22 split migration CLI and #1533 from-zero startup verifier."""

from __future__ import annotations

import sys
from pathlib import Path

from commander_lab.studio import state_export
from commander_lab.studio.store import StudioStore

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import migrate_schema22_split  # noqa: E402
import verify_studio_from_zero_1533  # noqa: E402


def test_1703_split_migration_reuses_state_export_and_roundtrips(tmp_path: Path) -> None:
    """#1703: real state_export payload migrates into StudioStore + lifecycle DBs with backup."""
    src_store = StudioStore.open(tmp_path / "src_studio")
    try:
        export_path = tmp_path / "studio-state.json.gz"
        exported = state_export.export_state(src_store, export_path)
    finally:
        src_store.close()

    target = tmp_path / "split"
    first = migrate_schema22_split.migrate_export_to_split_dbs(export_path, target)
    assert first["status"] == "PASS"
    assert first["backup_dir"] is None
    assert first["roundtrip_content_sha256"] == exported["content_sha256"]
    assert (target / "reference.sqlite3").exists()
    assert (target / "studio.sqlite3").exists()
    assert (target / "simulate.sqlite3").exists()

    reopened = StudioStore.open(target)
    reopened.close()

    second = migrate_schema22_split.migrate_export_to_split_dbs(export_path, target)
    assert second["status"] == "PASS"
    assert second["backup_dir"] is not None
    assert second["roundtrip_content_sha256"] == first["roundtrip_content_sha256"]


def test_1533_from_zero_startup_verifier_passes_on_empty_dir(tmp_path: Path) -> None:
    """#1533: StudioStore opens cleanly from an empty folder and reports qualification state."""
    res = verify_studio_from_zero_1533.verify_from_zero(tmp_path / "fresh_studio")
    assert res["status"] == "PASS"
    assert res["db_exists"] is True
    assert res["bridge_qualification_label"] == "BRIDGE_AHEAD_OF_QUALIFICATION"
