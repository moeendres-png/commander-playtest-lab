#!/usr/bin/env python3
"""Verify the exact-head CI verdict without rerunning or changing GitHub state."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

DEFAULT_REPOSITORY = "moeendres-png/commander-playtest-lab"
REQUIRED_WORKFLOWS = {
    "ci.yml": ("quality", "security"),
    "production-qualification.yml": ("infrastructure",),
}
EVENTS = ("pull_request", "push", "workflow_dispatch")
RED_CONCLUSIONS = {
    "action_required",
    "cancelled",
    "failure",
    "neutral",
    "skipped",
    "stale",
    "startup_failure",
    "timed_out",
}
# Generous cap: the runs list is fetched unfiltered (EFF-01), so a full
# scan of a busy workflow must stay possible; the common case stops far
# earlier via the match-based early stop in workflow_runs callers.
MAX_LIST_PAGES = 100
# The re-fetch doubles the cost per poll (list + exact run per workflow),
# so the budget allows 120 requests to keep ~30 polls at the default
# interval, as before the re-fetch was added.
MAX_POLL_REQUESTS = 120
EXIT_CODES = {"PASS": 0, "INCOMPLETE": 1, "FAIL": 2}


class VerificationError(RuntimeError):
    """An API or input problem that prevents a trustworthy verdict."""


class PollRequestLimit(VerificationError):
    """The bounded polling request budget is exhausted."""


class PollBudget:
    def __init__(self, maximum: int = MAX_POLL_REQUESTS) -> None:
        self.maximum = maximum
        self.used = 0

    @property
    def remaining(self) -> int:
        return self.maximum - self.used

    def take(self) -> None:
        if self.used >= self.maximum:
            raise PollRequestLimit(f"poll request cap ({self.maximum}) reached")
        self.used += 1


class GitHubClient:
    """Small GET-only client with per-URL ETag and response caches."""

    def __init__(self, *, timeout: float = 30, token: str | None = None) -> None:
        self.timeout = timeout
        self.token = token
        self._etags: dict[str, str] = {}
        self._cache: dict[str, Any] = {}

    @staticmethod
    def _repository_path(repo: str) -> str:
        parts = repo.split("/")
        if len(parts) != 2 or not all(parts):
            raise VerificationError("repository must have owner/name form")
        return "/".join(urllib.parse.quote(part, safe="") for part in parts)

    def workflow_runs(
        self,
        repo: str,
        workflow: str,
        budget: PollBudget,
        *,
        stop_when: Callable[[list[dict[str, Any]]], bool] | None = None,
    ) -> list[dict[str, Any]]:
        # EFF-01: the runs list is fetched WITHOUT server-side filters
        # (no head_sha/event/branch query parameters). A server-filtered
        # list can be stale or incomplete and silently drop the newest
        # run of the exact head, which could turn a red head into a false
        # PASS. Exact matching happens client-side in latest_run().
        path = (
            f"repos/{self._repository_path(repo)}/actions/workflows/"
            f"{urllib.parse.quote(workflow, safe='')}/runs"
        )
        url = f"https://api.github.com/{path}"
        return self._collection(url, "workflow_runs", budget, early_stop=stop_when)

    def run(self, repo: str, run_id: int, budget: PollBudget | None) -> dict[str, Any]:
        """Re-fetch one run exactly; the list row alone is never trusted."""
        path = f"repos/{self._repository_path(repo)}/actions/runs/{run_id}"
        payload = self._get(f"https://api.github.com/{path}", budget)
        if not isinstance(payload, dict):
            raise VerificationError(f"expected an object for run {run_id}")
        return payload

    def jobs(self, repo: str, run_id: int) -> list[dict[str, Any]]:
        path = f"repos/{self._repository_path(repo)}/actions/runs/{run_id}/jobs"
        url = f"https://api.github.com/{path}?{urllib.parse.urlencode({'filter': 'latest'})}"
        return self._collection(url, "jobs", None)

    def _collection(
        self,
        base_url: str,
        item_key: str,
        budget: PollBudget | None,
        *,
        early_stop: Callable[[list[dict[str, Any]]], bool] | None = None,
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        separator = "&" if "?" in base_url else "?"
        extra_page = False
        for page in range(1, MAX_LIST_PAGES + 1):
            url = f"{base_url}{separator}per_page=100&page={page}"
            payload = self._get(url, budget)
            if not isinstance(payload, dict):
                raise VerificationError(f"expected an object from {url}")
            rows = payload.get(item_key)
            total = payload.get("total_count")
            if not isinstance(rows, list) or type(total) is not int or total < 0:
                raise VerificationError(f"invalid paginated response from {url}")
            if not all(isinstance(row, dict) for row in rows):
                raise VerificationError(f"invalid row in response from {url}")
            items.extend(rows)
            if len(items) > total:
                raise VerificationError(f"inconsistent pagination from {url}")
            if len(items) == total:
                return items
            if early_stop is not None and early_stop(items):
                # One extra page beyond the first satisfying page: two
                # runs created in the same second may be split across a
                # page boundary in either order, so the first match page
                # alone does not prove the newest match was collected.
                if extra_page:
                    return items
                extra_page = True
            if not rows:
                raise VerificationError(f"incomplete pagination from {url}")
        raise VerificationError(f"pagination cap ({MAX_LIST_PAGES}) reached for {base_url}")

    def _get(self, url: str, budget: PollBudget | None) -> Any:
        if budget is not None:
            budget.take()
        token = self.token
        if token is None:
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "commander-ci-head-verifier",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if url in self._etags:
            headers["If-None-Match"] = self._etags[url]
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status != 200:
                    raise VerificationError(f"GitHub API HTTP {response.status} for {url}")
                raw = response.read()
                etag = response.headers.get("ETag")
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and url in self._cache:
                return self._cache[url]
            raise VerificationError(f"GitHub API HTTP {exc.code} for {url}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise VerificationError(f"GitHub API request failed for {url}: {exc}") from None
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VerificationError(f"invalid JSON from {url}: {exc}") from None
        if etag:
            self._etags[url] = etag
        else:
            self._etags.pop(url, None)
        self._cache[url] = payload
        return payload


def latest_run(
    runs: list[dict[str, Any]], sha: str, event: str, branch: str | None
) -> dict[str, Any] | None:
    matching = []
    for run in runs:
        if run.get("head_sha") != sha or run.get("event") != event:
            continue
        if event not in EVENTS:
            continue
        if branch is not None and run.get("head_branch") != branch:
            continue
        if type(run.get("id")) is not int:
            raise VerificationError("matching workflow run has no integer id")
        matching.append(run)
    return max(matching, key=lambda run: run["id"]) if matching else None


def _step_row(step: dict[str, Any]) -> dict[str, Any]:
    status = step.get("status")
    conclusion = step.get("conclusion")
    verdict = "INCOMPLETE"
    if status == "completed":
        # Step conclusions are judged strictly: only success and a
        # conditional skip pass; "neutral" counts as red, as on job level.
        if conclusion in ("success", "skipped"):
            verdict = "PASS"
        elif conclusion in RED_CONCLUSIONS:
            verdict = "FAIL"
    return {
        "name": step.get("name"),
        "status": status or "unknown",
        "conclusion": conclusion,
        "verdict": verdict,
    }


def _job_row(job: dict[str, Any] | None, name: str) -> dict[str, Any]:
    if job is None:
        return {
            "id": None,
            "name": name,
            "status": "missing",
            "conclusion": None,
            "html_url": None,
            "steps": [],
            "verdict": "INCOMPLETE",
        }
    status = job.get("status")
    conclusion = job.get("conclusion")
    verdict = "INCOMPLETE"
    if status == "completed":
        if conclusion == "success":
            verdict = "PASS"
        elif conclusion in RED_CONCLUSIONS:
            verdict = "FAIL"
    raw_steps = job.get("steps")
    steps_known = isinstance(raw_steps, list) and all(isinstance(step, dict) for step in raw_steps)
    steps = [_step_row(step) for step in raw_steps] if steps_known else []
    # Steps are verified explicitly: a red step fails the job even if the
    # job conclusion claims success (inconsistent payload, fail closed),
    # and an unfinished step downgrades a passing job to INCOMPLETE.
    if any(step["verdict"] == "FAIL" for step in steps):
        verdict = "FAIL"
    elif verdict == "PASS" and any(step["verdict"] != "PASS" for step in steps):
        verdict = "INCOMPLETE"
    if verdict == "PASS" and status == "completed" and not steps_known:
        # A completed job always carries its steps in the API payload; a
        # missing or malformed steps field is untrustworthy, fail closed.
        verdict = "INCOMPLETE"
    return {
        "id": job.get("id"),
        "name": name,
        "status": status or "unknown",
        "conclusion": conclusion,
        "html_url": job.get("html_url"),
        "steps": steps,
        "verdict": verdict,
    }


def _workflow_row(
    workflow: str, run: dict[str, Any] | None, jobs: list[dict[str, Any]]
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "workflow": workflow,
        "required_jobs": list(REQUIRED_WORKFLOWS[workflow]),
        "run_id": run.get("id") if run else None,
        "html_url": run.get("html_url") if run else None,
        "head_sha": run.get("head_sha") if run else None,
        "event": run.get("event") if run else None,
        "status": (run.get("status") or "unknown") if run else "missing",
        "conclusion": run.get("conclusion") if run else None,
        "jobs": [],
        "verdict": "INCOMPLETE",
    }
    if run is None or run.get("status") != "completed":
        return row

    by_name: dict[str, dict[str, Any]] = {}
    for job in jobs:
        name = job.get("name")
        if not isinstance(name, str):
            continue
        job_id = job.get("id")
        sort_id = job_id if type(job_id) is int else -1
        old_id = by_name.get(name, {}).get("id")
        old_sort_id = old_id if type(old_id) is int else -1
        if name not in by_name or sort_id > old_sort_id:
            by_name[name] = job
    row["jobs"] = [_job_row(by_name.get(name), name) for name in REQUIRED_WORKFLOWS[workflow]]
    conclusion = run.get("conclusion")
    if conclusion in RED_CONCLUSIONS or any(job["verdict"] == "FAIL" for job in row["jobs"]):
        row["verdict"] = "FAIL"
    elif conclusion == "success" and all(job["verdict"] == "PASS" for job in row["jobs"]):
        row["verdict"] = "PASS"
    return row


def _result(
    repo: str,
    sha: str,
    rows: list[dict[str, Any]],
    poll_requests: int,
    *,
    final: bool,
) -> dict[str, Any]:
    output_rows = [dict(row) for row in rows]
    if final:
        for row in output_rows:
            if row["run_id"] is None:
                row["verdict"] = "FAIL"
    verdicts = {row["verdict"] for row in output_rows}
    if "FAIL" in verdicts:
        verdict = "FAIL"
    elif len(output_rows) == len(REQUIRED_WORKFLOWS) and verdicts == {"PASS"}:
        verdict = "PASS"
    else:
        verdict = "INCOMPLETE"
    return {
        "repo": repo,
        "sha": sha,
        "verdict": verdict,
        "workflows": output_rows,
        "poll_requests": poll_requests,
    }


def _refetched_run(
    client: GitHubClient,
    repo: str,
    run: dict[str, Any],
    sha: str,
    event: str,
    branch: str | None,
    budget: PollBudget,
) -> dict[str, Any]:
    """Replace a list row with the exact run resource and assert identity.

    The re-fetched run must be the same run, sit on the exact head SHA and
    event (and branch, when one is required), and belong to the repository
    under verification; anything else is untrustworthy and fails closed.
    """
    run_id = run["id"]
    exact = client.run(repo, run_id, budget)
    if exact.get("id") != run_id:
        raise VerificationError(f"run re-fetch returned a different run id for {run_id}")
    if exact.get("head_sha") != sha:
        raise VerificationError(f"run {run_id} re-fetch head_sha is not the exact head")
    if exact.get("event") != event:
        raise VerificationError(f"run {run_id} re-fetch event mismatch")
    if branch is not None and exact.get("head_branch") != branch:
        raise VerificationError(f"run {run_id} re-fetch branch mismatch")
    repository = exact.get("repository")
    full_name = repository.get("full_name") if isinstance(repository, dict) else None
    if not isinstance(full_name, str) or full_name.casefold() != repo.casefold():
        raise VerificationError(f"run {run_id} does not belong to repository {repo}")
    return exact


def verify_ci_head(
    client: GitHubClient,
    repo: str,
    sha: str,
    *,
    event: str = "pull_request",
    branch: str | None = None,
    once: bool = False,
    interval: float = 20,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Poll latest runs; only exact-head successful runs and jobs can PASS."""
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise VerificationError("SHA must contain exactly 40 hexadecimal characters")
    if event not in EVENTS:
        raise VerificationError(f"unsupported event: {event}")
    budget = PollBudget()
    rows: list[dict[str, Any]] = []
    while True:
        try:
            runs: dict[str, dict[str, Any] | None] = {}
            for workflow in REQUIRED_WORKFLOWS:
                # The list is sorted newest-first by creation time, so
                # once an exact match is collected, a newer match can
                # only hide on the immediately following page (two runs
                # created in the same second, split across the boundary);
                # _collection therefore stops one page after the first
                # match page instead of scanning the whole list.
                collected = client.workflow_runs(
                    repo,
                    workflow,
                    budget,
                    stop_when=lambda items: latest_run(items, sha, event, branch) is not None,
                )
                runs[workflow] = latest_run(collected, sha, event, branch)
            runs = {
                workflow: (
                    _refetched_run(client, repo, run, sha, event, branch, budget)
                    if run is not None
                    else None
                )
                for workflow, run in runs.items()
            }
        except PollRequestLimit:
            break
        rows = []
        for workflow, run in runs.items():
            jobs = (
                client.jobs(repo, run["id"])
                if run is not None and run.get("status") == "completed"
                else []
            )
            row = _workflow_row(workflow, run, jobs)
            rows.append(row)
            print(
                f"workflow={workflow} run={row['run_id']} status={row['status']} "
                f"conclusion={row['conclusion']} verdict={row['verdict']}",
                file=sys.stderr,
            )
        if all(row["verdict"] == "PASS" for row in rows):
            return _result(repo, sha, rows, budget.used, final=True)
        if any(row["verdict"] == "FAIL" and row["run_id"] is not None for row in rows):
            return _result(repo, sha, rows, budget.used, final=True)
        if once or budget.remaining == 0:
            break
        sleep(interval)
    if not rows:
        rows = [_workflow_row(workflow, None, []) for workflow in REQUIRED_WORKFLOWS]
    return _result(repo, sha, rows, budget.used, final=True)


