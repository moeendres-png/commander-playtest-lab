"""Reproducible Commander card pool filtering for Chulane & TAM (Refs #2108).

Pure filtering, categorization, pricing, ownership and rating-preservation audit.
Never writes real prices or private working judgments inside the Git repository:
per-card outputs (--out-dir) must lie outside the repository root (fail closed).
Only aggregated, privacy-safe summary metrics may be written via --public-summary-out.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from commander_lab.studio import card_assessments, catalog, tam_prices
from commander_lab.studio.finder_pool_core import CARDMARKET_TREND_SOURCES

REPO_ROOT = Path(__file__).resolve().parents[2]
CHULANE_ORACLE_ID = "ebf7ce9b-9e5e-4557-9e28-76556997f0ee"
TAM_ORACLE_ID = "c92c7744-0c92-4a36-9ada-4ffca812009e"
FINDER_WORKING_JSON_ENTRY = "commander_lab/studio/finder_working.json"
FINDER_WORKING_JSON_SHA256 = "0b03830143530926bb10d8dd9728374eb0e3a8d5ba3cc003ad4977ad7e281bcb"
TAM51_ARBEITSURTEILE_ENTRY = "Breitkatalog-Arbeitsurteile-51.jsonl"

_AUXILIARY_TYPES = frozenset(
    {
        "sticker",
        "stickers",
        "dungeon",
        "phenomenon",
        "plane",
        "scheme",
        "vanguard",
        "conspiracy",
        "token",
        "emblem",
    }
)
_COSTLESS_MELD_LAND_FRONTS = frozenset({"Argoth, Sanctum of Nature", "Hanweir Battlements"})
_COMBINED_MELD_NAMES = frozenset(
    {
        "Brisela, Voice of Nightmares",
        "Chittering Host",
        "Hanweir, the Writhing Township",
        "Mishra, Lost to Phyrexia",
        "Ragnarok, Divine Deliverance",
        "Titania, Gaea Incarnate",
        "Urza, Planeswalker",
    }
)


@dataclass(frozen=True, slots=True)
class CommanderConfig:
    slug: Literal["chulane", "tam"]
    name: str
    oracle_id: str
    color_identity: frozenset[str]
    creature_cap_cents: int
    planeswalker_cap_cents: int
    other_cap_cents: int


COMMANDER_CONFIGS: dict[Literal["chulane", "tam"], CommanderConfig] = {
    "chulane": CommanderConfig(
        slug="chulane",
        name="Chulane, Teller of Tales",
        oracle_id=CHULANE_ORACLE_ID,
        color_identity=frozenset({"W", "U", "G"}),
        creature_cap_cents=500,
        planeswalker_cap_cents=200,
        other_cap_cents=200,
    ),
    "tam": CommanderConfig(
        slug="tam",
        name="Tam, the Possibility",
        oracle_id=TAM_ORACLE_ID,
        color_identity=frozenset({"W", "U", "B", "R", "G"}),
        creature_cap_cents=500,
        planeswalker_cap_cents=1500,
        other_cap_cents=500,
    ),
}


@dataclass(frozen=True, slots=True)
class PriceQuote:
    eur_cents: int | None
    price_source: str
    finish: str | None
    printing_set: str | None
    collector_number: str | None
    cardmarket_product_id: int | None
    as_of: str | None


@dataclass(frozen=True, slots=True)
class PriceIndex:
    quotes: dict[str, PriceQuote]
    standard_only_cents: dict[str, int]
    scryfall_only_cents: dict[str, int]
    paper_oracle_ids: frozenset[str]
    cardmarket_guide_created_at: str | None
    cardmarket_products_created_at: str | None
    ambiguous_cardmarket_ids: tuple[int, ...]
    product_name_mismatches: list[dict[str, object]]
    matched_cardmarket_printings: int
    missing_in_products: int
    missing_in_guide: int


@dataclass(frozen=True, slots=True)
class CollectionEntry:
    card_id: str
    oracle_id: str
    oracle_name: str
    owned_qty: int
    available_qty: int
    reserved_qty: int
    currently_available: bool
    quantity_exact: bool
    csv_commander_legal: bool
    csv_type_line: str


@dataclass(frozen=True, slots=True)
class CollectionData:
    owned_by_oid: dict[str, CollectionEntry]
    all_entries: list[CollectionEntry]
    issues: list[dict[str, object]]


@dataclass(frozen=True, slots=True)
class RatingRecord:
    deck: Literal["chulane", "tam"]
    oracle_id: str
    name: str
    source_dataset: str
    review_status: Literal["reviewed", "single", "hold"]
    h_working: int | None
    role: str
    version: str
    land_lane: bool
    limit_or_condition: str | None
    reason_summary: str


@dataclass(frozen=True, slots=True)
class RatingsBundle:
    by_deck: dict[str, dict[str, RatingRecord]]
    source_counts: dict[str, dict[str, int]]
    tam_land_controls: dict[str, dict[str, object]]
    chulane_v4_historical: dict[str, dict[str, object]]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _parse_bool(raw: object) -> bool:
    if isinstance(raw, bool):
        return raw
    text = str(raw or "").strip().casefold()
    if text in {"true", "1"}:
        return True
    if text in {"false", "0"}:
        return False
    raise ValueError(f"unexpected boolean literal: {raw!r}")


def _format_eur(cents: int | None) -> str:
    if cents is None:
        return "unbekannt"
    euros, rem = divmod(cents, 100)
    return f"{euros},{rem:02d} €"


def _normalize_cm_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = ascii_folded.replace('""', '"').replace(" // ", " / ")
    return " ".join(cleaned.casefold().split())


def is_playable_paper_printing(card: Mapping[str, object]) -> bool:
    """True when a Scryfall printing represents a genuine playable paper card."""
    games = card.get("games")
    if not isinstance(games, list) or "paper" not in games:
        return False
    promo_types = card.get("promo_types")
    if isinstance(promo_types, list) and "playtest" in promo_types:
        return False
    if card.get("security_stamp") == "acorn":
        return False
    return tam_prices._playable_paper(dict(card))


def has_deck_front(card: Mapping[str, object]) -> bool:
    """Main-deck front-face admission (excludes tokens, stickers, attractions, meld results)."""
    layout = str(card.get("layout") or "").strip().casefold()
    name = str(card.get("name") or "")
    type_line = str(card.get("type_line") or "")
    cost = card.get("mana_cost")
    if not layout or not name or not type_line:
        return False
    if (
        layout in catalog._SKIPPED_LAYOUTS
        or layout in _AUXILIARY_TYPES
        or layout in {"attraction", "contraption"}
    ):
        return False
    front_face = type_line.split("//", 1)[0].replace(" \u2013 ", " — ").replace(" - ", " — ")
    head, _, subtypes = front_face.casefold().partition("—")
    types = set(head.split())
    if types & _AUXILIARY_TYPES:
        return False
    if "artifact" in types and {"attraction", "contraption"} & set(subtypes.split()):
        return False
    if layout == "meld":
        if name in _COMBINED_MELD_NAMES:
            return False
        parts = card.get("all_parts")
        if isinstance(parts, list):
            card_id = card.get("id")
            if any(
                isinstance(part, Mapping)
                and part.get("component") == "meld_result"
                and part.get("id") == card_id
                for part in parts
            ):
                return False
        if not (isinstance(cost, str) and cost.strip()):
            return (
                name in _COSTLESS_MELD_LAND_FRONTS and " // " not in type_line and "land" in types
            )
    return True


def _face_type_sets(type_line: str) -> list[set[str]]:
    faces = type_line.split(" // ")
    out: list[set[str]] = []
    for face in faces:
        clean = face.replace(" \u2013 ", " — ").replace(" - ", " — ")
        head = clean.partition("—")[0]
        out.append({tok.casefold() for tok in head.split()})
    return out


def classify_budget_category(
    cfg: CommanderConfig, card: Mapping[str, object]
) -> tuple[Literal["Kreatur", "Planeswalker", "Sonstige"], int, list[str]]:
    """Return (budget_category, cap_cents, boundary_flags) for a card under cfg."""
    type_line = str(card.get("type_line") or "")
    layout = str(card.get("layout") or "").strip().casefold()
    face_types = _face_type_sets(type_line)
    front_types = face_types[0] if face_types else set()
    back_types = [ft for ft in face_types[1:]]
    flags: list[str] = []
    if "//" in type_line or layout in {
        "modal_dfc",
        "transform",
        "adventure",
        "prepare",
        "split",
        "flip",
        "meld",
    }:
        flags.append(f"multiface:{layout}")
    if "land" in front_types and "creature" in front_types:
        flags.append("land_creature_boundary")

    if cfg.slug == "tam":
        any_pw = any("planeswalker" in ft for ft in face_types)
        if any_pw:
            if "planeswalker" not in front_types:
                flags.append("planeswalker_back_face")
            return "Planeswalker", cfg.planeswalker_cap_cents, flags
        front_is_creature = "creature" in front_types and "land" not in front_types
        back_mdfc_creature = layout == "modal_dfc" and any(
            "creature" in bt and "land" not in bt for bt in back_types
        )
        if back_mdfc_creature and not front_is_creature:
            flags.append("mdfc_creature_back")
        if front_is_creature or back_mdfc_creature:
            return "Kreatur", cfg.creature_cap_cents, flags
        return "Sonstige", cfg.other_cap_cents, flags

    # Chulane: castable creature spells exclude Land Creatures (e.g. Dryad Arbor).
    front_is_creature = "creature" in front_types and "land" not in front_types
    back_mdfc_creature = layout == "modal_dfc" and any(
        "creature" in bt and "land" not in bt for bt in back_types
    )
    if back_mdfc_creature and not front_is_creature:
        flags.append("mdfc_creature_back")
    elif not front_is_creature and any("creature" in bt and "land" not in bt for bt in back_types):
        flags.append("transform_creature_back_only")

    if front_is_creature or back_mdfc_creature:
        return "Kreatur", cfg.creature_cap_cents, flags
    if any("planeswalker" in ft for ft in face_types):
        if "planeswalker" not in front_types:
            flags.append("planeswalker_back_face")
        return "Planeswalker", cfg.planeswalker_cap_cents, flags
    return "Sonstige", cfg.other_cap_cents, flags


def load_oracle_cards(oracle_path: Path) -> dict[str, dict[str, object]]:
    cards: dict[str, dict[str, object]] = {}
    opener = gzip.open if oracle_path.suffix == ".gz" else open
    with opener(oracle_path, "rt", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line:
                continue
            item = json.loads(line)
            oid = item.get("oracle_id")
            if not isinstance(oid, str) or not catalog._canonical_uuid(oid):
                continue
            if oid in cards:
                raise ValueError(f"duplicate oracle_id in oracle catalog: {oid}")
            cards[oid] = item
    return cards


def _iter_jsonl_dicts(path: Path) -> Iterable[dict[str, object]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip().rstrip(",")
            if len(line) < 3:
                continue
            obj = json.loads(line)
            if isinstance(obj, dict):
                yield obj


def _candidate_product_names(
    printing: Mapping[str, object],
    oracle_card: Mapping[str, object] | None,
) -> set[str]:
    names: set[str] = set()
    cname = str(printing.get("name") or "").strip()
    if cname:
        names.add(_normalize_cm_name(cname))
        names.add(_normalize_cm_name(cname.split(" // ")[0]))
    for key in ("flavor_name", "printed_name"):
        val = printing.get(key)
        if isinstance(val, str) and val.strip():
            names.add(_normalize_cm_name(val))
    if oracle_card is not None:
        parts = oracle_card.get("all_parts")
        if isinstance(parts, list) and cname:
            for part in parts:
                if isinstance(part, Mapping) and part.get("component") == "meld_result":
                    rname = str(part.get("name") or "").strip()
                    if rname:
                        names.add(_normalize_cm_name(f"{cname} // {rname}"))
    return names


def build_price_index(
    *,
    oracle_cards: Mapping[str, Mapping[str, object]],
    default_cards_path: Path,
    cardmarket_guide_path: Path,
    cardmarket_products_path: Path,
) -> PriceIndex:
    guide_raw = json.loads(cardmarket_guide_path.read_bytes(), parse_float=Decimal)
    guide_created = (
        str(guide_raw["createdAt"]) if isinstance(guide_raw.get("createdAt"), str) else None
    )
    guide_by_id: dict[int, dict[str, object]] = {}
    for row in guide_raw.get("priceGuides") or []:
        if isinstance(row, dict) and type(row.get("idProduct")) is int:
            guide_by_id[row["idProduct"]] = row

    prod_raw = json.loads(cardmarket_products_path.read_bytes())
    prod_created = (
        str(prod_raw["createdAt"]) if isinstance(prod_raw.get("createdAt"), str) else None
    )
    prod_names: dict[int, str] = {}
    for row in prod_raw.get("products") or []:
        if isinstance(row, dict) and type(row.get("idProduct")) is int:
            prod_names[row["idProduct"]] = str(row.get("name") or "").strip()

    guide_as_of = guide_created[:10] if guide_created and len(guide_created) >= 10 else None
    scry_date = catalog._date_from_name(default_cards_path.name)

    paper_oids: set[str] = set()
    cm_to_oids: dict[int, set[str]] = defaultdict(set)
    printings_by_oid: dict[str, list[dict[str, object]]] = defaultdict(list)

    for card in _iter_jsonl_dicts(default_cards_path):
        oid = card.get("oracle_id")
        if not isinstance(oid, str) or not catalog._canonical_uuid(oid):
            continue
        if not is_playable_paper_printing(card):
            continue
        paper_oids.add(oid)
        cmid = card.get("cardmarket_id")
        if type(cmid) is int and cmid > 0:
            cm_to_oids[cmid].add(oid)
        printings_by_oid[oid].append(card)

    ambiguous_cm = frozenset(cmid for cmid, oids in cm_to_oids.items() if len(oids) > 1)
    mismatches: list[dict[str, object]] = []
    matched_prints = 0
    missing_in_products = 0
    missing_in_guide = 0

    quotes: dict[str, PriceQuote] = {}
    standard_only_cents: dict[str, int] = {}
    scryfall_only_cents: dict[str, int] = {}

    for oid, plist in printings_by_oid.items():
        oracle_card = oracle_cards.get(oid)
        # Collect candidate tuples: (tier_rank, cents, finish, set_code, collector_number, cmid, is_std, as_of, source_label)
        # Precedence across all playable paper printings:
        # 0: Cardmarket Price Guide trend (nonfoil)
        # 1: Cardmarket Price Guide trend-foil (only if no tier 0)
        # 2: Scryfall prices.eur (only if no Cardmarket guide value)
        # 3: Scryfall prices.eur_foil (only if no tiers 0-2)
        candidates: list[tuple[int, int, str, str, str, int | None, bool, str | None, str]] = []
        scry_candidates: list[tuple[int, int]] = []

        for pr in plist:
            set_code = str(pr.get("set") or "")
            collector_no = str(pr.get("collector_number") or "")
            raw_finishes = pr.get("finishes")
            finishes: list[object] = raw_finishes if isinstance(raw_finishes, list) else []
            has_nonfoil = "nonfoil" in finishes or not finishes
            has_foil = "foil" in finishes or "etched" in finishes
            is_std = catalog._is_standard(pr)

            cmid = pr.get("cardmarket_id")
            if type(cmid) is int and cmid > 0 and cmid not in ambiguous_cm:
                pname = prod_names.get(cmid)
                if pname is None:
                    missing_in_products += 1
                else:
                    expected_names = _candidate_product_names(pr, oracle_card)
                    if _normalize_cm_name(pname) not in expected_names:
                        mismatches.append(
                            {
                                "oracle_id": oid,
                                "scryfall_name": str(pr.get("name") or ""),
                                "cardmarket_id": cmid,
                                "cardmarket_product_name": pname,
                                "set": set_code,
                                "collector_number": collector_no,
                            }
                        )
                    else:
                        matched_prints += 1
                        g = guide_by_id.get(cmid)
                        if g is None:
                            missing_in_guide += 1
                        else:
                            if has_nonfoil:
                                nf_cents = tam_prices._guide_cents(g.get("trend"))
                                if nf_cents is not None:
                                    candidates.append(
                                        (
                                            0,
                                            nf_cents,
                                            "nonfoil",
                                            set_code,
                                            collector_no,
                                            cmid,
                                            is_std,
                                            guide_as_of,
                                            "cardmarket_guide_trend_nonfoil",
                                        )
                                    )
                            if has_foil:
                                f_cents = tam_prices._guide_cents(g.get("trend-foil"))
                                if f_cents is not None:
                                    candidates.append(
                                        (
                                            1,
                                            f_cents,
                                            "foil",
                                            set_code,
                                            collector_no,
                                            cmid,
                                            is_std,
                                            guide_as_of,
                                            "cardmarket_guide_trend_foil_fallback",
                                        )
                                    )

            prices = pr.get("prices")
            if isinstance(prices, Mapping):
                if has_nonfoil:
                    eur_cents = tam_prices._cents(prices.get("eur"))
                    if eur_cents is not None:
                        scry_candidates.append((0, eur_cents))
                        candidates.append(
                            (
                                2,
                                eur_cents,
                                "nonfoil",
                                set_code,
                                collector_no,
                                cmid if type(cmid) is int else None,
                                is_std,
                                scry_date,
                                "scryfall_eur_trend_fallback",
                            )
                        )
                if has_foil:
                    eur_foil_cents = tam_prices._cents(prices.get("eur_foil"))
                    if eur_foil_cents is not None:
                        scry_candidates.append((1, eur_foil_cents))
                        candidates.append(
                            (
                                3,
                                eur_foil_cents,
                                "foil",
                                set_code,
                                collector_no,
                                cmid if type(cmid) is int else None,
                                is_std,
                                scry_date,
                                "scryfall_eur_foil_fallback",
                            )
                        )

        if candidates:
            _, cents, finish, sc, cn, cmid, _is_std, as_of, src = min(
                candidates, key=lambda item: (item[0], item[1], item[3], item[4])
            )
            quotes[oid] = PriceQuote(
                eur_cents=cents,
                price_source=src,
                finish=finish,
                printing_set=sc,
                collector_number=cn,
                cardmarket_product_id=cmid,
                as_of=as_of,
            )
            std_cands = [item for item in candidates if item[6]]
            if std_cands:
                standard_only_cents[oid] = min(
                    std_cands, key=lambda item: (item[0], item[1], item[3], item[4])
                )[1]
        if scry_candidates:
            scryfall_only_cents[oid] = min(scry_candidates, key=lambda item: (item[0], item[1]))[1]

    return PriceIndex(
        quotes=quotes,
        standard_only_cents=standard_only_cents,
        scryfall_only_cents=scryfall_only_cents,
        paper_oracle_ids=frozenset(paper_oids),
        cardmarket_guide_created_at=guide_created,
        cardmarket_products_created_at=prod_created,
        ambiguous_cardmarket_ids=tuple(sorted(ambiguous_cm)),
        product_name_mismatches=mismatches,
        matched_cardmarket_printings=matched_prints,
        missing_in_products=missing_in_products,
        missing_in_guide=missing_in_guide,
    )


def load_collection(
    collection_dir: Path,
    oracle_cards: Mapping[str, Mapping[str, object]],
) -> CollectionData:
    id_path = collection_dir / "01_CARD_IDENTITY.csv"
    inv_path = collection_dir / "05_INVENTORY_CURRENT.csv"
    with id_path.open(encoding="utf-8-sig", newline="") as handle:
        id_rows = {r["card_id"]: r for r in csv.DictReader(handle)}
    with inv_path.open(encoding="utf-8-sig", newline="") as handle:
        inv_rows = {r["card_id"]: r for r in csv.DictReader(handle)}

    if set(id_rows) != set(inv_rows):
        raise ValueError("01_CARD_IDENTITY.csv and 05_INVENTORY_CURRENT.csv card_id mismatch")

    # Prefer deck-admissible cards (excludes token layouts with same name like Llanowar Elves)
    admissible_by_name: dict[str, list[str]] = defaultdict(list)
    admissible_by_front: dict[str, list[str]] = defaultdict(list)
    all_by_name: dict[str, list[str]] = defaultdict(list)
    for oid, card in oracle_cards.items():
        name_cf = str(card.get("name") or "").strip().casefold()
        if not name_cf:
            continue
        all_by_name[name_cf].append(oid)
        if has_deck_front(card):
            admissible_by_name[name_cf].append(oid)
            front_cf = name_cf.split(" // ")[0].strip()
            if front_cf != name_cf:
                admissible_by_front[front_cf].append(oid)

    issues: list[dict[str, object]] = []
    owned_by_oid: dict[str, CollectionEntry] = {}
    all_entries: list[CollectionEntry] = []

    for cid in sorted(id_rows):
        meta = id_rows[cid]
        inv = inv_rows[cid]
        oname = str(meta["oracle_name"]).strip()
        raw_oid = str(meta.get("oracle_id") or "").strip()
        resolved_oid: str | None = None
        if raw_oid:
            if raw_oid in oracle_cards:
                resolved_oid = raw_oid
            else:
                issues.append(
                    {
                        "issue_type": "unklare_besitzzuordnung",
                        "card_id": cid,
                        "oracle_name": oname,
                        "detail": f"oracle_id {raw_oid} fehlt im Oracle-Katalog",
                    }
                )
        else:
            key = oname.casefold()
            cands = (
                admissible_by_name.get(key)
                or admissible_by_front.get(key)
                or all_by_name.get(key)
                or []
            )
            if len(cands) == 1:
                resolved_oid = cands[0]
            else:
                issues.append(
                    {
                        "issue_type": "unklare_besitzzuordnung",
                        "card_id": cid,
                        "oracle_name": oname,
                        "detail": f"mehrdeutig oder nicht gefunden ({len(cands)} Treffer)",
                    }
                )

        if resolved_oid is None:
            continue

        owned_qty = int(inv["physical_owned_quantity_lower_bound"])
        avail_qty = int(inv["available_for_own_decks_quantity_lower_bound"])
        res_qty = int(inv["reserved_for_opponents_quantity"])
        curr_avail = _parse_bool(inv["currently_available_for_own_decks"])
        qty_exact = _parse_bool(inv["quantity_exact"])
        csv_legal = _parse_bool(meta["commander_legal"])
        entry = CollectionEntry(
            card_id=cid,
            oracle_id=resolved_oid,
            oracle_name=oname,
            owned_qty=owned_qty,
            available_qty=avail_qty,
            reserved_qty=res_qty,
            currently_available=curr_avail,
            quantity_exact=qty_exact,
            csv_commander_legal=csv_legal,
            csv_type_line=str(meta.get("type_line") or ""),
        )
        all_entries.append(entry)
        if resolved_oid in owned_by_oid:
            issues.append(
                {
                    "issue_type": "doppelte_oracle_id_in_sammlung",
                    "card_id": cid,
                    "oracle_id": resolved_oid,
                    "oracle_name": oname,
                    "detail": f"kollidiert mit {owned_by_oid[resolved_oid].card_id}",
                }
            )
            continue
        if owned_qty > 0:
            owned_by_oid[resolved_oid] = entry
        if res_qty > 0:
            issues.append(
                {
                    "issue_type": "besitz_reserviert",
                    "card_id": cid,
                    "oracle_id": resolved_oid,
                    "oracle_name": oname,
                    "detail": (
                        f"physisch im Besitz (owned={owned_qty}), aber für Gegnerdecks "
                        f"reserviert (reserved={res_qty}, free={avail_qty})"
                    ),
                }
            )

    return CollectionData(owned_by_oid=owned_by_oid, all_entries=all_entries, issues=issues)


def load_ratings(
    *,
    comparison_studio_dir: Path | None = None,
    wheel_zip: Path | None = None,
    tam51_zip: Path | None = None,
    v4_path: Path | None = None,
    verify_wheel_sha: bool = True,
) -> RatingsBundle:
    by_deck: dict[str, dict[str, RatingRecord]] = {"chulane": {}, "tam": {}}
    source_counts: dict[str, dict[str, int]] = {"chulane": {}, "tam": {}}
    tam_controls: dict[str, dict[str, object]] = {}
    v4_hist: dict[str, dict[str, object]] = {}

    if comparison_studio_dir is not None:
        for deck in ("chulane", "tam"):
            snap = card_assessments.snapshot(deck, comparison_studio_dir)
            source_counts[deck]["comparison_jsonl_gz"] = len(snap)
            for oid, row in snap.items():
                by_deck[deck][oid] = RatingRecord(
                    deck=deck,
                    oracle_id=oid,
                    name=row["name"],
                    source_dataset=f"comparison_{row['version']}",
                    review_status=row["status"],  # type: ignore[arg-type]
                    h_working=row["h"],
                    role=row["role"],
                    version=row["version"],
                    land_lane=bool(row["land"]),
                    limit_or_condition=row["limit"],
                    reason_summary=row["reason"],
                )
        try:
            controls = card_assessments.land_controls("tam", comparison_studio_dir)
            for oid, ctrl in controls.items():
                tam_controls[oid] = dict(ctrl)
        except (OSError, ValueError):
            pass

    if wheel_zip is not None:
        with zipfile.ZipFile(wheel_zip) as outer:
            whl_names = [n for n in outer.namelist() if n.endswith(".whl")]
            if len(whl_names) != 1:
                raise ValueError(f"expected single wheel in {wheel_zip}, got {whl_names}")
            whl_bytes = outer.read(whl_names[0])
        with zipfile.ZipFile(io.BytesIO(whl_bytes)) as whl:
            raw_fw = whl.read(FINDER_WORKING_JSON_ENTRY)
        if verify_wheel_sha:
            digest = hashlib.sha256(raw_fw).hexdigest()
            if digest != FINDER_WORKING_JSON_SHA256:
                raise ValueError(f"finder_working.json sha256 mismatch: {digest}")
        fw_data = json.loads(raw_fw.decode("utf-8"))
        added_counts: Counter[str] = Counter()
        for item in fw_data["rows"]:
            deck, oid, name, land, h, role, reason, _cost, _comp, limit, _note = item
            if deck not in ("chulane", "tam"):
                raise ValueError(f"unexpected deck in finder_working.json: {deck!r}")
            if oid in by_deck[deck]:
                raise ValueError(
                    f"duplicate rating for ({deck}, {oid}) between comparison and wheel"
                )
            added_counts[deck] += 1
            by_deck[deck][oid] = RatingRecord(
                deck=deck,
                oracle_id=oid,
                name=name,
                source_dataset="finder_working_3734",
                review_status="single",
                h_working=int(h),
                role=role,
                version=str(fw_data.get("version") or "finder-first-read-20261216"),
                land_lane=bool(land),
                limit_or_condition=limit,
                reason_summary=reason,
            )
        for deck in ("chulane", "tam"):
            source_counts[deck]["wheel_finder_working"] = added_counts[deck]

    if tam51_zip is not None:
        with zipfile.ZipFile(tam51_zip) as zf:
            if "MANIFEST.sha256" in zf.namelist():
                for line in zf.read("MANIFEST.sha256").decode("utf-8").splitlines():
                    if not line.strip():
                        continue
                    expected_sha, fname = line.strip().split(maxsplit=1)
                    if fname in zf.namelist():
                        actual = hashlib.sha256(zf.read(fname)).hexdigest()
                        if actual != expected_sha:
                            raise ValueError(f"TAM51 MANIFEST mismatch for {fname}")
            raw_t51 = zf.read(TAM51_ARBEITSURTEILE_ENTRY).decode("utf-8")
        t51_count = 0
        for line in raw_t51.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("deck") != "tam":
                raise ValueError(f"unexpected deck in TAM51: {item.get('deck')!r}")
            oid = item["oracle_id"]
            if oid in by_deck["tam"]:
                raise ValueError(f"duplicate rating for (tam, {oid}) in TAM51")
            t51_count += 1
            by_deck["tam"][oid] = RatingRecord(
                deck="tam",
                oracle_id=oid,
                name=item["name"],
                source_dataset="tam_breitkatalog_51",
                review_status="single",
                h_working=int(item["h_working"]),
                role=item["role"],
                version="tam-breitkatalog-51-20261216",
                land_lane=False,
                limit_or_condition=item.get("k4"),
                reason_summary=item.get("k1") or "",
            )
        source_counts["tam"]["tam_breitkatalog_51"] = t51_count

    if v4_path is not None and v4_path.is_file():
        with v4_path.open("rt", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                item = json.loads(line)
                oid = item.get("oracle_id")
                if isinstance(oid, str) and oid:
                    v4_hist[oid] = {
                        "h_hol": item.get("H_hol"),
                        "band": item.get("band"),
                        "version": item.get("version"),
                    }

    return RatingsBundle(
        by_deck=by_deck,
        source_counts=source_counts,
        tam_land_controls=tam_controls,
        chulane_v4_historical=v4_hist,
    )


def _finder_status_for_card(
    slug: Literal["chulane", "tam"],
    oid: str,
    baseline: Mapping[str, Any] | None,
) -> tuple[str, bool]:
    """Return (finder_status_label, is_in_active_focused_finder)."""
    if not baseline:
        return "unbekannt", False
    if slug == "chulane":
        ch_build = baseline.get("chulane_build") or {}
        if oid in ch_build:
            sel = ",".join(ch_build[oid].get("selected_by") or [])
            return (f"im_build_finder ({sel})" if sel else "im_build_finder"), True
        return "nicht_im_finder", False

    tam_build = baseline.get("tam_build") or {}
    tam_focused = baseline.get("tam_discovery_focused") or {}
    tam_catalog = set(baseline.get("tam_discovery_catalog") or [])
    in_build = oid in tam_build
    in_focused = oid in tam_focused
    if in_build and in_focused:
        groups = ",".join(tam_focused[oid])
        return f"im_build_und_discovery_fokus ({groups})", True
    if in_build:
        sel = ",".join(tam_build[oid].get("selected_by") or [])
        return (f"im_build_finder ({sel})" if sel else "im_build_finder"), True
    if in_focused:
        groups = ",".join(tam_focused[oid])
        return f"im_discovery_fokus ({groups})", True
    if oid in tam_catalog:
        return "nur_im_breitkatalog (nicht_im_fokus_finder)", False
    return "nicht_im_finder", False


def filter_commander_pool(
    cfg: CommanderConfig,
    *,
    oracle_cards: Mapping[str, Mapping[str, object]],
    prices: PriceIndex,
    collection: CollectionData,
    ratings: RatingsBundle,
    finder_baseline: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    deck_ratings = ratings.by_deck[cfg.slug]
    if any(
        oid != rating.oracle_id or rating.deck != cfg.slug for oid, rating in deck_ratings.items()
    ):
        raise ValueError(f"rating key/scope mismatch for {cfg.slug}")
    legal_paper_pool: dict[str, Mapping[str, object]] = {}
    exclusion_reasons: dict[str, str] = {}
    excluded_non_pool: dict[str, list[dict[str, object]]] = {
        "self_commander": [],
        "not_commander_legal": [],
        "non_deck_front": [],
        "non_playable_paper": [],
    }

    for oid, card in sorted(oracle_cards.items(), key=lambda kv: str(kv[1].get("name") or "")):
        raw_ci = card.get("color_identity")
        ci = {str(c) for c in raw_ci} if isinstance(raw_ci, list) else set()
        raw_leg = card.get("legalities")
        legality = (
            str(raw_leg.get("commander") or "unknown")
            if isinstance(raw_leg, Mapping)
            else "unknown"
        )
        if oid == cfg.oracle_id:
            exclusion_reasons[oid] = "self_commander"
            excluded_non_pool["self_commander"].append(
                {
                    "oracle_id": oid,
                    "name": card.get("name"),
                    "in_collection": oid in collection.owned_by_oid,
                }
            )
            continue
        if not (ci <= cfg.color_identity):
            exclusion_reasons[oid] = "outside_color_identity"
            continue
        if legality != "legal":
            exclusion_reasons[oid] = (
                f"commander_legality:{legality}"
                if legality in {"banned", "not_legal", "restricted"}
                else "commander_legality_unknown"
            )
            if oid in collection.owned_by_oid or oid in deck_ratings:
                excluded_non_pool["not_commander_legal"].append(
                    {
                        "oracle_id": oid,
                        "name": card.get("name"),
                        "commander_legality": legality,
                        "in_collection": oid in collection.owned_by_oid,
                        "has_rating": oid in deck_ratings,
                    }
                )
            continue
        if not has_deck_front(card):
            exclusion_reasons[oid] = "no_deck_front"
            excluded_non_pool["non_deck_front"].append(
                {
                    "oracle_id": oid,
                    "name": card.get("name"),
                    "layout": card.get("layout"),
                    "type_line": card.get("type_line"),
                    "in_collection": oid in collection.owned_by_oid,
                    "has_rating": oid in deck_ratings,
                }
            )
            continue
        if oid not in prices.paper_oracle_ids:
            exclusion_reasons[oid] = "no_playable_paper_print_in_snapshot"
            excluded_non_pool["non_playable_paper"].append(
                {
                    "oracle_id": oid,
                    "name": card.get("name"),
                    "layout": card.get("layout"),
                    "games": card.get("games"),
                    "in_collection": oid in collection.owned_by_oid,
                    "has_rating": oid in deck_ratings,
                }
            )
            continue
        legal_paper_pool[oid] = card

    # Current eligibility is independent of historical evidence. Preserve the
    # full canonical record in a private archive, never in the current Finder.
    rated_outside_pool = [
        {
            **asdict(rec),
            "exclusion_reason": exclusion_reasons.get(oid, "oracle_missing_from_snapshot"),
        }
        for oid, rec in sorted(deck_ratings.items())
        if oid not in legal_paper_pool
    ]

    records: list[dict[str, Any]] = []
    data_problems: list[dict[str, Any]] = []

    for oid, card in legal_paper_pool.items():
        name = str(card.get("name") or "")
        type_line = str(card.get("type_line") or "")
        layout = str(card.get("layout") or "")
        raw_card_ci = card.get("color_identity")
        card_ci_set = {str(c) for c in raw_card_ci} if isinstance(raw_card_ci, list) else set()
        ci_str = "".join(c for c in "WUBRG" if c in card_ci_set) or "C"
        category, cap_cents, boundary_flags = classify_budget_category(cfg, card)

        owned_entry = collection.owned_by_oid.get(oid)
        is_owned = owned_entry is not None
        ownership_status = (
            "besitz_reserviert"
            if (owned_entry is not None and owned_entry.reserved_qty > 0)
            else ("besitz" if is_owned else "nicht_besitz")
        )

        quote = prices.quotes.get(oid)
        # Scryfall prices remain available for sensitivity analysis, not budget admission.
        if quote is not None and quote.price_source not in CARDMARKET_TREND_SOURCES:
            quote = None
        price_cents = quote.eur_cents if quote is not None else None
        price_source = quote.price_source if quote is not None else "unknown"
        price_finish = quote.finish if quote is not None else None
        printing_ref = (
            f"{quote.printing_set.upper()} #{quote.collector_number}"
            if (quote and quote.printing_set and quote.collector_number)
            else None
        )
        cm_product_id = quote.cardmarket_product_id if quote is not None else None
        price_as_of = quote.as_of if quote is not None else None

        rating = deck_ratings.get(oid)
        has_rating = rating is not None
        rating_status = rating.review_status if rating is not None else "unrated"

        finder_status, in_active_finder = _finder_status_for_card(cfg.slug, oid, finder_baseline)

        if is_owned:
            bucket = "relevant_owned"
            in_budget: bool | None = None
        elif price_cents is None:
            bucket = "unknown_price_unowned"
            in_budget = None
        elif price_cents <= cap_cents:
            bucket = "relevant_unowned_in_budget"
            in_budget = True
        elif has_rating:
            bucket = "excluded_over_budget_rated"
            in_budget = False
        else:
            bucket = "excluded_over_budget_unrated"
            in_budget = False

        rec: dict[str, Any] = {
            "commander": cfg.slug,
            "oracle_id": oid,
            "name": name,
            "type_line": type_line,
            "layout": layout,
            "color_identity": ci_str,
            "budget_category": category,
            "cap_cents": None if is_owned else cap_cents,
            "cap_eur": "egal (Besitz)" if is_owned else _format_eur(cap_cents),
            "ownership_status": ownership_status,
            "owned_qty": owned_entry.owned_qty if owned_entry else 0,
            "available_qty": owned_entry.available_qty if owned_entry else 0,
            "reserved_qty": owned_entry.reserved_qty if owned_entry else 0,
            "price_cents": price_cents,
            "price_eur": _format_eur(price_cents),
            "price_source": price_source,
            "price_finish": price_finish,
            "printing_ref": printing_ref,
            "cardmarket_product_id": cm_product_id,
            "price_as_of": price_as_of,
            "in_budget": in_budget,
            "filter_bucket": bucket,
            "has_rating": has_rating,
            "rating_status": rating_status,
            "h_working": rating.h_working if rating else None,
            "rating_role": rating.role if rating else None,
            "rating_source": rating.source_dataset if rating else None,
            "rating_version": rating.version if rating else None,
            "rating_limit": rating.limit_or_condition if rating else None,
            "finder_status": finder_status,
            "in_active_finder": in_active_finder,
            "is_land_control": cfg.slug == "tam" and oid in ratings.tam_land_controls,
            "land_control_panel": (
                ratings.tam_land_controls[oid]["panel"]
                if (cfg.slug == "tam" and oid in ratings.tam_land_controls)
                else None
            ),
            "has_historical_4p_v4": cfg.slug == "chulane" and oid in ratings.chulane_v4_historical,
            "boundary_flags": boundary_flags,
        }
        records.append(rec)

        if bucket == "unknown_price_unowned":
            data_problems.append(
                {
                    "problem_type": "preis_unbekannt",
                    "oracle_id": oid,
                    "name": name,
                    "type_line": type_line,
                    "budget_category": category,
                    "cap_eur": _format_eur(cap_cents),
                    "ownership_status": ownership_status,
                    "price_source": price_source,
                    "has_rating": has_rating,
                    "rating_status": rating_status,
                    "h_working": rating.h_working if rating else None,
                    "finder_status": finder_status,
                    "detail": "Kein verifizierter Cardmarket-EUR-Trend auf spielbarem Papierdruck; Scryfall ist keine Budgetgrundlage, fehlender Wert nicht 0 €",
                }
            )
        elif owned_entry is not None and owned_entry.reserved_qty > 0:
            data_problems.append(
                {
                    "problem_type": "besitz_reserviert",
                    "oracle_id": oid,
                    "name": name,
                    "type_line": type_line,
                    "budget_category": category,
                    "cap_eur": "egal (Besitz)",
                    "ownership_status": ownership_status,
                    "price_source": price_source,
                    "has_rating": has_rating,
                    "rating_status": rating_status,
                    "h_working": rating.h_working if rating else None,
                    "finder_status": finder_status,
                    "detail": (
                        f"Physisch im Besitz (owned={owned_entry.owned_qty}), aber "
                        f"reserved={owned_entry.reserved_qty}, free={owned_entry.available_qty}"
                    ),
                }
            )
        if any(
            flag
            in {
                "land_creature_boundary",
                "planeswalker_back_face",
                "mdfc_creature_back",
                "transform_creature_back_only",
            }
            for flag in boundary_flags
        ):
            data_problems.append(
                {
                    "problem_type": "mehrseitigkeit_oder_typgrenze",
                    "oracle_id": oid,
                    "name": name,
                    "type_line": type_line,
                    "budget_category": category,
                    "cap_eur": rec["cap_eur"],
                    "ownership_status": ownership_status,
                    "price_source": price_source,
                    "has_rating": has_rating,
                    "rating_status": rating_status,
                    "h_working": rating.h_working if rating else None,
                    "finder_status": finder_status,
                    "detail": f"Boundary-Flags: {', '.join(boundary_flags)}; eingeordnet als {category}",
                }
            )

    # Add collection resolution issues, non-pool legal/paper anomalies within color identity
    for issue in collection.issues:
        if issue["issue_type"] in {"unklare_besitzzuordnung", "doppelte_oracle_id_in_sammlung"}:
            data_problems.append(
                {
                    "problem_type": issue["issue_type"],
                    "oracle_id": issue.get("oracle_id") or "",
                    "name": issue["oracle_name"],
                    "type_line": "",
                    "budget_category": "",
                    "cap_eur": "",
                    "ownership_status": "unklar",
                    "price_source": "",
                    "has_rating": False,
                    "rating_status": "",
                    "h_working": None,
                    "finder_status": "",
                    "detail": issue["detail"],
                }
            )
    for item in excluded_non_pool["not_commander_legal"]:
        if item["in_collection"] or item["has_rating"]:
            data_problems.append(
                {
                    "problem_type": "nicht_commander_legal",
                    "oracle_id": item["oracle_id"],
                    "name": item["name"],
                    "type_line": "",
                    "budget_category": "",
                    "cap_eur": "",
                    "ownership_status": "besitz" if item["in_collection"] else "nicht_besitz",
                    "price_source": "",
                    "has_rating": bool(item["has_rating"]),
                    "rating_status": "",
                    "h_working": None,
                    "finder_status": "",
                    "detail": f"legalities.commander={item['commander_legality']} -> aus legalem Pool ausgeschlossen",
                }
            )
    for item in excluded_non_pool["non_playable_paper"]:
        if item["in_collection"] or item["has_rating"]:
            data_problems.append(
                {
                    "problem_type": "kein_spielbarer_papierdruck",
                    "oracle_id": item["oracle_id"],
                    "name": item["name"],
                    "type_line": "",
                    "budget_category": "",
                    "cap_eur": "",
                    "ownership_status": "besitz" if item["in_collection"] else "nicht_besitz",
                    "price_source": "",
                    "has_rating": bool(item["has_rating"]),
                    "rating_status": "",
                    "h_working": None,
                    "finder_status": "",
                    "detail": f"Keine spielbare Papierdruckvariante (games={item['games']})",
                }
            )

    relevant = [
        r for r in records if r["filter_bucket"] in {"relevant_owned", "relevant_unowned_in_budget"}
    ]
    over_rated = [r for r in records if r["filter_bucket"] == "excluded_over_budget_rated"]
    over_unrated = [r for r in records if r["filter_bucket"] == "excluded_over_budget_unrated"]
    unknown_price = [r for r in records if r["filter_bucket"] == "unknown_price_unowned"]
    relevant_need_rating = [
        r for r in relevant if r["rating_status"] in {"unrated", "hold", "single"}
    ]
    relevant_missing_finder = [r for r in relevant if not r["in_active_finder"]]

    # Conservation is a data rule, also under optimized Python. Check identities,
    # not just totals (a duplicate could otherwise mask a missing record).
    classified = relevant + over_rated + over_unrated + unknown_price
    if len(classified) != len(legal_paper_pool) or {r["oracle_id"] for r in classified} != set(
        legal_paper_pool
    ):
        raise ValueError(f"bucket conservation mismatch for {cfg.slug}")
    rated_ids = [r["oracle_id"] for r in classified if r["has_rating"]] + [
        r["oracle_id"] for r in rated_outside_pool
    ]
    if len(rated_ids) != len(deck_ratings) or set(rated_ids) != set(deck_ratings):
        raise ValueError(f"rating preservation mismatch for {cfg.slug}")

    # Sensitivity checks on non-owned cards
    std_diff = 0
    scry_diff = 0
    for r in records:
        if r["ownership_status"] != "nicht_besitz":
            continue
        oid = r["oracle_id"]
        cap = r["cap_cents"]
        if type(cap) is not int:
            raise ValueError(f"invalid non-owned budget cap for {cfg.slug}")
        orig_in = (r["price_cents"] is not None) and (r["price_cents"] <= cap)
        std_c = prices.standard_only_cents.get(oid)
        scry_c = prices.scryfall_only_cents.get(oid)
        if std_c is not None and (std_c <= cap) != orig_in:
            std_diff += 1
        if scry_c is not None and (scry_c <= cap) != orig_in:
            scry_diff += 1

    bucket_counts = Counter(r["filter_bucket"] for r in records)
    relevant_rating_breakdown = Counter(r["rating_status"] for r in relevant)
    price_source_counts = Counter(
        r["price_source"] for r in records if r["ownership_status"] == "nicht_besitz"
    )
    active_finder_total = 0
    if finder_baseline:
        if cfg.slug == "chulane":
            active_finder_total = len(
                [
                    oid
                    for oid in (finder_baseline.get("chulane_build") or {})
                    if oid in legal_paper_pool
                ]
            )
            raw_finder_total = len(finder_baseline.get("chulane_build") or {})
        else:
            union_ids = set(finder_baseline.get("tam_build") or {}) | set(
                finder_baseline.get("tam_discovery_focused") or {}
            )
            active_finder_total = len([oid for oid in union_ids if oid in legal_paper_pool])
            raw_finder_total = len(union_ids)
    else:
        raw_finder_total = 0

    summary = {
        "commander": cfg.slug,
        "commander_name": cfg.name,
        "commander_oracle_id": cfg.oracle_id,
        "legal_paper_pool_total": len(legal_paper_pool),
        "previous_active_finder_count_raw": raw_finder_total,
        "previous_active_finder_count_deck_admissible": active_finder_total,
        "previous_rated_total": len(deck_ratings),
        "previous_rated_numeric": sum(
            1 for rec in deck_ratings.values() if rec.h_working is not None
        ),
        "previous_rated_hold": sum(
            1 for rec in deck_ratings.values() if rec.review_status == "hold"
        ),
        "previous_rated_reviewed": sum(
            1 for rec in deck_ratings.values() if rec.review_status == "reviewed"
        ),
        "previous_rated_single": sum(
            1 for rec in deck_ratings.values() if rec.review_status == "single"
        ),
        "new_relevant_total": len(relevant),
        "relevant_owned_total": bucket_counts["relevant_owned"],
        "relevant_owned_free": sum(1 for r in relevant if r["ownership_status"] == "besitz"),
        "relevant_owned_reserved": sum(
            1 for r in relevant if r["ownership_status"] == "besitz_reserviert"
        ),
        "relevant_unowned_in_budget": bucket_counts["relevant_unowned_in_budget"],
        "relevant_by_category": dict(Counter(r["budget_category"] for r in relevant)),
        "relevant_already_rated_total": sum(1 for r in relevant if r["has_rating"]),
        "relevant_already_rated_numeric": sum(
            1 for r in relevant if r["has_rating"] and r["h_working"] is not None
        ),
        "relevant_already_rated_hold": relevant_rating_breakdown["hold"],
        "relevant_already_rated_reviewed": relevant_rating_breakdown["reviewed"],
        "relevant_already_rated_single": relevant_rating_breakdown["single"],
        "relevant_unrated": relevant_rating_breakdown["unrated"],
        "relevant_unrated_or_partial_total": len(relevant_need_rating),
        "relevant_missing_from_active_finder": len(relevant_missing_finder),
        "relevant_in_active_finder": len(relevant) - len(relevant_missing_finder),
        "excluded_over_budget_total": len(over_rated) + len(over_unrated),
        "excluded_over_budget_rated": len(over_rated),
        "excluded_over_budget_rated_numeric": sum(
            1 for r in over_rated if r["h_working"] is not None
        ),
        "excluded_over_budget_rated_hold": sum(
            1 for r in over_rated if r["rating_status"] == "hold"
        ),
        "excluded_over_budget_unrated_saved": len(over_unrated),
        "unknown_price_unowned_total": len(unknown_price),
        "unknown_price_unowned_rated": sum(1 for r in unknown_price if r["has_rating"]),
        "unknown_price_unowned_unrated": sum(1 for r in unknown_price if not r["has_rating"]),
        "retained_outside_legal_paper_pool": len(rated_outside_pool),
        "retained_outside_legal_paper_pool_numeric": sum(
            1 for r in rated_outside_pool if r["h_working"] is not None
        ),
        "retained_outside_legal_paper_pool_hold": sum(
            1 for r in rated_outside_pool if r["review_status"] == "hold"
        ),
        "retained_outside_legal_paper_pool_reasons": dict(
            Counter(r["exclusion_reason"] for r in rated_outside_pool)
        ),
        "data_problem_rows_total": len(data_problems),
        "non_pool_excluded": {k: len(v) for k, v in excluded_non_pool.items()},
        "non_pool_excluded_samples": excluded_non_pool,
        "unowned_price_sources": dict(price_source_counts),
        "sensitivity_standard_only_budget_flips": std_diff,
        "sensitivity_scryfall_only_budget_flips": scry_diff,
        "ratings_sources": ratings.source_counts[cfg.slug],
    }

    return {
        "summary": summary,
        "relevant": relevant,
        "over_budget_rated": over_rated,
        "over_budget_unrated": over_unrated,
        "relevant_unrated_or_partial": relevant_need_rating,
        "relevant_missing_finder": relevant_missing_finder,
        "retained_outside_legal_paper_pool": rated_outside_pool,
        "data_problems": data_problems,
        "all_records": records,
    }


def _write_csv_and_jsonl(
    rows: Sequence[Mapping[str, Any]],
    csv_path: Path,
    jsonl_path: Path,
    columns: Sequence[str],
) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            flat = {
                k: ("; ".join(row[k]) if isinstance(row.get(k), list) else row.get(k))
                for k in columns
            }
            writer.writerow(flat)
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _md_escape(val: object) -> str:
    return str("" if val is None else val).replace("|", "\\|").replace("\n", " ")


def _render_md_table(
    title: str,
    intro: str,
    rows: Sequence[Mapping[str, Any]],
    columns: Sequence[tuple[str, str]],
) -> str:
    lines = [f"# {title}", "", intro, "", f"Anzahl Einträge: **{len(rows)}**", ""]
    if not rows:
        lines.append("_Keine Einträge vorhanden._")
        lines.append("")
        return "\n".join(lines)
    headers = " | ".join(label for label, _ in columns)
    sep = " | ".join("---" for _ in columns)
    lines.append(f"| {headers} |")
    lines.append(f"| {sep} |")
    for row in rows:
        vals = " | ".join(_md_escape(row.get(key)) for _, key in columns)
        lines.append(f"| {vals} |")
    lines.append("")
    return "\n".join(lines)


def _format_rating_ref(r: Mapping[str, Any]) -> str:
    status = r["rating_status"]
    if status == "hold":
        score = "HOLD (null)"
    elif r["h_working"] is not None:
        score = f"H {r['h_working']}"
    else:
        score = "unbewertet"
    return (
        f"{score} [{status}; Rolle: {r['rating_role']}; "
        f"Quelle: {r['rating_source']} / {r['rating_version']}]"
    )


def _render_combined_over_budget_rated_md(
    results: Mapping[str, Mapping[str, Any]],
    price_as_of: str,
) -> str:
    lines = [
        "# Bereits bewertete Karten außerhalb des Budgets (Erhaltungsliste)",
        "",
        f"Stand / Preisstichtag: **{price_as_of}** · Status: **Nur Dokumentation zur Prüfung — noch keine Karten entfernt und keine Bewertungen gelöscht oder geändert.**",
        "",
        "Diese Datei führt alle bereits bewerteten Karten des bisherigen Grundurteilsbestands auf, die **nicht im Eigenbestand** sind und deren günstiger regulärer Cardmarket-EUR-Trend **über der jeweiligen Budgetgrenze** liegt.",
        "Alle vorhandenen Bewertungen und Referenzen bleiben vollständig erhalten, falls eine Karte später gekauft wird oder ihr Preis sinkt.",
        "",
    ]
    for slug in ("chulane", "tam"):
        res = results[slug]
        s = res["summary"]
        rows = sorted(
            res["over_budget_rated"],
            key=lambda r: (-(r["price_cents"] or 0), r["name"]),
        )
        lines.append(f"## {s['commander_name']} (`{slug}`)")
        lines.append("")
        lines.append(
            f"- Aussortierte bereits bewertete Karten: **{len(rows)}** "
            f"(davon numerisch: **{s['excluded_over_budget_rated_numeric']}**, "
            f"HOLD: **{s['excluded_over_budget_rated_hold']}**)"
        )
        lines.append("")
        if not rows:
            lines.append("_Keine bereits bewerteten Karten außerhalb des Budgets._")
            lines.append("")
            continue
        lines.append(
            "| Kartenname | Oracle-ID | Kartentyp | Budgetklasse | Preis (Druck/Quelle) | Preisgrenze | Vorhandene Bewertung & Referenz | Finder-Status |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in rows:
            price_detail = f"{r['price_eur']} ({r['printing_ref'] or '-'}, {r['price_finish'] or '-'}, {r['price_source']})"
            lines.append(
                "| "
                + " | ".join(
                    _md_escape(x)
                    for x in (
                        r["name"],
                        r["oracle_id"],
                        r["type_line"],
                        r["budget_category"],
                        price_detail,
                        r["cap_eur"],
                        _format_rating_ref(r),
                        r["finder_status"],
                    )
                )
                + " |"
            )
        lines.append("")
    return "\n".join(lines)


def _render_summary_markdown(
    results: Mapping[str, Mapping[str, Any]],
    *,
    meta: Mapping[str, Any],
    include_local_paths: bool,
) -> str:
    ch = results["chulane"]["summary"]
    tm = results["tam"]["summary"]
    lines = [
        "# Gesamtauswertung: Commander-Studio Kartenpool-Filterung (Chulane & TAM)",
        "",
        f"- **Bezug:** Issue #2108 · Filterstand **{meta['generated_date']}**",
        f"- **Preisstichtag Cardmarket:** Price Guide `{meta['cardmarket_guide_created_at']}`, Product List `{meta['cardmarket_products_created_at']}`",
        f"- **Scryfall-Bulk-Stand:** Oracle `{meta['scryfall_oracle_updated_at']}`, Default Cards `{meta['scryfall_default_updated_at']}`",
        "- **Auftragsgrenze:** Ausschließlich Filterung, Kategorisierung und Dokumentation; keine Neubewertung, keine Löschung von Urteilen, keine Änderung am Finder oder an der Tierlist.",
        "",
        "## Filterregeln",
        "",
        "| Kategorie | Chulane (WUG) | TAM (WUBRG) |",
        "| --- | ---: | ---: |",
        "| Legale Karten aus Eigenbestand (`collection_1655`) | Preis egal | Preis egal |",
        "| Kreaturen (Nichtbesitz, inklusiv) | max. 5,00 € | max. 5,00 € |",
        "| Planeswalker (Nichtbesitz, inklusiv) | max. 2,00 € | max. 15,00 € |",
        "| Alle sonstigen Karten (Nichtbesitz, inklusiv) | max. 2,00 € | max. 5,00 € |",
        "",
        "## Gesamtauswertung nach Commander",
        "",
        "| Kennzahl | Chulane | TAM |",
        "| --- | ---: | ---: |",
        f"| Bisherige aktive Finder-Kartenanzahl (Studio BUILD / Fokus) | {ch['previous_active_finder_count_deck_admissible']:,} | {tm['previous_active_finder_count_deck_admissible']:,} |",
        f"| Bisherige Arbeitsbewertungen gesamt (numerisch + HOLD) | {ch['previous_rated_numeric']:,} + {ch['previous_rated_hold']} HOLD | {tm['previous_rated_numeric']:,} + {tm['previous_rated_hold']} HOLD |",
        f"| Vollständiger legaler Papier-Oracle-Kartenpool (ohne Commander) | {ch['legal_paper_pool_total']:,} | {tm['legal_paper_pool_total']:,} |",
        f"| **Neue relevante Kartenanzahl (gesamt)** | **{ch['new_relevant_total']:,}** | **{tm['new_relevant_total']:,}** |",
        f"| Davon legale Besitzkarten (gesamt / frei / reserviert) | {ch['relevant_owned_total']:,} ({ch['relevant_owned_free']:,} / {ch['relevant_owned_reserved']}) | {tm['relevant_owned_total']:,} ({tm['relevant_owned_free']:,} / {tm['relevant_owned_reserved']}) |",
        f"| Davon preislich zulässige Zukaufkarten | {ch['relevant_unowned_in_budget']:,} | {tm['relevant_unowned_in_budget']:,} |",
        f"| Bereits bewertete relevante Karten (numerisch + HOLD) | {ch['relevant_already_rated_numeric']:,} + {ch['relevant_already_rated_hold']} HOLD | {tm['relevant_already_rated_numeric']:,} + {tm['relevant_already_rated_hold']} HOLD |",
        f"| Davon relevant & mehrfach geprüft (`reviewed`) | {ch['relevant_already_rated_reviewed']:,} | {tm['relevant_already_rated_reviewed']:,} |",
        f"| Davon relevant & Einzelurteil (`single`, teilbewertet) | {ch['relevant_already_rated_single']:,} | {tm['relevant_already_rated_single']:,} |",
        f"| Noch komplett unbewertete relevante Karten | {ch['relevant_unrated']:,} | {tm['relevant_unrated']:,} |",
        f"| **Noch zu bewertende relevante Karten (unbewertet + HOLD)** | **{ch['relevant_unrated'] + ch['relevant_already_rated_hold']:,}** | **{tm['relevant_unrated'] + tm['relevant_already_rated_hold']:,}** |",
        f"| Noch nicht oder nur teilweise bewertete relevante Karten (`unrated + HOLD + single`) | {ch['relevant_unrated_or_partial_total']:,} | {tm['relevant_unrated_or_partial_total']:,} |",
        f"| Relevante Karten, die bisher im aktiven Finder fehlen | {ch['relevant_missing_from_active_finder']:,} | {tm['relevant_missing_from_active_finder']:,} |",
        f"| **Bereits bewertete aussortierte Karten (Urteil erhalten!)** | **{ch['excluded_over_budget_rated']:,}** | **{tm['excluded_over_budget_rated']:,}** |",
        f"| Altdaten außerhalb des legalen Papierpools (nur privat archiviert) | {ch['retained_outside_legal_paper_pool']:,} | {tm['retained_outside_legal_paper_pool']:,} |",
        f"| **Unbewertete aussortierte Karten (eingesparte zukünftige Bewertungen)** | **{ch['excluded_over_budget_unrated_saved']:,}** | **{tm['excluded_over_budget_unrated_saved']:,}** |",
        f"| Unbesitz-Karten mit ungeklärtem Preis (separat dokumentiert, nicht 0 €) | {ch['unknown_price_unowned_total']:,} | {tm['unknown_price_unowned_total']:,} |",
        "",
        "## Bewertungsabgleich ohne Doppelzählung",
        "",
        "Bewertungsschlüssel: Commander + Oracle-ID. Historische 6P/B3-Herkunft ist keine Filter- oder Bewertungsdimension.",
        "",
        f"- **Chulane:** Repo `comparison.jsonl.gz` ({ch['ratings_sources'].get('comparison_jsonl_gz', 0):,}) + Wheel `finder_working.json` ({ch['ratings_sources'].get('wheel_finder_working', 0):,}) = **{ch['previous_rated_numeric']:,} numerisch + {ch['previous_rated_hold']} HOLD** (0 Überschneidungen).",
        f"- **TAM:** Repo `comparison.jsonl.gz` ({tm['ratings_sources'].get('comparison_jsonl_gz', 0):,}) + Wheel `finder_working.json` ({tm['ratings_sources'].get('wheel_finder_working', 0):,}) + TAM-Breitkatalog-51 ({tm['ratings_sources'].get('tam_breitkatalog_51', 0):,}) = **{tm['previous_rated_numeric']:,} numerisch** (0 Überschneidungen).",
        f"- **Gesamtbestand:** **{ch['previous_rated_numeric'] + tm['previous_rated_numeric']:,} numerische Arbeitsbewertungen + {ch['previous_rated_hold'] + tm['previous_rated_hold']} HOLD** — vollständig auf relevante, über Budget erhaltene, preisunklare und historisch archivierte Fälle aufgeteilt.",
        "",
        "## Datenquellen, Integrität & Sensitivität",
        "",
        "| Quelle | Zeitstempel / Version | SHA-256 |",
        "| --- | --- | --- |",
    ]
    for src_name, src_meta in meta["sources"].items():
        lines.append(
            f"| {src_name} | `{src_meta.get('timestamp', '-')}` | `{src_meta.get('sha256', '-')}` |"
        )
    lines.extend(
        [
            "",
            f"- **Sammlung:** {meta['collection_total_rows']:,} aufgelöste Identitäten; {meta['collection_issues_count']} Datenhinweise.",
            f"- **Cardmarket-Produktnamensprüfung:** {meta['matched_cardmarket_printings']:,} verifizierte Druckzuordnungen; {meta['ambiguous_cardmarket_ids']} mehrdeutige `cardmarket_id`s; {meta['cardmarket_name_mismatches']} abgelehnte Namensabweichungen (verhindert z. B. Emblem-ID-Fehlzuordnungen); {meta['missing_in_products']} Drucke ohne Product-List-Eintrag; {meta['missing_in_guide']} ohne Price-Guide-Eintrag.",
            f"- **Preisquellenverteilung (Nichtbesitz, Chulane / TAM):** {ch['unowned_price_sources']} / {tm['unowned_price_sources']}",
            f"- **Sensitivität (nur `catalog._is_standard`-Drucke statt aller spielbaren Papierdrucke):** Budgetentscheidung ändert sich bei Chulane für **{ch['sensitivity_standard_only_budget_flips']:,}** und bei TAM für **{tm['sensitivity_standard_only_budget_flips']:,}** Nichtbesitz-Karten.",
            f"- **Sensitivität (nur Scryfall `prices.eur` ohne Cardmarket Price Guide):** Budgetentscheidung ändert sich bei Chulane für **{ch['sensitivity_scryfall_only_budget_flips']:,}** und bei TAM für **{tm['sensitivity_scryfall_only_budget_flips']:,}** Nichtbesitz-Karten.",
            "",
        ]
    )
    if include_local_paths:
        lines.extend(
            [
                "## Reproduktion",
                "",
                "```bash",
                "python -m scripts.analysis.card_pool_filter_2108 \\",
                "  --oracle <oracle-cards.jsonl.gz> \\",
                "  --default-cards <default-cards.jsonl.gz> \\",
                "  --cardmarket-guide <price_guide_1.json> \\",
                "  --cardmarket-products <products_singles_1.json> \\",
                "  --wheel-zip <CPL-2108-Studio-Wheel-fd6d36db.zip> \\",
                "  --tam51-zip <CPL-TAM-Breitkatalog-Arbeitsurteile-51-20261216.zip> \\",
                "  --out-dir <ausserhalb-repo-ausgabepfad>",
                "```",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Hinweise zum Datenschutz und zur Reproduktion",
                "",
                "- Im öffentlichen Repository liegen ausschließlich aggregierte Kennzahlen, Methodik und SHA-256-Prüfsummen — **keine** Einzelkartenpreise und **keine** privaten Einzelurteile.",
                "- Die vollständigen Einzellisten (`bewertete_karten_ausserhalb_budget.md`, alle CSV/JSONL/Markdown-Listen) liegen im lokalen Ausgabepaket.",
                "",
                "```bash",
                "python -m scripts.analysis.card_pool_filter_2108 \\",
                "  --oracle <oracle-cards.jsonl.gz> \\",
                "  --default-cards <default-cards.jsonl.gz> \\",
                "  --cardmarket-guide <price_guide_1.json> \\",
                "  --cardmarket-products <products_singles_1.json> \\",
                "  --wheel-zip <CPL-2108-Studio-Wheel-fd6d36db.zip> \\",
                "  --tam51-zip <CPL-TAM-Breitkatalog-Arbeitsurteile-51-20261216.zip> \\",
                "  --out-dir <ausserhalb-repo-ausgabepfad> \\",
                "  --public-summary-out docs/analysis-reports/card_pool_filter_2108_20261217.md",
                "```",
                "",
            ]
        )
    return "\n".join(lines)


def _assert_public_summary_clean(text: str) -> None:
    mail_domains = "|".join(
        (
            "gm" + "ail",
            "hot" + "mail",
            "ya" + "hoo",
            "out" + "look",
            "ic" + "loud",
            "gm" + "x",
            "we" + "b",
            "anth" + "ropic",
        )
    )
    model_tokens = "|".join(
        (
            "cl" + "aude",
            "anth" + "ropic",
            "open" + "ai",
            "g" + "pt-[0-9][a-z0-9-]*",
            "chat" + "gpt",
            "gem" + "ini",
            "cop" + "ilot",
            "op" + "us",
            "son" + "net",
            "hai" + "ku",
        )
    )
    forbidden = [
        r"/home/",
        r"/Users/",
        r"[A-Za-z]:\\",
        rf"[A-Za-z0-9._%+-]+@(?:{mail_domains})\.[A-Za-z]{{2,}}",
        rf"(?<![a-z0-9])(?:{model_tokens})(?![a-z0-9])",
    ]
    for pattern in forbidden:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            raise ValueError(
                f"public summary failed privacy check on pattern {pattern!r}: {match.group(0)!r}"
            )


def write_outputs(
    *,
    results: Mapping[str, Mapping[str, Any]],
    meta: Mapping[str, Any],
    out_dir: Path,
    public_summary_out: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> Path | None:
    resolved_out = out_dir.resolve()
    if resolved_out.is_relative_to(repo_root.resolve()):
        raise ValueError(
            f"Refusing to write per-card price/rating outputs inside repository: {resolved_out}"
        )
    resolved_out.mkdir(parents=True, exist_ok=True)

    summary_payload = {
        "meta": meta,
        "commanders": {slug: results[slug]["summary"] for slug in ("chulane", "tam")},
    }
    (resolved_out / "gesamtauswertung_kartenpool_2108.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (resolved_out / "gesamtauswertung_kartenpool_2108.md").write_text(
        _render_summary_markdown(results, meta=meta, include_local_paths=True),
        encoding="utf-8",
    )
    (resolved_out / "bewertete_karten_ausserhalb_budget.md").write_text(
        _render_combined_over_budget_rated_md(
            results, str(meta.get("cardmarket_guide_created_at") or meta["generated_date"])
        ),
        encoding="utf-8",
    )

    standard_cols = [
        "commander",
        "oracle_id",
        "name",
        "type_line",
        "layout",
        "color_identity",
        "budget_category",
        "cap_eur",
        "ownership_status",
        "owned_qty",
        "available_qty",
        "reserved_qty",
        "price_eur",
        "price_cents",
        "price_source",
        "price_finish",
        "printing_ref",
        "cardmarket_product_id",
        "price_as_of",
        "filter_bucket",
        "has_rating",
        "rating_status",
        "h_working",
        "rating_role",
        "rating_source",
        "rating_version",
        "finder_status",
        "in_active_finder",
        "is_land_control",
        "land_control_panel",
        "has_historical_4p_v4",
        "boundary_flags",
    ]
    problem_cols = [
        "problem_type",
        "oracle_id",
        "name",
        "type_line",
        "budget_category",
        "cap_eur",
        "ownership_status",
        "price_source",
        "has_rating",
        "rating_status",
        "h_working",
        "finder_status",
        "detail",
    ]

    md_cols_standard = [
        ("Kartenname", "name"),
        ("Oracle-ID", "oracle_id"),
        ("Kartentyp", "type_line"),
        ("Budgetklasse", "budget_category"),
        ("Besitz", "ownership_status"),
        ("Preis", "price_eur"),
        ("Grenze", "cap_eur"),
        ("Bewertung", "rating_status"),
        ("H", "h_working"),
        ("Finder-Status", "finder_status"),
    ]
    md_cols_problem = [
        ("Problemtyp", "problem_type"),
        ("Kartenname", "name"),
        ("Oracle-ID", "oracle_id"),
        ("Besitz", "ownership_status"),
        ("Bewertung", "rating_status"),
        ("H", "h_working"),
        ("Finder-Status", "finder_status"),
        ("Details", "detail"),
    ]

    for slug in ("chulane", "tam"):
        res = results[slug]
        specs = [
            (
                f"relevante_karten_{slug}",
                f"Relevante Karten nach Filterung ({slug})",
                "Alle legalen Besitzkarten sowie preislich zulässige Zukaufkarten.",
                sorted(res["relevant"], key=lambda r: r["name"]),
                standard_cols,
                md_cols_standard,
            ),
            (
                f"bewertete_karten_ausserhalb_budget_{slug}",
                f"Bereits bewertete Karten außerhalb Budget ({slug})",
                "Nicht besessene Karten über Budgetgrenze mit bestehender Grundbewertung (Urteil bleibt erhalten).",
                sorted(
                    res["over_budget_rated"], key=lambda r: (-(r["price_cents"] or 0), r["name"])
                ),
                standard_cols,
                md_cols_standard,
            ),
            (
                f"unbewertete_karten_ausserhalb_budget_{slug}",
                f"Unbewertete Karten außerhalb Budget ({slug})",
                "Nicht besessene unbewertete Karten über Budgetgrenze (eingesparte zukünftige Bewertungen).",
                sorted(
                    res["over_budget_unrated"], key=lambda r: (-(r["price_cents"] or 0), r["name"])
                ),
                standard_cols,
                md_cols_standard,
            ),
            (
                f"relevante_unbewertet_oder_teilbewertet_{slug}",
                f"Relevante Karten unbewertet oder teilbewertet ({slug})",
                "Relevante Karten mit Status `unrated`, `hold` oder `single` (noch kein vollständiges `reviewed`-Doppelurteil).",
                sorted(
                    res["relevant_unrated_or_partial"],
                    key=lambda r: (
                        {"unrated": 0, "hold": 1, "single": 2}[r["rating_status"]],
                        r["name"],
                    ),
                ),
                standard_cols,
                md_cols_standard,
            ),
            (
                f"relevante_im_finder_fehlend_{slug}",
                f"Relevante Karten, die im aktiven Finder fehlen ({slug})",
                "Relevante Karten außerhalb des bisherigen aktiven Studio-Finders.",
                sorted(res["relevant_missing_finder"], key=lambda r: r["name"]),
                standard_cols,
                md_cols_standard,
            ),
            (
                f"archiv_urteile_ausserhalb_regelpool_{slug}",
                f"Historische Urteile außerhalb des legalen Papierpools ({slug})",
                "Nur privates Archiv. Keine Zulassung, Freigabe oder Änderung des historischen H.",
                res["retained_outside_legal_paper_pool"],
                [
                    "deck",
                    "oracle_id",
                    "name",
                    "source_dataset",
                    "review_status",
                    "h_working",
                    "role",
                    "version",
                    "land_lane",
                    "limit_or_condition",
                    "reason_summary",
                    "exclusion_reason",
                ],
                [
                    ("Kartenname", "name"),
                    ("Oracle-ID", "oracle_id"),
                    ("Exklusion", "exclusion_reason"),
                    ("H", "h_working"),
                    ("Status", "review_status"),
                    ("Quelle", "source_dataset"),
                    ("Version", "version"),
                ],
            ),
            (
                f"datenprobleme_und_ungeklaerte_preise_{slug}",
                f"Datenprobleme und ungeklärte Preise ({slug})",
                "Karten mit unbekanntem Preis (nicht als 0 € behandelt), reservierten Kopien oder Typ-/Mehrseiten-Hinweisen.",
                sorted(res["data_problems"], key=lambda r: (r["problem_type"], str(r["name"]))),
                problem_cols,
                md_cols_problem,
            ),
        ]
        for stem, title, intro, rows, cols, md_cols in specs:
            _write_csv_and_jsonl(
                rows,
                resolved_out / f"{stem}.csv",
                resolved_out / f"{stem}.jsonl",
                cols,
            )
            (resolved_out / f"{stem}.md").write_text(
                _render_md_table(title, intro, rows, md_cols), encoding="utf-8"
            )

    manifest_lines = []
    for file_path in sorted(resolved_out.iterdir()):
        if file_path.is_file() and file_path.name != "MANIFEST.sha256":
            manifest_lines.append(f"{_sha256_file(file_path)}  {file_path.name}")
    (resolved_out / "MANIFEST.sha256").write_text(
        "\n".join(manifest_lines) + "\n", encoding="utf-8"
    )

    if public_summary_out is not None:
        summary_md = _render_summary_markdown(results, meta=meta, include_local_paths=False)
        _assert_public_summary_clean(summary_md)
        public_summary_out.parent.mkdir(parents=True, exist_ok=True)
        public_summary_out.write_text(summary_md, encoding="utf-8")
        return public_summary_out
    return None


def run_pipeline(
    *,
    oracle_path: Path,
    default_cards_path: Path,
    cardmarket_guide_path: Path,
    cardmarket_products_path: Path,
    collection_dir: Path,
    out_dir: Path,
    wheel_zip: Path | None = None,
    tam51_zip: Path | None = None,
    finder_baseline_path: Path | None = None,
    comparison_studio_dir: Path | None = None,
    v4_path: Path | None = None,
    public_summary_out: Path | None = None,
    verify_wheel_sha: bool = True,
) -> dict[str, Any]:
    oracle_cards = load_oracle_cards(oracle_path)
    prices = build_price_index(
        oracle_cards=oracle_cards,
        default_cards_path=default_cards_path,
        cardmarket_guide_path=cardmarket_guide_path,
        cardmarket_products_path=cardmarket_products_path,
    )
    collection = load_collection(collection_dir, oracle_cards)
    ratings = load_ratings(
        comparison_studio_dir=comparison_studio_dir,
        wheel_zip=wheel_zip,
        tam51_zip=tam51_zip,
        v4_path=v4_path,
        verify_wheel_sha=verify_wheel_sha,
    )
    finder_baseline = (
        json.loads(finder_baseline_path.read_text(encoding="utf-8"))
        if finder_baseline_path and finder_baseline_path.is_file()
        else None
    )

    results: dict[str, dict[str, Any]] = {
        slug: filter_commander_pool(
            cfg,
            oracle_cards=oracle_cards,
            prices=prices,
            collection=collection,
            ratings=ratings,
            finder_baseline=finder_baseline,
        )
        for slug, cfg in COMMANDER_CONFIGS.items()
    }

    sources_meta: dict[str, dict[str, str]] = {
        f"Scryfall Oracle ({oracle_path.name})": {
            "timestamp": catalog._date_from_name(oracle_path.name) or "unknown",
            "sha256": _sha256_file(oracle_path),
        },
        f"Scryfall Default ({default_cards_path.name})": {
            "timestamp": catalog._date_from_name(default_cards_path.name) or "unknown",
            "sha256": _sha256_file(default_cards_path),
        },
        f"Cardmarket Price Guide ({cardmarket_guide_path.name})": {
            "timestamp": str(prices.cardmarket_guide_created_at or "unknown"),
            "sha256": _sha256_file(cardmarket_guide_path),
        },
        f"Cardmarket Singles Product List ({cardmarket_products_path.name})": {
            "timestamp": str(prices.cardmarket_products_created_at or "unknown"),
            "sha256": _sha256_file(cardmarket_products_path),
        },
        "collection_1655 (01_CARD_IDENTITY + 05_INVENTORY_CURRENT)": {
            "timestamp": "2026-11-12",
            "sha256": _sha256_file(collection_dir / "05_INVENTORY_CURRENT.csv"),
        },
    }
    if wheel_zip is not None:
        sources_meta[wheel_zip.name] = {
            "timestamp": "2026-12-16",
            "sha256": _sha256_file(wheel_zip),
        }
    if tam51_zip is not None:
        sources_meta[tam51_zip.name] = {
            "timestamp": "2026-12-16",
            "sha256": _sha256_file(tam51_zip),
        }

    meta = {
        "generated_date": datetime.now(UTC).date().isoformat(),
        "cardmarket_guide_created_at": prices.cardmarket_guide_created_at,
        "cardmarket_products_created_at": prices.cardmarket_products_created_at,
        "scryfall_oracle_updated_at": catalog._date_from_name(oracle_path.name),
        "scryfall_default_updated_at": catalog._date_from_name(default_cards_path.name),
        "oracle_total_unique_ids": len(oracle_cards),
        "paper_playable_unique_ids": len(prices.paper_oracle_ids),
        "collection_total_rows": len(collection.all_entries),
        "collection_issues_count": len(collection.issues),
        "matched_cardmarket_printings": prices.matched_cardmarket_printings,
        "ambiguous_cardmarket_ids": len(prices.ambiguous_cardmarket_ids),
        "cardmarket_name_mismatches": len(prices.product_name_mismatches),
        "missing_in_products": prices.missing_in_products,
        "missing_in_guide": prices.missing_in_guide,
        "sources": sources_meta,
    }
    write_outputs(
        results=results,
        meta=meta,
        out_dir=out_dir,
        public_summary_out=public_summary_out,
    )
    return {
        "meta": meta,
        "chulane": results["chulane"]["summary"],
        "tam": results["tam"]["summary"],
    }


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--oracle", type=Path, required=True)
    p.add_argument("--default-cards", type=Path, required=True)
    p.add_argument("--cardmarket-guide", type=Path, required=True)
    p.add_argument("--cardmarket-products", type=Path, required=True)
    p.add_argument(
        "--collection-dir",
        type=Path,
        default=REPO_ROOT / "data/research/collection_1655",
    )
    p.add_argument("--wheel-zip", type=Path, default=None)
    p.add_argument("--tam51-zip", type=Path, default=None)
    p.add_argument("--finder-baseline", type=Path, default=None)
    p.add_argument(
        "--studio-dir",
        type=Path,
        default=REPO_ROOT / "src/commander_lab/studio",
    )
    p.add_argument(
        "--v4-path",
        type=Path,
        default=REPO_ROOT / "data/card_understanding/card_understanding_v4.jsonl",
    )
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--public-summary-out", type=Path, default=None)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    summary = run_pipeline(
        oracle_path=args.oracle,
        default_cards_path=args.default_cards,
        cardmarket_guide_path=args.cardmarket_guide,
        cardmarket_products_path=args.cardmarket_products,
        collection_dir=args.collection_dir,
        out_dir=args.out_dir,
        wheel_zip=args.wheel_zip,
        tam51_zip=args.tam51_zip,
        finder_baseline_path=args.finder_baseline,
        comparison_studio_dir=args.studio_dir,
        v4_path=args.v4_path,
        public_summary_out=args.public_summary_out,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
