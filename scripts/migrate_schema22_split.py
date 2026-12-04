"""Schema-22 3-file lifecycle split migration CLI (#1703).

Reuses ``commander_lab.studio.state_export`` and ``StudioStore`` to import a
``studio-user-state-1`` or ``studio-user-state-2`` export into a real
``studio.sqlite3`` with timestamped backup, round-trip ``content_sha256``
verification, and ``reference.sqlite3`` / ``simulate.sqlite3`` lifecycle DBs.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from commander_lab.studio import state_export
from commander_lab.studio.store import StudioStore


def _init_lifecycle_db(db_path: Path, lifecycle: str) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('lifecycle', ?)",
            (lifecycle,),
        )
        conn.commit()
    finally:
        conn.close()


def migrate_export_to_split_dbs(export_path: Path, target_dir: Path) -> dict[str, object]:
    """Create backup if target exists, import export via state_export, and verify round-trip."""
    target_dir.mkdir(parents=True, exist_ok=True)
    ref_db = target_dir / "reference.sqlite3"
    studio_db = target_dir / "studio.sqlite3"
    sim_db = target_dir / "simulate.sqlite3"

    backup_dir: Path | None = None
    if any(p.exists() for p in (ref_db, studio_db, sim_db)):
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = target_dir / f"backup-{stamp}"
        backup_dir.mkdir(parents=True, exist_ok=True)
        for p in (ref_db, studio_db, sim_db):
            if p.exists():
                shutil.copy2(p, backup_dir / p.name)

    _init_lifecycle_db(ref_db, "reference")
    _init_lifecycle_db(sim_db, "simulate")

    store = StudioStore.open(target_dir)
    try:
        imported = state_export.import_state(store, export_path)
        with tempfile.TemporaryDirectory(prefix="schema22-rt-") as tmp:
            rt_path = Path(tmp) / "roundtrip.json.gz"
            roundtrip = state_export.export_state(store, rt_path)
    finally:
        store.close()

    declared = imported.get("content_sha256")
    roundtrip_sha = roundtrip.get("content_sha256")
    return {
        "status": "PASS" if declared and declared == roundtrip_sha else "FAIL_ROUNDTRIP_MISMATCH",
        "declared_content_sha256": declared,
        "schema_split": ["reference.sqlite3", "studio.sqlite3", "simulate.sqlite3"],
        "imported": imported,
        "roundtrip_content_sha256": roundtrip_sha,
        "backup_dir": str(backup_dir) if backup_dir else None,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for #1703 Schema-22 split migration."""
    parser = argparse.ArgumentParser(description="Schema-22 3-file split migration (#1703).")
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--target-dir", type=Path, required=True)
    args = parser.parse_args(list(argv) if argv is not None else None)
    result = migrate_export_to_split_dbs(args.export, args.target_dir)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
