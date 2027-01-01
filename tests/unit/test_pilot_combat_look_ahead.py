"""The combat look-ahead tries whole declarations and keeps the usual one unless one is better.

The probe here is a stand-in that returns prepared boards; what XMage makes of a declaration is
tested in ``XmageTacticalProbeTest`` (#2680).
"""

from __future__ import annotations

import copy
import io
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from commander_lab.engine.rules import full_game
from commander_lab.engine.rules.full_game_pilot import priority, tactics
from commander_lab.engine.rules.full_game_pilot.common import FullGameProtocolError
from commander_lab.studio import launch, play
from tests.unit.test_full_game_pilot_judgment import (
    _PASS,
    _card,
    _policy,
    _request,
    _state,
)
from tests.unit.test_full_game_pilot_mana_and_may import _option
from tests.unit.test_pilot_block_rounds import _declare, _frame

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import pilot_duel as duel

FRAMES = {"b0": ["big", "small"], "b1": ["big", "small"]}


def _table() -> dict[str, Any]:
    # The usual rule blocks nothing here: 9 damage against 40 life, and the 1/1s only die.
    return _state(
        actor_board=[_card(name, "Fixture Myr", 1, 1) for name in FRAMES],
        opponent_board=[_card("big", "Fixture Brute", 7, 9), _card("small", "Fixture Imp", 2, 9)],
        actor_life=40,
    )


class _Engine:
    """Asks the caller for ``FRAMES`` when no declaration is given, then shows ``board``."""

    def __init__(self, board: Callable[[tactics.Declaration], dict[str, Any] | None]) -> None:
        self.board = board
        self.tried: list[tactics.Declaration | None] = []
        self._asked: dict[str, tuple[str, ...]] = {}

    def start(self, decision_id: str, declaration: tactics.Declaration | None) -> dict[str, Any]:
        self.tried.append(declaration)
        self._asked = {}
        return self._ask() if declaration is None else self._end(declaration)

    def step(self, probe_id: str, response: dict[str, Any]) -> dict[str, Any]:
        blocker = list(FRAMES)[len(self._asked)]
        self._asked[blocker] = tuple(
            name
            for name in FRAMES[blocker]
            if f"block-{blocker}-{name}" in response["selected_option_ids"]
        )
        return self._ask() if len(self._asked) < len(FRAMES) else self._end(self._asked)

    def _ask(self) -> dict[str, Any]:
        blocker = list(FRAMES)[len(self._asked)]
        frame = _request("declare_blocker", _frame(blocker, FRAMES[blocker]), _table(), minimum=0)
        return {
            "probe_id": "probe-1",
            "probe_status": "RUNNING",
            "decision": frame,
            "actor_view": None,
        }

    def _end(self, declaration: tactics.Declaration) -> dict[str, Any]:
        view = self.board(declaration)
        status = "DECLARATION_REJECTED" if view is None else "OK"
        return {"probe_id": "probe-1", "probe_status": status, "decision": None, "actor_view": view}


def _life(value: float) -> dict[str, Any]:
    state = copy.deepcopy(_table())
    for player in state["players"]:
        if player["player_id"] == state["actor_id"]:
            player["life"] = value
    return state


def _play(engine: _Engine) -> dict[str, list[str]]:
    policy = _policy()
    policy.look_ahead(engine)
    return _declare(policy, _table(), FRAMES)


def test_a_clearly_better_declaration_replaces_the_usual_one() -> None:
    def board(made: tactics.Declaration) -> dict[str, Any]:
        return _life(40 if made.get("b1") == ("big",) else 5)

    assert _declare(_policy(), _table(), FRAMES) == {"b0": [], "b1": []}
    assert _play(_Engine(board)) == {"b0": [], "b1": ["big"]}


def test_equal_results_keep_the_usual_declaration_and_the_probes_are_bounded() -> None:
    engine = _Engine(lambda made: _life(30))
    assert _play(engine) == {"b0": [], "b1": []}
    assert engine.tried[0] is None
    assert 1 < len(engine.tried) <= tactics.CombatPlanner.MAX_PROBES


