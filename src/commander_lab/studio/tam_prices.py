"""TAM purchase prices (#1637): Scryfall approximation, Cardmarket price guide and entries.

Owner decision 2026-11-21 (register ``docs/OWNER_DECISIONS_STUDIO_20261118.md``, entry
"Preise für TAM"; scope and limits by the Co-Lead): a price is shown only for cards that are not
owned, only in the TAM purchase view (Zukauf); the planning functions are only the sum, the
sorting and the budget filter of the TAM purchase list and the marking as a guide value. Prices
never feed suggestions, cut/swap, evidence or maturity, ratings, the tier list, rankings,
simulation figures or the card understanding. Chulane has its own purchase view with the Owner's
caps of 5 € for creatures and 2 € for everything else (register E26, 2026-12-14).

Three kinds of value, shown in this order of precedence and always labelled:

1. ``eingetragen``: a Cardmarket price the Owner read with his filters and typed in (or a CSV
   of such prices); the Studio gives him the filtered link, it never reads that page.
2. The Cardmarket price guide (Preisführer) Cardmarket publishes for download (Owner exception
   2026-11-22): per card the lowest ``low``/``low-foil`` and the lowest ``trend``/``trend-foil``
   over its playable paper printings, joined by the ``cardmarket_id`` of the Scryfall bulk
   file; no filter on seller country or condition (the surcharge for Germany/Excellent cannot
   be known without offer data).
3. The approximation (Näherung) from the Scryfall bulk file: the lowest of ``prices.eur`` and
   ``prices.eur_foil`` (Cardmarket's trend) over the playable paper printings, with its finish
   and printing; used only where no price guide value is there or the price guide is stale.

Entered prices older than 14 days are shown as stale and never used for the sum, sorting or
filter.
All values live only in the local store tables ``tam_price_snapshot``, ``tam_price_eur``,
``tam_price_print``, ``tam_cardmarket_guide``, ``tam_cardmarket_guide_snapshot`` and
``tam_cardmarket_price`` (never committed, never in ``scryfall_card``); a card without a value is
"unbekannt", never 0. The purchase-list route still reads :func:`purchase_guide_values`;
:func:`selected_guide_value` is a connection-bound projection for an authorized selected card,
not a source of authorization. An explicitly opened, confirmed non-owned Finder card
may show a dated imported Cardmarket trend or one local Scryfall estimate, never a quote.
A separate explicit request can check one reviewed same-job peer: already owned, or cheaper
on the same current local nonfoil basis. The result does not modify a list or affect ranking.
"""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
import stat
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from datetime import date as calendar_date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from typing import Literal, NamedTuple, NotRequired, TypedDict

from . import catalog, tam_budget_pairs, tam_cardmarket, tam_finder_price_snapshot
from .decks import branch_head
from .store import StudioStore, _repository_root, now_utc, studio_data_dir
from .tam_cardmarket import Filters
from .tam_import import TAM_COMMANDER_NAME
from .tam_shortlist import VariantView

SOURCE_LABEL = "Scryfall (Cardmarket-Preisführer, kein Filter Deutschland/Excellent)"
VALUE_KIND = "Näherung"
VALUE_RULE = (
    "niedrigster Wert aus prices.eur und prices.eur_foil über die spielbaren Papierdrucke dieser "
    "Karte in der Bulk-Datei (ohne Übergröße, digital, Gold-/Silberrand, Sammlerstücke, "
    "Token-Layouts); Finish und Druck des niedrigsten Werts stehen je Karte dabei"
)
NOTICE = "Richtwert, kein Angebot: kein Händlerangebot, nicht Deutschland, nicht Zustand EX."
CARDMARKET_LABEL = "Cardmarket"
CARDMARKET_NOTICE = (
    "Eingetragen: vom Owner auf Cardmarket mit seinen Filtern abgelesen; älter als 14 Tage "
    "gilt als veraltet und zählt nicht."
)
GUIDE_LABEL = "Cardmarket-Preisführer"
GUIDE_NOTICE = (
    "Cardmarket ab (niedrigster Low-Wert, Foil oder Nicht-Foil) und Trend über alle spielbaren "
    "Drucke; ohne Filter Land/Sprache/Zustand: der Aufschlag für Deutschland, Englisch/Deutsch "
    "und Excellent ist ohne Angebotsdaten nicht belegbar. Ein Preisführer älter als 14 Tage gilt "
    "als veraltet und zählt nicht."
)
STALE_DAYS = 14
MAX_ENTRY_CENTS = 99_999_999
MAX_CARD_IDS = 250
_FINDER_SNAPSHOT = "tam-finder-preise.json"
_EUR = re.compile(r"\d{1,6}(?:\.\d{1,2})?", re.ASCII)
_ISO_DATE = re.compile(r"20\d{2}-\d{2}-\d{2}", re.ASCII)
# Printings whose value is no guide for a playable copy (Scryfall card fields ``oversized``,
# ``digital``, ``border_color``, ``set_type``, ``layout``; scryfall.com/docs/api/cards):
# oversized cards, digital-only printings, gold-bordered (World Championship / Collectors'
# Edition) and silver-bordered cards, memorabilia sets and non-card layouts.
_NOT_PLAYABLE_BORDERS = frozenset({"gold", "silver"})
_NOT_PLAYABLE_SET_TYPES = frozenset({"memorabilia", "token", "minigame"})


def _playable_paper(card: dict[str, object]) -> bool:
    return not (
        card.get("oversized") is True
        or card.get("digital") is True
        or card.get("border_color") in _NOT_PLAYABLE_BORDERS
        or card.get("set_type") in _NOT_PLAYABLE_SET_TYPES
        or card.get("layout") in catalog._SKIPPED_LAYOUTS
    )


def _valid_date(text: str, today: calendar_date | None = None) -> str:
    """A real calendar date in ``YYYY-MM-DD`` form, not after tomorrow (UTC); anything else
    (``2026-99-99``, ``2099-12-31``) refuses."""
    if not _ISO_DATE.fullmatch(text):
        raise ValueError(f"bulk date must be YYYY-MM-DD: {text!r}")
    try:
        day = calendar_date.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"bulk date is no calendar date: {text!r}") from error
    limit = (today or datetime.now(UTC).date()) + timedelta(days=1)
    if day > limit:
        raise ValueError(f"bulk date lies in the future: {text!r}")
    return text


CHULANE_COMMANDER_NAME = "Chulane, Teller of Tales"
CHULANE_CREATURE_CAP_CENTS = 500
CHULANE_OTHER_CAP_CENTS = 200
_CREATURE_TYPE_RE = re.compile(r"\bcreature\b", re.IGNORECASE | re.ASCII)


class NotTamError(ValueError):
    """Guide values are only given for the commander TAM."""


class NotChulaneError(ValueError):
    """Chulane budget guide values are only given for the commander Chulane."""


def chulane_budget_cap_cents(type_line: str | None) -> int | None:
    """Owner Chulane purchase cap: creatures <= 5.00 EUR, all other types <= 2.00 EUR.

    Inspects only the front face of double-faced cards (MTG CR 712.8a: outside the
    stack/battlefield a DFC has only its front face's characteristics, and Chulane
    triggers on casting creature spells). Returns ``None`` when the front face is
    missing or empty.
    """
    front = (type_line or "").split("//", 1)[0].strip()
    if not front:
        return None
    if _CREATURE_TYPE_RE.search(front):
        return CHULANE_CREATURE_CAP_CENTS
    return CHULANE_OTHER_CAP_CENTS


def _cents(value: object) -> int | None:
    """The value in euro cents, or ``None`` (unknown) for a missing, unreadable or
    non-positive value. Never 0."""
    if not isinstance(value, str) or not _EUR.fullmatch(value.strip()):
        return None
    try:
        cents = int(Decimal(value.strip()) * 100)
    except InvalidOperation:  # pragma: no cover - the pattern admits only plain decimals
        return None
    return cents if cents > 0 else None


class _PrintKey(NamedTuple):
    """One printing as the price guide saw it: any change makes it another printing."""

    product: int
    oracle_id: str
    set_code: str
    number: str
    scryfall_id: str | None


class _GuideMark(NamedTuple):
    sha256: str | None
    nonfoil: int | None
    foil: int | None


