#!/usr/bin/env python3
"""Inputs of the v4 PILOT of H (Chulane, Refs #2108): manifest, blind input files, chunk guides and
rater folders for ONE phase (``pilot_a`` or ``pilot_b``). The script decides no rule, no threshold
and no guide text; it only deals the fixed cards of the seeded draw and the fixed anchor draw into
chunks, as laid down in the plan, and writes what ``rating_v4_eval.py`` reads.

Inputs: the draw ``rating-v4-pilot-draw-1`` (written once by ``select_pilot_v4.py draw``), the anchor
file ``anchors_v4.json``, the card facts and card blocks of ``render_prompt_v2.build``, and the guide
kit of ``build_guide_v4.py`` (``render_guide(exclude, struck)``, the instructions template, the
schema path).

Writes (``--inputs-out``): ``v4_manifest_<phase>.json`` (contract: ``rating_v4_eval.py``, module
docstring), ``v4_input_<phase>_<k>_<R>.jsonl`` for R in A, B, C (and X with ``--with-x``) and k in
1..6, ``v4_guide_<phase>_<k>.md`` (the guide without this chunk's anchor cards), and copies of the
base guide ``GUIDE_v4.md``, ``v4_rater_instructions.md`` (template) and ``output_schema_v4.json``.
Writes (``--rater-root``): per rater and chunk one folder with an unguessable name that holds ONLY
the chunk guide (as ``GUIDE_v4.md``), the filled ``v4_rater_instructions.md``,
``output_schema_v4.json`` and the rater's input (as ``v4_input.jsonl``). Writes (``--analyst-out``,
never inside a rater folder): ``instances_<phase>.json`` and ``prompts_<phase>.txt``.

Fixed rules (none is a command-line option): the anchor draw uses ``random.Random(20261128)``; the
chunk composition uses ``random.Random(S)`` for pilot_a and ``random.Random(S + 100)`` for pilot_b
with S the seed of the draw; the order of rater R in the chunk uses ``random.Random(comp + idx)``
with idx A=1, B=2, C=3, X=4, one generator per rater, used chunk 1 to 6 in turn. Two runs write
byte-identical manifest and input files; only the folder names (``secrets.token_hex``) differ.

Usage:
  python3 scripts/analysis/rating_v4_inputs.py build --phase pilot_a --draw DRAW.json --repo . \\
      --inputs-out DIR --rater-root DIR --analyst-out DIR [--with-x] [--struck FILE] [--round r1]

``--round r1`` renders the guide from the revised body (``guide_v4_body_r1.md``) and writes
``"runde": "r1"`` into the manifest; the manifest of round ``r0`` carries no ``runde`` key (its bytes are
those of the first pilot). Everything else (anchors, composition, orders) follows the draw's seed.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.util
import json
import random
import re
import secrets
import shutil
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rating_v4_eval as ev  # constants of the manifest contract

SCHEMA_DRAW = "rating-v4-pilot-draw-1"
SCHEMA_MANIFEST = ev.SCHEMA_MANIFEST
SCHEMA_INSTANCES = "rating-v4-instances-1"
PHASES = ev.PHASES
ROUNDS = ("r0", "r1", "r2")  # r0 = the first pilot; r1, r2 = adjustment rounds (Nachtrag 2)
ANCHOR_SEED = 20261128  # the anchor draw, independent of the commit seed
COMPOSITION_OFFSET = {"pilot_a": 0, "pilot_b": 100}
RATER_INDEX = {"A": 1, "B": 2, "C": 3, "X": 4}
N_OLD_SPELLS, N_OLD_LANDS, N_NEW_SPELLS = 3, 2, 5
N_DRAWN = 90
SPELL_SLOTS, LAND_SLOTS = 3, 1  # anchor slots per chunk
EXTRA_PLACEMENTS = 2  # anchors that appear a third time
PLACEMENT_TRIES = 10000
COMMANDER = "Chulane, Teller of Tales"

V4_REL = Path("data/research/chulane_rubric_v4_20261204")
ANCHORS_REL = V4_REL / "anchors_v4.json"
GUIDE_MODULE_REL = V4_REL / "scripts" / "build_guide_v4.py"
RENDER_MODULE_REL = Path("data/research/chulane_rubric_v3_20261123/render_prompt_v2.py")

BASE_GUIDE = "GUIDE_v4.md"
INSTRUCTIONS = "v4_rater_instructions.md"
SCHEMA = "output_schema_v4.json"
RATER_INPUT = "v4_input.jsonl"
PLACEHOLDER_DIR = "<RATER_DIR>"
START_PROMPT = "Read <RATER_DIR>/v4_rater_instructions.md and follow it."
RATER_OUTPUT = "v4_output.jsonl"  # neutral name inside a rater folder; the analyst files it under ev.output_name

GuideRenderer = Callable[..., str]


@dataclass(frozen=True)
class CardData:
    """Facts by oracle_id (name, is_land_front, is_creature_front) and card blocks by oracle_id."""

    facts: Mapping[str, Mapping[str, Any]]
    blocks: Mapping[str, str]


@dataclass(frozen=True)
class GuideKit:
    render: GuideRenderer
    instructions_template: Path
    schema_path: Path


# ---------------------------------------------------------------- loaders (lazy, injectable)


def _module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


def load_card_data(repo: Path) -> CardData:
    """The facts and card blocks of the real pool (``render_prompt_v2.build``)."""
    rp = _module(repo / RENDER_MODULE_REL, "render_prompt_v2_for_v4_inputs")
    built = rp.build(repo)
    return CardData({f["oracle_id"]: f for f in built.facts}, dict(built.blocks))


def load_guide_kit(repo: Path, runde: str = "r0") -> GuideKit:
    """The guide renderer of one round (``r0``: the first pilot's guide, ``r1``: the revised body)."""
    mod = _module(repo / GUIDE_MODULE_REL, "build_guide_v4_for_inputs")
    body = mod.round_paths(runde)[0]
    return GuideKit(
        functools.partial(mod.render_guide, body=body),
        Path(mod.INSTRUCTIONS_TEMPLATE),
        Path(mod.SCHEMA_PATH),
    )


# ---------------------------------------------------------------- pure helpers


def dumps(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1) + "\n"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def name_hits(names: Iterable[str], text: str) -> list[str]:
    """Card names that occur in ``text`` as whole words, ignoring case, so a short name like "Opt"
    does not hit "optional". An apostrophe counts as a boundary ("Sol Ring's" is a hit), and a
    double-faced name ("A // B") is hit when the whole name or one face name occurs."""
    hits = []
    for n in sorted(set(names)):
        variants = {n, *(f.strip() for f in n.split(" // "))}
        if any(
            re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", text, re.IGNORECASE)
            for v in variants
            if v
        ):
            hits.append(n)
    return hits


def read_struck(path: Path) -> list[str]:
    """``{"struck": ["<card name>", ...]}``; at most ``MAX_STRUCK_ANCHORS`` names."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"struck file unreadable: {exc}") from exc
    names = data.get("struck") if isinstance(data, dict) else None
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise ValueError('struck file must be {"struck": ["<card name>", ...]}')
    if len(set(names)) != len(names):
        raise ValueError("struck file names a card twice")
    check_struck_count(names)
    return list(names)


def check_struck_count(names: Sequence[str]) -> None:
    if len(names) > ev.MAX_STRUCK_ANCHORS:
        raise ValueError(
            f"{len(names)} anchors struck: at most {ev.MAX_STRUCK_ANCHORS} may be struck"
        )


# ---------------------------------------------------------------- anchors


def anchor_kinds(anchors: Mapping[str, Any]) -> dict[str, set[str]]:
    """Per card name the set of row kinds over all criteria in the spell and land tables."""
    kinds: dict[str, set[str]] = {}
    for table in ("spell", "land"):
        for rows in anchors[table].values():
            for r in rows:
                kinds.setdefault(r["card"], set()).add(r["kind"])
    return kinds


def anchor_table(anchors: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every anchor card: name, oracle_id, kind (spell or land), satz (neu only if every row is
    v4_consensus, else alt) and its rows. Sorted by oracle_id."""
    kinds = anchor_kinds(anchors)
    out = []
    for name, row in anchors["rows"].items():
        if not kinds.get(name):
            raise ValueError(f"anchor {name}: no row kinds in the anchor tables")
        if row["kind"] not in ("spell", "land"):
            raise ValueError(f"anchor {name}: kind must be spell or land")
        satz = "neu" if kinds[name] == {"v4_consensus"} else "alt"
        out.append(
            {
                "card": name,
                "oracle_id": row["oracle_id"],
                "kind": row["kind"],
                "satz": satz,
                "zeilen": dict(row["rows"]),
            }
        )
    return sorted(out, key=lambda a: a["oracle_id"])


def choose_anchors(anchors: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The ten hidden anchors of both phases: 3 old spells, 2 old lands, 5 new spells, drawn with
    ``random.Random(20261128)`` from the candidate lists sorted by oracle_id (in this order)."""
    table = anchor_table(anchors)
    old_spells = [a for a in table if a["satz"] == "alt" and a["kind"] == "spell"]
    old_lands = [a for a in table if a["satz"] == "alt" and a["kind"] == "land"]
    new_spells = [a for a in table if a["satz"] == "neu" and a["kind"] == "spell"]
    for label, pool, need in (
        ("old spells", old_spells, N_OLD_SPELLS),
        ("old lands", old_lands, N_OLD_LANDS),
        ("new spells", new_spells, N_NEW_SPELLS),
    ):
        if len(pool) < need:
            raise ValueError(f"need {need} {label} among the anchors, found {len(pool)}")
    rng = random.Random(ANCHOR_SEED)
    chosen = (
        rng.sample(old_spells, N_OLD_SPELLS)
        + rng.sample(old_lands, N_OLD_LANDS)
        + rng.sample(new_spells, N_NEW_SPELLS)
    )
    return sorted(chosen, key=lambda a: a["oracle_id"])


# ---------------------------------------------------------------- composition


def read_draw(draw: Mapping[str, Any]) -> dict[str, list[str]]:
    """Strata of the draw in the draw's order; exactly 90 distinct cards."""
    if draw.get("schema") != SCHEMA_DRAW:
        raise ValueError(f"draw schema is not {SCHEMA_DRAW}")
    strata = draw.get("strata")
    if not isinstance(strata, dict) or not strata:
        raise ValueError("draw has no strata")
    if any(s not in ev.SCHICHTEN or s == "anker" for s in strata):
        raise ValueError(f"draw has an unknown stratum: {sorted(strata)}")
    flat = [o for ids in strata.values() for o in ids]
    if len(flat) != N_DRAWN or len(set(flat)) != N_DRAWN:
        raise ValueError(
            f"the draw must hold exactly {N_DRAWN} distinct cards, found {len(flat)} "
            f"({len(set(flat))} distinct)"
        )
    twins = strata.get("zwillinge", [])
    if len(twins) % 2 or len(twins) // 2 > len(ev.TWIN_PAIRS):
        raise ValueError("zwillinge must hold whole pairs, at most three")
    return {s: list(ids) for s, ids in strata.items()}


def deal_plain(strata: Mapping[str, Sequence[str]], rng: random.Random) -> list[list[str]]:
    """Shuffle each stratum (draw order, one rng), deal all cards round-robin over the chunks with
    one running counter."""
    chunks: list[list[str]] = [[] for _ in range(ev.PILOT_CHUNKS)]
    i = 0
    for ids in strata.values():
        group = list(ids)
        rng.shuffle(group)
        for o in group:
            chunks[i % ev.PILOT_CHUNKS].append(o)
            i += 1
    return chunks


def place_anchors(
    spell_ids: Sequence[str], land_ids: Sequence[str], rng: random.Random
) -> list[list[str]]:
    """Per chunk 3 spell and 1 land anchor: each spell anchor twice plus two extra placements of two
    different anchors; each land anchor in three chunks; no anchor twice in one chunk."""
    n = ev.PILOT_CHUNKS
    if len(spell_ids) * 2 + EXTRA_PLACEMENTS != n * SPELL_SLOTS or len(land_ids) != 2:
        raise ValueError("anchor counts do not fit the slots of the chunks")
    spells = sorted(spell_ids)
    placements = spells * 2 + rng.sample(spells, EXTRA_PLACEMENTS)
    per_chunk: list[list[str]] | None = None
    for _ in range(PLACEMENT_TRIES):
        rng.shuffle(placements)
        cand = [placements[c * SPELL_SLOTS : (c + 1) * SPELL_SLOTS] for c in range(n)]
        if all(len(set(group)) == SPELL_SLOTS for group in cand):
            per_chunk = cand
            break
    if per_chunk is None:
        raise ValueError(f"anchor placement failed after {PLACEMENT_TRIES} tries")
    lands = sorted(land_ids)
    first = sorted(rng.sample(range(1, n + 1), n // 2))
    second = [c for c in range(1, n + 1) if c not in first]
    for chunk_no, land in [(c, lands[0]) for c in first] + [(c, lands[1]) for c in second]:
        per_chunk[chunk_no - 1].append(land)
    return per_chunk


def rater_orders(
    chunks: Sequence[Sequence[str]], comp_seed: int, raters: Sequence[str]
) -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    for r in raters:
        rng = random.Random(comp_seed + RATER_INDEX[r])
        perms = []
        for cards in chunks:
            perm = list(cards)
            rng.shuffle(perm)
            perms.append(perm)
        out[r] = perms
    return out


# ---------------------------------------------------------------- build


def card_art(fact: Mapping[str, Any]) -> str:
    if fact["is_land_front"]:
        return "land"
    return "kreatur" if fact["is_creature_front"] else "nicht_kreatur"


def _guide_leaks(names: Iterable[str], text: str) -> list[str]:
    """Card names in a chunk guide outside the commander's name."""
    return name_hits(names, text.replace(COMMANDER, " "))


def _check_dirs(inputs_out: Path, rater_root: Path, analyst_out: Path) -> None:
    rr = rater_root.resolve()
    for other in (inputs_out.resolve(), analyst_out.resolve()):
        if rr == other or rr in other.parents or other in rr.parents:
            raise ValueError(
                f"the rater folder root {rater_root} must not be, hold or lie inside {other}"
            )


def _fill(template: str, folder: Path, n_cards: int) -> str:
    """Only the folder and the card count: a rater is told neither its letter nor its chunk."""
    if PLACEHOLDER_DIR not in template:
        raise ValueError(f"instructions template has no {PLACEHOLDER_DIR} placeholder")
    return template.replace(PLACEHOLDER_DIR, str(folder)).replace("<C>", str(n_cards))


def build_phase(
    phase: str,
    draw: Mapping[str, Any],
    anchors: Mapping[str, Any],
    cards: CardData,
    *,
    inputs_out: Path,
    rater_root: Path,
    analyst_out: Path,
    with_x: bool = False,
    struck: Sequence[str] = (),
    guide_renderer: GuideRenderer | None = None,
    instructions_template: Path | None = None,
    schema_path: Path | None = None,
    repo: Path | None = None,
    token_hex: Callable[[int], str] = secrets.token_hex,
    runde: str = "r0",
) -> dict[str, Any]:
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {PHASES}")
    if runde not in ROUNDS:
        raise ValueError(f"round must be one of {ROUNDS}")
    check_struck_count(struck)
    _check_dirs(inputs_out, rater_root, analyst_out)
    if guide_renderer is None or instructions_template is None or schema_path is None:
        if repo is None:
            raise ValueError("without an injected guide kit the repository path is needed")
        kit = load_guide_kit(repo, runde)
        guide_renderer = guide_renderer or kit.render
        instructions_template = instructions_template or kit.instructions_template
        schema_path = schema_path or kit.schema_path
    raters = (*ev.PANEL, ev.RATER_X) if with_x else tuple(ev.PANEL)

    strata = read_draw(draw)
    table = anchor_table(anchors)
    all_anchor_ids = {a["oracle_id"] for a in table}
    drawn = {o for ids in strata.values() for o in ids}
    if drawn & all_anchor_ids:
        raise ValueError(f"drawn card is an anchor: {sorted(drawn & all_anchor_ids)}")
    hidden = choose_anchors(anchors)
    hidden_ids = {a["oracle_id"] for a in hidden}
    anchor_names = {a["card"] for a in table}
    unknown = sorted(set(struck) - anchor_names)
    if unknown:
        raise ValueError(f"struck names that are no anchor: {unknown}")
    for o in sorted(drawn | hidden_ids):
        if o not in cards.facts:
            raise ValueError(f"no facts row for card {o}")
        if o not in cards.blocks:
            raise ValueError(f"no card block for card {o}")

    seed = draw.get("seed")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("draw has no integer seed")
    comp_seed = seed + COMPOSITION_OFFSET[phase]
    rng = random.Random(comp_seed)
    plain = deal_plain(strata, rng)
    if any(len(c) != N_DRAWN // ev.PILOT_CHUNKS for c in plain):
        raise ValueError("the 90 cards do not split into six chunks of the same size")
    spell_ids = [a["oracle_id"] for a in hidden if a["kind"] == "spell"]
    land_ids = [a["oracle_id"] for a in hidden if a["kind"] == "land"]
    anchor_slots = place_anchors(spell_ids, land_ids, rng)
    chunk_cards = [
        sorted(p) + sorted(a) for p, a in zip(plain, anchor_slots, strict=True)
    ]  # 15 plain, then 4 anchors
    if any(len(c) > ev.MAX_CHUNK_CARDS for c in chunk_cards):
        raise ValueError(f"a chunk holds more than {ev.MAX_CHUNK_CARDS} cards")
    chunk_of = {o: k for k, cs in enumerate(chunk_cards, 1) for o in cs if o not in hidden_ids}
    pairs = {
        i // 2 + 1: strata["zwillinge"][i : i + 2]
        for i in range(0, len(strata.get("zwillinge", [])), 2)
    }
    for p, (x, y) in pairs.items():
        if chunk_of[x] == chunk_of[y]:
            raise ValueError(f"twin pair {p} landed in one chunk")
    orders = rater_orders(chunk_cards, comp_seed, raters)

    # manifest cards
    stratum_of = {o: s for s, ids in strata.items() for o in ids}
    pair_of = {o: p for p, members in pairs.items() for o in members}
    karten: dict[str, dict[str, Any]] = {}
    for o in sorted(drawn):
        fact = cards.facts[o]
        entry: dict[str, Any] = {
            "card": fact["name"],
            "art": card_art(fact),
            "schicht": stratum_of[o],
            "anker": None,
        }
        if o in pair_of:
            entry["paar"] = pair_of[o]
        karten[o] = entry
    struck_set = set(struck)
    for a in hidden:
        fact = cards.facts[a["oracle_id"]]
        art = card_art(fact)
        if fact["name"] != a["card"]:
            raise ValueError(f"anchor {a['card']}: facts name it {fact['name']}")
        if (art == "land") != (a["kind"] == "land"):
            raise ValueError(f"anchor {a['card']}: kind {a['kind']} but facts say {art}")
        anchor: dict[str, Any] = {"satz": a["satz"], "zeilen": a["zeilen"]}
        if a["card"] in struck_set:
            anchor["gestrichen"] = True
        karten[a["oracle_id"]] = {
            "card": a["card"],
            "art": art,
            "schicht": "anker",
            "anker": anchor,
        }

    # files of the input folder
    inputs_out.mkdir(parents=True, exist_ok=True)
    template_text = instructions_template.read_text(encoding="utf-8")
    schema_bytes = schema_path.read_bytes()
    base_guide = guide_renderer((), tuple(struck))
    write_text(inputs_out / BASE_GUIDE, base_guide)
    write_text(inputs_out / INSTRUCTIONS, template_text)
    (inputs_out / SCHEMA).write_bytes(schema_bytes)
    dateien = [BASE_GUIDE, INSTRUCTIONS, SCHEMA]
    chargen = []
    guide_names: dict[int, str] = {}
    input_names: dict[tuple[str, int], str] = {}
    for k, ids in enumerate(chunk_cards, 1):
        own_names = [karten[o]["card"] for o in ids]
        own_anchors = [karten[o]["card"] for o in ids if o in hidden_ids]
        guide = guide_renderer(sorted(own_anchors), tuple(struck))
        leaks = _guide_leaks(own_names, guide)
        if leaks:
            raise ValueError(f"chunk {k}: the chunk guide names cards of its own chunk: {leaks}")
        guide_names[k] = f"v4_guide_{phase}_{k}.md"
        write_text(inputs_out / guide_names[k], guide)
        dateien.append(guide_names[k])
        eingabe = {}
        for r in raters:
            name = f"v4_input_{phase}_{k}_{r}.jsonl"
            lines = [
                json.dumps(
                    {
                        "seq": seq,
                        "oracle_id": o,
                        "card": karten[o]["card"],
                        "card_block": cards.blocks[o],
                    },
                    ensure_ascii=False,
                )
                for seq, o in enumerate(orders[r][k - 1], 1)
            ]
            write_text(inputs_out / name, "\n".join(lines) + "\n")
            eingabe[r] = name
            input_names[(r, k)] = name
            dateien.append(name)
        chargen.append(
            {
                "k": k,
                "karten": ids,
                "reihenfolge": {r: orders[r][k - 1] for r in raters},
                "eingabe": eingabe,
            }
        )
    manifest = {
        "schema": SCHEMA_MANIFEST,
        "phase": phase,
        "dateien": {n: sha256_file(inputs_out / n) for n in sorted(dateien)},
        "karten": karten,
        "chargen": chargen,
    }
    if runde != "r0":
        manifest["runde"] = runde
    manifest_path = inputs_out / f"v4_manifest_{phase}.json"
    write_text(manifest_path, dumps(manifest))
    manifest_sha = sha256_file(manifest_path)

    # rater folders and analyst files
    rater_root.mkdir(parents=True, exist_ok=True)
    analyst_out.mkdir(parents=True, exist_ok=True)
    instances: dict[str, dict[str, Any]] = {}
    prompts = []
    for k, ids in enumerate(chunk_cards, 1):
        for r in raters:
            folder = _new_folder(rater_root, token_hex)
            shutil.copyfile(inputs_out / guide_names[k], folder / BASE_GUIDE)
            write_text(folder / INSTRUCTIONS, _fill(template_text, folder, len(ids)))
            (folder / SCHEMA).write_bytes(schema_bytes)
            shutil.copyfile(inputs_out / input_names[(r, k)], folder / RATER_INPUT)
            prompt = START_PROMPT.replace(PLACEHOLDER_DIR, str(folder))
            instances[ev.inst(r, k)] = {
                "rater": r,
                "k": k,
                "ordner": str(folder),
                "ausgabedatei": str(folder / RATER_OUTPUT),
                "ablage": ev.output_name(r, k),
                "dateien": {p.name: sha256_file(p) for p in sorted(folder.iterdir())},
                "startprompt": prompt,
                "startprompt_sha256": sha256_bytes(prompt.encode("utf-8")),
            }
            prompts.append(prompt)
    write_text(
        analyst_out / f"instances_{phase}.json",
        dumps(
            {
                "schema": SCHEMA_INSTANCES,
                "phase": phase,
                "manifest_sha256": manifest_sha,
                "instanzen": instances,
            }
        ),
    )
    write_text(analyst_out / f"prompts_{phase}.txt", "\n".join(prompts) + "\n")
    counts = Counter(o for ids in chunk_cards for o in ids if o in hidden_ids)
    return {
        "phase": phase,
        "manifest": str(manifest_path),
        "manifest_sha256": manifest_sha,
        "instances": len(instances),
        "anchor_placements": dict(sorted(counts.items())),
    }


def _new_folder(root: Path, token_hex: Callable[[int], str]) -> Path:
    for _ in range(20):
        folder = (root / token_hex(8)).resolve()
        try:
            folder.mkdir(parents=True)
        except FileExistsError:
            continue
        return folder
    raise ValueError("no free folder name after 20 tries")


# ---------------------------------------------------------------- command line


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Inputs of the v4 pilot: manifest, input files, chunk guides, rater folders."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the inputs of one phase")
    b.add_argument("--phase", required=True, choices=PHASES)
    b.add_argument("--draw", type=Path, required=True, help="rating-v4-pilot-draw-1 JSON")
    b.add_argument("--repo", type=Path, required=True)
    b.add_argument("--inputs-out", type=Path, required=True, help="manifest, inputs, chunk guides")
    b.add_argument("--rater-root", type=Path, required=True, help="the rater folders")
    b.add_argument("--analyst-out", type=Path, required=True, help="instances and prompts")
    b.add_argument("--with-x", action="store_true", help="also write the inputs of rater X")
    b.add_argument("--struck", type=Path, help='JSON {"struck": [card names]}, at most three')
    b.add_argument("--round", dest="runde", default="r0", choices=ROUNDS)
    return ap


def main(
    argv: Sequence[str] | None = None,
    card_data: CardData | None = None,
    guide_kit: GuideKit | None = None,
) -> int:
    a = build_parser().parse_args(argv)
    repo = a.repo.resolve()
    draw = json.loads(a.draw.read_text(encoding="utf-8"))
    anchors = json.loads((repo / ANCHORS_REL).read_text(encoding="utf-8"))
    struck = read_struck(a.struck) if a.struck else []
    kit = guide_kit or load_guide_kit(repo, a.runde)
    cards = card_data or load_card_data(repo)
    summary = build_phase(
        a.phase,
        draw,
        anchors,
        cards,
        inputs_out=a.inputs_out,
        rater_root=a.rater_root,
        analyst_out=a.analyst_out,
        with_x=a.with_x,
        struck=struck,
        guide_renderer=kit.render,
        instructions_template=kit.instructions_template,
        schema_path=kit.schema_path,
        runde=a.runde,
    )
    print(f"{summary['manifest_sha256']}  {Path(summary['manifest']).name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
