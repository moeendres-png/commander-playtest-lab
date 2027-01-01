"""Review 2026-12-24 (#2568): smaller faults of the Studio build side."""

from __future__ import annotations

import contextlib
import threading
from pathlib import Path

import pytest

from commander_lab.studio import (
    __main__,
    instance_lock,
)

COMMANDER = "Test Commander"


def test_a_seat_style_without_a_colon_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--data", str(tmp_path), "play", "--deck", "x", "--seed", "1", "--seat-style", "1=0.5"]
    with pytest.raises(SystemExit) as stop:
        __main__.main(args)
    assert stop.value.code == 2
    assert "--seat-style" in capsys.readouterr().err


def test_two_starters_cannot_both_take_over_a_stale_lock(tmp_path: Path) -> None:
    (tmp_path / instance_lock.LOCK_NAME).write_text('{"heartbeat_epoch": 0}', encoding="utf-8")
    first, second = instance_lock.InstanceLock(tmp_path), instance_lock.InstanceLock(tmp_path)
    judged, go = threading.Event(), threading.Event()
    real = first._holder_is_live

    def slow(info: dict[str, object] | None) -> tuple[bool, str]:
        verdict = real(info)
        judged.set()
        go.wait(2)
        return verdict

    first._holder_is_live = slow  # type: ignore[method-assign]

    def take(lock: instance_lock.InstanceLock) -> None:
        with contextlib.suppress(instance_lock.InstanceAlreadyRunning):
            lock.acquire()

    threads = [threading.Thread(target=take, args=(lock,)) for lock in (first, second)]
    threads[0].start()
    assert judged.wait(2)
    threads[1].start()
    threads[1].join(0.5)
    go.set()
    for thread in threads:
        thread.join(5)
    held = first.held + second.held
    first.release()
    second.release()
    assert held == 1