def test_a_declaration_the_engine_rejects_is_never_made() -> None:
    def board(made: tactics.Declaration) -> dict[str, Any] | None:
        return None if made.get("b0") else _life(30)

    assert _play(_Engine(board)) == {"b0": [], "b1": []}


def test_a_refused_probe_leaves_the_usual_rules_in_charge() -> None:
    class Refusing:
        def start(self, *_args: object) -> dict[str, Any]:
            raise tactics.ProbeRefused("no")

        step = start

    policy = _policy()
    policy.look_ahead(Refusing())
    assert _declare(policy, _table(), FRAMES) == {"b0": [], "b1": []}


def test_an_engine_that_asks_again_gets_the_usual_ladder() -> None:
    def board(made: tactics.Declaration) -> dict[str, Any]:
        return _life(40 if made.get("b1") == ("big",) else 5)

    policy = _policy()
    policy.look_ahead(_Engine(board))
    first = _declare(policy, _table(), FRAMES)
    again = _declare(policy, _table(), FRAMES)
    assert first["b1"] == ["big"]
    assert again == {"b0": [], "b1": []}  # the ladder's first rung, not the rejected plan


def test_the_next_combat_is_planned_afresh() -> None:
    engine = _Engine(lambda made: _life(40 if made.get("b1") == ("big",) else 5))
    policy = _policy()
    policy.look_ahead(engine)
    _declare(policy, _table(), FRAMES)
    policy.decide(_request("priority", [_PASS], _table()))
    assert _declare(policy, _table(), FRAMES)["b1"] == ["big"]
    assert engine.tried.count(None) == 2


def test_a_plan_never_reaches_into_the_next_combat_without_a_priority_window() -> None:
    """A tapped-out seat is not asked between two opponents' attacks (forced passes are skipped)."""
    engine = _Engine(lambda made: _life(40 if made.get("b1") == ("big",) else 5))
    policy = _policy()
    policy.look_ahead(engine)
    _declare(policy, _table(), FRAMES)
    later = _table()
    later["turn_number"] = int(later["turn_number"]) + 1
    assert _declare(policy, later, FRAMES)["b1"] == ["big"]
    assert engine.tried.count(None) == 2


def test_a_creature_outside_the_planned_combat_gets_the_usual_rules() -> None:
    request = _request("declare_blocker", _frame("other", ["big"]), _table(), minimum=0)
    assert tactics.planned_answer(request, {"b0": (), "b1": ("big",)}) is None


def test_a_broken_copy_ends_the_search() -> None:
    class Broken(_Engine):
        def _end(self, declaration: tactics.Declaration) -> dict[str, Any]:
            reply = super()._end(declaration)
            return reply if self.tried[-1] is None else {**reply, "probe_status": "ENGINE_ERROR"}

    engine = Broken(lambda made: _life(30))
    assert _play(engine) == {"b0": [], "b1": []}
    assert len(engine.tried) == 2


def test_the_win_chance_knows_life_boards_and_the_dead() -> None:
    state = _table()
    me = state["actor_id"]
    even = tactics.win_chance(state, me)
    assert 0.0 < tactics.win_chance(_life(3), me) < even < 1.0
    assert tactics.win_chance(_life(0), me) == 0.0
    alone = copy.deepcopy(state)
    for player in alone["players"]:
        player["life"] = 40 if player["player_id"] == me else 0
    assert tactics.win_chance(alone, me) == 1.0


def test_only_an_answer_of_the_bridge_counts_as_a_refusal() -> None:
    class Client:
        code = "BRIDGE_ERROR"
        diagnostics: tuple[str, ...] = ("tactical_probe_refused", "no")

        def request(self, *_args: object) -> dict[str, Any]:
            raise FullGameProtocolError("no", code=self.code, diagnostics=self.diagnostics)

    client = Client()
    probe = full_game.BridgeCombatProbe(client)  # type: ignore[arg-type]
    with pytest.raises(tactics.ProbeRefused):
        probe.start("d", None)
    probe.require_support()
    client.diagnostics = ("unsupported_message", "unknown")  # an engine file without look-ahead
    with pytest.raises(full_game.FullGameConformanceError):
        probe.require_support()
    client.code = "BRIDGE_TIMEOUT"
    with pytest.raises(FullGameProtocolError):
        probe.start("d", None)


