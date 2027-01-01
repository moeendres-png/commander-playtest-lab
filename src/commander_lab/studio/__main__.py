"""Command line of the Studio store: ``python -m commander_lab.studio <command>``."""

from __future__ import annotations

import argparse
import contextlib
import json
import sqlite3
import sys
import zlib
from collections import Counter
from pathlib import Path

from . import catalog, importers
from .deck_book import list_commanders
from .decks import lab_snapshot, validate_revision
from .launch import (
    APPCDS_TRAINING_DECISIONS,
    DEFAULT_GAMES_PER_JVM,
    MAX_GAMES_PER_JVM,
    MAX_WORKERS,
    MIN_GAMES_PER_JVM,
    MIN_WORKERS,
    build_appcds_archive,
    checked_series_settings,
    series_engine,
    validate_released_seat_count,
)
from .store import BOUND_ELSEWHERE, StudioStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="commander_lab.studio", description=__doc__)
    parser.add_argument("--data", help="Studio data folder (default: from the environment)")
    commands = parser.add_subparsers(dest="command", required=True)
    scryfall = commands.add_parser("import-scryfall")
    scryfall.add_argument("path")
    scryfall_mode = scryfall.add_mutually_exclusive_group()
    scryfall_mode.add_argument("--disambiguation")
    scryfall_mode.add_argument(
        "--append-missing",
        action="store_true",
        help="add missing Oracle facts from a normalized card subset without relinking",
    )
    sim = commands.add_parser("import-simulation")
    sim.add_argument("path")
    sim.add_argument("--engine-pin", default=None)
    sim.add_argument("--pilot-policy", default="tuned")
    sim.add_argument(
        "--commander",
        required=True,
        help="commander whose deck was simulated; runs of two commanders are never counted together",
    )
    lab_deck = commands.add_parser("import-lab-deck")
    lab_deck.add_argument("path")
    lab_deck.add_argument("--deck-id")
    lab_deck.add_argument("--name")
    lab_deck.add_argument("--branch", default="main")
    check = commands.add_parser("check")
    check.add_argument("revision_id")
    check.add_argument("--allow-unowned", action="store_true")
    export = commands.add_parser("export")
    export.add_argument("revision_id")
    export.add_argument("--out", required=True)
    commands.add_parser("commanders", help="commanders with saved decks or source data")
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, help="default: 8765, with --play-only 8770")
    serve.add_argument("--open", action="store_true", help="open the browser")
    serve.add_argument(
        "--play-only",
        action="store_true",
        help="only the table and its decks: no collection, deck builder or simulations",
    )
    play = commands.add_parser(
        "play", help="play one simulated game on the rules engine and record it"
    )
    play.add_argument(
        "--deck", action="append", required=True, help="deck snapshot per seat (2 to 6 times)"
    )
    play.add_argument("--seed", type=int, required=True)
    play.add_argument("--game-id", default=None)
    play.add_argument("--max-decisions", type=int, default=50_000)
    play.add_argument(
        "--style",
        type=float,
        default=None,
        help="AI pilot style from 0.0 (aggressive) to 1.0 (control). Defaults to 0.5 (balanced).",
    )
    play.add_argument(
        "--seat-style",
        action="append",
        default=None,
        help="Seat-specific style in seat:style format (e.g. 1:0.0 or 2:1.0).",
    )
    play.add_argument(
        "--free-mulligans",
        type=int,
        default=None,
        help="Override free London mulligans (0..7; omit for Commander default).",
    )
    play.add_argument(
        "--range-of-influence",
        choices=("ALL", "ONE", "TWO"),
        default=None,
        help="Override XMage range of influence (ALL, ONE, or TWO; omit for ALL).",
    )
    chunk = commands.add_parser(
        "play-batch",
        help="play several games in one rules-engine process (used by simulation series)",
    )
    chunk.add_argument("--deck", action="append", required=True)
    chunk.add_argument(
        "--game", action="append", required=True, help="SEED:GAME_ID, once per game, in order"
    )
    chunk.add_argument("--max-decisions", type=int, default=50_000)
    chunk.add_argument("--style", type=float, default=None)
    chunk.add_argument("--private-card-repository", action="store_true")
    chunk.add_argument(
        "--record-pilot-audit",
        action="store_true",
        help="opt-in: record pilot decision requests and count objective omissions (SIMULATED_RESULT only)",
    )
    pool_worker = commands.add_parser(
        "pool-worker",
        help="worker of a series game pool: one long-lived rules-engine process, JSON lines on "
        "stdin and stdout (started by the series, not by hand)",
    )
    pool_worker.add_argument("--label", default="w1")
    pool_worker.add_argument("--private-card-repository", action="store_true")
    sim = commands.add_parser(
        "simulate",
        help="run a batch simulation series of several games, several per engine process",
    )
    sim.add_argument("--revision", default=None, help="candidate deck revision id (e.g. rev@...)")
    sim.add_argument(
        "--resume", default=None, help="batch id of an interrupted or existing series to resume"
    )
    sim.add_argument(
        "--pod",
        default="precon",
        choices=["precon", "mixed", "optimized"],
        help="pod preset",
    )
    sim.add_argument(
        "--table-size",
        type=int,
        default=None,
        help="table size in seats, 2 to 8",
    )
    sim.add_argument("--count", type=int, default=10, help="number of games to simulate")
    sim.add_argument("--base-seed", type=int, default=1000, help="starting random seed")
    sim.add_argument("--style", type=float, default=None, help="AI pilot style from 0.0 to 1.0")
    sim.add_argument(
        "--workers",
        type=int,
        default=None,
        help=f"games played at once, {MIN_WORKERS} to {MAX_WORKERS} (default: min(4, cpu count - 1))",
    )
    sim.add_argument(
        "--games-per-jvm",
        type=int,
        default=None,
        help=f"games one engine process plays, {MIN_GAMES_PER_JVM} to {MAX_GAMES_PER_JVM} "
        f"(default: {DEFAULT_GAMES_PER_JVM})",
    )
    sim.add_argument(
        "--record-pilot-audit",
        action="store_true",
        help="opt-in: record pilot decision requests and count objective omissions (SIMULATED_RESULT only)",
    )
    experiment = commands.add_parser(
        "experiment",
        help="start a paired series from an experiment plan file (B2), or rebuild the index",
    )
    experiment.add_argument(
        "action",
        nargs="?",
        choices=["fingerprints"],
        help="fingerprints: print the values the plan registers now (read-only preview)",
    )
    experiment.add_argument("--plan", default=None, help="plan JSON (the same as the web form)")
    experiment.add_argument(
        "--rebuild-index", action="store_true", help="rebuild the index from the files"
    )
    experiment.add_argument("--workers", type=int, default=None)
    experiment.add_argument("--games-per-jvm", type=int, default=None)
    experiment.add_argument(
        "--confirm-fingerprint-deviation",
        action="store_true",
        help="start although a fingerprint differs or is unknown (the run carries the note)",
    )
    create_campaign = commands.add_parser(
        "create-campaign",
        help="register a control campaign (control arms plus a gate before the main arms, "
        "#1927) and run its controls one after the other; main arms start with "
        "campaign-start-main",
    )
    create_campaign.add_argument("--plan", required=True, help="campaign plan JSON")
    create_campaign.add_argument(
        "--register-only", action="store_true", help="write the campaign files, start no game"
    )
    create_campaign.add_argument("--workers", type=int, default=None)
    create_campaign.add_argument("--games-per-jvm", type=int, default=None)
    start_controls = commands.add_parser(
        "campaign-start-controls",
        help="run the controls of a registered campaign that have not started",
    )
    start_controls.add_argument("--campaign-id", required=True)
    start_controls.add_argument("--workers", type=int, default=None)
    start_controls.add_argument("--games-per-jvm", type=int, default=None)
    status = commands.add_parser(
        "campaign-status", help="print the gate view and the report of a control campaign"
    )
    status.add_argument("--campaign-id", required=True)
    start_main = commands.add_parser(
        "campaign-start-main",
        help="start the main arms of a campaign; refused unless the gate is PASS (or off)",
    )
    start_main.add_argument("--campaign-id", required=True)
    start_main.add_argument("--block", action="append", default=None, help="main block id (repeat)")
    start_main.add_argument(
        "--confirm-jar-deviation",
        action="store_true",
        help="start although the bridge JAR differs from the one the controls played on",
    )
    start_main.add_argument("--workers", type=int, default=None)
    start_main.add_argument("--games-per-jvm", type=int, default=None)
    commands.add_parser("games")
    outcomes = commands.add_parser(
        "card-outcomes",
        help="per-card win rate with the card in the first dealt hand versus not (simulated games)",
    )
    outcomes.add_argument("--deck-id", help="one deck (default: every deck in the logs)")
    outcomes.add_argument("--games-dir", help="folder of game logs (default: the Studio games)")
    outcomes.add_argument("--min-exposed", type=int, default=100)
    outcomes.add_argument("--out", help="write the full table as JSON to this file")
    outcomes.add_argument(
        "--allow-mixed",
        action="store_true",
        help="pool mixed engine commits or pilot versions of logs without a pilot fingerprint "
        "(fingerprints are separate strata and never pooled)",
    )
    compare = commands.add_parser(
        "compare-decks",
        help="paired comparison of two deck lists on the same seeds and tables, "
        "stopping by itself once the difference is decided (simulated games)",
    )
    compare.add_argument("--base-deck", required=True, help="deck file of the base list")
    compare.add_argument("--variant-deck", required=True, help="deck file of the variant list")
    compare.add_argument(
        "--opponent",
        action="append",
        required=True,
        help="deck file of one opponent seat (repeat for each, 1 to 7)",
    )
    compare.add_argument(
        "--pairs",
        type=int,
        default=40,
        help="budget: most pairs to play, 2 to 1000 (default 40)",
    )
    compare.add_argument(
        "--look-every", type=int, default=10, help="pairs between two looks (default 10)"
    )
    compare.add_argument("--base-seed", type=int, default=1000, help="first seed (default 1000)")
    compare.add_argument(
        "--threshold-pp",
        type=float,
        default=0.0,
        help="the question: is the difference greater than this many percentage points?",
    )
    compare.add_argument(
        "--seat", type=int, default=0, help="tested seat without rotation (default 0)"
    )
    compare.add_argument(
        "--rotate-seats",
        action="store_true",
        help="rotate the tested seat through all seats of the table",
    )
    compare.add_argument("--series-id", help="game id prefix (default: cmp-<timestamp>)")
    compare.add_argument("--out", help="write the full comparison as JSON to this file")
    compare.add_argument(
        "--allow-mixed", action="store_true", help="pool mixed engine commits or pilots"
    )
    compare.add_argument(
        "--allow-unreleased-seats",
        action="store_true",
        help=(
            "allow a table above the seat lock (launch.MAX_RELEASED_SEATS, up to 8 seats); "
            "for qualification and measurement runs only"
        ),
    )
    compare.add_argument(
        "--workers",
        type=int,
        default=None,
        help=f"parallel games, {MIN_WORKERS} to {MAX_WORKERS} (default: min(4, cpu count - 1))",
    )
    compare.add_argument(
        "--games-per-jvm",
        type=int,
        default=None,
        help=f"games per JVM, {MIN_GAMES_PER_JVM} to {MAX_GAMES_PER_JVM} (default: {DEFAULT_GAMES_PER_JVM})",
    )
    compare.add_argument(
        "--record-pilot-audit",
        action="store_true",
        help="opt-in: record pilot decision requests and count objective omissions (SIMULATED_RESULT only)",
    )
    compare.add_argument(
        "--reuse-baseline",
        action="store_true",
        help="opt-in (#1589): reuse finished baseline games matching exact studio-game-key-2 with mandatory spot-check verification",
    )
    commands.add_parser("status")
    doctor_cmd = commands.add_parser(
        "doctor",
        help="check local prerequisites (Python, packages, Java 17+, bridge JAR, pin, card catalog, data dir)",
    )
    doctor_cmd.add_argument("--json", action="store_true", help="print diagnostics as JSON")
    doctor_cmd.add_argument(
        "--bridge-smoke",
        action="store_true",
        help=(
            "run a local live bridge start_engine + import_deck smoke check and show "
            "plaintext stderr diagnostics locally on failure"
        ),
    )
    handback_cmd = commands.add_parser(
        "handback",
        help="pack the doctor report, engine status and the session's game files into one ZIP",
    )
    handback_cmd.add_argument(
        "--days", type=float, default=3.0, help="game files of the last N days (default: 3)"
    )
    handback_cmd.add_argument("--all", action="store_true", help="take every game file")
    handback_cmd.add_argument("--out", type=Path, default=None, help="ZIP path to write")
    appcds_cmd = commands.add_parser(
        "build-appcds",
        help="build a companion AppCDS archive (<jar>.jsa) for faster bridge JVM startup",
    )
    appcds_cmd.add_argument("--jar", type=Path, default=None, help="bridge JAR path")
    appcds_cmd.add_argument(
        "--archive", type=Path, default=None, help="output .jsa archive path (default: <jar>.jsa)"
    )
    appcds_cmd.add_argument(
        "--decisions",
        type=int,
        default=APPCDS_TRAINING_DECISIONS,
        help=f"smoke decisions to train class loading (default: {APPCDS_TRAINING_DECISIONS})",
    )
    appcds_cmd.add_argument(
        "--deck",
        action="append",
        dest="decks",
        default=None,
        help="optional training deck path (repeat 2-6 times; defaults to repo training pod)",
    )
    appcds_cmd.add_argument("--json", action="store_true", help="print full JSON output")
    backup_cmd = commands.add_parser(
        "backup",
        help="create a timestamped, consistent local backup of the Studio store and games/",
    )
    backup_cmd.add_argument(
        "--to",
        required=True,
        type=Path,
        dest="to",
        help="destination folder outside the repository and outside the Studio data folder",
    )
    backup_cmd.add_argument("--json", action="store_true", help="print backup manifest as JSON")
    restore_cmd = commands.add_parser(
        "restore",
        help="check a backup folder and restore it into an empty data folder",
    )
    restore_cmd.add_argument(
        "--from",
        required=True,
        type=Path,
        dest="source",
        help="backup folder (the one with backup_manifest.json)",
    )
    restore_cmd.add_argument(
        "--to",
        required=True,
        type=Path,
        dest="to",
        help="new or empty folder outside the repository; existing data is never overwritten",
    )
    restore_cmd.add_argument("--json", action="store_true", help="print the report as JSON")
    migrate_cmd = commands.add_parser(
        "migrate",
        help="show what the next open does to the store (Schema 22a, #1703): --dry-run migrates "
        "a copy and reports; a real migration happens on the next open, after a backup",
    )
    migrate_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="migrate a temporary copy and report; the real store is never written",
    )
    migrate_cmd.add_argument("--json", action="store_true", help="print the report as JSON")
    export_state_cmd = commands.add_parser(
        "export-state",
        help="write the user state (decks, revisions, marks, profiles, TAM prices, play notes) as studio-user-state-3",
    )
    export_state_cmd.add_argument(
        "--to",
        help="file or folder (inside the repository only without sensitive text); default: <data>/state-exports/",
    )
    export_state_cmd.add_argument(
        "--check", action="store_true", help="only report what would block the export"
    )
    export_state_cmd.add_argument("--json", action="store_true", help="print the header as JSON")
    import_state_cmd = commands.add_parser(
        "import-state", help="read a studio-user-state-1/2/3 file into a fresh data folder"
    )
    import_state_cmd.add_argument("file")
    import_state_cmd.add_argument(
        "--verify", action="store_true", help="check the SHA-256 and list rows per table only"
    )
    import_state_cmd.add_argument("--json", action="store_true", help="print the report as JSON")
    return parser


