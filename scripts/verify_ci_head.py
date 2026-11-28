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
MAX_LIST_PAGES = 20
MAX_POLL_REQUESTS = 60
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
        sha: str,
        event: str,
        branch: str | None,
        budget: PollBudget,
    ) -> list[dict[str, Any]]:
        path = (
            f"repos/{self._repository_path(repo)}/actions/workflows/"
            f"{urllib.parse.quote(workflow, safe='')}/runs"
        )
        query = {"head_sha": sha, "event": event}
        if branch is not None:
            query["branch"] = branch
        url = f"https://api.github.com/{path}?{urllib.parse.urlencode(query)}"
        return self._collection(url, "workflow_runs", budget)

    def jobs(self, repo: str, run_id: int) -> list[dict[str, Any]]:
        path = f"repos/{self._repository_path(repo)}/actions/runs/{run_id}/jobs"
        url = f"https://api.github.com/{path}?{urllib.parse.urlencode({'filter': 'latest'})}"
        return self._collection(url, "jobs", None)

    def _collection(
        self, base_url: str, item_key: str, budget: PollBudget | None
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        separator = "&" if "?" in base_url else "?"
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


def _job_row(job: dict[str, Any] | None, name: str) -> dict[str, Any]:
    if job is None:
        return {
            "id": None,
            "name": name,
            "status": "missing",
            "conclusion": None,
            "html_url": None,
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
    return {
        "id": job.get("id"),
        "name": name,
        "status": status or "unknown",
        "conclusion": conclusion,
        "html_url": job.get("html_url"),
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
            runs = {
                workflow: latest_run(
                    client.workflow_runs(repo, workflow, sha, event, branch, budget),
                    sha,
                    event,
                    branch,
                )
                for workflow in REQUIRED_WORKFLOWS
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
