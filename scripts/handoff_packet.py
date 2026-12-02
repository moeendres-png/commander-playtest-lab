#!/usr/bin/env python3
"""HANDOFF.json and evidence-packet formats (EFF-09, Refs #1972).

    scripts/handoff_packet.py write-handoff [--repo-dir .] [--out HANDOFF.json]
        [--test "command|passed|failed"]... [--risk TEXT]... [--next-action TEXT]
    scripts/handoff_packet.py write-evidence [--out packet.json]
        --head-sha SHA --tests-run N --tests-failed N
        [--file PATH]... [--gate NAME=VERDICT]... [--finding "path|message"]...
    scripts/handoff_packet.py check <file> --kind handoff|evidence

Two compact, machine-readable formats replace narrative prose at the two
lossy boundaries of a session:

* ``HANDOFF.json`` is what a PreCompact hook writes to disk *before* a
  context compaction or ``/clear``: the durable task state (base SHA,
  branch, touched files, verified test commands with their counts, open
  risks, exact next action). A fresh session reloads it instead of trusting
  a lossy summary. Schemas: ``docs/workflow/handoff.schema.json``.
* An *evidence packet* is the closing report of a workstream:
  ``{head_sha, delta_files, tests_run, tests_failed, gate_verdicts,
  findings[]}`` -- facts only, no narrative. Schema:
  ``docs/workflow/evidence_packet.schema.json``.

Validation is fail-closed: missing or mistyped required fields are errors,
and a packet that does not validate is never written.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
VERDICTS = {"PASS", "FAIL", "UNKNOWN", "NOT_RUN"}

HANDOFF_REQUIRED = {
    "base_sha": str,
    "branch": str,
    "touched_files": list,
    "verified_tests": list,
    "open_risks": list,
    "next_action": str,
}
EVIDENCE_REQUIRED = {
    "head_sha": str,
    "delta_files": list,
    "tests_run": int,
    "tests_failed": int,
    "gate_verdicts": dict,
    "findings": list,
}


def _check_required(obj: Any, required: dict[str, type], label: str) -> list[str]:
    if not isinstance(obj, dict):
        return [f"{label}: top level must be a JSON object"]
    errors: list[str] = []
    for field, kind in required.items():
        if field not in obj:
            errors.append(f"{label}: missing required field '{field}'")
        elif not isinstance(obj[field], kind) or (kind is int and isinstance(obj[field], bool)):
            errors.append(f"{label}: field '{field}' must be of type {kind.__name__}")
    return errors


def _check_no_extra_fields(obj: dict[str, Any], allowed: set[str], label: str) -> list[str]:
    """Mirror the schemas' additionalProperties: false in the validators."""
    return [
        f"{label}: unexpected field '{field}' (schema allows only {sorted(allowed)})"
        for field in sorted(set(obj) - allowed)
    ]


def validate_handoff(obj: Any) -> list[str]:
    """Return validation errors for a HANDOFF.json object ([] means valid)."""
    errors = _check_required(obj, HANDOFF_REQUIRED, "handoff")
    if errors:
        return errors
    errors += _check_no_extra_fields(obj, set(HANDOFF_REQUIRED), "handoff")
    if not SHA_RE.match(obj["base_sha"]):
        errors.append("handoff: 'base_sha' must be a full 40-hex commit SHA")
    if not all(isinstance(f, str) for f in obj["touched_files"]):
        errors.append("handoff: 'touched_files' must contain only path strings")
    if not all(isinstance(r, str) for r in obj["open_risks"]):
        errors.append("handoff: 'open_risks' must contain only strings")
    for entry in obj["verified_tests"]:
        if not isinstance(entry, dict):
            errors.append("handoff: 'verified_tests' entries must be objects")
            continue
        errors += _check_no_extra_fields(
            entry, {"command", "passed", "failed"}, "handoff: verified_tests entry"
        )
        for key, kind in (("command", str), ("passed", int), ("failed", int)):
            if not isinstance(entry.get(key), kind) or isinstance(entry.get(key), bool):
                errors.append(
                    f"handoff: verified_tests entry needs '{key}' of type {kind.__name__}"
                )
        for key in ("passed", "failed"):
            value = entry.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value < 0:
                errors.append(f"handoff: verified_tests entry '{key}' must be >= 0")
    return errors


