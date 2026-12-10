#!/usr/bin/env python3
"""Compact GitHub views for agent sessions: one line per fact, never raw JSON dumps.

    gh_ops.py brief                         one screen (<=25 lines): open PRs in Lab and mage,
                                            PB-03 runs, and the newest sealed epoch
    gh_ops.py status  [--repo O/R] PR...    head, merge state, red/pending checks, open threads
    gh_ops.py queue                         one status line per open PR in Lab and mage
    gh_ops.py threads [--repo O/R] PR       every unresolved thread: comment id, path:line, excerpt
    gh_ops.py wait    [--repo O/R] PR...    wait for attached pending checks only, then status
    gh_ops.py run     [--repo O/R] RUN_ID   block until a workflow run completes; print its jobs
    gh_ops.py errors  [--repo O/R] JOB_ID   the failing lines of one job log (pytest/maven/actions)
    gh_ops.py rerun-cancelled [--repo O/R] [--dry-run] PR...
                                            re-run only jobs that died on infrastructure (runner
                                            never acquired / operation canceled, no failed step)

Uses `gh api` (REST, plus the CCR review-thread route; GraphQL is unavailable in
Claude Code sessions). The check list is only an attached-head summary, not a
merge verdict. For Lab PRs to main, verify Repository Tree Integrity and CI
Definition Integrity Shadow independently in the workflow_run job summaries,
bound to the PR number and full head SHA; their runs can be on another SHA.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

DEFAULT_REPO = "moeendres-png/commander-playtest-lab"
# The infrastructure retry command never retries the advisory validator.
NO_INFRA_RETRY = {"ci-definition-integrity-shadow"}
PB03_WORKFLOW = "pb03-runtime-qualification.yml"
EPOCH_ROOT = Path("qualification/current-boundary-epochs")
FAILURE = re.compile(
    r"(##\[error\]|^FAILED |^ERROR |\[ERROR\] (?!Tests run:.*Failures: 0)|Tests run:.*(Failures|Errors): [1-9]"
    r"|AssertionError|Traceback|error:|BUILD FAILURE|semantic replay|EARLY_TERMINATION)"
)


def api(path: str, *, raw: bool = False) -> Any:
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise SystemExit(f"gh api {path}: {out.stderr.strip() or out.stdout.strip()}")
    return out.stdout if raw else json.loads(out.stdout or "null")


def attached_check_parts(
    repo: str, sha: str, *, show_pending_names: bool = False
) -> tuple[list[str], bool]:
    """Describe checks returned for the head; done means only 'none attached is pending'."""
    every = api(f"repos/{repo}/commits/{sha}/check-runs?per_page=100")["check_runs"]
    by_name: dict[str, list[dict[str, Any]]] = {}
    for run in every:
        by_name.setdefault(run["name"], []).append(run)

    # Keep one decisive status per name; a cancelled duplicate never hides a
    # non-cancelled run or disappears from the separate cancellation notice.
    runs = []
    for group in by_name.values():
        group.sort(key=lambda run: run["id"], reverse=True)
        runs.append(next((run for run in group if run["conclusion"] != "cancelled"), group[0]))
    pending = sorted(run["name"] for run in runs if run["status"] != "completed")
    red = sorted(
        run["name"]
        for run in runs
        if run["status"] == "completed"
        and run["conclusion"] not in ("success", "skipped", "neutral", "cancelled")
    )
    cancelled = sorted({run["name"] for run in every if run["conclusion"] == "cancelled"})
    parts = [
        f"attached={len(runs)}",
        f"red={','.join(red) or '-'}",
        f"pending={len(pending)}"
        + (f"({','.join(pending[:4])})" if pending and show_pending_names else ""),
    ]
    if cancelled:
        parts.append(f"cancelled={','.join(cancelled)}")
    return parts, not pending


def integrity_hint(repo: str, p: dict[str, Any]) -> list[str]:
    if repo.casefold() == DEFAULT_REPO and (p.get("base") or {}).get("ref") == "main":
        return ["integrity=unverified(tree+shadow:PR/head)"]
    return []


def open_threads(repo: str, pr: int) -> list[dict[str, Any]]:
    threads = api(f"repos/{repo}/pulls/{pr}/ccr/review_threads") or []
    return [t for t in threads if not t.get("resolved")]


def status_line(repo: str, pr: int) -> tuple[str, bool]:
    p = api(f"repos/{repo}/pulls/{pr}")
    sha = p["head"]["sha"]
    if p.get("merged"):
        return f"#{pr} MERGED {p.get('merge_commit_sha', '')[:8]}", True
    if p["state"] != "open":
        return f"#{pr} {p['state'].upper()}", True
    attached, done = attached_check_parts(repo, sha, show_pending_names=True)
    threads = open_threads(repo, pr)
    auto = "auto-merge" if p.get("auto_merge") else ""
    mergeable = p.get("mergeable_state") or "unknown"
    parts = [
        f"#{pr} {sha[:8]} {mergeable} {auto}".rstrip(),
        *attached,
        f"open_threads={len(threads)}",
        *integrity_hint(repo, p),
    ]
    return " ".join(parts), done


def cmd_status(a: argparse.Namespace) -> None:
    for pr in a.prs:
        print(status_line(a.repo, pr)[0])


QUEUE_REPOS = (
    "moeendres-png/commander-playtest-lab",
    "moeendres-png/mage",
)


def cmd_queue(a: argparse.Namespace) -> None:
    """One status line per open PR across the Lab and the XMage fork."""
    for repo in QUEUE_REPOS:
        for p in api(f"repos/{repo}/pulls?state=open&per_page=50"):
            line = status_line(repo, p["number"])[0]
            draft = " draft" if p.get("draft") else ""
            print(f"{repo.split('/')[1]}{draft} {line} :: {p['title'][:60]}")


def cmd_threads(a: argparse.Namespace) -> None:
    for t in open_threads(a.repo, a.prs[0]):
        first = t["comment_ids"][0]
        body = api(f"repos/{a.repo}/pulls/comments/{first}")["body"]
        title = re.sub(r"<[^>]+>|!\[[^\]]*\]\([^)]*\)|\*\*", "", body).strip().splitlines()[0][:160]
        last = t["comment_ids"][-1]
        print(
            f"{first} last={last} {t.get('path')}:{t.get('line')} outdated={t.get('outdated')} :: {title}"
        )


def cmd_wait(a: argparse.Namespace) -> None:
    deadline = time.time() + a.timeout
    while True:
        lines = [status_line(a.repo, pr) for pr in a.prs]
        if all(done for _, done in lines) or time.time() > deadline:
            print("\n".join(line for line, _ in lines))
            return
        time.sleep(a.interval)


def cmd_run(a: argparse.Namespace) -> None:
    deadline = time.time() + a.timeout
    while True:
        run = api(f"repos/{a.repo}/actions/runs/{a.prs[0]}")
        if run["status"] == "completed" or time.time() > deadline:
            break
        time.sleep(a.interval)
    print(
        f"run {run['id']} {run['name']} {run['head_sha'][:8]} {run['status']} {run['conclusion']}"
    )
    for job in api(f"repos/{a.repo}/actions/runs/{a.prs[0]}/jobs?per_page=100")["jobs"]:
        print(f"  job {job['id']} {job['name']}: {job['conclusion'] or job['status']}")


def cmd_errors(a: argparse.Namespace) -> None:
    log = api(f"repos/{a.repo}/actions/jobs/{a.prs[0]}/logs", raw=True)
    lines = [re.sub(r"^\S+Z ", "", line) for line in log.splitlines()]
    hits = [i for i, line in enumerate(lines) if FAILURE.search(line)]
    shown: set[int] = set()
    for i in hits[: a.limit]:
        for j in range(max(0, i - a.context), min(len(lines), i + a.context + 1)):
            if j not in shown:
                shown.add(j)
                print(lines[j][:300])
    if not hits:
        print("(no failure lines matched; last 15 lines)")
        print("\n".join(lines[-15:]))


INFRA_CANCEL = re.compile(
    r"not acquired by Runner|The operation was canceled|runner has received a shutdown signal"
    r"|lost communication with the server"
)


def infra_cancelled(repo: str, run: dict[str, Any]) -> bool:
    """True only for a job that died on infrastructure, never on a test or step failure."""
    job = api(f"repos/{repo}/actions/jobs/{run['id']}")
    if any(step.get("conclusion") == "failure" for step in job.get("steps") or []):
        return False
    notes = api(f"repos/{repo}/check-runs/{run['id']}/annotations") or []
    return any(
        n.get("annotation_level") == "failure" and INFRA_CANCEL.search(n.get("message", ""))
        for n in notes
    )


def cmd_rerun_cancelled(a: argparse.Namespace) -> None:
    for pr in a.prs:
        sha = api(f"repos/{a.repo}/pulls/{pr}")["head"]["sha"]
        every = api(f"repos/{a.repo}/commits/{sha}/check-runs?per_page=100")["check_runs"]
        by_name: dict[str, list[dict[str, Any]]] = {}
        for r in every:
            by_name.setdefault(r["name"], []).append(r)
        runs: dict[int, list[str]] = {}
        for name, group in sorted(by_name.items()):
            group.sort(key=lambda r: r["id"], reverse=True)
            newest = group[0]
            if name in NO_INFRA_RETRY or newest["status"] != "completed":
                continue
            if any(r["conclusion"] in ("success", "skipped", "neutral") for r in group):
                continue
            if newest["conclusion"] not in ("cancelled", "failure"):
                continue
            if not infra_cancelled(a.repo, newest):
                print(f"#{pr} {name}: {newest['conclusion']} is not an infrastructure abort; left")
                continue
            run_id = api(f"repos/{a.repo}/actions/jobs/{newest['id']}")["run_id"]
            runs.setdefault(run_id, []).append(name)
        for run_id, names in runs.items():
            state = api(f"repos/{a.repo}/actions/runs/{run_id}")["status"]
            if state != "completed":
                print(f"#{pr} run {run_id} still {state}; skip ({','.join(names)})")
                continue
            if a.dry_run:
                print(f"#{pr} would re-run run {run_id}: {','.join(names)}")
                continue
            out = subprocess.run(
                [
                    "gh",
                    "api",
                    "-X",
                    "POST",
                    f"repos/{a.repo}/actions/runs/{run_id}/rerun-failed-jobs",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            verdict = "re-run" if out.returncode == 0 else f"FAILED {out.stderr.strip()[:120]}"
            print(f"#{pr} run {run_id} {verdict}: {','.join(names)}")
        if not runs:
            print(f"#{pr} {sha[:8]}: no infrastructure-aborted job")


def _thread_count(repo: str, pr: int) -> int | None:
    """Open review threads, or None when the CCR route is not reachable here."""
    try:
        return len(open_threads(repo, pr))
    except SystemExit:
        return None


def pr_brief_line(repo: str, p: dict[str, Any]) -> str:
    """One line for one open PR: head, attached CI, open threads, title."""
    sha = p["head"]["sha"]
    attached, _ = attached_check_parts(repo, sha)
    threads = _thread_count(repo, p["number"])
    parts = [
        f"{repo.split('/')[1]} #{p['number']}{' draft' if p.get('draft') else ''}",
        p["head"]["ref"],
        sha[:8],
        p.get("mergeable_state") or "unknown",
        *attached,
        f"threads={'?' if threads is None else threads}",
        *integrity_hint(repo, p),
    ]
    return " ".join(parts) + f" :: {p['title'][:44]}"


def cmd_brief(a: argparse.Namespace) -> None:
    """One screen of open PRs, PB-03 runs and the newest epoch (API plus local epoch tree)."""
    for repo in QUEUE_REPOS:
        for p in api(f"repos/{repo}/pulls?state=open&per_page=50") or []:
            print(pr_brief_line(repo, p))

    lab = a.repo
    pb03 = (api(f"repos/{lab}/actions/workflows/{PB03_WORKFLOW}/runs?per_page=5") or {}).get(
        "workflow_runs", []
    )
    active = [r for r in pb03 if r["status"] != "completed"]
    if active:
        for r in active:
            print(f"pb03 run {r['id']} {r['status']} {r['head_branch']} -> {r['html_url']}")
    elif pb03:
        r = pb03[0]
        print(
            f"pb03 none running; last {r['conclusion']} {r['created_at'][:16]} -> {r['html_url']}"
        )

    print(f"epoch {newest_epoch(Path(a.lab))}")


def newest_epoch(lab: Path) -> str:
    """Newest sealed epoch id by EPOCH_IDENTITY.created_utc, from the local checkout."""
    best: tuple[str, str] | None = None
    for identity in sorted((lab / EPOCH_ROOT).glob("*/EPOCH_IDENTITY.json")):
        try:
            data = json.loads(identity.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        created = str(data.get("created_utc") or "")
        if not created:
            continue
        if best is None or created > best[0]:
            best = (created, str(data.get("epoch_id") or identity.parent.name))
    if best is None:
        return "unavailable (no local EPOCH_IDENTITY.json; run in a Lab checkout)"
    return f"{best[1]} sealed {best[0][:16]}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "command",
        choices=["brief", "status", "queue", "threads", "wait", "run", "errors", "rerun-cancelled"],
    )
    parser.add_argument("prs", nargs="*", type=int, help="PR numbers, or a run/job id")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--lab", default=".", help="Lab checkout root for the epoch tree")
    parser.add_argument("--interval", type=int, default=60)
    parser.add_argument("--timeout", type=int, default=7000)
    parser.add_argument("--context", type=int, default=2)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--dry-run", action="store_true")
    a = parser.parse_args()
    if a.command not in ("brief", "queue") and not a.prs:
        parser.error(f"{a.command} needs at least one PR, run or job id")
    {
        "brief": cmd_brief,
        "status": cmd_status,
        "queue": cmd_queue,
        "threads": cmd_threads,
        "wait": cmd_wait,
        "run": cmd_run,
        "errors": cmd_errors,
        "rerun-cancelled": cmd_rerun_cancelled,
    }[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
