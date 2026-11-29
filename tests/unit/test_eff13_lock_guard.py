"""Unit + fault tests for EFF-13 Lock Guard (flock + lease/heartbeat).

Fault coverage required by the issue: SIGKILL release, TTL expiry, cross-host
UNKNOWN, PID-reuse detection. STALE is only ever asserted with proof of death.
Refs #1973
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

from tools.heavy_lock_guard import (
    CrossHostLock,
    LeaseData,
    SingleHostLock,
    process_start_time,
)

skip_no_fcntl = pytest.mark.skipif(fcntl is None, reason="fcntl not available")
ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# process_start_time: real values, None (never a guess) for unknown processes
# ---------------------------------------------------------------------------


def test_process_start_time_self_is_plausible():
    start = process_start_time(os.getpid())
    assert start is not None
    assert 0 < start <= time.time()


def test_process_start_time_unknown_pid_is_none():
    assert process_start_time(999_999_999) is None


# ---------------------------------------------------------------------------
# Single-host flock
# ---------------------------------------------------------------------------


@skip_no_fcntl
def test_single_host_acquire_release_and_probe(tmp_path: Path):
    lock_file = tmp_path / "a.lock"
    lock = SingleHostLock(lock_file)
    assert lock.release() is False  # nothing held yet
    assert lock.acquire(blocking=True) is True
    assert lock.is_held_by_anyone() is True
    other = SingleHostLock(lock_file)
    assert other.acquire(blocking=False) is False
    assert lock.release() is True
    assert lock.is_held_by_anyone() is False
    assert other.acquire(blocking=False) is True
    other.release()


@skip_no_fcntl
def test_single_host_context_manager(tmp_path: Path):
    lock_file = tmp_path / "ctx.lock"
    with SingleHostLock(lock_file) as lock:
        assert lock.is_held_by_anyone() is True
    assert SingleHostLock(lock_file).is_held_by_anyone() is False


@skip_no_fcntl
def test_single_host_sigkill_releases_flock(tmp_path: Path):
    """Fault test: a SIGKILLed holder's flock is released by the kernel."""
    lock_file = tmp_path / "sigkill.lock"
    child_code = (
        "import sys, time\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from pathlib import Path\n"
        "from tools.heavy_lock_guard import SingleHostLock\n"
        f"lock = SingleHostLock(Path({str(lock_file)!r}))\n"
        "assert lock.acquire(blocking=True)\n"
        "print('READY', flush=True)\n"
        "time.sleep(60)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", child_code],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        assert proc.stdout.readline().strip() == "READY"
        assert SingleHostLock(lock_file).is_held_by_anyone() is True
        proc.kill()  # SIGKILL: no cleanup runs in the child
        proc.wait(timeout=10)
        assert SingleHostLock(lock_file).is_held_by_anyone() is False
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


# ---------------------------------------------------------------------------
# Cross-host lease/heartbeat
# ---------------------------------------------------------------------------


def _write_lease(lock_dir: Path, lease: LeaseData) -> None:
    lock_dir.mkdir(parents=True, exist_ok=True)
    with open(lock_dir / "lease.json", "w", encoding="utf-8") as f:
        json.dump(lease.__dict__, f)


