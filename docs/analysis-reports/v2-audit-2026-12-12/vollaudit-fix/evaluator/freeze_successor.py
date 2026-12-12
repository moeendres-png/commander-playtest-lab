"""Create and verify the successor candidate freeze without drawing a sample."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from freeze_unified import COMPONENTS as BASE_COMPONENTS
from freeze_unified import build_manifest, sha256_bytes, verify_manifest

SCHEMA = "UNIFIED_FREEZE_MANIFEST_V2"
VERSION = "2026-12-12-successor-candidate"
COMPONENTS = BASE_COMPONENTS | {
    "authority": ("verify_authority.py", "BOUND"),
    "freeze_successor": ("freeze_successor.py", "BOUND"),
    "session_plan": ("contract/session-plan.json", "BOUND"),
    "semantic_policy": ("rules/semantic-policy.json", "BOUND"),
    "pilot_schedule": ("pilot_schedule.py", "BOUND"),
}
COMPONENTS["rules"] = ("rules/rule-facts-semantik.json", "BOUND")


def build_successor(root: Path) -> dict:
    return build_manifest(root, components=COMPONENTS, schema=SCHEMA, version=VERSION)


def verify_successor(root: Path, manifest: dict) -> list[str]:
    issues = verify_manifest(root, manifest, components=COMPONENTS, schema=SCHEMA)
    if not isinstance(manifest, dict) or manifest.get("version") != VERSION:
        issues.append("SUCCESSOR_VERSION_MISMATCH")
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args(argv)
    manifest = build_successor(args.root)
    record = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with (args.root / "freeze-manifest.successor.json").open("xb") as output:
        output.write(record)
    print(sha256_bytes(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