def git_head() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise VerificationError(f"cannot run git to determine HEAD: {exc}") from None
    if completed.returncode != 0:
        detail = completed.stderr.strip() or "git rev-parse HEAD failed"
        raise VerificationError(detail)
    return completed.stdout.strip()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", help="exact 40-character head SHA; defaults to git HEAD")
    parser.add_argument("--repo", default=DEFAULT_REPOSITORY, help="owner/name")
    parser.add_argument("--event", choices=EVENTS, default="pull_request")
    parser.add_argument("--branch", help="also require this exact head branch")
    parser.add_argument("--once", action="store_true", help="do one poll without sleeping")
    parser.add_argument("--interval", type=float, default=20, help="poll interval in seconds")
    parser.add_argument(
        "--request-timeout", type=float, default=30, help="timeout for each API request"
    )
    args = parser.parse_args(argv)
    if not 0 <= args.interval < float("inf"):
        parser.error("--interval must be finite and non-negative")
    if not 0 < args.request_timeout < float("inf"):
        parser.error("--request-timeout must be finite and positive")
    if args.branch == "":
        parser.error("--branch must not be empty")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sha = args.sha or ""
    try:
        sha = (args.sha or git_head()).lower()
        client = GitHubClient(timeout=args.request_timeout)
        result = verify_ci_head(
            client,
            args.repo,
            sha,
            event=args.event,
            branch=args.branch,
            once=args.once,
            interval=args.interval,
        )
    except VerificationError as exc:
        result = {
            "repo": args.repo,
            "sha": sha,
            "verdict": "INCOMPLETE",
            "workflows": [],
            "poll_requests": 0,
            "error": str(exc),
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    return EXIT_CODES[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
