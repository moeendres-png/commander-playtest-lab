"""Native eight-seat paired smoke with a public Tam list, over the Studio's own route (#2226).

A disposable Studio store gets one public Tam list as A0 and a variant with a two-card setup swap.
``POST /api/simulations/paired`` then plays two seeds in Estimate mode, without rotation, against
seven fixed precons in a fixed order: one worker, one game per JVM, four games. The script reads
every stored game log back and stops with exit code 1 unless all of this holds: every planned game
finished, every pair complete, none censored or failed, eight seats, the planned seed, tested seat
and revision, the same seven opponents in the Studio's order for that seat. Two runs of it must
report the same transcripts.

    COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD="java -Xmx3g -jar BRIDGE.jar full-game" \\
        python scripts/analysis/native_8seat_paired_smoke_2226.py --out run1.json

SIMULATED_RESULT of a technical smoke: two seeds say nothing about which list is stronger, and the
public list is not the Owner's saved deck.

``--rotation-block`` plays the first step of the run plan instead: one seed with the tested deck in
each of the eight seats, sixteen games.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import resource
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from commander_lab.agents.card_knowledge import card_facts
from commander_lab.studio import builder, launch
from commander_lab.studio.decks import RevisionCard, create_revision
from commander_lab.studio.paired_comparison import expected_opponents
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.web import create_app

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/research/tam_evidence_20261211/tam_archidekt_decks_2.json"
SOURCE_DECK_ID = 26489515
COMMANDER = "Tam, the Possibility"
#: The engine knows a double-faced card by its front face. The Studio takes that name from the
#: Scryfall import, which this disposable store does not have.
FRONT_FACE = {"Rowan, Scholar of Sparks // Will, Scholar of Frost": "Rowan, Scholar of Sparks"}
SWAP = {"Radstorm": "Arcane Signet", "Savor the Moment": "Farseek"}
SEATS, PAIRS, BASE_SEED = 8, 2, 2226
ACTIVE = frozenset({"pending", "running"})
END_KEYS = (
    "status",
    "winner_seats",
    "decision_count",
    "semantic_transcript_sha256",
    "bridge_qualification_state",
)
RESULT_KEYS = (
    "status",
    "pairs_completed",
    "pairs_censored",
    "failure_classes",
    "base_rate",
    "variant_rate",
    "tied_pairs",
    "warnings",
)


def _lists() -> tuple[dict[str, int], dict[str, int]]:
    decks = json.loads(SOURCE.read_text(encoding="utf-8"))["decks"]
    deck = next(item for item in decks if item["id"] == SOURCE_DECK_ID)
    base = {
        FRONT_FACE.get(card["name"], card["name"]): int(card["quantity"]) for card in deck["cards"]
    }
    variant = {SWAP.get(name, name): count for name, count in base.items()}
    if sum(base.values()) != 100 or sum(variant.values()) != 100 or len(variant) != len(base):
        raise SystemExit("the two lists are not 100 cards with exactly the planned swap")
    return base, variant


def _save(store: StudioStore, name: str, cards: dict[str, int]) -> str:
    source_id = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title=SOURCE.name,
        sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    )
    with store.connection as db:
        for card in cards:
            if card_facts(card) is None:
                raise SystemExit(f"the pilots do not know {card}")
            db.execute(
                "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) "
                "VALUES (?, ?, '', ?)",
                (card, card, source_id),
            )
    rows = [
        RevisionCard(card, count, "commander" if card == COMMANDER else "main")
        for card, count in cards.items()
    ]
    return create_revision(store, deck_id=name, name=name, cards=rows, expected_parent=None)


def readiness() -> dict[str, dict[str, int]]:
    """Per reported bracket: public Tam lists, valid 100-card ones, and those a series accepts."""
    if not builder.sim_readiness_available():
        raise SystemExit("the card facts cannot be read: readiness is UNKNOWN")
    rows: dict[str, dict[str, int]] = {}
    missing: dict[str, int] = {}
    seen: set[int] = set()
    for path in sorted(SOURCE.parent.glob("tam_archidekt_decks_*.json")):
        for deck in json.loads(path.read_text(encoding="utf-8"))["decks"]:
            if deck["id"] in seen:
                continue
            seen.add(deck["id"])
            label = str(deck["bracket_reported"] or "not stated")
            row = rows.setdefault(label, {"lists": 0, "valid": 0, "ready": 0})
            row["lists"] += 1
            if not (deck["valid_100"] and deck["valid"]):
                continue
            row["valid"] += 1
            names = {card["name"] for card in deck["cards"]}
            not_ready = [name for name in names if builder.sim_readiness_status(name) != "OK"]
            row["ready"] += not not_ready
            for name in not_ready:
                missing[name] = missing.get(name, 0) + 1
    return {**dict(sorted(rows.items())), "cards_missing_in_valid_lists": missing}


def _wait(client: TestClient, series_id: str, deadline: float, games: int) -> dict[str, Any]:
    """The series once it stopped or has played ``games`` games."""
    while True:
        series = client.get(f"/api/simulations/paired/{series_id}").json()
        if series["status"] not in ACTIVE or series["games_played"] >= games:
            return series
        if time.monotonic() > deadline:
            client.post(f"/api/simulations/paired/{series_id}/cancel")
            raise SystemExit("time limit reached; the series was cancelled")
        time.sleep(2)


def _run(
    folder: Path, limit_s: float, *, interrupt: bool, rotate: bool
) -> tuple[dict[str, Any], dict[str, Any]]:
    app = create_app(folder)
    store = StudioStore.open(folder)
    try:
        base, variant = _lists()
        revisions = {
            "A": _save(store, "tam-public-a0", base),
            "B": _save(store, "tam-public-setup", variant),
        }
    finally:
        store.close()
    pairs = SEATS if rotate else PAIRS
    plan = {
        "run_mode": "estimate",
        "base_revision_id": revisions["A"],
        "variant_revision_id": revisions["B"],
        "opponent_ids": list(launch.pod_opponent_ids("precon", SEATS - 1)),
        "table_size": SEATS,
        "budget_pairs": pairs,
        "look_every_pairs": pairs,
        "base_seed": BASE_SEED,
        "rotate_seats": rotate,
        "workers": 1,
        "games_per_jvm": 1,
    }
    every_game = 2 * pairs + 1
    with TestClient(app, headers={"X-Studio": "1"}) as client:
        started = client.post("/api/simulations/paired", json=plan)
        if started.status_code != 200:
            raise SystemExit(f"refused: {started.status_code} {started.text}")
        series_id = started.json()["series_id"]
        deadline = time.monotonic() + limit_s
        if interrupt:
            _wait(client, series_id, deadline, 1)
            stopped = client.post(f"/api/simulations/paired/{series_id}/cancel")
            series = _wait(client, series_id, deadline, every_game)
            print(
                json.dumps(
                    {
                        "cancel": stopped.status_code,
                        "status": series["status"],
                        "games_played": series["games_played"],
                    }
                )
            )
            resumed = client.post(f"/api/simulations/paired/{series_id}/resume")
            if resumed.status_code != 200:
                raise SystemExit(f"resume refused: {resumed.status_code} {resumed.text}")
        return plan, _wait(client, series_id, deadline, every_game)


def _games(folder: Path, series_id: str) -> list[dict[str, Any]]:
    """What the stored logs say about themselves (header and closing entry)."""
    rows = []
    for path in sorted((folder / "games").glob(f"{series_id}-*.jsonl.gz")):
        lines = gzip.decompress(path.read_bytes()).decode("utf-8").splitlines()
        head, end = json.loads(lines[0]), json.loads(lines[-1])
        rows.append(
            {
                "game_id": head["game_id"].removeprefix(f"{series_id}-"),
                "seed": head["seed"],
                "engine_commit": head["engine_commit"],
                "bridge_jar_sha256": head["bridge_jar_sha256"],
                "pilot_fingerprint": head["pilot_fingerprint"],
                "decks": [
                    [seat["deck_id"], seat["deck_hash"], seat.get("studio_revision_id")]
                    for seat in head["seats"]
                ],
                "end": {key: end.get(key) for key in END_KEYS},
            }
        )
    return rows


def problems(
    plan: dict[str, Any], series: dict[str, Any], games: list[dict[str, Any]]
) -> list[str]:
    """Every acceptance condition that does not hold; empty means the smoke passed."""
    found = []
    pairs, rotate = plan["budget_pairs"], plan["rotate_seats"]
    result = series.get("result") or {}
    if series["status"] != "completed" or series.get("error"):
        found.append(f"series status {series['status']}, error {series.get('error')}")
    if result.get("pairs_completed") != pairs or result.get("pairs_censored") != 0:
        found.append(
            f"pairs complete {result.get('pairs_completed')}/{pairs}, "
            f"censored {result.get('pairs_censored')}"
        )
    if (series.get("identity_acceptance") or {}).get("pairs_accepted") != pairs:
        found.append("the Studio's own identity check did not accept every pair")
    units = (
        [(BASE_SEED, seat) for seat in range(SEATS)]
        if rotate
        else [(BASE_SEED + n, 0) for n in range(pairs)]
    )
    revisions = (plan["base_revision_id"], plan["variant_revision_id"])
    planned = sorted((*unit, revision) for unit in units for revision in revisions)
    seen = sorted(
        (game["seed"], seat, deck[2])
        for game in games
        for seat, deck in enumerate(game["decks"])
        if deck[2] in revisions
    )
    if len(games) != 2 * pairs or seen != planned:
        found.append(f"stored games do not match the plan: {seen}")
    opponents: set[tuple[str, str]] = set()
    for game in games:
        table = [deck for deck in game["decks"] if deck[2] not in revisions]
        opponents |= {(deck[0], deck[1]) for deck in table}
        tested = next((n for n, deck in enumerate(game["decks"]) if deck[2] in revisions), 0)
        order = expected_opponents(plan["opponent_ids"], tested)
        if len(game["decks"]) != SEATS or [deck[0] for deck in table] != order:
            found.append(f"{game['game_id']}: wrong table {[deck[0] for deck in table]}")
        if game["end"].get("status") != "finished":
            found.append(f"{game['game_id']}: {game['end'].get('status')}")
        if not game["end"].get("semantic_transcript_sha256") or not game["end"].get("winner_seats"):
            found.append(f"{game['game_id']}: no transcript hash or no winner")
    for key in ("engine_commit", "bridge_jar_sha256", "pilot_fingerprint"):
        values = {game[key] for game in games}
        if len(values) != 1 or None in values:
            found.append(f"{key} is missing or differs between games")
    if len(opponents) != SEATS - 1:
        found.append("the opponents' deck hashes differ between games")
    return found


def series_summary(series: dict[str, Any]) -> dict[str, Any]:
    """The part of the Studio's series record that ``problems`` and the report read."""
    result = series.get("result") or {}
    accepted = (series.get("identity_acceptance") or {}).get("pairs_accepted")
    return {
        "status": series["status"],
        "error": series.get("error"),
        "identity_acceptance": {"pairs_accepted": accepted},
        "result": {key: result.get(key) for key in RESULT_KEYS},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit-seconds", type=float, default=3600.0)
    parser.add_argument("--keep", type=Path, help="keep the disposable store in this new folder")
    parser.add_argument(
        "--interrupt", action="store_true", help="cancel after the first game, then resume"
    )
    parser.add_argument(
        "--rotation-block", action="store_true", help="one seed, every seat: sixteen games"
    )
    parser.add_argument(
        "--readiness", action="store_true", help="play nothing; count the lists a series accepts"
    )
    args = parser.parse_args()
    if args.readiness:
        args.out.write_text(json.dumps(readiness(), indent=1) + "\n", encoding="utf-8")
        return 0
    folder = args.keep or Path(tempfile.mkdtemp(prefix="tam-smoke-"))
    folder.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    plan, series = _run(
        folder, args.limit_seconds, interrupt=args.interrupt, rotate=args.rotation_block
    )
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    games = _games(folder, series["series_id"])
    failed = problems(plan, series, games)
    report = {
        "data_class": "SIMULATED_RESULT",
        "passed": not failed,
        "problems": failed,
        "plan": plan,
        "wall_seconds": round(time.monotonic() - began, 1),
        "largest_child_rss_mib": round(usage.ru_maxrss / 1024),
        "series": series_summary(series),
        "games": games,
    }
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("passed", "problems", "wall_seconds")}))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
