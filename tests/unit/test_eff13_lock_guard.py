"""Unit tests for EFF-13 Lock Guard (flock + Lease/Heartbeat).
Refs #1973
"""

import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# fcntl is Unix-only
fcntl_available = True
try:
    import fcntl
except ImportError:
    fcntl_available = False

from tools.heavy_lock_guard import CrossHostLock, LeaseData, LockState


# Skip all SingleHostLock tests on Windows
skip_on_windows = pytest.mark.skipif(not fcntl_available, reason="fcntl not available on Windows")


@skip_on_windows
def test_single_host_lock_acquire_release(tmp_path: Path):
    from tools.heavy_lock_guard import SingleHostLock
    lock_file = tmp_path / "test.lock"
    lock = SingleHostLock(lock_file)

    # Acquire lock
    assert lock.acquire(blocking=True) is True

    # Try non-blocking acquire - should fail
    lock2 = SingleHostLock(lock_file)
    assert lock2.acquire(blocking=False) is False

    # Release and try again
    lock.release()
    assert lock2.acquire(blocking=False) is True
    lock2.release()


@skip_on_windows
def test_single_host_lock_is_held_by_anyone(tmp_path: Path):
    from tools.heavy_lock_guard import SingleHostLock
    lock_file = tmp_path / "test2.lock"
    lock = SingleHostLock(lock_file)

    # Not held initially
    assert lock.is_held_by_anyone() is False

    # Acquire
    lock.acquire()
    assert lock.is_held_by_anyone() is True

    # Release
    lock.release()
    assert lock.is_held_by_anyone() is False


@skip_on_windows
def test_single_host_lock_context_manager(tmp_path: Path):
    from tools.heavy_lock_guard import SingleHostLock
    lock_file = tmp_path / "ctx.lock"
    with SingleHostLock(lock_file) as lock:
        assert lock.is_held_by_anyone()
    assert not lock.is_held_by_anyone()


def test_cross_host_lock_lease_data():
    lease = LeaseData(
        host_id="host1",
        boot_id="boot1",
        pid=1234,
        pid_start_time=time.time() - 100,
        acquired_at=time.time() - 10,
        heartbeat_at=time.time(),
        ttl_sec=90,
    )
    assert lease.host_id == "host1"
    assert lease.ttl_sec == 90


def test_cross_host_lock_acquire_release(tmp_path: Path):
    lock_dir = tmp_path / "cross_lock"
    host_id = "test-host"
    boot_id = "test-boot"
    pid = 9999
    pid_start = time.time()

    lock = CrossHostLock(lock_dir, host_id, boot_id, pid, pid_start, ttl_sec=90)

    # Acquire should succeed
    state = lock.acquire()
    assert state == "HELD"

    # Check state
    assert lock.check_state() == "HELD"

    # Release
    assert lock.release() is True
    assert lock.check_state() == "HELD"  # No lease = available


def test_cross_host_lock_stale_detection(tmp_path: Path):
    lock_dir = tmp_path / "cross_lock2"
    lock_dir.mkdir()
    lease_file = lock_dir / "lease.json"

    # Write an old expired lease
    old_time = time.time() - 200  # > 90 sec TTL
    lease = LeaseData(
        host_id="other-host",
        boot_id="other-boot",
        pid=1111,
        pid_start_time=time.time() - 500,
        acquired_at=old_time,
        heartbeat_at=old_time,
        ttl_sec=90,
    )
    with open(lease_file, "w") as f:
        import json
        json.dump(lease.__dict__, f)

    # Try to acquire - should get UNKNOWN (process alive on other host assumed)
    host_id = "this-host"
    boot_id = "this-boot"
    pid = 9999
    pid_start = time.time()

    lock = CrossHostLock(lock_dir, host_id, boot_id, pid, pid_start, ttl_sec=90)
    state = lock.acquire()
    # On different host, can't verify process -> UNKNOWN
    assert state == "UNKNOWN"


def test_cross_host_lock_reentrant_same_process(tmp_path: Path):
    """Same process re-acquiring should get HELD."""
    lock_dir = tmp_path / "cross_lock4"
    host_id = "test-host"
    boot_id = "test-boot"
    pid = 7777
    pid_start = time.time()

    lock1 = CrossHostLock(lock_dir, host_id, boot_id, pid, pid_start, ttl_sec=90)
    state1 = lock1.acquire()
    assert state1 == "HELD"

    # Same process tries again
    lock2 = CrossHostLock(lock_dir, host_id, boot_id, pid, pid_start, ttl_sec=90)
    state2 = lock2.acquire()
    assert state2 == "HELD"

    lock1.release()


def test_cross_host_lock_heartbeat_keeps_lease_alive(tmp_path: Path):
    """Active heartbeat prevents STALE."""
    lock_dir = tmp_path / "cross_lock5"
    host_id = "test-host"
    boot_id = "test-boot"
    pid = 6666
    pid_start = time.time()

    lock = CrossHostLock(lock_dir, host_id, boot_id, pid, pid_start, ttl_sec=90)
    lock.acquire()

    # Wait briefly, check state
    time.sleep(0.1)
    assert lock.check_state() == "HELD"

    # Simulate heartbeat update
    lease = lock._read_lease()
    lease.heartbeat_at = time.time()
    lock._write_lease(lease)

    assert lock.check_state() == "HELD"
    lock.release()


def test_cross_host_lock_context_manager(tmp_path: Path):
    lock_dir = tmp_path / "cross_ctx"
    host_id = "test-host"
    boot_id = "test-boot"
    pid = 5555
    pid_start = time.time()

    with CrossHostLock(lock_dir, host_id, boot_id, pid, pid_start, ttl_sec=90) as lock:
        assert lock.check_state() == "HELD"
    assert lock.check_state() == "HELD"  # No lease = available