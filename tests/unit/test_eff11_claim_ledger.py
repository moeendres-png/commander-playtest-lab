"""Unit tests for EFF-11: zero-REST head checks + Option A claim ledger.

The git-ref tests run against a real local bare remote (no network): two
clones share one refs/coordination/claims ref, and git's non-fast-forward
rejection is the double-claim protection under test.
Refs #1973
"""

import json
import os
import subprocess
from pathlib import Path

import pytest
from scripts.claim_lane import (
    ClaimConflict,
    ClaimLedger,
    ClaimLedgerError,
    GitRefClaimStore,
    LocalClaimStore,
    get_main_head_sha,
    render_claims_table,
)

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@localhost",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@localhost",
}


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, env=GIT_ENV
    )
    assert res.returncode == 0, f"git {' '.join(args)} failed: {res.stderr}"
    return res.stdout.strip()


def _runner(stdout: str, returncode: int = 0):
    def _run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr="")

    return _run


# ---------------------------------------------------------------------------
# Head checks
# ---------------------------------------------------------------------------


def test_get_main_head_sha_parses_ls_remote():
    runner = _runner("0a4e09b5a88b5184ce8193c898311e96d8488604\trefs/heads/main\n")
    assert get_main_head_sha(runner=runner) == "0a4e09b5a88b5184ce8193c898311e96d8488604"


def test_get_main_head_sha_empty_output_raises():
    with pytest.raises(RuntimeError):
        get_main_head_sha(runner=_runner(""))


def test_get_main_head_sha_against_real_remote(tmp_path: Path):
    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-b", "main")
    (seed / "f.txt").write_text("x", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "init")
    bare = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", str(bare))
    _git(seed, "push", str(bare), "main")
    head = _git(seed, "rev-parse", "HEAD")
    assert get_main_head_sha(remote=str(bare)) == head


# ---------------------------------------------------------------------------
# Local store: fail-closed, optimistic concurrency
# ---------------------------------------------------------------------------


def test_local_store_roundtrip_and_conflicts(tmp_path: Path):
    ledger = ClaimLedger(LocalClaimStore(tmp_path / "claims.json"))
    assert ledger.acquire_claim("1973", "lane-a", "feat/a", "sha1") is True
    assert ledger.acquire_claim("1973", "lane-a", "feat/a", "sha1") is True  # re-entrant
    assert ledger.acquire_claim("1973", "lane-b", "feat/b", "sha1") is False
    assert ledger.release_claim("1973", "lane-b") is False  # not the holder
    assert ledger.release_claim("1973", "lane-a") is True
    assert ledger.acquire_claim("1973", "lane-b", "feat/b", "sha1") is True


def test_local_store_corrupt_file_fails_closed(tmp_path: Path):
    path = tmp_path / "claims.json"
    path.write_text("{ not json", encoding="utf-8")
    ledger = ClaimLedger(LocalClaimStore(path))
    with pytest.raises(ClaimLedgerError):
        ledger.load_claims()
    with pytest.raises(ClaimLedgerError):
        ledger.acquire_claim("1", "lane", "feat/x", "sha")


def test_local_store_write_conflict_on_stale_version(tmp_path: Path):
    store = LocalClaimStore(tmp_path / "claims.json")
    data, version = store.read()
    store.write(data, version)
    with pytest.raises(ClaimConflict):
        store.write(data, version)  # version moved on


def test_interface_ownership_blocks_second_lane(tmp_path: Path):
    ledger = ClaimLedger(LocalClaimStore(tmp_path / "claims.json"))
    assert ledger.acquire_claim("1", "lane-a", "feat/a", "s", interface="bridge-api") is True
    # Same interface, different issue, different lane: blocked.
    assert ledger.acquire_claim("2", "lane-b", "feat/b", "s", interface="bridge-api") is False
    # Different interface (or none): fine.
    assert ledger.acquire_claim("2", "lane-b", "feat/b", "s") is True


# ---------------------------------------------------------------------------
# Git-ref store (Option A) against a real bare remote
# ---------------------------------------------------------------------------


@pytest.fixture()
def two_clones(tmp_path: Path):
    bare = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", str(bare))
    clones = []
    for name in ("clone-a", "clone-b"):
        clone = tmp_path / name
        res = subprocess.run(
            ["git", "clone", "-q", str(bare), str(clone)],
            capture_output=True,
            text=True,
            env=GIT_ENV,
        )
        assert res.returncode == 0, res.stderr
        clones.append(clone)
    return clones


def test_git_ref_store_two_lanes_one_claim(two_clones):
    clone_a, clone_b = two_clones
    ledger_a = ClaimLedger(GitRefClaimStore(clone_a))
    ledger_b = ClaimLedger(GitRefClaimStore(clone_b))

    assert ledger_a.acquire_claim("1973", "lane-a", "feat/a", "sha") is True
    # Lane B reads the LIVE state from the ref: the claim is taken.
    assert ledger_b.acquire_claim("1973", "lane-b", "feat/b", "sha") is False
    # A different issue is free for lane B.
    assert ledger_b.acquire_claim("1971", "lane-b", "feat/b", "sha") is True
    # Release by A lets B take over.
    assert ledger_a.release_claim("1973", "lane-a") is True
    assert ledger_b.acquire_claim("1973", "lane-b", "feat/b", "sha") is True


def test_git_ref_store_stale_write_is_conflict(two_clones):
    clone_a, clone_b = two_clones
    store_a = GitRefClaimStore(clone_a)
    store_b = GitRefClaimStore(clone_b)
    data_a, version_a = store_a.read()
    data_b, version_b = store_b.read()
    assert version_a == version_b  # both start from the same (empty) state
    data_b["claims"]["1"] = {"lane_id": "b", "state": "ACTIVE"}
    store_b.write(data_b, version_b)
    data_a["claims"]["2"] = {"lane_id": "a", "state": "ACTIVE"}
    with pytest.raises(ClaimConflict):
        store_a.write(data_a, version_a)  # non-fast-forward: rejected


def test_git_ref_store_ledger_lives_on_ref_not_branch(two_clones):
    clone_a, _ = two_clones
    ledger = ClaimLedger(GitRefClaimStore(clone_a))
    assert ledger.acquire_claim("1973", "lane-a", "feat/a", "sha") is True
    _git(clone_a, "fetch", "origin", "+refs/coordination/claims:refs/coordination/claims")
    raw = _git(clone_a, "show", "refs/coordination/claims:claims.json")
    data = json.loads(raw)
    assert data["claims"]["1973"]["lane_id"] == "lane-a"


def test_render_claims_table_lists_active_only(tmp_path: Path):
    ledger = ClaimLedger(LocalClaimStore(tmp_path / "claims.json"))
    ledger.acquire_claim("1973", "lane-a", "feat/a", "sha")
    ledger.acquire_claim("1971", "lane-b", "feat/b", "sha")
    ledger.release_claim("1971", "lane-b")
    table = render_claims_table(ledger.load_claims())
    assert "#1973" in table and "lane-a" in table
    assert "#1971" not in table  # released claims are not active
