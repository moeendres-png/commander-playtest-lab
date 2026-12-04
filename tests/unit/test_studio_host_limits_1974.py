"""EFF-14/EFF-16 (#1974): the cgroup host limits of a series — JVM ergonomics and worker guard.

The quota of the machine a test runs on is not the test's business: every case states its
quota (a fake cgroup tree or a pinned reader), so the suite says the same on the VM, on CI
and on the owner's PC.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from commander_lab.engine.rules import fast_jvm_options as fast_options
from commander_lab.studio import game_pool, launch


def _cgroup_v2(root: Path, text: str) -> Path:
    (root / "cpu.max").write_text(text, encoding="utf-8")
    return root


def _pin_quota(monkeypatch: pytest.MonkeyPatch, quota: float | None) -> None:
    monkeypatch.setattr(fast_options, "cgroup_cpu_quota", lambda: quota)


# --- the quota reader -----------------------------------------------------------------------


def test_quota_v2_reads_quota_over_period(tmp_path: Path) -> None:
    assert fast_options.cgroup_cpu_quota(_cgroup_v2(tmp_path, "150000 100000\n")) == 1.5
    assert fast_options.cgroup_cpu_quota(_cgroup_v2(tmp_path, "400000 100000\n")) == 4.0


def test_quota_v2_max_missing_and_garbage_mean_no_quota(tmp_path: Path) -> None:
    assert fast_options.cgroup_cpu_quota(_cgroup_v2(tmp_path, "max 100000\n")) is None
    assert fast_options.cgroup_cpu_quota(tmp_path / "no-such-dir") is None  # no files (Windows)
    assert fast_options.cgroup_cpu_quota(_cgroup_v2(tmp_path, "junk junk\n")) is None


def test_quota_v2_max_is_authoritative_over_stale_v1_files(tmp_path: Path) -> None:
    """A hybrid host: v2 states ``max`` (no limit) while stale v1 files still carry a
    quota. The explicit v2 word wins — the v1 quota is not this process's and must not
    leak through into the processor-count flag or the worker guard (review P3-3)."""
    _cgroup_v2(tmp_path, "max 100000\n")
    cpu = tmp_path / "cpu"
    cpu.mkdir()
    (cpu / "cpu.cfs_quota_us").write_text("150000\n", encoding="utf-8")
    (cpu / "cpu.cfs_period_us").write_text("100000\n", encoding="utf-8")
    assert fast_options.cgroup_cpu_quota(tmp_path) is None


def test_quota_v1_reads_the_cfs_files(tmp_path: Path) -> None:
    cpu = tmp_path / "cpu"
    cpu.mkdir()
    (cpu / "cpu.cfs_quota_us").write_text("150000\n", encoding="utf-8")
    (cpu / "cpu.cfs_period_us").write_text("100000\n", encoding="utf-8")
    assert fast_options.cgroup_cpu_quota(tmp_path) == 1.5
    (cpu / "cpu.cfs_quota_us").write_text("-1\n", encoding="utf-8")  # -1: no limit
    assert fast_options.cgroup_cpu_quota(tmp_path) is None


# --- EFF-16: ActiveProcessorCount ------------------------------------------------------------


def test_fast_options_pin_the_processor_count_to_the_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"")
    # the count is capped by the CPUs the OS reports: fixed here, so a 2-CPU runner and a
    # 4-CPU one give the same answer (the 3.7-CPU quota below needs at least 3 CPUs)
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    _pin_quota(monkeypatch, 1.5)  # the VM of the issue: 1.5 CPUs must not become 2
    assert fast_options.fast_jvm_options(jar)[-1] == "-XX:ActiveProcessorCount=1"
    _pin_quota(monkeypatch, 3.7)
    assert fast_options.fast_jvm_options(jar)[-1] == "-XX:ActiveProcessorCount=3"
    _pin_quota(monkeypatch, 0.5)
    assert fast_options.fast_jvm_options(jar)[-1] == "-XX:ActiveProcessorCount=1"


def test_fast_options_without_a_quota_carry_no_processor_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"")
    _pin_quota(monkeypatch, None)  # an unlimited host: the JVM's own sizing stands
    assert fast_options.fast_jvm_options(jar) == ["-XX:+UseSerialGC", "-Dh2.bindAddress=127.0.0.1"]


def test_fast_options_processor_count_never_exceeds_the_os_cpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"")
    _pin_quota(monkeypatch, 64.0)  # a quota above the machine grants nothing
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    assert fast_options.fast_jvm_options(jar)[-1] == "-XX:ActiveProcessorCount=4"


def test_fast_options_keep_the_archive_flags_and_add_the_count_last(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"")
    jar.with_suffix(".jsa").write_bytes(b"")
    _pin_quota(monkeypatch, 1.5)
    options = fast_options.fast_jvm_options(jar)
    assert options[2:4] == ["-Xlog:disable", "-Xlog:all=warning:stderr"]
    assert options[-2] == f"-XX:SharedArchiveFile={tmp_path / 'bridge.jsa'}"
    assert options[-1] == "-XX:ActiveProcessorCount=1"


def test_the_processor_count_is_listed_performance_only_with_a_reason() -> None:
    matches = [
        reason
        for pattern, reason in game_pool.PERFORMANCE_ONLY_JVM_OPTIONS
        if pattern == r"-XX:ActiveProcessorCount=\d+"
    ]
    assert len(matches) == 1 and matches[0].strip()
    assert (
        game_pool.jvm_command_options_digest(("java", "-XX:ActiveProcessorCount=1", "-jar", "b"))
        is None
    )


def test_the_processor_count_never_enters_the_game_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The identity pin of EFF-16: a command with the flag and one without give the same
    ``jvm_options_of`` — the part of the command a series key is made of — so a game planned
    before the flag and a game planned after it carry the same game key."""
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"")
    base = ("java", "-Xmx3g", "-jar", str(jar), "full-game")
    _pin_quota(monkeypatch, None)
    plain = launch.fast_bridge_command(base)
    _pin_quota(monkeypatch, 1.5)
    pinned = launch.fast_bridge_command(base)
    assert plain is not None and pinned is not None
    assert "-XX:ActiveProcessorCount=1" in pinned and "-XX:ActiveProcessorCount=1" not in plain
    assert game_pool.jvm_options_of(pinned, {}) == game_pool.jvm_options_of(plain, {})
    assert game_pool.jvm_command_options_digest(pinned) == game_pool.jvm_command_options_digest(
        plain
    )