def _guide_marks(db: sqlite3.Connection) -> dict[_PrintKey, _GuideMark]:
    """Every known printing with what the last price guide import noted on it."""
    return {
        _PrintKey(int(row[0]), str(row[1]), str(row[2] or ""), str(row[3] or ""), row[4]): (
            _GuideMark(row[5], row[6], row[7])
        )
        for row in db.execute(
            "SELECT p.cardmarket_id, p.oracle_id, p.set_code, p.collector_number, g.scryfall_id, "
            "g.guide_sha256, g.nonfoil_cents, g.foil_cents FROM tam_price_print p "
            "LEFT JOIN tam_cardmarket_guide_print g ON p.cardmarket_id = g.product_id"
        )
    }


def _carry_guide(db: sqlite3.Connection, before: dict[_PrintKey, _GuideMark]) -> None:
    """Put the guide's notes back on unchanged printings after the printing list was rebuilt.

    A printing that is gone takes its own values with it: what cannot be rebuilt from the
    remaining printings becomes unknown, and the snapshot counts are corrected."""
    after = _guide_marks(db)
    db.executemany(
        "UPDATE tam_cardmarket_guide_print SET guide_sha256=?, nonfoil_cents=?, foil_cents=? "
        "WHERE product_id=?",
        [(*before[key], key.product) for key in before.keys() & after.keys()],
    )
    snapshot = db.execute(
        "SELECT file_sha256, name_check FROM tam_cardmarket_guide_snapshot"
    ).fetchone()
    if snapshot is None:
        return
    digest, name_check = str(snapshot[0]), int(snapshot[1])
    gone = before.keys() - after.keys()
    for oracle_id in {key.oracle_id for key in gone}:
        row = _guide_row(db, oracle_id)
        if row is None:
            continue
        low, finish, set_code, number, trend = row
        lost = {(key.set_code, key.number) for key in gone if key.oracle_id == oracle_id}
        if (str(set_code or ""), str(number or "")) in lost:
            low = finish = set_code = number = None
        # Only a name-checked guide notes the trend of each printing.
        trends = [
            cents
            for key, mark in before.items()
            if key in after and key.oracle_id == oracle_id and mark.sha256 == digest
            for cents in (mark.nonfoil, mark.foil)
            if cents is not None
        ]
        trend = min(trends) if name_check and trends else None
        if not any(key.oracle_id == oracle_id for key in after) or (low is None and trend is None):
            db.execute("DELETE FROM tam_cardmarket_guide WHERE oracle_id=?", (oracle_id,))
        else:
            db.execute(
                "UPDATE tam_cardmarket_guide SET low_cents=?, low_finish=?, low_set_code=?, "
                "low_collector_number=?, trend_cents=? WHERE oracle_id=?",
                (low, finish, set_code, number, trend, oracle_id),
            )
    db.execute(
        "UPDATE tam_cardmarket_guide_snapshot SET printings_known=?, "
        "printings_matched=MAX(printings_matched - ?, 0), "
        "cards_with_value=(SELECT COUNT(*) FROM tam_cardmarket_guide)",
        (len(after), sum(before[key].sha256 == digest for key in gone)),
    )


def import_scryfall_prices(
    store: StudioStore, bulk_path: str | Path, *, bulk_date: str | None = None
) -> dict[str, object]:
    """Replace the local approximations with the fields ``prices.eur`` and ``prices.eur_foil``
    of one Scryfall bulk file (or a folder of its ``.jsonl`` parts).

    The date is the bulk file's date: from the file name (``default-cards-20261120...``) or
    ``bulk_date`` (``YYYY-MM-DD``); without either the import is refused, never the file time.
    Per oracle_id the lowest usable value of both finishes over the playable printings in the
    file is kept with its finish (``nonfoil``/``foil``), set code and collector number."""
    files = catalog._source_files(Path(bulk_path))
    found = catalog._date_from_name(files[0].name)
    if bulk_date is not None:
        if found is not None and found != bulk_date:
            raise ValueError(
                f"bulk date conflict: --bulk-date {bulk_date} but the file name says {found}"
            )
        date, basis = _valid_date(bulk_date), "angegeben"
    else:
        if found is None:
            raise ValueError(
                "no bulk date: the file name carries no date; pass --bulk-date YYYY-MM-DD "
                "(the date of the Scryfall bulk file)"
            )
        date, basis = _valid_date(found), "Dateiname"
    digest = catalog._source_digest(files)
    best: dict[str, tuple[int, str, str, str, str]] = {}
    prints: dict[int, tuple[str, str, str, str]] = {}
    ambiguous_products: set[int] = set()
    seen: set[str] = set()
    for file_path in files:
        for card in catalog._objects(file_path):
            oracle_id = card.get("oracle_id")
            if not isinstance(oracle_id, str) or not oracle_id:
                continue
            seen.add(oracle_id)
            if not _playable_paper(card):
                continue
            cardmarket_id = card.get("cardmarket_id")
            if type(cardmarket_id) is int and cardmarket_id > 0:
                printing = (
                    oracle_id,
                    str(card.get("set") or "")[:12],
                    str(card.get("collector_number") or "")[:12],
                    str(card.get("id") or ""),
                )
                if prints.setdefault(cardmarket_id, printing) != printing:
                    ambiguous_products.add(cardmarket_id)
            prices = card.get("prices")
            if not isinstance(prices, dict):
                continue
            for field_name, finish in (("eur", "nonfoil"), ("eur_foil", "foil")):
                cents = _cents(prices.get(field_name))
                if cents is None:
                    continue
                if oracle_id not in best or cents < best[oracle_id][0]:
                    best[oracle_id] = (
                        cents,
                        str(card.get("id") or ""),
                        finish,
                        str(card.get("set") or "")[:12],
                        str(card.get("collector_number") or "")[:12],
                    )
    without = len(seen - best.keys())
    for product_id in ambiguous_products:
        del prints[product_id]
    with store.connection as db:
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        guide_marks = _guide_marks(db)
        db.execute("DELETE FROM tam_price_eur")
        db.executemany(
            "INSERT INTO tam_price_eur(oracle_id, eur_cents, scryfall_id, finish, set_code, "
            "collector_number) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (oracle_id, cents, scryfall_id or None, finish, set_code or None, number or None)
                for oracle_id, (cents, scryfall_id, finish, set_code, number) in best.items()
            ],
        )
        db.execute("DELETE FROM tam_price_print")
        db.executemany(
            "INSERT INTO tam_price_print(cardmarket_id, oracle_id, set_code, collector_number) "
            "VALUES (?, ?, ?, ?)",
            [
                (cardmarket_id, oracle_id, set_code or None, number or None)
                for cardmarket_id, (oracle_id, set_code, number, _) in sorted(prints.items())
            ],
        )
        db.executemany(
            "INSERT INTO tam_cardmarket_guide_print(product_id, scryfall_id) VALUES (?, ?)",
            [
                (product_id, printing_id)
                for product_id, (oracle_id, set_code, number, printing_id) in sorted(prints.items())
                if set_code
                and number
                and catalog._canonical_uuid(oracle_id)
                and catalog._canonical_uuid(printing_id)
            ],
        )
        _carry_guide(db, guide_marks)
        db.execute("DELETE FROM tam_price_snapshot")
        db.execute(
            "INSERT INTO tam_price_snapshot(snapshot_id, file_name, file_sha256, bulk_date, "
            "date_basis, imported_at, cards_with_value, cards_without_value) "
            "VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
            (files[0].name, digest, date, basis, now_utc(), len(best), without),
        )
    return {
        "source": SOURCE_LABEL,
        "bulk_date": date,
        "date_basis": basis,
        "file_sha256": digest,
        "files_read": len(files),
        "cards_with_value": len(best),
        "cards_without_value": without,
        "printings_with_cardmarket_id": len(prints),
    }


_GUIDE_DATE = re.compile(r"(20\d{2}-\d{2}-\d{2})T", re.ASCII)
_GUIDE_SHA256 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_MAX_GUIDE_CENTS = 100_000_000  # The existing guide import admits up to a million euro.


