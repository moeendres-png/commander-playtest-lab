#!/usr/bin/env python3
"""Risk-triggered, one-pass, headless cross-model review (EFF-10, Refs #1972).

    scripts/cross_review.py check --files PATH...
    scripts/cross_review.py prompt --diff-file DIFF --files PATH... [--root .]
    scripts/cross_review.py run --diff-file DIFF --files PATH... [--root .]
    scripts/cross_review.py record --ledger FILE --finding ID --accepted|--rejected
    scripts/cross_review.py status [--ledger FILE]

Augmentation of the same-model fresh-context gate (b), never a replacement:
the wrapper fires only when a change touches a high-risk path class (XMage
rules bridge, SQLite schema/migrations, simulation/statistics harness,
CI/closing scripts). The reviewing model receives exactly three things --
the clean diff, the touched interface definitions, and the invariant
checklist below. The writer's transcript and self-review conclusions are
withheld by construction: this module has no parameter that could carry
them, because downstream verifiers that saw earlier conclusions collapsed
into sycophantic confirmation (Song 2026b, cited in #1972).

Hard rules:
* Exactly one pass. ``run_cross_review`` invokes the model callable once;
  repeated rounds raised false positives without recall gains (#1972).
* Findings are candidate defects. Each must cite a concrete failure path
  or a violated invariant; style preferences are not findings.
* Kill switch: outcomes are recorded in a JSONL ledger. Once at least
  ``MIN_JUDGED_FOR_KILL`` findings are adjudicated and the true-positive
  precision falls below ``PRECISION_KILL_THRESHOLD`` (0.25), the wrapper
  refuses to run until the ledger is reviewed and reset by a human.

The model itself is injected: ``run`` uses the shell command in the
``CROSS_REVIEW_CMD`` environment variable (e.g. ``gemini -p`` or
``claude -p``), prompt on stdin. Tests inject a fake callable; no test
performs a real model or network call.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

PRECISION_KILL_THRESHOLD = 0.25
MIN_JUDGED_FOR_KILL = 8
DEFAULT_LEDGER = Path("cross_review_outcomes.jsonl")

# High-risk path classes from #1972 (EFF-10), as (class, fnmatch patterns).
# fnmatch ``*`` also matches ``/``, so patterns are written root-relative.
HIGH_RISK_PATTERNS: dict[str, tuple[str, ...]] = {
    "bridge": (
        "engine-bridge/*",
        "src/commander_lab/engine/rules/*",
        "src/commander_lab/*bridge*.py",
        "src/commander_lab/engine/*bridge*.py",
    ),
    "schema": (
        "schemas/*",
        "*/migrations/*",
        "src/commander_lab/storage/*",
        "src/commander_lab/*schema*.py",
        "src/commander_lab/*migration*.py",
    ),
    "simulation_harness": (
        "src/commander_lab/evals/*",
        "src/commander_lab/semantic_replay/*",
        "src/commander_lab/*simulate*.py",
        "src/commander_lab/*simulation*.py",
        "src/commander_lab/*statistic*.py",
        "scripts/benchmark_*.py",
        "scripts/measure_*.py",
        "scripts/*sweep*.py",
    ),
    "ci_closing": (
        ".github/workflows/*",
        "scripts/ci_*.py",
        "scripts/*gate*.py",
        "scripts/*closeout*.py",
        "scripts/check_*.py",
    ),
}

# The invariant checklist handed to the reviewer (AGENTS.md sections 3-5).
# Wording of the invariants is kept verbatim where the policy states them
# as formulas; the reviewer judges findings against this list only.
INVARIANT_CHECKLIST: tuple[str, ...] = (
    "Source Truth order: (1) newest direct user statement; (2) freshly verified "
    "repository, branch, commit, tree and worktree; (3) current Actions, artifacts, "
    "tests and source; (4) exact pinned engine versions; (5) current official "
    "Comprehensive Rules, Oracle and Rulings; (6) historical reports, chats and "
    "handoffs (provenance, not authority).",
    "UNKNOWN != PASS",
    "PARTIAL != FULL",
    "NOT_RUN != PASS",
    "CODE_DERIVED != RUNTIME_VERIFIED",
    "Never skip, weaken or delete a test or gate to get a green result.",
    "Hidden information: principal-scoped observations only; no leakage across "
    "principals in observations, logs, evidence or errors.",
    "RNG: all Rules randomness originates in the Rules Core with explicit seed "
    "authority; no unseeded or harness-side randomness in production-reachable paths.",
    "Replay: deterministic semantic replay from recorded seeds plus authoritative "
    "Decision Options; construction or import artifacts alone are not replay evidence.",
)


def trigger_reasons(files: list[str]) -> dict[str, list[str]]:
    """Map each high-risk file to the risk classes it matches ({} = no trigger)."""
    reasons: dict[str, list[str]] = {}
    for raw in files:
        path = raw.replace("\\", "/")
        if path.startswith("./"):
            path = path[2:]
        classes = [
            name
            for name, patterns in HIGH_RISK_PATTERNS.items()
            if any(fnmatch.fnmatch(path, pattern) for pattern in patterns)
        ]
        if classes:
            reasons[path] = classes
    return reasons


def should_trigger(files: list[str]) -> bool:
    """True when at least one changed file is on a high-risk path."""
    return bool(trigger_reasons(files))


def extract_interfaces(files: list[str], root: Path) -> str:
    """Interface definitions (signatures only, no bodies) of the changed files.

    Python files are read through the AST; other files contribute their
    exported/top-level ``function`` lines. Missing files are skipped --
    the diff itself remains the reviewer's primary source.
    """
    blocks: list[str] = []
    for raw in files:
        path = root / raw
        if not path.is_file():
            continue
        if path.suffix == ".py":
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            lines = [f"# {raw}"]
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    lines.append(f"class {node.name}")
                elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    lines.append(f"def {node.name}({ast.unparse(node.args)})")
            blocks.append("\n".join(lines))
        elif path.suffix == ".js":
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            lines = [f"// {raw}"]
            lines += [
                line.strip()
                for line in text.splitlines()
                if line.startswith(("function ", "export function ", "export class "))
            ]
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def build_review_prompt(diff_text: str, interface_text: str) -> str:
    """Assemble the blind review prompt: checklist + interfaces + diff only.

    There is deliberately no parameter for the writer's transcript or
    self-review; blindness is a property of this signature, not a promise.
    """
    checklist = "\n".join(f"- {item}" for item in INVARIANT_CHECKLIST)
    return (
        "You are an independent cross-model reviewer. Review the diff below in "
        "exactly one pass. Report only candidate defects: each finding must cite "
        "a concrete failure path or one violated invariant from the checklist. "
        "Style preferences are not findings. If nothing qualifies, say NO FINDINGS.\n\n"
        f"## Invariant checklist\n{checklist}\n\n"
        f"## Interface definitions of the changed files\n{interface_text}\n\n"
        f"## Diff\n{diff_text}\n"
    )


def run_cross_review(
    diff_text: str,
    interface_text: str,
    runner: Callable[[str], str],
) -> str:
    """Run the single review pass. ``runner`` is invoked exactly once."""
    return runner(build_review_prompt(diff_text, interface_text))


def default_runner(prompt: str) -> str:
    """Invoke the model CLI named by CROSS_REVIEW_CMD, prompt on stdin."""
    cmd = os.environ.get("CROSS_REVIEW_CMD", "").strip()
    if not cmd:
        raise SystemExit(
            "CROSS_REVIEW_CMD is not set; name the reviewer CLI "
            "(e.g. CROSS_REVIEW_CMD='gemini -p' or 'claude -p'). No fallback exists."
        )
    out = subprocess.run(cmd.split(), input=prompt, capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise SystemExit(f"reviewer command failed ({out.returncode}): {out.stderr.strip()}")
    return out.stdout


def record_outcome(ledger: Path, finding_id: str, *, accepted: bool) -> None:
    """Append one adjudicated outcome (accepted = confirmed true positive)."""
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"finding": finding_id, "accepted": accepted}) + "\n")


def precision_stats(ledger: Path) -> tuple[int, int]:
    """Return (accepted, rejected) counts from the outcomes ledger."""
    if not ledger.exists():
        return (0, 0)
    accepted = rejected = 0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("accepted"):
            accepted += 1
        else:
            rejected += 1
    return (accepted, rejected)


def precision(ledger: Path) -> float | None:
    """True-positive precision of recorded findings (None = nothing judged)."""
    accepted, rejected = precision_stats(ledger)
    total = accepted + rejected
    return None if total == 0 else accepted / total


def cross_review_enabled(ledger: Path) -> bool:
    """Kill switch: disabled once precision is proven below the threshold.

    Requires at least ``MIN_JUDGED_FOR_KILL`` adjudicated findings so a
    handful of early rejections cannot trip the switch on noise; below
    that sample the wrapper stays enabled and keeps collecting evidence.
    """
    accepted, rejected = precision_stats(ledger)
    total = accepted + rejected
    if total < MIN_JUDGED_FOR_KILL:
        return True
    return (accepted / total) >= PRECISION_KILL_THRESHOLD


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="print whether the files trigger a review")
    p_check.add_argument("--files", nargs="+", required=True)

    for name in ("prompt", "run"):
        p = sub.add_parser(name, help=f"{name} the one-pass review")
        p.add_argument("--diff-file", type=Path, required=True)
        p.add_argument("--files", nargs="+", required=True)
        p.add_argument("--root", type=Path, default=Path("."))
        p.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)

    p_rec = sub.add_parser("record", help="record an adjudicated finding outcome")
    p_rec.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    p_rec.add_argument("--finding", required=True)
    p_rec.add_argument("--accepted", action="store_true")
    p_rec.add_argument("--rejected", action="store_true")

    p_status = sub.add_parser("status", help="print precision and kill-switch state")
    p_status.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)

    args = parser.parse_args(argv)
    if args.cmd == "check":
        reasons = trigger_reasons(args.files)
        print(json.dumps({"trigger": bool(reasons), "reasons": reasons}, indent=2))
        return 0
    if args.cmd in ("prompt", "run"):
        if not should_trigger(args.files):
            print("no high-risk path touched; cross-model review not triggered")
            return 0
        if not cross_review_enabled(args.ledger):
            print(
                "cross-model review is DISABLED: recorded precision fell below "
                f"{PRECISION_KILL_THRESHOLD} (see `status`). Human review of the "
                "ledger is required before re-enabling.",
                file=sys.stderr,
            )
            return 1
        diff_text = args.diff_file.read_text(encoding="utf-8")
        interfaces = extract_interfaces(args.files, args.root.resolve())
        if args.cmd == "prompt":
            print(build_review_prompt(diff_text, interfaces))
            return 0
        print(run_cross_review(diff_text, interfaces, default_runner))
        return 0
    if args.cmd == "record":
        if args.accepted == args.rejected:
            print("pass exactly one of --accepted / --rejected", file=sys.stderr)
            return 1
        record_outcome(args.ledger, args.finding, accepted=args.accepted)
        print(f"recorded {args.finding}: accepted={args.accepted}")
        return 0
    accepted, rejected = precision_stats(args.ledger)
    value = precision(args.ledger)
    print(
        json.dumps(
            {
                "accepted": accepted,
                "rejected": rejected,
                "precision": value,
                "kill_threshold": PRECISION_KILL_THRESHOLD,
                "min_judged_for_kill": MIN_JUDGED_FOR_KILL,
                "enabled": cross_review_enabled(args.ledger),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
