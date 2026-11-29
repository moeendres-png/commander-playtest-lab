"""Exact-head CI verification, including API pagination and failure closedness."""

from __future__ import annotations

import importlib.util
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "verify_ci_head", ROOT / "scripts" / "verify_ci_head.py"
)
assert SPEC is not None and SPEC.loader is not None
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)

REPO = "owner/repository"
SHA = "a" * 40


def make_run(
    run_id: int,
    *,
    status: str = "completed",
    conclusion: str | None = "success",
    sha: str = SHA,
    event: str = "pull_request",
    branch: str = "feature",
) -> dict[str, Any]:
    return {
        "id": run_id,
        "head_sha": sha,
        "head_branch": branch,
        "event": event,
        "status": status,
        "conclusion": conclusion,
        "html_url": f"https://example.test/runs/{run_id}",
    }


def make_job(
    job_id: int,
    name: str,
    *,
    status: str = "completed",
    conclusion: str | None = "success",
    steps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if steps is None:
        steps = [{"name": f"{name} step", "status": "completed", "conclusion": "success"}]
    return {
        "id": job_id,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "html_url": f"https://example.test/jobs/{job_id}",
        "steps": steps,
    }


def successful_observations() -> tuple[dict[str, Any], dict[int, Any]]:
    runs = {
        "ci.yml": [[make_run(101)]],
        "production-qualification.yml": [[make_run(202)]],
    }
    jobs = {
        101: [make_job(1, "quality"), make_job(2, "security")],
        202: [make_job(3, "infrastructure")],
    }
    return runs, jobs


class StubClient:
    """One workflow-list response per call; the last response repeats."""

    def __init__(
        self,
        run_pages: dict[str, list[list[dict[str, Any]]]],
        jobs: dict[int, list[dict[str, Any]]] | None = None,
        *,
        run_repo: str = REPO,
    ) -> None:
        self.run_pages = run_pages
        self.job_pages = jobs or {}
        self.calls = {workflow: 0 for workflow in run_pages}
        self.last_runs: dict[int, dict[str, Any]] = {}
        self.run_repo = run_repo
        self.refetched: list[int] = []

    def workflow_runs(
        self,
        repo: str,
        workflow: str,
        budget: Any,
        *,
        stop_when: Any = None,
    ) -> list[dict[str, Any]]:
        assert repo == REPO
        budget.take()
        pages = self.run_pages[workflow]
        index = min(self.calls[workflow], len(pages) - 1)
        self.calls[workflow] += 1
        rows = pages[index]
        for row in rows:
            self.last_runs[row["id"]] = row
        return rows

    def run(self, repo: str, run_id: int, budget: Any = None) -> dict[str, Any]:
        assert repo == REPO
        if budget is not None:
            budget.take()
        self.refetched.append(run_id)
        return {**self.last_runs[run_id], "repository": {"full_name": self.run_repo}}

    def jobs(self, repo: str, run_id: int, budget: Any = None) -> list[dict[str, Any]]:
        assert repo == REPO
        if budget is not None:
            budget.take()
        return self.job_pages.get(run_id, [])


class FakeResponse:
    def __init__(self, payload: dict[str, Any], *, headers: dict[str, str] | None = None) -> None:
        self.status = 200
        self.body = json.dumps(payload).encode()
        self.headers = headers or {}

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


class FakeOpener:
    """Stands in for the module opener (and so for the network transport)."""

    def __init__(self, handler: Any) -> None:
        self.handler = handler

    def open(self, request: Any, timeout: float | None = None) -> Any:
        return self.handler(request, timeout)


def use_transport(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    monkeypatch.setattr(verifier, "_OPENER", FakeOpener(handler))


def check(client: StubClient, **kwargs: Any) -> dict[str, Any]:
    return verifier.verify_ci_head(client, REPO, SHA, **kwargs)


def test_latest_run_filters_exact_sha_event_branch_and_uses_newest_id() -> None:
    runs = [
        make_run(8),
        make_run(12, sha="b" * 40),
        make_run(11, event="schedule"),
        make_run(10, branch="other"),
        make_run(9),
    ]
    selected = verifier.latest_run(runs, SHA, "pull_request", "feature")
    assert selected is not None and selected["id"] == 9
    assert verifier.latest_run(runs, SHA, "schedule", None) is None
    assert verifier.latest_run(runs, SHA, "pull_request", "missing") is None


def test_workflow_runs_paginate_without_server_side_filters(monkeypatch) -> None:
    requested: list[dict[str, list[str]]] = []

    def fake_urlopen(request, timeout):
        assert timeout == 30
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        requested.append(query)
        # EFF-01: no backend filtering — the client must not send any
        # head_sha/event/branch query parameters at all.
        assert "head_sha" not in query
        assert "event" not in query
        assert "branch" not in query
        assert query["per_page"] == ["100"]
        page = int(query["page"][0])
        rows = [make_run(run_id) for run_id in range(1, 101)] if page == 1 else [make_run(101)]
        return FakeResponse({"total_count": 101, "workflow_runs": rows})

    use_transport(monkeypatch, fake_urlopen)
    budget = verifier.PollBudget()
    rows = verifier.GitHubClient().workflow_runs(REPO, "ci.yml", budget)
    assert len(rows) == 101
    assert verifier.latest_run(rows, SHA, "pull_request", "feature")["id"] == 101
    assert [query["page"] for query in requested] == [["1"], ["2"]]
    assert budget.used == 2


def test_unfiltered_list_sees_newer_run_a_stale_filter_would_hide(monkeypatch) -> None:
    # Trap: a server-side head_sha filter answers with a STALE subset (only
    # the older successful run). The unfiltered list also contains the
    # newer failed run of the same head — only the unfiltered view may win,
    # otherwise a red head would be reported as a false PASS.
    def fake_urlopen(request, timeout):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        if "head_sha" in query:
            return FakeResponse({"total_count": 1, "workflow_runs": [make_run(1)]})
        return FakeResponse(
            {
                "total_count": 2,
                "workflow_runs": [make_run(1), make_run(2, conclusion="failure")],
            }
        )

    use_transport(monkeypatch, fake_urlopen)
    rows = verifier.GitHubClient().workflow_runs(REPO, "ci.yml", verifier.PollBudget())
    selected = verifier.latest_run(rows, SHA, "pull_request", "feature")
    assert selected is not None and selected["id"] == 2
    assert selected["conclusion"] == "failure"


def test_run_refetch_returns_the_exact_run(monkeypatch) -> None:
    def fake_urlopen(request, timeout):
        assert request.full_url.endswith("/actions/runs/101")
        return FakeResponse({**make_run(101), "repository": {"full_name": REPO}})

    use_transport(monkeypatch, fake_urlopen)
    run = verifier.GitHubClient().run(REPO, 101, verifier.PollBudget())
    assert run["id"] == 101
    assert run["repository"]["full_name"] == REPO


def test_workflow_runs_stops_paging_once_a_match_is_collected(monkeypatch) -> None:
    pages: list[int] = []

    def fake_urlopen(request, timeout):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        page = int(query["page"][0])
        pages.append(page)
        top = 200 - (page - 1) * 100
        rows = [make_run(run_id) for run_id in range(top, top - 100, -1)]
        return FakeResponse({"total_count": 5000, "workflow_runs": rows})

    use_transport(monkeypatch, fake_urlopen)
    rows = verifier.GitHubClient().workflow_runs(
        REPO,
        "ci.yml",
        verifier.PollBudget(),
        stop_when=lambda items: (
            verifier.latest_run(items, SHA, "pull_request", "feature") is not None
        ),
    )
    # The list is newest-first: once a match is collected, a newer match
    # can only hide on the one following page (same-second pair split
    # across the boundary) — paging stops after that extra page despite
    # total_count claiming 5000 runs.
    assert pages == [1, 2]
    assert len(rows) == 200
    assert verifier.latest_run(rows, SHA, "pull_request", "feature")["id"] == 200


def test_jobs_paginate_beyond_the_first_page(monkeypatch) -> None:
    pages: list[int] = []

    def fake_urlopen(request, timeout):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        assert query["filter"] == ["latest"]
        page = int(query["page"][0])
        pages.append(page)
        rows = (
            [make_job(job_id, f"other-{job_id}") for job_id in range(100)]
            if page == 1
            else [make_job(100, "quality"), make_job(101, "security")]
        )
        return FakeResponse({"total_count": 102, "jobs": rows})

    use_transport(monkeypatch, fake_urlopen)
    rows = verifier.GitHubClient().jobs(REPO, 101)
    assert len(rows) == 102
    assert {row["name"] for row in rows[-2:]} == {"quality", "security"}
    assert pages == [1, 2]


def test_conditional_etag_304_reuses_cached_page(monkeypatch) -> None:
    request_headers: list[dict[str, str]] = []

    def fake_urlopen(request, timeout):
        headers = {name.lower(): value for name, value in request.header_items()}
        request_headers.append(headers)
        if len(request_headers) == 2:
            assert headers["if-none-match"] == 'W/"ci-v1"'
            raise urllib.error.HTTPError(request.full_url, 304, "Not Modified", {}, io.BytesIO(b""))
        return FakeResponse(
            {"total_count": 1, "workflow_runs": [make_run(1)]},
            headers={"ETag": 'W/"ci-v1"'},
        )

    use_transport(monkeypatch, fake_urlopen)
    client = verifier.GitHubClient()
    first = client.workflow_runs(REPO, "ci.yml", verifier.PollBudget())
    second = client.workflow_runs(REPO, "ci.yml", verifier.PollBudget())
    assert second == first
    assert len(request_headers) == 2
    assert "if-none-match" not in request_headers[0]


def test_pagination_cap_fails_closed(monkeypatch) -> None:
    monkeypatch.setattr(verifier, "MAX_LIST_PAGES", 1)
    use_transport(
        monkeypatch,
        lambda request, timeout: FakeResponse(
            {
                "total_count": 101,
                "workflow_runs": [make_run(run_id) for run_id in range(100)],
            }
        ),
    )
    with pytest.raises(verifier.VerificationError, match="pagination cap"):
        verifier.GitHubClient().workflow_runs(REPO, "ci.yml", verifier.PollBudget())


def test_cross_workflow_pass_requires_all_named_jobs() -> None:
    runs, jobs = successful_observations()
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "PASS"
    assert verifier.EXIT_CODES[result["verdict"]] == 0
    assert result["repo"] == REPO and result["sha"] == SHA
    assert [row["workflow"] for row in result["workflows"]] == [
        "ci.yml",
        "production-qualification.yml",
    ]
    assert all(job["verdict"] == "PASS" for row in result["workflows"] for job in row["jobs"])


def test_newer_red_run_supersedes_older_success() -> None:
    runs, jobs = successful_observations()
    runs["ci.yml"] = [[make_run(1), make_run(2, conclusion="failure")]]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "FAIL"
    assert verifier.EXIT_CODES[result["verdict"]] == 2
    assert result["workflows"][0]["run_id"] == 2
    assert result["workflows"][0]["conclusion"] == "failure"


@pytest.mark.parametrize("conclusion", ["failure", "skipped", "cancelled"])
def test_non_success_required_job_is_fail(conclusion: str) -> None:
    runs, jobs = successful_observations()
    jobs[101][0] = make_job(1, "quality", conclusion=conclusion)
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "FAIL"
    assert result["workflows"][0]["jobs"][0]["conclusion"] == conclusion


def test_missing_required_job_is_incomplete_not_pass() -> None:
    runs, jobs = successful_observations()
    jobs[101] = [make_job(1, "quality")]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "INCOMPLETE"
    assert verifier.EXIT_CODES[result["verdict"]] == 1
    security = result["workflows"][0]["jobs"][1]
    assert security["name"] == "security" and security["status"] == "missing"


def test_incomplete_latest_run_is_incomplete() -> None:
    runs, jobs = successful_observations()
    runs["ci.yml"] = [[make_run(101, status="in_progress", conclusion=None)]]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "INCOMPLETE"
    assert result["workflows"][0]["status"] == "in_progress"
    assert result["workflows"][0]["jobs"] == []


def test_completed_unknown_conclusion_is_incomplete() -> None:
    runs, jobs = successful_observations()
    runs["ci.yml"] = [[make_run(101, conclusion=None)]]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "INCOMPLETE"


def test_missing_run_fails_after_single_poll() -> None:
    runs, jobs = successful_observations()
    runs["ci.yml"] = [[]]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "FAIL"
    assert result["workflows"][0]["status"] == "missing"
    assert result["workflows"][0]["verdict"] == "FAIL"


def test_main_emits_final_json_and_pass_exit(monkeypatch, capsys) -> None:
    runs, jobs = successful_observations()
    monkeypatch.setattr(verifier, "GitHubClient", lambda **kwargs: StubClient(runs, jobs))
    exit_code = verifier.main(["--sha", SHA, "--repo", REPO])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["verdict"] == "PASS"
    assert output["repo"] == REPO
    assert output["sha"] == SHA
    assert len(output["workflows"]) == 2


def test_selected_runs_are_refetched_exactly() -> None:
    runs, jobs = successful_observations()
    client = StubClient(runs, jobs)
    result = check(client)
    assert result["verdict"] == "PASS"
    assert sorted(client.refetched) == [101, 202]


def test_refetch_repository_mismatch_fails_closed() -> None:
    runs, jobs = successful_observations()
    client = StubClient(runs, jobs, run_repo="evil/other")
    with pytest.raises(verifier.VerificationError, match="does not belong to repository"):
        check(client)


def test_refetch_head_sha_mismatch_fails_closed() -> None:
    runs, jobs = successful_observations()
    client = StubClient(runs, jobs)
    exact_run = client.run

    def wrong_sha(repo: str, run_id: int, budget: Any = None) -> dict[str, Any]:
        return {**exact_run(repo, run_id, budget), "head_sha": "b" * 40}

    client.run = wrong_sha  # type: ignore[method-assign]
    with pytest.raises(verifier.VerificationError, match="not the exact head"):
        check(client)


@pytest.mark.parametrize(
    ("patch", "kwargs", "message"),
    [
        ({"id": 999}, {}, "different run id"),
        ({"event": "push"}, {}, "event mismatch"),
        ({"head_branch": "other"}, {"branch": "feature"}, "branch mismatch"),
        ({"repository": None}, {}, "does not belong to repository"),
    ],
)
def test_refetch_mismatches_fail_closed(
    patch: dict[str, Any], kwargs: dict[str, Any], message: str
) -> None:
    runs, jobs = successful_observations()
    client = StubClient(runs, jobs)
    exact_run = client.run

    def mutated(repo: str, run_id: int, budget: Any = None) -> dict[str, Any]:
        return {**exact_run(repo, run_id, budget), **patch}

    client.run = mutated  # type: ignore[method-assign]
    with pytest.raises(verifier.VerificationError, match=message):
        check(client, **kwargs)


def test_completed_job_without_steps_field_is_incomplete() -> None:
    runs, jobs = successful_observations()
    job = make_job(1, "quality")
    del job["steps"]
    jobs[101][0] = job
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "INCOMPLETE"
    assert result["workflows"][0]["jobs"][0]["verdict"] == "INCOMPLETE"


def test_failed_step_fails_otherwise_successful_job() -> None:
    runs, jobs = successful_observations()
    jobs[101][0] = make_job(
        1,
        "quality",
        steps=[{"name": "pytest", "status": "completed", "conclusion": "failure"}],
    )
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "FAIL"
    step = result["workflows"][0]["jobs"][0]["steps"][0]
    assert step["conclusion"] == "failure" and step["verdict"] == "FAIL"


def test_unfinished_step_downgrades_passing_job_to_incomplete() -> None:
    runs, jobs = successful_observations()
    jobs[101][0] = make_job(
        1,
        "quality",
        steps=[{"name": "pytest", "status": "in_progress", "conclusion": None}],
    )
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "INCOMPLETE"
    assert result["workflows"][0]["jobs"][0]["verdict"] == "INCOMPLETE"


def test_skipped_step_keeps_job_pass() -> None:
    runs, jobs = successful_observations()
    jobs[101][0] = make_job(
        1,
        "quality",
        steps=[
            {"name": "pytest", "status": "completed", "conclusion": "success"},
            {"name": "optional", "status": "completed", "conclusion": "skipped"},
        ],
    )
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "PASS"


# --- P2-1: one poll only, no sleeping ---------------------------------------


def test_single_poll_never_sleeps(monkeypatch) -> None:
    def no_sleep(_seconds: float) -> None:
        raise AssertionError("the verifier must never sleep")

    monkeypatch.setattr(time, "sleep", no_sleep)
    runs, jobs = successful_observations()
    runs["ci.yml"] = [[make_run(101, status="queued", conclusion=None)], [make_run(101)]]
    client = StubClient(runs, jobs)
    result = check(client)
    assert result["verdict"] == "INCOMPLETE"
    assert client.calls == {"ci.yml": 1, "production-qualification.yml": 1}


@pytest.mark.parametrize("flag", [["--once"], ["--interval", "5"], ["--wait", "60"]])
def test_polling_flags_are_gone(flag: list[str]) -> None:
    with pytest.raises(SystemExit):
        verifier.parse_args(["--sha", SHA, *flag])


# --- P2-2: transport errors are one attempt, never retried or swallowed -----

TRANSPORT_ERRORS = {
    "429": lambda url: urllib.error.HTTPError(url, 429, "Too Many Requests", {}, io.BytesIO(b"")),
    "403": lambda url: urllib.error.HTTPError(url, 403, "Forbidden", {}, io.BytesIO(b"")),
    "500": lambda url: urllib.error.HTTPError(url, 500, "Server Error", {}, io.BytesIO(b"")),
    "404": lambda url: urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b"")),
    "urlerror": lambda url: urllib.error.URLError("connection refused"),
    "timeout": lambda url: TimeoutError("timed out"),
}


