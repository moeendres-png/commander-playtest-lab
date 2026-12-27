"""An id of a series is claimed with an exclusive file, so two processes never share one (#1707).

A series id carries the start second (``batch-<second>-<deck>``, ``cmp-<second>``). Two processes
on one Studio data folder (the server and a CLI ``simulate``/``compare-decks``, which have no
shared manager and no shared lock) can start in the same second. A running series holds no run
row and no record file until it ends, so neither could see the other's id. The id is therefore
claimed by creating ``<id>.reserve`` in the games folder with ``O_CREAT | O_EXCL``: the operating
system lets exactly one creator win, on POSIX and on Windows alike (no ``fcntl``).

The file is removed when the series ends, however it ends. A process that is killed leaves it
behind; that blocks only this one id (never an unrelated one: ids carry their start second, so a
later series gets another id). The file is reaped once it is older than ``STALE_AFTER_SECONDS``
and its process is gone. A reservation is never overwritten: a taken id means ``False``. Removing
another process's claim is serialized with an OS lock (:func:`takeover_lock`).
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Final

RESERVATION_SUFFIX = ".reserve"
#: A reservation older than this is a leftover of a killed process. The id it names holds a start
#: second that is long past, so no new series can ask for it again; reaping only tidies the folder.
STALE_AFTER_SECONDS = 24 * 3600.0
#: A running.lock heartbeat older than this is stale even if its PID was reused.
LOCK_HEARTBEAT_STALE_SECONDS: Final = STALE_AFTER_SECONDS
#: Held while a claim of another process is judged and removed; the file itself stays.
TAKEOVER_LOCK_NAME: Final = "takeover.lock"
#: Slack between a process start and a file time for clock steps and rounding.
START_TIME_TOLERANCE_SECONDS: Final = 60.0


def reservation_path(folder: Path, series_id: str) -> Path:
    return folder / f"{series_id}{RESERVATION_SUFFIX}"


def try_reserve(folder: Path, series_id: str, *, clock: Callable[[], float] = time.time) -> bool:
    """Claim ``series_id`` in ``folder``: True when this caller now owns it, False when taken."""
    path = reservation_path(folder, series_id)
    for attempt in (1, 2):
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False
        except PermissionError:
            # Windows answers a create on an existing or just-deleted file with a denial: an
            # existing file is a taken id, a vanishing one is asked once more, anything else is real
            if path.exists():
                return False
            if attempt == 2:
                raise
        else:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                pid = os.getpid()
                json.dump(
                    {
                        "pid": pid,
                        "pid_start_time": process_start_time(pid),
                        "created_epoch": clock(),
                    },
                    handle,
                )
            return True
    return False  # unreachable: the second attempt returns or raises


def claim_unless_used(folder: Path, series_id: str, in_use: Callable[[str], bool]) -> bool:
    """Claim ``series_id`` and check once more that no finished series owns it (#1707, #1737).

    A series of another process that ends between the caller's check and this claim has written
    its run row and record and released its own claim; the claim alone would then succeed on an id
    that is taken. True only when the id is claimed and still unused. If ``in_use`` fails (e.g.
    SQLite lock error), the claim is released immediately instead of lingering until reap.
    """
    if not try_reserve(folder, series_id):
        return False
    try:
        used = in_use(series_id)
    except BaseException:
        release(folder, series_id)
        raise
    if used:
        release(folder, series_id)
        return False
    return True


def release(folder: Path, series_id: str) -> None:
    """Give the claim back; a missing file is fine (already released or reaped)."""
    with contextlib.suppress(OSError):
        reservation_path(folder, series_id).unlink()


@contextlib.contextmanager
def takeover_lock(folder: Path) -> Iterator[None]:
    """One process at a time removes claims; the OS frees the lock of a killed one."""
    descriptor = os.open(folder / TAKEOVER_LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
    finally:
        os.close(descriptor)


def _claim_holder_lives(path: Path) -> bool:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and is_lock_data_alive(data)


def reap_stale(
    folder: Path,
    *,
    clock: Callable[[], float] = time.time,
    stale_after: float = STALE_AFTER_SECONDS,
) -> list[str]:
    """Remove reservations older than ``stale_after`` seconds whose process is gone.

    Returns the ids that were reaped.
    """
    reaped: list[str] = []
    for path in folder.glob(f"*{RESERVATION_SUFFIX}"):
        # an OSError (claim gone, lock not to be had) leaves the claim for a later call
        with contextlib.suppress(OSError):
            if clock() - path.stat().st_mtime <= stale_after:
                continue
            with takeover_lock(folder):
                # again: the claim may have been replaced while this call waited for the lock
                if clock() - path.stat().st_mtime <= stale_after or _claim_holder_lives(path):
                    continue
                path.unlink()
            reaped.append(path.name[: -len(RESERVATION_SUFFIX)])
    return sorted(reaped)


def is_pid_alive(pid: int) -> bool:
    """Return True if process ``pid`` exists (cross-platform, POSIX signal-0 / Windows OpenProcess)."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        win_dll = getattr(ctypes, "WinDLL", None)
        if win_dll is None:
            return False
        k32 = win_dll("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        k32.GetExitCodeProcess.restype = ctypes.c_int
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int
        process_query_limited_info = 0x1000
        still_active = 259
        handle = k32.OpenProcess(process_query_limited_info, 0, pid)
        if not handle:
            return ctypes.get_last_error() == 5
        try:
            exit_code = ctypes.c_uint32()
            ok = k32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return bool(ok) and exit_code.value == still_active
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def process_start_time(pid: int) -> int | None:
    """Return an OS process creation timestamp token for PID-reuse detection, or None."""
    if pid <= 0:
        return None
    if sys.platform == "win32":
        import ctypes

        win_dll = getattr(ctypes, "WinDLL", None)
        if win_dll is None:
            return None
        k32 = win_dll("kernel32", use_last_error=True)
        if getattr(k32, "GetProcessTimes", None) is None:
            return None
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int

        class _FileTime(ctypes.Structure):
            _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]

        k32.GetProcessTimes.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_FileTime),
            ctypes.POINTER(_FileTime),
            ctypes.POINTER(_FileTime),
            ctypes.POINTER(_FileTime),
        ]
        k32.GetProcessTimes.restype = ctypes.c_int

        handle = k32.OpenProcess(0x1000, 0, pid)
        if not handle:
            return None
        try:
            creation = _FileTime()
            exit_t = _FileTime()
            kernel_t = _FileTime()
            user_t = _FileTime()
            ok = k32.GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exit_t),
                ctypes.byref(kernel_t),
                ctypes.byref(user_t),
            )
            if not ok:
                return None
            return (int(creation.high) << 32) | int(creation.low)
        finally:
            k32.CloseHandle(handle)
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rparen = text.rfind(")")
        if rparen < 0:
            return None
        fields = text[rparen + 2 :].split()
        return int(fields[19])
    except (OSError, ValueError, IndexError):
        return None


