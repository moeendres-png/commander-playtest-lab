"""Merge-captain queue helper: batch planning and pre-screening (EFF-06).

Implements the planning/checking half of EFF-06 (Refs #1971): when two to
four lanes finish in one parallel wave, a merge captain screens every queue
branch against exact ``main``, plans the batch, proves the per-lane deltas
and prepares the failure bisection -- before anything is checked out,
tested or landed.

This helper plans, checks and reports only. It never merges, rebases,
pushes, lands a stack or writes any GitHub state. Its git calls are
read-only with respect to refs, the index and the working tree:
``git merge-tree --write-tree`` computes a hypothetical merge in memory
(it stores only tree objects in the local object store), ``git diff`` and
``git rerere status`` only read. Landing the planned stack stays with the
captain under the EFF-05 merge window (``tools/merge_window.py``).

Batching rules (EFF-06, fail-closed):

- Batching requires queue depth >= 2 conflict-free lanes and a proven
  rolling flake rate below 2 percent (EFF-04 evidence). Missing flake
  evidence blocks batching; the lanes fall back to the single-lane
  EFF-05 path instead of guessing.
- Batch size is capped at N <= 4; further clean lanes are deferred in
  FIFO order. Conflicted or unscreenable lanes are ejected with a reason.
- The stack proof compares the multiset union of the prepared per-lane
  deltas against the assembled stack delta: any missing or extra file
  FAILs the proof; files touched by more than one lane are reported as
  integration overlap.
- The bisection plan halves a failing batch recursively so the captain
  can eject the faulty lane and land the verified clean subset.
- ``git rerere`` resolutions are only ever listed for explicit
  inspection (``rerere.autoUpdate`` stays off); nothing is auto-applied.

Usage (all output is JSON; exit 0 = plan/proof ok, 1 = blocked or FAIL,
2 = usage error)::

    python tools/merge_captain.py screen --repo . --main origin/main --branch feat/x
    python tools/merge_captain.py plan --input queue.json
    python tools/merge_captain.py verify-stack --input stack.json
    python tools/merge_captain.py bisect --lanes a,b,c,d
    python tools/merge_captain.py rerere --repo .

``queue.json``: ``{"flake_rate_percent": 1.2, "lanes": [{"lane": "l1",
"branch": "feat/x", "screen": "CLEAN", "delta_files": ["a.py"]}]}``
``stack.json``: ``{"per_lane_deltas": {"l1": ["a.py"]}, "stack_delta": ["a.py"]}``
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

MAX_BATCH_SIZE = 4
MIN_BATCH_DEPTH = 2
FLAKE_RATE_LIMIT_PERCENT = 2.0
SCREEN_CLEAN = "CLEAN"
SCREEN_CONFLICT = "CONFLICT"
SCREEN_UNKNOWN = "UNKNOWN"
_OID_RE = re.compile(r"^[0-9a-f]{40}$")

Runner = Callable[[list[str], Path], tuple[int, str, str]]


def _subprocess_runner(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def parse_merge_tree_output(returncode: int, stdout: str) -> dict[str, Any]:
    """Parse ``git merge-tree --write-tree --no-messages --name-only``.

    Exit 0 means a clean hypothetical merge, exit 1 means conflicts; the
    first output line is the resulting tree OID and, with ``--name-only``,
    the remaining lines name the conflicted files. Anything else is
    UNKNOWN (fail-closed): unparseable output never reads as clean.
    """
    if returncode not in (0, 1):
        return {
            "status": SCREEN_UNKNOWN,
            "tree": None,
            "conflicted_files": [],
            "reason": f"merge_tree_exit_{returncode}",
        }
    lines = [line.strip() for line in stdout.splitlines()]
    lines = [line for line in lines if line]
    if not lines or not _OID_RE.match(lines[0]):
        return {
            "status": SCREEN_UNKNOWN,
            "tree": None,
            "conflicted_files": [],
            "reason": "merge_tree_output_unparseable",
        }
    conflicted = lines[1:]
    if returncode == 0:
        if conflicted:
            return {
                "status": SCREEN_UNKNOWN,
                "tree": lines[0],
                "conflicted_files": conflicted,
                "reason": "clean_exit_with_conflict_names",
            }
        return {"status": SCREEN_CLEAN, "tree": lines[0], "conflicted_files": [], "reason": ""}
    return {
        "status": SCREEN_CONFLICT,
        "tree": lines[0],
        "conflicted_files": conflicted,
        "reason": "merge_conflict",
    }


def screen_branch(
    repo: Path,
    main_ref: str,
    branch_ref: str,
    *,
    runner: Runner = _subprocess_runner,
) -> dict[str, Any]:
    """Screen one branch against exact main without touching the worktree."""
    cmd = [
        "git",
        "-C",
        str(repo),
        "merge-tree",
        "--write-tree",
        "--no-messages",
        "--name-only",
        main_ref,
        branch_ref,
    ]
    try:
        returncode, stdout, _stderr = runner(cmd, repo)
    except OSError as exc:
        return {
            "status": SCREEN_UNKNOWN,
            "tree": None,
            "conflicted_files": [],
            "reason": f"merge_tree_unavailable:{exc}",
        }
    result = parse_merge_tree_output(returncode, stdout)
    result["branch"] = branch_ref
    result["main"] = main_ref
    return result


def lane_delta_files(
    repo: Path,
    main_ref: str,
    branch_ref: str,
    *,
    runner: Runner = _subprocess_runner,
) -> list[str] | None:
    """Files a branch changes against main (three-dot diff); None = UNKNOWN."""
    cmd = ["git", "-C", str(repo), "diff", "--name-only", f"{main_ref}...{branch_ref}"]
    try:
        returncode, stdout, _stderr = runner(cmd, repo)
    except OSError:
        return None
    if returncode != 0:
        return None
    return sorted(line.strip() for line in stdout.splitlines() if line.strip())


def plan_batch(lanes: list[dict[str, Any]], *, flake_rate_percent: Any) -> dict[str, Any]:
    """Plan a captain batch from screened lanes (fail-closed, EFF-06).

    ``lanes`` is FIFO-ordered; each entry needs ``lane`` and ``screen``
    (CLEAN / CONFLICT / UNKNOWN). Batching is blocked without proven
    flake evidence below the 2 percent gate; clean lanes then fall back
    to the single-lane EFF-05 path.
    """
    clean: list[str] = []
    ejected: list[dict[str, str]] = []
    for entry in lanes:
        name = str(entry.get("lane", ""))
        screen = entry.get("screen")
        if screen == SCREEN_CLEAN and name:
            clean.append(name)
        elif screen == SCREEN_CLEAN:
            ejected.append({"lane": name, "reason": "lane_name_missing"})
        else:
            ejected.append({"lane": name, "reason": f"screen_{str(screen).lower() or 'missing'}"})

    reasons: list[str] = []
    if not isinstance(flake_rate_percent, (int, float)) or isinstance(flake_rate_percent, bool):
        reasons.append("flake_rate_evidence_missing_batching_blocked")
        return {
            "mode": "blocked",
            "batch": [],
            "singles": clean,
            "deferred": [],
            "ejected": ejected,
            "reasons": reasons,
        }
    if float(flake_rate_percent) >= FLAKE_RATE_LIMIT_PERCENT:
        reasons.append(
            f"flake_rate_{float(flake_rate_percent)}_not_below_{FLAKE_RATE_LIMIT_PERCENT}_percent"
        )
        return {
            "mode": "blocked",
            "batch": [],
            "singles": clean,
            "deferred": [],
            "ejected": ejected,
            "reasons": reasons,
        }
    if len(clean) < MIN_BATCH_DEPTH:
        reasons.append("queue_depth_below_2_no_batch")
        return {
            "mode": "single",
            "batch": [],
            "singles": clean,
            "deferred": [],
            "ejected": ejected,
            "reasons": reasons,
        }
    return {
        "mode": "batch",
        "batch": clean[:MAX_BATCH_SIZE],
        "singles": [],
        "deferred": clean[MAX_BATCH_SIZE:],
        "ejected": ejected,
        "reasons": reasons,
    }


def verify_stack_delta(
    per_lane_deltas: dict[str, list[str]], stack_delta: list[str]
) -> dict[str, Any]:
    """Prove the stack delta equals the union of the per-lane deltas.

    This is the file-level multiset guard of EFF-06: no prepared hunk of
    any lane may be lost in the assembled stack and no foreign file may
    appear. Files changed by more than one lane are integration overlap
    and are reported, never hidden.
    """
    if not per_lane_deltas:
        return {
            "verdict": "UNKNOWN",
            "missing_from_stack": [],
            "extra_in_stack": [],
            "overlap_files": [],
            "reasons": ["no_per_lane_deltas"],
        }
    union: set[str] = set()
    counts: dict[str, int] = {}
    for files in per_lane_deltas.values():
        for name in set(files):
            union.add(name)
            counts[name] = counts.get(name, 0) + 1
    stack = set(stack_delta)
    missing = sorted(union - stack)
    extra = sorted(stack - union)
    overlap = sorted(name for name, count in counts.items() if count > 1)
    verdict = "PASS" if not missing and not extra else "FAIL"
    return {
        "verdict": verdict,
        "missing_from_stack": missing,
        "extra_in_stack": extra,
        "overlap_files": overlap,
        "reasons": [] if verdict == "PASS" else ["stack_delta_mismatch"],
    }


def bisection_plan(lane_names: list[str]) -> dict[str, Any]:
    """Recursive halving plan used when a batch verification fails."""

    def _node(names: list[str]) -> dict[str, Any]:
        if len(names) <= 1:
            return {"lanes": names, "on_fail": None}
        mid = len(names) // 2
        return {
            "lanes": names,
            "on_fail": {"left": _node(names[:mid]), "right": _node(names[mid:])},
        }

    return _node(list(lane_names))


def rerere_report(repo: Path, *, runner: Runner = _subprocess_runner) -> dict[str, Any]:
    """List recorded rerere resolutions for explicit inspection only."""

    def _git(args: list[str]) -> tuple[int, str]:
        try:
            returncode, stdout, _stderr = runner(["git", "-C", str(repo), *args], repo)
        except OSError:
            return 1, ""
        return returncode, stdout

    enabled_rc, enabled_out = _git(["config", "--get", "rerere.enabled"])
    enabled = enabled_out.strip() == "true" if enabled_rc == 0 else None
    auto_rc, auto_out = _git(["config", "--get", "rerere.autoUpdate"])
    auto_update = auto_out.strip() if auto_rc == 0 else None
    status_rc, status_out = _git(["rerere", "status"])
    recorded = (
        sorted(line.strip() for line in status_out.splitlines() if line.strip())
        if status_rc == 0
        else []
    )
    return {
        "rerere_enabled": enabled,
        "rerere_auto_update": auto_update,
        "recorded_resolutions": recorded,
        "note": (
            "Recorded resolutions are listed for explicit inspection before "
            "staging only; this helper never applies them."
        ),
    }


def _load_input(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_screen = sub.add_parser("screen")
    p_screen.add_argument("--repo", type=Path, default=Path("."))
    p_screen.add_argument("--main", required=True)
    p_screen.add_argument("--branch", required=True)
    p_screen.add_argument("--with-delta", action="store_true")

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--input", required=True, type=Path)

    p_verify = sub.add_parser("verify-stack")
    p_verify.add_argument("--input", required=True, type=Path)

    p_bisect = sub.add_parser("bisect")
    p_bisect.add_argument("--lanes", required=True, help="comma-separated lane names")

    p_rerere = sub.add_parser("rerere")
    p_rerere.add_argument("--repo", type=Path, default=Path("."))

    args = parser.parse_args(argv)
    try:
        if args.command == "screen":
            result = screen_branch(args.repo, args.main, args.branch)
            if args.with_delta:
                result["delta_files"] = lane_delta_files(args.repo, args.main, args.branch)
            _emit(result)
            return 0 if result["status"] == SCREEN_CLEAN else 1
        if args.command == "plan":
            payload = _load_input(args.input)
            result = plan_batch(
                list(payload.get("lanes", [])),
                flake_rate_percent=payload.get("flake_rate_percent"),
            )
            _emit(result)
            return 0 if result["mode"] == "batch" else 1
        if args.command == "verify-stack":
            payload = _load_input(args.input)
            result = verify_stack_delta(
                dict(payload.get("per_lane_deltas", {})),
                list(payload.get("stack_delta", [])),
            )
            _emit(result)
            return 0 if result["verdict"] == "PASS" else 1
        if args.command == "bisect":
            names = [name.strip() for name in args.lanes.split(",") if name.strip()]
            _emit(bisection_plan(names))
            return 0
        if args.command == "rerere":
            _emit(rerere_report(args.repo))
            return 0
    except (OSError, json.JSONDecodeError) as exc:
        _emit({"status": "ERROR", "reason": f"input_unreadable:{exc}"})
        return 2
    return 2  # pragma: no cover - argparse enforces the command set


if __name__ == "__main__":
    sys.exit(main())