@pytest.mark.parametrize("kind", sorted(TRANSPORT_ERRORS))
def test_transport_error_is_one_attempt_incomplete_exit_1(monkeypatch, capsys, kind: str) -> None:
    calls: list[str] = []

    def no_sleep(_seconds: float) -> None:
        raise AssertionError("the verifier must never sleep")

    def failing(request, timeout):
        calls.append(request.full_url)
        raise TRANSPORT_ERRORS[kind](request.full_url)

    monkeypatch.setattr(time, "sleep", no_sleep)
    use_transport(monkeypatch, failing)
    exit_code = verifier.main(["--sha", SHA, "--repo", REPO])
    output = json.loads(capsys.readouterr().out)
    assert len(calls) == 1
    assert exit_code == 1
    assert output["verdict"] == "INCOMPLETE"
    assert output["error"]
    assert output["poll_requests"] == 1


@pytest.mark.parametrize("code", [429, 403, 500])
def test_http_error_never_served_from_cache(monkeypatch, code: int) -> None:
    # Only 304 may reuse a cached page. Any other error answered from the
    # cache would let a stale green page stand in for a failed request.
    state = {"calls": 0}

    def fake(request, timeout):
        state["calls"] += 1
        if state["calls"] == 1:
            return FakeResponse(
                {"total_count": 1, "workflow_runs": [make_run(1)]},
                headers={"ETag": 'W/"v1"'},
            )
        raise urllib.error.HTTPError(request.full_url, code, "error", {}, io.BytesIO(b""))

    use_transport(monkeypatch, fake)
    client = verifier.GitHubClient()
    client.workflow_runs(REPO, "ci.yml", verifier.PollBudget())
    with pytest.raises(verifier.VerificationError, match=str(code)):
        client.workflow_runs(REPO, "ci.yml", verifier.PollBudget())
    assert state["calls"] == 2


