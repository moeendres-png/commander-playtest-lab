"""EFF-13 — Lock tool replacement: flock (single-host) + lease/heartbeat (cross-host).

Single-host (Linux/VM): a kernel ``flock(LOCK_EX)`` file descriptor held for the
holder's lifetime; probed non-blockingly. The kernel releases it on SIGKILL, and
it is PID-namespace agnostic.

Cross-host: atomic lock-directory creation (``mkdir``) plus a ``lease.json``
{host_id, boot_id, pid, pid_start_time, acquired_at, heartbeat_at, ttl_sec}
renewed every 15 s by a heartbeat thread (temp -> fsync -> os.replace).

State semantics (fail-closed):
- ``HELD``  — a lease exists and its heartbeat is fresh (now - heartbeat <= ttl).
- ``STALE`` — heartbeat expired AND, for a lease from this host and boot, the
  recorded (pid, pid_start_time) is proven dead. Only a proven-STALE lease may
  be reclaimed, and only on the host that can prove it.
- ``FREE``  — no lock directory exists.
- ``UNKNOWN`` — everything else (foreign host, unprovable liveness, corrupt
  lease, a lock directory whose lease has not been written yet). UNKNOWN
  never steals a lock.

Process start times come from /proc on Linux and from GetProcessTimes on
Windows; when no reliable start time exists the answer is None, which makes
liveness "unknown" — never a guessed timestamp (a guessed start time would
declare live holders dead, the exact false-STALE failure this tool replaces).

Refs #1973
"""

import ctypes
import json
import os
import socket
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

# fcntl is Unix-only; SingleHostLock raises a clear error where it is missing.
try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]


LockState = Literal["HELD", "STALE", "FREE", "UNKNOWN"]

_HEARTBEAT_INTERVAL_SEC = 15.0
_START_TIME_TOLERANCE_SEC = 2.0


def process_start_time(pid: int) -> float | None:
    """Epoch start time of ``pid`` from the OS, or None when not determinable.

    Linux: /proc/<pid>/stat starttime (clock ticks since boot) converted with
    /proc/uptime. Windows: kernel32 GetProcessTimes creation FILETIME.
    Returning None (instead of a guess) is the fail-closed contract.
    """
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
                parts = f.read().rsplit(")", 1)[1].split()
            # parts[0] is field 3 (state); starttime is field 22 -> index 19 here.
            start_ticks = int(parts[19])
            clk_tck = os.sysconf("SC_CLK_TCK")
            with open("/proc/uptime", encoding="utf-8") as uf:
                uptime = float(uf.read().split()[0])
            return time.time() - uptime + (start_ticks / clk_tck)
        except Exception:
            return None
    if sys.platform == "win32":  # pragma: no cover - exercised on Windows only
        try:
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
            if not handle:
                return None
            try:
                creation = ctypes.c_ulonglong()
                exit_t = ctypes.c_ulonglong()
                kernel_t = ctypes.c_ulonglong()
                user_t = ctypes.c_ulonglong()
                ok = kernel32.GetProcessTimes(
                    handle,
                    ctypes.byref(creation),
                    ctypes.byref(exit_t),
                    ctypes.byref(kernel_t),
                    ctypes.byref(user_t),
                )
                if not ok:
                    return None
                # FILETIME: 100-ns intervals since 1601-01-01; epoch offset 11644473600 s.
                return creation.value / 10_000_000.0 - 11_644_473_600.0
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return None
    return None


def current_boot_id() -> str:
    """Boot identity of this machine.

    Linux: the kernel boot_id. Windows: the machine GUID (stable per Windows
    installation) — the (pid, pid_start_time) pair still carries the liveness
    proof, and any mismatch degrades to UNKNOWN, never to a false STALE.
    """
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    if sys.platform == "win32":  # pragma: no cover - Windows only
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography"
            ) as key:
                value, _ = winreg.QueryValueEx(key, "MachineGuid")
                return f"win-machine-{value}"
        except Exception:
            pass
    return f"unknown-boot-{socket.gethostname()}"


def current_host_id() -> str:
    return socket.gethostname()


@dataclass
class LeaseData:
    """Lease data for cross-host locks (issue EFF-13 field set)."""

    host_id: str
    boot_id: str
    pid: int
    pid_start_time: float | None
    acquired_at: float
    heartbeat_at: float
    ttl_sec: int = 90


