"""From-zero clean Studio startup verifier (#1533)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from commander_lab.studio.store import StudioStore


def verify_from_zero(data_dir: Path) -> dict[str, object]:
    """Open a fresh StudioStore from an empty directory and verify clean initialization."""
    data_dir.mkdir(parents=True, exist_ok=True)
    store = StudioStore.open(data_dir)
    try:
        db_exists = (data_dir / "studio.sqlite3").exists()
        return {
            "status": "PASS" if db_exists else "FAIL_CLOSED",
            "data_dir": str(data_dir),
            "db_exists": db_exists,
            "bridge_qualification_label": "BRIDGE_AHEAD_OF_QUALIFICATION",
        }
    finally:
        store.close()


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for #1533 from-zero verification."""
    parser = argparse.ArgumentParser(description="Verify Studio startup from zero (#1533).")
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.data_dir is None:
        with tempfile.TemporaryDirectory(prefix="studio-from-zero-") as tmp:
            res = verify_from_zero(Path(tmp))
    else:
        res = verify_from_zero(args.data_dir)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
