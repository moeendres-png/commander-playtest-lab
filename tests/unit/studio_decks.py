"""A small Studio store with a legal deck, and what a test needs to open a real browser.

Every card is invented except the basic land. The store holds a few owned cards
(``card:project:…``) linked to public card data, so decks can be stored, exported and started.
"""

from __future__ import annotations

import gzip
import json
import os
import socket
from pathlib import Path

from commander_lab.studio import RevisionCard, StudioStore, catalog, create_revision
from tests.unit.studio_synth import SOURCE

IMAGE = "https://cards.scryfall.io/normal/front/a/b/{}.jpg"


def _card(
    number: int, name: str, colors: str, type_line: str, **extra: object
) -> dict[str, object]:
    row: dict[str, object] = {
        "card_id": f"card:project:{number:04d}",
        "oracle_id": None,
        "oracle_name": name,
        "color_identity": colors,
        "mana_cost": "{1}",
        "mana_value": 1,
        "type_line": type_line,
        "oracle_text": "",
        "is_basic_land": False,
        "commander_legal": True,
        "legality_verified_at": "2026-11-07",
        "identity_evidence_type": "synthetic",
    }
    row.update(extra)
    return row


def _synthetic_cards() -> list[dict[str, object]]:
    cards = [
        _card(1, "Test Commander", "GWU", "Legendary Creature — Human Druid"),
        _card(2, "Forest", "G", "Basic Land — Forest", is_basic_land=True),
        _card(3, "Red Outsider", "R", "Creature — Goblin"),
        _card(4, "Banned Relic", "", "Artifact", commander_legal=False),
        _card(5, "Unverified Charm", "U", "Instant", commander_legal=None),
        _card(6, "Reserved Bear", "G", "Creature — Bear"),
        _card(7, "Swarm Rat", "W", "Creature — Rat",
              oracle_text="A deck can have any number of cards named Swarm Rat."),
    ]  # fmt: skip
    cards += [_card(100 + i, f"Filler {i:02d}", "GWU"[i % 3], "Creature") for i in range(70)]
    return cards


def add_collection(store: StudioStore) -> None:
    """The synthetic cards as owned cards: 40 Forest, 30 Swarm Rat, one of each other card."""
    db = store.connection
    db.execute(
        "INSERT INTO source(source_id, data_class, title, sha256, imported_at) "
        "VALUES (?, 'ORIGINAL_SOURCE', 'cards.csv', 'x', '2026-11-07T00:00:00Z')",
        (SOURCE,),
    )
    for card in _synthetic_cards():
        row = {**card, "identity_evidence": card["identity_evidence_type"], "source_id": SOURCE}
        del row["identity_evidence_type"]
        db.execute(
            f"INSERT INTO card({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
            tuple(row.values()),
        )
        name = str(card["oracle_name"])
        owned = {"Forest": 40, "Swarm Rat": 30}.get(name, 1)
        reserved = 1 if name == "Reserved Bear" else 0
        db.execute(
            "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
            "available_lower_bound, quantity_exact, lots, last_verified_at, source_id) "
            "VALUES (?, ?, ?, ?, ?, 1, 1, '2026-11-07', ?)",
            (card["card_id"], owned, owned, reserved, owned - reserved, SOURCE),
        )
    db.commit()


def _public(name: str, colors: list[str], type_line: str, **extra: object) -> dict[str, object]:
    slug = name.casefold().replace(" ", "-").replace("/", "")
    card: dict[str, object] = {
        "id": f"print-{slug}",
        "oracle_id": f"oracle-{slug}",
        "name": name,
        "layout": "normal",
        "mana_cost": "{1}{G}",
        "cmc": 2.0,
        "type_line": type_line,
        "oracle_text": "",
        "color_identity": colors,
        "legalities": {"commander": "legal"},
        "keywords": [],
        "image_uris": {"normal": IMAGE.format(slug)},
    }
    card.update(extra)
    return card


