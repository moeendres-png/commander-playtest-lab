"""Studio Finder relevant card pool projection and reversible over-budget hiding (#2108).

Integrates the filtered Chulane (WUG) and TAM (WUBRG) card pools into Studio without
deleting any existing working judgments and without leaking raw EUR prices into Chulane
views, H scores, or S-F tier assignment:

- Owned legal cards stay in the pool regardless of price.
- Price-eligible unowned cards (Chulane: creatures <= 5 EUR, others <= 2 EUR;
  TAM: planeswalkers <= 15 EUR, others <= 5 EUR) are admitted.
- Cards with unknown price remain explicitly ``price_unknown`` (never 0 EUR).
- Rated and unrated over-budget unowned cards are reversibly hidden (``over_budget_hidden``)
  and never deleted from the rating store.
- Brackets (3, 4, 5) and table sizes (6, 7, 8) remain strictly separated (no transfer).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from contextlib import closing
from pathlib import Path
from typing import Final, Literal
from uuid import UUID

from . import card_assessments, catalog, rating_release_gate
from . import curated_snapshot as source
from .decks import color_set
from .images import _parse_keywords, valid_image_url
from .store import DATABASE_NAME, StudioStore, studio_data_dir

COMMANDERS: Final[dict[str, str]] = {
    "chulane": "Chulane, Teller of Tales",
    "tam": "Tam, the Possibility",
}
COMMANDER_ORACLE_IDS: Final[dict[str, str]] = {
    "chulane": "ebf7ce9b-9e5e-4557-9e28-76556997f0ee",
    "tam": "c92c7744-0c92-4a36-9ada-4ffca812009e",
}
COMMANDER_IDENTITIES: Final[dict[str, frozenset[str]]] = {
    "chulane": frozenset({"W", "U", "G"}),
    "tam": frozenset({"W", "U", "B", "R", "G"}),
}

POOL_STATUS_OWNED: Final = "relevant_owned"
POOL_STATUS_WITHIN_BUDGET: Final = "relevant_within_budget"
POOL_STATUS_OVER_BUDGET_HIDDEN: Final = "over_budget_hidden"
POOL_STATUS_PRICE_UNKNOWN: Final = "price_unknown"
POOL_STATUS_UNCLASSIFIED: Final = "unclassified_no_local_price"

_AUXILIARY_TYPES: Final[frozenset[str]] = frozenset(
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
_COSTLESS_MELD_LAND_FRONTS: Final[frozenset[str]] = frozenset(
    {"Argoth, Sanctum of Nature", "Hanweir Battlements"}
)
_COMBINED_MELD_NAMES: Final[frozenset[str]] = frozenset(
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

_MULTIFACE_LAYOUTS: Final[frozenset[str]] = frozenset(
    {"modal_dfc", "transform", "adventure", "prepare", "split", "flip", "meld"}
)


def _canonical_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _face_type_sets(type_line: str) -> list[set[str]]:
    faces = type_line.split(" // ")
    out: list[set[str]] = []
    for face in faces:
        clean = face.replace(" \u2013 ", " — ").replace(" - ", " — ")
        head = clean.partition("—")[0]
        out.append({tok.casefold() for tok in head.split()})
    return out


def has_deck_front(name: str, layout: str, type_line: str) -> bool:
    """True when card is an admissible main-deck front face (no tokens, emblems, meld results)."""
    lay = layout.strip().casefold()
    if not lay or not name or not type_line:
        return False
    if (
        lay in catalog._SKIPPED_LAYOUTS
        or lay in _AUXILIARY_TYPES
        or lay in {"attraction", "contraption"}
    ):
        return False
    front_face = type_line.split("//", 1)[0].replace(" \u2013 ", " — ").replace(" - ", " — ")
    head, _, subtypes = front_face.casefold().partition("—")
    types = set(head.split())
    if types & _AUXILIARY_TYPES:
        return False
    if "artifact" in types and {"attraction", "contraption"} & set(subtypes.split()):
        return False
    if lay == "meld":
        if name in _COMBINED_MELD_NAMES:
            return False
        if "land" in types and name not in _COSTLESS_MELD_LAND_FRONTS and " // " not in type_line:
            return False
    return True


def budget_cap_cents(
    deck: str, type_line: str | None, layout: str = ""
) -> tuple[Literal["Kreatur", "Planeswalker", "Sonstige"], int]:
    """Return (budget_category, cap_cents) matching the 2026-12-17 filter rules exactly."""
    if deck not in COMMANDERS:
        raise ValueError(f"unsupported commander deck: {deck!r}")
    tl = str(type_line or "")
    lay = str(layout or "").strip().casefold()
    face_types = _face_type_sets(tl)
    front_types = face_types[0] if face_types else set()
    back_types = face_types[1:]

    if deck == "tam":
        if any("planeswalker" in ft for ft in face_types):
            return "Planeswalker", 1500
        front_is_creature = "creature" in front_types and "land" not in front_types
        back_mdfc_creature = lay == "modal_dfc" and any(
            "creature" in bt and "land" not in bt for bt in back_types
        )
        if front_is_creature or back_mdfc_creature:
            return "Kreatur", 500
        return "Sonstige", 500

    # Chulane: castable creature spells <= 5 EUR (excludes Land Creatures like Dryad Arbor);
    # Planeswalkers and all other types <= 2 EUR.
    front_is_creature = "creature" in front_types and "land" not in front_types
    back_mdfc_creature = lay == "modal_dfc" and any(
        "creature" in bt and "land" not in bt for bt in back_types
    )
    if front_is_creature or back_mdfc_creature:
        return "Kreatur", 500
    if any("planeswalker" in ft for ft in face_types):
        return "Planeswalker", 200
    return "Sonstige", 200


def _existing_tables(db: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in db.execute(
            "SELECT name FROM sqlite_schema WHERE type IN ('table', 'view')"
        ).fetchall()
    }


def _as_int(value: object, default: int = 0) -> int:
    return value if type(value) is int else default


def _as_opt_int(value: object) -> int | None:
    return value if type(value) is int else None


def _as_opt_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _as_str_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(x) for x in value]
    return []


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _verify_overlay_manifest(pool_dir: Path) -> None:
    manifest_path = pool_dir / "MANIFEST.sha256"
    if not manifest_path.is_file():
        return
    expected_map: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"malformed MANIFEST.sha256 line: {stripped!r}")
        expected_map[parts[1]] = parts[0]
    for fname, expected_sha in expected_map.items():
        target = pool_dir / fname
        if target.is_file():
            actual = _sha256_file(target)
            if actual != expected_sha:
                raise ValueError(f"finder_pool_2108 checksum mismatch for {fname}")


def _map_overlay_bucket(row: Mapping[str, object]) -> str:
    problem = str(row.get("problem_type") or "")
    bucket = str(row.get("filter_bucket") or "")
    if problem == "preis_unbekannt" or bucket == "unknown_price_unowned":
        return POOL_STATUS_PRICE_UNKNOWN
    if bucket == "relevant_owned" or str(row.get("ownership_status") or "").startswith("besitz"):
        return POOL_STATUS_OWNED
    if bucket == "relevant_unowned_in_budget":
        return POOL_STATUS_WITHIN_BUDGET
    if bucket in {"excluded_over_budget_rated", "excluded_over_budget_unrated"}:
        return POOL_STATUS_OVER_BUDGET_HIDDEN
    if row.get("in_budget") is True:
        return POOL_STATUS_WITHIN_BUDGET
    if row.get("in_budget") is False:
        return POOL_STATUS_OVER_BUDGET_HIDDEN
    return POOL_STATUS_PRICE_UNKNOWN


def _iter_jsonl_rows(path: Path) -> Iterable[dict[str, object]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            raw = line.strip()
            if not raw:
                continue
            obj = json.loads(raw)
            if isinstance(obj, dict):
                yield obj


def load_local_pool_overlay(
    data_folder: Path | None, deck: str
) -> tuple[dict[str, dict[str, object]], dict[str, object] | None]:
    """Load non-price pool classification and preserved working status from owner-local JSONL."""
    if deck not in COMMANDERS:
        raise ValueError(f"unsupported commander deck: {deck!r}")
    if data_folder is None:
        return {}, None
    pool_dir = Path(data_folder) / "finder_pool_2108"
    if not pool_dir.is_dir():
        return {}, None

    _verify_overlay_manifest(pool_dir)

    overlay_summary: dict[str, object] | None = None
    summary_path = pool_dir / "gesamtauswertung_kartenpool_2108.json"
    if summary_path.is_file():
        raw_sum = json.loads(summary_path.read_text(encoding="utf-8"))
        if isinstance(raw_sum, Mapping):
            cmd_map = raw_sum.get("commanders")
            if isinstance(cmd_map, Mapping) and isinstance(cmd_map.get(deck), Mapping):
                overlay_summary = dict(cmd_map[deck])

    # Load from highest-authoritative to supplemental without ever storing raw EUR prices.
    candidate_files = (
        pool_dir / f"relevante_karten_{deck}.jsonl",
        pool_dir / f"bewertete_karten_ausserhalb_budget_{deck}.jsonl",
        pool_dir / f"relevante_unbewertet_oder_teilbewertet_{deck}.jsonl",
        pool_dir / f"relevante_im_finder_fehlend_{deck}.jsonl",
        pool_dir / f"unbewertete_karten_ausserhalb_budget_{deck}.jsonl",
        pool_dir / f"datenprobleme_und_ungeklaerte_preise_{deck}.jsonl",
    )

    records: dict[str, dict[str, object]] = {}
    for path in candidate_files:
        if not path.is_file():
            continue
        for row in _iter_jsonl_rows(path):
            row_deck = row.get("commander")
            if row_deck is not None and row_deck != deck:
                continue
            oid = row.get("oracle_id")
            if not _canonical_uuid(oid):
                continue
            oid_str = str(oid)
            problem = str(row.get("problem_type") or "")
            if problem and problem != "preis_unbekannt" and oid_str in records:
                # Non-price problem notes (e.g. reserved copy, multiface flag) do not override pool bucket.
                continue

            pool_status = _map_overlay_bucket(row)
            has_rating = bool(row.get("has_rating"))
            rating_status = str(row.get("rating_status") or "unrated")
            raw_h = row.get("h_working")
            h_working = (
                int(raw_h)
                if (type(raw_h) is int and 0 <= raw_h <= 100 and raw_h % 5 == 0)
                else None
            )
            if deck == "chulane" and oid_str == rating_release_gate.CARPET_OF_FLOWERS_OID:
                h_working = None
                rating_status = "hold"
                has_rating = True

            existing = records.get(oid_str)
            if existing is not None:
                # Keep higher-priority pool_status, and enrich rating if missing.
                if (
                    existing.get("pool_status") == POOL_STATUS_PRICE_UNKNOWN
                    and pool_status != POOL_STATUS_PRICE_UNKNOWN
                ):
                    existing["pool_status"] = pool_status
                    existing["in_budget"] = row.get("in_budget")
                if not existing.get("has_rating") and has_rating:
                    existing["has_rating"] = has_rating
                    existing["rating_status"] = rating_status
                    existing["h_working"] = h_working
                    existing["rating_role"] = str(row.get("rating_role") or "")
                    existing["rating_source"] = str(row.get("rating_source") or "")
                    existing["rating_version"] = str(row.get("rating_version") or "")
                    existing["rating_limit"] = (
                        str(row["rating_limit"]) if row.get("rating_limit") else None
                    )
                continue

            type_line = str(row.get("type_line") or "")
            layout = str(row.get("layout") or "")
            budget_cat = str(
                row.get("budget_category") or budget_cap_cents(deck, type_line, layout)[0]
            )
            records[oid_str] = {
                "oracle_id": oid_str,
                "name": str(row.get("name") or ""),
                "type_line": type_line,
                "layout": layout,
                "color_identity": str(row.get("color_identity") or ""),
                "ownership_status": str(row.get("ownership_status") or "nicht_besitz"),
                "owned_qty": _as_int(
                    row.get("owned_qty"), 1 if pool_status == POOL_STATUS_OWNED else 0
                ),
                "available_qty": _as_int(row.get("available_qty")),
                "reserved_qty": _as_int(row.get("reserved_qty")),
                "pool_status": pool_status,
                "budget_category": budget_cat,
                "in_budget": row.get("in_budget"),
                "has_rating": has_rating,
                "rating_status": rating_status,
                "h_working": h_working,
                "rating_role": str(row.get("rating_role") or ""),
                "rating_source": str(row.get("rating_source") or ""),
                "rating_version": str(row.get("rating_version") or ""),
                "rating_limit": str(row["rating_limit"]) if row.get("rating_limit") else None,
            }

    return records, overlay_summary


def classify_store_pool(
    db: sqlite3.Connection,
    deck: str,
    *,
    overlay: Mapping[str, Mapping[str, object]] | None = None,
) -> dict[str, dict[str, object]]:
    """Classify legal cards from local SQLite store + non-price overlay (never reads prices)."""
    if deck not in COMMANDERS:
        raise ValueError(f"unsupported commander deck: {deck!r}")
    commander_name = COMMANDERS[deck]
    commander_oid = COMMANDER_ORACLE_IDS[deck]
    identity = COMMANDER_IDENTITIES[deck]
    tables = _existing_tables(db)

    owned_by_oid: dict[str, dict[str, object]] = {}
    if {"card_fact", "inventory"} <= tables:
        for row in db.execute(
            "SELECT c.card_id, c.oracle_id, c.oracle_name, c.color_identity, c.type_line, "
            "c.mana_cost, i.owned_lower_bound, i.available_lower_bound, i.reserved "
            "FROM card_fact c JOIN inventory i USING (card_id) "
            "WHERE c.commander_legal = 1 AND c.oracle_name <> ?",
            (commander_name,),
        ):
            oid = str(row[1] or "")
            if not _canonical_uuid(oid) or oid == commander_oid:
                continue
            ci = color_set(str(row[3] or ""))
            if not (ci <= identity):
                continue
            owned_qty = int(row[6] or 0)
            if owned_qty <= 0:
                continue
            owned_by_oid[oid] = {
                "card_id": str(row[0]),
                "oracle_id": oid,
                "name": str(row[2]),
                "color_identity": "".join(sorted(ci, key="WUBRG".index)) or "C",
                "type_line": str(row[4] or ""),
                "mana_cost": str(row[5] or ""),
                "owned_qty": owned_qty,
                "available_qty": int(row[7] or 0),
                "reserved_qty": int(row[8] or 0),
            }

    paper_flags: dict[str, int] = {}
    if "scryfall_card_paper" in tables:
        for row in db.execute("SELECT oracle_id, in_paper FROM scryfall_card_paper"):
            paper_flags[str(row[0])] = int(row[1])

    scry_rows: dict[str, dict[str, object]] = {}
    if "scryfall_card" in tables:
        cols = {str(r[1]) for r in db.execute("PRAGMA table_info(scryfall_card)").fetchall()}
        select_fields = [
            "oracle_id",
            "name",
            "type_line",
            "mana_cost",
            "keywords",
            "image_front",
            "image_back",
            "layout" if "layout" in cols else "'normal' AS layout",
            "color_identity" if "color_identity" in cols else "'' AS color_identity",
            "commander_legality"
            if "commander_legality" in cols
            else "'legal' AS commander_legality",
        ]
        for row in db.execute(f"SELECT {', '.join(select_fields)} FROM scryfall_card"):
            oid = str(row[0] or "")
            if not _canonical_uuid(oid) or oid == commander_oid:
                continue
            if str(row[9] or "") != "legal":
                continue
            if paper_flags.get(oid, 1) == 0:
                continue
            name = str(row[1] or "")
            type_line = str(row[2] or "")
            layout = str(row[7] or "normal")
            if not has_deck_front(name, layout, type_line):
                continue
            ci = color_set(str(row[8] or ""))
            if row[8] is not None and str(row[8]).strip() != "" and not (ci <= identity):
                continue
            scry_rows[oid] = {
                "oracle_id": oid,
                "name": name,
                "type_line": type_line,
                "mana_cost": str(row[3] or ""),
                "keywords": [
                    k for k in _parse_keywords(row[4]) if k in {"Landfall", "Proliferate"}
                ],
                "image_url_front": valid_image_url(row[5]),
                "image_url_back": valid_image_url(row[6]),
                "layout": layout,
                "color_identity": "".join(sorted(ci, key="WUBRG".index)) or "C",
            }

    classified: dict[str, dict[str, object]] = {}
    all_oids = set(owned_by_oid) | set(scry_rows)
    if overlay:
        all_oids |= set(overlay)

    for oid in sorted(all_oids):
        if oid == commander_oid:
            continue
        owned = owned_by_oid.get(oid)
        scry = scry_rows.get(oid)
        ov = overlay.get(oid) if overlay else None

        name = str(
            (owned and owned["name"]) or (scry and scry["name"]) or (ov and ov.get("name")) or ""
        )
        type_line = str(
            (owned and owned["type_line"])
            or (scry and scry["type_line"])
            or (ov and ov.get("type_line"))
            or ""
        )
        layout = str((scry and scry["layout"]) or (ov and ov.get("layout")) or "normal")
        budget_cat, _ = budget_cap_cents(deck, type_line, layout)

        if owned is not None:
            pool_status = POOL_STATUS_OWNED
            in_budget: bool | None = None
            ownership_status = (
                "besitz_reserviert" if _as_int(owned.get("reserved_qty")) > 0 else "besitz"
            )
        elif ov is not None and ov.get("pool_status") in {
            POOL_STATUS_OWNED,
            POOL_STATUS_WITHIN_BUDGET,
            POOL_STATUS_OVER_BUDGET_HIDDEN,
            POOL_STATUS_PRICE_UNKNOWN,
        }:
            pool_status = str(ov["pool_status"])
            in_budget = _as_opt_bool(ov.get("in_budget"))
            ownership_status = str(ov.get("ownership_status") or "nicht_besitz")
        else:
            pool_status = POOL_STATUS_PRICE_UNKNOWN
            in_budget = None
            ownership_status = "nicht_besitz"

        classified[oid] = {
            "oracle_id": oid,
            "name": name,
            "type_line": type_line,
            "layout": layout,
            "mana_cost": str((owned and owned["mana_cost"]) or (scry and scry["mana_cost"]) or ""),
            "keywords": _as_str_list(scry["keywords"]) if scry else [],
            "image_url_front": scry["image_url_front"] if scry else None,
            "image_url_back": scry["image_url_back"] if scry else None,
            "color_identity": str(
                (owned and owned["color_identity"])
                or (scry and scry["color_identity"])
                or (ov and ov.get("color_identity"))
                or ""
            ),
            "budget_category": budget_cat,
            "pool_status": pool_status,
            "in_budget": in_budget,
            "ownership_status": ownership_status,
            "owned": owned is not None or ownership_status.startswith("besitz"),
            "owned_qty": _as_int(owned.get("owned_qty"))
            if owned is not None
            else (_as_int(ov.get("owned_qty")) if ov is not None else 0),
            "free": _as_int(owned.get("available_qty"))
            if owned is not None
            else (_as_int(ov.get("available_qty")) if ov is not None else 0),
            "reserved": _as_int(owned.get("reserved_qty"))
            if owned is not None
            else (_as_int(ov.get("reserved_qty")) if ov is not None else 0),
            "card_id": owned["card_id"] if owned is not None else f"scryfall:{oid}",
            "land": "land" in type_line.split("//", 1)[0].casefold(),
        }

    return classified


def _load_usage_by_oid(
    db: sqlite3.Connection,
    commander_name: str,
    oid_to_name: Mapping[str, str],
) -> dict[str, dict[str, card_assessments._Observation]]:
    tables = _existing_tables(db)
    if not ({"card_signal", "source"} <= tables):
        return {}
    name_counts = Counter(oid_to_name.values())
    unique_name_to_oid = {
        name: oid for oid, name in oid_to_name.items() if name and name_counts[name] == 1
    }
    return card_assessments._usage(db, commander_name, unique_name_to_oid)


def finder_pool_board(
    deck: str,
    players: int,
    bracket: int,
    folder: str | Path | None,
    studio: Path = source.STUDIO,
    *,
    include_hidden: bool = False,
) -> dict[str, object]:
    """Build context-isolated Finder board integrating the filtered card pool and release gate."""
    deck, players, bracket = rating_release_gate.validate_context(deck, players, bracket)
    data_path = Path(folder) if folder is not None else studio_data_dir()
    release_gate = rating_release_gate.evaluate_release_gate(
        deck, players, bracket, data_folder=data_path
    )
    live_sf = bool(release_gate["live_sf_tiers_enabled"])

    qualified_scores = (
        rating_release_gate.load_qualified_ratings(data_path, deck, players, bracket)
        if live_sf
        else None
    )
    overlay_records, overlay_summary = load_local_pool_overlay(data_path, deck)

    scores: dict[str, dict[str, object]] = {}
    context_status = "unrated_context_no_transfer"
    if qualified_scores is not None:
        scores = qualified_scores
        context_status = "qualified_live_sf"
    elif (players, bracket) == (6, 3):
        sealed = card_assessments.snapshot(deck, studio)
        for oid, row in sealed.items():
            scores[oid] = {
                "oracle_id": oid,
                "name": row["name"],
                "land": bool(row["land"]),
                "role": row["role"],
                "reason": row["reason"],
                "limit": row["limit"],
                "h": row["h"],
                "tier": None,
                "status": row["status"],
                "version": row["version"],
                "source": f"comparison_{row['version']}",
            }
        # Merge preserved local working judgments (e.g. Wheel/Breitkatalog over-budget or
        # supplemental rows) as working-only without touching sealed rows or activating tiers.
        for oid, ov in overlay_records.items():
            if oid in scores or not ov.get("has_rating"):
                continue
            status = str(ov.get("rating_status") or "single")
            h_val = ov.get("h_working")
            if deck == "chulane" and oid == rating_release_gate.CARPET_OF_FLOWERS_OID:
                status = "hold"
                h_val = None
            elif status not in {"reviewed", "single", "hold"}:
                status = "single"
            scores[oid] = {
                "oracle_id": oid,
                "name": str(ov.get("name") or ""),
                "land": "land" in str(ov.get("type_line") or "").split("//", 1)[0].casefold(),
                "role": str(ov.get("rating_role") or ""),
                "reason": "",
                "limit": ov.get("rating_limit"),
                "h": h_val,
                "tier": None,
                "status": status,
                "version": str(ov.get("rating_version") or "local-overlay"),
                "source": str(ov.get("rating_source") or "local_overlay"),
            }
        context_status = "working_evidence_only_6p_b3"

    store_classified: dict[str, dict[str, object]] = {}
    usage_by_oid: dict[str, dict[str, card_assessments._Observation]] = {}
    collection_available = False
    db_path = data_path / DATABASE_NAME
    if db_path.is_file():
        try:
            with closing(
                sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                store_classified = classify_store_pool(db, deck, overlay=overlay_records)
                name_map = {oid: str(entry["name"]) for oid, entry in store_classified.items()}
                for oid, sc_item in scores.items():
                    name_map.setdefault(oid, str(sc_item.get("name") or ""))
                usage_by_oid = _load_usage_by_oid(db, COMMANDERS[deck], name_map)
                collection_available = "inventory" in _existing_tables(db)
        except (sqlite3.Error, OSError, ValueError):
            store_classified = {}

    if not store_classified and overlay_records:
        for oid, ov in overlay_records.items():
            tl = str(ov.get("type_line") or "")
            store_classified[oid] = {
                "oracle_id": oid,
                "name": str(ov.get("name") or ""),
                "type_line": tl,
                "layout": str(ov.get("layout") or "normal"),
                "mana_cost": "",
                "keywords": [],
                "image_url_front": None,
                "image_url_back": None,
                "color_identity": str(ov.get("color_identity") or ""),
                "budget_category": str(ov.get("budget_category") or "Sonstige"),
                "pool_status": str(ov.get("pool_status") or POOL_STATUS_PRICE_UNKNOWN),
                "in_budget": ov.get("in_budget"),
                "ownership_status": str(ov.get("ownership_status") or "nicht_besitz"),
                "owned": str(ov.get("ownership_status") or "").startswith("besitz"),
                "owned_qty": _as_int(ov.get("owned_qty")),
                "free": _as_int(ov.get("available_qty")),
                "reserved": _as_int(ov.get("reserved_qty")),
                "card_id": f"scryfall:{oid}",
                "land": "land" in tl.split("//", 1)[0].casefold(),
            }

    all_oids = set(store_classified) | set(scores)
    all_rows: list[dict[str, object]] = []
    status_counts: Counter[str] = Counter()
    rating_counts: Counter[str] = Counter()
    over_budget_rated_preserved = 0
    price_unknown_count = 0

    for oid in all_oids:
        card_row: Mapping[str, object] | None = store_classified.get(oid)
        score_row: Mapping[str, object] | None = scores.get(oid)
        name = str((card_row and card_row["name"]) or (score_row and score_row["name"]) or "")
        if not name:
            continue
        pool_status = str((card_row and card_row["pool_status"]) or POOL_STATUS_UNCLASSIFIED)
        rating_status = str((score_row and score_row["status"]) or "unrated")
        raw_h = score_row.get("h") if score_row is not None else None
        board_h: int | None = _as_opt_int(raw_h)
        tier_val = (
            rating_release_gate.h_to_sf_tier(board_h)
            if (live_sf and rating_status == "reviewed" and board_h is not None)
            else None
        )
        if deck == "chulane" and oid == rating_release_gate.CARPET_OF_FLOWERS_OID and not live_sf:
            board_h = None
            tier_val = None
            rating_status = "hold"

        status_counts[pool_status] += 1
        rating_counts[rating_status] += 1
        if pool_status == POOL_STATUS_OVER_BUDGET_HIDDEN and rating_status != "unrated":
            over_budget_rated_preserved += 1
        if pool_status == POOL_STATUS_PRICE_UNKNOWN:
            price_unknown_count += 1

        row_obj: dict[str, object] = {
            "oracle_id": oid,
            "name": name,
            "card_id": str((card_row and card_row["card_id"]) or f"scryfall:{oid}"),
            "type_line": str((card_row and card_row["type_line"]) or ""),
            "layout": str((card_row and card_row["layout"]) or "normal"),
            "mana_cost": str((card_row and card_row["mana_cost"]) or ""),
            "keywords": _as_str_list(card_row["keywords"]) if card_row else [],
            "color_identity": str((card_row and card_row["color_identity"]) or ""),
            "land": bool(
                (card_row and card_row["land"]) or (score_row and score_row.get("land", False))
            ),
            "pool_status": pool_status,
            "budget_category": str((card_row and card_row["budget_category"]) or "Sonstige"),
            "in_budget": card_row["in_budget"] if card_row else None,
            "ownership_status": str((card_row and card_row["ownership_status"]) or "nicht_besitz"),
            "owned": bool(card_row and card_row["owned"]),
            "free": _as_int(card_row.get("free")) if card_row else 0,
            "reserved": _as_int(card_row.get("reserved")) if card_row else 0,
            "status": rating_status,
            "h": board_h,
            "tier": tier_val,
            "role": str((score_row and score_row.get("role")) or ""),
            "reason": str((score_row and score_row.get("reason")) or ""),
            "limit": score_row.get("limit") if score_row else None,
            "version": str((score_row and score_row.get("version")) or "unrated"),
            "image_url_front": card_row["image_url_front"] if card_row else None,
            "image_url_back": card_row["image_url_back"] if card_row else None,
            "observations": usage_by_oid.get(oid, {}),
        }
        all_rows.append(row_obj)

    all_rows.sort(key=lambda r: (str(r["name"]).casefold(), str(r["oracle_id"])))
    visible_rows = (
        all_rows
        if include_hidden
        else [r for r in all_rows if r["pool_status"] != POOL_STATUS_OVER_BUDGET_HIDDEN]
    )
    hidden_count = sum(1 for r in all_rows if r["pool_status"] == POOL_STATUS_OVER_BUDGET_HIDDEN)

    return {
        "schema": "cpl.finder_pool_board.v1",
        "deck": deck,
        "commander": COMMANDERS[deck],
        "commander_oracle_id": COMMANDER_ORACLE_IDS[deck],
        "players": players,
        "bracket": bracket,
        "context_id": f"{deck}_{players}p_b{bracket}",
        "context_status": context_status,
        "no_cross_context_transfer": (players, bracket) != (6, 3) and not live_sf,
        "evidence_only": not live_sf,
        "h_determines_tier_alone": True,
        "separate_signals": ["deck_fit", "usage", "price", "ownership", "simulation"],
        "release_gate": release_gate,
        "collection_available": collection_available,
        "include_hidden": include_hidden,
        "counts": {
            "total_catalog_rows": len(all_rows),
            "visible_rows": len(visible_rows),
            "relevant_active": (
                status_counts[POOL_STATUS_OWNED] + status_counts[POOL_STATUS_WITHIN_BUDGET]
            ),
            "relevant_owned": status_counts[POOL_STATUS_OWNED],
            "relevant_within_budget": status_counts[POOL_STATUS_WITHIN_BUDGET],
            "over_budget_hidden": hidden_count,
            "over_budget_rated_preserved": over_budget_rated_preserved,
            "price_unknown": price_unknown_count,
            "unclassified_no_local_price": status_counts[POOL_STATUS_UNCLASSIFIED],
            "reviewed": rating_counts["reviewed"],
            "single": rating_counts["single"],
            "hold": rating_counts["hold"],
            "unrated": rating_counts["unrated"],
        },
        "overlay_summary": overlay_summary,
        "rows": visible_rows,
    }


def relevant_unowned_for_builder(
    store: StudioStore,
    commander_names: Sequence[str],
    *,
    include_hidden_over_budget: bool = False,
) -> tuple[str, dict[str, str], dict[str, int]]:
    """Return (deck_slug, status_by_oracle_id, aggregate_counts) for BUILD relevant_pool mode."""
    if len(commander_names) != 1:
        raise ValueError("relevant_pool requires a single commander (Chulane or TAM)")
    target = str(commander_names[0])
    slug = next((k for k, name in COMMANDERS.items() if name == target), None)
    if slug is None:
        raise ValueError(f"relevant_pool supports only Chulane or TAM, got {target!r}")

    data_dir = store.path.parent if store.path is not None else None
    overlay_records, _ = load_local_pool_overlay(data_dir, slug)
    classified = classify_store_pool(store.connection, slug, overlay=overlay_records)
    status_by_oid: dict[str, str] = {}
    counts: Counter[str] = Counter()
    for oid, row in classified.items():
        st = str(row["pool_status"])
        status_by_oid[oid] = st
        counts[st] += 1
    if not include_hidden_over_budget:
        counts["hidden_omitted"] = counts[POOL_STATUS_OVER_BUDGET_HIDDEN]
    else:
        counts["hidden_omitted"] = 0
    return slug, status_by_oid, dict(counts)