def test_a_probe_frame_with_a_foreign_hand_stops_the_game() -> None:
    frame = _request("declare_blocker", _frame("b0", ["big"]), _table(), minimum=0)
    rows = frame["pilot_state"]["players"]
    rows[:] = [
        {
            "player_id": row["player_id"],
            "seat": index,
            "is_actor": row["player_id"] == frame["actor_id"],
        }
        for index, row in enumerate(rows)
    ]

    class Client:
        def request(self, *_args: object) -> dict[str, Any]:
            return {"decision": frame}

    probe = full_game.BridgeCombatProbe(Client())  # type: ignore[arg-type]
    assert probe.start("d", None) == {"decision": frame}
    next(row for row in rows if not row["is_actor"])["hand"] = [{"name": "Counterspell"}]
    with pytest.raises(full_game.FullGameConformanceError):
        probe.start("d", None)


def test_the_look_ahead_is_off_unless_asked_for() -> None:
    command = ("java", "-jar", "bridge.jar")
    assert not full_game.XmageFullGameRunner(command).combat_look_ahead
    switched_on = ("java", full_game.TACTICAL_PROBE_FLAG, "-jar", "bridge.jar")
    assert full_game.XmageFullGameRunner(switched_on).combat_look_ahead
    off = f"-D{full_game.TACTICAL_PROBE_PROPERTY}=false"
    read = full_game.tactical_probe_setting  # as the JVM reads it
    assert read(("java", full_game.TACTICAL_PROBE_FLAG, off, "-jar", "b.jar")) is False
    assert read(("java", "-jar", "b.jar", full_game.TACTICAL_PROBE_FLAG)) is None
    policy = _policy()
    assert policy._planner is None


def test_the_duel_passes_probes_through_the_pipes_of_a_pilot_process() -> None:
    process = duel.PilotProcess.__new__(duel.PilotProcess)
    replies = [{"probe": ["start", "d", None]}, {"probe": ["step", "p", {}]}, {"answer": {"x": 1}}]

    class Pipes:
        stdin = io.StringIO()
        stdout = io.StringIO("".join(json.dumps(reply) + "\n" for reply in replies))

    class Probe:
        def start(self, *_args: object) -> dict[str, Any]:
            return {"probe_id": "p"}

        def step(self, *_args: object) -> dict[str, Any]:
            raise tactics.ProbeRefused("stale")

    process._process = Pipes()  # type: ignore[assignment]
    assert process.ask({"kind": "decide"}, Probe()) == {"answer": {"x": 1}}
    sent = [json.loads(line) for line in Pipes.stdin.getvalue().splitlines()]
    assert sent == [{"kind": "decide"}, {"probe_id": "p"}, {"refused": "stale"}]