def _public_file(path: Path) -> Path:
    cards = [
        _public("Test Commander", ["G", "U", "W"], "Legendary Creature — Human Druid"),
        _public("Forest", ["G"], "Basic Land — Forest", mana_cost="", cmc=0.0, produced_mana=["G"]),
        _public("Red Outsider", ["R"], "Creature — Goblin"),
        _public("Banned Relic", [], "Artifact", legalities={"commander": "banned"}),
        _public("Unverified Charm", ["U"], "Instant"),
        # the workbook says G; the public data says GW
        _public("Reserved Bear", ["G", "W"], "Creature — Bear"),
        _public("Swarm Rat", ["W"], "Creature — Rat",
                oracle_text="A deck can have any number of cards named Swarm Rat."),
        _public("Token Thing", ["G"], "Token Creature", layout="token"),
        {
            "id": "print-two-face",
            "oracle_id": "oracle-two-face",
            "name": "Filler 00 // Hidden Back",
            "layout": "transform",
            "cmc": 3.0,
            "type_line": "Creature — Wolf // Land",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "card_faces": [
                {"name": "Filler 00", "mana_cost": "{2}{G}", "oracle_text": "Front.",
                 "image_uris": {"normal": IMAGE.format("two-face-front")}},
                {"name": "Hidden Back", "mana_cost": "", "oracle_text": "Back.",
                 "image_uris": {"normal": IMAGE.format("two-face-back")}},
            ],
        },
    ]  # fmt: skip
    cards += [_public(f"Filler {i:02d}", ["GWU"[i % 3]], "Creature") for i in range(1, 70)]
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("[\n" + ",\n".join(json.dumps(card) for card in cards) + "\n]\n")
    return path


def _fill(store: StudioStore, folder: Path) -> dict[str, object]:
    add_collection(store)
    return catalog.import_scryfall_oracle(store, _public_file(folder / "oracle.jsonl.gz"))


def _deck() -> list[RevisionCard]:
    cards = [RevisionCard("card:project:0001", 1, "commander")]
    cards += [RevisionCard(f"card:project:{100 + i:04d}") for i in range(70)]
    cards.append(RevisionCard("card:project:0002", 29))
    return cards


def _insert_scryfall(
    store: StudioStore,
    *,
    oracle_id: str,
    name: str,
    colors: str,
    type_line: str,
    oracle_text: str = "",
    legality: str = "legal",
) -> None:
    db = store.connection
    source_id = str(db.execute("SELECT source_id FROM scryfall_card LIMIT 1").fetchone()[0])
    db.execute(
        "INSERT OR REPLACE INTO scryfall_card("
        "oracle_id, scryfall_id, name, front_name, layout, mana_cost, mana_value, type_line, "
        "oracle_text, color_identity, commander_legality, edhrec_rank, keywords, produced_mana, "
        "power, toughness, game_changer, released_at, image_front, image_back, source_id) "
        "VALUES (?, ?, ?, ?, 'normal', '{3}', 3.0, ?, ?, ?, ?, NULL, '', '', NULL, NULL, 0, "
        "'2026-01-01', NULL, NULL, ?)",
        (
            oracle_id,
            f"scry-{oracle_id}",
            name,
            name,
            type_line,
            oracle_text,
            colors,
            legality,
            source_id,
        ),
    )


def _node_path() -> str:
    parts = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    for candidate in (
        "/usr/local/lib/node_modules_global",
        "/usr/lib/node_modules",
        "/usr/local/lib/node_modules",
        "/opt/node-tools/node_modules",
    ):
        if Path(candidate, "playwright").is_dir():
            parts.append(candidate)
    return os.pathsep.join(parts)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def save_revision(
    folder: Path,
    deck_id: str,
    cards: list[dict[str, object]],
    *,
    note: str = "",
    branch: str = "main",
    parent: str | None = None,
) -> str:
    """Store a list of card ids as a revision, also one no deck check would let pass."""
    store = StudioStore.open(folder)
    try:
        return create_revision(
            store,
            deck_id=deck_id,
            name=deck_id,
            cards=[
                RevisionCard(str(c["card_id"]), int(str(c["quantity"])), str(c["zone"]))
                for c in cards
            ],
            note=note,
            branch=branch,
            parent_revision_id=parent,
        )
    finally:
        store.close()
