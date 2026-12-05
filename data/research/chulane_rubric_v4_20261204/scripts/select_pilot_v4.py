#!/usr/bin/env python3
"""Rating v4 pilot: class lists (strata) and the seeded draw (Refs #2108, plan section 5).

Two steps, kept apart on purpose:

* ``build`` writes ``pilot_classes_v4.json``: the rules, and the member list of each stratum. No draw.
* ``draw --seed S --out F`` draws the 90 non-anchor cards from those lists. It is executed once, in the
  freeze step, with the seed ``int(sha[:8], 16)`` of a commit that does not exist while the rules are written
  (``seed_from_sha``). It is never run for a seed chosen in advance.

The old ratings (``pooled.jsonl``) are read only to stratify (H_alt = H_pooled, d_alt = H_R2 - H_F1). They are
not part of the draw and never reach a rater.

Every card belongs to the first stratum (in ``ORDER``) whose rule it meets, so the lists are disjoint. The
anchor cards belong to no stratum. A card meeting no rule is ``rest``.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import re
import sys
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
V2_REL = "data/research/chulane_rubric_v2_20261118"
V3_REL = "data/research/chulane_rubric_v3_20261123"
V4_REL = "data/research/chulane_rubric_v4_20261204"
FACTS_REL = f"{V3_REL}/facts_v2.jsonl"
UNFAIR_REL = f"{V3_REL}/phaseA_unfair_cards.json"
POOLED_REL = f"{V2_REL}/second_run_full_20261122/pooled.jsonl"
ANCHORS_V4_REL = f"{V4_REL}/anchors_v4.json"
ANCHORS_V2_REL = f"{V2_REL}/anchors.json"
CLASSES_REL = f"{V4_REL}/pilot_classes_v4.json"

SCHEMA_CLASSES = "rating-v4-pilot-classes-1"
SCHEMA_DRAW = "rating-v4-pilot-draw-1"

ORDER: tuple[str, ...] = (
    "kaum_fair",
    "FM1",
    "FM2",
    "FM3",
    "zwillinge",
    "laender",
    "spitze",
    "grenz",
    "kontrolle",
    "schwer",
)
# Cards per stratum (zwillinge: 3 pairs = 6 cards; kontrolle: 10 creatures + 10 others).
QUOTAS: Mapping[str, int] = {
    "kaum_fair": 6,
    "FM1": 8,
    "FM2": 6,
    "FM3": 4,
    "zwillinge": 6,
    "laender": 10,
    "spitze": 8,
    "grenz": 14,
    "kontrolle": 20,
    "schwer": 8,
}
KONTROLLE_PART = 10
FM_UNIT_COUNTS: Mapping[str, int] = {"FM1": 8, "FM2": 6, "FM3": 4, "zwillinge": 3}

# ---------------------------------------------------------------------------------------------- rules

# FM1: every comma/semicolon separated part of every line (reminder text removed) is one of these static
# keyword abilities. Cycling, ward, equip, landfall, persist and the like are left out on purpose: they carry
# an activated or triggered ability, so the body is not "without function".
FM1_KEYWORD_PART = (
    r"(?:flying|reach|first strike|double strike|deathtouch|lifelink|vigilance|trample|haste|defender"
    r"|flash|menace|hexproof|indestructible|shroud|fear|intimidate|skulk|infect|wither|changeling"
    r"|horsemanship|protection from [^,;:]+)"
)
REMINDER_RE = re.compile(r"\([^()]*\)")

# FM2: a spell or permanent (not a creature, not a land) that returns or blinks one of your own creatures or
# permanents once (widened from creatures only before any draw: the pool holds one such card for creatures only).
FM2_BOUNCE = (
    r"\breturn\b[^.\n:]{0,60}?\b(?:creature|permanent)s? you control\b[^.\n:]{0,40}?"
    r"\bto (?:its|their) owners?'s? hands?\b"
)
FM2_BLINK = (
    r"\bexile\b[^.\n]{0,60}?\b(?:creature|permanent)s? you control\b[^.\n]{0,60}?"
    r"(?:,\s*then|[.,;]|\bthen\b)\s*(?:then )?return (?:it|that card|them|those cards) to the battlefield\b"
)
FM2_REPEAT = r":|\bwhenever\b|\bat the beginning of\b"

# FM3: a draw-count condition in the text of any face.
FM3_PHRASES = (
    r"\b(?:second|third|fourth|fifth) card\b|each card you draw except the first"
    r"|whenever you draw a card"
)

_FM1_PART_RE = re.compile(FM1_KEYWORD_PART)
_FM2_BOUNCE_RE = re.compile(FM2_BOUNCE)
_FM2_BLINK_RE = re.compile(FM2_BLINK)
_FM2_REPEAT_RE = re.compile(FM2_REPEAT)
_FM3_RE = re.compile(FM3_PHRASES)
_LAND_WORD_RE = re.compile(r"\bLand\b")


def rules_text() -> dict[str, dict[str, Any]]:
    """The rules as committed in the classes file (the regexes are the ones the code runs)."""
    return {
        "kaum_fair": {
            "text": "Card is in phaseA_unfair_cards.json (A2 defect list, 'kaum fair bewertbar').",
            "source": UNFAIR_REL,
        },
        "FM1": {
            "text": (
                "Single-face creature, layout normal, whose Oracle text (reminder text in parentheses "
                "removed) is empty or consists only of static keyword abilities (comma/semicolon "
                "separated, one or more lines), each also listed in the card's facts 'keywords'. Any "
                "other text line, trigger, activated ability, cycling, ward or ability word excludes it."
            ),
            "regex_keyword_part": FM1_KEYWORD_PART,
            "regex_reminder_text": REMINDER_RE.pattern,
        },
        "FM2": {
            "text": (
                "Type line without Creature and without Land. Text (all faces, reminder text removed, "
                "case folded) returns one of your creatures or permanents to its owner's hand, or exiles "
                "one of your creatures or permanents and returns it to the battlefield, and has no repeat mechanism: no colon "
                "(activated ability or loyalty cost), no 'whenever', no 'at the beginning of'. The "
                "delayed 'at the beginning of the next end step' blink is therefore left out."
            ),
            "regex_bounce": FM2_BOUNCE,
            "regex_blink": FM2_BLINK,
            "regex_repeat_exclusion": FM2_REPEAT,
        },
        "FM3": {
            "text": (
                "Oracle text of any face (case folded) names a draw-count condition: second, third, "
                "fourth or fifth card, 'each card you draw except the first' or 'whenever you draw a "
                "card'."
            ),
            "regex": FM3_PHRASES,
        },
        "zwillinge": {
            "text": (
                "Pairs of different pool cards with identical normalised Oracle text (all faces "
                "concatenated, whitespace collapsed, case folded), identical mana cost and identical "
                "type group. All candidate pairs sorted by (oracle_id first, oracle_id second); greedy: "
                "a card is in at most one pair. The draw picks 3 pairs."
            ),
        },
        "laender": {"text": "is_land_front is true."},
        "spitze": {"text": "H_pooled >= 65."},
        "grenz": {"text": "40 <= H_pooled <= 55."},
        "kontrolle": {
            "text": (
                "|d_alt| < 5 with d_alt = H_R2 - H_F1, not a land; split by is_creature_front into "
                "'creature' and 'other' (10 each in the draw)."
            ),
        },
        "schwer": {
            "text": (
                "|d_alt| >= 15. Fills up any stratum smaller than its quota (the shortfall is "
                "reported)."
            ),
        },
        "order": {
            "text": (
                "Priority order: " + ", ".join(ORDER) + ". The first stratum a card meets wins. "
                "Anchor cards belong to no stratum; a card meeting no rule is 'rest'."
            ),
        },
    }


# ------------------------------------------------------------------------------------------ text helpers


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seed_from_sha(sha: str) -> int:
    """Plan section 5: the first 8 hex characters of the commit SHA as an integer."""
    return int(sha[:8], 16)


def strip_reminder(text: str) -> str:
    previous = None
    while previous != text:
        previous = text
        text = REMINDER_RE.sub("", text)
    return text


def face_texts(card: Mapping[str, Any]) -> list[str]:
    return [str(face.get("oracle_text") or "") for face in card.get("faces", [])]


def folded_rules_text(card: Mapping[str, Any]) -> str:
    joined = "\n".join(face_texts(card)).replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")
    return strip_reminder(joined).casefold()


def norm_text(card: Mapping[str, Any]) -> str:
    return " ".join(" ".join(face_texts(card)).split()).casefold()


def twin_key(card: Mapping[str, Any]) -> tuple[str, str, str]:
    return (norm_text(card), str(card.get("mana_cost") or ""), str(card.get("type_group") or ""))


# ------------------------------------------------------------------------------------------ rule tests


def is_fm1(card: Mapping[str, Any]) -> bool:
    faces = card.get("faces", [])
    if card.get("layout") != "normal" or len(faces) != 1 or not card.get("is_creature_front"):
        return False
    text = strip_reminder(str(faces[0].get("oracle_text") or ""))
    keywords = {str(k).casefold() for k in card.get("keywords", [])}
    for line in text.split("\n"):
        if not line.strip():
            continue
        for part in re.split(r"[,;]", line):
            part = part.strip().rstrip(".").strip().casefold()
            if not part:
                continue
            if not _FM1_PART_RE.fullmatch(part):
                return False
            base = "protection" if part.startswith("protection from") else part
            if base not in keywords:
                return False
    return True


def is_fm2(card: Mapping[str, Any]) -> bool:
    type_line = str(card.get("type_line") or "")
    if "Creature" in type_line or _LAND_WORD_RE.search(type_line) or card.get("is_land_front"):
        return False
    text = folded_rules_text(card)
    if not (_FM2_BOUNCE_RE.search(text) or _FM2_BLINK_RE.search(text)):
        return False
    return not _FM2_REPEAT_RE.search(text)


def is_fm3(card: Mapping[str, Any]) -> bool:
    return bool(_FM3_RE.search(folded_rules_text(card)))


def twin_pairs(cards: Iterable[Mapping[str, Any]]) -> list[list[str]]:
    """Greedy disjoint pairs of different cards with the same twin key, sorted by oracle_id."""
    groups: dict[tuple[str, str, str], list[str]] = {}
    for card in cards:
        groups.setdefault(twin_key(card), []).append(str(card["oracle_id"]))
    candidates: list[tuple[str, str]] = []
    for ids in groups.values():
        for a, b in itertools.combinations(sorted(set(ids)), 2):
            candidates.append((a, b))
    candidates.sort()
    used: set[str] = set()
    pairs: list[list[str]] = []
    for a, b in candidates:
        if a in used or b in used:
            continue
        used.update((a, b))
        pairs.append([a, b])
    return pairs


# -------------------------------------------------------------------------------------------- stratify


def member(card: Mapping[str, Any]) -> dict[str, str]:
    return {"oracle_id": str(card["oracle_id"]), "card": str(card["name"])}


def _members(cards: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    return sorted((member(c) for c in cards), key=lambda m: m["oracle_id"])


def stratify(
    pool: Sequence[Mapping[str, Any]],
    pooled: Mapping[str, Mapping[str, Any]],
    *,
    unfair_ids: set[str],
    anchor_ids: set[str],
) -> dict[str, Any]:
    """Assign every pool card to its first matching stratum; anchors and the rest are separate."""
    by_id = {str(c["oracle_id"]): c for c in pool}
    anchors = [by_id[i] for i in sorted(anchor_ids & set(by_id))]
    remaining = [by_id[i] for i in sorted(by_id) if i not in anchor_ids]
    out: dict[str, Any] = {"anchor": _members(anchors)}

    def take(rule: Any) -> list[Mapping[str, Any]]:
        nonlocal remaining
        hit = [c for c in remaining if rule(c)]
        hit_ids = {str(c["oracle_id"]) for c in hit}
        remaining = [c for c in remaining if str(c["oracle_id"]) not in hit_ids]
        return hit

    def h(c: Mapping[str, Any]) -> float:
        return float(pooled[str(c["oracle_id"])]["H_pooled"])

    def d(c: Mapping[str, Any]) -> float:
        row = pooled[str(c["oracle_id"])]
        return float(row["H_R2"]) - float(row["H_F1"])

    out["kaum_fair"] = _members(take(lambda c: str(c["oracle_id"]) in unfair_ids))
    out["FM1"] = _members(take(is_fm1))
    out["FM2"] = _members(take(is_fm2))
    out["FM3"] = _members(take(is_fm3))
    pair_ids = twin_pairs(remaining)
    names = {str(c["oracle_id"]): c for c in remaining}
    out["zwillinge"] = [[member(names[a]), member(names[b])] for a, b in pair_ids]
    paired = {i for pair in pair_ids for i in pair}
    take(lambda c: str(c["oracle_id"]) in paired)
    out["laender"] = _members(take(lambda c: bool(c.get("is_land_front"))))
    out["spitze"] = _members(take(lambda c: h(c) >= 65))
    out["grenz"] = _members(take(lambda c: 40 <= h(c) <= 55))
    control = take(lambda c: abs(d(c)) < 5 and not c.get("is_land_front"))
    out["kontrolle"] = {
        "creature": _members(c for c in control if c.get("is_creature_front")),
        "other": _members(c for c in control if not c.get("is_creature_front")),
    }
    out["schwer"] = _members(take(lambda c: abs(d(c)) >= 15))
    out["rest"] = _members(remaining)
    return out


# ----------------------------------------------------------------------------------------- list helpers


def flat_ids(entry: Any) -> list[str]:
    """Oracle ids of a class entry: member list, list of pairs, or the kontrolle dict."""
    if isinstance(entry, dict) and "oracle_id" not in entry:
        return [i for part in entry.values() for i in flat_ids(part)]
    if isinstance(entry, dict):
        return [str(entry["oracle_id"])]
    return [i for item in entry for i in flat_ids(item)]


def class_size(entry: Any) -> int:
    return len(flat_ids(entry))


def class_members(data: Mapping[str, Any]) -> dict[str, str]:
    """Every pool card (922) mapped to its class: a stratum, 'rest' or 'anchor'."""
    out: dict[str, str] = {}
    labelled: list[tuple[str, Any]] = [(name, data["classes"][name]) for name in ORDER]
    labelled.append(("rest", data["classes"]["rest"]))
    labelled.append(("anchor", data["anchor_cards"]))
    for label, entry in labelled:
        for oid in flat_ids(entry):
            if oid in out:
                raise ValueError(f"card {oid} in two classes: {out[oid]} and {label}")
            out[oid] = label
    return out


def shortfalls(data: Mapping[str, Any]) -> dict[str, int]:
    """Cards missing per stratum against its quota (kontrolle per part; zwillinge in whole pairs)."""
    classes = data["classes"]
    quotas = data.get("quotas", QUOTAS)
    out: dict[str, int] = {}
    for name in ORDER:
        if name == "kontrolle":
            half = int(quotas[name]) // 2
            missing = sum(max(0, half - len(part)) for part in classes[name].values())
        elif name == "zwillinge":
            missing = 2 * max(0, int(quotas[name]) // 2 - len(classes[name]))
        else:
            missing = max(0, int(quotas[name]) - len(classes[name]))
        out[name] = missing
    return out


def fm_units(
    data: Mapping[str, Any], draw_result: Mapping[str, Any] | None = None
) -> dict[str, list[Any]]:
    """FM1/FM2/FM3 oracle ids and the twin pairs; restricted to a draw when one is given."""
    keep: set[str] | None = None
    if draw_result is not None:
        keep = {str(c["oracle_id"]) for c in draw_result["cards"]}
    classes = data["classes"]
    units: dict[str, list[Any]] = {}
    for name in ("FM1", "FM2", "FM3"):
        ids = [m["oracle_id"] for m in classes[name]]
        units[name] = [i for i in ids if keep is None or i in keep]
    pairs = [[m["oracle_id"] for m in pair] for pair in classes["zwillinge"]]
    units["zwillinge"] = [p for p in pairs if keep is None or all(i in keep for i in p)]
    return units


# ---------------------------------------------------------------------------------------------- anchors


def anchor_names(root: Path) -> tuple[set[str], str]:
    """Anchor keys (card names) from anchors_v4.json['rows'], else the v2 anchors; loud if neither."""
    v4 = root / ANCHORS_V4_REL
    if v4.exists():
        rows = json.loads(v4.read_text(encoding="utf-8"))["rows"]
        return {str(k) for k in rows}, ANCHORS_V4_REL
    v2 = root / ANCHORS_V2_REL
    if v2.exists():
        data = json.loads(v2.read_text(encoding="utf-8"))
        names = {
            str(e["card"])
            for group in ("spell", "land")
            for rows in data[group].values()
            if isinstance(rows, list)
            for e in rows
        }
        return names, ANCHORS_V2_REL
    raise FileNotFoundError(f"no anchor file: neither {ANCHORS_V4_REL} nor {ANCHORS_V2_REL} exists")


def resolve_anchors(keys: set[str], pool: Sequence[Mapping[str, Any]]) -> set[str]:
    """Map anchor keys (card name or oracle_id) to pool oracle ids; an unknown key is an error."""
    by_name = {str(c["name"]): str(c["oracle_id"]) for c in pool}
    ids = {str(c["oracle_id"]) for c in pool}
    resolved: set[str] = set()
    unknown: list[str] = []
    for key in sorted(keys):
        if key in by_name:
            resolved.add(by_name[key])
        elif key in ids:
            resolved.add(key)
        else:
            unknown.append(key)
    if unknown:
        raise ValueError(f"anchor keys not in the pool: {unknown}")
    return resolved


# ------------------------------------------------------------------------------------------------ build


def build(root: Path = ROOT) -> dict[str, Any]:
    pool = read_jsonl(root / FACTS_REL)
    pooled = {str(r["oracle_id"]): r for r in read_jsonl(root / POOLED_REL)}
    unfair = json.loads((root / UNFAIR_REL).read_text(encoding="utf-8"))
    unfair_ids = {str(k["oracle_id"]) for k in unfair["karten"]}
    keys, anchor_rel = anchor_names(root)
    anchor_ids = resolve_anchors(keys, pool)
    missing = {str(c["oracle_id"]) for c in pool} - set(pooled)
    if missing:
        raise ValueError(f"pool cards without pooled ratings: {sorted(missing)[:3]}")
    classes = stratify(pool, pooled, unfair_ids=unfair_ids, anchor_ids=anchor_ids)
    anchor_cards = classes.pop("anchor")
    sizes: dict[str, Any] = {}
    for name in (*ORDER, "rest"):
        entry = classes[name]
        sizes[name] = {k: len(v) for k, v in entry.items()} if name == "kontrolle" else len(entry)
    rules = rules_text()
    rules["anchors"] = {
        "text": "Anchor cards (every card of the anchor file) are excluded from all strata.",
        "source": anchor_rel,
    }
    sources = {
        FACTS_REL: root / FACTS_REL,
        UNFAIR_REL: root / UNFAIR_REL,
        POOLED_REL: root / POOLED_REL,
    }
    sources[anchor_rel] = root / anchor_rel
    return {
        "schema": SCHEMA_CLASSES,
        "quotas": dict(QUOTAS),
        "order": list(ORDER),
        "rules": rules,
        "anchors_excluded": len(anchor_cards),
        "anchor_cards": anchor_cards,
        "classes": classes,
        "sizes": sizes,
        "source_sha256": {rel: sha256_file(path) for rel, path in sorted(sources.items())},
    }


def dumps(data: Mapping[str, Any]) -> str:
    return json.dumps(data, sort_keys=True, indent=1) + "\n"


def build_bytes(root: Path = ROOT) -> bytes:
    return dumps(build(root)).encode("utf-8")


# ------------------------------------------------------------------------------------------------- draw


def draw(
    data: Mapping[str, Any], seed: int, exclude: Collection[str] = frozenset()
) -> dict[str, Any]:
    """One draw: strata in ORDER, one rng instance, sample from the oracle_id-sorted candidates.

    A stratum smaller than its quota is filled up from 'schwer' (extra draw at the end); if 'schwer' is
    too small the call raises. The pooled values are not an input.

    ``exclude`` (adjustment rounds, plan section 5 no. 3: a fresh draw without the non-anchor cards of
    earlier pilots) removes those oracle_ids from every candidate list; a twin pair with an excluded
    member is dropped as a whole. Without ``exclude`` the output is byte-identical to the first draw.
    """
    out_ids = set(exclude)
    classes = {
        name: (
            {part: [m for m in ms if m["oracle_id"] not in out_ids] for part, ms in members.items()}
            if isinstance(members, dict)
            else [pair for pair in members if not any(m["oracle_id"] in out_ids for m in pair)]
            if name == "zwillinge"
            else [m for m in members if m["oracle_id"] not in out_ids]
        )
        for name, members in data["classes"].items()
    }
    quotas = data.get("quotas", QUOTAS)
    order = data.get("order", ORDER)
    rng = random.Random(seed)
    names: dict[str, str] = {}
    chosen: dict[str, list[str]] = {}
    fill = 0

    def sample(pool: list[dict[str, str]], k: int) -> tuple[list[str], int]:
        cands = sorted(pool, key=lambda m: m["oracle_id"])
        for m in cands:
            names[m["oracle_id"]] = m["card"]
        take = min(k, len(cands))
        picked = [cands[i]["oracle_id"] for i in sorted(rng.sample(range(len(cands)), take))]
        return picked, k - take

    for name in order:
        quota = int(quotas[name])
        if name == "kontrolle":
            half = quota // 2
            ids: list[str] = []
            for part in ("creature", "other"):
                picked, short = sample(classes[name][part], half)
                ids.extend(picked)
                fill += short
            chosen[name] = ids
        elif name == "zwillinge":
            pairs = sorted(classes[name], key=lambda p: [m["oracle_id"] for m in p])
            for pair in pairs:
                for m in pair:
                    names[m["oracle_id"]] = m["card"]
            take = min(quota // 2, len(pairs))
            picked_idx = sorted(rng.sample(range(len(pairs)), take))
            chosen[name] = [m["oracle_id"] for i in picked_idx for m in pairs[i]]
            fill += 2 * (quota // 2 - take)
        elif name == "schwer":
            picked, short = sample(classes[name], quota + fill)
            if short:
                raise ValueError(
                    f"schwer exhausted: {len(classes[name])} cards for quota {quota} plus fill-up {fill}"
                )
            chosen[name] = picked
        else:
            picked, short = sample(classes[name], quota)
            chosen[name] = picked
            fill += short
    cards = [
        {"oracle_id": oid, "card": names[oid], "stratum": name}
        for name in order
        for oid in chosen[name]
    ]
    ids_flat = [c["oracle_id"] for c in cards]
    if len(set(ids_flat)) != len(ids_flat):
        raise ValueError("draw is not disjoint")
    result: dict[str, Any] = {
        "schema": SCHEMA_DRAW,
        "seed": seed,
        "strata": {name: list(chosen[name]) for name in order},
        "cards": cards,
    }
    if out_ids:
        result["ausgeschlossen_n"] = len(out_ids)
        result["aufgefuellt_aus_schwer"] = fill
    return result


# --------------------------------------------------------------------------------------------------- CLI


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser(
        "build", help="write pilot_classes_v4.json (rules and member lists, no draw)"
    )
    b.add_argument("--out", type=Path, default=ROOT / CLASSES_REL)
    d = sub.add_parser("draw", help="draw the 90 cards once for a seed (freeze step only)")
    d.add_argument("--seed", type=int, required=True)
    d.add_argument("--out", type=Path, required=True)
    d.add_argument("--classes", type=Path, default=ROOT / CLASSES_REL)
    d.add_argument(
        "--exclude",
        type=Path,
        action="append",
        default=[],
        help="an earlier draw whose cards are left out (adjustment rounds); repeatable",
    )
    args = parser.parse_args(argv)
    if args.cmd == "build":
        args.out.write_bytes(build_bytes(ROOT))
        return 0
    data = json.loads(args.classes.read_text(encoding="utf-8"))
    excluded: set[str] = set()
    for earlier in args.exclude:
        prior = json.loads(earlier.read_text(encoding="utf-8"))
        excluded |= {str(c["oracle_id"]) for c in prior["cards"]}
    args.out.write_text(dumps(draw(data, args.seed, excluded)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