def validate_evidence_packet(obj: Any) -> list[str]:
    """Return validation errors for an evidence packet ([] means valid)."""
    errors = _check_required(obj, EVIDENCE_REQUIRED, "evidence packet")
    if errors:
        return errors
    errors += _check_no_extra_fields(obj, set(EVIDENCE_REQUIRED), "evidence packet")
    if not SHA_RE.match(obj["head_sha"]):
        errors.append("evidence packet: 'head_sha' must be a full 40-hex commit SHA")
    if not all(isinstance(f, str) for f in obj["delta_files"]):
        errors.append("evidence packet: 'delta_files' must contain only path strings")
    for key in ("tests_run", "tests_failed"):
        if obj[key] < 0:
            errors.append(f"evidence packet: '{key}' must be >= 0")
    if obj["tests_failed"] > obj["tests_run"]:
        errors.append("evidence packet: 'tests_failed' cannot exceed 'tests_run'")
    for gate, verdict in obj["gate_verdicts"].items():
        if verdict not in VERDICTS:
            errors.append(f"evidence packet: gate '{gate}' verdict '{verdict}' not in {VERDICTS}")
    for finding in obj["findings"]:
        if not isinstance(finding, dict) or not isinstance(finding.get("message"), str):
            errors.append("evidence packet: each finding needs a 'message' string")
            continue
        errors += _check_no_extra_fields(finding, {"message", "path"}, "evidence packet: finding")
        if "path" in finding and not isinstance(finding["path"], str):
            errors.append("evidence packet: finding 'path' must be a string")
    return errors


def _git(repo_dir: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo_dir), *args], capture_output=True, text=True, check=False
    )
    if out.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout.strip()


def build_handoff(
    *,
    base_sha: str,
    branch: str,
    touched_files: list[str],
    verified_tests: list[dict[str, Any]],
    open_risks: list[str],
    next_action: str,
) -> dict[str, Any]:
    """Assemble a HANDOFF.json object (pure; validation is the caller's job)."""
    return {
        "base_sha": base_sha,
        "branch": branch,
        "touched_files": sorted(set(touched_files)),
        "verified_tests": verified_tests,
        "open_risks": list(open_risks),
        "next_action": next_action,
    }


