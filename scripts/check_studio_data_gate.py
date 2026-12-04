"""Studio Data Gate for schema, migration, and export-format changes (#1746).

Not wired into any workflow: run it by hand. It is not one of the required checks
(`quality`, `security`, `infrastructure`); wiring it would change a gate definition, which is
the Owner's (AGENTS.md section 10).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

SCHEMA_SENSITIVE_PATHS = (
    "src/commander_lab/studio/store.py",
    "src/commander_lab/studio/state_export.py",
    "src/commander_lab/studio/simulate_export.py",
)
SCHEMA_SENSITIVE_TOKENS = ("_SCHEMA", "_migrate", "migrate_", "SCHEMA_EXPORT", "EXPORT_VERSION")
REQUIRED_EVIDENCE_PREFIXES = (
    "tests/unit/test_studio_schema",
    "tests/unit/test_studio_state_export",
    "tests/unit/test_simulate_export",
)


@dataclass(frozen=True)
class GateResult:
    """Structured result of evaluating the Studio Data Gate."""

    status: str
    triggered: bool
    reasons: list[str]
    missing: list[str]


def evaluate_studio_data_gate(
    changed_files: Sequence[str],
    diff_text: str = "",
    *,
    has_owner_migration_check: bool = False,
    has_backup_evidence: bool = False,
    has_manifest_diff: bool = False,
) -> GateResult:
    """Evaluate whether a change touches Studio schema/export and satisfies #1746 gates."""
    normalized = [p.replace("\\", "/") for p in changed_files]
    reasons: list[str] = []
    if any(p in SCHEMA_SENSITIVE_PATHS for p in normalized) and any(
        tok in diff_text for tok in SCHEMA_SENSITIVE_TOKENS
    ):
        reasons.append("schema_or_export_definition_changed")
    if any("schema22" in p.lower() or "migration" in p.lower() for p in normalized):
        reasons.append("migration_module_changed")

    if not reasons:
        return GateResult(status="PASS", triggered=False, reasons=[], missing=[])

    missing: list[str] = []
    if not any(p.startswith(REQUIRED_EVIDENCE_PREFIXES) for p in normalized):
        missing.append("round_trip_or_migration_tests")
    if not has_owner_migration_check:
        missing.append("owner_export_migration_checklist")
    if not has_backup_evidence:
        missing.append("forced_backup_evidence")
    if not has_manifest_diff:
        missing.append("before_after_answer_manifest")

    status = "PASS" if not missing else "FAIL_CLOSED"
    return GateResult(status=status, triggered=True, reasons=reasons, missing=missing)


def _git_changed(repo_root: Path, base_ref: str) -> tuple[list[str], str]:
    files_out = subprocess.check_output(
        ["git", "-C", str(repo_root), "diff", "--name-only", f"{base_ref}...HEAD"],
        text=True,
    )
    diff_out = subprocess.check_output(
        ["git", "-C", str(repo_root), "diff", f"{base_ref}...HEAD", "--", *SCHEMA_SENSITIVE_PATHS],
        text=True,
    )
    return [line.strip() for line in files_out.splitlines() if line.strip()], diff_out


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for the Studio Data Gate."""
    parser = argparse.ArgumentParser(description="Check Studio schema/export data gate (#1746).")
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--base-ref", default="origin/main")
    parser.add_argument("--owner-migration-check", action="store_true")
    parser.add_argument("--backup-evidence", action="store_true")
    parser.add_argument("--manifest-diff", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)

    changed_files, diff_text = _git_changed(args.repo_root, args.base_ref)
    result = evaluate_studio_data_gate(
        changed_files,
        diff_text,
        has_owner_migration_check=args.owner_migration_check,
        has_backup_evidence=args.backup_evidence,
        has_manifest_diff=args.manifest_diff,
    )
    print(json.dumps(asdict(result), ensure_ascii=False))
    return 0 if result.status == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
