"""The deck as it lies on the table: every card of a variant with its picture and facts.

The table page (``static/tisch.html``) needs one small, fast answer: the working list of a
variant (its draft, else the saved revision) with the facts it sorts and shows. It counts
nothing of its own: the shape comes from ``builder.deck_shape``, the checks from
``validate_rows``, the roles from the
``card_role`` table. An unknown mana value stays ``None``.

``spread_candidates`` lists the free collection cards that ``builder.change_draft_card``
would accept for the variant. It is a search in name order, never a recommendation.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import asdict

from . import builder
from .decks import RevisionCard, color_set, copy_limit, list_rows, validate_rows
from .german_names import fold_name, load_german_names
from .images import valid_image_url, web_image_url
from .store import StudioStore

MAX_CANDIDATES = 120
CURVE_TOP = 7


def _art_url(image: str | None) -> str | None:
    """The illustration without the card frame, on the same public image host."""
    if image is None or "/normal/" not in image:
        return None
    return valid_image_url(image.replace("/normal/", "/art_crop/", 1))


def _number(value: object) -> float | None:
    return None if value is None or value == "" else float(str(value))


def _oracle_ids(db: sqlite3.Connection, card_ids: Sequence[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for card_id in card_ids:
        if card_id.startswith("scryfall:"):
            found[card_id] = card_id.removeprefix("scryfall:")
            continue
        row = db.execute("SELECT oracle_id FROM card_fact WHERE card_id = ?", (card_id,)).fetchone()
        if row is not None and row["oracle_id"] is not None:
            found[card_id] = str(row["oracle_id"])
    return found


def _roles(db: sqlite3.Connection, oracle_ids: Iterable[str]) -> dict[str, list[str]]:
    """The roles of exactly these cards; reading the whole role table takes most of a second."""
    return {
        oracle_id: [
            str(row["role"])
            for row in db.execute(
                "SELECT role FROM card_role WHERE oracle_id = ? ORDER BY role", (oracle_id,)
            )
        ]
        for oracle_id in set(oracle_ids)
    }


def _german(oracle_id: str | None, name: str) -> str | None:
    """The first printed German name that differs from the Oracle name, if one is known."""
    names = load_german_names().names_for(oracle_id) if oracle_id else None
    return next((n for n in names or () if n.casefold() != name.casefold()), None)


def _public_image(db: sqlite3.Connection, oracle_id: str | None) -> str | None:
    """The public picture of a card that is not in the collection (``scryfall:`` ids)."""
    if oracle_id is None:
        return None
    row = db.execute(
        "SELECT image_front FROM scryfall_card WHERE oracle_id = ?", (oracle_id,)
    ).fetchone()
    return valid_image_url(row["image_front"]) if row is not None else None


def _card(
    store: StudioStore,
    row: sqlite3.Row,
    oracle_id: str | None,
    roles: dict[str, list[str]],
) -> dict[str, object]:
    card_id = str(row["card_id"])
    name = str(row["oracle_name"])
    image = web_image_url(store, card_id) or _public_image(store.connection, oracle_id)
    free = row["available_lower_bound"]
    return {
        "card_id": card_id,
        "name": name,
        "german_name": _german(oracle_id, name),
        "type": builder.main_type(row["type_line"]),
        "type_line": row["type_line"],
        "mana_value": _number(row["mana_value"]),
        "mana_cost": row["mana_cost"],
        "colors": "".join(c for c in "WUBRG" if c in str(row["color_identity"] or "")),
        "oracle_text": row["oracle_text"],
        "basic": bool(row["is_basic_land"]),
        "roles": roles.get(oracle_id or "", []),
        "free": None if free is None else int(free),
        "image": image,
        "art": _art_url(image),
    }


def _working_list(
    store: StudioStore, deck_id: str, branch: str
) -> tuple[sqlite3.Row, list[RevisionCard], list[RevisionCard], dict[str, object] | None]:
    """The variant, its working list, its saved list and its draft (``None`` without one)."""
    db = store.connection
    head = db.execute(
        "SELECT b.revision_id, d.name FROM deck_branch b JOIN deck d USING (deck_id) "
        "WHERE b.deck_id = ? AND b.branch = ?",
        (deck_id, branch),
    ).fetchone()
    if head is None:
        raise KeyError(f"{deck_id}/{branch}")
    saved = [
        RevisionCard(str(r["card_id"]), int(r["quantity"]), str(r["zone"]))
        for r in db.execute(
            "SELECT card_id, quantity, zone FROM deck_revision_card WHERE revision_id = ? "
            "ORDER BY zone, card_id",
            (head["revision_id"],),
        )
    ]
    draft = builder.read_draft(store, deck_id, branch)
    if draft is None:
        return head, list(saved), saved, None
    entries = draft["cards"]
    if not isinstance(entries, list):
        raise ValueError("draft without a card list")
    working = [RevisionCard(str(e["card_id"]), int(e["quantity"]), str(e["zone"])) for e in entries]
    return head, working, saved, draft


def deck_spread(store: StudioStore, deck_id: str, branch: str) -> dict[str, object]:
    """The working list of a variant with pictures and facts. ``KeyError`` if unknown."""
    head, working, saved, draft = _working_list(store, deck_id, branch)
    rows = list_rows(store, working)
    # The saved list travels with its facts too, so a card that was taken off the table can
    # be shown and put back without a second question.
    present = {str(row["card_id"]) for row in rows}
    gone = [card for card in saved if card.card_id not in present]
    gone_rows = list_rows(store, gone) if gone else []
    oracle = _oracle_ids(store.connection, [str(r["card_id"]) for r in [*rows, *gone_rows]])
    roles = _roles(store.connection, oracle.values())

    def shown(row: sqlite3.Row) -> dict[str, object]:
        return {
            **_card(store, row, oracle.get(str(row["card_id"])), roles),
            "quantity": int(row["quantity"]),
            "zone": str(row["zone"]),
        }

    return {
        "deck_id": deck_id,
        "name": str(head["name"]),
        "branch": branch,
        "revision_id": str(head["revision_id"]),
        "draft_updated_at": None if draft is None else draft["updated_at"],
        "draft_base_revision_id": None if draft is None else draft["base_revision_id"],
        "cards": [shown(row) for row in rows],
        "taken_off": [shown(row) for row in gone_rows],
        "working": [asdict(card) for card in working],
        "saved": [asdict(card) for card in saved],
        "unresolved": len({card.card_id for card in working} - present),
        "shape": builder.deck_shape(rows),
        "issues": [asdict(issue) for issue in validate_rows(rows)],
    }


def spread_candidates(
    store: StudioStore,
    deck_id: str,
    branch: str,
    *,
    query: str = "",
    group: str | None = None,
    mana_value: int | None = None,
    limit: int = 60,
) -> dict[str, object]:
    """Free collection cards that may join the variant, best name match first, then by name.

    ``mana_value`` 7 means seven or more, as in the curve. ``matches`` is the count before
    ``limit`` and ``pool`` the count without any filter, so the page can show n of N.
    """
    _head, working, _saved, _draft = _working_list(store, deck_id, branch)
    db = store.connection
    in_deck: dict[str, int] = {}
    for card in working:
        in_deck[card.card_id] = in_deck.get(card.card_id, 0) + card.quantity
    commanders = [card.card_id for card in working if card.zone == "commander"]
    identity: frozenset[str] = frozenset() if commanders else frozenset("WUBRG")
    if commanders:
        cmd_meta = builder.card_metadata_by_id(db, commanders)
        for card_id in commanders:
            found = cmd_meta.get(card_id)
            raw_ci = found["color_identity"] if found else None
            identity |= color_set(None if raw_ci is None else str(raw_ci))
    wanted = fold_name(query)
    german = load_german_names()
    pool = 0
    ranked: list[tuple[int, str, sqlite3.Row]] = []
    for row in db.execute(
        "SELECT c.card_id, c.oracle_id, c.oracle_name, c.type_line, c.mana_value, c.mana_cost, "
        "c.color_identity, c.oracle_text, c.is_basic_land, i.available_lower_bound "
        "FROM card_fact c JOIN inventory i USING (card_id) "
        "WHERE c.commander_legal = 1 AND i.available_lower_bound > 0 ORDER BY c.oracle_name"
    ):
        if not color_set(row["color_identity"]) <= identity:
            continue
        text = str(row["oracle_text"] or "")
        free = int(row["available_lower_bound"])
        copies = copy_limit(row["is_basic_land"], text)
        limit_here = free if copies is None else min(copies, free)
        if in_deck.get(str(row["card_id"]), 0) >= limit_here:
            continue
        pool += 1
        kind = builder.main_type(row["type_line"])
        if group is not None and kind != group:
            continue
        if mana_value is not None:
            value = _number(row["mana_value"])
            if kind == "Land" or value is None or min(int(value), CURVE_TOP) != mana_value:
                continue
        name = str(row["oracle_name"])
        rank = 0
        if wanted:
            names = [fold_name(name), *map(fold_name, german.names_for(row["oracle_id"]) or ())]
            if any(n.startswith(wanted) for n in names):
                rank = 0
            elif any(wanted in n for n in names):
                rank = 1
            elif wanted in fold_name(str(row["type_line"] or "")) or wanted in fold_name(text):
                rank = 2
            else:
                continue
        ranked.append((rank, name.casefold(), row))
    ranked.sort(key=lambda item: item[:2])
    shown = ranked[: max(1, min(limit, MAX_CANDIDATES))]
    roles = _roles(db, [str(row["oracle_id"]) for *_, row in shown if row["oracle_id"]])
    return {
        "pool": pool,
        "matches": len(ranked),
        "cards": [
            _card(store, row, None if row["oracle_id"] is None else str(row["oracle_id"]), roles)
            for _rank, _name, row in shown
        ],
    }