def _guide_decimal(token: str) -> Decimal | None:
    # Preserve the JSON literal: converting to float first can erase a fraction of a cent.
    if len(token) > 64:
        return None
    try:
        return Decimal(token)
    except InvalidOperation:
        return None


def _guide_cents(value: object) -> int | None:
    """Only exact, positive whole cents. Never round a price into a cheaper budget band."""
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    amount = Decimal(value)
    if not amount.is_finite() or not Decimal("0.01") <= amount <= 1_000_000:
        return None
    numerator, denominator = amount.as_integer_ratio()
    cents, fraction = divmod(numerator * 100, denominator)
    return cents if not fraction else None


def _json_list(path: Path, key: str) -> tuple[dict[str, object], list[dict[str, object]], str]:
    raw = path.read_bytes()
    data = json.loads(raw, parse_float=_guide_decimal)
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"{path.name}: no list {key!r} (not a Cardmarket {key} file)")
    return data, [item for item in items if isinstance(item, dict)], sha256(raw).hexdigest()


def _guide_crosswalk(db: sqlite3.Connection) -> list[tuple[int, str, str, str, str | None]]:
    return [
        (int(product), str(oracle_id), str(set_code or ""), str(number or ""), uuid)
        for product, oracle_id, set_code, number, uuid in db.execute(
            "SELECT p.cardmarket_id, p.oracle_id, p.set_code, p.collector_number, g.scryfall_id "
            "FROM tam_price_print p LEFT JOIN tam_cardmarket_guide_print g "
            "ON p.cardmarket_id = g.product_id ORDER BY p.cardmarket_id"
        )
    ]


def import_cardmarket_priceguide(
    store: StudioStore,
    guide_path: str | Path,
    *,
    products_path: str | Path | None = None,
    guide_date: str | None = None,
) -> dict[str, object]:
    """Replace the local price guide values with one Cardmarket price guide file
    (``price_guide_1.json``, list ``priceGuides``).

    Products are joined to cards by the ``cardmarket_id`` of the playable printings the Scryfall
    import recorded (``import-tam-prices`` first); a product of no known printing is left out.
    With the singles product list (``products_singles_1.json``) a product whose name is not the
    card's name (or its front face) is left out and counted. Per card the lowest ``low`` /
    ``low-foil`` (with finish and printing) and the lowest ``trend`` / ``trend-foil`` are kept.
    The date is the file's ``createdAt`` or ``guide_date``; without either the import is
    refused."""
    path = Path(guide_path)
    for given in (path, None if products_path is None else Path(products_path)):
        if given is not None and given.resolve().is_relative_to(_repository_root()):
            raise ValueError(f"the price guide files must lie outside the repository: {given}")
    data, guides, digest = _json_list(path, "priceGuides")
    created = data.get("createdAt")
    stamp = _GUIDE_DATE.match(created) if isinstance(created, str) else None
    found = stamp.group(1) if stamp is not None else None
    if guide_date is not None:
        if found is not None and found != guide_date:
            raise ValueError(f"guide date conflict: --date {guide_date} but createdAt says {found}")
        date, basis = _valid_date(guide_date), "angegeben"
    elif found is not None:
        date, basis = _valid_date(found), "createdAt"
    else:
        raise ValueError("no guide date: the file has no createdAt; pass --date YYYY-MM-DD")
    crosswalk = _guide_crosswalk(store.connection)
    prints = {
        product: (oracle_id, set_code, number)
        for product, oracle_id, set_code, number, _ in crosswalk
    }
    names: dict[int, set[str]] | None = None
    if products_path is not None:
        _meta, products, _product_digest = _json_list(Path(products_path), "products")
        names = {}
        for item in products:
            if type(product := item.get("idProduct")) is int:
                names.setdefault(product, set()).add(str(item.get("name") or "").casefold())
    card_names = {
        str(r[0]): {str(r[1]).casefold(), str(r[2]).casefold()}
        for r in store.connection.execute("SELECT oracle_id, name, front_name FROM scryfall_card")
    }
    low: dict[str, tuple[int, str, str, str]] = {}
    trend: dict[str, int] = {}
    entries: dict[int, dict[str, set[int]]] = {}
    matched = mismatches = 0
    for item in guides:
        product = item.get("idProduct")
        if type(product) is not int or product not in prints:  # bool is no product id
            continue
        oracle_id, set_code, number = prints[product]
        if names is not None:
            product_names = names.get(product, set())
            known = card_names.get(oracle_id)
            if known is None or len(product_names) != 1 or not product_names <= known:
                mismatches += 1
                continue
        matched += 1
        values = entries.setdefault(product, {})
        for field in ("low", "low-foil", "trend", "trend-foil"):
            if (cents := _guide_cents(item.get(field))) is not None:
                values.setdefault(field, set()).add(cents)

    verified_prints: list[tuple[str, int | None, int | None, int]] = []
    for product, fields in sorted(entries.items()):
        oracle_id, set_code, number = prints[product]
        # A conflicting duplicate row cannot provide a value for that finish.
        values_by_field = {
            key: next(iter(cents)) for key, cents in fields.items() if len(cents) == 1
        }
        for field_name, finish in (("low", "nonfoil"), ("low-foil", "foil")):
            cents = values_by_field.get(field_name)
            if cents is not None and (oracle_id not in low or cents < low[oracle_id][0]):
                low[oracle_id] = (cents, finish, set_code, number)
        for field_name in ("trend", "trend-foil"):
            cents = values_by_field.get(field_name)
            if cents is not None and (oracle_id not in trend or cents < trend[oracle_id]):
                trend[oracle_id] = cents
        # Every matched printing is noted; its trend values count only after a name check.
        checked = values_by_field if names is not None else {}
        verified_prints.append((digest, checked.get("trend"), checked.get("trend-foil"), product))
    cards = sorted(low.keys() | trend.keys())
    with store.connection as db:
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        if _guide_crosswalk(db) != crosswalk:
            raise ValueError("printing crosswalk changed during guide import; retry the same files")
        db.execute(
            "UPDATE tam_cardmarket_guide_print SET guide_sha256=NULL, nonfoil_cents=NULL, foil_cents=NULL"
        )
        db.executemany(
            "UPDATE tam_cardmarket_guide_print SET guide_sha256=?, nonfoil_cents=?, foil_cents=? "
            "WHERE product_id=?",
            verified_prints,
        )
        db.execute("DELETE FROM tam_cardmarket_guide")
        db.executemany(
            "INSERT INTO tam_cardmarket_guide(oracle_id, low_cents, low_finish, low_set_code, "
            "low_collector_number, trend_cents) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    oracle_id,
                    low[oracle_id][0] if oracle_id in low else None,
                    low[oracle_id][1] if oracle_id in low else None,
                    (low[oracle_id][2] or None) if oracle_id in low else None,
                    (low[oracle_id][3] or None) if oracle_id in low else None,
                    trend.get(oracle_id),
                )
                for oracle_id in cards
            ],
        )
        db.execute("DELETE FROM tam_cardmarket_guide_snapshot")
        db.execute(
            "INSERT INTO tam_cardmarket_guide_snapshot(snapshot_id, guide_date, date_basis, "
            "file_sha256, imported_at, products_in_guide, printings_known, printings_matched, "
            "name_mismatches, name_check, cards_with_value) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (date, basis, digest, now_utc(), len(guides), len(prints), matched, mismatches,
             int(names is not None), len(cards)),
        )  # fmt: skip
    return {
        "source": GUIDE_LABEL,
        "guide_date": date,
        "date_basis": basis,
        "file_sha256": digest,
        "products_in_guide": len(guides),
        "printings_known": len(prints),
        "printings_matched": matched,
        "name_mismatches": mismatches,
        "name_check": names is not None,
        "cards_with_value": len(cards),
    }


def _oracle_of(store: StudioStore, card_id: str) -> str | None:
    if card_id.startswith("scryfall:"):
        return card_id.removeprefix("scryfall:") or None
    row = store.connection.execute(
        "SELECT oracle_id FROM card WHERE card_id = ?", (card_id,)
    ).fetchone()
    return str(row[0]) if row is not None and row[0] else None