# --- EFF-14: the worker guard -----------------------------------------------------------------


def _pin_host_quota(monkeypatch: pytest.MonkeyPatch, quota: float | None) -> None:
    monkeypatch.setattr(launch, "host_cpu_quota", lambda: quota)


def test_guard_caps_parallel_workers_below_two_quota_cpus(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _pin_host_quota(monkeypatch, 1.5)  # the VM of the issue
    assert launch.checked_series_settings(4, 6) == (1, 6)
    err = capsys.readouterr().err
    assert "1.5" in err and "capped at 1" in err  # the clear message of the issue
    assert launch.default_workers() == 1


def test_guard_leaves_workers_alone_at_or_above_the_quota(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _pin_host_quota(monkeypatch, 2.0)  # the threshold itself is not below it
    assert launch.checked_series_settings(4, 6) == (4, 6)
    _pin_host_quota(monkeypatch, 8.0)
    assert launch.checked_series_settings(4, 6) == (4, 6)
    assert capsys.readouterr().err == ""


def test_guard_without_a_readable_quota_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_host_quota(monkeypatch, None)  # the owner's PC, CI: previous behaviour, uncapped
    assert launch.checked_series_settings(16, 24) == (16, 24)
    assert launch.default_workers() == max(1, min(4, (os.cpu_count() or 1) - 1))


def test_guard_never_touches_a_single_worker_or_the_validation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _pin_host_quota(monkeypatch, 1.5)
    assert launch.checked_series_settings(1, 6) == (1, 6)
    assert capsys.readouterr().err == ""  # nothing was capped, so nothing is announced
    with pytest.raises(ValueError):  # the ranges are validated before the guard runs
        launch.checked_series_settings(17, 6)
