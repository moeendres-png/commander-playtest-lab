"""Reproducible usage-gap and Archidekt co-occurrence audit (Refs #2248, #2254).

Reads ONLY authorized local repository snapshots (no EDHREC or Archidekt scraping,
no rating mutations, no Studio imports, no private data or raw third-party decklists).

Outputs:
- ``gaps.jsonl``: one JSON object per (quelle, commander, decktyp, bracket, oracle_id, metrik)
  with strict ``null`` for missing values (never ``0``), explicit filters, units,
  reference groups, licensing/access rights, and status (belegt / dünn / fehlt / gesperrt).
- Co-occurrence JSON (N, A, B, AB) computed strictly over the exact same verified,
  deduplicated, plan-filtered 100-card Archidekt lists per (commander, decktyp, bracket).
- Coverage summary JSON per comparison group ordered B4 -> B5 -> B3.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.analysis.option_a_evidence import COMMANDER as CHULANE_NAME
from scripts.analysis.option_a_evidence import rows as extract_deck_rows

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "research"
JUDGMENTS_ZIP = DATA_DIR / "tam-chulane-judgments-20261213" / "research-judgments.zip"

TAM_NAME = "Tam, the Possibility"
BRACKET_ORDER = ("B4", "B5", "B3")
BRACKET_INT = {"B4": 4, "B5": 5, "B3": 3}

DECKTYPES = {
    TAM_NAME: "planeswalker_superfriends",
    CHULANE_NAME: "ramp_landfall_card_advantage_non_combo",
}

# Chulane infinite-combo primary-plan exclusion rules (title/tag + classic Chulane loop shells)
CHULANE_COMBO_TITLE_RE = re.compile(
    r"\b(combo|infinite|cedh|food\s*chain|aluren|storm|loop|earthcraft)\b", re.IGNORECASE
)
CHULANE_PLAN_TITLE_RE = re.compile(
    r"\b(land[ -]?fall|ramp|card\s*draw|card\s*advantage|value|bant\s*value)\b", re.IGNORECASE
)
CHULANE_COMBO_ENGINES = frozenset(
    {
        "Aluren",
        "Food Chain",
        "Intruder Alarm",
        "Cloudstone Curio",
        "Earthcraft",
        "Isochron Scepter",
        "Dramatic Reversal",
        "Hullbreaker Horror",
    }
)
CHULANE_BOUNCE_LOOPERS = frozenset(
    {
        "Shrieking Drake",
        "Whitemane Lion",
        "Kor Skyfisher",
        "Dream Stalker",
        "Mana Breach",
    }
)

# Minimum denominator for status == "belegt" (below this, non-empty cohort is "dünn")
MIN_BELEGT_N = 20

RIGHTS_EDHREC = (
    "EDHREC ToS (2024-08-06): personal/non-commercial use only; automated retrieval "
    "prohibited (sources.py access_status=prohibited). Existing repo snapshot only."
)
RIGHTS_ARCHIDEKT = (
    "Archidekt ToS (2018-09-07): personal use only; automated queries/scripts prohibited "
    "(sources.py access_status=prohibited). Existing repo snapshot only."
)
RIGHTS_PLAYGROUP = (
    "Playgroup.gg Public API OpenAPI states CC BY 4.0 with attribution link (legal review "
    "ungeklärt; sources.py access_status=ok_with_conditions). Authenticated raw games excluded."
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_oracle_lookup(
    oracle_jsonl: Path,
) -> tuple[dict[str, dict], dict[str, str], dict[str, str]]:
    """Return (oracle_by_id, tam_unique_name, chulane_unique_name) from Scryfall oracle_cards JSONL."""
    by_id: dict[str, dict] = {}
    tam_names: dict[str, set[str]] = defaultdict(set)
    chu_names: dict[str, set[str]] = defaultdict(set)
    skip_layouts = {"token", "emblem", "art_series", "reversible_card", "double_faced_token"}
    with oracle_jsonl.open(encoding="utf-8") as handle:
        for line in handle:
            card = json.loads(line)
            oid = card.get("oracle_id")
            if not oid or card.get("layout") in skip_layouts:
                continue
            by_id[oid] = card
            if (card.get("legalities") or {}).get("commander") != "legal":
                continue
            if "paper" not in (card.get("games") or []):
                continue
            ci = set(card.get("color_identity") or [])
            front = (card.get("card_faces") or [{}])[0].get("name")
            if ci <= set("WUBRG"):
                tam_names[card["name"]].add(oid)
                if front:
                    tam_names[front].add(oid)
            if ci <= set("WUG"):
                chu_names[card["name"]].add(oid)
                if front:
                    chu_names[front].add(oid)
    tam_unique = {n: next(iter(ids)) for n, ids in tam_names.items() if len(ids) == 1}
    chu_unique = {n: next(iter(ids)) for n, ids in chu_names.items() if len(ids) == 1}
    return by_id, tam_unique, chu_unique


def _load_candidate_rosters() -> tuple[list[dict], list[dict]]:
    with zipfile.ZipFile(JUDGMENTS_ZIP) as zf:
        tam = [json.loads(ln) for ln in zf.read("tam.jsonl").splitlines()]
        chu = [json.loads(ln) for ln in zf.read("chulane.jsonl").splitlines()]
    return tam, chu


def _is_chulane_ramp_landfall_non_combo(
    deck: dict,
    card_oids: Counter[str],
    card_names: set[str],
    oracle_by_id: dict[str, dict],
) -> tuple[bool, str]:
    """Return (included, reason) for Chulane Ramp/Landfall/Card Advantage non-combo filter."""
    title = str(deck.get("name") or "")
    tags = {str(t) for t in (deck.get("tags") or [])}
    if "Combo" in tags or CHULANE_COMBO_TITLE_RE.search(title):
        return False, "excluded_combo_title_or_tag"
    if (card_names & CHULANE_COMBO_ENGINES) and (card_names & CHULANE_BOUNCE_LOOPERS):
        return False, "excluded_infinite_bounce_shell"
    # Structural or explicit plan verification: title match OR >=23 non-commander creatures + >=6 landfall/land-ramp
    creatures = sum(
        1
        for oid in card_oids
        if "Creature" in (oracle_by_id[oid].get("type_line") or "")
        and oracle_by_id[oid]["name"] != CHULANE_NAME
    )
    landfall_or_land_ramp = sum(
        1
        for oid in card_oids
        if "landfall" in (oracle_by_id[oid].get("oracle_text") or "").lower()
        or (
            "search your library for a" in (oracle_by_id[oid].get("oracle_text") or "").lower()
            and "land" in (oracle_by_id[oid].get("oracle_text") or "").lower()
        )
    )
    if CHULANE_PLAN_TITLE_RE.search(title) or (creatures >= 23 and landfall_or_land_ramp >= 6):
        return True, "verified_ramp_landfall_ca_non_combo"
    return False, "plan_not_evidenced"


def load_verified_archidekt_tam(
    oracle_by_id: dict[str, dict],
    unique_name: dict[str, str],
) -> tuple[dict[str, list[dict]], dict[str, dict[str, int]], str]:
    """Load verified, deduplicated 100-card TAM Planeswalker/Superfriends Archidekt decks per bracket."""
    digest = hashlib.sha256()
    raw_decks: list[dict] = []
    for idx in range(1, 11):
        fpath = DATA_DIR / "tam_evidence_20261211" / f"tam_archidekt_decks_{idx}.json"
        blob = fpath.read_bytes()
        digest.update(blob)
        raw_decks.extend(json.loads(blob)["decks"])

    verified: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    stats: dict[str, dict[str, int]] = {b: Counter() for b in BRACKET_ORDER}
    seen_fp: dict[str, set[str]] = {b: set() for b in BRACKET_ORDER}

    for deck in raw_decks:
        b_int = deck.get("bracket_reported")
        b_label = f"B{b_int}" if b_int in (3, 4, 5) else None
        if b_label not in verified:
            continue
        stats[b_label]["raw"] += 1
        cards = extract_deck_rows(deck, "tam")
        if not cards or sum(c["quantity"] for c in cards) != 100:
            stats[b_label]["rejected_incomplete"] += 1
            continue
        if not deck.get("updated_at") and not deck.get("created_at"):
            stats[b_label]["rejected_no_date"] += 1
            continue
        fp = str(deck.get("fingerprint") or "")
        if not fp:
            stats[b_label]["rejected_no_fingerprint"] += 1
            continue
        if fp in seen_fp[b_label]:
            stats[b_label]["duplicates_removed"] += 1
            continue
        seen_fp[b_label].add(fp)

        # Verify Superfriends primary plan: >= 12 non-commander planeswalkers
        pw_qty = int(deck.get("planeswalker_qty") or 0)
        if pw_qty < 12:
            stats[b_label]["rejected_non_superfriends"] += 1
            continue

        oids: set[str] = set()
        unresolved = 0
        for c in cards:
            oid = unique_name.get(c["name"])
            if oid and oid in oracle_by_id:
                oids.add(oid)
            else:
                unresolved += 1
        stats[b_label]["verified_unique"] += 1
        verified[b_label].append(
            {
                "fingerprint": fp,
                "updated_at": deck.get("updated_at") or deck.get("created_at"),
                "oracle_ids": oids,
                "unresolved_cards": unresolved,
            }
        )
    return verified, {b: dict(c) for b, c in stats.items()}, digest.hexdigest()


def load_verified_archidekt_chulane(
    oracle_by_id: dict[str, dict],
    unique_name: dict[str, str],
) -> tuple[dict[str, list[dict]], dict[str, dict[str, int]], dict[str, str]]:
    """Load verified, deduplicated 100-card Chulane Ramp/Landfall/CA non-combo Archidekt decks."""
    folder_map = {"B4": "bracket4", "B5": "bracket5", "B3": "bracket3"}
    verified: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    stats: dict[str, dict[str, int]] = {b: Counter() for b in BRACKET_ORDER}
    hashes: dict[str, str] = {}

    for b_label in BRACKET_ORDER:
        folder = DATA_DIR / "chulane_corpus" / "archidekt" / folder_map[b_label]
        digest = hashlib.sha256()
        seen_fp: set[tuple[tuple[str, int], ...]] = set()
        for fpath in sorted(folder.glob("*.json")):
            blob = fpath.read_bytes()
            digest.update(blob)
            deck = json.loads(blob)
            stats[b_label]["raw"] += 1
            if deck.get("bracket") != BRACKET_INT[b_label]:
                stats[b_label]["rejected_bracket_mismatch"] += 1
                continue
            if (
                not deck.get("updated_at")
                and not deck.get("updatedAt")
                and not deck.get("created_at")
                and not deck.get("id")
            ):
                stats[b_label]["rejected_no_date_or_version"] += 1
                continue
            cards = extract_deck_rows(deck, "archidekt")
            if not cards or sum(c["quantity"] for c in cards) != 100:
                stats[b_label]["rejected_incomplete"] += 1
                continue
            oid_counts: Counter[str] = Counter()
            card_names: set[str] = set()
            ok = True
            for c in cards:
                oid = unique_name.get(c["name"])
                if not oid or oid not in oracle_by_id:
                    ok = False
                    break
                oid_counts[oid] += c["quantity"]
                card_names.add(c["name"])
            if not ok or sum(oid_counts.values()) != 100:
                stats[b_label]["rejected_unresolved_oracle"] += 1
                continue
            fp = tuple(sorted(oid_counts.items()))
            if fp in seen_fp:
                stats[b_label]["duplicates_removed"] += 1
                continue
            seen_fp.add(fp)
            included, reason = _is_chulane_ramp_landfall_non_combo(
                deck, oid_counts, card_names, oracle_by_id
            )
            if not included:
                stats[b_label][reason] += 1
                continue
            stats[b_label]["verified_unique"] += 1
            verified[b_label].append(
                {
                    "fingerprint": hashlib.sha256(str(fp).encode()).hexdigest()[:16],
                    "oracle_ids": set(oid_counts.keys()),
                }
            )
        hashes[b_label] = digest.hexdigest()
    return verified, {b: dict(c) for b, c in stats.items()}, hashes


def load_edhrec_tam(
    unique_name: dict[str, str],
) -> tuple[dict[str, dict[str, dict]], dict[str, int], dict[str, str]]:
    """Load existing authorized TAM EDHREC bracket signals (B4, B5, B3) with inclusion & lift."""
    by_b: dict[str, dict[str, dict]] = {}
    denoms: dict[str, int] = {}
    hashes: dict[str, str] = {}
    b_denom_key = {"B4": "optimized_B4", "B5": "cedh_B5", "B3": "upgraded_B3"}
    for b_label in BRACKET_ORDER:
        b_int = BRACKET_INT[b_label]
        fpath = DATA_DIR / "tam_evidence_20261211" / f"tam_bracket_signals_b{b_int}.json"
        hashes[b_label] = _sha256_file(fpath)
        data = json.loads(fpath.read_text(encoding="utf-8"))
        denoms[b_label] = _count(data["denominators"][b_denom_key[b_label]], 1)
        card_map: dict[str, dict] = {}
        for row in data["rows"]:
            oid = unique_name.get(row["card"])
            if not oid:
                continue
            # Keep first occurrence (all rows for same card share num_decks/potential_decks/lift)
            card_map.setdefault(
                oid,
                {
                    "num_decks": _count(row["num_decks"]),
                    "potential_decks": _count(row["potential_decks"], 1),
                    "lift": _ratio(row["lift"]) if row.get("lift") is not None else None,
                    "snapshot_date": row.get("snapshot_date") or "2026-12-11",
                },
            )
        by_b[b_label] = card_map
    return by_b, denoms, hashes


def load_edhrec_chulane(
    unique_name: dict[str, str],
) -> tuple[dict[str, dict[str, dict]], dict[str, int | None], dict[str, str]]:
    """Load existing authorized Chulane EDHREC bracket signals (B4, B5, B3) with inclusion & lift."""
    file_map = {
        "B4": "commander_bracket_signals_optimized.csv",
        "B5": "commander_bracket_signals_cedh.csv",
        "B3": "commander_bracket_signals_upgraded.csv",
    }
    by_b: dict[str, dict[str, dict]] = {}
    denoms: dict[str, int | None] = {}
    hashes: dict[str, str] = {}
    for b_label in BRACKET_ORDER:
        fpath = DATA_DIR / "edhrec_20261115" / file_map[b_label]
        hashes[b_label] = _sha256_file(fpath)
        card_map: dict[str, dict] = {}
        max_pot: int | None = None
        with fpath.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("commander_name") != CHULANE_NAME:
                    continue
                oid = unique_name.get(row["card_name"])
                if not oid:
                    continue
                num_d = int(row["num_decks"]) if row.get("num_decks") else None
                pot_d = (
                    _count(int(row["potential_decks"]), 1) if row.get("potential_decks") else None
                )
                lift_v = _ratio(float(row["lift"])) if row.get("lift") not in (None, "") else None
                if pot_d is not None and (max_pot is None or pot_d > max_pot):
                    max_pot = pot_d
                card_map.setdefault(
                    oid,
                    {
                        "num_decks": num_d,
                        "potential_decks": pot_d,
                        "lift": lift_v,
                        "snapshot_date": "2026-11-15",
                    },
                )
        by_b[b_label] = card_map
        denoms[b_label] = max_pot
    return by_b, denoms, hashes


def compute_archidekt_cooccurrence(
    verified_decks: list[dict],
    commander_oid: str,
    oracle_by_id: dict[str, dict],
    top_k: int = 25,
) -> dict:
    """Compute exact N, A, B, AB co-occurrence over the exact same verified 100-card lists."""
    n_lists = len(verified_decks)
    if n_lists == 0:
        return {"N": 0, "pairs": []}
    card_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for deck in verified_decks:
        non_cmdr = sorted(oid for oid in deck["oracle_ids"] if oid != commander_oid)
        for oid in non_cmdr:
            card_counts[oid] += 1
        for a, b in combinations(non_cmdr, 2):
            pair_counts[(a, b)] += 1

    # Exclude basic lands from top co-occurrence highlights for strategic readability
    def is_basic(oid: str) -> bool:
        return (oracle_by_id.get(oid, {}).get("type_line") or "").startswith("Basic ")

    top_pairs = []
    for (a, b), ab in pair_counts.most_common():
        if is_basic(a) or is_basic(b):
            continue
        top_pairs.append(
            {
                "card_a": oracle_by_id[a]["name"],
                "oracle_id_a": a,
                "card_b": oracle_by_id[b]["name"],
                "oracle_id_b": b,
                "N": n_lists,
                "A": card_counts[a],
                "B": card_counts[b],
                "AB": ab,
            }
        )
        if len(top_pairs) >= top_k:
            break
    return {"N": n_lists, "pairs": top_pairs}


_GAP_UNITS = {
    "edhrec_inclusion": "decks",
    "edhrec_lift": "lift_ratio",
    "archidekt_inclusion": "decks",
    "playgroup_decks_with_card": "decks",
    "playgroup_cards_brought": "card_instances_brought",
    "playgroup_cards_drawn": "card_instances_drawn",
    "playgroup_cards_played": "card_instances_played",
}


def _count(value: int, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError("invalid count")
    return value


def _ratio(value: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("invalid ratio")
    return float(value)


def _observed_scope(rec: dict) -> str:
    """Legacy decktyp is the requested plan, never an attestation of the measured scope."""
    source, commander, bracket = rec["quelle"], rec["commander"], rec["bracket"]
    filters = rec["filter"]
    if (
        commander not in DECKTYPES
        or rec["decktyp"] != DECKTYPES[commander]
        or bracket not in BRACKET_ORDER
    ):
        raise ValueError("invalid target")
    if source == "playgroup":
        flags = (
            "commander_filter_verfuegbar",
            "decktyp_filter_verfuegbar",
            "bracket_filter_verfuegbar",
            "aus_globalem_atlas_abgeleitet",
        )
        if rec["status"] != "fehlt" or any(filters.get(k) is not False for k in flags):
            raise ValueError("missing scoped Playgroup data")
        return "unavailable"
    if filters.get("commander") != commander or filters.get("bracket") != bracket:
        raise ValueError("inconsistent source filters")
    if source == "edhrec" and filters.get("decktyp_gefiltert") is False:
        if (
            rec["metrik"] == "edhrec_lift"
            and filters.get("alter_synergy_wert_uebernommen") is not False
        ):
            raise ValueError("unverified ratio")
        return "commander_unfiltered"
    if source == "archidekt" and filters.get("decktyp_gefiltert") is True:
        if commander == TAM_NAME and _count(filters.get("planeswalker_qty_min")) != 12:
            raise ValueError("invalid walker screen")
        if commander == CHULANE_NAME and filters.get("endloskombo_ausgeschlossen") is not True:
            raise ValueError("invalid combo screen")
        return "heuristic_unverified"
    raise ValueError("invalid observed scope")


def _gap_line(rec: dict, seen: set[tuple]) -> str:
    metric = rec["metrik"]
    if (
        metric not in _GAP_UNITS
        or rec["einheit"] != _GAP_UNITS[metric]
        or rec["quelle"] != metric.partition("_")[0]
    ):
        raise ValueError("invalid metric or unit")
    scope = _observed_scope(rec)
    oid = rec["oracle_id"]
    if not isinstance(oid, str) or not oid.strip() or oid.strip() != oid:
        raise ValueError("invalid identity")
    key = (rec["quelle"], rec["commander"], rec["decktyp"], scope, rec["bracket"], oid, metric)
    if key in seen:
        raise ValueError("duplicate gap")
    n, total = rec["n"], rec["N"]
    if rec["status"] in {"fehlt", "gesperrt"}:
        if n is not None or total is not None:
            raise ValueError("missing is not zero")
    else:
        denominator = _count(total, 1)
        if rec["status"] != ("belegt" if denominator >= MIN_BELEGT_N else "dünn"):
            raise ValueError("invalid support")
        if metric == "edhrec_lift":
            _ratio(n)
        elif _count(n) > denominator:
            raise ValueError("count exceeds denominator")
    line = json.dumps(rec, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    seen.add(key)
    return line


def build_gaps_and_summaries(
    oracle_jsonl: Path,
    out_gaps_jsonl: Path,
    out_summary_json: Path,
    out_cooccurrence_json: Path,
    abrufdatum: str = "2026-12-14",
) -> dict:
    """Build gaps.jsonl, coverage summary, and Archidekt co-occurrence without scraping."""
    oracle_by_id, tam_unique, chu_unique = _load_oracle_lookup(oracle_jsonl)
    tam_roster, chu_roster = _load_candidate_rosters()

    tam_arch, tam_arch_stats, tam_arch_hash = load_verified_archidekt_tam(oracle_by_id, tam_unique)
    chu_arch, chu_arch_stats, chu_arch_hashes = load_verified_archidekt_chulane(
        oracle_by_id, chu_unique
    )
    tam_edh, tam_edh_denoms, tam_edh_hashes = load_edhrec_tam(tam_unique)
    chu_edh, chu_edh_denoms, chu_edh_hashes = load_edhrec_chulane(chu_unique)

    # Precompute Archidekt per-card hit counters over the exact verified lists
    tam_arch_hits: dict[str, Counter[str]] = {}
    chu_arch_hits: dict[str, Counter[str]] = {}
    for b_label in BRACKET_ORDER:
        c_t: Counter[str] = Counter()
        for d in tam_arch[b_label]:
            c_t.update(d["oracle_ids"])
        tam_arch_hits[b_label] = c_t

        c_c: Counter[str] = Counter()
        for d in chu_arch[b_label]:
            c_c.update(d["oracle_ids"])
        chu_arch_hits[b_label] = c_c

    # Co-occurrence strictly over those exact verified Archidekt lists
    tam_cmdr_oid = tam_unique[TAM_NAME]
    chu_cmdr_oid = chu_unique[CHULANE_NAME]
    cooccurrence = {
        "tam": {
            b: compute_archidekt_cooccurrence(tam_arch[b], tam_cmdr_oid, oracle_by_id)
            for b in BRACKET_ORDER
        },
        "chulane": {
            b: compute_archidekt_cooccurrence(chu_arch[b], chu_cmdr_oid, oracle_by_id)
            for b in BRACKET_ORDER
        },
    }

    summary_counts: dict[str, Counter[str]] = defaultdict(Counter)
    total_lines = 0

    pg_metrics = (
        (
            "playgroup_decks_with_card",
            "decks",
            "Count of tracked Playgroup.gg decks running the card (distinct from brought/drawn/played).",
        ),
        (
            "playgroup_cards_brought",
            "card_instances_brought",
            "Card instances brought into logged Playgroup Live games (funnel stage 1).",
        ),
        (
            "playgroup_cards_drawn",
            "card_instances_drawn",
            "Card instances ever drawn in logged Playgroup Live games (funnel stage 2).",
        ),
        (
            "playgroup_cards_played",
            "card_instances_played",
            "Card instances actually cast / reaching battlefield in logged Playgroup Live games (funnel stage 3).",
        ),
    )

    out_gaps_jsonl.parent.mkdir(parents=True, exist_ok=True)
    seen: set[tuple] = set()
    with (
        TemporaryDirectory(dir=out_gaps_jsonl.parent) as tmp,
        (Path(tmp) / "gaps").open("w", encoding="utf-8", newline="\n") as out,
    ):

        def emit(rec: dict) -> None:
            nonlocal total_lines
            out.write(_gap_line(rec, seen))
            total_lines += 1
            grp_key = (
                f"{rec['quelle']}|{rec['commander']}|{rec['decktyp']}|"
                f"{rec['bracket']}|{rec['metrik']}"
            )
            summary_counts[grp_key][rec["status"]] += 1

        for commander, roster in ((TAM_NAME, tam_roster), (CHULANE_NAME, chu_roster)):
            decktyp = DECKTYPES[commander]
            is_tam = commander == TAM_NAME

            for b_label in BRACKET_ORDER:
                # --- 1. EDHREC (authorized repo snapshots only; NO scraping; NO synergy-as-lift) ---
                edh_map = tam_edh[b_label] if is_tam else chu_edh[b_label]
                edh_hash = tam_edh_hashes[b_label] if is_tam else chu_edh_hashes[b_label]
                edh_default_date = "2026-11-17" if is_tam else "2026-11-15"
                edh_slug = "tam-the-possibility" if is_tam else "chulane-teller-of-tales"
                edh_var = {"B4": "optimized", "B5": "cedh", "B3": "upgraded"}[b_label]
                edh_link = f"https://edhrec.com/commanders/{edh_slug}/{edh_var}"
                edh_bezug = (
                    f"EDHREC {commander} {edh_var} ({b_label}) unfiltered by decktype vs. "
                    f"EDHREC color-identity baseline (category-capped export; decktype filter absent)"
                )

                for row in roster:
                    oid = row["oracle_id"]
                    hit = edh_map.get(oid)
                    edh_date = (hit.get("snapshot_date") if hit else None) or edh_default_date
                    # EDHREC inclusion
                    if hit is not None and hit["num_decks"] is not None and hit["potential_decks"]:
                        pot = hit["potential_decks"]
                        st_inc = "belegt" if pot >= MIN_BELEGT_N else "dünn"
                        n_inc, big_n_inc = hit["num_decks"], pot
                    else:
                        # Category-capped EDHREC snapshot does not list this card; automated fetch prohibited
                        st_inc, n_inc, big_n_inc = "gesperrt", None, None

                    emit(
                        {
                            "quelle": "edhrec",
                            "commander": commander,
                            "decktyp": decktyp,
                            "bracket": b_label,
                            "oracle_id": oid,
                            "metrik": "edhrec_inclusion",
                            "quellenlink": edh_link,
                            "datenstand": edh_date,
                            "abrufdatum": abrufdatum,
                            "version_oder_hash": edh_hash,
                            "filter": {
                                "commander": commander,
                                "bracket": b_label,
                                "decktyp_gefiltert": False,
                                "endloskombo_ausgeschlossen": False,
                                "kategorie_gedeckelt": True,
                            },
                            "einheit": "decks",
                            "n": n_inc,
                            "N": big_n_inc,
                            "bezugsgruppe": edh_bezug,
                            "metrikdefinition": (
                                "EDHREC num_decks / potential_decks in the commander bracket export "
                                "(unfiltered by decktype; missing cards outside category cap are null/gesperrt)."
                            ),
                            "nutzungsrechte": RIGHTS_EDHREC,
                            "status": st_inc,
                        }
                    )

                    # EDHREC explicit Lift (NEVER old synergy!)
                    if hit is not None and hit["lift"] is not None and hit["potential_decks"]:
                        pot = hit["potential_decks"]
                        st_lift = "belegt" if pot >= MIN_BELEGT_N else "dünn"
                        n_lift, big_n_lift = round(hit["lift"], 6), pot
                    else:
                        st_lift, n_lift, big_n_lift = "gesperrt", None, None

                    emit(
                        {
                            "quelle": "edhrec",
                            "commander": commander,
                            "decktyp": decktyp,
                            "bracket": b_label,
                            "oracle_id": oid,
                            "metrik": "edhrec_lift",
                            "quellenlink": edh_link,
                            "datenstand": edh_date,
                            "abrufdatum": abrufdatum,
                            "version_oder_hash": edh_hash,
                            "filter": {
                                "commander": commander,
                                "bracket": b_label,
                                "decktyp_gefiltert": False,
                                "endloskombo_ausgeschlossen": False,
                                "alter_synergy_wert_uebernommen": False,
                            },
                            "einheit": "lift_ratio",
                            "n": n_lift,
                            "N": big_n_lift,
                            "bezugsgruppe": edh_bezug,
                            "metrikdefinition": (
                                "Explicit EDHREC lift field (inclusion ratio vs. EDHREC reference group); "
                                "old synergy score is explicitly NOT copied as lift."
                            ),
                            "nutzungsrechte": RIGHTS_EDHREC,
                            "status": st_lift,
                        }
                    )

                # --- 2. Archidekt (verified 100-card deduplicated plan-filtered repo snapshot only) ---
                arch_decks = tam_arch[b_label] if is_tam else chu_arch[b_label]
                arch_hits = tam_arch_hits[b_label] if is_tam else chu_arch_hits[b_label]
                arch_n = len(arch_decks)
                arch_hash = tam_arch_hash if is_tam else chu_arch_hashes[b_label]
                arch_date = "2026-12-11" if is_tam else "2026-11-15"
                arch_link = "https://archidekt.com/"
                arch_filter = (
                    {
                        "commander": TAM_NAME,
                        "bracket": b_label,
                        "vollstaendig_100": True,
                        "dubletten_entfernt": True,
                        "decktyp_gefiltert": True,
                        "planeswalker_qty_min": 12,
                    }
                    if is_tam
                    else {
                        "commander": CHULANE_NAME,
                        "bracket": b_label,
                        "vollstaendig_100": True,
                        "dubletten_entfernt": True,
                        "decktyp_gefiltert": True,
                        "endloskombo_ausgeschlossen": True,
                    }
                )

                for row in roster:
                    oid = row["oracle_id"]
                    if arch_n == 0:
                        st_a, n_a, big_n_a = "gesperrt", None, None
                    elif is_tam and len(row.get("faces") or []) != 1 and oid not in arch_hits:
                        # Fail closed on multi-face TAM printed-name ambiguity if not resolved
                        st_a, n_a, big_n_a = "fehlt", None, None
                    else:
                        st_a = "belegt" if arch_n >= MIN_BELEGT_N else "dünn"
                        n_a, big_n_a = int(arch_hits.get(oid, 0)), arch_n

                    emit(
                        {
                            "quelle": "archidekt",
                            "commander": commander,
                            "decktyp": decktyp,
                            "bracket": b_label,
                            "oracle_id": oid,
                            "metrik": "archidekt_inclusion",
                            "quellenlink": arch_link,
                            "datenstand": arch_date,
                            "abrufdatum": abrufdatum,
                            "version_oder_hash": arch_hash,
                            "filter": arch_filter,
                            "einheit": "decks",
                            "n": n_a,
                            "N": big_n_a,
                            "bezugsgruppe": (
                                f"Verified unique 100-card Archidekt {commander} ({decktyp}, {b_label}) lists"
                            ),
                            "metrikdefinition": (
                                "Count n of verified, deduplicated, plan-filtered 100-card Archidekt lists "
                                "containing the card out of N total verified lists in this bracket."
                            ),
                            "nutzungsrechte": RIGHTS_ARCHIDEKT,
                            "status": st_a,
                        }
                    )

                # --- 3. Playgroup.gg (4 strictly separate metrics; commander/decktype/bracket filters absent) ---
                pg_url = (
                    "https://playgroup.gg/commanders/4925-tam-the-possibility"
                    if is_tam
                    else "https://playgroup.gg/commanders/2143-chulane-teller-of-tales"
                )
                for row in roster:
                    oid = row["oracle_id"]
                    for m_name, m_unit, m_def in pg_metrics:
                        emit(
                            {
                                "quelle": "playgroup",
                                "commander": commander,
                                "decktyp": decktyp,
                                "bracket": b_label,
                                "oracle_id": oid,
                                "metrik": m_name,
                                "quellenlink": pg_url,
                                "datenstand": abrufdatum,
                                "abrufdatum": abrufdatum,
                                "version_oder_hash": "playgroup-public-api-v1-2026-12-14",
                                "filter": {
                                    "commander_filter_verfuegbar": False,
                                    "decktyp_filter_verfuegbar": False,
                                    "bracket_filter_verfuegbar": False,
                                    "aus_globalem_atlas_abgeleitet": False,
                                },
                                "einheit": m_unit,
                                "n": None,
                                "N": None,
                                "bezugsgruppe": None,
                                "metrikdefinition": (
                                    f"{m_def} Missing commander, decktype, and bracket filters on "
                                    "Playgroup.gg public API / Card Atlas; reported as gap (fehlt), never derived."
                                ),
                                "nutzungsrechte": RIGHTS_PLAYGROUP,
                                "status": "fehlt",
                            }
                        )

        out.close()
        (Path(tmp) / "gaps").replace(out_gaps_jsonl)

    gaps_sha = _sha256_file(out_gaps_jsonl)
    summary = {
        "abrufdatum": abrufdatum,
        "gaps_jsonl_lines": total_lines,
        "gaps_jsonl_sha256": gaps_sha,
        "rosters": {"tam": len(tam_roster), "chulane": len(chu_roster)},
        "archidekt_cohort_stats": {"tam": tam_arch_stats, "chulane": chu_arch_stats},
        "edhrec_denominators": {"tam": tam_edh_denoms, "chulane": chu_edh_denoms},
        "coverage_by_group": {k: dict(v) for k, v in sorted(summary_counts.items())},
    }
    out_summary_json.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    out_cooccurrence_json.write_text(
        json.dumps(cooccurrence, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle-jsonl", type=Path, required=True)
    parser.add_argument("--out-gaps", type=Path, required=True)
    parser.add_argument("--out-summary", type=Path, required=True)
    parser.add_argument("--out-cooccurrence", type=Path, required=True)
    parser.add_argument("--abrufdatum", default="2026-12-14")
    args = parser.parse_args()
    summary = build_gaps_and_summaries(
        oracle_jsonl=args.oracle_jsonl,
        out_gaps_jsonl=args.out_gaps,
        out_summary_json=args.out_summary,
        out_cooccurrence_json=args.out_cooccurrence,
        abrufdatum=args.abrufdatum,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
