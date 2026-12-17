"""Leaf Studio module for relevant card-pool classification and reversible over-budget hiding (#2108).

Kept strictly free of ``decks`` and ``card_assessments`` imports so ``builder.py`` can
consume ``relevant_unowned_for_builder`` without growing Studio's module import cycle.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Final, Literal
from uuid import UUID

from . import catalog, rating_release_gate
from .images import _parse_keywords, valid_image_url
from .store import StudioStore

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
POOL_STATUS_BUDGET_UNKNOWN: Final = "budget_unknown"
POOL_STATUS_UNCLASSIFIED: Final = "unclassified_no_local_budget"

_WUBRG: Final = frozenset({"W", "U", "B", "R", "G"})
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


def _color_set(text: str | None) -> frozenset[str]:
    if not text:
        return frozenset()
    return frozenset(ch for ch in text if ch in _WUBRG)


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
        return POOL_STATUS_BUDGET_UNKNOWN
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
    return POOL_STATUS_BUDGET_UNKNOWN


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
                if (
                    "budget_unknown_unowned" not in overlay_summary
                    and "price_unknown_unowned" in overlay_summary
                ):
                    overlay_summary["budget_unknown_unowned"] = overlay_summary[
                        "price_unknown_unowned"
                    ]

    # Load from highest-authoritative to supplemental without ever storing raw EUR values.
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
            if problem and problem != "preis_unbekannt":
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
                if (
                    existing.get("pool_status") == POOL_STATUS_BUDGET_UNKNOWN
                    and pool_status != POOL_STATUS_BUDGET_UNKNOWN
                ):
                    existing["pool_status"] = pool_status
                    existing["in_budget"] = _as_opt_bool(row.get("in_budget"))
                if not existing.get("has_rating") and has_rating:
                    existing["has_rating"] = True
                    existing["rating_status"] = rating_status
                    existing["h_working"] = h_working
                    existing["rating_role"] = row.get("rating_role") or ""
                    existing["rating_source"] = row.get("rating_source") or ""
                    existing["rating_version"] = row.get("rating_version") or ""
                    existing["rating_limit"] = row.get("rating_limit")
                continue

            records[oid_str] = {
                "oracle_id": oid_str,
                "name": str(row.get("name") or ""),
                "type_line": str(row.get("type_line") or ""),
                "layout": str(row.get("layout") or "normal"),
                "color_identity": str(row.get("color_identity") or ""),
                "budget_category": str(row.get("budget_category") or ""),
                "ownership_status": str(row.get("ownership_status") or "nicht_besitz"),
                "owned_qty": _as_int(row.get("owned_qty")),
                "available_qty": _as_int(row.get("available_qty")),
                "reserved_qty": _as_int(row.get("reserved_qty")),
                "in_budget": _as_opt_bool(row.get("in_budget")),
                "pool_status": pool_status,
                "has_rating": has_rating,
                "rating_status": rating_status,
                "h_working": h_working,
                "rating_role": str(row.get("rating_role") or ""),
                "rating_source": str(row.get("rating_source") or ""),
                "rating_version": str(row.get("rating_version") or ""),
                "rating_limit": row.get("rating_limit"),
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
            ci = _color_set(str(row[3] or ""))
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
            ci = _color_set(str(row[8] or ""))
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
            POOL_STATUS_BUDGET_UNKNOWN,
        }:
            pool_status = str(ov["pool_status"])
            in_budget = _as_opt_bool(ov.get("in_budget"))
            ownership_status = str(ov.get("ownership_status") or "nicht_besitz")
        else:
            pool_status = POOL_STATUS_BUDGET_UNKNOWN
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
