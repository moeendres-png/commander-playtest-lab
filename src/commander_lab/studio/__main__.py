"""Command line of the Studio store: ``python -m commander_lab.studio <command>``."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sqlite3
import sys
import zlib
from collections import Counter
from pathlib import Path

from . import (
    catalog,
    decklist_import,
    importers,
    printings,
    research_import,
    roles,
    rulings,
    signals,
    tam_cardmarket,
    tam_prices,
    universe,
)
from .builder import list_commanders
from .data_report import data_report
from .decks import lab_snapshot, validate_revision
from .images import fetch_images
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
from .marks import import_owner_marks
from .queries import corpus_inclusion, legal_pool
from .store import BOUND_ELSEWHERE, LEGACY_COMMANDER, StudioStore

_SOURCE_DATA_COMMANDS = (
    "import-corpus-register",
    "import-decklists",
    "import-edhrec",
    "import-edhrec-cardrecs",
    "import-edhrec-delta",
    "import-edhrec-manifest",
    "import-hub",
    "import-simulation",
)


# These importers commit file by file; all others write one transaction.
_PER_FILE_COMMANDS = ("import-edhrec-delta", "import-simulation")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="commander_lab.studio", description=__doc__)
    parser.add_argument("--data", help="Studio data folder (default: from the environment)")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in (
        "import-inventory",
        "import-corpus-register",
        "import-edhrec",
        "import-edhrec-cardrecs",
        "import-edhrec-delta",
        "import-hub",
    ):
        commands.add_parser(name).add_argument("path")
    printings_cmd = commands.add_parser(
        "import-printings",
        help="the collection workbook plus the images of its own printings, matched "
        "locally against a Scryfall default-cards bulk file",
    )
    printings_cmd.add_argument("path")
    printings_cmd.add_argument(
        "--bulk",
        required=True,
        help="Scryfall default-cards bulk file (or folder of its parts); the owned "
        "printings are matched locally, nothing is sent anywhere",
    )
    corpus_cards = commands.add_parser(
        "import-corpus-cards",
        help="source-deck card rows from one or several part files (one transaction)",
    )
    corpus_cards.add_argument("paths", nargs="+")
    corpus_cards.add_argument(
        "--allow-deck-move",
        action="store_true",
        help="a deck that an earlier import took from another part file now lives in this file",
    )
    tam_price_cmd = commands.add_parser(
        "import-tam-prices",
        help="TAM purchase approximations (#1637): only the fields prices.eur, prices.eur_foil "
        "and cardmarket_id of a local Scryfall bulk file, into the local store only (never "
        "committed); nothing is requested",
    )
    tam_price_cmd.add_argument("path", help="Scryfall bulk file or folder of its .jsonl parts")
    tam_price_cmd.add_argument(
        "--bulk-date",
        help="date of the bulk file (YYYY-MM-DD) when its file name carries none",
    )
    guide_cmd = commands.add_parser(
        "import-cardmarket-priceguide",
        help="TAM purchase prices (#1637): Cardmarket's published price guide (and singles "
        "product list) into the local store only; downloads both files once (a copy younger "
        "than 24 hours in the data folder is reused) unless --file is given; any HTTP status "
        "other than 200 stops",
    )
    guide_cmd.add_argument("--file", help="a price_guide_1.json downloaded before")
    guide_cmd.add_argument(
        "--products", help="the matching products_singles_1.json (only with --file)"
    )
    guide_cmd.add_argument("--date", help="date of the price guide (YYYY-MM-DD) without createdAt")
    csv_cmd = commands.add_parser(
        "import-tam-cardmarket-csv",
        help="TAM purchase prices (#1637): Cardmarket prices the Owner read, from a local "
        "Name;Preis;Datum file outside the repository, into the local store only",
    )
    csv_cmd.add_argument("deck_id", help="the stored TAM deck")
    csv_cmd.add_argument("path", help="the Name;Preis;Datum file")
    csv_cmd.add_argument("--branch", default="main")
    csv_cmd.add_argument(
        "--filters", default="DE/EX/EN+DE", help="filters the prices were read under"
    )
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
    lab_deck = commands.add_parser("import-lab-deck")
    lab_deck.add_argument("path")
    lab_deck.add_argument("--deck-id")
    lab_deck.add_argument("--name")
    lab_deck.add_argument("--branch", default="main")
    selection = commands.add_parser("import-selection")
    selection.add_argument("path")
    selection.add_argument("--deck-id", required=True)
    selection.add_argument("--name", required=True)
    selection.add_argument("--commander", action="append", required=True)
    pool = commands.add_parser("pool")
    pool.add_argument("--commander", action="append", required=True)
    check = commands.add_parser("check")
    check.add_argument("revision_id")
    check.add_argument("--allow-unowned", action="store_true")
    export = commands.add_parser("export")
    export.add_argument("revision_id")
    export.add_argument("--out", required=True)
    inclusion = commands.add_parser("inclusion")
    inclusion.add_argument("card_name")
    inclusion.add_argument("--group")
    decklists = commands.add_parser(
        "import-decklists",
        help="complete public deck lists (normalized per-deck JSON files of one folder)",
    )
    decklists.add_argument("path")
    decklists.add_argument("--format", choices=("edhrec", "archidekt"), required=True)
    import_signals = commands.add_parser(
        "import-signals",
        help="usage signals for the strength index (EDHREC, Spellbook, tournament lists)",
    )
    import_signals.add_argument("folder")
    import_signals.add_argument(
        "--commander",
        required=True,
        help="commander the tournament and combo lists belong to (EDHREC signals carry "
        "their own); matched case-insensitively against the names the store knows",
    )
    import_signals.add_argument(
        "--append",
        action="store_true",
        help="only add and update rows; the default replaces every signal and commander "
        "the files write. A usable counted universe (decklist_universe:<source>:<bracket>) is "
        "still replaced as a whole, so rows of two snapshots never mix denominators; a "
        "refused universe is never deleted",
    )
    import_all = commands.add_parser(
        "import-all",
        help="one checked import: every importer in order, then the data report and a "
        "completeness table per layer",
    )
    import_all.add_argument("--commander", required=True)
    import_all.add_argument(
        "--inventory",
        help="the collection workbook (xlsx); with --from-repo it is built from the repo CSVs "
        "when not given",
    )
    import_all.add_argument(
        "--from-repo",
        action="store_true",
        help="import everything the repository holds under data/research (collection, "
        "corpus, roles, tagger roles, rulings, EDHREC observations, Playgroup atlas, signals); needs "
        "--scryfall; explicit file arguments replace the repo files of their step",
    )
    import_all.add_argument("--scryfall", help="public card facts file")
    import_all.add_argument("--roles", help="role file")
    import_all.add_argument(
        "--rulings",
        action="append",
        help="rulings file (repeatable; default: the curated files under data/research)",
    )
    import_all.add_argument(
        "--signals",
        action="append",
        help="folder of signal files (repeatable; default: every folder under data/research "
        "that holds signal files)",
    )
    import_all.add_argument("--decklists", help="folder of normalized deck list files")
    import_all.add_argument("--decklist-format", choices=("edhrec", "archidekt"), default="edhrec")
    import_all.add_argument("--marks", help="owner marks file")
    import_all.add_argument(
        "--tagger-roles", help="tagger bulk CSV (oracle_id, category, bulk_label)"
    )
    import_all.add_argument(
        "--force",
        action="store_true",
        help="let the tagger roles replace more than half of their scope's earlier claims; "
        'without it such a file only gives the warning "Warnung: Tagger-Rollen ...", changes '
        "nothing (exit code 0)",
    )
    import_all.add_argument(
        "--expect-pool",
        type=int,
        help="exit non-zero when the commander's legal pool has another size",
    )
    tagger_roles = commands.add_parser(
        "import-tagger-roles",
        help="roles from the tagger bulk CSV (oracle_id, category, bulk_label)",
    )
    tagger_roles.add_argument("path")
    tagger_roles.add_argument(
        "--force",
        action="store_true",
        help="replace even when more than half of the earlier claims of the scope go",
    )
    commands.add_parser(
        "relink-corpus",
        help="link source-deck cards to oracle ids by name and rebuild deck statistics",
    )
    commands.add_parser("profiles", help="list the stored deck-universe profiles")
    save_profile = commands.add_parser(
        "save-profile", help="store a deck-universe profile (which decks count)"
    )
    save_profile.add_argument("name")
    save_profile.add_argument("--platform", action="append", dest="platforms")
    save_profile.add_argument("--cohort", action="append", dest="cohorts")
    save_profile.add_argument("--commander", action="append", dest="commanders")
    save_profile.add_argument("--date-from")
    save_profile.add_argument("--date-to")
    save_profile.add_argument("--min-main-cards", type=int)
    save_profile.add_argument("--min-universe", type=int)
    save_profile.add_argument(
        "--must-contain",
        action="append",
        dest="must_contain",
        help="collection card every deck of the universe must contain (repeatable)",
    )
    delete_profile = commands.add_parser(
        "delete-profile", help="delete a stored deck-universe profile"
    )
    delete_profile.add_argument("name")
    universe_inclusion = commands.add_parser(
        "universe-inclusion", help="per-card deck counts over one deck universe"
    )
    universe_inclusion.add_argument("--profile")
    universe_inclusion.add_argument("--commander", default=LEGACY_COMMANDER)
    universe_inclusion.add_argument("--card", action="append", dest="cards")
    ranking_check_cmd = commands.add_parser(
        "ranking-check",
        help="objective quality figures for the strength-index ranking of one commander",
    )
    ranking_check_cmd.add_argument("--commander", default=LEGACY_COMMANDER)
    ranking_check_cmd.add_argument("--profile", help="saved strength settings profile name")
    ranking_check_cmd.add_argument(
        "--preset", help="built-in preset name (Ausgewogen, Commander-nah, Turniernah)"
    )
    ranking_check_cmd.add_argument("--json", action="store_true", help="print only the JSON report")
    commander_help = (
        "commander this source data belongs to (default: the commander of the standard "
        "data packages); figures of two commanders are never counted together"
    )
    bind = commands.add_parser(
        "bind-commander", help="bind all source data without a commander to this commander"
    )
    bind.add_argument("--commander", required=True)
    commands.add_parser("commanders", help="commanders with saved decks or source data")
    inclusion.add_argument("--commander", default=LEGACY_COMMANDER, help=commander_help)
    cohort = commands.add_parser("import-cohort")
    cohort.add_argument("path")
    cohort.add_argument("--name", required=True)
    images = commands.add_parser("fetch-images")
    images.add_argument("--commander", action="append", required=True)
    marks = commands.add_parser("import-marks")
    marks.add_argument("path")
    pg_atlas = commands.add_parser(
        "import-playgroup-atlas",
        help="import Playgroup.gg Card Atlas records (HTML, JSON, JSONL, or TSV/CSV)",
    )
    pg_atlas.add_argument("path", help="path to HTML, JSON, JSONL, or TSV/CSV Playgroup file")
    pg_atlas.add_argument("--source-title", help="optional custom source title")
    pg_atlas.add_argument("--snapshot-date", help="optional snapshot date (YYYY-MM-DD)")
    edhrec_manifest = commands.add_parser("import-edhrec-manifest")
    edhrec_manifest.add_argument("path")
    edhrec_manifest.add_argument("--raw-folder")
    fetch_roles = commands.add_parser("fetch-roles")
    fetch_roles.add_argument("--identity", required=True, help="color identity, for example WUG")
    fetch_roles.add_argument("--out", required=True, help="role file to write, then imported")
    replace_help = "let a full snapshot remove claims that the new snapshot no longer lists"
    fetch_roles.add_argument("--replace-scope", action="store_true", help=replace_help)
    import_roles = commands.add_parser("import-roles")
    import_roles.add_argument("path")
    import_roles.add_argument("--replace-scope", action="store_true", help=replace_help)
    import_rulings = commands.add_parser(
        "import-rulings",
        help="official card rulings (Scryfall rulings JSONL, one ruling per line); the "
        "rulings of each named file replace the ones stored from a file of that name",
    )
    import_rulings.add_argument("paths", nargs="+")
    owner_marks = commands.add_parser(
        "import-owner-marks",
        help="merge favorites, exclusions and notes from a marks file (never a rating)",
    )
    owner_marks.add_argument("path")
    owner_marks.add_argument(
        "--rows",
        action="store_true",
        help="also print one line per entry: IMPORTED, NOT_FOUND, CONFLICT or IGNORED",
    )
    labels = commands.add_parser(
        "check-role-labels", help="compare the role query slugs with a list of tagger labels"
    )
    labels.add_argument("path", help="JSON list or one label per line")
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--open", action="store_true", help="open the browser")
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
        "--to", help="file or folder (outside the repository); default: <data>/state-exports/"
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
    commands.add_parser(
        "data-report", help="counts-only report on what the store has, lacks and does not know"
    )
    sources_cmd = commands.add_parser(
        "sources", help="print or write the evidence sources inventory and gap matrix (P0)"
    )
    sources_cmd.add_argument("--out", help="optional output path to write source_inventory.json")
    sources_cmd.add_argument(
        "--verified-only",
        action="store_true",
        help="filter the evidence sources output to only VERIFIED sources",
    )
    sources_cmd.add_argument(
        "--gap-report",
        action="store_true",
        help="calculate and export the pool gap matrix",
    )
    sources_cmd.add_argument(
        "--gap-out",
        help="optional output path for gap matrix JSON (default: data/research/chulane_legal_pool_gap_matrix.json)",
    )
    sources_cmd.add_argument(
        "--example-report",
        action="store_true",
        help="generate and print a concrete sample report with representative cards for each coverage grade (P0)",
    )
    for name in _SOURCE_DATA_COMMANDS:
        commands.choices[name].add_argument(
            "--commander", default=LEGACY_COMMANDER, help=commander_help
        )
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
        POLICY_VERSION,
        header_pilot_fingerprint,
        snapshot_deck_hash,
        snapshot_revision_id,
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
            "expected_decision_policy": POLICY_VERSION,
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


def _warm_caches(data: str | None) -> None:
    """Fill the caches of the commander-level figures for the commanders that have source data,
    in the background, so the first page load of the Owner does not pay for the corpus counts.
    Runs only under ``serve`` (never in tests), each step on its own so one failure keeps the
    others, and every error is swallowed: a warm-up must never stop the server. A request that
    needs a figure still being computed here waits for it (``cache.cached``), it does not
    compute it a second time."""
    from . import builder, land_advisor, strength_view, universe
    from .web import StrengthBody, layer_overview_cached, strength_answer

    try:
        store = StudioStore.open(data)
    except Exception:  # a warm-up must never stop the server
        return
    try:
        if store.path is None:  # an in-memory store has nothing a request could share
            return
        for item in builder.list_commanders(store):
            if not (item.get("has_data") and item.get("in_collection")):
                continue
            name = str(item["name"])

            def pool(name: str = name) -> None:
                builder.pool_cards(store, [name])
                settings = strength_view.resolve_settings(
                    store, preset=None, profile=None, settings=None
                )
                strength_view.compute(store, name, settings)
                universe.options(store, commander_names=[name])

            def strength(name: str = name) -> None:
                # the route's own entry (default settings), so the page's request finds it
                strength_answer(store, StrengthBody(commander=name))

            steps = (
                ("pool", pool),
                ("strength", strength),
                ("layers", lambda name=name: layer_overview_cached(store, name)),
                ("cohort_shapes", lambda name=name: builder.cohort_shapes(store, [name])),
                ("land_groups", lambda name=name: land_advisor.source_deck_groups(store, [name])),
                ("combo_partners", lambda name=name: builder._cached_combo_partners([name])),
            )
            for label, step in steps:
                try:
                    step()
                except Exception as error:  # best effort: one line, no traceback
                    print(f"warm-up {label}: {type(error).__name__}", file=sys.stderr)
    except Exception:  # best effort only
        pass
    finally:
        store.close()


def _serve(data: str | None, port: int, open_browser: bool) -> int:
    import threading
    import webbrowser

    import uvicorn

    from .instance_lock import InstanceAlreadyRunning, InstanceLock, resolve_data_folder
    from .state_export import start_copy_best_effort
    from .web import create_app

    lock = InstanceLock(resolve_data_folder(data))
    try:
        lock.acquire()
    except InstanceAlreadyRunning as error:
        print(f"error: {error}", file=sys.stderr)
        return 3
    try:
        StudioStore.open(data).close()
        start_copy_best_effort(data)
        threading.Thread(target=_warm_caches, args=(data,), daemon=True).start()
        address = f"http://127.0.0.1:{port}/"
        print(f"Commander Studio: {address}  (stop with Ctrl+C)")
        if open_browser:
            threading.Timer(1.0, webbrowser.open, args=(address,)).start()
        uvicorn.run(create_app(data), host="127.0.0.1", port=port, log_level="warning")
        return 0
    finally:
        lock.release()


def _read_labels(path: str) -> list[str]:
    text = Path(path).read_text(encoding="utf-8")
    if text.lstrip().startswith("["):
        loaded = json.loads(text)
        if not isinstance(loaded, list) or not all(isinstance(item, str) for item in loaded):
            raise SystemExit(f"{path}: expected a JSON list of strings")
        return [str(item) for item in loaded]
    return text.splitlines()


def _run(args: argparse.Namespace, store: StudioStore) -> object:
    """Run one store command and return its printable result."""
    result: object
    if args.command == "bind-commander":
        added = store.bind_unbound(args.commander, basis="OWNER_DECLARED")
        result = {"commander": args.commander, "commander_bindings_added": added}
    elif args.command == "commanders":
        result = list_commanders(store)
    elif args.command == "import-inventory":
        result = importers.import_inventory_workbook(store, args.path)
    elif args.command == "import-printings":
        imported = importers.import_inventory_workbook(store, args.path)
        result = {**imported, **printings.resolve_printing_images(store, bulk_path=args.bulk)}
    elif args.command == "import-corpus-register":
        result = importers.import_corpus_register(store, args.path)
    elif args.command == "import-corpus-cards":
        result = importers.import_corpus_card_parts(
            store, args.paths, allow_deck_move=args.allow_deck_move
        )
    elif args.command == "import-edhrec":
        result = importers.import_edhrec_table(store, args.path)
    elif args.command == "import-edhrec-manifest":
        result = importers.import_edhrec_capture_manifest(
            store, args.path, raw_folder=args.raw_folder
        )
    elif args.command == "import-marks":
        result = importers.import_card_marks(store, args.path)
    elif args.command == "import-playgroup-atlas":
        result = importers.import_playgroup_atlas(
            store, args.path, source_title=args.source_title, snapshot_date=args.snapshot_date
        )
    elif args.command == "import-edhrec-cardrecs":
        result = importers.import_edhrec_cardrecs_csv(store, args.path)
    elif args.command == "import-edhrec-delta":
        result = importers.import_edhrec_delta_jsonl(store, args.path)
    elif args.command == "import-hub":
        result = importers.import_hub_corpus(store, args.path)
    elif args.command == "import-signals":
        try:
            result = signals.import_signals(
                store, args.folder, commander=args.commander, replace=not args.append
            )
        except ValueError as error:
            raise SystemExit(f"import-signals: {error}") from None
    elif args.command == "import-tam-prices":
        try:
            result = tam_prices.import_scryfall_prices(store, args.path, bulk_date=args.bulk_date)
        except (OSError, EOFError, zlib.error, ValueError) as error:
            raise SystemExit(f"import-tam-prices: {error}") from None
    elif args.command == "import-cardmarket-priceguide":
        if args.products and not args.file:
            raise SystemExit(
                "import-cardmarket-priceguide: --products gilt nur zusammen mit --file "
                "(ohne --file lädt der Befehl Preisführer und Produktliste selbst)"
            )
        try:
            if args.file:
                guide, products = args.file, args.products
            else:
                if store.path is None:
                    raise SystemExit("import-cardmarket-priceguide: no data folder")
                folder = store.path.parent / "cardmarket"
                fetched = tam_cardmarket.download(folder)
                guide = str(folder / tam_cardmarket.PRICE_GUIDE_FILE)
                products = str(folder / tam_cardmarket.PRODUCT_LIST_FILE)
            result = tam_prices.import_cardmarket_priceguide(
                store, guide, products_path=products, guide_date=args.date
            )
            if not args.file:
                result["files"] = fetched
        except (tam_cardmarket.DownloadFailed, OSError, EOFError, zlib.error, ValueError) as error:
            raise SystemExit(f"import-cardmarket-priceguide: {error}") from None
    elif args.command == "import-tam-cardmarket-csv":
        try:
            result = tam_prices.import_cardmarket_csv(
                store, args.deck_id, args.path, branch=args.branch, filters=args.filters
            )
        except (OSError, KeyError, ValueError) as error:
            raise SystemExit(f"import-tam-cardmarket-csv: {error}") from None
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
    elif args.command == "import-cohort":
        result = catalog.import_cohort(store, args.path, cohort=args.name)
    elif args.command == "fetch-images":
        result = fetch_images(store)
    elif args.command == "fetch-roles":
        result = roles.import_roles(
            store,
            roles.fetch_role_file(args.identity, args.out),
            allow_scope_replace=args.replace_scope,
        )
    elif args.command == "import-roles":
        result = roles.import_roles(store, args.path, allow_scope_replace=args.replace_scope)
    elif args.command == "import-rulings":
        try:
            result = rulings.import_rulings(store, args.paths)
        except (ValueError, OSError) as error:
            raise SystemExit(f"import-rulings: {error}") from None
    elif args.command == "import-owner-marks":
        result = import_owner_marks(store, args.path, detail=args.rows)
    elif args.command == "import-selection":
        result = importers.import_studio_selection(
            store, args.path, deck_id=args.deck_id, name=args.name,
            commander_names=args.commander,
        )  # fmt: skip
    elif args.command == "pool":
        pool = legal_pool(store, args.commander)
        result = {
            "legal": len(pool),
            "available": sum(1 for row in pool if row["available"] > 0),
        }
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
    elif args.command == "data-report":
        result = data_report(store)
    elif args.command == "inclusion":
        result = corpus_inclusion(store, args.card_name, [args.commander], play_group=args.group)
    elif args.command == "import-decklists":
        result = decklist_import.import_decklists(
            store, args.path, format=args.format, commander=args.commander
        )
    elif args.command == "import-tagger-roles":
        result = research_import.import_tagger_roles(store, args.path, force=args.force)
    elif args.command == "relink-corpus":
        result = catalog.relink_corpus(store)
    elif args.command == "profiles":
        result = {"profiles": universe.list_profiles(store)}
    elif args.command == "save-profile":
        spec = {
            "platforms": args.platforms or [],
            "cohorts": args.cohorts or [],
            "commanders": args.commanders or [],
            "date_from": args.date_from,
            "date_to": args.date_to,
            "min_main_cards": args.min_main_cards,
            "min_universe": args.min_universe,
            "must_contain": args.must_contain or [],
        }
        result = universe.save_profile(store, args.name, spec)
    elif args.command == "delete-profile":
        try:
            universe.delete_profile(store, args.name)
        except KeyError:
            raise SystemExit(f"delete-profile: unknown universe profile: {args.name}") from None
        result = {"deleted": args.name}
    elif args.command == "universe-inclusion":
        result = universe.inclusion(
            store,
            profile=args.profile,
            card_names=args.cards,
            commander_names=[args.commander],
        )
    else:
        from commander_lab.bridge_qualification import bridge_qualification

        result = {
            "bridge_qualification": bridge_qualification(),
            **{
                table: store.count(table)
                for table in ("source", "card", "inventory", "deck", "deck_revision",
                              "corpus_deck", "corpus_deck_card", "observation",
                              "scryfall_card", "corpus_cohort", "neutral_board_row",
                              "simulation_run", "universe_profile")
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
        return _serve(args.data, args.port, args.open)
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
    if args.command == "import-all":
        from .import_all import run_command

        return run_command(args)
    if args.command == "ranking-check":
        from .ranking_check import run_command as run_ranking_check_command

        return run_ranking_check_command(args)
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
    if args.command == "check-role-labels":
        print(json.dumps(roles.check_role_labels(_read_labels(args.path)), indent=2))
        return 0
    if args.command == "sources":
        from .sources import (
            SourceStatus,
            calculate_pool_gap_matrix,
            generate_gap_example_report,
            source_inventory_payload,
            write_gap_matrix_json,
            write_source_inventory_json,
        )

        data_folder = args.data
        if not data_folder and not os.environ.get("COMMANDER_LAB_STUDIO_DATA"):
            default_user_dir = Path.home() / ".local/share/commander-studio"
            if default_user_dir.is_dir():
                data_folder = str(default_user_dir)

        if getattr(args, "gap_report", False):
            store = StudioStore.open(data_folder)
            try:
                matrix = calculate_pool_gap_matrix(store)
                default_gap_path = Path("data/research/chulane_legal_pool_gap_matrix.json")
                target_path = (
                    Path(args.gap_out) if getattr(args, "gap_out", None) else default_gap_path
                )
                written = write_gap_matrix_json(store, target_path, payload=matrix)
            finally:
                store.close()
            summary = {
                "written": str(written),
                "total_cards": matrix["total_cards"],
                "corpus_denominator": matrix["corpus_denominator"],
                "summary_counts": matrix["summary_counts"],
            }
            print(json.dumps(summary, indent=2))
            return 0

        if getattr(args, "example_report", False):
            store = StudioStore.open(data_folder)
            try:
                matrix = calculate_pool_gap_matrix(store)
            finally:
                store.close()
            report = generate_gap_example_report(matrix)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0

        status_filter: SourceStatus | None = (
            "VERIFIED" if getattr(args, "verified_only", False) else None
        )

        if getattr(args, "out", None):
            written = write_source_inventory_json(args.out, status=status_filter)
            print(json.dumps({"written": str(written)}, indent=2))
        else:
            print(
                json.dumps(
                    source_inventory_payload(status=status_filter),
                    indent=2,
                    ensure_ascii=False,
                )
            )
        return 0
    store = StudioStore.open(args.data)
    try:
        result: object
        if args.command in _SOURCE_DATA_COMMANDS:
            # Source data is always bound to one commander: every row this import writes
            # is bound to it, and a key that belongs to another commander is refused.
            if args.command == "import-hub" and store.other_commanders(args.commander):
                # The hub import replaces the whole deck corpus and all neutral rows.
                raise SystemExit(
                    "import-hub: refused. The hub import replaces all source decks and "
                    "neutral rows, and this store holds source data of another commander "
                    f"than {args.commander!r}."
                )
            before = store.count("commander_binding")
            try:
                with store.importing_for(args.commander):
                    result = _run(args, store)
            except sqlite3.IntegrityError as error:
                if BOUND_ELSEWHERE not in str(error):
                    raise
                kept = (
                    f"Nothing of that file was written; files of the folder imported before "
                    f"it stay imported for {args.commander!r}."
                    if args.command in _PER_FILE_COMMANDS
                    else "Nothing was imported."
                )
                raise SystemExit(
                    f"{args.command}: stopped. The import writes a deck, cohort, run or "
                    f"neutral source that is bound to another commander than "
                    f"{args.commander!r}. {kept}"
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
            if args.command == "import-corpus-cards" and isinstance(result, dict):
                # Card rows can show that a deck belongs to another commander than the
                # one its register import declared; such a deck is counted for nobody.
                released = store.release_contradicted_bindings()
                result = {**result, "commander_bindings_released": released}
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
