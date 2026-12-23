"""Measure whether one pilot plays better than another: both sit at the same table.

A before/after run seats one pilot on all four chairs, so it shows changed behaviour but not
strength: every seat gets better or worse together. Here two pilot versions ("base" and "new")
share each table, half the seats each. Every table is played twice with the same decks, the same seed
and the same bridge jar, and the second game swaps the seats. Two equal pilots therefore score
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

``--new-lookahead samples=3,horizon_turns=4`` lets the new pilot try its candidates on copies of
the engine's game (issue #2483); the two trees may then be the same.

``--deck-plan new`` gives only the new pilot the deck plan (key cards, combos, engines) that
Studio games hand to every seat, ``both`` gives it to all seats, the default leaves it out.

Results are ``SIMULATED_RESULT``: local measurements for pilot work, not qualification evidence.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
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
    runner = XmageFullGameRunner(("unused",))
    setups: dict[tuple[tuple[str, ...], bool], Any] = {}
    policy: Any = None
    evaluator: Any = None
    for line in iter(sys.stdin.readline, ""):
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
                evaluator = None
                if message.get("lookahead"):
                    evaluator = _lookahead(policy, message, _ParentBridge(out))
            elif kind == "decide":
                reply["answer"] = policy.decide(message["request"])
            elif kind == "lookahead_stats":
                reply["stats"] = evaluator.stats() if evaluator is not None else None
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
        out.write(json.dumps(reply) + "\n")
        out.flush()
    return 0


class _ParentBridge:
    """The bridge client of the parent process, reached from a pilot process."""

    def __init__(self, out: IO[str]) -> None:
        self._out = out

    def request(
        self, message_type: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        self._out.write(json.dumps({"bridge": [message_type, payload]}) + "\n")
        self._out.flush()
        reply: dict[str, Any] = json.loads(sys.stdin.readline())
        if "error" in reply:
            raise RuntimeError(f"bridge: {reply['error']}")
        result: dict[str, object] = reply["result"]
        return result


def _lookahead(policy: Any, message: Mapping[str, Any], client: _ParentBridge) -> Any:
    from commander_lab.engine.rules.full_game import audit_actor_scoped_frame
    from commander_lab.engine.rules.full_game_pilot import LookaheadConfig, LookaheadEvaluator

    evaluator = LookaheadEvaluator(
        client=client,
        clone_policy=policy.clone_for_rollout,
        game_seed=message["seed"],
        config=LookaheadConfig(enabled=True, **message["lookahead"]),
        frame_auditor=audit_actor_scoped_frame,
    )
    policy.set_lookahead_chooser(evaluator.choose_priority_option)
    return evaluator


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
        source = Path(str(self.ask({"kind": "where"})["source"]))
        if not source.is_relative_to((tree / "src").resolve()):
            raise RuntimeError(f"pilot process loaded {source}, not the tree {tree}")

    def ask(self, message: Mapping[str, Any], bridge: Any = None) -> dict[str, Any]:
        """The reply to ``message``; the pilot may use ``bridge`` for look-ahead meanwhile."""
        reply = self._exchange(message)
        while "bridge" in reply:
            if bridge is None:
                raise RuntimeError("pilot process asked for a bridge outside a game")
            try:
                answer = {"result": bridge.request(*reply["bridge"])}
            except Exception as exc:
                answer = {"error": f"{type(exc).__name__}: {exc}"[:400]}
            reply = self._exchange(answer)
        if "error" in reply:
            raise RuntimeError(f"pilot process: {reply['error']}")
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
        return reply


class DuelPolicy:
    """Route each decision to the pilot version that holds the asked seat."""

    def __init__(
        self,
        pilots: Mapping[str, Any],
        new_seats: Sequence[int],
        sink: IO[str] | None = None,
    ) -> None:
        self._pilots = pilots
        self._new_seats = frozenset(new_seats)
        self._sink = sink
        #: The bridge client of the running game, for a pilot that looks ahead.
        self.bridge: Any = None

    def decide(self, request: dict[str, Any]) -> dict[str, Any]:
        seat = int(request["pilot_state"]["seat"]) + 1
        arm = "new" if seat in self._new_seats else "base"
        if request.get("decision_class") == "declare_attacker":
            other = "base" if arm == "new" else "new"
            self._pilots[other].ask({"kind": "attack_elsewhere"})
        reply = self._pilots[arm].ask({"kind": "decide", "request": request}, self.bridge)
        answer: dict[str, Any] = reply["answer"]
        if self._sink is not None:
            row = {"arm": arm, "request": request, "answer": answer, "pilot_s": 0.0}
            self._sink.write(json.dumps(row) + "\n")
        return answer


# --- playing ----------------------------------------------------------------------------------


class _DuelRunner(XmageFullGameRunner):
    """The normal runner with a duel policy per game (looked up by the scenario object)."""

    def __init__(self, command: tuple[str, ...], pilots: Mapping[str, PilotProcess]) -> None:
        super().__init__(command, private_card_repository=True)
        self._pilot_processes = pilots
        self.games: dict[int, dict[str, Any]] = {}
        self._sink: IO[str] | None = None
        self.lookahead_stats: list[dict[str, int] | None] = []

    def decision_policy(self, scenario: Any, decks: Any, pilots: Any) -> Any:
        self._validated_policy(scenario, decks, pilots)  # the same input checks as every game
        game = self.games[id(scenario)]
        for arm, process in self._pilot_processes.items():
            opening = {"kind": "game", "decks": game["decks"], "seed": game["seed"]}
            process.ask(
                opening
                | {
                    "lookahead": game["lookahead"] if arm == "new" else None,
                    "deck_plan": arm in game["deck_plan"],
                }
            )
        self.close_sink()
        if game["record"]:
            self._sink = gzip.open(  # noqa: SIM115 - closed by close_sink after the game
                game["record"], "wt", encoding="utf-8", compresslevel=3
            )
        return DuelPolicy(self._pilot_processes, game["new_seats"], self._sink)

    def _drive(self, client: Any, policy: Any, **options: Any) -> Any:
        policy.bridge = client
        outcome = super()._drive(client, policy, **options)
        self.lookahead_stats.append(
            self._pilot_processes["new"].ask({"kind": "lookahead_stats"}).get("stats")
        )
        return outcome

    def close_sink(self) -> None:
        if self._sink is not None:
            self._sink.close()
            self._sink = None


_PROCESSES: dict[str, PilotProcess] = {}


def _play_chunk(job: dict[str, Any]) -> list[dict[str, Any]]:
    """Both games of each seed in ``job``, in one bridge JVM."""
    for arm in ARMS:
        if arm not in _PROCESSES:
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
                "lookahead": job["lookahead"],
                "deck_plan": job["deck_plan"],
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
    for row, outcome in zip(rows, outcomes, strict=True):
        row |= bench._row_of(outcome) | {"wall_s": wall}
    if job["lookahead"] and len(runner.lookahead_stats) == len(rows):
        for row, stats in zip(rows, runner.lookahead_stats, strict=True):
            row["lookahead"] = stats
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
        "new_lookahead": args.new_lookahead,
        "deck_plan": args.deck_plan,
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
            "lookahead": args.new_lookahead,
            "deck_plan": DECK_PLAN_ARMS[args.deck_plan],
        }
        for start in range(0, len(args.seeds), size)
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for rows in pool.map(_play_chunk, jobs):
            report["games"].extend(rows)
            # written after every chunk: an interrupted run keeps what it played
            args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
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
        if len(pair) != 2 or any(game.get("status") != "ok" for game in pair):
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


def summary(reports: Sequence[Mapping[str, Any]], *, resamples: int = 10_000) -> dict[str, Any]:
    """Share of the new pilot with a 95 % bootstrap interval over the seed pairs."""
    games = [game for report in reports for game in report["games"]]
    points, dropped = pair_points(games)
    values = list(points.values())
    failed = sum(game.get("status") != "ok" for game in games)
    result: dict[str, Any] = {
        "pairs": len(values),
        "pairs_left_out": len(dropped),
        "games_failed": failed,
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
    if low > 0.5:
        result["verdict"] = "NEW_STRONGER"
    elif high < 0.5:
        result["verdict"] = "NEW_WEAKER"
    return result


def _lookahead_settings(text: str) -> dict[str, float]:
    settings: dict[str, float] = {}
    for item in text.split(","):
        name, _, number = item.partition("=")
        value = float(number)
        settings[name] = int(value) if value.is_integer() and name != "min_margin" else value
    return settings


def report(args: argparse.Namespace) -> int:
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.files]
    keys = (
        "bridge_jar_sha256",
        "engine_pin",
        "arms",
        "decks",
        "seats",
        "new_lookahead",
        "deck_plan",
    )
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
    play.add_argument("--workers", type=int, default=1)
    play.add_argument("--seeds-per-jvm", type=int, default=4)
    play.add_argument("--jvm-option", action="append", default=[])
    play.add_argument(
        "--new-lookahead",
        type=_lookahead_settings,
        help="look-ahead settings of the new pilot, NAME=NUMBER,... (default: no look-ahead)",
    )
    play.add_argument("--record", type=Path, help="folder for the decisions of every game")
    show = commands.add_parser("report")
    show.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)
    if args.command == "serve":
        return serve()
    return run(args) if args.command == "run" else report(args)


if __name__ == "__main__":
    raise SystemExit(main())