def test_http_304_without_cached_page_fails_closed(monkeypatch) -> None:
    def fake(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 304, "Not Modified", {}, io.BytesIO(b""))

    use_transport(monkeypatch, fake)
    with pytest.raises(verifier.VerificationError, match="304"):
        verifier.GitHubClient().workflow_runs(REPO, "ci.yml", verifier.PollBudget())


# --- P3-4: neutral never passes; duplicate job names fail closed ------------


@pytest.mark.parametrize("where", ["job", "step", "run"])
def test_neutral_conclusion_never_passes(where: str) -> None:
    runs, jobs = successful_observations()
    if where == "job":
        jobs[101][0] = make_job(1, "quality", conclusion="neutral")
    elif where == "step":
        jobs[101][0] = make_job(
            1,
            "quality",
            steps=[{"name": "pytest", "status": "completed", "conclusion": "neutral"}],
        )
    else:
        runs["ci.yml"] = [[make_run(101, conclusion="neutral")]]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "FAIL"


def test_step_neutral_row_is_fail_not_pass() -> None:
    row = verifier._step_row({"name": "x", "status": "completed", "conclusion": "neutral"})
    assert row["verdict"] == "FAIL"


def test_duplicate_required_job_names_all_green_is_ambiguous_not_pass() -> None:
    runs, jobs = successful_observations()
    jobs[101] = [make_job(1, "quality"), make_job(9, "quality"), make_job(2, "security")]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "INCOMPLETE"
    assert result["workflows"][0]["jobs"][0]["status"] == "ambiguous"


