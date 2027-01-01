"""Text lists as store decks: the way a deck built elsewhere gets into the simulations.

The two BUILD studios are separate programs (``AGENTS.md`` §1); their decks arrive as an exported
text list. The list is read and checked by the same code as a play deck (``play_decks``) and then
stored as a revision, so a changed list of the same deck becomes the next revision and can be
compared with the one before. The host's decks from the deck builder of the PLAY pages
(``play_decks``) are taken over the same way (:func:`sync_play_decks`), so every deck of the host
can take a seat, be simulated and be compared.
"""

from __future__ import annotations

import json
import re
import threading
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import cast

from . import play_decks
from .decks import DECKS_DIR, RevisionCard, branch_head, create_revision
from .store import StudioStore

_SLUG = re.compile(r"[^a-z0-9]+")


class ListRefused(ValueError):
    """The list has problems; ``check`` is the construction check that names them."""

    def __init__(self, check: dict[str, object]) -> None:
        problems = cast(list[dict[str, object]], check["problems"])
        super().__init__("; ".join(str(problem["message"]) for problem in problems[:3]))
        self.check = check


def _card_ids(store: StudioStore, oracle_ids: Iterable[str]) -> dict[str, str]:
    """The stored card of each Oracle id, else its public entry (``scryfall:<oracle_id>``)."""
    found = {oracle_id: f"scryfall:{oracle_id}" for oracle_id in oracle_ids}
    marks = ",".join("?" for _ in found)
    for row in store.connection.execute(
        f"SELECT oracle_id, card_id FROM card WHERE oracle_id IN ({marks}) "
        "ORDER BY card_id LIKE 'scryfall:%' DESC, card_id DESC",
        list(found),
    ):
        found[str(row["oracle_id"])] = str(row["card_id"])
    return found


def _revision_cards(store: StudioStore, deck: play_decks._Deck) -> list[RevisionCard]:
    leaders = Counter(card.oracle_id for card in deck.commanders)
    ids = _card_ids(store, [*leaders, *deck.main])
    return [RevisionCard(ids[key], count, "commander") for key, count in leaders.items()] + [
        RevisionCard(ids[key], count, "main") for key, count in deck.main.items()
    ]


def _free_deck_id(store: StudioStore, name: str) -> str:
    base = _SLUG.sub("-", name.casefold()).strip("-") or "deck"
    deck_id, number = base, 2
    while store.connection.execute("SELECT 1 FROM deck WHERE deck_id = ?", (deck_id,)).fetchone():
        deck_id = f"{base}-{number}"
        number += 1
    return deck_id


def _store(store: StudioStore, deck: play_decks._Deck, deck_id: str, name: str, note: str) -> str:
    """The next revision of ``deck_id`` (its first one when the deck is new)."""
    return create_revision(
        store,
        deck_id=deck_id,
        name=name,
        cards=_revision_cards(store, deck),
        note=note,
        expected_parent=branch_head(store.connection, deck_id, "main"),
    )


def store_text_deck(
    store: StudioStore,
    text: str,
    *,
    name: str | None = None,
    deck_id: str | None = None,
    note: str = "",
) -> dict[str, object]:
    """Store a text list as a new deck, or with ``deck_id`` as the next revision of that deck.

    A list with a problem is refused (``ListRefused``): a simulation needs a complete, legal deck
    of cards the engine knows. The same list for the same deck gives the same revision."""
    if deck_id is not None and play_decks.DECK_ID.match(deck_id):
        raise play_decks.PlayDeckError(
            "Dieses Deck gehört zum Deck-Editor. Ändere es dort.",
            "This deck belongs to the deck builder. Change it there.",
        )
    check, deck = play_decks._check(play_decks.card_index(store), text, name)
    if not check["ok"]:
        raise ListRefused(check)
    if deck_id is None:
        title, parent = str(check["name"]), None
        deck_id = _free_deck_id(store, title)
    else:
        row = store.connection.execute(
            "SELECT name FROM deck WHERE deck_id = ?", (deck_id,)
        ).fetchone()
        if row is None:
            raise KeyError(deck_id)
        title, parent = str(row["name"]), branch_head(store.connection, deck_id, "main")
    revision_id = _store(store, deck, deck_id, title, note)
    return {
        "deck_id": deck_id,
        "revision_id": revision_id,
        "name": title,
        "commanders": check["commanders"],
        "count": check["count"],
        "unchanged": revision_id == parent,
    }