class SingleHostLock:
    """Kernel flock-based lock for single-host (Linux/VM) scenarios."""

    def __init__(self, lock_path: Path):
        self.lock_path = lock_path
        self.fd: int | None = None

    def acquire(self, blocking: bool = True) -> bool:
        """Acquire the exclusive flock; False when a non-blocking try fails."""
        if fcntl is None:
            raise RuntimeError("SingleHostLock requires fcntl (Unix only)")
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, OSError):
            os.close(fd)
            return False
        self.fd = fd
        return True

    def release(self) -> bool:
        """Release the flock. True when this object actually held it."""
        if self.fd is None:
            return False
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)
            self.fd = None
        return True

    def is_held_by_anyone(self) -> bool:
        """Non-blocking probe: True while any process holds the flock."""
        if fcntl is None:
            raise RuntimeError("SingleHostLock requires fcntl (Unix only)")
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            return False
        except (BlockingIOError, OSError):
            return True
        finally:
            os.close(fd)

    def __enter__(self) -> "SingleHostLock":
        if not self.acquire():
            raise RuntimeError("Could not acquire single-host lock")
        return self

    def __exit__(self, *args: Any) -> None:
        self.release()


class CrossHostLock:
    """Cross-host lock: atomic mkdir + lease heartbeat, STALE only when proven."""

    def __init__(
        self,
        lock_dir: Path,
        host_id: str | None = None,
        boot_id: str | None = None,
        pid: int | None = None,
        pid_start_time: float | None = None,
        ttl_sec: int = 90,
    ):
        self.lock_dir = lock_dir
        self.lease_file = lock_dir / "lease.json"
        self.host_id = host_id if host_id is not None else current_host_id()
        self.boot_id = boot_id if boot_id is not None else current_boot_id()
        self.pid = pid if pid is not None else os.getpid()
        if pid_start_time is not None:
            self.pid_start_time: float | None = pid_start_time
        else:
            self.pid_start_time = process_start_time(self.pid)
        self.ttl_sec = ttl_sec
        self._heartbeat_thread: threading.Thread | None = None
        self._heartbeat_stop = threading.Event()
        self._owns_lease = False

    # -- liveness ---------------------------------------------------------
    def _process_state(self, lease: LeaseData) -> Literal["alive", "dead", "unknown"]:
        """Prove a lease holder alive/dead; 'unknown' whenever proof is impossible."""
        if lease.host_id != self.host_id or lease.boot_id != self.boot_id:
            return "unknown"  # foreign host/boot: PIDs are meaningless here
        try:
            os.kill(lease.pid, 0)
        except ProcessLookupError:
            return "dead"
        except PermissionError:
            return "alive"  # exists, owned by another user
        except OSError:
            return "unknown"
        if lease.pid_start_time is None:
            return "unknown"
        current = process_start_time(lease.pid)
        if current is None:
            return "unknown"
        # Same pid with a different start time is a different (recycled) process.
        return (
            "alive" if abs(current - lease.pid_start_time) <= _START_TIME_TOLERANCE_SEC else "dead"
        )

    def _is_mine(self, lease: LeaseData) -> bool:
        return (
            lease.host_id == self.host_id
            and lease.boot_id == self.boot_id
            and lease.pid == self.pid
            and lease.pid_start_time is not None
            and self.pid_start_time is not None
            and abs(lease.pid_start_time - self.pid_start_time) <= _START_TIME_TOLERANCE_SEC
        )

    # -- lease IO -----------------------------------------------------------
    def _read_lease(self) -> LeaseData | None:
        """Parsed lease, or None when absent. Corrupt content raises ValueError."""
        if not self.lease_file.exists():
            return None
        with open(self.lease_file, encoding="utf-8") as f:
            data = json.load(f)
        return LeaseData(**data)

    def _write_lease(self, lease: LeaseData) -> None:
        """Atomically replace the lease: temp file -> fsync -> os.replace."""
        temp_file = self.lock_dir / f".lease.{os.getpid()}.tmp"
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(asdict(lease), f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_file, self.lease_file)

    # -- state --------------------------------------------------------------
    def check_state(self) -> LockState:
        """Current lock state without acquiring (see module docstring)."""
        if not self.lock_dir.exists():
            return "FREE"
        try:
            lease = self._read_lease()
        except Exception:
            return "UNKNOWN"  # corrupt lease: fail closed
        if lease is None:
            # The directory exists but holds no lease: a holder between the
            # atomic mkdir and its lease write (or a crashed writer). That
            # gap is not FREE — fail closed, exactly as _handle_existing
            # treats the same state.
            return "UNKNOWN"
        if time.time() - lease.heartbeat_at <= lease.ttl_sec:
            return "HELD"
        # Heartbeat expired: STALE only with proof of death on this host/boot.
        return "STALE" if self._process_state(lease) == "dead" else "UNKNOWN"

    # -- acquire / release ----------------------------------------------------
    def acquire(self) -> LockState:
        """Acquire the lock. Returns "HELD" only when THIS process holds it.

        Any live, fresh, foreign or unprovable existing lease yields "UNKNOWN"
        (fail-closed, never a steal). A proven-STALE lease on this host/boot is
        reclaimed via the same atomic mkdir race as a fresh acquire.
        """
        for _attempt in range(2):
            try:
                os.mkdir(self.lock_dir)
            except FileExistsError:
                outcome = self._handle_existing()
                if outcome == "RETRY":
                    continue
                return outcome
            except FileNotFoundError:
                self.lock_dir.parent.mkdir(parents=True, exist_ok=True)
                continue
            # We created the directory: we own the slot.
            now = time.time()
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
            self._owns_lease = True
            self._start_heartbeat(lease)
            return "HELD"
        return "UNKNOWN"

    def _handle_existing(self) -> LockState | Literal["RETRY"]:
        try:
            lease = self._read_lease()
        except Exception:
            return "UNKNOWN"  # corrupt lease: fail closed
        if lease is None:
            # Directory exists without a lease (holder between mkdir and write,
            # or a crashed writer): never steal, but a retry is pointless too.
            return "UNKNOWN"
        if self._is_mine(lease):
            self._owns_lease = True
            self._start_heartbeat(lease)
            return "HELD"
        state = self.check_state()
        if state == "STALE":
            # Proven dead on this host/boot: remove and re-enter the mkdir race.
            try:
                self.lease_file.unlink()
                os.rmdir(self.lock_dir)
            except OSError:
                return "UNKNOWN"
            return "RETRY"
        return "UNKNOWN"

    def _start_heartbeat(self, lease: LeaseData) -> None:
        if self._heartbeat_thread is not None and self._heartbeat_thread.is_alive():
            return
        self._heartbeat_stop.clear()
        interval = min(_HEARTBEAT_INTERVAL_SEC, max(1.0, self.ttl_sec / 6.0))

        def _loop() -> None:
            while not self._heartbeat_stop.wait(interval):
                try:
                    current = self._read_lease()
                    if current is None or not self._is_mine(current):
                        break  # lease lost or replaced: stop renewing
                    current.heartbeat_at = time.time()
                    self._write_lease(current)
                except Exception:
                    break

        self._heartbeat_thread = threading.Thread(
            target=_loop, name="heavy-lock-heartbeat", daemon=True
        )
        self._heartbeat_thread.start()

    def release(self) -> bool:
        """Release the lock. True only when this process actually held it."""
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=2.0)
            self._heartbeat_thread = None
        if not self._owns_lease:
            return False
        self._owns_lease = False
        try:
            lease = self._read_lease()
        except Exception:
            return False
        if lease is None or not self._is_mine(lease):
            return False
        try:
            self.lease_file.unlink()
            os.rmdir(self.lock_dir)
        except OSError:
            return False
        return True

    def __enter__(self) -> "CrossHostLock":
        state = self.acquire()
        if state != "HELD":
            raise RuntimeError(f"Could not acquire lock: {state}")
        return self

    def __exit__(self, *args: Any) -> None:
        self.release()


