#!/usr/bin/env python3
"""Rate cards for the tier list: make reading packets, take the readings in, check the data.

    card_ratings.py open    --deck tam --cards oracle-cards.json.gz
    card_ratings.py packets --deck tam --cards oracle-cards.json.gz --names new.txt --out /tmp/p
    card_ratings.py collect --out /tmp/p --name 20270115-neue-karten
    card_ratings.py check

``--cards`` is the public Scryfall bulk file "oracle-cards". ``packets`` hides cards of the reference
reading among the new ones; ``collect`` brings every reading job to the level of that reference and
refuses the answers when cards held back from the alignment miss the limits. The whole procedure:
``data/ratings/README.md``.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Final, NotRequired, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from commander_lab.studio import ratings

IDENTITY: Final = {"chulane": frozenset("WUG"), "tam": frozenset("WUBRG")}
PACKET_SIZE: Final = 100
JOB_PACKETS: Final = 6
# commanders read by task: own guide with anchor cards, five marks per card, smaller jobs (#2608)
BY_TASK: Final = frozenset({"tam"})
TASK_JOB_PACKETS: Final = 4
CONTROLS: Final = 30
# collect(): fewest reference cards per job, and the limits on cards held back from the alignment
# (set in #2532 before anything was measured, there per commander)
MIN_REFERENCE: Final = 15
MAX_OFFSET: Final = 2
MAX_DISTANCE: Final = 10
MAX_FAR_SHARE: Final = 0.15
MIN_RANK_CORRELATION: Final = 0.70
# one job alone holds few reference cards, so its limits are wider; they only catch a reader who
# did not judge the cards
MIN_JOB_RANK_CORRELATION: Final = 0.50
MAX_JOB_FAR_SHARE: Final = 0.25
FOLDS: Final = 5
# known cards every reader sees before the packets, per tier
EXAMPLES: Final = {"S": 3, "A": 6, "B": 8, "C": 9, "D": 9, "F": 7}


class Face(TypedDict, total=False):
    """The printed fields of one Scryfall card face that a reader sees."""

    name: str
    mana_cost: str
    type_line: str
    oracle_text: str
    power: str
    toughness: str
    loyalty: str
    defense: str


class Card(Face, total=False):
    oracle_id: str
    layout: str
    set_type: str
    color_identity: list[str]
    legalities: dict[str, str]
    card_faces: list[Face]


class Item(TypedDict):
    """One line of a reading job: text-identical cards, or one hidden control card."""

    cards: list[str]
    control: NotRequired[bool]


class Answer(TypedDict):
    h: int
    d4: int
    d8: int
    role: str
    confidence: str
    reason: str
    second_role: NotRequired[str]
    parts: NotRequired[list[float]]


class Row(Answer):
    oracle_id: str
    name: str


def read_cards(path: Path) -> dict[str, Card]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        text = handle.read()
    rows = (
        json.loads(text)
        if text.lstrip().startswith("[")
        else [json.loads(line) for line in text.splitlines() if line.strip()]
    )
    return {row["oracle_id"]: row for row in rows if "oracle_id" in row}


def in_pool(deck: str, card: Card) -> bool:
    """Legal in Commander, inside the colour identity, a real deck card, not the commander."""
    line = card["type_line"]
    odd = (
        card.get("set_type") in ("memorabilia", "token")
        or "Sticker" in line
        or "Attraction" in line
        or line in ("Card", "")
        or (card["layout"] == "meld" and not card.get("mana_cost") and "Land" not in line)
    )
    return (
        not odd
        and card["legalities"]["commander"] == "legal"
        and set(card["color_identity"]) <= IDENTITY[deck]
        and card["name"] != ratings.DECKS[deck]
    )


def text_key(card: Card) -> str:
    """Cards with the same cost, types and rules text are read once and share the value."""
    parts = []
    faces: Sequence[Face] = card.get("card_faces") or [card]
    for face in faces:
        text = face.get("oracle_text") or ""
        for name in sorted({face["name"], face["name"].split(",")[0]}, key=len, reverse=True):
            text = text.replace(name, "~")
        text = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", "", text)).strip()
        line = face.get("type_line", card["type_line"])
        if "Land" not in line and "Planeswalker" not in line:
            line = line.split(" — ")[0]
        parts.append(
            [
                face.get("mana_cost", ""),
                line,
                text,
                face.get("power"),
                face.get("toughness"),
                face.get("loyalty"),
            ]
        )
        # appended only where printed, so the key of every other card stays what it was
        if "defense" in face:
            parts[-1].append(face["defense"])
    return json.dumps(parts)


def card_block(card: Card) -> str:
    """What the reader sees: name, cost, types, size and text, nothing else."""
    faces = []
    sides: Sequence[Face] = card.get("card_faces") or [card]
    for face in sides:
        head = f"{face['name']} {face.get('mana_cost', '')} | "
        head += face.get("type_line", card["type_line"])
        if "power" in face:
            head += f" | {face['power']}/{face['toughness']}"
        if "loyalty" in face:
            head += f" | Loyalität {face['loyalty']}"
        if "defense" in face:
            head += f" | Verteidigung {face['defense']}"
        faces.append(head + "\n" + (face.get("oracle_text") or "(kein Text)"))
    return "\n//\n".join(faces)


def reference(deck: str, folder: Path) -> dict[str, tuple[int, str]]:
    """The reference reading: value and reason of every card it covers."""
    path = folder / "kontrolle" / f"{deck}.jsonl"
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    return {row["oracle_id"]: (row["h"], row["reason"]) for row in rows}


def examples(
    known: Mapping[str, tuple[int, str]],
    cards: Mapping[str, Card],
    asked: Iterable[str],
    rnd: random.Random,
) -> str:
    """Reference cards with their value, best first; never a card the reader is asked about."""
    keys = {text_key(cards[o]) for o in asked}
    tiers: dict[str, list[str]] = defaultdict(list)
    for oracle_id in sorted(known):
        if oracle_id in cards and text_key(cards[oracle_id]) not in keys:
            tiers[ratings.tier_of(known[oracle_id][0])].append(oracle_id)
    empty = [tier for tier in EXAMPLES if tier in {ratings.tier_of(h) for h, _ in known.values()}]
    empty = [tier for tier in empty if not tiers[tier]]
    if empty:
        raise ValueError(f"no reference card left to show for tier {empty}; use fewer jobs")
    chosen = [
        o for tier, n in EXAMPLES.items() for o in rnd.sample(tiers[tier], min(n, len(tiers[tier])))
    ]
    chosen.sort(key=lambda o: (-known[o][0], cards[o]["name"]))
    return "\n".join(
        f"### Wert {known[o][0]}\n{card_block(cards[o])}\nBegründung: {known[o][1]}\n"
        for o in chosen
    )


def open_cards(deck: str, cards: Mapping[str, Card], folder: Path) -> list[str]:
    known = ratings.load(deck, folder)
    return sorted(
        (o for o, c in cards.items() if in_pool(deck, c) and o not in known.ratings),
        key=lambda o: (o in known.sorted_out, cards[o]["name"], o),
    )


def make_packets(
    deck: str, cards: Mapping[str, Card], wanted: Iterable[str], out: Path, folder: Path, seed: int
) -> int:
    rnd = random.Random(seed)
    groups: dict[str, list[str]] = defaultdict(list)
    for oracle_id in sorted(set(wanted)):
        groups[text_key(cards[oracle_id])].append(oracle_id)
    items: list[list[str]] = [sorted(g) for g in groups.values()]
    rnd.shuffle(items)
    values = reference(deck, folder)
    by_task = deck in BY_TASK
    root = folder / "leitfaden"
    guide = root / (f"{deck}-aufgaben.md" if by_task else f"{deck}.md")
    # a card the guide names with its value cannot test the reader
    shown_in_guide = " ".join(guide.read_text(encoding="utf-8").split()) if by_task else ""
    known = [o for o in sorted(values) if o in cards and cards[o]["name"] not in shown_in_guide]
    out.mkdir(parents=True, exist_ok=False)
    step = (TASK_JOB_PACKETS if by_task else JOB_PACKETS) * PACKET_SIZE - CONTROLS
    jobs = []
    for start in range(0, len(items), step):
        part: list[Item] = [{"cards": g} for g in items[start : start + step]]
        fresh = {o for g in items[start : start + step] for o in g}
        hidden = rnd.sample([o for o in known if o not in fresh], CONTROLS)
        part += [{"cards": [o], "control": True} for o in hidden]
        rnd.shuffle(part)
        jobs.append(part)
    if not by_task:
        asked = {o for part in jobs for item in part for o in item["cards"]}
        shown = examples(values, cards, asked, rnd)
        (out / "eichkarten.md").write_text(shown, encoding="utf-8")
    order_name = "leseauftrag-aufgaben.md" if by_task else "leseauftrag.md"
    order = (root / order_name).read_text(encoding="utf-8")
    for number, part in enumerate(jobs):
        text = [order, f"Leitfaden: {guide}"]
        if not by_task:
            text.append(f"Eichkarten: {out / 'eichkarten.md'}")
        for first in range(0, len(part), PACKET_SIZE):
            name = f"{number:03d}_{first // PACKET_SIZE + 1}"
            body = [
                f"### K{i:03d}\n{card_block(cards[item['cards'][0]])}\n"
                for i, item in enumerate(part[first : first + PACKET_SIZE], 1)
            ]
            (out / f"{name}.md").write_text("\n".join(body), encoding="utf-8")
            text.append(f"Paket {out / (name + '.md')} ({len(body)} Karten) nach {out / name}.txt")
        (out / f"auftrag_{number:03d}.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    names = {o: cards[o]["name"] for part in jobs for item in part for o in item["cards"]}
    # the values the hidden controls are judged against, fixed when the packets are made
    hidden_values = {
        o: values[o][0]
        for part in jobs
        for item in part
        if item.get("control")
        for o in item["cards"]
    }
    key = {"deck": deck, "jobs": jobs, "names": names, "controls": hidden_values}
    (out / "schluessel.json").write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")
    return len(jobs)


def parse_answer(line: str, number: int) -> Answer:
    fields = line.split("|")
    if len(fields) != 7 or fields[0] != f"K{number:03d}":
        raise ValueError(f"line {number} is not 'K{number:03d}|…' with 7 fields: {line[:80]!r}")
    return {
        "h": int(fields[1]),
        "d4": int(fields[2]),
        "d8": int(fields[3]),
        "role": fields[4],
        "confidence": fields[5],
        "reason": fields[6].strip(),
    }


def parse_task_answer(line: str, number: int) -> Answer:
    """One line of a reading by task: role, second role, five marks, then the overall value."""
    fields = line.split("|")
    if len(fields) != 13 or fields[0] != f"K{number:03d}":
        raise ValueError(f"line {number} is not 'K{number:03d}|…' with 13 fields: {line[:80]!r}")
    return {
        "h": int(fields[8]),
        "d4": int(fields[9]),
        "d8": int(fields[10]),
        "role": fields[1],
        "confidence": fields[11],
        "reason": fields[12].strip(),
        "second_role": "" if fields[2] in ("-", fields[1]) else fields[2],
        "parts": [int(mark) for mark in fields[3:8]],
    }


def _weight(value: int) -> float:
    """How much of a job's shift applies: all of it from 30 to 80, none at 0 and 100."""
    return min(1.0, value / 30, (100 - value) / 20)