def _card_outcomes(args: argparse.Namespace) -> int:
    import sys

    from . import card_outcomes
    from .games import games_folder
    from .store import studio_data_dir

    folder = (
        Path(args.games_dir)
        if args.games_dir
        else games_folder(Path(args.data).resolve() if args.data else studio_data_dir())
    )
    try:
        if args.deck_id:
            tables = {
                args.deck_id: card_outcomes.outcomes_for_folder(
                    folder,
                    deck_id=args.deck_id,
                    min_exposed=args.min_exposed,
                    allow_mixed=args.allow_mixed,
                )
            }
        else:
            tables = card_outcomes.outcomes_for_all_decks(
                folder, min_exposed=args.min_exposed, allow_mixed=args.allow_mixed
            )
    except ValueError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    if args.out:
        payload = tables[args.deck_id] if args.deck_id else tables
        Path(args.out).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", "utf-8")
    for table in tables.values():
        print(card_outcomes.format_table(table))
    return 0


def _ids_exhausted_text(error: BaseException) -> str:
    """The German message for a start second whose every id is taken (nothing was started)."""
    from .simulations import BATCH_ID_ATTEMPTS

    return (
        f"Keine freie Serien-Kennung: {getattr(error, 'base', '?')} und seine "
        f"{BATCH_ID_ATTEMPTS - 1} Varianten sind alle belegt. Es wurde nichts gestartet und "
        "nichts überschrieben; bitte kurz warten und erneut starten."
    )