def main(argv: list | None = None) -> int:
    """CLI for lock operations."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2:
        print(
            "Usage: heavy_lock_guard.py [acquire|release|check] <lock_path> [--cross-host] [--hold-seconds N]"
        )
        return 1
    cmd, lock_path = args[0], Path(args[1])
    cross_host = "--cross-host" in args
    hold_seconds = 0.0
    if "--hold-seconds" in args:
        hold_seconds = float(args[args.index("--hold-seconds") + 1])

    if cross_host:
        lock: CrossHostLock | SingleHostLock = CrossHostLock(lock_path)
    else:
        lock = SingleHostLock(lock_path)

    if cmd == "acquire":
        if isinstance(lock, CrossHostLock):
            state = lock.acquire()
            print(state)
            if state != "HELD":
                return 1
            if hold_seconds > 0:
                try:
                    time.sleep(hold_seconds)
                finally:
                    lock.release()
            else:
                # A CLI process cannot hold a lease past its own exit; say so.
                print("NOTE: lease released on process exit; use --hold-seconds to hold.")
                lock.release()
            return 0
        ok = lock.acquire(blocking=False)
        print("HELD" if ok else "HELD_BY_OTHER")
        if not ok:
            return 1
        if hold_seconds > 0:
            try:
                time.sleep(hold_seconds)
            finally:
                lock.release()
        else:
            print("NOTE: flock released on process exit; use --hold-seconds to hold.")
            lock.release()
        return 0
    if cmd == "release":
        # A fresh CLI process owns no lease/fd, so this is a state report only.
        if isinstance(lock, CrossHostLock):
            print(lock.check_state())
        else:
            print("HELD" if lock.is_held_by_anyone() else "FREE")
        return 0
    if cmd == "check":
        if isinstance(lock, CrossHostLock):
            print(lock.check_state())
        else:
            print("HELD" if lock.is_held_by_anyone() else "FREE")
        return 0
    print(f"Unknown command: {cmd}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