def _owned(store: StudioStore, card_id: str, oracle_id: str | None) -> int:
    """Copies owned of this card in any printing (by oracle_id), as the collection states."""
    if oracle_id is not None:
        row = store.connection.execute(
            "SELECT COALESCE(SUM(i.owned_lower_bound), 0) FROM inventory i "
            "JOIN card c ON c.card_id = i.card_id WHERE c.oracle_id = ? OR c.card_id = ?",
            (oracle_id, card_id),
        ).fetchone()
    else:
        row = store.connection.execute(
            "SELECT COALESCE(SUM(owned_lower_bound), 0) FROM inventory WHERE card_id = ?",
            (card_id,),
        ).fetchone()
    return int(row[0] or 0)


def _saved_cards(store: StudioStore, deck_id: str, branch: str) -> list[tuple[str, str]]:
    """(card_id, zone) of the saved revision the branch points to; ``KeyError`` when the deck
    or the branch has no saved revision (a draft alone never counts)."""
    head = branch_head(store.connection, deck_id, branch)
    if head is None:
        raise KeyError(f"{deck_id}/{branch}")
    rows = store.connection.execute(
        "SELECT card_id, zone FROM deck_revision_card WHERE revision_id = ?", (head,)
    ).fetchall()
    return [(str(r[0]), str(r[1])) for r in rows]


def _draft_cards(store: StudioStore, deck_id: str, branch: str) -> list[tuple[str, str]] | None:
    """(card_id, zone) of the stored working draft of the branch, or ``None``."""
    row = store.connection.execute(
        "SELECT cards FROM deck_draft WHERE deck_id = ? AND branch = ?", (deck_id, branch)
    ).fetchone()
    if row is None:
        return None
    raw = json.loads(str(row[0]))
    return [
        (str(item.get("card_id")), str(item.get("zone") or "main"))
        for item in (raw if isinstance(raw, list) else [])
        if isinstance(item, dict) and item.get("card_id")
    ]


def _is_tam_only(store: StudioStore, cards: list[tuple[str, str]]) -> bool:
    """Exactly one commander, a known card, and it is TAM; an unknown commander card refuses."""
    names = [_card_name(store, cid) for cid, zone in cards if zone == "commander"]
    return names == [TAM_COMMANDER_NAME]


def _card_name(store: StudioStore, card_id: str) -> str | None:
    row = store.connection.execute(
        "SELECT oracle_name FROM card WHERE card_id = ?", (card_id,)
    ).fetchone()
    if row is None and card_id.startswith("scryfall:"):
        row = store.connection.execute(
            "SELECT name FROM scryfall_card WHERE oracle_id = ?",
            (card_id.removeprefix("scryfall:"),),
        ).fetchone()
    return str(row[0]) if row is not None and row[0] else None


def _tam_working_list(
    store: StudioStore, deck_id: str, branch: str, commander: str | None
) -> set[str]:
    """The card ids (main and commander zone) of the working list of a stored TAM deck.

    The commander is the one stored for the deck, never a name the caller sends: the saved
    revision the branch points to must exist (else ``KeyError``) and have exactly TAM as its
    one commander, and so must the working draft when there is one; otherwise
    :class:`NotTamError` (Chulane and every other commander get no price; a draft alone never
    turns a deck into a TAM deck). A ``commander`` the caller names must match. Every reader and
    writer of this module goes through here."""
    saved = _saved_cards(store, deck_id, branch)
    draft = _draft_cards(store, deck_id, branch)
    deck = saved if draft is None else draft
    if (
        not _is_tam_only(store, saved)
        or not _is_tam_only(store, deck)
        or commander not in (None, TAM_COMMANDER_NAME)
    ):
        raise NotTamError(f"Preise nur für ein Deck mit dem Commander TAM ({TAM_COMMANDER_NAME})")
    return {cid for cid, zone in deck if zone in ("main", "commander")}


def _card_type_line(store: StudioStore, card_id: str) -> str | None:
    row = store.connection.execute(
        "SELECT type_line FROM card WHERE card_id = ?", (card_id,)
    ).fetchone()
    if (row is None or not row[0]) and card_id.startswith("scryfall:"):
        row = store.connection.execute(
            "SELECT type_line FROM scryfall_card WHERE oracle_id = ?",
            (card_id.removeprefix("scryfall:"),),
        ).fetchone()
    return str(row[0]) if row is not None and row[0] else None


def _is_chulane_only(store: StudioStore, cards: list[tuple[str, str]]) -> bool:
    """Exactly one commander, a known card, and it is Chulane; unknown commander refuses."""
    names = [_card_name(store, cid) for cid, zone in cards if zone == "commander"]
    return names == [CHULANE_COMMANDER_NAME]


def _chulane_working_list(
    store: StudioStore, deck_id: str, branch: str, commander: str | None
) -> set[str]:
    """The card ids (main and commander zone) of the working list of a stored Chulane deck.

    Applies the same stored-commander gate as :func:`_tam_working_list`: both saved revision
    and draft (when present) must have strictly Chulane as their sole commander.
    """
    saved = _saved_cards(store, deck_id, branch)
    draft = _draft_cards(store, deck_id, branch)
    deck = saved if draft is None else draft
    if (
        not _is_chulane_only(store, saved)
        or not _is_chulane_only(store, deck)
        or commander not in (None, CHULANE_COMMANDER_NAME)
    ):
        raise NotChulaneError(
            f"Budget-Richtwerte nur für ein Deck mit dem Commander {CHULANE_COMMANDER_NAME}"
        )
    return {cid for cid, zone in deck if zone in ("main", "commander")}


def _purchase_card(
    store: StudioStore, deck_id: str, branch: str, card_id: str, commander: str | None
) -> tuple[str, str]:
    """(oracle_id, name) of a card of the TAM working list that is not owned; else
    :class:`NotTamError`, ``KeyError`` or ``ValueError``."""
    if card_id not in _tam_working_list(store, deck_id, branch, commander):
        raise ValueError("die Karte steht nicht in der Deckliste dieser Variante")
    oracle_id = _oracle_of(store, card_id)
    name = _card_name(store, card_id)
    if oracle_id is None or name is None:
        raise ValueError("unbekannte Karte")
    if _owned(store, card_id, oracle_id) > 0:
        raise ValueError("die Karte ist im Besitz: kein Preis")
    return oracle_id, name


def _filters(filters: Filters | str | None) -> Filters:
    """The filters of an entry: given, or from a filter code (``DE/EX/EN+DE``), or the Owner's
    default (Deutschland, Englisch und Deutsch, Excellent)."""
    if isinstance(filters, Filters):
        return filters
    return Filters() if filters is None else tam_cardmarket.filters_from_code(filters)


def _today(today: calendar_date | None) -> calendar_date:
    return today or datetime.now(UTC).date()


def parse_eur_input(text: str) -> int | None:
    """German or plain input in cents: ``12``, ``12,5``, ``12.50``, ``1.234,56``, ``10 €``.
    Empty, zero, negative or unreadable: ``None`` ("unbekannt"), never 0."""
    clean = re.sub(r"\s", "", str(text or "").strip().removesuffix("€"), flags=re.ASCII)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", clean, re.ASCII):
        clean = clean.replace(".", "")
    clean = clean.replace(",", ".", 1)
    if not re.fullmatch(r"\d{1,6}(?:\.\d{1,2})?", clean, re.ASCII):
        return None
    whole, _dot, part = clean.partition(".")
    cents = int(whole) * 100 + int((part + "00")[:2])
    return cents if 0 < cents <= MAX_ENTRY_CENTS else None


def _empty_or_zero(text: str) -> bool:
    """True for the inputs that remove an entry: empty, ``0``, ``0,00``, ``0.0``, ``0 €``."""
    clean = re.sub(r"\s", "", str(text or "").strip().removesuffix("€"), flags=re.ASCII)
    return re.fullmatch(r"(?:0+(?:[.,]0{0,2})?)?", clean, re.ASCII) is not None


