"""Concurrency invariants for the GitHub Actions workflows.

A concurrency group with ``cancel-in-progress`` cancels the older run in the
same group. Keyed on ``github.ref`` alone, every push to ``main`` shares one
group, so a merge landing while the previous merge's run is in progress
cancelled that run: 11 of the last 30 ``main`` runs of CI were cancelled
(2026-09-30), and those merged heads had no CI evidence of their own. Even
without ``cancel-in-progress`` GitHub keeps only one pending run per group, so
a third quick merge still drops the second one's.

Only runs of the same pull request may supersede each other. Every other run
must be in a group of its own, keyed on the commit.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github/workflows").glob("*.yml"))
NON_PR_EVENTS = {"push", "workflow_dispatch", "schedule", "workflow_run"}


def _events(workflow: dict) -> set[str]:
    on = workflow.get(True, workflow.get("on"))
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(on)
    return set(on or {})


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_non_pull_request_runs_never_share_a_concurrency_group(path: Path) -> None:
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    concurrency = workflow.get("concurrency")
    if concurrency is None or not (_events(workflow) & NON_PR_EVENTS):
        return
    group = concurrency["group"] if isinstance(concurrency, dict) else concurrency
    # A group keyed on the commit is always safe. A workflow that runs ONLY
    # on workflow_run and keys its group on the triggering run's pull
    # request number is the same exception as a pull-request group: only
    # runs of that one pull request can supersede each other. A workflow
    # that also starts from push, dispatch or schedule must key on the
    # commit instead: its non-PR runs would all share the empty pull
    # request number and displace each other.
    pr_keyed = _events(workflow) == {"workflow_run"} and (
        "github.event.workflow_run.pull_requests[0].number" in group
    )
    assert "github.sha" in group or pr_keyed, (
        f"{path.name}: concurrency group {group!r} is shared by pushes/dispatches, so one merged "
        "head's run can cancel or displace another's; key non-PR runs on github.sha"
    )


def test_a_second_dispatch_of_the_same_head_does_not_cancel_the_first_sweep() -> None:
    """Two sweeps dispatched on one head (other seeds) must both run to the end."""
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/collection-coverage.yml").read_text(encoding="utf-8")
    )
    concurrency = workflow["concurrency"]
    assert "github.run_id" in concurrency["group"]
    assert concurrency.get("cancel-in-progress") is not True


@pytest.mark.parametrize(
    "name",
    [
        "ci.yml",
        "xmage-full-game-conformance.yml",
        "xmage-real-4p-smoke.yml",
        "external-engine-integration.yml",
        "production-qualification.yml",
        "pb03-runtime-qualification.yml",
    ],
)
def test_expensive_pull_request_runs_are_superseded_by_newer_pushes(name: str) -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))
    concurrency = workflow.get("concurrency") or {}
    assert concurrency.get("cancel-in-progress") is True, f"{name}: obsolete PR runs keep running"
    assert "github.head_ref" in concurrency.get("group", ""), (
        f"{name}: PR runs are not grouped by branch"
    )


def test_every_tree_integrity_run_is_superseded_by_the_same_pull_requests_next_run() -> None:
    """It starts from every completed signal run of the pull request; 20 runs
    of one branch sat in the queue at once for superseded heads (2026-09-30),
    ahead of other PRs' runs."""
    path = ROOT / ".github/workflows/repository-tree-integrity.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert _events(workflow) == {"workflow_run"}
    concurrency = workflow.get("concurrency") or {}
    assert concurrency.get("cancel-in-progress") is True
    assert "github.event.workflow_run.pull_requests[0].number" in concurrency.get("group", "")
    assert "github.event.workflow_run.head_sha" in concurrency["group"]


def test_every_ci_definition_shadow_run_is_superseded_by_the_same_pull_requests_next_run() -> None:
    path = ROOT / ".github/workflows/ci-definition-integrity.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert _events(workflow) == {"workflow_run"}
    concurrency = workflow.get("concurrency") or {}
    assert concurrency.get("cancel-in-progress") is True
    assert "github.event.workflow_run.pull_requests[0].number" in concurrency.get("group", "")
    assert "github.event.workflow_run.head_sha" in concurrency["group"]


def test_h4_obsolete_pull_request_runs_cancel_but_manual_runs_remain_commit_scoped() -> None:
    path = ROOT / ".github/workflows/h4-docker-materialization.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    concurrency = workflow.get("concurrency") or {}
    assert "github.head_ref" in concurrency.get("group", "")
    assert "github.sha" in concurrency.get("group", "")
    cancel = str(concurrency.get("cancel-in-progress", ""))
    assert "github.event_name" in cancel and "pull_request" in cancel


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_an_unrelated_label_never_cancels_a_label_started_run(path: Path) -> None:
    """The job-level ``if`` is read after concurrency: the group must name the label."""
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    on = workflow.get(True, workflow.get("on"))
    pull_request = (on.get("pull_request") or {}) if isinstance(on, dict) else {}
    concurrency = workflow.get("concurrency")
    if pull_request.get("types") != ["labeled"] or not isinstance(concurrency, dict):
        return
    if concurrency.get("cancel-in-progress"):
        assert "github.event.label.name" in concurrency["group"], path.name
