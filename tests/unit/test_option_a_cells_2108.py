"""Synthetic fixtures only. Refs #2108."""

from hashlib import sha256
from uuid import UUID

import pytest
from scripts.analysis import option_a_cells_2108 as qa


@pytest.fixture
def trial(monkeypatch):
    frame, outcomes, lines = [], [], []
    for deck, cell in qa.CELLS:
        for i in range(6):
            oid = str(UUID(int=len(frame) + 1))
            packet = i % 2 + 1
            screen, old = ("screen_direct", 65) if cell == "near" else (cell, 50)
            frame.append([deck, oid, screen, old, packet])
            outcomes.append([oid, packet, old, old, False, False])
            lines.append(f"{deck}:{cell}:{oid}\n")
    monkeypatch.setattr(qa, "SAMPLE", sha256("".join(lines).encode()).hexdigest())
    return frame, outcomes, dict.fromkeys(qa.CELLS, False)


def run(trial, custody=True):
    frame, outcomes, flags = trial
    return qa.diagnose(frame, outcomes, custody_verified=custody, systematic=flags)


def test_cells(trial):
    _, outcomes, flags = trial
    outcomes[0][2:] = [80, 60, True, True]
    outcomes[1][2] = 70
    outcomes[24][3] = 70
    flags[qa.CELLS[6]] = True
    outcomes.reverse()
    reports = run(trial)
    assert len(reports) == 8
    first, hits = reports[qa.CELLS[0]]
    assert first["status"] == "HOLD"
    assert hits == {0: ("spread", "crosses", "dispute", "unresolved"), 1: ("crosses",)}
    assert reports[qa.CELLS[4]][0]["status"] == "ADJUDICATE"
    assert reports[qa.CELLS[6]][0]["status"] == "HOLD"
    assert reports[qa.CELLS[7]][0]["status"] == "NO_TRIGGER"


@pytest.mark.parametrize(
    "change",
    [
        lambda f, o, s: f.pop(),
        lambda f, o, s: o.pop(),
        lambda f, o, s: s.pop(qa.CELLS[0]),
        lambda f, o, s: s.update({qa.CELLS[7]: 0}),
        lambda f, o, s: o[24].__setitem__(0, o[0][0]),
        lambda f, o, s: f[24].__setitem__(1, f[0][1]),
        lambda f, o, s: f[0].__setitem__(3, 60),
        lambda f, o, s: f[1].__setitem__(4, 1),
        lambda f, o, s: o[1].__setitem__(1, 1),
        lambda f, o, s: o[0].__setitem__(1, True),
        lambda f, o, s: o[47].__setitem__(5, 0),
        lambda f, o, s: (o[0].__setitem__(1, 2), f[0].__setitem__(4, 2)),
        lambda f, o, s: (
            f[0].__setitem__(1, str(UUID(int=49))),
            o[0].__setitem__(0, str(UUID(int=49))),
        ),
    ],
)
def test_stop(trial, change):
    change(*trial)
    with pytest.raises(ValueError):
        run(trial)


def test_no_custody(trial):
    with pytest.raises(ValueError):
        run(trial, 1)