def _entry_date(text: str | None, today: calendar_date) -> str:
    """The date of an entry: ``YYYY-MM-DD`` or ``TT.MM.JJJJ``, a real date, not in the future
    (one day of grace for time zones), not before 2000; empty means today."""
    raw = (text or "").strip()
    if not raw:
        return today.isoformat()
    german = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", raw, re.ASCII)
    if german:
        raw = f"{german.group(3)}-{int(german.group(2)):02d}-{int(german.group(1)):02d}"
    if not _ISO_DATE.fullmatch(raw):
        raise ValueError(f"Datum nicht lesbar: {text!r} (JJJJ-MM-TT oder TT.MM.JJJJ)")
    try:
        day = calendar_date.fromisoformat(raw)
    except ValueError as error:
        raise ValueError(f"kein Kalenderdatum: {text!r}") from error
    if day > today + timedelta(days=1):
        raise ValueError(f"Datum liegt in der Zukunft: {text!r}")
    return raw


def _store_entry(
    store: StudioStore,
    oracle_id: str,
    cents: int | None,
    price_date: str,
    filters: Filters,
    source_url: str | None,
) -> None:
    with store.connection as db:
        if cents is None:
            db.execute("DELETE FROM tam_cardmarket_price WHERE oracle_id = ?", (oracle_id,))
            return
        db.execute(
            "INSERT OR REPLACE INTO tam_cardmarket_price(oracle_id, eur_cents, price_date, "
            "recorded_at, filter_code, source_url) VALUES (?, ?, ?, ?, ?, ?)",
            (oracle_id, cents, price_date, now_utc(), filters.code, source_url),
        )


def save_cardmarket_price(
    store: StudioStore,
    deck_id: str,
    branch: str,
    card_id: str,
    price_text: str,
    *,
    price_date: str | None = None,
    filters: Filters | str | None = None,
    commander: str | None = None,
    today: calendar_date | None = None,
) -> dict[str, object]:
    """Store (or, for an empty or zero price, remove) the Cardmarket price the Owner entered for
    one card of the TAM purchase list. Only a card of the stored TAM deck that is not owned; the
    filters name what the price was read under. Any other text that is not a price (``12,5o``,
    ``-5``, too high) is a :class:`ValueError` and leaves a stored entry untouched."""
    chosen = _filters(filters)
    oracle_id, name = _purchase_card(store, deck_id, branch, card_id, commander)
    day = _entry_date(price_date, _today(today))
    cents = parse_eur_input(price_text)
    if cents is None and not _empty_or_zero(price_text):
        raise ValueError(
            f"Preis nicht lesbar: {price_text!r} (etwa 12,50; leer oder 0 löscht den Eintrag)"
        )
    url, kind = tam_cardmarket.card_link(name, chosen)
    _store_entry(store, oracle_id, cents, day, chosen, url)
    return {
        "card_id": card_id,
        "status": "value" if cents is not None else "unknown",
        "eur_cents": cents,
        "price_date": day,
        "filter_code": chosen.code,
        "link_kind": kind,
    }


def import_cardmarket_csv(
    store: StudioStore,
    deck_id: str,
    csv_path: str | Path,
    *,
    branch: str = "main",
    filters: Filters | str | None = None,
    today: calendar_date | None = None,
) -> dict[str, object]:
    """Enter many Cardmarket prices at once from a local ``Name;Preis;Datum`` file (a header
    line is skipped; ``Datum`` may be empty: today). Names are matched to the cards of the TAM
    purchase list (not owned); every other line is reported, not stored. The file must lie
    outside the repository (it holds real prices)."""
    path = Path(csv_path).resolve()
    if path.is_relative_to(_repository_root()):
        raise ValueError(f"the price file must lie outside the repository: {path}")
    chosen = _filters(filters)
    day_today = _today(today)
    listed = _tam_working_list(store, deck_id, branch, None)
    by_name: dict[str, str] = {}
    for card_id in sorted(listed):
        name = _card_name(store, card_id)
        if name is not None:
            by_name.setdefault(name.casefold(), card_id)
    stored = removed = 0
    skipped: list[dict[str, object]] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for line_no, row in enumerate(csv.reader(handle, delimiter=";"), start=1):
            if not row or not "".join(row).strip():
                continue
            name = row[0].strip()
            if line_no == 1 and name.casefold() == "name":
                continue
            match = by_name.get(name.casefold())
            if match is None:
                skipped.append({"line": line_no, "reason": "nicht in der Zukauf-Liste"})
                continue
            try:
                entry = save_cardmarket_price(
                    store, deck_id, branch, match, row[1] if len(row) > 1 else "",
                    price_date=row[2] if len(row) > 2 else None, filters=chosen,
                    today=day_today,
                )  # fmt: skip
            except ValueError as error:
                skipped.append({"line": line_no, "reason": str(error)})
                continue
            if entry["status"] == "value":
                stored += 1
            else:
                removed += 1
    return {"stored": stored, "removed_as_unknown": removed, "skipped": skipped,
            "filter_code": chosen.code}  # fmt: skip


def _entered(store: StudioStore, oracle_id: str, today: calendar_date) -> dict[str, object] | None:
    row = store.connection.execute(
        "SELECT eur_cents, price_date, filter_code, source_url FROM tam_cardmarket_price "
        "WHERE oracle_id = ?",
        (oracle_id,),
    ).fetchone()
    if row is None or int(row["eur_cents"]) <= 0:
        return None
    try:
        age = (today - calendar_date.fromisoformat(str(row["price_date"]))).days
    except ValueError:
        return None
    return {
        "eur_cents": int(row["eur_cents"]),
        "price_date": str(row["price_date"]),
        "filter_code": str(row["filter_code"]),
        "age_days": age,
        "stale": age > STALE_DAYS,
    }


class _GuideRow(NamedTuple):
    low: int | None
    finish: Literal["nonfoil", "foil"] | None
    set_code: str | None
    collector_number: str | None
    trend: int | None


class _GuideSnapshotRow(NamedTuple):
    guide_date: str
    date_basis: str
    imported_at: str
    printings_known: int
    printings_matched: int
    name_mismatches: int
    name_check: int
    file_sha256: str


class SelectedGuideValue(TypedDict):
    eur_cents: int
    currency: Literal["EUR"]
    source: Literal["cardmarket_guide"]
    as_of: str
    basis: Literal["low", "trend"]
    finish: Literal["nonfoil", "foil"] | None
    printing: NotRequired[GuidePrinting]


class GuidePrinting(TypedDict):
    product_id: int
    scryfall_id: str
    set_code: str
    collector_number: str


class SelectedFinderEstimate(TypedDict):
    eur_cents: int
    currency: Literal["EUR"]
    source: Literal["scryfall_finder_estimate"]
    as_of: str
    basis: Literal["estimate"]
    finish: Literal["nonfoil", "foil_fallback"]


def _guide_row(db: sqlite3.Connection, oracle_id: str) -> _GuideRow | None:
    row = db.execute(
        "SELECT low_cents, low_finish, low_set_code, low_collector_number, trend_cents "
        "FROM tam_cardmarket_guide WHERE oracle_id = ?",
        (oracle_id,),
    ).fetchone()
    return _GuideRow(*row) if row is not None else None


def _guide_snapshot_row(db: sqlite3.Connection) -> _GuideSnapshotRow | None:
    row = db.execute(
        "SELECT guide_date, date_basis, imported_at, printings_known, printings_matched, "
        "name_mismatches, name_check, file_sha256 FROM tam_cardmarket_guide_snapshot "
        "WHERE snapshot_id = 1"
    ).fetchone()
    return _GuideSnapshotRow(*row) if row is not None else None


