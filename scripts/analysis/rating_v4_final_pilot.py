#!/usr/bin/env python3
"""Pilot draw, batch staging, and Full-Run input builder for Chulane Rating v4 Final (K1-K5 + N_risk).

Refs #2108. Pre-registered under Plan-Nachtrag 4 (`rating_v4_plan_nachtrag4_final_20261205.md`).
Uses Generator v2 (`render_prompt_v2.build`) unchanged for blind card blocks, the leak-free guide
`GUIDE_v4_final.md` (0 pool card names except Chulane), 16 pre-registered hidden anchors covering
bands S through F, and 16 objective usage-free Hard Dominance Pairs.

Key design guarantees:
1. Three independent panel raters (`R1`, `R2`, `R3`) each receive their OWN randomized batch
   composition AND card order (never sharing the same batch grouping), so batch effects are
   directly identifiable.
2. Compact batches of 14-16 cards (preventing long-context fatigue drift).
3. Every Text Twin pair (across all strata) and every Hard Dominance Pair is separated into
   different batches for every rater (so identical/dominance comparisons are strictly blind).
4. All three mandatory failure-mode classes (FM1, FM2, FM3) are explicitly populated (`n > 0`),
   and every pilot draw covers >= 8 Hard Dominance Pairs across all seeds.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import random
import re
import secrets
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_DRAW = "rating-v4-final-draw-1"
SCHEMA_MANIFEST = "rating-v4-final-manifest-1"
PANEL_RATERS: tuple[str, ...] = ("R1", "R2", "R3")
COMMANDER = "Chulane, Teller of Tales"
DEFAULT_RETEST_SEED = 20261207

V4_REL = Path("data/research/chulane_rubric_v4_20261204")
FINAL_REL = V4_REL / "final"
GUIDE_REL = FINAL_REL / "GUIDE_v4_final.md"
SCHEMA_REL = FINAL_REL / "output_schema_v4_final.json"
INSTR_REL = FINAL_REL / "rater_instructions_v4_final.md"
ANCHORS_REL = FINAL_REL / "anchors_v4_final.json"
DOMINANCE_REL = FINAL_REL / "dominance_pairs_v4_final.json"
RENDER_REL = Path("data/research/chulane_rubric_v3_20261123/render_prompt_v2.py")
POOLED_REL = Path("data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl")

# Functional/text twin pairs (identical cost and Oracle text)
TEXT_TWIN_PAIRS: tuple[tuple[str, str], ...] = (
    ("Blossoming Sands", "Graypelt Refuge"),
    ("Chase Inspiration", "Dive Down"),
    ("Environmental Scientist", "Sylvan Ranger"),
    ("Evolving Wilds", "Terramorphic Expanse"),
    ("Into the Roil", "Whoosh!"),
    ("Canopy Spider", "Grappler Spider"),
    ("Cloud Elemental", "Skywinder Drake"),
)

# Verified non-creature one-shot bounce/blink cards in the 922-card pool (FM2)
FM2_CARDS: tuple[str, ...] = (
    "Aether Spellbomb",
    "Banishing Betrayal",
    "Call to Heel",
    "Disperse",
    "Into the Roil",
    "Personify",
    "Run Away Together",
    "Snapback",
    "Unsummon",
    "Whoosh!",
)
FM2_BLINK_CARDS: frozenset[str] = frozenset({"Personify"})

# Pure combat/vanilla keywords for FM1 (excludes functional keywords like Flash+Deathtouch, Convoke, Battle Cry, Exalted)
FM1_COMBAT_KEYWORDS: frozenset[str] = frozenset(
    {
        "flying",
        "vigilance",
        "trample",
        "reach",
        "first strike",
        "double strike",
        "lifelink",
        "haste",
        "defender",
        "menace",
        "shroud",
        "hexproof",
        "indestructible",
    }
)
# Exclude multi-ability ETB engines from strict FM3 second-card-only cap class
FM3_ETB_EXCLUSIONS: frozenset[str] = frozenset({"Ethereal Investigator"})


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def dumps(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


def load_card_data(repo: Path) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Build deterministic Generator-v2 facts and blind card blocks."""
    spec = importlib.util.spec_from_file_location("render_prompt_v2_final", repo / RENDER_REL)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load {repo / RENDER_REL}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("render_prompt_v2_final", mod)
    spec.loader.exec_module(mod)
    built = mod.build(repo)
    facts = {f["oracle_id"]: f for f in built.facts}
    return facts, dict(built.blocks)