def process_started_epoch(pid: int) -> float | None:
    """Wall-clock second at which process ``pid`` started, or None where the OS does not say."""
    token = process_start_time(pid)
    if token is None:
        return None
    if sys.platform == "win32":
        return token / 1e7 - 11_644_473_600.0  # FILETIME: 100 ns steps since 1601
    try:
        for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
            if line.startswith("btime "):
                return int(line.split()[1]) + token / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None
    return None


def is_lock_data_alive(
    data: Mapping[str, object],
    *,
    clock: Callable[[], float] = time.time,
    max_heartbeat_age: float = LOCK_HEARTBEAT_STALE_SECONDS,
) -> bool:
    """True when a lock payload names a live process with matching start time and fresh heartbeat.

    A payload without ``pid_start_time`` but with ``created_epoch`` (when it was written) is dead
    when the process holding that PID now started later: the PID was reused.
    """
    pid = data.get("pid")
    if type(pid) is not int or pid <= 0 or not is_pid_alive(pid):
        return False
    if "pid_start_time" in data and data["pid_start_time"] is not None:
        recorded_start = data["pid_start_time"]
        if type(recorded_start) is not int or recorded_start <= 0:
            return False
        current_start = process_start_time(pid)
        if current_start is not None and current_start != recorded_start:
            return False
    else:
        written = data.get("created_epoch")
        if isinstance(written, int | float) and not isinstance(written, bool):
            started = process_started_epoch(pid)
            if started is not None and started > written + START_TIME_TOLERANCE_SECONDS:
                return False
    if "heartbeat" in data and data["heartbeat"] is not None:
        heartbeat = data["heartbeat"]
        if (
            not isinstance(heartbeat, int | float)
            or isinstance(heartbeat, bool)
            or not math.isfinite(float(heartbeat))
        ):
            return False
        age = clock() - float(heartbeat)
        if age > max_heartbeat_age or age < -60.0:
            return False
    return True