def _dead_pid_lease(tmp_path: Path) -> LeaseData:
    """Lease of a process that provably lived (real start time) and died."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        start = process_start_time(child.pid)
        assert start is not None
        pid = child.pid
    finally:
        child.kill()
        child.wait(timeout=10)
    old = time.time() - 500
    return LeaseData(
        host_id="h",
        boot_id="b",
        pid=pid,
        pid_start_time=start,
        acquired_at=old,
        heartbeat_at=old,
        ttl_sec=90,
    )


def test_cross_host_free_acquire_release(tmp_path: Path):
    lock_dir = tmp_path / "lock"
    lock = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    )
    assert lock.check_state() == "FREE"
    assert lock.acquire() == "HELD"
    assert lock.check_state() == "HELD"
    assert lock.release() is True
    assert lock.check_state() == "FREE"
    assert lock.release() is False  # second release owns nothing


def test_cross_host_two_contenders_second_gets_unknown(tmp_path: Path):
    lock_dir = tmp_path / "lock"
    first = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    )
    assert first.acquire() == "HELD"
    second = CrossHostLock(lock_dir, host_id="h", boot_id="b", pid=424_242, pid_start_time=None)
    assert second.acquire() == "UNKNOWN"  # live holder: never a steal
    assert second.check_state() == "HELD"
    first.release()


def test_cross_host_reentrant_same_process(tmp_path: Path):
    lock_dir = tmp_path / "lock"
    start = process_start_time(os.getpid())
    one = CrossHostLock(lock_dir, host_id="h", boot_id="b", pid=os.getpid(), pid_start_time=start)
    two = CrossHostLock(lock_dir, host_id="h", boot_id="b", pid=os.getpid(), pid_start_time=start)
    assert one.acquire() == "HELD"
    assert two.acquire() == "HELD"
    one.release()


def test_cross_host_live_holder_expired_heartbeat_is_unknown_not_stale(tmp_path: Path):
    """Live pid + stale heartbeat: UNKNOWN (fail-closed), acquire must not steal."""
    lock_dir = tmp_path / "lock"
    old = time.time() - 500
    _write_lease(
        lock_dir,
        LeaseData(
            host_id="h",
            boot_id="b",
            pid=os.getpid(),
            pid_start_time=process_start_time(os.getpid()),
            acquired_at=old,
            heartbeat_at=old,
            ttl_sec=90,
        ),
    )
    lock = CrossHostLock(lock_dir, host_id="h", boot_id="b", pid=424_242, pid_start_time=None)
    assert lock.check_state() == "UNKNOWN"
    assert lock.acquire() == "UNKNOWN"


def test_cross_host_dead_holder_expired_heartbeat_is_stale_and_reclaimable(tmp_path: Path):
    """TTL expiry + proven-dead pid on this host/boot: STALE, reclaim succeeds."""
    lock_dir = tmp_path / "lock"
    _write_lease(lock_dir, _dead_pid_lease(tmp_path))
    lock = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    )
    assert lock.check_state() == "STALE"
    assert lock.acquire() == "HELD"
    assert lock.check_state() == "HELD"
    assert lock.release() is True


def test_cross_host_pid_reuse_counts_as_dead(tmp_path: Path):
    """Live pid but a different start time = recycled pid: holder is dead."""
    lock_dir = tmp_path / "lock"
    old = time.time() - 500
    real_start = process_start_time(os.getpid())
    assert real_start is not None
    _write_lease(
        lock_dir,
        LeaseData(
            host_id="h",
            boot_id="b",
            pid=os.getpid(),
            pid_start_time=real_start - 10_000,  # impossible start for this pid
            acquired_at=old,
            heartbeat_at=old,
            ttl_sec=90,
        ),
    )
    lock = CrossHostLock(lock_dir, host_id="h", boot_id="b", pid=424_242, pid_start_time=None)
    assert lock.check_state() == "STALE"


def test_cross_host_foreign_host_expired_is_unknown(tmp_path: Path):
    """Foreign host/boot: liveness is unprovable here — UNKNOWN, never STALE."""
    lock_dir = tmp_path / "lock"
    old = time.time() - 500
    _write_lease(
        lock_dir,
        LeaseData(
            host_id="other-host",
            boot_id="other-boot",
            pid=1111,
            pid_start_time=old,
            acquired_at=old,
            heartbeat_at=old,
            ttl_sec=90,
        ),
    )
    lock = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    )
    assert lock.check_state() == "UNKNOWN"
    assert lock.acquire() == "UNKNOWN"


def test_cross_host_dir_without_lease_is_unknown_not_free(tmp_path: Path):
    """P3 (review 7247364970): the mkdir/write gap must not read as FREE.

    A lock directory that exists without a lease means a holder between the
    atomic mkdir and its lease write (or a crashed writer) — UNKNOWN, and an
    acquire must not steal the slot.
    """
    lock_dir = tmp_path / "lock"
    lock_dir.mkdir()
    lock = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    )
    assert lock.check_state() == "UNKNOWN"
    assert lock.acquire() == "UNKNOWN"


def test_cross_host_corrupt_lease_is_unknown(tmp_path: Path):
    lock_dir = tmp_path / "lock"
    lock_dir.mkdir()
    (lock_dir / "lease.json").write_text("this is not json", encoding="utf-8")
    lock = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    )
    assert lock.check_state() == "UNKNOWN"
    assert lock.acquire() == "UNKNOWN"


def test_cross_host_heartbeat_renews_and_stops_on_release(tmp_path: Path):
    lock_dir = tmp_path / "lock"
    lock = CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
        ttl_sec=3,
    )
    assert lock.acquire() == "HELD"
    first = lock._read_lease()
    assert first is not None
    time.sleep(1.6)  # heartbeat interval is ttl/6 = 0.5 s (min-clamped to 1.0)
    renewed = lock._read_lease()
    assert renewed is not None
    assert renewed.heartbeat_at > first.heartbeat_at
    assert lock.release() is True
    assert lock._heartbeat_thread is None  # thread stopped and cleared
    assert lock.check_state() == "FREE"


def test_cross_host_context_manager(tmp_path: Path):
    lock_dir = tmp_path / "lock"
    with CrossHostLock(
        lock_dir,
        host_id="h",
        boot_id="b",
        pid=os.getpid(),
        pid_start_time=process_start_time(os.getpid()),
    ) as lock:
        assert lock.check_state() == "HELD"
    assert CrossHostLock(lock_dir, host_id="h", boot_id="b").check_state() == "FREE"