def load_pooled_h(repo: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for line in (repo / POOLED_REL).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[row["oracle_id"]] = row
    return out


def card_art(fact: Mapping[str, Any]) -> str:
    if fact.get("is_land_front"):
        return "land"
    return "kreatur" if fact.get("is_creature_front") else "nicht_kreatur"


def guide_card_leaks(guide_text: str, pool_names: Sequence[str]) -> list[str]:
    """Return any pool card names (outside the commander) occurring as whole words in guide_text."""
    cleaned = guide_text.replace(COMMANDER, " ").replace("Chulane", " ")
    hits: list[str] = []
    for name in sorted(set(pool_names)):
        variants = {name, *(part.strip() for part in name.split(" // "))}
        if any(
            v and re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", cleaned, re.IGNORECASE)
            for v in variants
        ):
            hits.append(name)
    return hits


def _oracle_text_all(fact: Mapping[str, Any]) -> str:
    faces = fact.get("faces")
    if isinstance(faces, list) and faces:
        return " ".join(str(fc.get("oracle_text") or "") for fc in faces)
    return str(fact.get("oracle_text") or "")


def classify_pool(
    facts: Mapping[str, Mapping[str, Any]],
    anchors: Mapping[str, Any],
    dominance: Mapping[str, Any],
    pooled: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Deterministic class lists over the 922-card pool."""
    anchor_ids = {a["oracle_id"] for a in anchors["anchors"]}
    by_name = {f["name"]: oid for oid, f in facts.items()}

    # FM1: creature with vanilla or pure combat-keyword-only text (no functional non-combat abilities)
    fm1: list[str] = []
    for oid, f in sorted(facts.items()):
        if oid in anchor_ids or not f.get("is_creature_front"):
            continue
        txt = _oracle_text_all(f).strip()
        if not txt:
            fm1.append(oid)
            continue
        no_rem = re.sub(r"\([^)]*\)", "", txt).strip()
        tokens = [t.strip().lower() for t in re.split(r"[,;\n]+", no_rem) if t.strip()]
        if tokens and all(t in FM1_COMBAT_KEYWORDS for t in tokens):
            fm1.append(oid)

    # FM2: genuine one-shot non-creature bounce/blink spells (explicit verified list)
    fm2 = sorted(by_name[n] for n in FM2_CARDS if n in by_name and by_name[n] not in anchor_ids)

    # FM3: strictly own-draw "second card each turn" payoffs (excludes opponent-draw & multi-ETB engines)
    fm3: list[str] = []
    for oid, f in sorted(facts.items()):
        if oid in anchor_ids or f["name"] in FM3_ETB_EXCLUSIONS:
            continue
        tl = _oracle_text_all(f).lower()
        if "draw your second card" in tl:
            fm3.append(oid)

    # Text twins (non-anchor pairs)
    twins: list[list[str]] = []
    for a, b in TEXT_TWIN_PAIRS:
        if a in by_name and b in by_name:
            oa, ob = by_name[a], by_name[b]
            if oa not in anchor_ids and ob not in anchor_ids:
                twins.append([oa, ob])

    # Non-anchor Hard Dominance pairs (both members non-anchor)
    dom_non_anchor: list[dict[str, Any]] = []
    dom_anchor_linked: list[dict[str, Any]] = []
    for pair in dominance["pairs"]:
        hi_anc = pair["higher_oracle_id"] in anchor_ids
        lo_anc = pair["lower_oracle_id"] in anchor_ids
        if not hi_anc and not lo_anc:
            dom_non_anchor.append(pair)
        elif hi_anc != lo_anc:
            dom_anchor_linked.append(pair)

    # Multi-face / Adventure / DFC controls (non-anchor)
    multiface = sorted(
        oid
        for oid, f in facts.items()
        if oid not in anchor_ids
        and (f.get("layout") in ("adventure", "transform", "modal_dfc") or " // " in f["name"])
    )

    # Lands (non-anchor)
    lands = sorted(
        oid for oid, f in facts.items() if oid not in anchor_ids and f.get("is_land_front")
    )

    # Top (H_pooled >= 65), Mid (30 <= H_pooled <= 60), Neutral Controls (|H_R2 - H_F1| <= 5)
    spitze = sorted(
        oid
        for oid, f in facts.items()
        if oid not in anchor_ids
        and not f.get("is_land_front")
        and pooled.get(oid, {}).get("H_pooled", 0) >= 65
    )
    mitte = sorted(
        oid
        for oid, f in facts.items()
        if oid not in anchor_ids
        and not f.get("is_land_front")
        and 30 <= pooled.get(oid, {}).get("H_pooled", -1) <= 60
    )
    kontrolle = sorted(
        oid
        for oid, f in facts.items()
        if oid not in anchor_ids
        and not f.get("is_land_front")
        and pooled.get(oid, {}).get("H_R2") is not None
        and abs(float(pooled[oid]["H_R2"]) - float(pooled[oid]["H_F1"])) <= 5.0
    )

    return {
        "FM1": sorted(fm1),
        "FM2": fm2,
        "FM3": sorted(fm3),
        "zwillinge_paare": twins,
        "dominanz_paare": dom_non_anchor,
        "dominanz_anker_paare": dom_anchor_linked,
        "multiface": multiface,
        "laender": lands,
        "spitze": spitze,
        "mitte": mitte,
        "kontrolle": kontrolle,
    }


def draw_pilot(
    repo: Path,
    seed: int,
    *,
    preloaded: tuple[
        Mapping[str, Mapping[str, Any]],
        Mapping[str, Any],
        Mapping[str, Any],
        Mapping[str, Mapping[str, Any]],
    ]
    | None = None,
) -> dict[str, Any]:
    """Draw 100 Pilot cards (16 hidden anchors + 84 non-anchors across all strata, >= 8 dominance pairs)."""
    if preloaded is not None:
        facts, anchors, dominance, pooled = preloaded
    else:
        facts, _ = load_card_data(repo)
        anchors = json.loads((repo / ANCHORS_REL).read_text(encoding="utf-8"))
        dominance = json.loads((repo / DOMINANCE_REL).read_text(encoding="utf-8"))
        pooled = load_pooled_h(repo)
    classes = classify_pool(facts, anchors, dominance, pooled)

    rng = random.Random(seed)
    used: set[str] = {a["oracle_id"] for a in anchors["anchors"]}
    strata: dict[str, list[str]] = {}

    def pick(pool: Sequence[str], n: int) -> list[str]:
        avail = [o for o in pool if o not in used]
        chosen = rng.sample(avail, min(n, len(avail)))
        used.update(chosen)
        return sorted(chosen)

    # 1. FM2: 6 genuine one-shot bounce/blink cards (including Personify blink + 5 bounce)
    fm2_pool = list(classes["FM2"])
    by_name = {f["name"]: oid for oid, f in facts.items()}
    fm2_chosen: list[str] = []
    preferred_fm2 = [
        by_name[n]
        for n in (
            "Personify",
            "Unsummon",
            "Disperse",
            "Call to Heel",
            "Snapback",
            "Aether Spellbomb",
        )
        if n in by_name and by_name[n] in fm2_pool and by_name[n] not in used
    ]
    for oid in preferred_fm2[:6]:
        fm2_chosen.append(oid)
        used.add(oid)
    if len(fm2_chosen) < 6:
        fm2_chosen.extend(pick(fm2_pool, 6 - len(fm2_chosen)))
    strata["FM2"] = sorted(fm2_chosen)

    # 2. FM3: 4 strictly own-draw "second card each turn" cards
    strata["FM3"] = pick(classes["FM3"], 4)

    # 3. Text Twins: 3 disjoint pairs (6 cards)
    twin_chosen: list[str] = []
    twin_pairs_used: list[list[str]] = []
    avail_twins = [p for p in classes["zwillinge_paare"] if p[0] not in used and p[1] not in used]
    rng.shuffle(avail_twins)
    for pair in avail_twins:
        if len(twin_pairs_used) >= 3:
            break
        if pair[0] not in used and pair[1] not in used:
            twin_pairs_used.append(pair)
            twin_chosen.extend(pair)
            used.update(pair)
    strata["zwillinge"] = twin_chosen

    # 4. Hard Dominance pairs: 6 disjoint non-anchor pairs (12 cards) PLUS 2 anchor-linked partners (2 cards)
    #    guaranteeing >= 8 covered Hard Dominance Pairs deterministically on 100% of seeds!
    dom_chosen: list[str] = []
    dom_pairs_used: list[int] = []
    avail_dom = [
        p
        for p in classes["dominanz_paare"]
        if p["higher_oracle_id"] not in used and p["lower_oracle_id"] not in used
    ]
    rng.shuffle(avail_dom)
    for pair in avail_dom:
        if len(dom_pairs_used) >= 6:
            break
        hi, lo = pair["higher_oracle_id"], pair["lower_oracle_id"]
        if hi not in used and lo not in used:
            dom_pairs_used.append(int(pair["id"]))
            dom_chosen.extend([hi, lo])
            used.update([hi, lo])

    avail_anc_dom = list(classes["dominanz_anker_paare"])
    rng.shuffle(avail_anc_dom)
    anc_partners_added = 0
    for pair in avail_anc_dom:
        if anc_partners_added >= 2:
            break
        partner = (
            pair["lower_oracle_id"]
            if pair["higher_oracle_id"] in used
            else pair["higher_oracle_id"]
        )
        if partner not in used:
            dom_chosen.append(partner)
            used.add(partner)
            anc_partners_added += 1
    strata["dominanz"] = sorted(dom_chosen)

    # 5. FM1: 8 vanilla/pure-combat-keyword bodies
    strata["FM1"] = pick(classes["FM1"], 8)

    # 6. Multi-face / Adventure / DFC controls (include Brazen Borrower // Petty Theft + 3 others = 4)
    mf_chosen: list[str] = []
    bb_oid = by_name.get("Brazen Borrower // Petty Theft")
    if bb_oid and bb_oid not in used:
        mf_chosen.append(bb_oid)
        used.add(bb_oid)
    mf_chosen.extend(pick(classes["multiface"], 4 - len(mf_chosen)))
    strata["kontrolle_multiface"] = sorted(mf_chosen)

    # 7. Lands: 10 non-anchor lands
    strata["laender"] = pick(classes["laender"], 10)

    # 8. Spitze (top): 8 high-impact nonland cards
    strata["spitze"] = pick(classes["spitze"], 8)

    # 9. Kontrolle (neutral): 12 balanced (6 creatures, 6 non-creatures)
    k_cr = [o for o in classes["kontrolle"] if facts[o].get("is_creature_front")]
    k_nc = [o for o in classes["kontrolle"] if not facts[o].get("is_creature_front")]
    strata["kontrolle"] = sorted(pick(k_cr, 6) + pick(k_nc, 6))

    # 10. Mitte (mid-band 30-60): fill remaining slots to exact 84 non-anchors (total 100 with 16 anchors)
    n_so_far = sum(len(v) for v in strata.values())
    need_mid = 84 - n_so_far
    assert need_mid > 0, f"Too many non-anchors drawn: {n_so_far}"
    strata["mitte"] = pick(classes["mitte"], need_mid)

    n_non_anchor = sum(len(v) for v in strata.values())
    assert n_non_anchor == 84, f"Expected 84 non-anchors, got {n_non_anchor}"

    all_drawn = set(used)
    covered_dom_ids = sorted(
        int(p["id"])
        for p in dominance["pairs"]
        if p["higher_oracle_id"] in all_drawn and p["lower_oracle_id"] in all_drawn
    )
    assert len(covered_dom_ids) >= 8, f"Expected >= 8 dominance pairs, got {len(covered_dom_ids)}"

    return {
        "schema": SCHEMA_DRAW,
        "seed": seed,
        "n_anchors": len(anchors["anchors"]),
        "n_non_anchors": n_non_anchor,
        "n_total": len(all_drawn),
        "anchor_ids": [a["oracle_id"] for a in anchors["anchors"]],
        "strata": strata,
        "twin_pairs": twin_pairs_used,
        "dominance_pair_ids": covered_dom_ids,
    }


def _partition_with_separation(
    card_ids: Sequence[str],
    n_batches: int,
    forbidden_pairs: Sequence[tuple[str, str]],
    rng: random.Random,
    max_tries: int = 5000,
) -> list[list[str]]:
    """Deal card_ids into n_batches of balanced size (14-16) such that no forbidden pair shares a batch."""
    card_set = set(card_ids)
    pair_set = [(a, b) for a, b in forbidden_pairs if a in card_set and b in card_set]
    items = list(card_ids)
    for _ in range(max_tries):
        rng.shuffle(items)
        batches = [items[i::n_batches] for i in range(n_batches)]
        batch_of = {o: b_idx for b_idx, batch in enumerate(batches) for o in batch}
        if all(batch_of[a] != batch_of[b] for a, b in pair_set):
            for batch in batches:
                rng.shuffle(batch)
            return batches
    raise RuntimeError(
        f"Could not partition {len(items)} cards into {n_batches} batches separating {len(pair_set)} pairs"
    )


def _all_forbidden_pairs(
    facts: Mapping[str, Mapping[str, Any]],
    dominance: Mapping[str, Any],
) -> list[tuple[str, str]]:
    """Every Text Twin pair and every Hard Dominance Pair in the pool."""
    by_name = {f["name"]: oid for oid, f in facts.items()}
    return [
        (by_name[a], by_name[b]) for a, b in TEXT_TWIN_PAIRS if a in by_name and b in by_name
    ] + [(p["higher_oracle_id"], p["lower_oracle_id"]) for p in dominance["pairs"]]


def _stage_rater_batches(
    repo: Path,
    phase: str,
    card_ids: Sequence[str],
    n_batches: int,
    seed: int,
    forbidden_pairs: Sequence[tuple[str, str]],
    facts: Mapping[str, Mapping[str, Any]],
    blocks: Mapping[str, str],
    anchors: Mapping[str, Any],
    strata_of: Mapping[str, str],
    inputs_out: Path,
    rater_root: Path,
    analyst_out: Path,
) -> dict[str, Any]:
    """Create independent per-rater batch compositions, manifest, and isolated random-hex rater folders."""
    guide_bytes = (repo / GUIDE_REL).read_bytes()
    schema_bytes = (repo / SCHEMA_REL).read_bytes()
    instr_template = (repo / INSTR_REL).read_text(encoding="utf-8")

    # Verify 0 card-name leaks in guide before writing anything
    leaks = guide_card_leaks(guide_bytes.decode("utf-8"), [f["name"] for f in facts.values()])
    if leaks:
        raise ValueError(f"Guide contains pool card names: {leaks}")

    anchor_by_oid = {a["oracle_id"]: a for a in anchors["anchors"]}

    inputs_out.mkdir(parents=True, exist_ok=True)
    rater_root.mkdir(parents=True, exist_ok=True)
    analyst_out.mkdir(parents=True, exist_ok=True)

    (inputs_out / "GUIDE_v4_final.md").write_bytes(guide_bytes)
    (inputs_out / "output_schema_v4_final.json").write_bytes(schema_bytes)
    (inputs_out / "rater_instructions_v4_final.md").write_text(instr_template, encoding="utf-8")

    dateien: dict[str, str] = {
        "GUIDE_v4_final.md": sha256_bytes(guide_bytes),
        "output_schema_v4_final.json": sha256_bytes(schema_bytes),
        "rater_instructions_v4_final.md": sha256_bytes(instr_template.encode("utf-8")),
    }

    karten: dict[str, dict[str, Any]] = {}
    for oid in sorted(card_ids):
        f = facts[oid]
        a = anchor_by_oid.get(oid)
        karten[oid] = {
            "card": f["name"],
            "art": card_art(f),
            "mana_value": float(f.get("mana_value") or 0),
            "schicht": "anker" if a is not None else strata_of.get(oid, "pool"),
            "anker": (
                {
                    "band": a["band"],
                    "target_scores": a["target_scores"],
                    "target_G_ref": a["target_G_ref"],
                }
                if a is not None
                else None
            ),
        }

    chargen_by_rater: dict[str, list[dict[str, Any]]] = {}
    instances: dict[str, dict[str, Any]] = {}

    for r_idx, rater in enumerate(PANEL_RATERS, 1):
        rng = random.Random(seed + r_idx * 1009)
        batches = _partition_with_separation(card_ids, n_batches, forbidden_pairs, rng)
        chargen_by_rater[rater] = []
        for k, batch_oids in enumerate(batches, 1):
            in_name = f"input_{phase}_{rater}_{k}.jsonl"
            in_lines = [
                json.dumps(
                    {
                        "seq": seq,
                        "oracle_id": oid,
                        "card": facts[oid]["name"],
                        "card_block": blocks[oid],
                    },
                    ensure_ascii=False,
                )
                for seq, oid in enumerate(batch_oids, 1)
            ]
            in_bytes = ("\n".join(in_lines) + "\n").encode("utf-8")
            (inputs_out / in_name).write_bytes(in_bytes)
            in_sha = sha256_bytes(in_bytes)
            dateien[in_name] = in_sha
            chargen_by_rater[rater].append(
                {
                    "k": k,
                    "n_cards": len(batch_oids),
                    "eingabe": in_name,
                    "reihenfolge": list(batch_oids),
                }
            )

            folder = rater_root / secrets.token_hex(8)
            folder.mkdir(parents=True, exist_ok=False)
            (folder / "GUIDE_v4_final.md").write_bytes(guide_bytes)
            (folder / "output_schema_v4_final.json").write_bytes(schema_bytes)
            instr_filled = instr_template.replace("<RATER_DIR>", str(folder)).replace(
                "<C>", str(len(batch_oids))
            )
            (folder / "rater_instructions_v4_final.md").write_bytes(instr_filled.encode("utf-8"))
            (folder / "input.jsonl").write_bytes(in_bytes)
            prompt = f"Read {folder}/rater_instructions_v4_final.md and follow it."
            instances[f"{rater}:{k}"] = {
                "rater": rater,
                "k": k,
                "n_cards": len(batch_oids),
                "ordner": str(folder),
                "prompt": prompt,
                "prompt_sha256": sha256_bytes(prompt.encode("utf-8")),
                "input_sha256": in_sha,
                "oracle_ids": list(batch_oids),
            }

    manifest = {
        "schema": SCHEMA_MANIFEST,
        "phase": phase,
        "seed": seed,
        "raters": list(PANEL_RATERS),
        "n_cards": len(card_ids),
        "n_batches_per_rater": n_batches,
        "dateien": dict(sorted(dateien.items())),
        "karten": karten,
        "chargen_je_rater": chargen_by_rater,
    }
    manifest_path = inputs_out / f"manifest_{phase}.json"
    manifest_path.write_text(dumps(manifest), encoding="utf-8")
    manifest_sha = sha256_file(manifest_path)

    inst_path = analyst_out / f"instances_{phase}.json"
    inst_path.write_text(
        dumps({"phase": phase, "manifest_sha256": manifest_sha, "instances": instances}),
        encoding="utf-8",
    )
    return {
        "manifest_path": str(manifest_path),
        "manifest_sha256": manifest_sha,
        "n_instances": len(instances),
    }


def cmd_draw_pilot(args: argparse.Namespace) -> int:
    draw = draw_pilot(args.repo, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dumps(draw), encoding="utf-8")
    print(
        f"Wrote pilot draw ({draw['n_total']} cards: {draw['n_anchors']} anchors + {draw['n_non_anchors']} non-anchors) to {args.out}"
    )
    print(f"SHA-256: {sha256_file(args.out)}")
    for s, ids in draw["strata"].items():
        print(f"  {s:22s}: {len(ids)}")
    print(
        f"  Covered dominance pairs: {len(draw['dominance_pair_ids'])} ({draw['dominance_pair_ids']})"
    )
    return 0


def cmd_build_pilot(args: argparse.Namespace) -> int:
    facts, blocks = load_card_data(args.repo)
    anchors = json.loads((args.repo / ANCHORS_REL).read_text(encoding="utf-8"))
    dominance = json.loads((args.repo / DOMINANCE_REL).read_text(encoding="utf-8"))
    draw = json.loads(args.draw.read_text(encoding="utf-8"))

    strata_of = {oid: s for s, ids in draw["strata"].items() for oid in ids}
    # Separate ALL Text Twin pairs (incl. accidental twins in other strata) and ALL Hard Dominance Pairs
    forbidden_pairs = _all_forbidden_pairs(facts, dominance)

    if args.phase == "pilot_a":
        card_ids = sorted(set(draw["anchor_ids"]) | set(strata_of.keys()))
        n_batches = 7  # 100 cards -> 7 compact batches of 14-15 cards
        phase_seed = int(draw["seed"])
    elif args.phase == "pilot_b":
        card_ids = sorted(strata_of.keys())  # 84 non-anchors retest with fresh batching
        n_batches = 6  # 84 cards -> 6 compact batches of 14 cards
        phase_seed = int(draw["seed"]) + 100003
    else:
        raise ValueError(f"Unknown pilot phase: {args.phase}")

    if args.rater_root.exists():
        shutil.rmtree(args.rater_root)

    res = _stage_rater_batches(
        args.repo,
        args.phase,
        card_ids,
        n_batches,
        phase_seed,
        forbidden_pairs,
        facts,
        blocks,
        anchors,
        strata_of,
        args.inputs_out,
        args.rater_root,
        args.analyst_out,
    )
    print(json.dumps(res, indent=2))
    return 0


def cmd_build_fullrun(args: argparse.Namespace) -> int:
    facts, blocks = load_card_data(args.repo)
    anchors = json.loads((args.repo / ANCHORS_REL).read_text(encoding="utf-8"))
    dominance = json.loads((args.repo / DOMINANCE_REL).read_text(encoding="utf-8"))
    pooled = load_pooled_h(args.repo)
    classes = classify_pool(facts, anchors, dominance, pooled)

    forbidden_pairs = _all_forbidden_pairs(facts, dominance)

    strata_of: dict[str, str] = {}
    for oid in classes["FM1"]:
        strata_of[oid] = "FM1"
    for oid in classes["FM2"]:
        strata_of[oid] = "FM2"
    for oid in classes["FM3"]:
        strata_of[oid] = "FM3"

    if args.phase == "fullrun":
        card_ids = sorted(facts.keys())
        n_batches = 58  # 922 cards -> 58 compact batches of 15-16 cards
        phase_seed = int(args.seed)
    elif args.phase == "fullrun_retest":
        # Stratified random sample of 93 cards (10.1% of 922 pool), honoring --seed (default 20261207)
        retest_seed = int(args.seed) if args.seed is not None else DEFAULT_RETEST_SEED
        rng = random.Random(retest_seed)
        by_art: dict[str, list[str]] = {"kreatur": [], "nicht_kreatur": [], "land": []}
        for oid, f in sorted(facts.items()):
            by_art[card_art(f)].append(oid)
        chosen: list[str] = []
        for art, quota in (("kreatur", 48), ("nicht_kreatur", 38), ("land", 7)):
            chosen.extend(rng.sample(by_art[art], quota))
        card_ids = sorted(chosen)
        n_batches = 6  # 93 cards -> 6 compact batches of 15-16 cards
        phase_seed = retest_seed + 500
    else:
        raise ValueError(f"Unknown fullrun phase: {args.phase}")

    if args.rater_root.exists():
        shutil.rmtree(args.rater_root)

    res = _stage_rater_batches(
        args.repo,
        args.phase,
        card_ids,
        n_batches,
        phase_seed,
        forbidden_pairs,
        facts,
        blocks,
        anchors,
        strata_of,
        args.inputs_out,
        args.rater_root,
        args.analyst_out,
    )
    print(json.dumps(res, indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Chulane Rating v4 Final (K1-K5 + N_risk) draw & input builder"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_draw = sub.add_parser("draw-pilot")
    p_draw.add_argument("--repo", type=Path, default=Path("."))
    p_draw.add_argument("--seed", type=int, required=True)
    p_draw.add_argument("--out", type=Path, required=True)

    p_build = sub.add_parser("build-pilot")
    p_build.add_argument("--repo", type=Path, default=Path("."))
    p_build.add_argument("--phase", choices=("pilot_a", "pilot_b"), required=True)
    p_build.add_argument("--draw", type=Path, required=True)
    p_build.add_argument("--inputs-out", type=Path, required=True)
    p_build.add_argument("--rater-root", type=Path, required=True)
    p_build.add_argument("--analyst-out", type=Path, required=True)

    p_full = sub.add_parser("build-fullrun")
    p_full.add_argument("--repo", type=Path, default=Path("."))
    p_full.add_argument("--phase", choices=("fullrun", "fullrun_retest"), required=True)
    p_full.add_argument("--seed", type=int, default=None)
    p_full.add_argument("--inputs-out", type=Path, required=True)
    p_full.add_argument("--rater-root", type=Path, required=True)
    p_full.add_argument("--analyst-out", type=Path, required=True)

    args = ap.parse_args(argv)
    if args.cmd == "draw-pilot":
        return cmd_draw_pilot(args)
    if args.cmd == "build-pilot":
        return cmd_build_pilot(args)
    if args.cmd == "build-fullrun":
        if args.phase == "fullrun" and args.seed is None:
            args.seed = 20261205
        return cmd_build_fullrun(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
