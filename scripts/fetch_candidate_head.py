#!/usr/bin/env python3
"""Fetch a pull request's head commit as data and bind it to an expected SHA.

The trusted integrity validators (repository tree, CI definition shadow) run
from the default branch via ``workflow_run`` and never execute candidate
code. This helper is the only place that reaches for the candidate: it
fetches ``refs/pull/<N>/head`` into ``FETCH_HEAD`` without checking anything
out and proves that the fetched commit is exactly the head SHA recorded in
the triggering event.

Modes:

* ``fetch`` runs before the validation: the candidate objects become
  available locally, bound to the expected SHA.
* ``recheck`` runs after the validation: the ref is fetched again and must
  still resolve to the same SHA, so a head that moved during the run fails
  the run instead of silently validating a stale tree.

Authentication uses the ephemeral ``GH_TOKEN`` environment variable exactly
like the previous inline workflow steps: it is handed to the single ``git
fetch`` subprocess as an ``Authorization`` extraheader through the
``GIT_CONFIG_*`` environment variables and is never printed or used for
anything else. Every deviation — an invalid input, a failed fetch, a
``FETCH_HEAD`` other than the expected SHA — exits non-zero with the reason
on stderr. On success the verified SHA is the only line on stdout.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
PR_NUMBER_PATTERN = re.compile(r"^[1-9][0-9]*$")


class CandidateHeadError(Exception):
    """The candidate head cannot be fetched or is not the expected commit."""


def validate_signal(payload: dict, pr_number: str, expected_sha: str) -> None:
    """Bind the untrusted signal to GitHub's canonical same-repo PR metadata."""
    try:
        run = payload["workflow_run"]
        workflow = payload["workflow"]
        workflow_id = workflow["id"]
        repo_id = payload["repository"]["id"]
        (pr,) = run["pull_requests"]
        valid = (
            payload["action"] == "completed"
            and run["event"] == "pull_request"
            and workflow["path"] == ".github/workflows/pr-integrity-signal.yml"
            and type(workflow_id) is int
            and workflow_id > 0
            and run["workflow_id"] == workflow_id
            and type(repo_id) is int
            and repo_id > 0
            and run["repository"]["id"] == repo_id
            and run["head_repository"]["id"] == repo_id
            and pr["base"]["repo"]["id"] == repo_id
            and pr["head"]["repo"]["id"] == repo_id
            and pr["base"]["ref"] == "main"
            and type(pr["number"]) is int
            and str(pr["number"]) == pr_number
            and run["head_sha"] == pr["head"]["sha"] == expected_sha
        )
    except (KeyError, TypeError, ValueError, IndexError):
        valid = False
    if not valid:
        raise CandidateHeadError(
            "trigger is not the canonical signal for one same-repository main PR"
        )


def fetch_candidate_head(pr_number: str, expected_sha: str) -> str:
    """Fetch ``refs/pull/<pr_number>/head`` and return its verified SHA."""
    if PR_NUMBER_PATTERN.fullmatch(pr_number) is None:
        raise CandidateHeadError(f"invalid pull request number: {pr_number!r}")
    if SHA_PATTERN.fullmatch(expected_sha) is None:
        raise CandidateHeadError(f"invalid expected head SHA: {expected_sha!r}")
    token = os.environ.get("GH_TOKEN", "")
    if not token:
        raise CandidateHeadError("GH_TOKEN is not set")
    auth_header = "AUTHORIZATION: basic " + base64.b64encode(
        f"x-access-token:{token}".encode()
    ).decode("ascii")
    env = dict(os.environ)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
    env["GIT_CONFIG_VALUE_0"] = auth_header
    try:
        fetched = subprocess.run(
            ["git", "fetch", "--no-tags", "origin", f"refs/pull/{pr_number}/head"],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise CandidateHeadError(f"git fetch could not run: {exc}") from exc
    if fetched.returncode != 0:
        raise CandidateHeadError(
            f"git fetch of refs/pull/{pr_number}/head failed: {fetched.stderr.strip()}"
        )
    try:
        head = subprocess.run(
            ["git", "rev-parse", "FETCH_HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise CandidateHeadError(f"git rev-parse FETCH_HEAD could not run: {exc}") from exc
    if head.returncode != 0:
        raise CandidateHeadError("FETCH_HEAD is not available after the fetch")
    actual_sha = head.stdout.strip()
    if actual_sha != expected_sha:
        raise CandidateHeadError(
            f"refs/pull/{pr_number}/head resolved to {actual_sha}, expected {expected_sha}"
        )
    return actual_sha


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pr-number", required=True)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument("--mode", required=True, choices=("fetch", "recheck"))
    parser.add_argument("--event-file", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.event_file is not None:
            try:
                payload = json.loads(args.event_file.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise CandidateHeadError("cannot read the GitHub workflow event") from exc
            validate_signal(payload, args.pr_number, args.expected_sha)
        verified_sha = fetch_candidate_head(args.pr_number, args.expected_sha)
    except CandidateHeadError as exc:
        print(f"fetch_candidate_head ({args.mode}): {exc}", file=sys.stderr)
        return 1
    print(verified_sha)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
