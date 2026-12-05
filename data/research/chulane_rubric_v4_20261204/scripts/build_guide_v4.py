#!/usr/bin/env python3
"""Guide v4 (plan v4 section 4, Refs #2108): body text + deck context + anchor tables -> ``GUIDE_v4.md``.

Parts, all committed next to this script's output:

  guide_v4_body.md       the rules, criteria, fixed order, failure modes, output format (hand-written)
  deck_context_v4.md     counts of the reference list, no card name (build_deck_context_v4.py)
  anchors_v4.json        the anchor set (build_anchors_v4.py): the tables are rendered from it here
  anchor_strikes_v4.json optional: the cards struck by the one pre-pilot defect scan (at most three)

Anchor tables show value and a short function description from the card text, nothing else: no source
label ("v1", "consensus", "proposal"), no popularity, no earlier rating. A struck anchor is left out of the
tables (plan section 5); it is still rated blind in its chunk and counts in no gate.

``render_guide(exclude, struck)`` is also the leave-one-anchor-out renderer of the inputs builder
(``scripts/analysis/rating_v4_inputs.py``): ``exclude`` are the anchor cards of one chunk.

Rounds (Nachtrag 2): round ``r0`` is the first pilot (``guide_v4_body.md`` -> ``GUIDE_v4.md``, never
changed); an adjustment round ``r1`` renders ``guide_v4_body_r1.md`` -> ``GUIDE_v4_r1.md`` with the same
deck context, anchor tables and strike list (``round_paths``); the last adjustment round ``r2`` renders
``guide_v4_body_r2.md`` -> ``GUIDE_v4_r2.md`` (Nachtrag 3).

Usage (repository root):

  python3 data/research/chulane_rubric_v4_20261204/scripts/build_guide_v4.py [--round r0|r1|r2] [--check]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
BODY = V4 / "guide_v4_body.md"
DECK_CONTEXT = V4 / "deck_context_v4.md"
ANCHORS = V4 / "anchors_v4.json"
STRIKES = V4 / "anchor_strikes_v4.json"
GUIDE = V4 / "GUIDE_v4.md"
BODY_R1 = V4 / "guide_v4_body_r1.md"
GUIDE_R1 = V4 / "GUIDE_v4_r1.md"
BODY_R2 = V4 / "guide_v4_body_r2.md"
GUIDE_R2 = V4 / "GUIDE_v4_r2.md"
ROUND_PATHS: Mapping[str, tuple[Path, Path]] = {
    "r0": (BODY, GUIDE),
    "r1": (BODY_R1, GUIDE_R1),
    "r2": (BODY_R2, GUIDE_R2),
}
INSTRUCTIONS_TEMPLATE = V4 / "v4_rater_instructions.md"
SCHEMA_PATH = V4 / "output_schema_v4.json"

MAX_STRUCK = 3
GROUP_TITLE = {"spell": "Spells", "land": "Lands (judge a land as a land)"}
CRITERION_TITLE = {
    "E": "E efficiency",
    "F": "F Chulane synergy",
    "T": "T table impact",
    "R": "R reliability",
    "K": "K engine and combo potential",
    "N": "N cost and risk (0 = no notable cost)",
}
CRITERION_ORDER = ("E", "F", "T", "R", "K", "N")
# The ten anchors that carried only a grade of the retired v1 scale have no function text in the anchor
# file. These descriptions come from the Oracle text (a test checks mana value, type and a key phrase of
# the text of every one of them against the facts).
FIXED_WHY: Mapping[str, str] = {
    "Counterspell": "2 mana instant: counter target spell",
    "Cultivate": "3 mana sorcery: fetches two basic lands, one onto the battlefield tapped, one to hand",
    "Farseek": "2 mana sorcery: fetches a Plains, Island, Swamp or Mountain onto the battlefield tapped",
    "Sol Ring": "1 mana artifact: {T} for two colourless mana",
    "Swords to Plowshares": "1 mana instant: exile target creature, its controller gains life equal to its power",
    "Llanowar Elves": "1 mana creature: {T} for one green mana",
    "Selesnya Guildgate": "land: enters tapped, taps for green or white",
    "Evolving Wilds": "land: {T}, sacrifice it to fetch a basic land onto the battlefield tapped",
    "Simic Growth Chamber": "bounce land: enters tapped, returns a land you control to hand, taps for green and blue",
    "Command Tower": "land: taps for one mana of any colour in your commander's colour identity",
}
PLACEHOLDER_DECK = "{{DECK_CONTEXT}}"
PLACEHOLDER_ANCHORS = "{{ANCHORS}}"


class GuideError(ValueError):
    """The guide cannot be rendered as specified."""


def round_paths(runde: str) -> tuple[Path, Path]:
    """(body file, rendered guide file) of one round."""
    try:
        return ROUND_PATHS[runde]
    except KeyError as exc:
        raise GuideError(f"round must be one of {sorted(ROUND_PATHS)}") from exc


def load_anchors(path: Path = ANCHORS) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def load_strikes(path: Path = STRIKES) -> list[str]:
    """The struck anchor names (empty if the defect scan has not struck any)."""
    if not path.exists():
        return []
    names = json.loads(path.read_text(encoding="utf-8")).get("struck", [])
    if not isinstance(names, list) or len(names) > MAX_STRUCK:
        raise GuideError(f"at most {MAX_STRUCK} anchors can be struck")
    return [str(n) for n in names]


def description(row: Mapping[str, Any]) -> str:
    text = str(row["why"]).strip()
    if text.startswith("v1 fixed"):
        try:
            return FIXED_WHY[str(row["card"])]
        except KeyError as exc:
            raise GuideError(f"anchor {row['card']!r} has no function description") from exc
    return text


def anchor_tables(
    anchors: Mapping[str, Any], exclude: Iterable[str] = (), struck: Iterable[str] = ()
) -> str:
    """Markdown tables per group and criterion; cards in ``exclude`` or ``struck`` are left out."""
    out_names = {n.casefold() for n in (*exclude, *struck)}
    parts: list[str] = []
    for group in ("spell", "land"):
        parts.append(f"#### {GROUP_TITLE[group]}\n")
        for crit in CRITERION_ORDER:
            rows = anchors[group].get(crit)
            if not rows:
                continue
            by_value: dict[int, list[str]] = {}
            for r in sorted(rows, key=lambda x: (int(x["value"]), str(x["card"]))):
                if str(r["card"]).casefold() in out_names:
                    continue
                by_value.setdefault(int(r["value"]), []).append(f"{r['card']}: {description(r)}")
            parts.append(f"**{CRITERION_TITLE[crit]}**\n")
            parts.append("| value | reference cards |\n|---|---|")
            parts.extend(f"| {v} | {'; '.join(items)} |" for v, items in sorted(by_value.items()))
            parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def render_guide(
    exclude: Iterable[str] = (),
    struck: Iterable[str] | None = None,
    *,
    body: Path = BODY,
    deck_context: Path = DECK_CONTEXT,
    anchors_path: Path = ANCHORS,
) -> str:
    """The guide text. ``struck=None`` reads the committed strike list."""
    struck_names = load_strikes() if struck is None else list(struck)
    if len(set(struck_names)) > MAX_STRUCK:
        raise GuideError(f"at most {MAX_STRUCK} anchors can be struck")
    text = body.read_text(encoding="utf-8")
    for token in (PLACEHOLDER_DECK, PLACEHOLDER_ANCHORS):
        if text.count(token) != 1:
            raise GuideError(f"the guide body needs the placeholder {token} exactly once")
    tables = anchor_tables(load_anchors(anchors_path), exclude, struck_names)
    return text.replace(PLACEHOLDER_DECK, deck_context.read_text(encoding="utf-8")).replace(
        PLACEHOLDER_ANCHORS, tables
    )


def whole_word_hits(text: str, names: Sequence[str]) -> list[str]:
    """Card names occurring as whole words (case-insensitive), the commander's own name masked.

    An apostrophe counts as a boundary (so "Sol Ring's" and a quoted 'Sol Ring' are hits), and a
    double-faced name ("A // B") is hit when the whole name or one face name occurs."""
    masked = re.sub(re.escape("Chulane, Teller of Tales"), " ", text, flags=re.IGNORECASE)

    def hit(name: str) -> bool:
        return any(
            re.search(rf"(?<!\w){re.escape(v)}(?!\w)", masked, flags=re.IGNORECASE)
            for v in {name, *(f.strip() for f in name.split(" // "))}
            if v
        )

    return sorted(n for n in set(names) if hit(n))


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--round", default="r0", choices=sorted(ROUND_PATHS))
    ap.add_argument("--check", action="store_true", help="fail if the rendered guide differs")
    args = ap.parse_args(list(argv) if argv is not None else None)
    body, target = round_paths(args.round)
    data = render_guide(body=body).encode("utf-8")
    if args.check:
        if not target.exists() or target.read_bytes() != data:
            print(f"{target.name} is out of date", file=sys.stderr)
            return 1
        print(f"{target.name} is up to date")
        return 0
    target.write_bytes(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