def store_ready_deck(store: StudioStore, ready_id: str, name: str, path: Path) -> dict[str, object]:
    """Take a ready-made deck of the repository as a deck of the host, so it can sit at seat 1.

    It keeps one id per ready-made deck: taken twice, it is the same deck and revision. It passes
    the same check as a pasted list."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    deck = raw["deck"] if isinstance(raw.get("deck"), dict) else raw
    lines: dict[bool, list[str]] = {True: [], False: []}
    for card in deck["cards"]:
        lines[card["zone"] == "commander"].append(f"{card['quantity']} {card['oracle_name']}")
    text = "\n".join(["Commander", *lines[True], "", "Deck", *lines[False], ""])
    check, read = play_decks._check(play_decks.card_index(store), text, name)
    if not check["ok"]:
        raise ListRefused(check)
    deck_id = f"ready-{_SLUG.sub('-', ready_id.casefold()).strip('-')}"
    revision_id = branch_head(store.connection, deck_id, "main")
    if revision_id is None:
        revision_id = _store(store, read, deck_id, str(check["name"]), "")
    return {
        "deck_id": deck_id,
        "revision_id": revision_id,
        "name": check["name"],
        "commanders": check["commanders"],
        "count": check["count"],
    }


_sync_lock = threading.Lock()
_synced: dict[tuple[str, str], str] = {}  # (store file, deck id) -> the ``updated`` taken over


def sync_play_decks(store: StudioStore, data_folder: str | Path) -> int:
    """Take the host's finished decks of the deck builder over as revisions; how many were new.

    A deck keeps its id (``pd-…``), so a changed deck becomes its next revision. Drafts with a
    problem stay with the deck builder, and so do the decks of friends."""
    taken = 0
    with _sync_lock:
        for path in sorted((Path(data_folder) / play_decks.FOLDER).glob("pd-*.json")):
            key = (str(store.path), path.stem)
            if not play_decks.DECK_ID.match(path.stem):
                continue
            try:
                stored = play_decks._load(path)
                if stored["owner"] or _synced.get(key) == stored["updated"]:
                    continue
                index = play_decks.card_index(store)
                if not index.available:
                    return taken  # no card data yet: every card would be unknown
                check, deck = play_decks._check(index, stored["text"], stored["name"])
            except (KeyError, play_decks.PlayDeckError):
                continue  # deleted a moment ago or damaged; the deck builder shows it
            if check["ok"]:
                before = branch_head(store.connection, path.stem, "main")
                taken += _store(store, deck, path.stem, str(check["name"]), "") != before
                with store.connection:
                    store.connection.execute(
                        "UPDATE deck SET name = ? WHERE deck_id = ? AND name <> ?",
                        (str(check["name"]), path.stem, str(check["name"])),
                    )
            _synced[key] = stored["updated"]
    return taken


def deleted_play_deck(data_folder: str | Path, deck_id: str) -> bool:
    """Whether a stored deck came from the deck builder and was deleted there. Its games and
    series stay; it is only no longer offered."""
    return bool(play_decks.DECK_ID.match(deck_id)) and not (
        (Path(data_folder) / play_decks.FOLDER / f"{deck_id}.json").exists()
    )


def resolve_repo_baseline_cards(
    store: StudioStore, baseline_id: str, *, decks_dir: Path | None = None
) -> list[RevisionCard]:
    """The cards of a checked-in deck list (``repo:<stem>``, a file of ``data/decks``).

    A list the card data cannot read in full is a ``ValueError``, never a shorter deck.
    """
    if not baseline_id.startswith("repo:"):
        raise KeyError(baseline_id)
    stem = baseline_id[len("repo:") :].strip()
    if not stem or "/" in stem or "\\" in stem or "\x00" in stem or ".." in stem:
        raise KeyError(baseline_id)
    folder = decks_dir if decks_dir is not None else DECKS_DIR
    candidate = folder / f"{stem}.txt"
    try:
        if candidate.resolve().parent != folder.resolve() or not candidate.is_file():
            raise KeyError(baseline_id)
    except OSError as error:  # e.g. over-long names: refuse like any other unknown id
        raise KeyError(baseline_id) from error
    text = candidate.read_text(encoding="utf-8")
    index = play_decks.card_index(store)
    found = play_decks.read_list(index, text)
    if not index.available or found.unread:
        raise ValueError(
            f"Die Deckliste {baseline_id} ist mit den Kartendaten nicht vollständig lesbar."
        )
    return _revision_cards(store, play_decks._read_commanders(found))