def _verified_trends(
    db: sqlite3.Connection, oracle_id: str, snapshot: _GuideSnapshotRow, as_of: str
) -> tuple[list[SelectedGuideValue], bool]:
    if not db.execute(
        "SELECT 1 FROM sqlite_schema WHERE name='tam_cardmarket_guide_print' AND type='table'"
    ).fetchone():
        return [], False  # Read-only legacy stores can predate the crosswalk.
    found = db.execute(
        "SELECT g.product_id, g.scryfall_id, p.set_code, p.collector_number, "
        "g.guide_sha256, g.nonfoil_cents, g.foil_cents, "
        "NOT EXISTS (SELECT 1 FROM scryfall_card conflicting "
        "WHERE conflicting.scryfall_id = g.scryfall_id AND conflicting.oracle_id != p.oracle_id) "
        "FROM tam_cardmarket_guide_print g JOIN tam_price_print p ON p.cardmarket_id = g.product_id "
        "WHERE p.oracle_id = ?",
        (oracle_id,),
    ).fetchall()
    results: list[SelectedGuideValue] = []
    for product, uuid, set_code, number, digest, regular, foil, consistent in found:
        if (
            not consistent
            or digest != snapshot.file_sha256
            or type(product) is not int
            or product < 1
            or not catalog._canonical_uuid(uuid)
            or not isinstance(set_code, str)
            or not set_code
            or not isinstance(number, str)
            or not number
        ):
            continue
        printing: GuidePrinting = {
            "product_id": product,
            "scryfall_id": uuid,
            "set_code": set_code,
            "collector_number": number,
        }
        finishes: tuple[tuple[Literal["nonfoil", "foil"], object], ...] = (
            ("nonfoil", regular),
            ("foil", foil),
        )
        for finish, cents in finishes:
            if type(cents) is int and 1 <= cents <= _MAX_GUIDE_CENTS:
                results.append(
                    {
                        "eur_cents": cents,
                        "currency": "EUR",
                        "source": "cardmarket_guide",
                        "as_of": as_of,
                        "basis": "trend",
                        "finish": finish,
                        "printing": printing,
                    }
                )
    results.sort(
        key=lambda result: (
            result["eur_cents"],
            result["printing"]["product_id"],
            result["finish"] == "foil",
        )
    )
    return results, bool(found)


def _guide(store: StudioStore, oracle_id: str) -> dict[str, object] | None:
    row = _guide_row(store.connection, oracle_id)
    if row is None:
        return None
    low = int(row.low) if row.low and int(row.low) > 0 else None
    trend = int(row.trend) if row.trend and int(row.trend) > 0 else None
    if low is None and trend is None:
        return None
    printing = " ".join(
        part for part in (str(row.set_code or "").upper(), str(row.collector_number or "")) if part
    )
    result: dict[str, object] = {
        "low_cents": low,
        "low_finish": str(row.finish or "") if low is not None else "",
        "low_printing": printing if low is not None else "",
        "trend_cents": trend,
    }
    snapshot = _guide_snapshot_row(store.connection)
    if snapshot is not None and snapshot.name_check == 1 and snapshot.date_basis == "createdAt":
        variants, has_crosswalk = _verified_trends(
            store.connection, oracle_id, snapshot, snapshot.guide_date
        )
        if variants:
            result["trend_winner"] = variants[0]
            result["trend_cents"] = variants[0]["eur_cents"]
        elif has_crosswalk:
            result["trend_cents"] = None
    return result


def _verified_guide_day(snapshot: _GuideSnapshotRow, today: calendar_date) -> str | None:
    raw_day: object = snapshot.guide_date
    digest: object = snapshot.file_sha256
    name_check: object = snapshot.name_check
    if (
        type(name_check) is not int
        or name_check != 1
        or not isinstance(digest, str)
        or _GUIDE_SHA256.fullmatch(digest) is None
        or snapshot.date_basis not in ("createdAt", "angegeben")
        or not isinstance(raw_day, str)
        or _ISO_DATE.fullmatch(raw_day) is None
    ):
        return None
    try:
        age = (today - calendar_date.fromisoformat(raw_day)).days
    except ValueError:
        return None
    return raw_day if 0 <= age <= STALE_DAYS else None


def _authorized_selection(
    db: sqlite3.Connection,
    oracle_id: str,
    authorized_oracle_id: str | None,
    ownership: Literal["owned", "not_owned", "unknown"],
) -> bool:
    return (
        ownership == "not_owned"
        and catalog._canonical_uuid(oracle_id)
        and authorized_oracle_id == oracle_id
        and db.in_transaction
    )


def selected_guide_value(
    db: sqlite3.Connection,
    oracle_id: str,
    *,
    authorized_oracle_id: str | None,
    ownership: Literal["owned", "not_owned", "unknown"],
    today: calendar_date | None = None,
    trend_only: bool = False,
) -> SelectedGuideValue | None:
    """One local guide value, or unknown; never a purchase-list or deck mutation.

    The caller must independently verify a selected, eligible card and current
    TAM variant, and compute ownership in this same read transaction. No value
    is read without positive non-ownership and the matching canonical identity.
    """
    if not _authorized_selection(db, oracle_id, authorized_oracle_id, ownership):
        return None
    try:
        snapshot = _guide_snapshot_row(db)
        if snapshot is None or (as_of := _verified_guide_day(snapshot, _today(today))) is None:
            return None
        if trend_only and snapshot.date_basis != "createdAt":
            return None  # The Finder trend needs a source-dated file, not just an entered date.
        if trend_only:
            trends, has_crosswalk = _verified_trends(db, oracle_id, snapshot, as_of)
            if has_crosswalk:
                return trends[0] if trends else None
        guide = _guide_row(db, oracle_id)
    except sqlite3.Error:
        # The optional guide may be absent in an older read-only store.
        return None
    if guide is None:
        return None
    if trend_only or guide.low is None:
        cents: object = guide.trend
        basis: Literal["low", "trend"] = "trend"
        finish: Literal["nonfoil", "foil"] | None = None
    else:
        cents = guide.low
        basis = "low"
        finish = guide.finish
        if finish not in ("nonfoil", "foil"):
            return None
    if type(cents) is not int or not 1 <= cents <= _MAX_GUIDE_CENTS:
        return None
    return {
        "eur_cents": cents,
        "currency": "EUR",
        "source": "cardmarket_guide",
        "as_of": as_of,
        "basis": basis,
        "finish": finish,
    }


def selected_collection_trend(
    db: sqlite3.Connection, oracle_id: str, *, today: calendar_date | None = None
) -> dict[str, object] | None:
    """Offer an exact owned-printing trend or label the lowest available proxy."""
    if not db.in_transaction or not catalog._canonical_uuid(oracle_id):
        return None
    snapshot = _guide_snapshot_row(db)
    if snapshot is None or snapshot.date_basis != "createdAt":
        return None
    as_of = _verified_guide_day(snapshot, _today(today))
    if as_of is None:
        return None
    variants, _ = _verified_trends(db, oracle_id, snapshot, as_of)
    if not variants:
        return None
    owned = db.execute(
        "SELECT p.set_code, p.collector_number, p.finish, p.scryfall_id, i.lots "
        "FROM card c JOIN inventory i USING (card_id) LEFT JOIN card_printing p USING (card_id) "
        "WHERE c.oracle_id = ? AND i.owned_lower_bound > 0",
        (oracle_id,),
    ).fetchall()
    if not owned:
        return None
    if len(owned) == 1:
        set_code, number, finish, printing_id, lots = owned[0]
        if isinstance(set_code, str) and isinstance(number, str) and lots == 1:
            matches = [
                value
                for value in variants
                if value["finish"] == finish
                and value["printing"]["set_code"].casefold() == set_code.casefold()
                and catalog._number_key(value["printing"]["collector_number"])
                == catalog._number_key(number)
                and (printing_id is None or value["printing"]["scryfall_id"] == printing_id)
            ]
            if len(matches) == 1:
                return {**matches[0], "collection_basis": "exact"}
    return {**variants[0], "collection_basis": "approximate"}


def _file_identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _local_finder_snapshot(directory: str | Path | None) -> bytes | None:
    """Read only the explicit fixed-price file under the normal private Studio folder."""
    try:
        folder = (
            Path(directory).resolve(strict=True) if directory is not None else studio_data_dir()
        )
        if folder.is_relative_to(_repository_root()):
            return None
        path = folder / _FINDER_SNAPSHOT
        before = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode) or before.st_size > tam_finder_price_snapshot.MAX_BYTES:
            return None
        flags = os.O_RDONLY
        for optional in ("O_BINARY", "O_NOFOLLOW", "O_NONBLOCK"):
            flags |= getattr(os, optional, 0)
        with os.fdopen(os.open(path, flags), "rb") as source:
            opened = os.fstat(source.fileno())
            if not stat.S_ISREG(opened.st_mode) or _file_identity(opened) != _file_identity(before):
                return None
            raw = source.read(tam_finder_price_snapshot.MAX_BYTES + 1)
            read = os.fstat(source.fileno())
        current = path.stat(follow_symlinks=False)
        if (
            not stat.S_ISREG(current.st_mode)
            or len(raw) != before.st_size
            or len(raw) > tam_finder_price_snapshot.MAX_BYTES
            or _file_identity(read) != _file_identity(before)
            or _file_identity(current) != _file_identity(before)
        ):
            return None
        return raw
    except (OSError, RuntimeError, ValueError):
        return None  # Optional local source; never echo a private path or value.