def test_play_and_series_look_ahead_and_name_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"x")
    flag, off_flag = (
        full_game.TACTICAL_PROBE_FLAG,
        f"-D{full_game.TACTICAL_PROBE_PROPERTY}=false",
    )

    def commands(*options: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        base = ("java", *options, "-jar", str(jar), "full-game")
        monkeypatch.setenv(launch.ENGINE_COMMAND_ENV, " ".join(base))
        series = launch.series_engine(tmp_path, 3)
        interactive = launch.interactive_bridge_command(base)
        assert interactive is not None and series is not None
        assert launch.interactive_bridge_command(interactive) == interactive
        return interactive, series.command

    monkeypatch.delenv(launch.ENGINE_COMMAND_ENV, raising=False)
    assert play.studio_policy_version() == play.POLICY_VERSION
    for command in commands():
        assert command.count(flag) == 1
        assert play.policy_version_of(command) == play.studio_policy_version()
    ahead = play.header_pilot_fingerprint()
    # switched off in the environment: the plain pilots, under their own name everywhere
    for command in commands(off_flag):
        assert flag not in command
        assert play.policy_version_of(command) == play.studio_policy_version()
    assert play.studio_policy_version() == play.PLAIN_POLICY_VERSION != play.POLICY_VERSION
    # two policies, two pilots: nothing counts the two kinds of games together
    assert play.header_pilot_fingerprint() != ahead


# --- everybody at one player, and boards too big to try anything ---------------------------------

_ENGINE_ID = "59bd2047-cfe2-47ec-9c7d-1cf521eaadc7"


def _swarm(attackers: int, blockers: int, life: int) -> dict[str, Any]:
    """An attack frame with the engine's own id for an opponent the state calls by seat."""
    state = _state(
        actor_board=[_card(f"a{n}", "Scute Swarm", 1, 1) for n in range(attackers)],
        opponent_board=[_card(f"d{n}", "Fixture Wall", 1, 3) for n in range(blockers)],
        actor_life=14,
        opponent_life=life,
    )
    foe = state["players"][1]
    options = [
        _option("hold", "hold_attacker", "Do not attack with Scute Swarm", object_id="a0"),
        _option(
            "go",
            "declare_attacker",
            f"Scute Swarm attacks Full Game Seat {foe['seat'] + 1}",
            object_id="a0",
            defender_id=_ENGINE_ID,
        ),
    ]
    return _request("declare_attacker", options, state)


def test_an_opponent_named_by_seat_is_attacked_by_everybody_once() -> None:
    request = _swarm(3, 1, 40)
    offers = {f"a{n}": tactics._Offer([_ENGINE_ID, "d0"]) for n in range(3)}
    starts = tactics.CombatPlanner._starts(True, offers, request)
    assert {f"a{n}": (_ENGINE_ID,) for n in range(3)} in starts
    assert {f"a{n}": ("d0",) for n in range(3)} not in starts  # a planeswalker, not a player


def _crowd(
    army: list[dict[str, Any]], blockers: int = 30, unable: tuple[str, ...] = ()
) -> list[str]:
    """Who attacks, asked creature by creature as the engine does it."""
    engine = _Engine(lambda _declaration: None)
    policy = _policy()
    policy.look_ahead(engine)
    base = _swarm(0, blockers, 40)
    base["pilot_state"]["players"][0]["battlefield"].extend(army)
    going = []
    for offset, card in enumerate(army, 1):
        frame = copy.deepcopy(base)
        frame |= {"decision_id": f"attack-{offset}", "decision_offset": offset}
        frame["legal_options"] = [
            {**option, "metadata": {**option["metadata"], "object_id": card["object_id"]}}
            for option in base["legal_options"]
            if option["option_type"] == "hold_attacker" or card["object_id"] not in unable
        ]
        if policy.decide(frame)["selected_option_ids"] == ["go"]:
            going.append(card["object_id"])
    assert engine.tried == []  # nothing is tried on a board of this size
    return going


def _scutes(count: int) -> list[dict[str, Any]]:
    return [_card(f"a{n}", "Scute Swarm", 1, 1) for n in range(count)]


@pytest.mark.parametrize(("blockers", "attackers"), [(30, 70), (60, 100), (61, 0)])
def test_a_crowded_board_attacks_with_what_it_takes(blockers: int, attackers: int) -> None:
    assert len(_crowd(_scutes(100), blockers)) == attackers


def test_creatures_that_stay_home_do_not_stop_the_others() -> None:
    bird = _card("bird", "Birds of Paradise", 0, 1)
    army = _scutes(100)
    assert len(_crowd([bird, *army])) == 70
    assert len(_crowd([*army[:40], bird, *army[40:]])) == 70
    copter = {**_card("copter", "Smuggler's Copter", 3, 3), "card_types": ["Artifact"]}
    village = {"object_id": "village", "name": "Treetop Village", "card_types": ["Land"]}
    assert len(_crowd([village, copter, *army])) == 70  # offered, but not counted as creatures
    assert len(_crowd(army, unable=("a1",))) == 69  # the engine does not let this one go there


def test_the_order_of_the_engine_decides_between_equal_players() -> None:
    """The engine draws new ids for every game, so sorting by them would not repeat a game."""
    for ids in (("x", "y"), ("y", "x")):
        offers = {"a0": tactics._Offer([*ids])}
        starts = tactics.CombatPlanner._starts(True, offers, _swarm(1, 0, 40))
        assert starts[1:] == [{"a0": (ids[0],)}, {"a0": (ids[1],)}]


def test_of_two_equal_players_the_first_one_offered_is_attacked() -> None:
    for ids in (("x", "y"), ("y", "x")):
        request = _swarm(3, 0, 1)
        state = request["pilot_state"]
        foe = state["players"][1]
        state["players"][2:] = [{**copy.deepcopy(foe), "player_id": "op-9", "seat": 7}]
        request["legal_options"] = [
            _option(name, "declare_attacker", label, object_id="a0", defender_id=name)
            for name, label in zip(
                ids,
                (f"attacks Full Game Seat {state['players'][1]['seat'] + 1}", "Full Game Seat 8"),
                strict=True,
            )
        ]
        plan = tactics.overrun(request, state)
        assert plan is not None
        assert {target for targets in plan.values() for target in targets} == {ids[0]}


def test_which_of_several_equal_creatures_attacks_does_not_hang_on_ids() -> None:
    for ids in (("x", "y"), ("y", "x")):
        request = _swarm(0, 0, 1)
        army = [_card(name, "Scute Swarm", 1, 1) for name in ids]
        request["pilot_state"]["players"][0]["battlefield"].extend(army)
        plan = tactics.overrun(request, request["pilot_state"])
        assert plan is not None
        assert plan[ids[0]] and not plan[ids[1]]


def test_creatures_that_cannot_attack_are_not_counted() -> None:
    walls = [_card(f"w{n}", "Wall of Omens", 4, 4) for n in range(99)]
    gone = [{**card, "phased_out": True} for card in _scutes(60)]
    for army in ([*walls, *_scutes(1)], gone):
        request = _swarm(0, 0, 40)
        request["pilot_state"]["players"][0]["battlefield"].extend(army)
        assert tactics.overrun(request, request["pilot_state"]) is None


@pytest.mark.parametrize(("size", "chosen"), [(99, "land"), (100, "pass")])
def test_a_seat_with_an_army_adds_no_more_lands(size: int, chosen: str) -> None:
    state = _state(actor_board=[_card(f"a{n}", "Scute Swarm", 1, 1) for n in range(size)])
    state["active_player_id"] = state["actor_id"]
    land = _option(
        "land", "play_land", "Play Forest", ability_type="play_land", source_name="Forest"
    )
    request = _request("priority", [_PASS, land], state)
    assert _policy().decide(request)["selected_option_ids"] == [chosen]


@pytest.mark.parametrize(
    ("name", "adds"),
    [
        ("Evolving Wilds", True),
        ("Windswept Heath", True),
        ("Chord of Calling", False),
        ("Avenger of Zendikar", True),
        ("Swords to Plowshares", False),
    ],
)
def test_what_counts_as_more_board(name: str, adds: bool) -> None:
    option = _option("x", "activated_ability", name, source_name=name)
    assert priority._adds_to_the_board(option) is adds


def test_the_evaluation_counts_mana_and_what_a_commander_costs_by_now() -> None:
    state = _table()
    me = state["actor_id"]
    before = tactics.win_chance(state, me)
    richer = copy.deepcopy(state)
    mine = next(p for p in richer["players"] if p["player_id"] == me)
    mine["battlefield"].append(
        {"object_id": "ring", "name": "Sol Ring", "abilities": ["{T}: Add {C}{C}."]}
    )
    assert tactics.win_chance(richer, me) > before
    mine["battlefield"][-1] = {"object_id": "ring", "name": "Propaganda", "abilities": []}
    assert tactics.win_chance(richer, me) == before
    state["commander_status"] = [{"owner_id": me, "commander_tax": 4}]
    assert tactics.win_chance(state, me) < before
