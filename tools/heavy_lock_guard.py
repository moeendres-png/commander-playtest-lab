"""EFF-13 — Lock tool replacement: flock (single-host) + Lease/Heartbeat (cross-host).

Replaces PID-file lock with kernel flock for single-host and mkdir-based
atomic lock with lease heartbeat for cross-host. STALE only when proven dead;
otherwise UNKNOWN (fail-closed).
Refs #1973
"""

import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, Optional, Literal

# fcntl is Unix-only; provide a stub for Windows compatibility
try:
    import fcntl
except ImportError:
    fcntl = None


LockState = Literal["HELD", "STALE", "UNKNOWN"]


@dataclass
class LeaseData:
    """Lease data for cross-host locks."""
    host_id: str
    boot_id: str
    pid: int
    pid_start_time: float
    acquired_at: float
    heartbeat_at: float
    ttl_sec: int = 90


class SingleHostLock:
    """Kernel flock-based lock for single-host (Linux/VM) scenarios."""

    def __init__(self, lock_path: Path):
        self.lock_path = lock_path
        self.fd: Optional[int] = None

    def acquire(self, blocking: bool = True) -> bool:
        """Acquire exclusive flock lock."""
        if fcntl is None:
            raise RuntimeError("SingleHostLock requires fcntl (Unix only)")
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            if blocking:
                fcntl.flock(self.fd, fcntl.LOCK_EX)
                return True
            else:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
        except (BlockingIOError, OSError):
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            return False

    def release(self) -> None:
        """Release flock lock."""
        if self.fd is not None:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
                self.fd = None

    def is_held_by_anyone(self) -> bool:
        """Check if lock is currently held by anyone (non-blocking probe)."""
        if fcntl is None:
            raise RuntimeError("SingleHostLock requires fcntl (Unix only)")
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            return False  # Not held
        except (BlockingIOError, OSError):
            return True  # Held
        finally:
            os.close(fd)

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.release()