def _current_finder_snapshot(
    directory: str | Path | None, eligible_oracle_ids: set[str]
) -> tam_finder_price_snapshot.FinderPriceSnapshot | None:
    raw = _local_finder_snapshot(directory)
    if raw is None:
        return None
    try:
        return tam_finder_price_snapshot.parse_finder_price_snapshot(
            raw, eligible_oracle_ids=eligible_oracle_ids
        )
    except ValueError:
        return None


def selected_finder_price(
    db: sqlite3.Connection,
    oracle_id: str,
    *,
    authorized_oracle_id: str | None,
    ownership: Literal["owned", "not_owned", "unknown"],
    directory: str | Path | None,
    now: datetime | None = None,
) -> SelectedGuideValue | SelectedFinderEstimate | None:
    """One explicit, loopback-only Finder view; the caller checks the HTTP peer and card scope."""
    if not _authorized_selection(db, oracle_id, authorized_oracle_id, ownership):
        return None
    instant = now if now is not None else datetime.now(UTC)
    first_party = selected_guide_value(
        db,
        oracle_id,
        authorized_oracle_id=authorized_oracle_id,
        ownership=ownership,
        today=instant.date(),
        trend_only=True,
    )
    if first_party is not None:
        return first_party
    snapshot = _current_finder_snapshot(directory, {oracle_id})
    estimate = snapshot.estimate(oracle_id, now=instant) if snapshot is not None else None
    if snapshot is None or estimate is None:
        return None
    return {
        "eur_cents": estimate.eur_cents,
        "currency": "EUR",
        "source": "scryfall_finder_estimate",
        "as_of": snapshot.as_of.date().isoformat(),
        "basis": "estimate",
        "finish": estimate.finish,
    }


class SelectedOwnedAlternative(TypedDict):
    kind: Literal["owned"]
    oracle_id: str
    in_draft: bool | None


class SelectedCheaperAlternative(TypedDict):
    kind: Literal["cheaper"]
    oracle_id: str
    eur_cents: int
    reference_eur_cents: int
    currency: Literal["EUR"]
    source: Literal["scryfall_finder_estimate"]
    finish: Literal["nonfoil"]
    as_of: str


def budget_peer_id(oracle_id: str) -> str | None:
    """One reviewed same-job candidate only; this does not authorize either card."""
    return tam_budget_pairs.candidate_id(oracle_id)


def _budget_peer_in_working_list(
    db: sqlite3.Connection, scope: VariantView, peer_id: str
) -> bool | None:
    """Use the already authorized saved or working list, without inferring unresolved IDs."""
    params: tuple[str, ...]
    if scope.draft_stamp:
        entries = (
            "SELECT json_extract(item.value, '$.card_id') FROM deck_draft d, json_each(d.cards) item "
            "WHERE d.deck_id = ? AND d.branch = ? AND d.base_revision_id = ? AND d.updated_at = ? "
            "AND json_extract(item.value, '$.zone') IN ('main', 'commander')"
        )
        params = (scope.deck_id, scope.branch, scope.revision_id, scope.draft_stamp)
    else:
        entries = (
            "SELECT card_id FROM deck_revision_card WHERE revision_id = ? "
            "AND zone IN ('main', 'commander')"
        )
        params = (scope.revision_id,)
    try:
        rows = db.execute(
            f"WITH working(card_id) AS ({entries}) "
            "SELECT w.card_id, c.oracle_id FROM working w "
            "LEFT JOIN card c ON c.card_id = w.card_id LIMIT 513",
            params,
        ).fetchall()
    except sqlite3.Error:
        return None
    if not rows or len(rows) > 512:
        return None
    unknown = False
    for card_id, identity in rows:
        if identity is None and isinstance(card_id, str) and card_id.startswith("scryfall:"):
            identity = card_id.removeprefix("scryfall:")
        if identity == peer_id:
            return True
        if not catalog._canonical_uuid(identity):
            unknown = True
    return None if unknown else False


def selected_finder_alternative(
    db: sqlite3.Connection,
    oracle_id: str,
    *,
    authorized_oracle_id: str,
    scope: VariantView,
    ownership: tam_budget_pairs.Ownership,
    confirmed_peer_id: str,
    peer_ownership: tam_budget_pairs.Ownership,
    directory: str | Path | None,
    now: datetime | None = None,
) -> SelectedOwnedAlternative | SelectedCheaperAlternative | None:
    """The route supplies one exact eligible peer and the current local Finder snapshot."""
    if (
        not _authorized_selection(db, oracle_id, authorized_oracle_id, ownership)
        or confirmed_peer_id != budget_peer_id(oracle_id)
        or peer_ownership == "unknown"
    ):
        return None
    in_draft = _budget_peer_in_working_list(db, scope, confirmed_peer_id)
    snapshot = (
        _current_finder_snapshot(directory, {oracle_id, confirmed_peer_id})
        if peer_ownership == "not_owned" and in_draft is False
        else None
    )
    instant = datetime.now(UTC) if now is None else now
    verdict = tam_budget_pairs.alternatives(
        oracle_id,
        members={
            oracle_id: tam_budget_pairs.ScopedFinderMember(oracle_id, ownership, None),
            confirmed_peer_id: tam_budget_pairs.ScopedFinderMember(
                confirmed_peer_id, peer_ownership, in_draft
            ),
        },
        comparison=snapshot,
        now=instant,
    )
    if verdict is None:
        return None
    if verdict.owned is not None:
        return {
            "kind": "owned",
            "oracle_id": verdict.owned.oracle_id,
            "in_draft": verdict.owned.in_draft,
        }
    if verdict.cheaper is None or snapshot is None:
        return None
    reference = snapshot.estimate(oracle_id, now=instant)
    alternative = snapshot.estimate(confirmed_peer_id, now=instant)
    if reference is None or alternative is None:
        return None
    return {
        "kind": "cheaper",
        "oracle_id": verdict.cheaper.oracle_id,
        "eur_cents": alternative.eur_cents,
        "reference_eur_cents": reference.eur_cents,
        "currency": "EUR",
        "source": "scryfall_finder_estimate",
        "finish": "nonfoil",
        "as_of": snapshot.as_of.date().isoformat(),
    }