def _series_id_used(folder: Path, series_id: str) -> bool:
    """A series record or a recorded game already carries this id."""
    from .games import games_folder
    from .series_record import series_folder

    return series_folder(folder, series_id).exists() or any(
        games_folder(folder).glob(f"{series_id}-*.jsonl*")
    )


def _claim_compare_id(folder: Path, base: str) -> str:
    """A ``cmp-<second>`` id that no game log, series record or other process holds (#1707).

    Two ``compare-decks`` in one second used to share the id: the game logs of the first were
    overwritten by the second (``<id>-<arm>-s<seed>-t<seat>``). The id is claimed with an
    exclusive file (see ``series_reservation``); the caller releases it when the run ends.
    """
    from . import series_reservation
    from .games import games_folder
    from .simulations import free_batch_id

    games = games_folder(folder)
    series_reservation.reap_stale(games)

    def used(candidate: str) -> bool:
        return _series_id_used(folder, candidate)

    def taken(candidate: str) -> bool:
        return used(candidate) or not series_reservation.claim_unless_used(games, candidate, used)

    return free_batch_id(base, taken)


def _deck_payload(path: Path) -> dict[str, object]:
    """The deck object of a deck file; an opponent profile wraps its deck in ``deck``."""
    payload = json.loads(path.read_text("utf-8"))
    inner = payload.get("deck")
    return dict(inner if isinstance(inner, dict) else payload)