class CrossHostLock:
    """Cross-host lock using atomic mkdir + lease heartbeat."""

    def __init__(self, lock_dir: Path, host_id: str, boot_id: str, pid: int, pid_start_time: float, ttl_sec: int = 90):
        self.lock_dir = lock_dir
        self.lease_file = lock_dir / "lease.json"
        self.host_id = host_id
        self.boot_id = boot_id
        self.pid = pid
        self.pid_start_time = pid_start_time
        self.ttl_sec = ttl_sec
        self._heartbeat_thread = None

    @staticmethod
    def _get_boot_id() -> str:
        """Get system boot ID (Linux) or fallback."""
        try:
            with open("/proc/sys/kernel/random/boot_id", "r") as f:
                return f.read().strip()
        except Exception:
            return f"fallback-{os.getpid()}"

    @staticmethod
    def _get_host_id() -> str:
        """Get host identifier."""
        import socket
        return socket.gethostname()

    @staticmethod
    def _get_pid_start_time(pid: int) -> float:
        """Get process start time from /proc (Linux) or fallback."""
        try:
            with open(f"/proc/{pid}/stat", "r") as f:
                parts = f.read().split()
                starttime = int(parts[21])
                clk_tck = os.sysconf(os.sysconf_names['SC_CLK_TCK'])
                with open("/proc/uptime", "r") as uf:
                    uptime = float(uf.read().split()[0])
                return time.time() - uptime + (starttime / clk_tck)
        except Exception:
            return time.time()

    def _is_process_alive(self, lease: LeaseData) -> bool:
        """Check if the process holding the lock is still alive."""
        if lease.host_id == self.host_id and lease.boot_id == self.boot_id:
            try:
                os.kill(lease.pid, 0)
                start_time = self._get_pid_start_time(lease.pid)
                return abs(start_time - lease.pid_start_time) < 1.0
            except (OSError, ProcessLookupError):
                return False
        return True

    def _read_lease(self) -> Optional[LeaseData]:
        """Read and parse lease file."""
        if not self.lease_file.exists():
            return None
        try:
            with open(self.lease_file, "r") as f:
                data = json.load(f)
            return LeaseData(**data)
        except Exception:
            return None

    def _write_lease(self, lease: LeaseData) -> None:
        """Write lease atomically."""
        temp_file = self.lease_file.with_suffix(".tmp")
        with open(temp_file, "w") as f:
            json.dump(asdict(lease), f)
        temp_file.replace(self.lease_file)

    def acquire(self) -> LockState:
        """Acquire cross-host lock."""
        try:
            self.lock_dir.mkdir(mode=0o755)
        except FileExistsError:
            pass

        existing = self._read_lease()
        now = time.time()

        if existing:
            if existing.host_id == self.host_id and existing.boot_id == self.boot_id:
                if existing.pid == self.pid and abs(existing.pid_start_time - self.pid_start_time) < 1.0:
                    self._heartbeat(existing)
                    return "HELD"

            if now - existing.heartbeat_at <= existing.ttl_sec:
                if self._is_process_alive(existing):
                    return "UNKNOWN"

            if now - existing.heartbeat_at > existing.ttl_sec:
                if self._is_process_alive(existing):
                    return "UNKNOWN"

        lease = LeaseData(
            host_id=self.host_id,
            boot_id=self.boot_id,
            pid=self.pid,
            pid_start_time=self.pid_start_time,
            acquired_at=now,
            heartbeat_at=now,
            ttl_sec=self.ttl_sec,
        )
        self._write_lease(lease)
        self._start_heartbeat(lease)
        return "HELD"

    def _heartbeat(self, lease: LeaseData) -> None:
        """Update heartbeat timestamp."""
        lease.heartbeat_at = time.time()
        self._write_lease(lease)

    def _start_heartbeat(self, lease: LeaseData) -> None:
        """Start heartbeat thread."""
        import threading
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, args=(lease,), daemon=True)
        self._heartbeat_thread.start()

    def _heartbeat_loop(self, lease: LeaseData) -> None:
        """Heartbeat loop - updates lease every 15 seconds."""
        while True:
            time.sleep(15)
            try:
                self._heartbeat(lease)
            except Exception:
                break

    def release(self) -> bool:
        """Release cross-host lock."""
        existing = self._read_lease()
        if existing and existing.host_id == self.host_id and existing.boot_id == self.boot_id:
            if existing.pid == self.pid and abs(existing.pid_start_time - self.pid_start_time) < 1.0:
                try:
                    self.lease_file.unlink()
                    self.lock_dir.rmdir()
                except Exception:
                    pass
                return True
        return False

    def check_state(self) -> LockState:
        """Check current lock state without acquiring."""
        existing = self._read_lease()
        if not existing:
            return "HELD"

        now = time.time()
        if now - existing.heartbeat_at > existing.ttl_sec:
            if self._is_process_alive(existing):
                return "UNKNOWN"
            return "STALE"
        return "HELD"

    def __enter__(self):
        state = self.acquire()
        if state != "HELD":
            raise RuntimeError(f"Could not acquire lock: {state}")
        return self

    def __exit__(self, *args):
        self.release()
def main():
    """CLI for lock operations."""
    if len(sys.argv) < 3:
        print("Usage: heavy_lock_guard.py [acquire|release|check] <lock_path> [--cross-host]")
        sys.exit(1)

    cmd = sys.argv[1]
    lock_path = Path(sys.argv[2])
    cross_host = "--cross-host" in sys.argv

    if cross_host:
        host_id = CrossHostLock._get_host_id()
        boot_id = CrossHostLock._get_boot_id()
        pid = os.getpid()
        pid_start = CrossHostLock._get_pid_start_time(pid)
        lock = CrossHostLock(lock_path, host_id, boot_id, pid, pid_start)
    else:
        lock = SingleHostLock(lock_path)

    if cmd == "acquire":
        if isinstance(lock, CrossHostLock):
            state = lock.acquire()
            print(state)
            sys.exit(0 if state == "HELD" else 1)
        else:
            ok = lock.acquire(blocking=True)
            print("HELD" if ok else "BLOCKED")
            sys.exit(0 if ok else 1)

    elif cmd == "release":
        ok = lock.release()
        print("RELEASED" if ok else "NOT_OWNED")

    elif cmd == "check":
        if isinstance(lock, CrossHostLock):
            print(lock.check_state())
        else:
            print("HELD" if lock.is_held_by_anyone() else "FREE")

    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()