def purchase_guide_values(
    store: StudioStore,
    deck_id: str,
    branch: str,
    card_ids: Sequence[str],
    *,
    commander: str | None = None,
    today: calendar_date | None = None,
) -> dict[str, object]:
    """Prices of the purchase list of a stored TAM deck (gate: :func:`_tam_working_list`).

    Only cards of the working list (draft, else saved revision; main and commander zone) are
    answered; other ids are left out and counted (``not_in_deck``). A card owned in any printing
    gets ``status="owned"`` and nothing else. For the others: ``status`` says whether the
    Scryfall approximation has a value (``"value"`` with ``eur_cents``, finish and printing) or
    not (``"unknown"``); ``guide`` holds the Cardmarket price guide values (low and trend, with
    finish and printing of the low) when the guide has the card; ``entered`` the price the Owner
    entered, with date, filters and a ``stale`` flag (older than 14 days). Without an imported
    snapshot the corresponding ``snapshot`` / ``guide_snapshot`` is ``None``."""
    requested = list(dict.fromkeys(str(card_id) for card_id in card_ids if card_id))
    if len(requested) > MAX_CARD_IDS:
        raise ValueError(f"at most {MAX_CARD_IDS} cards")
    listed = _tam_working_list(store, deck_id, branch, commander)
    day = _today(today)
    ids = [card_id for card_id in requested if card_id in listed]
    snap = store.connection.execute(
        "SELECT bulk_date, date_basis, imported_at, file_sha256 FROM tam_price_snapshot "
        "WHERE snapshot_id = 1"
    ).fetchone()
    guide_snap = _guide_snapshot_row(store.connection)
    cards: list[dict[str, object]] = []
    for card_id in ids:
        oracle_id = _oracle_of(store, card_id)
        if _owned(store, card_id, oracle_id) > 0:
            cards.append({"card_id": card_id, "status": "owned"})
            continue
        item: dict[str, object] = {"card_id": card_id, "name": _card_name(store, card_id) or ""}
        row = (
            store.connection.execute(
                "SELECT eur_cents, finish, set_code, collector_number FROM tam_price_eur "
                "WHERE oracle_id = ?",
                (oracle_id,),
            ).fetchone()
            if snap is not None and oracle_id is not None
            else None
        )
        if row is None or int(row["eur_cents"]) <= 0:
            item["status"] = "unknown"
        else:
            item["status"] = "value"
            item["eur_cents"] = int(row["eur_cents"])
            item["finish"] = str(row["finish"] or "")
            item["printing"] = " ".join(
                part
                for part in (str(row["set_code"] or "").upper(), str(row["collector_number"] or ""))
                if part
            )
        if oracle_id is not None:
            guide = _guide(store, oracle_id) if guide_snap is not None else None
            if guide is not None:
                item["guide"] = guide
            entered = _entered(store, oracle_id, day)
            if entered is not None:
                item["entered"] = entered
        cards.append(item)
    return {
        "commander": TAM_COMMANDER_NAME,
        "deck_id": deck_id,
        "branch": branch,
        "not_in_deck": len(requested) - len(ids),
        "kind": VALUE_KIND,
        "source": SOURCE_LABEL,
        "rule": VALUE_RULE,
        "notice": NOTICE,
        "cardmarket_label": CARDMARKET_LABEL,
        "cardmarket_notice": CARDMARKET_NOTICE,
        "guide_label": GUIDE_LABEL,
        "guide_notice": GUIDE_NOTICE,
        "stale_days": STALE_DAYS,
        "today": day.isoformat(),
        "snapshot": (_snapshot_meta(snap, day) if snap is not None else None),
        "guide_snapshot": (
            _guide_snapshot_meta(guide_snap, day) if guide_snap is not None else None
        ),
        "cards": cards,
    }


def _snapshot_meta(snap: sqlite3.Row, day: calendar_date) -> dict[str, object]:
    age_days = (day - calendar_date.fromisoformat(str(snap["bulk_date"]))).days
    return {
        "bulk_date": str(snap["bulk_date"]),
        "date_basis": str(snap["date_basis"]),
        "imported_at": str(snap["imported_at"]),
        "file_sha256": str(snap["file_sha256"]),
        "age_days": age_days,
        "stale": age_days < 0 or age_days > STALE_DAYS,
    }


def _guide_snapshot_meta(guide_snap: _GuideSnapshotRow, day: calendar_date) -> dict[str, object]:
    age_days = (day - calendar_date.fromisoformat(str(guide_snap.guide_date))).days
    return {
        "guide_date": str(guide_snap.guide_date),
        "date_basis": str(guide_snap.date_basis),
        "imported_at": str(guide_snap.imported_at),
        "printings_known": int(guide_snap.printings_known),
        "printings_matched": int(guide_snap.printings_matched),
        "name_mismatches": int(guide_snap.name_mismatches),
        "name_check": bool(guide_snap.name_check),
        "age_days": age_days,
        "stale": age_days < 0 or age_days > STALE_DAYS,
    }


def _effective_fresh_cents(
    item: dict[str, object], *, snap_stale: bool, guide_stale: bool
) -> int | None:
    """Resolve the active fresh guide value in cents, or None when stale/missing (never 0)."""
    guide = item.get("guide")
    if isinstance(guide, dict) and not guide_stale:
        trend_winner = guide.get("trend_winner")
        trend = guide.get("trend_cents")
        low = guide.get("low_cents")
        if trend_winner and isinstance(trend, int) and trend > 0:
            return trend
        if isinstance(low, int) and low > 0:
            return low
        if isinstance(trend, int) and trend > 0:
            return trend
    if item.get("status") == "value" and not snap_stale:
        eur_cents = item.get("eur_cents")
        if isinstance(eur_cents, int) and eur_cents > 0:
            return eur_cents
    return None


def chulane_purchase_guide_values(
    store: StudioStore,
    deck_id: str,
    branch: str,
    card_ids: Sequence[str],
    *,
    commander: str | None = None,
    today: calendar_date | None = None,
) -> dict[str, object]:
    """Budget-capped guide values for the purchase list of a stored Chulane deck.

    Enforces the Owner's Chulane purchase caps: creatures <= 5.00 EUR (500 cents),
    all other card types <= 2.00 EUR (200 cents). Owned cards always return
    ``status="owned"`` without a price (usable regardless of price). Missing, stale
    (> 14 days or future-dated), zero, or unknown-type cards yield ``within_budget=None``
    (unknown is never free).
    """
    requested = list(dict.fromkeys(str(card_id) for card_id in card_ids if card_id))
    if len(requested) > MAX_CARD_IDS:
        raise ValueError(f"at most {MAX_CARD_IDS} cards")
    listed = _chulane_working_list(store, deck_id, branch, commander)
    day = _today(today)
    ids = [card_id for card_id in requested if card_id in listed]
    snap = store.connection.execute(
        "SELECT bulk_date, date_basis, imported_at, file_sha256 FROM tam_price_snapshot "
        "WHERE snapshot_id = 1"
    ).fetchone()
    guide_snap = _guide_snapshot_row(store.connection)
    snap_meta = _snapshot_meta(snap, day) if snap is not None else None
    guide_meta = _guide_snapshot_meta(guide_snap, day) if guide_snap is not None else None
    snap_stale = bool(snap_meta["stale"]) if snap_meta is not None else True
    guide_stale = bool(guide_meta["stale"]) if guide_meta is not None else True
    cards: list[dict[str, object]] = []
    for card_id in ids:
        oracle_id = _oracle_of(store, card_id)
        if _owned(store, card_id, oracle_id) > 0:
            cards.append({"card_id": card_id, "status": "owned"})
            continue
        type_line = _card_type_line(store, card_id) or ""
        cap_cents = chulane_budget_cap_cents(type_line)
        item: dict[str, object] = {
            "card_id": card_id,
            "name": _card_name(store, card_id) or "",
            "type_line": type_line,
            "budget_cap_cents": cap_cents,
        }
        row = (
            store.connection.execute(
                "SELECT eur_cents, finish, set_code, collector_number FROM tam_price_eur "
                "WHERE oracle_id = ?",
                (oracle_id,),
            ).fetchone()
            if snap is not None and oracle_id is not None
            else None
        )
        if row is None or int(row["eur_cents"]) <= 0:
            item["status"] = "unknown"
        else:
            item["status"] = "value"
            item["eur_cents"] = int(row["eur_cents"])
            item["finish"] = str(row["finish"] or "")
            item["printing"] = " ".join(
                part
                for part in (str(row["set_code"] or "").upper(), str(row["collector_number"] or ""))
                if part
            )
        if oracle_id is not None and guide_snap is not None:
            guide = _guide(store, oracle_id)
            if guide is not None:
                item["guide"] = guide
        effective = _effective_fresh_cents(item, snap_stale=snap_stale, guide_stale=guide_stale)
        item["within_budget"] = (
            None if effective is None or cap_cents is None else effective <= cap_cents
        )
        cards.append(item)
    return {
        "commander": CHULANE_COMMANDER_NAME,
        "deck_id": deck_id,
        "branch": branch,
        "not_in_deck": len(requested) - len(ids),
        "kind": VALUE_KIND,
        "source": SOURCE_LABEL,
        "rule": VALUE_RULE,
        "notice": NOTICE,
        "guide_label": GUIDE_LABEL,
        "guide_notice": GUIDE_NOTICE,
        "stale_days": STALE_DAYS,
        "today": day.isoformat(),
        "budget_caps": {
            "creature_cents": CHULANE_CREATURE_CAP_CENTS,
            "other_cents": CHULANE_OTHER_CAP_CENTS,
        },
        "snapshot": snap_meta,
        "guide_snapshot": guide_meta,
        "cards": cards,
    }
