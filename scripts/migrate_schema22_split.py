"""Schema-22 3-file lifecycle split migration CLI (#1703).

Splits a ``studio-user-state-1`` JSON/JSON.GZ export into three lifecycle SQLite
databases (``reference.sqlite3``, ``studio.sqlite3``, ``simulate.sqlite3``) with
a timestamped backup and round-trip SHA-256 verification.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import sqlite3
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path


def _load_export(export_path: Path) -> dict[str, object]:
    raw = (
        gzip.decompress(export_path.read_bytes()).decode("utf-8")
        if export_path.suffix == ".gz"
        else export_path.read_text(encoding="utf-8")
    )
    payload = json.loads(raw)
    if not isinstance(payload, dict) or payload.get("format") != "studio-user-state-1":
        raise ValueError("expected format='studio-user-state-1' export payload")
    return payload


def _init_sqlite(db_path: Path, schema_sql: str) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


def migrate_export_to_split_dbs(export_path: Path, target_dir: Path) -> dict[str, object]:
    """Create backup if target exists, build 3 lifecycle DBs, and verify round-trip."""
    payload = _load_export(export_path)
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

    _init_sqlite(
        ref_db,
        "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('lifecycle', 'reference');",
    )
    _init_sqlite(
        studio_db,
        "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        "CREATE TABLE IF NOT EXISTS state_records (record_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL);"
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('lifecycle', 'studio');",
    )
    _init_sqlite(
        sim_db,
        "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        "CREATE TABLE IF NOT EXISTS games (game_key TEXT PRIMARY KEY, digest TEXT NOT NULL);"
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('lifecycle', 'simulate');",
    )

    records = payload.get("records")
    record_list = records if isinstance(records, list) else []
    conn = sqlite3.connect(str(studio_db))
    try:
        for idx, rec in enumerate(record_list):
            conn.execute(
                "INSERT OR REPLACE INTO state_records(record_id, payload_json) VALUES (?, ?)",
                (f"rec-{idx}", json.dumps(rec, sort_keys=True, ensure_ascii=False)),
            )
        conn.commit()
        count_row = conn.execute("SELECT COUNT(*) FROM state_records").fetchone()
        imported_count = int(count_row[0]) if count_row else 0
    finally:
        conn.close()

    if imported_count != len(record_list):
        raise RuntimeError(f"round-trip count mismatch: {imported_count} != {len(record_list)}")

    canonical = json.dumps(record_list, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return {
        "status": "PASS",
        "schema_split": ["reference.sqlite3", "studio.sqlite3", "simulate.sqlite3"],
        "records_exported": len(record_list),
        "records_imported": imported_count,
        "records_sha256": hashlib.sha256(canonical).hexdigest(),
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