@pytest.mark.parametrize("red_is_newer", [True, False])
def test_duplicate_required_job_names_with_red_one_fails(red_is_newer: bool) -> None:
    runs, jobs = successful_observations()
    ok, bad = make_job(1, "quality"), make_job(9, "quality", conclusion="failure")
    if not red_is_newer:
        ok, bad = make_job(9, "quality"), make_job(1, "quality", conclusion="failure")
    jobs[101] = [ok, bad, make_job(2, "security")]
    result = check(StubClient(runs, jobs))
    assert result["verdict"] == "FAIL"


def test_duplicate_names_of_unrequired_jobs_are_ignored() -> None:
    runs, jobs = successful_observations()
    jobs[101] = [
        make_job(1, "quality"),
        make_job(2, "security"),
        make_job(3, "lint"),
        make_job(4, "lint", conclusion="failure"),
    ]
    assert check(StubClient(runs, jobs))["verdict"] == "PASS"


# --- P3-5: the token never follows a redirect off api.github.com ------------


@pytest.mark.parametrize(
    ("target", "kept"),
    [
        ("https://api.github.com/repositories/1/actions/runs/1", True),
        ("https://pipelines.example.test/blob?sig=1", False),
        ("https://api.github.com.evil.test/x", False),
        ("https://evil.test/api.github.com", False),
        ("http://api.github.com/x", False),
    ],
)
def test_redirect_drops_authorization_off_api_host(target: str, kept: bool) -> None:
    handler = verifier._AuthSafeRedirectHandler()
    request = urllib.request.Request(
        "https://api.github.com/repos/o/r/actions/runs/1",
        headers={"Authorization": "Bearer secret-token", "Accept": "x"},
        method="GET",
    )
    redirected = handler.redirect_request(request, io.BytesIO(b""), 302, "Found", {}, target)
    assert redirected is not None
    names = {name.lower() for name in redirected.headers}
    names |= {name.lower() for name in redirected.unredirected_hdrs}
    assert ("authorization" in names) is kept
    assert "accept" in names


