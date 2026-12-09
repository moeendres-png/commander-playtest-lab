"""Binding tests for scripts/fetch_candidate_head.py.

The helper is the only place the trusted integrity validators reach for a
candidate: it fetches ``refs/pull/<n>/head`` as data and proves FETCH_HEAD
is exactly the head SHA from the triggering workflow_run event. ``fetch``
runs before the validation, ``recheck`` after it; a head that moved in
between must fail the run. All git calls are mocked — no network, no real
repository.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/fetch_candidate_head.py"
spec = importlib.util.spec_from_file_location("fetch_candidate_head", SCRIPT)
assert spec and spec.loader
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)

SHA = "a" * 40
MOVED_SHA = "b" * 40
TOKEN = "test-token-not-a-real-secret"


class FakeGit:
    """Records the helper's git calls and answers them from a script."""

    def __init__(self, *, fetch_rc: int = 0, head: str = SHA) -> None:
        self.fetch_rc = fetch_rc
        self.head = head
        self.calls: list[tuple[list[str], dict | None]] = []

    def __call__(self, argv: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        env = kwargs.get("env")
        self.calls.append((list(argv), env if isinstance(env, dict) else None))
        if argv[1] == "fetch":
            return subprocess.CompletedProcess(argv, self.fetch_rc, "", "fetch failed")
        if argv[1] == "rev-parse":
            return subprocess.CompletedProcess(argv, 0, self.head + "\n", "")
        raise AssertionError(f"unexpected git call: {argv}")


@pytest.fixture
def git(monkeypatch: pytest.MonkeyPatch) -> FakeGit:
    fake = FakeGit()
    monkeypatch.setattr(helper.subprocess, "run", fake)
    monkeypatch.setenv("GH_TOKEN", TOKEN)
    return fake


def test_fetch_binds_the_unchanged_head(git: FakeGit) -> None:
    assert helper.main(["--pr-number", "2185", "--expected-sha", SHA, "--mode", "fetch"]) == 0
    fetch_argv, fetch_env = git.calls[0]
    assert fetch_argv == ["git", "fetch", "--no-tags", "origin", "refs/pull/2185/head"]
    assert fetch_env is not None
    assert fetch_env["GIT_CONFIG_COUNT"] == "1"
    assert fetch_env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    assert TOKEN not in " ".join(fetch_argv)


def test_recheck_binds_the_unchanged_head(git: FakeGit) -> None:
    assert helper.main(["--pr-number", "2185", "--expected-sha", SHA, "--mode", "recheck"]) == 0


def test_a_head_that_moved_before_the_recheck_fails(
    git: FakeGit, capsys: pytest.CaptureFixture[str]
) -> None:
    git.head = MOVED_SHA
    assert helper.main(["--pr-number", "2185", "--expected-sha", SHA, "--mode", "recheck"]) == 1
    assert MOVED_SHA in capsys.readouterr().err


@pytest.mark.parametrize("sha", ["", "abc", "A" * 40, "g" * 40, "a" * 39, "a" * 41])
def test_an_invalid_expected_sha_fails(git: FakeGit, sha: str) -> None:
    assert helper.main(["--pr-number", "2185", "--expected-sha", sha, "--mode", "fetch"]) == 1
    assert git.calls == [], "an invalid input must fail before any git call"


@pytest.mark.parametrize("number", ["", "0", "01", "-1", "1.5", "PR-2185", "2185/head"])
def test_an_invalid_pr_number_fails(git: FakeGit, number: str) -> None:
    assert helper.main(["--pr-number", number, "--expected-sha", SHA, "--mode", "fetch"]) == 1
    assert git.calls == [], "an invalid input must fail before any git call"


def test_a_failed_fetch_fails(git: FakeGit, capsys: pytest.CaptureFixture[str]) -> None:
    git.fetch_rc = 128
    assert helper.main(["--pr-number", "2185", "--expected-sha", SHA, "--mode", "fetch"]) == 1
    assert "failed" in capsys.readouterr().err


def test_a_missing_token_fails_before_any_git_call(
    git: FakeGit, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GH_TOKEN")
    assert helper.main(["--pr-number", "2185", "--expected-sha", SHA, "--mode", "fetch"]) == 1
    assert git.calls == []


def test_the_verified_sha_is_the_only_stdout(
    git: FakeGit, capsys: pytest.CaptureFixture[str]
) -> None:
    assert helper.main(["--pr-number", "2185", "--expected-sha", SHA, "--mode", "fetch"]) == 0
    captured = capsys.readouterr()
    assert captured.out == SHA + "\n"
    assert TOKEN not in captured.out
    assert TOKEN not in captured.err


@pytest.mark.parametrize(
    "change",
    [
        "valid",
        "fork",
        "empty",
        "ambiguous",
        "wrong_base",
        "wrong_head",
        "wrong_repo",
        "wrong_event",
        "wrong_path",
        "wrong_workflow_id",
        "missing_workflow",
        "qualified_run_path",
        "not_completed",
        "invalid_json",
    ],
)
def test_only_canonical_associated_signal_can_fetch(
    change: str, git: FakeGit, tmp_path: Path
) -> None:
    repo = {"id": 42}
    pr = {"number": 2185, "head": {"sha": SHA, "repo": repo}, "base": {"ref": "main", "repo": repo}}
    run = {
        "event": "pull_request",
        "repository": repo,
        "head_repository": repo,
        "path": ".github/workflows/pr-integrity-signal.yml",
        "head_sha": SHA,
        "workflow_id": 88,
        "pull_requests": [pr],
    }
    workflow = {"id": 88, "path": ".github/workflows/pr-integrity-signal.yml"}
    event = {"action": "completed", "repository": repo, "workflow_run": run, "workflow": workflow}
    if change == "fork":
        run["head_repository"] = {"id": 99}
    elif change == "empty":
        run["pull_requests"] = []
    elif change == "ambiguous":
        run["pull_requests"].append(pr)
    elif change == "wrong_base":
        pr["base"]["ref"] = "topic"
    elif change == "wrong_head":
        pr["head"]["sha"] = MOVED_SHA
    elif change == "wrong_repo":
        pr["base"]["repo"] = {"id": 99}
    elif change == "wrong_event":
        run["event"] = "push"
    elif change == "wrong_path":
        workflow["path"] = ".github/workflows/other.yml"
    elif change == "wrong_workflow_id":
        run["workflow_id"] = 99
    elif change == "missing_workflow":
        del event["workflow"]
    elif change == "qualified_run_path":
        run["path"] += "@refs/heads/topic"
    elif change == "not_completed":
        event["action"] = "requested"
    path = tmp_path / "event.json"
    path.write_text("not json" if change == "invalid_json" else json.dumps(event), encoding="utf-8")
    for mode in ("fetch", "recheck"):
        result = helper.main(
            [
                "--mode",
                mode,
                "--pr-number",
                "2185",
                "--expected-sha",
                SHA,
                "--event-file",
                str(path),
            ]
        )
        assert result == (0 if change in {"valid", "qualified_run_path"} else 1)
    assert len(git.calls) == (4 if change in {"valid", "qualified_run_path"} else 0)