def _touched_files(repo_dir: Path) -> list[str]:
    """Paths from ``git status`` (porcelain -z: unquoted, NUL-separated).

    The two status columns and the separating space occupy bytes 0-2, so the
    path starts at index 3. For renames/copies the source path follows as a
    separate entry and is skipped. (Plain porcelain output must never be
    stripped first: a leading space is a status column.)
    """
    out = subprocess.run(
        ["git", "-C", str(repo_dir), "status", "--porcelain=v1", "-z"],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise SystemExit(f"git status failed: {out.stderr.strip()}")
    entries = [e for e in out.stdout.split("\0") if e]
    touched: list[str] = []
    skip_next = False
    for entry in entries:
        if skip_next:
            skip_next = False
            continue
        if len(entry) <= 3:
            continue
        touched.append(entry[3:])
        if "R" in entry[:2] or "C" in entry[:2]:
            skip_next = True
    return touched


def collect_handoff(
    repo_dir: Path,
    *,
    verified_tests: list[dict[str, Any]],
    open_risks: list[str],
    next_action: str,
) -> dict[str, Any]:
    """Build a handoff from live git state (the PreCompact hook entry point)."""
    touched = _touched_files(repo_dir)
    return build_handoff(
        base_sha=_git(repo_dir, "rev-parse", "HEAD"),
        branch=_git(repo_dir, "branch", "--show-current"),
        touched_files=touched,
        verified_tests=verified_tests,
        open_risks=open_risks,
        next_action=next_action,
    )


def build_evidence_packet(
    *,
    head_sha: str,
    delta_files: list[str],
    tests_run: int,
    tests_failed: int,
    gate_verdicts: dict[str, str],
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble an evidence packet (pure; validation is the caller's job)."""
    return {
        "head_sha": head_sha,
        "delta_files": sorted(set(delta_files)),
        "tests_run": tests_run,
        "tests_failed": tests_failed,
        "gate_verdicts": dict(gate_verdicts),
        "findings": list(findings),
    }


def _write_validated(obj: dict[str, Any], out: Path, kind: str) -> int:
    errors = validate_handoff(obj) if kind == "handoff" else validate_evidence_packet(obj)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    out.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out} ({kind}, valid)")
    return 0


def _parse_test_spec(spec: str) -> dict[str, Any]:
    command, passed, failed = spec.rsplit("|", 2)
    return {"command": command, "passed": int(passed), "failed": int(failed)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_hand = sub.add_parser("write-handoff", help="write HANDOFF.json from live git state")
    p_hand.add_argument("--repo-dir", type=Path, default=Path("."))
    p_hand.add_argument("--out", type=Path, default=Path("HANDOFF.json"))
    p_hand.add_argument("--test", action="append", default=[], dest="tests")
    p_hand.add_argument("--risk", action="append", default=[], dest="risks")
    p_hand.add_argument("--next-action", default="")

    p_ev = sub.add_parser("write-evidence", help="write an evidence packet")
    p_ev.add_argument("--out", type=Path, default=Path("evidence_packet.json"))
    p_ev.add_argument("--head-sha", required=True)
    p_ev.add_argument("--tests-run", type=int, required=True)
    p_ev.add_argument("--tests-failed", type=int, required=True)
    p_ev.add_argument("--file", action="append", default=[], dest="files")
    p_ev.add_argument("--gate", action="append", default=[], dest="gates")
    p_ev.add_argument("--finding", action="append", default=[], dest="findings")

    p_check = sub.add_parser("check", help="validate a packet file")
    p_check.add_argument("file", type=Path)
    p_check.add_argument("--kind", choices=["handoff", "evidence"], required=True)

    args = parser.parse_args(argv)
    if args.cmd == "write-handoff":
        obj = collect_handoff(
            args.repo_dir.resolve(),
            verified_tests=[_parse_test_spec(s) for s in args.tests],
            open_risks=args.risks,
            next_action=args.next_action,
        )
        return _write_validated(obj, args.out, "handoff")
    if args.cmd == "write-evidence":
        gates = dict(g.split("=", 1) for g in args.gates)
        findings = [
            {"path": f.split("|", 1)[0], "message": f.split("|", 1)[1]} for f in args.findings
        ]
        obj = build_evidence_packet(
            head_sha=args.head_sha,
            delta_files=args.files,
            tests_run=args.tests_run,
            tests_failed=args.tests_failed,
            gate_verdicts=gates,
            findings=findings,
        )
        return _write_validated(obj, args.out, "evidence")
    obj = json.loads(args.file.read_text(encoding="utf-8"))
    errors = validate_handoff(obj) if args.kind == "handoff" else validate_evidence_packet(obj)
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print(f"{args.file}: valid {args.kind} packet")
    return 1 if errors else 0


ONE_WAY_DOOR_AREAS: tuple[str, ...] = (
    "ui_ux",
    "xmage_rules",
    "sqlite_schema",
    "statistical_thresholds",
    "external_provenance",
)


def classify_interrupt(
    *,
    invariant_breach: bool = False,
    security_defect: bool = False,
    consecutive_429: int = 0,
    one_way_door: bool = False,
    needs_owner_decision: bool = False,
) -> str:
    """Route an agent event to P0 (immediate), P1 (digest card), or P2 (pull status) (#1976)."""
    if invariant_breach or security_defect or consecutive_429 >= 2:
        return "P0"
    if one_way_door or needs_owner_decision:
        return "P1"
    return "P2"


def validate_decision_card(card: dict[str, Any]) -> list[str]:
    """Validate a P1 Decision Card (required fields, reversibility, <=150 words) (#1976)."""
    errors: list[str] = []
    for key in (
        "decision_id",
        "blocked_lanes",
        "options",
        "recommendation",
        "reversibility",
        "summary",
    ):
        val = card.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(f"missing or empty field: {key}")
    opts = card.get("options")
    if not isinstance(opts, list) or len(opts) < 2:
        errors.append("options must contain at least 2 alternatives")
    rev = card.get("reversibility")
    if rev not in {"1-way", "2-way"}:
        errors.append(f"reversibility must be '1-way' or '2-way', got {rev!r}")
    rendered = render_decision_card(card) if not errors else str(card.get("summary") or "")
    word_count = len(rendered.split())
    if word_count > 150:
        errors.append(f"decision card exceeds 150 words ({word_count})")
    return errors


def render_decision_card(card: dict[str, Any]) -> str:
    """Render a compact P1 Decision Card markdown block (#1976)."""
    lanes = ", ".join(str(x) for x in (card.get("blocked_lanes") or [])) or "none"
    opts = " | ".join(str(x) for x in (card.get("options") or []))
    return (
        f"[{card.get('decision_id')}] ({card.get('reversibility')}) "
        f"Blocked: {lanes} | Options: {opts} | "
        f"Rec: {card.get('recommendation')} — {card.get('summary')}"
    )


def preflight_issue(
    *,
    title: str,
    body: str,
    unresolved_one_way_doors: list[str] | None = None,
) -> dict[str, Any]:
    """Check whether an issue is ready to claim without mid-flight ambiguity (#1976)."""
    reasons: list[str] = []
    has_acceptance = ("- [ ]" in body) or ("Abnahme:" in body) or ("- [x]" in body)
    if not title.strip():
        reasons.append("empty issue title")
    if not has_acceptance:
        reasons.append("missing acceptance criteria")
    doors = [d for d in (unresolved_one_way_doors or []) if d in ONE_WAY_DOOR_AREAS]
    if doors:
        reasons.append("unresolved one-way-door decision: " + ", ".join(doors))
    return {
        "ready": len(reasons) == 0,
        "reasons": reasons,
        "route": "P1" if doors else "P2",
    }


if __name__ == "__main__":
    raise SystemExit(main())