def shift_of(pairs: Sequence[tuple[int, int]]) -> float:
    """Least-squares shift of (reading, reference) pairs under ``_weight``."""
    weights = sum(_weight(read) ** 2 for read, _ in pairs)
    return sum((read - ref) * _weight(read) for read, ref in pairs) / weights if weights else 0.0


def aligned(value: int, shift: float) -> int:
    """One reading on the level of the reference, in steps of five."""
    return max(0, min(100, math.floor((value - shift * _weight(value)) / 5 + 0.5) * 5))


def held_back(pairs: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Align every reference card with the shift of the other folds only."""
    result = []
    for fold in range(FOLDS):
        shift = shift_of([p for i, p in enumerate(pairs) if i % FOLDS != fold])
        result += [(aligned(read, shift), ref) for read, ref in pairs[fold::FOLDS]]
    return result


def _ranks(values: Sequence[int]) -> list[float]:
    ordered = sorted(values)
    return [ordered.index(v) + (ordered.count(v) - 1) / 2 for v in values]


def check_alignment(
    pairs: Sequence[tuple[int, int]], *, job: int | None = None
) -> dict[str, float]:
    """The numbers of the held-back cards; outside the limits the answers are refused.

    With ``job`` the wider limits of a single reading job apply."""
    far, rank = (
        (MAX_FAR_SHARE, MIN_RANK_CORRELATION)
        if job is None
        else (MAX_JOB_FAR_SHARE, MIN_JOB_RANK_CORRELATION)
    )
    where = "the readings" if job is None else f"job {job:03d}: the readings"
    misses = [read - ref for read, ref in pairs]
    read, ref = [_ranks([p[i] for p in pairs]) for i in (0, 1)]
    flat = len(set(read)) == 1 or len(set(ref)) == 1
    found = {
        "cards": len(pairs),
        "offset": round(statistics.mean(misses), 2),
        "distance": round(statistics.mean(map(abs, misses)), 2),
        "far_share": round(sum(abs(m) >= 20 for m in misses) / len(misses), 3),
        "rank_correlation": 0.0 if flat else round(statistics.correlation(read, ref), 2),
    }
    if (
        (job is None and abs(found["offset"]) > MAX_OFFSET)
        or found["distance"] > MAX_DISTANCE
        or found["far_share"] > far
        or found["rank_correlation"] < rank
    ):
        raise ValueError(f"{where} do not follow the reference: {found}; read them again")
    return found


def collect(out: Path, folder: Path) -> tuple[str, list[Row], dict[str, object]]:
    """Read all answers and align each job; every card must be there and the check must hold."""
    key = json.loads((out / "schluessel.json").read_text(encoding="utf-8"))
    deck: str = key["deck"]
    rows: list[Row] = []
    shifts: list[float] = []
    per_job: list[dict[str, float]] = []
    checked: list[tuple[int, int]] = []
    hidden: dict[str, int] = key.get("controls", {})
    known = {o: h for o, (h, _) in reference(deck, folder).items()} | hidden
    for number, part in enumerate(key["jobs"]):
        job: list[Row] = []
        pairs: list[tuple[int, int]] = []
        for first in range(0, len(part), PACKET_SIZE):
            path = out / f"{number:03d}_{first // PACKET_SIZE + 1}.txt"
            lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
            asked = part[first : first + PACKET_SIZE]
            if len(lines) != len(asked):
                raise ValueError(f"{path.name}: {len(lines)} lines for {len(asked)} cards")
            for i, (line, item) in enumerate(zip(lines, asked, strict=True), 1):
                answer = (parse_task_answer if deck in BY_TASK else parse_answer)(line, i)
                pairs += [(answer["h"], known[o]) for o in item["cards"][:1] if o in known]
                if item.get("control"):
                    if item["cards"][0] not in hidden:
                        raise ValueError(
                            f"schluessel.json has no control value for {item['cards'][0]} (packets "
                            "of an older version); make the packets again"
                        )
                    continue
                for oracle_id in item["cards"]:
                    row: Row = {"oracle_id": oracle_id, "name": key["names"][oracle_id], **answer}
                    ratings.parse_rating(row)
                    job.append(row)
        if len(pairs) < MIN_REFERENCE:
            raise ValueError(f"job {number:03d}: only {len(pairs)} reference cards")
        shift = shift_of(pairs)
        for row in job:
            row["h"] = aligned(row["h"], shift)
        rows += job
        shifts.append(round(shift, 1))
        # a reader who gave every card the same value would vanish among the other jobs
        back = held_back(pairs)
        per_job.append(check_alignment(back, job=number))
        checked += back
    note: dict[str, object] = {
        "shift": shifts,
        "held_back": check_alignment(checked) if checked else {},
        "held_back_jobs": per_job,
    }
    return deck, rows, note


def _halfway(first: int, second: int) -> int:
    """Mean in steps of five; an even split goes to the second, unselected reading."""
    total = first + second
    if total % 10 == 0:
        return total // 2
    return (total - 5) // 2 if second < first else (total + 5) // 2


def average(rows: Iterable[Row], current: Mapping[str, ratings.Rating]) -> None:
    """Second reading: replace each value by its mean with the reading the repository has."""
    for row in rows:
        first = current[row["oracle_id"]]
        if "parts" in row:
            if not first.parts:
                raise ValueError(f"{row['name']}: the first reading was not by task")
            row["parts"] = [(a + b) / 2 for a, b in zip(first.parts, row["parts"], strict=True)]
        if abs(first.h - row["h"]) >= 20:
            row["confidence"] = "u"
        row["h"] = _halfway(first.h, row["h"])
        row["d4"] = _halfway(first.d4, row["d4"])
        row["d8"] = _halfway(first.d8, row["d8"])


def write_rows(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    ordered = sorted(rows, key=lambda row: (str(row["name"]), str(row["oracle_id"])))
    body = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in ordered)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8", newline="\n")


def write_manifest(folder: Path, notes: Mapping[str, Mapping[str, object]] | None = None) -> None:
    """Refresh counts and digests; ``notes`` adds what is known about new files."""
    path = folder / ratings.MANIFEST
    old = json.loads(path.read_text(encoding="utf-8"))["files"] if path.is_file() else {}
    keep = {"lines", "sha256"}
    files = {}
    for file in sorted(folder.glob("*/*.jsonl")):
        name = f"{file.parent.name}/{file.name}"
        note = {k: v for k, v in old.get(name, {}).items() if k not in keep}
        files[name] = {**ratings.file_entry(file), **note, **(notes or {}).get(name, {})}
    text = json.dumps({"files": files}, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def add_block(
    folder: Path, deck: str, name: str, rows: Sequence[Mapping[str, object]], **note: object
) -> Path:
    path = folder / deck / f"{name}.jsonl"
    if path.exists():
        raise ValueError(f"{path.name} exists; a correction is a new block with a later name")
    ratings.check_new_block(deck, name, folder)
    write_rows(path, rows)
    write_manifest(folder, {f"{deck}/{path.name}": note})
    ratings.load(deck, folder)
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--data", type=Path, default=ratings.DATA_DIR, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("open", "packets"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--deck", choices=sorted(ratings.DECKS), required=True)
        cmd.add_argument("--cards", type=Path, required=True)
        if name == "packets":
            cmd.add_argument("--names", type=Path, help="one card name per line; default: all open")
            cmd.add_argument("--out", type=Path, required=True, help="new folder")
            cmd.add_argument("--seed", type=int, default=1)
    cmd = sub.add_parser("collect")
    cmd.add_argument("--out", type=Path, required=True)
    cmd.add_argument("--name", required=True, help="YYYYMMDD-short-name of the new block")
    cmd.add_argument("--second", action="store_true", help="second reading: store the mean")
    sub.add_parser("check")
    args = parser.parse_args(argv)
    if args.command == "check":
        for deck in ratings.DECKS:
            data = ratings.load(deck, args.data)
            print(f"{deck}: {len(data.ratings)} read, {len(data.sorted_out)} sorted out")
        return 0
    if args.command == "collect":
        deck, rows, note = collect(args.out, args.data)
        if args.second:
            average(rows, ratings.load(deck, args.data).ratings)
        path = add_block(args.data, deck, args.name, rows, **note, readings=1 + args.second)
        print(f"{path.name}: {len(rows)} cards, {note}")
        return 0
    cards = read_cards(args.cards)
    waiting = open_cards(args.deck, cards, args.data)
    if args.command == "open":
        print("\n".join(cards[o]["name"] for o in waiting))
        return 0
    wanted = waiting
    if args.names:
        by_name = {c["name"]: o for o, c in cards.items() if in_pool(args.deck, c)}
        names = [x.strip() for x in args.names.read_text(encoding="utf-8").splitlines()]
        missing = [x for x in names if x and x not in by_name]
        if missing:
            raise SystemExit(f"not in the pool of this commander: {missing}")
        wanted = [by_name[x] for x in names if x]
    count = make_packets(args.deck, cards, wanted, args.out, args.data, args.seed)
    print(f"{len(wanted)} cards in {count} reading jobs under {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
