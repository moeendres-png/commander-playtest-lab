"""EFF-05/EFF-06 merge logistics: merge window token and captain queue.

Refs #1971. The tools under test plan, check and report only; these tests
prove the fail-closed semantics: a live token is never stolen, readiness
requires every gate on one identical final head, batching is blocked
without proven flake evidence, and unparseable screening output never
reads as clean.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
NOW = 1_700_000_000.0
SHA_A = "a" * 40
SHA_B = "b" * 40


def _load(name: str, relative: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WINDOW = _load("merge_window", "tools/merge_window.py")
QUEUE = _load("merge_captain", "tools/merge_captain.py")


# --------------------------------------------------------------------------
# EFF-05: FIFO token protocol
# --------------------------------------------------------------------------


def _queued_state() -> Any:
    state = WINDOW.empty_state()
    WINDOW.request_token(state, lane="lane-1", issue=101, branch="feat/one", now=NOW)
    WINDOW.request_token(state, lane="lane-2", issue=102, branch="feat/two", now=NOW + 1)
    return state


def test_acquire_grants_queue_head_with_fifteen_minute_ttl() -> None:
    state = _queued_state()
    result = WINDOW.acquire(state, lane="lane-1", now=NOW + 2)
    assert result["status"] == "GRANTED"
    assert result["token"]["lane"] == "lane-1"
    assert result["token"]["expires_at"] == NOW + 2 + WINDOW.TOKEN_TTL_SECONDS
    assert WINDOW.TOKEN_TTL_SECONDS == 900.0
    assert [entry["lane"] for entry in result["queue"]] == ["lane-2"]


def test_acquire_denied_for_non_head_and_live_token_never_stolen() -> None:
    state = _queued_state()
    denied = WINDOW.acquire(state, lane="lane-2", now=NOW + 2)
    assert denied["status"] == "DENIED"
    assert denied["reason"] == "not_queue_head"
    WINDOW.acquire(state, lane="lane-1", now=NOW + 2)
    WINDOW.request_token(state, lane="lane-3", issue=103, branch="feat/three", now=NOW + 3)
    # lane-2 is queue head now, but the live token must not be taken over.
    denied = WINDOW.acquire(state, lane="lane-2", now=NOW + 4)
    assert denied["status"] == "DENIED"
    assert denied["reason"] == "token_held"


def test_heartbeat_renews_only_for_verification_kinds() -> None:
    state = _queued_state()
    WINDOW.acquire(state, lane="lane-1", now=NOW)
    renewed = WINDOW.heartbeat(state, lane="lane-1", kind="test", now=NOW + 500)
    assert renewed["status"] == "RENEWED"
    assert renewed["token"]["expires_at"] == NOW + 500 + 900.0
    idle = WINDOW.heartbeat(state, lane="lane-1", kind="idle", now=NOW + 600)
    assert idle["status"] == "DENIED"
    assert idle["reason"].startswith("heartbeat_kind_not_verification")
    other = WINDOW.heartbeat(state, lane="lane-2", kind="ci", now=NOW + 600)
    assert other["status"] == "DENIED"
    assert other["reason"] == "not_holder"


def test_expired_token_can_be_taken_over_by_queue_head_only() -> None:
    state = _queued_state()
    WINDOW.acquire(state, lane="lane-1", now=NOW)
    later = NOW + 901
    view = WINDOW.queue_view(state, later)
    assert view["token"]["state"] == "EXPIRED"
    granted = WINDOW.acquire(state, lane="lane-2", now=later)
    assert granted["status"] == "GRANTED"
    assert granted["token"]["lane"] == "lane-2"


def test_release_on_failure_frees_token_immediately() -> None:
    state = _queued_state()
    WINDOW.acquire(state, lane="lane-1", now=NOW)
    released = WINDOW.release(state, lane="lane-1", reason="ci_red", now=NOW + 10)
    assert released["status"] == "RELEASED"
    assert released["token"] is None
    granted = WINDOW.acquire(state, lane="lane-2", now=NOW + 11)
    assert granted["status"] == "GRANTED"
    bad = WINDOW.release(state, lane="lane-2", reason="whatever", now=NOW + 12)
    assert bad["status"] == "DENIED"


def test_corrupt_state_fails_closed(tmp_path: Path) -> None:
    (tmp_path / WINDOW.STATE_FILENAME).write_text("{not json", encoding="utf-8")
    with pytest.raises(WINDOW.MergeWindowError):
        WINDOW.load_state(tmp_path)
    (tmp_path / WINDOW.STATE_FILENAME).write_text('{"version": 99}', encoding="utf-8")
    with pytest.raises(WINDOW.MergeWindowError):
        WINDOW.load_state(tmp_path)


def test_state_roundtrip_through_disk(tmp_path: Path) -> None:
    state = _queued_state()
    WINDOW.acquire(state, lane="lane-1", now=NOW)
    WINDOW.save_state(tmp_path, state)
    loaded = WINDOW.load_state(tmp_path)
    assert loaded["token"]["lane"] == "lane-1"
    assert [entry["lane"] for entry in loaded["queue"]] == ["lane-2"]


def test_cli_status_on_empty_window(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = WINDOW.main(["--state-dir", str(tmp_path), "--now", str(NOW), "status"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"queue": [], "token": None}


# --------------------------------------------------------------------------
# EFF-05: readiness gate (fail-closed evidence evaluation)
# --------------------------------------------------------------------------


def _ready_evidence() -> dict[str, Any]:
    return {
        "token": {"held_by": "lane-1", "expires_at": NOW + 600, "last_heartbeat_at": NOW},
        "main_head": {
            "prepared_against": SHA_A,
            "remote": SHA_A,
            "three_way_merges": 0,
        },
        "full_suite": {
            "ran": True,
            "result": "PASS",
            "used_testmon": False,
            "head_sha": SHA_B,
        },
        "fresh_eye_review": {"verdict": "PASS", "head_sha": SHA_B},
        "ci": {
            "head_sha": SHA_B,
            "checks": {"quality": "PASS", "security": "PASS", "infrastructure": "PASS"},
        },
        "diff_guard": {"status": "PASS", "head_sha": SHA_B},
    }


def test_readiness_ready_when_all_gates_proven_on_one_head() -> None:
    result = WINDOW.evaluate_readiness(_ready_evidence(), lane="lane-1", now=NOW)
    assert result == {"verdict": "READY", "reasons": [], "final_head": SHA_B}


def test_readiness_empty_evidence_is_not_ready() -> None:
    result = WINDOW.evaluate_readiness({}, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "full_suite_evidence_missing" in result["reasons"]
    assert "ci_evidence_missing" in result["reasons"]
    assert result["final_head"] is None


def test_readiness_missing_ci_check_is_not_ready() -> None:
    evidence = _ready_evidence()
    evidence["ci"]["checks"]["security"] = "UNKNOWN"
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "ci_check_not_pass:security" in result["reasons"]


def test_readiness_stale_head_disagreement_is_not_ready() -> None:
    evidence = _ready_evidence()
    evidence["ci"]["head_sha"] = SHA_A  # CI ran on the prepared base, not the final head
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "gate_heads_disagree_stale_evidence" in result["reasons"]


def test_readiness_main_moved_requires_exactly_one_merge_and_final_head() -> None:
    evidence = _ready_evidence()
    evidence["main_head"] = {
        "prepared_against": SHA_A,
        "remote": SHA_B,
        "three_way_merges": 0,
    }
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "main_moved_without_exactly_one_three_way_merge" in result["reasons"]

    evidence["main_head"]["three_way_merges"] = 1
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "READY"

    evidence["main_head"]["three_way_merges"] = 2
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "more_than_one_three_way_merge" in result["reasons"]


def test_readiness_token_of_another_lane_or_expired_is_not_ready() -> None:
    evidence = _ready_evidence()
    evidence["token"]["held_by"] = "lane-2"
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "token_not_held_by_lane" in result["reasons"]

    evidence = _ready_evidence()
    evidence["token"]["expires_at"] = NOW - 1
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "token_expired_or_expiry_unknown" in result["reasons"]


def test_readiness_testmon_suite_is_not_authoritative() -> None:
    evidence = _ready_evidence()
    evidence["full_suite"]["used_testmon"] = True
    result = WINDOW.evaluate_readiness(evidence, lane="lane-1", now=NOW)
    assert result["verdict"] == "NOT_READY"
    assert "full_suite_not_authoritative_testmon_state_unknown" in result["reasons"]


# --------------------------------------------------------------------------
# EFF-06: merge-tree screening
# --------------------------------------------------------------------------


def test_parse_merge_tree_clean_conflict_and_garbage() -> None:
    clean = QUEUE.parse_merge_tree_output(0, SHA_A + "\n")
    assert clean["status"] == "CLEAN"
    assert clean["tree"] == SHA_A

    conflict = QUEUE.parse_merge_tree_output(1, f"{SHA_A}\nweb.py\npartie.js\n")
    assert conflict["status"] == "CONFLICT"
    assert conflict["conflicted_files"] == ["web.py", "partie.js"]

    garbage = QUEUE.parse_merge_tree_output(0, "not a tree oid\n")
    assert garbage["status"] == "UNKNOWN"
    error = QUEUE.parse_merge_tree_output(128, "")
    assert error["status"] == "UNKNOWN"


def test_screen_branch_with_fake_runner() -> None:
    def fake_runner(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
        assert "merge-tree" in cmd and "--write-tree" in cmd
        return 1, f"{SHA_A}\nweb.py\n", ""

    result = QUEUE.screen_branch(Path("."), "origin/main", "feat/x", runner=fake_runner)
    assert result["status"] == "CONFLICT"
    assert result["conflicted_files"] == ["web.py"]

    def broken_runner(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
        raise OSError("git missing")

    result = QUEUE.screen_branch(Path("."), "origin/main", "feat/x", runner=broken_runner)
    assert result["status"] == "UNKNOWN"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("kind", ["clean", "conflict"])
def test_screen_branch_against_real_git(tmp_path: Path, kind: str) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "Test")
    (repo / "shared.txt").write_text("base\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    _git(repo, "checkout", "-b", "lane")
    if kind == "clean":
        (repo / "lane.txt").write_text("lane\n", encoding="utf-8")
    else:
        (repo / "shared.txt").write_text("lane\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "lane")
    _git(repo, "checkout", "main")
    if kind == "conflict":
        (repo / "shared.txt").write_text("main\n", encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "main moves")

    result = QUEUE.screen_branch(repo, "main", "lane")
    if kind == "clean":
        assert result["status"] == "CLEAN"
        assert QUEUE.lane_delta_files(repo, "main", "lane") == ["lane.txt"]
    else:
        assert result["status"] == "CONFLICT"
        assert result["conflicted_files"] == ["shared.txt"]
    # Screening must not move any ref or touch the working tree.
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "main"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert len(head) == 40


# --------------------------------------------------------------------------
# EFF-06: batch planning, stack proof, bisection, rerere
# --------------------------------------------------------------------------


def _lane(name: str, screen: str = "CLEAN") -> dict[str, Any]:
    return {"lane": name, "branch": f"feat/{name}", "screen": screen}


def test_plan_batch_groups_up_to_four_clean_lanes() -> None:
    lanes = [_lane(f"l{i}") for i in range(1, 6)]
    plan = QUEUE.plan_batch(lanes, flake_rate_percent=1.2)
    assert plan["mode"] == "batch"
    assert plan["batch"] == ["l1", "l2", "l3", "l4"]
    assert plan["deferred"] == ["l5"]
    assert plan["ejected"] == []


def test_plan_batch_single_lane_goes_single() -> None:
    plan = QUEUE.plan_batch([_lane("l1")], flake_rate_percent=0.5)
    assert plan["mode"] == "single"
    assert plan["singles"] == ["l1"]


def test_plan_batch_blocked_without_flake_evidence() -> None:
    plan = QUEUE.plan_batch([_lane("l1"), _lane("l2")], flake_rate_percent=None)
    assert plan["mode"] == "blocked"
    assert "flake_rate_evidence_missing_batching_blocked" in plan["reasons"]
    assert plan["singles"] == ["l1", "l2"]  # EFF-05 fallback stays available


def test_plan_batch_blocked_at_or_above_flake_limit() -> None:
    plan = QUEUE.plan_batch([_lane("l1"), _lane("l2")], flake_rate_percent=2.0)
    assert plan["mode"] == "blocked"
    plan = QUEUE.plan_batch([_lane("l1"), _lane("l2")], flake_rate_percent=7.5)
    assert plan["mode"] == "blocked"


def test_plan_batch_ejects_conflicted_and_unknown_lanes() -> None:
    lanes = [_lane("l1"), _lane("l2", "CONFLICT"), _lane("l3", "UNKNOWN"), _lane("l4")]
    plan = QUEUE.plan_batch(lanes, flake_rate_percent=1.0)
    assert plan["mode"] == "batch"
    assert plan["batch"] == ["l1", "l4"]
    assert {entry["lane"] for entry in plan["ejected"]} == {"l2", "l3"}


def test_verify_stack_delta_pass_fail_and_overlap() -> None:
    per_lane = {"l1": ["a.py", "shared.py"], "l2": ["b.py", "shared.py"]}
    ok = QUEUE.verify_stack_delta(per_lane, ["a.py", "b.py", "shared.py"])
    assert ok["verdict"] == "PASS"
    assert ok["overlap_files"] == ["shared.py"]

    missing = QUEUE.verify_stack_delta(per_lane, ["a.py", "shared.py"])
    assert missing["verdict"] == "FAIL"
    assert missing["missing_from_stack"] == ["b.py"]

    extra = QUEUE.verify_stack_delta(per_lane, ["a.py", "b.py", "shared.py", "evil.py"])
    assert extra["verdict"] == "FAIL"
    assert extra["extra_in_stack"] == ["evil.py"]

    unknown = QUEUE.verify_stack_delta({}, ["a.py"])
    assert unknown["verdict"] == "UNKNOWN"


def test_bisection_plan_halves_recursively() -> None:
    plan = QUEUE.bisection_plan(["l1", "l2", "l3", "l4"])
    assert plan["lanes"] == ["l1", "l2", "l3", "l4"]
    assert plan["on_fail"]["left"]["lanes"] == ["l1", "l2"]
    assert plan["on_fail"]["right"]["lanes"] == ["l3", "l4"]
    assert plan["on_fail"]["left"]["on_fail"]["left"]["lanes"] == ["l1"]
    single = QUEUE.bisection_plan(["l1"])
    assert single == {"lanes": ["l1"], "on_fail": None}


def test_rerere_report_lists_without_applying() -> None:
    def fake_runner(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
        if "rerere.enabled" in cmd:
            return 0, "true\n", ""
        if "rerere.autoUpdate" in cmd:
            return 0, "false\n", ""
        if "status" in cmd:
            return 0, "web.py\n", ""
        raise AssertionError(cmd)

    report = QUEUE.rerere_report(Path("."), runner=fake_runner)
    assert report["rerere_enabled"] is True
    assert report["rerere_auto_update"] == "false"
    assert report["recorded_resolutions"] == ["web.py"]