def test_default_opener_uses_the_safe_redirect_handler() -> None:
    handlers = [type(handler) for handler in verifier._OPENER.handlers]
    assert verifier._AuthSafeRedirectHandler in handlers


# --- P3-6: the error path reports the real request count --------------------


def test_error_result_reports_requests_made(monkeypatch, capsys) -> None:
    runs, jobs = successful_observations()
    client = StubClient(runs, jobs, run_repo="evil/other")
    monkeypatch.setattr(verifier, "GitHubClient", lambda **kwargs: client)
    exit_code = verifier.main(["--sha", SHA, "--repo", REPO])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 1
    assert output["verdict"] == "INCOMPLETE"
    assert "does not belong to repository" in output["error"]
    # two list requests plus the first re-fetch that failed the check
    assert output["poll_requests"] == 3


def test_request_budget_exhaustion_is_incomplete_with_count(monkeypatch, capsys) -> None:
    runs, jobs = successful_observations()
    monkeypatch.setattr(verifier, "MAX_POLL_REQUESTS", 3)
    monkeypatch.setattr(verifier, "GitHubClient", lambda **kwargs: StubClient(runs, jobs))
    exit_code = verifier.main(["--sha", SHA, "--repo", REPO])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 1
    assert output["verdict"] == "INCOMPLETE"
    assert "cap" in output["error"]
    assert output["poll_requests"] == 3


def test_jobs_requests_are_counted(monkeypatch) -> None:
    runs, jobs = successful_observations()
    result = check(StubClient(runs, jobs))
    # 2 list + 2 re-fetch + 2 jobs (both runs completed)
    assert result["poll_requests"] == 6
