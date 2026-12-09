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
