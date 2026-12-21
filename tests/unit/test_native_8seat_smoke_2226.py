"""The acceptance check of the eight-seat Tam smoke, on its stored results (#2226)."""

from __future__ import annotations

import copy
import importlib.util
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
STORED = ROOT / "docs/analysis-reports/tam-8seat-smoke-2226"
_SPEC = importlib.util.spec_from_file_location(
    "native_smoke_2226", ROOT / "scripts/analysis/native_8seat_paired_smoke_2226.py"
)
assert _SPEC is not None and _SPEC.loader is not None
smoke = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(smoke)


def _stored(name: str) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    report = json.loads((STORED / f"{name}.json").read_text(encoding="utf-8"))
    return report["plan"], report["series"], report["games"]


def _hashes(name: str) -> dict[str, str]:
    return {g["game_id"]: g["end"]["semantic_transcript_sha256"] for g in _stored(name)[2]}


@pytest.mark.parametrize("name", ["run1", "run2", "run3_cancel_resume", "rotation_block"])
def test_stored_runs_pass(name: str) -> None:
    assert smoke.problems(*_stored(name)) == []


def test_the_repeats_are_the_same_four_games() -> None:
    first = _hashes("run1")
    assert len(first) == 4
    assert _hashes("run2") == first
    assert _hashes("run3_cancel_resume") == first
    block = _hashes("rotation_block")
    assert len(block) == 16
    shared = first.keys() & block.keys()
    assert shared == {"base-s2226-t0", "variant-s2226-t0"}
    assert {key: block[key] for key in shared} == {key: first[key] for key in shared}


def _swap_opponents(games: list[dict[str, Any]]) -> None:
    decks = games[0]["decks"]
    decks[1], decks[2] = decks[2], decks[1]


@pytest.mark.parametrize("name", ["run1", "rotation_block"])
@pytest.mark.parametrize(
    "breakage",
    [
        lambda games: games.pop(),
        lambda games: games[0].update(seed=1),
        lambda games: games[1]["end"].update(status="decision_limit"),
        lambda games: games[0]["decks"][3].__setitem__(1, "other"),
        lambda games: games[0]["decks"][0].__setitem__(2, "another revision"),
        lambda games: games[0].update(bridge_jar_sha256="other"),
        lambda games: games[0]["end"].update(semantic_transcript_sha256=None),
        _swap_opponents,
    ],
    ids=[
        "missing game",
        "seed",
        "not finished",
        "opponent hash",
        "revision",
        "bridge",
        "transcript hash",
        "opponent order",
    ],
)
def test_a_broken_game_fails(name: str, breakage: Callable[[list[dict[str, Any]]], object]) -> None:
    plan, series, games = _stored(name)
    games = copy.deepcopy(games)
    breakage(games)
    assert smoke.problems(plan, series, games)


@pytest.mark.parametrize(
    "change",
    [
        {"status": "cancelled"},
        {"error": "bridge"},
        {"result": {"pairs_completed": 1, "pairs_censored": 1}},
        {"identity_acceptance": {"pairs_accepted": 1}},
    ],
)
def test_an_incomplete_series_fails(change: dict[str, Any]) -> None:
    plan, series, games = _stored("run1")
    assert smoke.problems(plan, series | change, games)
