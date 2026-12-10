from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".claude" / "skills" / "lab-ops" / "scripts" / "gh_ops.py"
spec = importlib.util.spec_from_file_location("gh_ops_under_test", SCRIPT)
assert spec and spec.loader
gh_ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gh_ops)

LAB = "moeendres-png/commander-playtest-lab"
HEAD = "a" * 40
PULL = {
    "number": 574,
    "state": "open",
    "base": {"ref": "main"},
    "draft": False,
    "mergeable_state": "blocked",
    "title": "Starting player: never a Lab default (#572)",
    "head": {"ref": "feature/starting-player-20261006", "sha": HEAD},
}
CHECK_RUNS = {
    HEAD: {
        "check_runs": [
            {"id": 1, "name": "quality", "status": "completed", "conclusion": "failure"},
            {
                "id": 2,
                "name": "ci-definition-integrity-shadow",
                "status": "completed",
                "conclusion": "failure",
            },
            {"id": 3, "name": "build", "status": "completed", "conclusion": "success"},
        ]
    }
}
PB03_RUNS = [
    {
        "id": 900,
        "status": "in_progress",
        "conclusion": None,
        "head_branch": "main",
        "html_url": "https://example.test/runs/900",
    }
]


def fake_api(path: str):
    if "ccr/review_threads" in path:
        raise SystemExit("gh api: Not Found (HTTP 404)")
    if path.endswith("/pulls/574"):
        return PULL
    if "/pulls?" in path:
        return [PULL] if LAB in path else []
    if "/check-runs?" in path:
        sha = path.split("/commits/")[1].split("/")[0]
        return CHECK_RUNS[sha]
    if "/actions/workflows/pb03-runtime-qualification.yml/runs" in path:
        return {"workflow_runs": PB03_RUNS}
    raise AssertionError(f"unexpected api path: {path}")


def test_brief_is_one_screen_and_covers_prs_pb03_and_epoch(monkeypatch, capsys, tmp_path):
    epoch_root = tmp_path / gh_ops.EPOCH_ROOT
    for epoch, created in (
        ("111111111111-aaaaaaaaaaaa", "2026-10-05T01:00:00+00:00"),
        ("222222222222-bbbbbbbbbbbb", "2026-10-06T02:04:38+00:00"),
    ):
        directory = epoch_root / epoch
        directory.mkdir(parents=True)
        (directory / "EPOCH_IDENTITY.json").write_text(
            json.dumps({"epoch_id": epoch, "created_utc": created}), encoding="utf-8"
        )
    monkeypatch.setattr(gh_ops, "api", fake_api)
    gh_ops.cmd_brief(argparse.Namespace(repo=LAB, lab=str(tmp_path)))
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert len(lines) <= 25
    assert "integrity=unverified(tree+shadow:PR/head)" in out
    assert "feature/starting-player-20261006" in out
    assert "attached=3" in out
    assert "red=ci-definition-integrity-shadow,quality" in out
    assert "threads=?" in out
    assert "pb03 run 900 in_progress" in out
    assert "epoch 222222222222-bbbbbbbbbbbb sealed 2026-10-06T02:04" in out
    assert "check_runs" not in out and "{" not in out


def test_newest_epoch_absent_is_unknown_not_a_guess(tmp_path):
    assert "unavailable" in gh_ops.newest_epoch(tmp_path)


def check_run(id_, name, conclusion, status="completed"):
    return {"id": id_, "name": name, "status": status, "conclusion": conclusion}


@pytest.fixture
def attached_fixture(monkeypatch):
    def install(runs, *, mergeable="clean", base="main", repo=LAB):
        def api(path):
            routes = {
                f"repos/{repo}/pulls/574": PULL
                | {"base": {"ref": base}, "mergeable_state": mergeable},
                f"repos/{repo}/commits/{HEAD}/check-runs?per_page=100": {"check_runs": runs},
                f"repos/{repo}/pulls/574/ccr/review_threads": [],
            }
            return routes[path]

        monkeypatch.setattr(gh_ops, "api", api)

    return install


@pytest.mark.parametrize(
    ("runs", "count", "mergeable"),
    [
        ([], 0, "clean"),
        ([check_run(1, "quality", "success"), check_run(2, "rules", "skipped")], 2, "clean"),
        ([check_run(1, "quality", "success")], 1, "unstable"),
        (
            [
                check_run(1, "repository-tree-integrity", "success"),
                check_run(2, "ci-definition-integrity-shadow", "success"),
            ],
            2,
            "clean",
        ),
    ],
)
def test_attached_ci_never_implies_merge_readiness(attached_fixture, runs, count, mergeable):
    attached_fixture(runs, mergeable=mergeable)
    line, done = gh_ops.status_line(LAB, 574)
    assert f"#{PULL['number']} {HEAD[:8]} {mergeable}" in line
    assert f"attached={count}" in line
    assert "red=-" in line and "pending=0" in line
    assert "integrity=unverified(tree+shadow:PR/head)" in line
    assert "READY" not in line
    assert done is True


def test_attached_failures_and_cancelled_duplicates_remain_visible(attached_fixture):
    attached_fixture(
        [
            check_run(1, "quality", "failure"),
            check_run(2, "quality", "cancelled"),
            check_run(3, "ci-definition-integrity-shadow", "startup_failure"),
            check_run(4, "build", "cancelled"),
            check_run(5, "build", "success"),
            check_run(6, "packaging", "cancelled"),
        ]
    )
    line, done = gh_ops.status_line(LAB, 574)
    assert "attached=4" in line
    assert "red=ci-definition-integrity-shadow,quality" in line
    assert "cancelled=build,packaging,quality" in line
    assert "red-by-design" not in line and "READY" not in line
    assert done is True


@pytest.mark.parametrize(("repo", "base"), [(LAB, "release"), ("moeendres-png/mage", "main")])
def test_integrity_hint_is_specific_to_lab_main(attached_fixture, repo, base):
    attached_fixture([], repo=repo, base=base)
    line, _ = gh_ops.status_line(repo, 574)
    assert "attached=0" in line
    assert "integrity=" not in line
    assert "READY" not in line


def test_wait_cli_only_polls_for_attached_pending(attached_fixture, monkeypatch, capsys):
    attached_fixture(
        [
            check_run(1, "quality", None, "in_progress"),
            check_run(2, "quality", "cancelled"),
        ]
    )
    line, done = gh_ops.status_line(LAB, 574)
    assert "pending=1(quality)" in line and "cancelled=quality" in line
    assert done is False

    calls = []

    def advance(interval):
        calls.append(interval)
        if len(calls) != 1:
            raise AssertionError("wait did not return after the attached check completed")
        attached_fixture([check_run(1, "quality", "success")])

    monkeypatch.setattr(sys, "argv", ["gh_ops.py", "wait", "574", "--interval", "3"])
    monkeypatch.setattr(gh_ops.time, "sleep", advance)
    gh_ops.main()
    printed = capsys.readouterr().out
    assert calls == [3]
    assert "pending=0" in printed
    assert "integrity=unverified(tree+shadow:PR/head)" in printed
    assert "READY" not in printed
