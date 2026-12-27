"""The duel of two pilot versions at one table (scripts/pilot_duel.py)."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_duel as duel  # noqa: E402

DECKS = [f"deck{index}.json" for index in range(9)]


def _pair(seed: int, first: list[int], second: list[int]) -> list[dict[str, Any]]:
    return [
        {"seed": seed, "leg": 0, "new_seats": [1, 3], "status": "ok", "winners": first},
        {"seed": seed, "leg": 1, "new_seats": [2, 4], "status": "ok", "winners": second},
    ]


def test_a_table_is_fixed_by_its_seed_and_the_second_game_swaps_all_seats() -> None:
    tables = [duel.table_for(seed, DECKS) for seed in range(60)]
    assert tables == [duel.table_for(seed, list(reversed(DECKS))) for seed in range(60)]
    assert all(len(set(decks)) == 4 for decks, _ in tables)
    assert {seats for _, seats in tables} == set(duel.splits(4)) == {(1, 2), (1, 3), (1, 4)}
    for _, seats in tables:
        assert sorted((*seats, *duel.swapped(seats))) == [1, 2, 3, 4]


@pytest.mark.parametrize(("seats", "ways"), [(2, 1), (6, 10), (8, 35)])
def test_larger_and_smaller_tables_are_split_in_half_too(seats: int, ways: int) -> None:
    assert len(set(duel.splits(seats))) == ways
    for seed in range(20):
        decks, taken = duel.table_for(seed, DECKS, seats)
        assert len(set(decks)) == seats
        assert len(taken) == seats // 2
        assert sorted((*taken, *duel.swapped(taken))) == list(range(1, seats + 1))


def test_equal_pilots_score_exactly_half_whatever_seat_wins() -> None:
    # Two equal pilots play the same game twice, so the same seat wins both games.
    games = [row for seed in range(1, 21) for row in _pair(seed, [seed % 4 + 1], [seed % 4 + 1])]
    result = duel.summary([{"games": games}])
    assert result["new_share"] == 0.5
    assert result["interval_95"] == [0.5, 0.5]
    assert result["verdict"] == "UNDECIDED"


@pytest.mark.parametrize(
    ("first", "second", "share", "verdict"),
    [([1], [2], 1.0, "NEW_STRONGER"), ([2], [1], 0.0, "NEW_WEAKER")],
)
def test_the_share_counts_the_seats_of_the_new_pilot(
    first: list[int], second: list[int], share: float, verdict: str
) -> None:
    games = [row for seed in range(12) for row in _pair(seed, first, second)]
    result = duel.summary([{"games": games}])
    assert (result["new_share"], result["verdict"]) == (share, verdict)


@pytest.mark.parametrize(("won", "verdict"), [(5, "UNDECIDED"), (6, "NEW_STRONGER")])
def test_a_handful_of_won_pairs_is_no_proof(won: int, verdict: str) -> None:
    # The bootstrap interval of 5 won, 0 lost and 35 equal pairs already lies above one half.
    games = [row for seed in range(won) for row in _pair(seed, [1], [2])]
    games += [row for seed in range(won, 40) for row in _pair(seed, [1], [1])]
    result = duel.summary([{"games": games}])
    assert result["interval_95"][0] > 0.5
    assert result["verdict"] == verdict


def test_a_draw_is_half_and_an_unfinished_game_drops_its_pair() -> None:
    games = _pair(1, [], []) + _pair(2, [1, 2], [2])
    broken = _pair(3, [1], [1])
    broken[1] = {**broken[1], "status": "failed", "winners": None}
    points, dropped = duel.pair_points(games + broken)
    assert points == {1: 1.0, 2: 1.5}
    assert dropped == [3]
    result = duel.summary([{"games": games + broken}])
    assert (result["pairs"], result["pairs_left_out"], result["games_failed"]) == (2, 1, 1)
    assert result["interval_95"] is None  # two pairs carry no interval


class _Fake:
    def __init__(self, name: str) -> None:
        self.name = name
        self.asked: list[str] = []

    def ask(self, message: dict[str, Any]) -> dict[str, Any]:
        self.asked.append(message["kind"])
        return {"answer": {"by": self.name}}


def test_each_seat_is_answered_by_its_own_version_and_attacks_reach_both() -> None:
    pilots = {"base": _Fake("base"), "new": _Fake("new")}
    sink = io.StringIO()
    policy = duel.DuelPolicy(pilots, (2, 4), sink)
    by = [
        policy.decide({"decision_class": "priority", "pilot_state": {"seat": seat}})["by"]
        for seat in range(4)
    ]
    assert by == ["base", "new", "base", "new"]
    policy.decide({"decision_class": "declare_attacker", "pilot_state": {"seat": 0}})
    assert pilots["new"].asked == ["decide", "decide", "attack_elsewhere"]
    assert [json.loads(line)["arm"] for line in sink.getvalue().splitlines()] == [*by, "base"]


def test_reports_of_different_pilots_or_repeated_seeds_are_not_pooled(tmp_path: Path) -> None:
    head = {"bridge_jar_sha256": "a", "engine_pin": "p", "decks": ["d"]}
    one = {**head, "arms": {"new": "x"}, "games": _pair(1, [1], [1])}
    files = {
        "one": one,
        "other_pilot": {**one, "arms": {"new": "y"}, "games": _pair(2, [1], [1])},
        "next": {**one, "games": _pair(2, [1], [1])},
    }
    for name, value in files.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")

    def pooled(*names: str) -> int:
        return duel.main(["report", *(str(tmp_path / f"{name}.json") for name in names)])

    assert pooled("one", "next") == 0
    assert pooled("one", "other_pilot") == 2
    assert pooled("one", "one") == 2


def test_a_pilot_process_runs_the_code_of_its_own_tree() -> None:
    process = duel.PilotProcess(ROOT)
    source = Path(process.ask({"kind": "where"})["source"])
    assert source == (ROOT / "src/commander_lab/__init__.py").resolve()
    with pytest.raises(RuntimeError, match="pilot process"):
        process.ask({"kind": "decide", "request": {}})  # no game yet: an error, not an answer


def test_the_deck_plan_of_studio_games_reaches_the_seats_only_when_asked_for() -> None:
    folder = ROOT / duel.DEFAULT_DECK_DIR
    paths = [path.relative_to(ROOT).as_posix() for path in sorted(folder.glob("*.json"))[:2]]
    _scenario, _decks, without = duel._setup(paths)
    assert [pilot.config.deck_plan for pilot in without] == [None, None]
    _scenario, decks, informed = duel._setup(paths, True)
    for pilot, deck in zip(informed, decks, strict=True):
        plan = pilot.config.deck_plan
        assert plan is not None
        assert plan["deck_id"] == deck.deck_id
        assert plan["key_cards"]


@pytest.mark.parametrize(
    ("setting", "expected"),
    [("none", [False, False]), ("new", [False, True]), ("both", [True, True])],
)
def test_the_deck_plan_setting_names_the_versions_that_get_it(
    setting: str, expected: list[bool]
) -> None:
    asked: dict[str, dict[str, object]] = {}

    class _Process:
        def __init__(self, arm: str) -> None:
            self.arm = arm

        def ask(self, message: dict[str, object]) -> dict[str, object]:
            asked[self.arm] = message
            return {}

    runner = duel._DuelRunner(("unused",), {arm: _Process(arm) for arm in duel.ARMS})
    runner._validated_policy = lambda *_: None  # type: ignore[method-assign]
    scenario = object()
    runner.games[id(scenario)] = {
        "decks": ["a", "b"],
        "seed": 1,
        "new_seats": [1],
        "record": None,
        "deck_plan": duel.DECK_PLAN_ARMS[setting],
    }
    runner.decision_policy(scenario, None, None)
    assert [asked[arm]["deck_plan"] for arm in duel.ARMS] == expected


def test_pair_points_drops_invalid_legs_and_non_complementary_seats() -> None:
    same_leg = [
        {"seed": 1, "leg": 0, "new_seats": [1, 3], "status": "ok", "winners": [1]},
        {"seed": 1, "leg": 0, "new_seats": [2, 4], "status": "ok", "winners": [2]},
    ]
    non_comp = [
        {"seed": 2, "leg": 0, "new_seats": [1, 3], "status": "ok", "winners": [1]},
        {"seed": 2, "leg": 1, "new_seats": [1, 4], "status": "ok", "winners": [2]},
    ]
    valid = _pair(3, [1], [2])
    points, dropped = duel.pair_points([*same_leg, *non_comp, *valid])
    assert list(points) == [3]
    assert points[3] == 2.0
    assert dropped == [1, 2]


@pytest.mark.parametrize(
    ("failed_arm", "verdict"),
    [("new", "UNDECIDED"), (None, "UNDECIDED"), ("base", "NEW_STRONGER")],
)
def test_no_stronger_verdict_while_the_new_arm_may_have_stopped_games(
    failed_arm: str | None, verdict: str
) -> None:
    games = [row for seed in range(12) for row in _pair(seed, [1], [2])]
    broken = _pair(99, [1], [2])
    broken[1] = {**broken[1], "status": "failed", "winners": None, "failed_arm": failed_arm}
    result = duel.summary([{"games": games + broken}])
    assert result["verdict"] == verdict
    assert result["games_failed_by_arm"][failed_arm or "unknown"] == 1


@pytest.mark.parametrize(
    ("failed_arm", "verdict"),
    [("base", "UNDECIDED"), (None, "UNDECIDED"), ("new", "NEW_WEAKER")],
)
def test_no_weaker_verdict_while_the_old_arm_may_have_stopped_games(
    failed_arm: str | None, verdict: str
) -> None:
    games = [row for seed in range(12) for row in _pair(seed, [2], [1])]
    broken = _pair(99, [2], [1])
    broken[1] = {**broken[1], "status": "failed", "winners": None, "failed_arm": failed_arm}
    assert duel.summary([{"games": games + broken}])["verdict"] == verdict


def test_a_pilot_that_dies_on_the_other_ones_attack_is_charged_itself() -> None:
    class _Dead:
        def ask(self, message: dict[str, object]) -> dict[str, object]:
            raise RuntimeError("pilot process ended")

    asked: dict[str, object] = {}
    policy = duel.DuelPolicy({"new": _Dead(), "base": object()}, [2], asked=asked)
    with pytest.raises(RuntimeError):
        policy.decide({"pilot_state": {"seat": 0}, "decision_class": "declare_attacker"})
    assert asked["last_arm"] == "new"
