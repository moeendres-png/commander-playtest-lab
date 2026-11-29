"""Launch options that make a bridge JVM cheaper without changing a game.

One source for the speed benchmark (``scripts/benchmark_xmage_full_games.py --fast``) and the
Commander Studio series: both start the bridge with the same options, so a measured identity
holds for both.
"""

from __future__ import annotations

import os
from pathlib import Path

#: The cgroup hierarchy whose CPU files state this process's quota (Linux only).
_CGROUP_ROOT = Path("/sys/fs/cgroup")


def cgroup_cpu_quota(root: Path | None = None) -> float | None:
    """The CPU quota of this process's cgroup in CPUs (quota over period), or ``None``.

    cgroup v2 states it in ``cpu.max`` as ``"<quota> <period>"`` (microseconds; the word
    ``max`` instead of a quota means no limit and is authoritative — the v1 files are then
    never read, because on a hybrid host they can carry a stale quota that is not this
    process's); cgroup v1 in ``cpu/cpu.cfs_quota_us`` over
    ``cpu/cpu.cfs_period_us`` (a quota of -1 means no limit). ``None``: no limit, no cgroup
    files (Windows, macOS) or nothing readable — an unreadable limit is not one to act on,
    so every caller falls back to the behaviour without a quota.
    """
    base = _CGROUP_ROOT if root is None else root
    try:
        fields = (base / "cpu.max").read_text(encoding="utf-8").split()
    except OSError:
        fields = []
    if fields and fields[0] == "max":
        # v2 states "no limit" in so many words: authoritative (see the docstring), so
        # return without ever reading the v1 files below.
        return None
    if len(fields) >= 2:
        try:
            quota, period = float(fields[0]), float(fields[1])
        except ValueError:
            quota = period = 0.0
        if quota > 0 and period > 0:
            return quota / period
    try:
        quota_us = float((base / "cpu" / "cpu.cfs_quota_us").read_text(encoding="utf-8").strip())
        period_us = float((base / "cpu" / "cpu.cfs_period_us").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if quota_us <= 0 or period_us <= 0:
        return None
    return quota_us / period_us


def _active_processor_count(quota: float) -> int:
    """The processors a JVM under a cgroup ``quota`` of CPUs may size its thread pools from.

    The whole CPUs the quota grants — its floor, because 1.5 CPUs must not become 2 —, at
    least 1 and never more than the CPUs the OS reports: the flag exists to stop HotSpot's
    own ``ceil(quota)`` sizing, not to grant the JVM processors the host does not have.
    """
    return max(1, min(int(quota), os.cpu_count() or int(quota)))


def fast_jvm_options(jar: Path) -> list[str]:
    """Launch options that make a bridge JVM cheaper without changing a game.

    Serial GC: the live set is small and the games allocate about 1 GB/s, so one collector
    thread beats G1's concurrent threads (measured -10 % CPU, identical transcripts). With an
    AppCDS archive next to the jar (``<jar>.jsa`` from ``build_xmage_cds_archive.py``) the JVM
    also maps its classes instead of loading them; JVM logging then goes to stderr, because the
    JVM's own warning (a stale archive) would otherwise reach the protocol on stdout.

    On a host whose cgroup quota limits its CPUs the JVM also gets
    ``-XX:ActiveProcessorCount`` (EFF-16, #1974): HotSpot sizes its GC and compiler thread
    pools from ``ceil(quota)`` — 2 on the 1.5-CPU VM — and their bursts burn the CFS window
    and pause the game; the count is pinned to the whole CPUs the quota grants. Only a quota
    host gets the flag, so a series on an unlimited host (the owner's PC) starts exactly as
    before. The flag is performance-only (``game_pool.PERFORMANCE_ONLY_JVM_OPTIONS``), so it
    never enters a game key.
    """
    # H2 AUTO_SERVER listens on every interface by default; the bridge needs the loopback only.
    options = ["-XX:+UseSerialGC", "-Dh2.bindAddress=127.0.0.1"]
    archive = jar.resolve().with_suffix(".jsa")
    if archive.is_file():
        options += ["-Xlog:disable", "-Xlog:all=warning:stderr", f"-XX:SharedArchiveFile={archive}"]
    quota = cgroup_cpu_quota()
    if quota is not None:
        options.append(f"-XX:ActiveProcessorCount={_active_processor_count(quota)}")
    return options
