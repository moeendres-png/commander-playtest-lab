"""Measure whether one pilot plays better than another: both sit at the same table.

A before/after run seats one pilot on all four chairs, so it shows changed behaviour but not
strength: every seat gets better or worse together. Here two pilot versions ("base" and "new")
share each table, half the seats each. Every table is played twice with the same decks, the same
seed and the same bridge jar, and the second game swaps the seats. Two equal pilots therefore score
exactly one win out of the two games, whatever the decks are worth.

    git worktree add ../lab-base origin/main
    python scripts/pilot_duel.py run --jar bridge.jar --base ../lab-base --new . \\
        --seeds hash:dev-a:40 --workers 3 --out duel.json
    python scripts/pilot_duel.py report duel.json [more.json ...]

Each version is a source tree; its policy runs in its own Python process with that tree's
``src`` first on the path, so neither the code nor the card data of the two can mix. The tables
are different decks drawn from the precons (or ``--decks``) by the seed; ``--seats`` sets how many
(four by default, any even number up to eight).

``--record DIR`` also stores every decision (request and answer) as gzipped JSON lines, for
finding mistakes in real play.

``--deck-plan new`` gives only the new pilot the deck plan (key cards, combos, engines) that
Studio games hand to every seat, ``both`` gives it to all seats, the default leaves it out.

``--look-ahead new`` lets only the new pilot try its combat declarations on copies of the game
(#2680), ``both`` lets every seat do it.

Results are ``SIMULATED_RESULT``: local measurements for pilot work, not qualification evidence.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import random
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from typing import IO, Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import benchmark_xmage_full_games as bench  # noqa: E402
import run_real_4p_full_game_smoke as smoke  # noqa: E402

from commander_lab.agents import derive_deck_plan  # noqa: E402
from commander_lab.candidates.models import FutureXmageScenario  # noqa: E402
from commander_lab.engine.rules.fast_jvm_options import fast_jvm_options  # noqa: E402
from commander_lab.engine.rules.full_game import XmageFullGameRunner  # noqa: E402
from commander_lab.engine.rules.project import load_rules_deck_snapshot  # noqa: E402
from commander_lab.models import RulesDeckInput  # noqa: E402

DEFAULT_DECK_DIR = "data/decks/precons"
ARMS = ("base", "new")
DECK_PLAN_ARMS = {"none": (), "new": ("new",), "both": ARMS}


def splits(seats: int) -> list[tuple[int, ...]]:
    """The ways to give half the seats to the new pilot; the swapped game takes the complement."""
    return [(1, *rest) for rest in combinations(range(2, seats + 1), seats // 2 - 1)]


def table_for(
    seed: int, decks: Sequence[str], seats: int = 4
) -> tuple[tuple[str, ...], tuple[int, ...]]:
    """The decks (in seat order) and the seats of the new pilot in the first game."""
    rng = random.Random(f"pilot-duel:{seed}")
    return tuple(rng.sample(sorted(decks), seats)), rng.choice(splits(seats))


def swapped(taken: Sequence[int]) -> tuple[int, ...]:
    return tuple(seat for seat in range(1, 2 * len(taken) + 1) if seat not in taken)


def _setup(paths: Sequence[str], deck_plan: bool = False) -> tuple[Any, Any, Any]:
    """Scenario, decks and pilots of one table of any size."""
    table: list[RulesDeckInput] = []
    for path in paths:
        deck, _source = smoke._ensure_deck_hash(load_rules_deck_snapshot(ROOT / path))
        table.append(deck)
    first = table[0]
    scenario = FutureXmageScenario(
        candidate_id=first.deck_id,
        deck_hash=str(first.deck_hash),
        opponent_deck_ids=tuple(deck.deck_id for deck in table[1:]),
        player_count=len(table),
        seat=1,
        scenario_id="pilot-duel",
        seed=1,
        xmage_commit=smoke.XMAGE_COMMIT,
        bridge_version="xmage-engine-bridge-0.1.0-SNAPSHOT",
        pilot_identity="GenericCommanderPilot",
        pilot_version="1.0.0",
        decision_policy_version="xmage-full-game-policy-1.0.0",
    )
    pilots = tuple(smoke._binding(seat, deck) for seat, deck in enumerate(table, start=1))
    if deck_plan:
        pilots = tuple(
            pilot.model_copy(
                update={
                    "config": pilot.config.model_copy(
                        update={"deck_plan": derive_deck_plan(deck).as_dict()}
                    )
                }
            )
            for pilot, deck in zip(pilots, table, strict=True)
        )
    return scenario, tuple(table), pilots


# --- one pilot version in its own process -----------------------------------------------------


def serve() -> int:
    """Answer decisions for one source tree (stdin and stdout are JSON lines)."""
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # a stray print must not enter the protocol

    def send(reply: Mapping[str, Any]) -> None:
        out.write(json.dumps(reply) + "\n")
        out.flush()

    runner = XmageFullGameRunner(("unused",))
    setups: dict[tuple[tuple[str, ...], bool], Any] = {}
    policy: Any = None
    for line in sys.stdin:
        message = json.loads(line)
        kind = message["kind"]
        reply: dict[str, Any] = {}
        try:
            if kind == "game":
                table = (tuple(message["decks"]), bool(message.get("deck_plan")))
                if table not in setups:
                    setups[table] = _setup(*table)
                scenario, decks, pilots = setups[table]
                scenario = scenario.model_copy(update={"seed": message["seed"]})
                policy = runner.decision_policy(scenario, decks, pilots)
                if message.get("look_ahead"):
                    policy.look_ahead(_PipedProbe(send))
            elif kind == "decide":
                reply["answer"] = policy.decide(message["request"])
            elif kind == "attack_elsewhere":
                # The policy forgets old block rounds whenever any seat declares an attacker;
                # an attack answered by the other version must have the same effect here.
                policy._block_frame_asks.clear()
                policy._block_round.clear()
            elif kind == "where":
                import commander_lab

                reply["source"] = str(Path(commander_lab.__file__).resolve())
        except Exception as exc:
            reply["error"] = f"{type(exc).__name__}: {exc}"[:400]
        send(reply)
    return 0


class _PipedProbe:
    """Pilot process side of the look-ahead: the process that plays the game does the asking."""

    def __init__(self, send: Callable[[Mapping[str, Any]], None]) -> None:
        self._send = send

    def start(self, decision_id: str, declaration: Any) -> dict[str, Any]:
        return self._ask(["start", decision_id, declaration])

    def step(self, probe_id: str, response: dict[str, Any]) -> dict[str, Any]:
        return self._ask(["step", probe_id, response])

    def _ask(self, call: list[Any]) -> dict[str, Any]:
        from commander_lab.engine.rules.full_game_pilot.tactics import ProbeRefused

        self._send({"probe": call})
        reply: dict[str, Any] = json.loads(sys.stdin.readline())
        if "refused" in reply:
            raise ProbeRefused(reply["refused"])
        return reply


class PilotProcess:
    """The policy of one source tree, reached over pipes."""

    def __init__(self, tree: Path) -> None:
        env = dict(os.environ, PYTHONPATH=str(tree / "src"))
        self._process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "serve"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
        )
        try:
            source = Path(str(self.ask({"kind": "where"})["source"]))
            if not source.is_relative_to((tree / "src").resolve()):
                raise RuntimeError(f"pilot process loaded {source}, not the tree {tree}")
        except BaseException:
            self.close()
            raise

    @property
    def alive(self) -> bool:
        return self._process.poll() is None

    def close(self) -> None:
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=3)
        for pipe in (self._process.stdin, self._process.stdout):
            if pipe is not None:
                pipe.close()

    def ask(self, message: Mapping[str, Any], probe: Any = None) -> dict[str, Any]:
        """The answer to ``message``; ``probe`` serves the look-ahead calls made on the way."""
        reply = self._exchange(message)
        if "probe" in reply:
            # imported late: the tree of an older pilot does not have it
            from commander_lab.engine.rules.full_game_pilot.tactics import ProbeRefused
        while "probe" in reply:
            kind, *call = reply["probe"]
            try:
                reply = self._exchange(getattr(probe, kind)(*call))
            except ProbeRefused as exc:
                reply = self._exchange({"refused": str(exc)})
        return reply

    def _exchange(self, message: Mapping[str, Any]) -> dict[str, Any]:
        stdin, stdout = self._process.stdin, self._process.stdout
        if stdin is None or stdout is None:
            raise RuntimeError("pilot process has no pipes")
        stdin.write(json.dumps(message) + "\n")
        stdin.flush()
        line = stdout.readline()
        if not line:
            raise RuntimeError("pilot process ended")
        reply: dict[str, Any] = json.loads(line)
        if "error" in reply:
            raise RuntimeError(f"pilot process: {reply['error']}")
        return reply


class DuelPolicy:
    """Route each decision to the pilot version that holds the asked seat."""

    def __init__(
        self,
        pilots: Mapping[str, Any],
        new_seats: Sequence[int],
        sink: IO[str] | None = None,
        asked: dict[str, Any] | None = None,
    ) -> None:
        self._asked = asked if asked is not None else {}
        self._pilots = pilots
        self._new_seats = frozenset(new_seats)
        self._sink = sink
        self._probe: Any = None

    def look_ahead(self, probe: Any) -> None:
        self._probe = probe

    def decide(self, request: dict[str, Any]) -> dict[str, Any]:
        seat = int(request["pilot_state"]["seat"]) + 1
        arm = "new" if seat in self._new_seats else "base"
        self._asked["last_arm"] = arm  # the arm a game that stops here is charged to
        if request.get("decision_class") == "declare_attacker":
            other = "base" if arm == "new" else "new"
            self._asked["last_arm"] = other
            self._pilots[other].ask({"kind": "attack_elsewhere"})
            self._asked["last_arm"] = arm
        message = {"kind": "decide", "request": request}
        pilot = self._pilots[arm]
        reply = pilot.ask(message, self._probe) if self._probe else pilot.ask(message)
        answer: dict[str, Any] = reply["answer"]
        if self._sink is not None:
            row = {"arm": arm, "request": request, "answer": answer, "pilot_s": 0.0}
            self._sink.write(json.dumps(row) + "\n")
        return answer


# --- playing ----------------------------------------------------------------------------------


class _DuelRunner(XmageFullGameRunner):
    """The normal runner with a duel policy per game (looked up by the scenario object)."""

    def __init__(
        self,
        command: tuple[str, ...],
        pilots: Mapping[str, PilotProcess],
    ) -> None:
        super().__init__(command, private_card_repository=True)
        self._pilot_processes = pilots
        self.games: dict[int, dict[str, Any]] = {}
        self._sink: IO[str] | None = None

    def decision_policy(self, scenario: Any, decks: Any, pilots: Any) -> Any:
        self._validated_policy(scenario, decks, pilots)  # the same input checks as every game
        game = self.games[id(scenario)]
        for arm, process in self._pilot_processes.items():
            opening = {"kind": "game", "decks": game["decks"], "seed": game["seed"]}
            process.ask(
                opening
                | {
                    "deck_plan": arm in game["deck_plan"],
                    "look_ahead": arm in game.get("look_ahead", ()),
                }
            )
        self.close_sink()
        if game["record"]:
            self._sink = gzip.open(  # noqa: SIM115 - closed by close_sink after the game
                game["record"], "wt", encoding="utf-8", compresslevel=3
            )
        return DuelPolicy(self._pilot_processes, game["new_seats"], self._sink, game)

    def close_sink(self) -> None:
        if self._sink is not None:
            self._sink.close()
            self._sink = None


_PROCESSES: dict[str, PilotProcess] = {}


def _play_chunk(job: dict[str, Any]) -> list[dict[str, Any]]:
    """Both games of each seed in ``job``, in one bridge JVM."""
    for arm in ARMS:
        existing = _PROCESSES.get(arm)
        if existing is None or not existing.alive:
            if existing is not None:
                existing.close()
            _PROCESSES[arm] = PilotProcess(Path(job["trees"][arm]))
    runner = _DuelRunner(tuple(job["command"]), _PROCESSES)
    games, rows = [], []
    for seed in job["seeds"]:
        decks, first = table_for(seed, job["decks"], job["seats"])
        setup = _setup(decks)
        for leg, seats in enumerate((first, swapped(first))):
            scenario = setup[0].model_copy(update={"seed": seed})
            record = str(Path(job["record"]) / f"{seed}-{leg}.jsonl.gz") if job["record"] else None
            row = {"seed": seed, "leg": leg, "decks": list(decks), "new_seats": list(seats)}
            runner.games[id(scenario)] = {
                **row,
                "record": record,
                "deck_plan": job["deck_plan"],
                "look_ahead": job["look_ahead"],
            }
            games.append((scenario, setup[1], setup[2]))
            rows.append(row)
    started = time.monotonic()
    try:
        outcomes: list[Any] = runner.run_batch(games)
    except Exception as exc:
        outcomes = [exc] * len(games)
    runner.close_sink()
    wall = round((time.monotonic() - started) / len(games), 2)
    for (scenario, _decks, _pilots), row, outcome in zip(games, rows, outcomes, strict=True):
        row |= bench._row_of(outcome) | {"wall_s": wall}
        if row.get("status") != "ok":
            row["failed_arm"] = runner.games[id(scenario)].get("last_arm")
    return rows


def _commit(tree: Path) -> dict[str, object]:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(tree), *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    return {
        "commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
    }


def run(args: argparse.Namespace) -> int:
    # imported late: a pilot process runs this file with the tree of an older pilot
    from commander_lab.engine.rules.full_game import TACTICAL_PROBE_FLAG

    decks = sorted(
        path.relative_to(ROOT).as_posix()
        for folder in args.decks
        for path in (ROOT / folder).glob("*.json")
    )
    size = args.seeds_per_jvm
    command = bench.bridge_command(
        args.jar,
        [
            *fast_jvm_options(args.jar),
            *args.jvm_option,
            *([] if args.look_ahead == "none" else [TACTICAL_PROBE_FLAG]),
            f"-D{bench.GAMES_PER_JVM_PROPERTY}={2 * size}",
        ],
    )
    if args.record:
        args.record.mkdir(parents=True, exist_ok=True)
    trees = {"base": args.base.resolve(), "new": args.new.resolve()}
    report: dict[str, Any] = {
        "classification": "SIMULATED_RESULT",
        "bridge_jar_sha256": bench.file_sha256(args.jar),
        "engine_pin": json.loads((ROOT / "config/rules_engines.json").read_text(encoding="utf-8"))[
            "primary_engine"
        ]["commit"],
        "arms": {arm: _commit(tree) for arm, tree in trees.items()},
        "decks": args.decks,
        "seats": args.seats,
        "deck_plan": args.deck_plan,
        "look_ahead": args.look_ahead,
        "games": [],
    }
    jobs = [
        {
            "seeds": args.seeds[start : start + size],
            "decks": decks,
            "seats": args.seats,
            "command": command,
            "trees": {arm: str(tree) for arm, tree in trees.items()},
            "record": str(args.record.resolve()) if args.record else None,
            "deck_plan": DECK_PLAN_ARMS[args.deck_plan],
            "look_ahead": DECK_PLAN_ARMS[args.look_ahead],
        }
        for start in range(0, len(args.seeds), size)
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for rows in pool.map(_play_chunk, jobs):
            report["games"].extend(rows)
            # written atomically after every chunk: an interrupted run keeps what it played
            tmp_out = args.out.with_name(f".{args.out.name}.tmp")
            tmp_out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
            tmp_out.replace(args.out)
            print(json.dumps(summary([report])), flush=True)
    return 0


# --- the figure -------------------------------------------------------------------------------


def pair_points(games: Sequence[Mapping[str, Any]]) -> tuple[dict[int, float], list[int]]:
    """Points of the new pilot per finished seed pair (0..2, equal pilots score 1), and the
    seeds left out because one of their games did not finish."""
    legs: dict[int, list[Mapping[str, Any]]] = {}
    for game in games:
        legs.setdefault(int(game["seed"]), []).append(game)
    points: dict[int, float] = {}
    dropped: list[int] = []
    for seed, pair in legs.items():
        if (
            len(pair) != 2
            or any(game.get("status") != "ok" for game in pair)
            or {int(game["leg"]) for game in pair} != {0, 1}
        ):
            dropped.append(seed)
            continue
        first_seats = [int(seat) for seat in pair[0]["new_seats"]]
        second_seats = [int(seat) for seat in pair[1]["new_seats"]]
        if len(first_seats) != len(second_seats) or sorted((*first_seats, *second_seats)) != list(
            range(1, 2 * len(first_seats) + 1)
        ):
            dropped.append(seed)
            continue
        total = 0.0
        for game in pair:
            winners = game["winners"]
            # a draw is worth half a game to each side
            total += (
                sum(seat in game["new_seats"] for seat in winners) / len(winners)
                if winners
                else 0.5
            )
        points[seed] = total
    return points, sorted(dropped)


def _sign_test(by_pair: Mapping[float, int]) -> float:
    """Exact two-sided p value of the pairs one side won, ties left out."""
    won = sum(count for value, count in by_pair.items() if value > 1)
    lost = sum(count for value, count in by_pair.items() if value < 1)
    decided = won + lost
    tail = sum(math.comb(decided, k) for k in range(max(won, lost), decided + 1))
    return float(min(1.0, 2 * tail / 2**decided))


def summary(reports: Sequence[Mapping[str, Any]], *, resamples: int = 10_000) -> dict[str, Any]:
    """Share of the new pilot with a 95 % bootstrap interval over the seed pairs.

    A side is only called stronger when an exact sign test on the decided pairs agrees.
    """
    games = [game for report in reports for game in report["games"]]
    points, dropped = pair_points(games)
    values = list(points.values())
    failed = sum(game.get("status") != "ok" for game in games)
    by_arm = Counter(
        game.get("failed_arm") or "unknown" for game in games if game.get("status") != "ok"
    )
    result: dict[str, Any] = {
        "pairs": len(values),
        "pairs_left_out": len(dropped),
        "games_failed": failed,
        # by the arm asked last before the game stopped; "unknown" may be either
        "games_failed_by_arm": {arm: by_arm[arm] for arm in ("new", "base", "unknown")},
        "new_share": None,
        "interval_95": None,
        "verdict": "UNDECIDED",
    }
    if not values:
        return result
    by_pair = Counter(values)
    result["pair_points"] = {str(key): by_pair[key] for key in sorted(by_pair)}
    result["new_share"] = round(sum(values) / (2 * len(values)), 4)
    if len(values) < 10:
        return result  # too few pairs for an interval that means anything
    rng = random.Random(0)
    shares = sorted(
        sum(rng.choices(values, k=len(values))) / (2 * len(values)) for _ in range(resamples)
    )
    low, high = shares[int(0.025 * resamples)], shares[int(0.975 * resamples) - 1]
    result["interval_95"] = [round(low, 4), round(high, 4)]
    # With few decided pairs the bootstrap is too sure of itself: 4 won and 0 lost would pass.
    result["sign_test_p"] = round(_sign_test(by_pair), 4)
    if result["sign_test_p"] >= 0.05:
        return result
    if low > 0.5:
        # Dropped pairs can hide the losses of a pilot that stops its games.
        if not by_arm["new"] and not by_arm["unknown"]:
            result["verdict"] = "NEW_STRONGER"
    elif high < 0.5 and not by_arm["base"] and not by_arm["unknown"]:
        result["verdict"] = "NEW_WEAKER"  # the same guard for the old pilot
    return result


def report(args: argparse.Namespace) -> int:
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.files]
    keys = ("bridge_jar_sha256", "engine_pin", "arms", "decks", "seats", "deck_plan", "look_ahead")
    if any(other.get(key) != reports[0].get(key) for other in reports[1:] for key in keys):
        print("the reports differ in jar, pin, pilot commits or decks: not one sample")
        return 2
    seeds = [{game["seed"] for game in item["games"]} for item in reports]
    if len(set().union(*seeds)) != sum(map(len, seeds)):
        print("the reports share seeds: a table must not count twice")
        return 2
    print(json.dumps({"arms": reports[0]["arms"], **summary(reports)}, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="internal: one pilot version as a process")
    play = commands.add_parser("run")
    play.add_argument("--jar", type=Path, required=True)
    play.add_argument("--base", type=Path, required=True, help="source tree of the old pilot")
    play.add_argument("--new", type=Path, required=True, help="source tree of the new pilot")
    play.add_argument("--out", type=Path, required=True)
    play.add_argument("--seeds", type=bench._seeds, required=True, help="1-40 or hash:NAME:COUNT")
    play.add_argument("--decks", nargs="+", default=[DEFAULT_DECK_DIR], help="deck folders")
    play.add_argument("--seats", type=int, choices=(2, 4, 6, 8), default=4)
    play.add_argument(
        "--deck-plan",
        choices=sorted(DECK_PLAN_ARMS),
        default="none",
        help="which pilots know the deck plan that Studio games hand out",
    )
    play.add_argument(
        "--look-ahead",
        choices=sorted(DECK_PLAN_ARMS),
        default="none",
        help="which pilots try combat declarations on copies of the game",
    )
    play.add_argument("--workers", type=int, default=1)
    play.add_argument("--seeds-per-jvm", type=int, default=4)
    play.add_argument("--jvm-option", action="append", default=[])
    play.add_argument("--record", type=Path, help="folder for the decisions of every game")
    show = commands.add_parser("report")
    show.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)
    if args.command == "serve":
        return serve()
    return run(args) if args.command == "run" else report(args)


if __name__ == "__main__":
    raise SystemExit(main())