def _compare_decks(args: argparse.Namespace) -> int:
    import sys
    import time

    from commander_lab.bridge_qualification import bridge_qualification
    from commander_lab.engine.rules.project import load_rules_deck_snapshot

    from . import paired_comparison, paired_series, series_reservation
    from .games import games_folder
    from .launch import bridge_jar_sha256
    from .play import (
        header_pilot_fingerprint,
        snapshot_deck_hash,
        snapshot_revision_id,
        studio_policy_version,
    )
    from .simulations import BatchIdsExhausted, canonical_xmage_engine_pin
    from .store import studio_data_dir

    series_id = ""
    folder: Path | None = None
    claimed_in: Path | None = None  # the games folder that holds this run's id claim (#1707)
    played_copies: list[Path] = []  # the decks as played, removed again if the run is refused

    def _cleanup_played_copies() -> None:
        # the decks of a run that already played games stay beside its game logs
        if played_copies and folder is not None and not _series_id_used(folder, series_id):
            for copy in played_copies:
                copy.unlink(missing_ok=True)
            with contextlib.suppress(OSError):  # keeps a folder that holds anything else
                played_copies[0].parent.rmdir()

    try:
        opponents_count = len(args.opponent)
        table_size = validate_released_seat_count(
            opponents_count,
            allow_unreleased_seats=bool(getattr(args, "allow_unreleased_seats", False)),
        )
        if not (
            paired_comparison.MIN_BUDGET_PAIRS <= args.pairs <= paired_comparison.MAX_BUDGET_PAIRS
        ):
            raise ValueError(
                f"pairs must be between {paired_comparison.MIN_BUDGET_PAIRS} and "
                f"{paired_comparison.MAX_BUDGET_PAIRS}"
            )
        if args.look_every < 1:
            raise ValueError("look-every must be at least 1")
        if args.rotate_seats:
            tested_seats = list(range(table_size))
        elif 0 <= args.seat < table_size:
            tested_seats = [args.seat]
        else:
            raise ValueError(f"seat must be within 0..{table_size - 1}")
        used_workers, used_batch = checked_series_settings(args.workers, args.games_per_jvm)
        folder = Path(args.data).resolve() if args.data else studio_data_dir()
        paths = [Path(args.base_deck), Path(args.variant_deck)]
        paths += [Path(path) for path in args.opponent]
        decks = [load_rules_deck_snapshot(path) for path in paths]
        base, variant, opponents = decks[0], decks[1], decks[2:]
        deck_ids = [deck.deck_id for deck in decks]
        if len(set(deck_ids)) != len(deck_ids):
            raise ValueError("base, variant and opponents need distinct deck ids")
        needed_seeds = -(-args.pairs // len(tested_seats))
        seeds = [args.base_seed + index for index in range(needed_seeds)]
        if args.series_id:
            series_id = paired_series.validate_series_id(args.series_id)
            if _series_id_used(folder, series_id):
                raise ValueError(f"series id {series_id} already has recorded games")
        else:
            series_id = _claim_compare_id(folder, f"cmp-{int(time.time())}")
            claimed_in = games_folder(folder)
        # Like a series started in the Studio: the variant is played with its new cards in the
        # library slots of the cards they replace, else the two games of a pair share no shuffle.
        # The Owner's own deck file is never rewritten; the aligned copy sits beside the games.
        aligned_dir = games_folder(folder) / "paired_decks" / series_id
        try:
            aligned_dir.mkdir(parents=True)  # exclusive: two runs never share a folder
        except FileExistsError:
            raise ValueError(
                f"series id {series_id} already has recorded decks; choose another"
            ) from None
        variant_payload = _deck_payload(paths[1])
        neutral_ids = paired_series.arms_need_neutral_ids(base.deck_id, variant.deck_id)
        if neutral_ids:
            # The pilot looks its deck plan up by deck id: only one arm would get the guide.
            base_payload = {**_deck_payload(paths[0]), "deck_id": f"{base.deck_id}--base"}
            variant_payload["deck_id"] = f"{variant.deck_id}--variant"
            paths[0] = aligned_dir / f"base-{paths[0].stem}.json"
            played_copies.append(paths[0])
            paths[0].write_text(
                json.dumps(base_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            base = load_rules_deck_snapshot(paths[0])
            print(
                "note: the pilot would play the two decks with different deck guides; both arms "
                f"are played without one, as {base.deck_id} and {variant_payload['deck_id']}",
                file=sys.stderr,
            )
        paths[1] = aligned_dir / f"variant-{paths[1].stem}.json"
        played_copies.append(paths[1])
        variant, alignment = paired_series.align_variant_file(
            base, variant, variant_payload, paths[1]
        )
        deck_ids = [base.deck_id, variant.deck_id, *(deck.deck_id for deck in opponents)]
        if len(set(deck_ids)) != len(deck_ids):  # an opponent may carry one of the new ids
            raise ValueError("base, variant and opponents need distinct deck ids")
        look_design = paired_series.current_look_design(
            args.pairs,
            seats_per_seed=len(tested_seats),
            table_size=table_size,
            purpose="unspecified",
        )
        paths_by_deck_id = dict(zip(deck_ids, paths, strict=True))
        engine = series_engine(folder, used_batch)
        # Plan-bound identity (#2226): the pod rotation and, when the deck files
        # carry them, each arm's revision id and deck hash.
        expected_revision_ids = {
            "base": snapshot_revision_id(base) if getattr(base, "source_path", None) else None,
            "variant": (
                snapshot_revision_id(variant) if getattr(variant, "source_path", None) else None
            ),
        }
        expected_deck_hashes = {
            "base": snapshot_deck_hash(paths[0]),
            "variant": snapshot_deck_hash(paths[1]),
        }
        # Opponent states and provenance are bound on this real engine
        # path too (#2226 S3); absent evidence stays UNKNOWN in the result.
        identity_kwargs: dict[str, object] = {
            "expected_opponent_revision_ids": {
                deck.deck_id: (
                    snapshot_revision_id(deck) if getattr(deck, "source_path", None) else None
                )
                for deck in opponents
            },
            "expected_opponent_deck_hashes": {
                deck.deck_id: snapshot_deck_hash(path)
                for deck, path in zip(opponents, paths[2:], strict=True)
            },
            "expected_engine_commit": canonical_xmage_engine_pin(),
            "expected_bridge_jar_sha256": (
                bridge_jar_sha256(folder, engine.command) if engine is not None else None
            ),
            "expected_bridge_qualification_state": bridge_qualification().get("status"),
            "expected_pilot": f"fp:{header_pilot_fingerprint()}",
            "expected_decision_policy": studio_policy_version(),
        }
        record_audit = bool(getattr(args, "record_pilot_audit", False))
        reuse_base = bool(getattr(args, "reuse_baseline", False))
        play: paired_comparison.PairPlayer
        if engine is not None and (
            used_workers > 1 or engine.games_per_jvm > 1 or record_audit or reuse_base
        ):
            play = paired_comparison.parallel_window_player(
                folder,
                series_id=series_id,
                base_deck=base,
                variant_deck=variant,
                opponents=opponents,
                paths_by_deck_id=paths_by_deck_id,
                seeds=seeds,
                tested_seats=tested_seats,
                budget_pairs=args.pairs,
                look_every_pairs=args.look_every,
                workers=used_workers,
                games_per_jvm=engine.games_per_jvm,
                command=engine.command,
                record_pilot_audit=record_audit,
                reuse_baseline=reuse_base,
                expected_revision_ids=expected_revision_ids,
                expected_deck_hashes=expected_deck_hashes,
                **identity_kwargs,  # type: ignore[arg-type]
            )
        else:
            play = paired_comparison.recorded_game_player(
                folder,
                series_id=series_id,
                base_deck=base,
                variant_deck=variant,
                opponents=opponents,
                paths_by_deck_id=paths_by_deck_id,
            )
        try:
            result = paired_comparison.run_comparison_series(
                base_deck_id=base.deck_id,
                variant_deck_id=variant.deck_id,
                seeds=seeds,
                tested_seats=tested_seats,
                budget_pairs=args.pairs,
                look_every_pairs=args.look_every,
                threshold_pp=args.threshold_pp,
                allow_mixed=args.allow_mixed,
                play=play,
                opponent_ids=[deck.deck_id for deck in opponents],
                expected_revision_ids=expected_revision_ids,
                expected_deck_hashes=expected_deck_hashes,
                series_id=series_id,
                expected_game_keys=(
                    play.expected_game_key
                    if isinstance(play, paired_comparison.WindowPlayer)
                    else None
                ),
                **identity_kwargs,  # type: ignore[arg-type]
                audit_data_folder=folder if record_audit else None,
                look_design=look_design,
                execution={
                    "series_id": series_id,
                    "command": "studio compare-decks",
                    "rotate_seats": args.rotate_seats,
                    "look_every_pairs": args.look_every,
                    "budget_pairs": args.pairs,
                    "slot_alignment": alignment.model_dump(),
                    "neutral_deck_ids": neutral_ids,
                    "workers": used_workers,
                    "games_per_jvm": engine.games_per_jvm if engine is not None else used_batch,
                    "games_dir": str(games_folder(folder)),
                    "record_pilot_audit": record_audit,
                    "reuse_baseline": reuse_base,
                },
            )
            if isinstance(play, paired_comparison.WindowPlayer):
                pool_summary = play.pool_summary()
                if pool_summary is not None:
                    result["execution"] = {**result["execution"], "pool": pool_summary}
                reuse_summary = play.baseline_reuse_summary()
                if reuse_summary is not None:
                    result["baseline_reuse"] = reuse_summary
            # before the pool closes: that waits for games started ahead (#2492)
            if args.out:
                Path(args.out).write_text(
                    json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf-8"
                )
            print(paired_comparison.format_comparison(result), flush=True)
        finally:
            if isinstance(play, paired_comparison.WindowPlayer):
                play.close()  # ends the worker processes of a pooled series
    except ValueError as error:
        _cleanup_played_copies()
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except BatchIdsExhausted as error:
        print(f"refused: {_ids_exhausted_text(error)}", file=sys.stderr)
        return 2
    except BaseException:
        _cleanup_played_copies()
        raise
    finally:
        if claimed_in is not None:
            series_reservation.release(claimed_in, series_id)
    return 0


def _games(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .games import list_games
    from .store import studio_data_dir

    folder = Path(args.data).resolve() if args.data else studio_data_dir()
    result: object
    if args.command == "play":
        from .play import play_recorded_game

        seat_styles = {}
        if args.seat_style:
            for item in args.seat_style:
                parts = item.split(":", 1)
                if len(parts) != 2:
                    _parser().error(f"--seat-style: expected SEAT:STYLE, got {item!r}")
                seat_styles[int(parts[0])] = float(parts[1])

        result = play_recorded_game(
            folder,
            [Path(path) for path in args.deck],
            seed=args.seed,
            game_id=args.game_id,
            style=args.style,
            seat_styles=seat_styles or None,
            max_decisions=args.max_decisions,
            free_mulligans=args.free_mulligans,
            range_of_influence=args.range_of_influence,
        )
    else:
        result = [
            {key: game[key] for key in ("game_id", "frames", "running", "result")}
            for game in list_games(folder)
        ]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _pool_worker(args: argparse.Namespace) -> int:
    from .game_pool import run_worker_process
    from .store import studio_data_dir

    folder = Path(args.data).resolve() if args.data else studio_data_dir()
    return run_worker_process(
        folder, label=args.label, private_card_repository=args.private_card_repository
    )


def _play_batch(args: argparse.Namespace) -> int:
    import signal

    from .play_batch import SeriesGame, play_recorded_games
    from .store import studio_data_dir

    folder = Path(args.data).resolve() if args.data else studio_data_dir()
    games: list[SeriesGame] = []
    for item in args.game:
        seed, _, game_id = item.partition(":")
        if not game_id:
            raise SystemExit(f"--game needs SEED:GAME_ID, got {item!r}")
        games.append(SeriesGame(int(seed), game_id))

    def _stop(_signal: int, _frame: object) -> None:
        # a cancelled series ends this process; leaving the with-blocks shuts the engine down
        raise SystemExit(143)

    signal.signal(signal.SIGTERM, _stop)

    def _report(summary: dict[str, object]) -> None:
        print(json.dumps({"game_id": summary["game_id"], "status": summary["status"]}), flush=True)

    def _report_played(game_id: str) -> None:
        # progress only (the engine has played the game to its end); the result line above
        # follows once the engine process has ended. The key is not ``game_id`` on purpose: a
        # reader of the result lines must never take this line for a closed game.
        print(json.dumps({"event": "played", "played_game_id": game_id}), flush=True)

    summaries = play_recorded_games(
        folder,
        [Path(path) for path in args.deck],
        games,
        style=args.style,
        max_decisions=args.max_decisions,
        private_card_repository=args.private_card_repository,
        on_game=_report,
        on_played=_report_played,
        record_pilot_audit=bool(getattr(args, "record_pilot_audit", False)),
    )
    return 0 if all(item["status"] == "finished" for item in summaries) else 1


def _warm_table(data: str | None) -> None:
    """The card index of the deck page, ahead of the first search."""
    from . import play_decks

    with contextlib.suppress(Exception):  # a warm-up must never stop the server
        play_decks.warm_up(lambda: StudioStore.open(data))


def _serve(
    data: str | None, port: int | None, open_browser: bool, *, play_only: bool = False
) -> int:
    import threading
    import webbrowser

    import uvicorn

    from .instance_lock import InstanceAlreadyRunning, InstanceLock, resolve_data_folder
    from .oneclick import DEFAULT_PORT, PLAY_PORT, play_folder
    from .state_export import start_copy_best_effort
    from .store import studio_data_dir
    from .web import create_app

    if port is None:
        port = PLAY_PORT if play_only else DEFAULT_PORT
    if play_only and data is None:  # never the folder of the Studio: that one holds a collection
        data = str(play_folder(studio_data_dir()))
    lock = InstanceLock(resolve_data_folder(data))
    try:
        lock.acquire()
    except InstanceAlreadyRunning as error:
        print(f"error: {error}", file=sys.stderr)
        return 3
    try:
        store = StudioStore.open(data)
        has_collection = store.connection.execute("SELECT EXISTS (SELECT 1 FROM card)").fetchone()[
            0
        ]
        store.close()
        if play_only and has_collection:
            print(
                "error: this folder holds a collection; the table on its own needs another --data",
                file=sys.stderr,
            )
            return 2
        start_copy_best_effort(data)
        threading.Thread(target=_warm_table, args=(data,), daemon=True).start()
        address = f"http://127.0.0.1:{port}/"
        print(
            f"{'Commander PLAY' if play_only else 'Commander Studio'}: {address}  (stop with Ctrl+C)"
        )
        if open_browser:
            threading.Timer(1.0, webbrowser.open, args=(address,)).start()
        uvicorn.run(
            create_app(data, play_only=play_only), host="127.0.0.1", port=port, log_level="warning"
        )
        return 0
    finally:
        lock.release()


def _run(args: argparse.Namespace, store: StudioStore) -> object:
    """Run one store command and return its printable result."""
    result: object
    if args.command == "commanders":
        result = list_commanders(store)
    elif args.command == "import-scryfall":
        if args.append_missing:
            try:
                result = catalog.import_scryfall_oracle(store, args.path, append_missing=True)
            except (OSError, EOFError, zlib.error, ValueError) as error:
                raise SystemExit(f"import-scryfall: {error}") from None
        else:
            result = catalog.import_scryfall_oracle(
                store, args.path, disambiguation_path=args.disambiguation
            )
    elif args.command == "import-simulation":
        result = importers.import_simulation_report(
            store,
            args.path,
            engine_pin=args.engine_pin,
            pilot_policy=args.pilot_policy,
        )
    elif args.command == "import-lab-deck":
        result = importers.import_lab_deck_snapshot(
            store,
            args.path,
            deck_id=args.deck_id,
            name=args.name,
            branch=args.branch,
        )
    elif args.command == "check":
        issues = validate_revision(store, args.revision_id, owned_only=not args.allow_unowned)
        result = {
            "revision_id": args.revision_id,
            "errors": sum(1 for issue in issues if issue.severity == "error"),
            "by_code": dict(Counter(issue.code for issue in issues)),
            "issues": [issue.message for issue in issues],
        }
    elif args.command == "export":
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            json.dumps(lab_snapshot(store, args.revision_id), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        result = {"written": args.out}
    else:
        from commander_lab.bridge_qualification import bridge_qualification

        result = {
            "bridge_qualification": bridge_qualification(),
            **{
                table: store.count(table)
                for table in ("deck", "deck_revision", "scryfall_card", "simulation_run")
            },
        }  # fmt: skip
    return result


def _experiment(args: argparse.Namespace) -> int:
    """``experiment --plan FILE``: the same plan, plan SHA, seeds and arms as the web route."""
    import time

    from pydantic import ValidationError

    from . import experiments, paired_series
    from .store import studio_data_dir

    folder = Path(args.data).resolve() if args.data else studio_data_dir()
    store = StudioStore.open(folder)
    try:
        if args.rebuild_index:
            try:
                print(json.dumps(experiments.rebuild_index(store, folder), indent=2))
            except experiments.RebuildRefused as error:
                print(f"error: {error}", file=sys.stderr)
                return 2
            return 0
        if not args.plan:
            print("error: --plan FILE or --rebuild-index is required", file=sys.stderr)
            return 2
        try:
            raw = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            plan = experiments.ExperimentPlan.model_validate(raw)
            if args.action == "fingerprints":
                print(
                    json.dumps(
                        {
                            "schema": "studio-experiment-fingerprints-1",
                            "fingerprints": experiments.registered_fingerprints(
                                store, folder, plan
                            ),
                        },
                        indent=2,
                    )
                )
                return 0

            def start(settings: dict[str, object]) -> paired_series.PairedSeriesJob:
                return paired_series.paired_series_manager.start_series(
                    store,
                    folder,
                    **settings,  # type: ignore[arg-type]
                    workers=args.workers,
                    games_per_jvm=args.games_per_jvm,
                )

            started = experiments.start_experiment(
                store,
                folder,
                plan,
                start_series=start,
                confirm_fingerprint_deviation=args.confirm_fingerprint_deviation,
            )
        except (OSError, ValueError, ValidationError, KeyError, RuntimeError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        job = paired_series.paired_series_manager.get_job(str(started["series_id"]))
        try:
            while job is not None and job.status in {"pending", "running"}:
                time.sleep(0.5)
        except KeyboardInterrupt:
            if job is not None:
                job.cancel()
            raise
        print(json.dumps({**started, "status": job.status if job else None}, indent=2))
        return 0
    finally:
        store.close()


def _campaign(args: argparse.Namespace) -> int:
    """The control campaign commands (#1927): the same data folder, plan checks and series
    starts as ``experiment``. Real-engine control runs happen on the Owner's machine."""
    import time

    from pydantic import ValidationError

    from . import control_campaign, paired_series
    from .store import studio_data_dir

    folder = Path(args.data).resolve() if args.data else studio_data_dir()
    store = StudioStore.open(folder)

    def show(payload: object) -> None:
        print(json.dumps(payload, indent=2, default=str))

    def start(settings: dict[str, object]) -> paired_series.PairedSeriesJob:
        return paired_series.paired_series_manager.start_series(
            store,
            folder,
            **settings,  # type: ignore[arg-type]
            workers=getattr(args, "workers", None),
            games_per_jvm=getattr(args, "games_per_jvm", None),
        )

    def wait(series_id: str) -> None:
        job = paired_series.paired_series_manager.get_job(series_id)
        while job is not None and job.status in {"pending", "running"}:
            time.sleep(0.5)

    def run_controls(campaign_id: str) -> None:
        while (
            block := control_campaign.start_next_control(
                store, folder, campaign_id, start_series=start
            )
        ) is not None:
            series = control_campaign.member_series_id(folder, campaign_id, block)
            if series is not None:
                wait(series)

    try:
        try:
            if args.command == "create-campaign":
                raw = json.loads(Path(args.plan).read_text(encoding="utf-8"))
                plan = control_campaign.CampaignPlan.model_validate(raw)
                registered = control_campaign.register_campaign(store, folder, plan)
                show(registered)
                campaign_id = str(registered["campaign_id"])
                if not args.register_only:
                    run_controls(campaign_id)
                    show(control_campaign.campaign_status(store, folder, campaign_id))
            elif args.command == "campaign-start-controls":
                run_controls(args.campaign_id)
                show(control_campaign.campaign_status(store, folder, args.campaign_id))
            elif args.command == "campaign-status":
                show(control_campaign.campaign_status(store, folder, args.campaign_id))
            else:
                started = control_campaign.start_main(
                    store,
                    folder,
                    args.campaign_id,
                    block_ids=args.block,
                    start_series=start,
                    confirm_jar_deviation=args.confirm_jar_deviation,
                )
                for item in started:
                    wait(str(item["series_id"]))
                show(started)
        except (
            OSError,
            ValueError,
            ValidationError,
            KeyError,
            RuntimeError,
        ) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        return 0
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "serve":
        return _serve(args.data, args.port, args.open, play_only=args.play_only)
    if args.command == "doctor":
        from .doctor import format_doctor_report, run_doctor

        doctor_report = run_doctor(args.data, bridge_smoke=bool(args.bridge_smoke))
        if args.json:
            print(json.dumps(doctor_report, indent=2, ensure_ascii=False))
        else:
            print(format_doctor_report(doctor_report))
        return 0 if bool(doctor_report["ok"]) else 1
    if args.command == "handback":
        from .handback import collect, default_output
        from .store import studio_data_dir

        folder = Path(args.data).resolve() if args.data else studio_data_dir()
        target = args.out if args.out is not None else default_output(folder)
        manifest = collect(folder, target, days=None if args.all else args.days)
        print(f"Abgabe-Datei: {target}")
        print(f"{manifest['game_files']} Spieldateien, Zeitraum: {manifest['window']}")
        for problem in manifest["problems"]:  # type: ignore[attr-defined]
            print(f"Hinweis: {problem}")
        print(str(manifest["note"]))
        return 0
    if args.command == "build-appcds":
        try:
            payload = build_appcds_archive(
                args.data,
                jar=args.jar,
                archive=args.archive,
                deck_paths=args.decks,
                decisions=args.decisions,
            )
        except (FileNotFoundError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        except RuntimeError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(str(payload["command"]))
        return 0
    if args.command == "backup":
        from .backup import create_backup
        from .store import studio_data_dir

        folder = Path(args.data).resolve() if args.data else studio_data_dir()
        try:
            manifest = create_backup(folder, args.to)
        except (FileNotFoundError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        except (OSError, RuntimeError, sqlite3.Error) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
        else:
            print(str(manifest["backup_dir"]))
        return 0
    if args.command == "restore":
        from .backup import restore_backup

        try:
            restored = restore_backup(args.source, args.to)
        except (FileNotFoundError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        except (OSError, RuntimeError, sqlite3.Error) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(restored, indent=2, ensure_ascii=False))
        else:
            print(str(restored["restored_to"]))
        return 0
    if args.command == "migrate":
        from .migrate import REAL_MIGRATION_NOTE, dry_run, format_report
        from .store import studio_data_dir

        if not args.dry_run:
            print(REAL_MIGRATION_NOTE)
            return 0
        folder = Path(args.data).resolve() if args.data else studio_data_dir()
        try:
            migration = dry_run(folder)
        except (FileNotFoundError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        except (OSError, sqlite3.Error) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(migration, indent=2, ensure_ascii=False))
        else:
            print(format_report(migration))
        return 0
    if args.command == "export-state":
        from .state_export import run_export_command

        return run_export_command(args)
    if args.command == "import-state":
        from .state_export import run_import_command

        return run_import_command(args)
    if args.command == "card-outcomes":
        return _card_outcomes(args)
    if args.command == "compare-decks":
        return _compare_decks(args)
    if args.command in {"play", "games"}:
        return _games(args)
    if args.command == "play-batch":
        return _play_batch(args)
    if args.command == "pool-worker":
        return _pool_worker(args)
    if args.command == "experiment":
        return _experiment(args)
    if args.command in (
        "create-campaign",
        "campaign-start-controls",
        "campaign-status",
        "campaign-start-main",
    ):
        return _campaign(args)
    if args.command == "simulate":
        import time

        from .simulations import BatchIdsExhausted, SimulationBatchManager
        from .store import studio_data_dir

        folder = Path(args.data).resolve() if args.data else studio_data_dir()
        try:
            checked_series_settings(args.workers, args.games_per_jvm)
        except ValueError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        store = StudioStore.open(folder)
        try:
            mgr = SimulationBatchManager()
            if args.resume:
                batch = mgr.resume_batch(
                    store,
                    folder,
                    batch_id=args.resume,
                    workers=args.workers,
                    games_per_jvm=args.games_per_jvm,
                )
            else:
                if not args.revision:
                    print(
                        "error: the following arguments are required: --revision (or --resume)",
                        file=sys.stderr,
                    )
                    return 2
                try:
                    batch = mgr.start_batch(
                        store,
                        folder,
                        revision_id=args.revision,
                        pod=args.pod,
                        table_size=args.table_size,
                        games_count=args.count,
                        base_seed=args.base_seed,
                        style=args.style,
                        workers=args.workers,
                        games_per_jvm=args.games_per_jvm,
                        record_pilot_audit=bool(getattr(args, "record_pilot_audit", False)),
                    )
                except BatchIdsExhausted as error:
                    print(f"error: {_ids_exhausted_text(error)}", file=sys.stderr)
                    return 2
                except ValueError as error:
                    print(f"error: {error}", file=sys.stderr)
                    return 2
            try:
                while batch.status in {"pending", "running"}:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                batch.cancel()
                try:
                    done = batch.worker_done.wait(60)
                except KeyboardInterrupt:
                    print(
                        "warnung: Warten auf Abschluss des Simulations-Workers abgebrochen.",
                        file=sys.stderr,
                    )
                    raise
                if not done:
                    print(
                        "warnung: Simulations-Worker hat nach 60 s noch nicht fertig geschrieben "
                        "oder seine Kennung freigegeben.",
                        file=sys.stderr,
                    )
                raise
            # the thread still writes the series record and gives its id claim back after the status
            done = batch.worker_done.wait(60)
            print(json.dumps(batch.to_dict(), indent=2, ensure_ascii=False))
            if not done:
                print(
                    "warnung: Simulations-Worker hat nach 60 s noch nicht fertig geschrieben "
                    "oder seine Kennung freigegeben.",
                    file=sys.stderr,
                )
                return 1
            return 0 if batch.status == "completed" else 1
        finally:
            store.close()
    store = StudioStore.open(args.data)
    try:
        result: object
        if args.command == "import-simulation":
            # Runs are bound to one commander; a run that belongs to another one is refused.
            before = store.count("commander_binding")
            try:
                with store.importing_for(args.commander):
                    result = _run(args, store)
            except sqlite3.IntegrityError as error:
                if BOUND_ELSEWHERE not in str(error):
                    raise
                raise SystemExit(
                    f"import-simulation: stopped. The file holds a run that is bound to another "
                    f"commander than {args.commander!r}. Files of the folder imported before it "
                    "stay imported."
                ) from None
            except ValueError as error:
                raise SystemExit(f"{args.command}: {error}") from None
            if isinstance(result, dict):
                added = store.count("commander_binding") - before
                result = {
                    **result,
                    "commander": args.commander,
                    "commander_bindings_added": added,
                }
        else:
            result = _run(args, store)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
