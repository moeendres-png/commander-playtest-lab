"""TAM protection/recovery V1: documented mechanisms in the current draft.

Descriptive only. A static registry of hand-verified card profiles is matched
against the scoped draft; presence in the deck is not availability in hand or
on the battlefield, and no score, quota or survival claim is derived.
Unknown coverage is never zero: a card without a verified profile for a row
is unassessed for that row, and a changed Oracle text invalidates its profile.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

from . import tam_finder_evidence, tam_shortlist_store
from .store import SCHEMA_VERSION, _repository_root, studio_data_dir
from .tam_shortlist import ShortlistRefused, VariantView

Row = Literal["attacks", "removal", "recovery"]
ROWS: tuple[Row, ...] = ("attacks", "removal", "recovery")


class Fact(TypedDict):
    row: Row
    protected_object: str
    threat: str
    mechanism_en: str
    mechanism_de: str
    condition_en: str
    condition_de: str
    timing_en: str
    timing_de: str
    limitation_en: str
    limitation_de: str


@dataclass(frozen=True, slots=True)
class Profile:
    digest: str
    assessed: frozenset[Row]
    facts: tuple[Fact, ...]
    negative_en: str = ""
    negative_de: str = ""


def _digest(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.replace("\u2212", "-").replace("\u2019", "'")).strip()
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def _fact(
    row: Row,
    obj: str,
    threat: str,
    en: str,
    de: str,
    cond_en: str,
    cond_de: str,
    timing_en: str,
    timing_de: str,
    lim_en: str,
    lim_de: str,
) -> Fact:
    return {
        "row": row,
        "protected_object": obj,
        "threat": threat,
        "mechanism_en": en,
        "mechanism_de": de,
        "condition_en": cond_en,
        "condition_de": cond_de,
        "timing_en": timing_en,
        "timing_de": timing_de,
        "limitation_en": lim_en,
        "limitation_de": lim_de,
    }


# Digests are over the pinned local Oracle text; a text change invalidates the
# profile instead of silently keeping the claim. Assessed rows are only the
# rows actually reviewed for that card; a positive fact may be partial.
REGISTRY: dict[str, Profile] = {
    "Tomik, Orzhov Lawmage": Profile(
        "73937e9b8a793f62",
        frozenset({"attacks"}),
        (
            _fact(
                "attacks",
                "each planeswalker you control",
                "declared attackers",
                "No more than one creature can attack each of your planeswalkers each combat.",
                "Höchstens eine Kreatur kann jeden deiner Planeswalker pro Kampf angreifen.",
                "Tomik on the battlefield",
                "Tomik auf dem Spielfeld",
                "While Tomik is on the battlefield",
                "Solange Tomik auf dem Spielfeld ist",
                "Per walker and per combat, not a turn-cycle cap; two walkers can each be "
                "attacked by one creature, and successive opponents can attack again. "
                "Attackers put directly into combat may bypass the declaration restriction.",
                "Pro Walker und Kampf, keine Obergrenze pro Zugrunde; zwei Walker können je "
                "von einer Kreatur angegriffen werden, und weitere Gegner können erneut "
                "angreifen. Direkt in den Kampf gebrachte Angreifer können die "
                "Deklarationsbeschränkung umgehen.",
            ),
        ),
    ),
    "Onakke Oathkeeper": Profile(
        "888e750e29e62ced",
        frozenset({"attacks", "recovery"}),
        (
            _fact(
                "attacks",
                "planeswalkers you control",
                "declared attackers",
                "Attack tax: {1} for each creature attacking a planeswalker you control.",
                "Angriffssteuer: {1} für jede Kreatur, die einen deiner Planeswalker angreift.",
                "Onakke on the battlefield",
                "Onakke auf dem Spielfeld",
                "While Onakke is on the battlefield",
                "Solange Onakke auf dem Spielfeld ist",
                "A tax, not a cap or prevention; an opponent who can pay still attacks.",
                "Eine Steuer, keine Obergrenze oder Verhinderung; wer zahlen kann, greift an.",
            ),
            _fact(
                "recovery",
                "one planeswalker card in your graveyard",
                "walker in graveyard",
                "{4}{W}{W}, exile this card from your graveyard: return target planeswalker "
                "card from your graveyard to the battlefield.",
                "{4}{W}{W}, schicke diese Karte aus deinem Friedhof ins Exil: Bringe eine "
                "Planeswalker-Karte deiner Wahl aus deinem Friedhof aufs Spielfeld zurück.",
                "Onakke and the walker in your graveyard; mana available",
                "Onakke und der Walker in deinem Friedhof; Mana verfügbar",
                "Activated ability from the graveyard",
                "Aktivierte Fähigkeit aus dem Friedhof",
                "One walker only; exiled cards and the command zone are not recoverable this way.",
                "Nur ein Walker; exilierte Karten und die Kommandozone sind so nicht zurückholbar.",
            ),
        ),
    ),
    "Silent Arbiter": Profile(
        "ad8b0357f14970ee",
        frozenset({"attacks"}),
        (
            _fact(
                "attacks",
                "all combat",
                "declared attackers",
                "No more than one creature can attack each combat (and no more than one can block).",
                "Höchstens eine Kreatur kann pro Kampf angreifen (und höchstens eine blocken).",
                "Silent Arbiter on the battlefield",
                "Silent Arbiter auf dem Spielfeld",
                "While Silent Arbiter is on the battlefield",
                "Solange Silent Arbiter auf dem Spielfeld ist",
                "Global per combat, not per turn cycle; later combats are capped again, not prevented.",
                "Global pro Kampf, nicht pro Zugrunde; spätere Kämpfe sind erneut gedeckelt, "
                "nicht verhindert.",
            ),
        ),
    ),
    "The Eternal Wanderer": Profile(
        "712f8ec98c3d42c9",
        frozenset({"attacks"}),
        (
            _fact(
                "attacks",
                "The Eternal Wanderer itself",
                "declared attackers",
                "No more than one creature can attack The Eternal Wanderer each combat.",
                "Höchstens eine Kreatur kann The Eternal Wanderer pro Kampf angreifen.",
                "The Eternal Wanderer on the battlefield",
                "The Eternal Wanderer auf dem Spielfeld",
                "While it is on the battlefield",
                "Solange sie auf dem Spielfeld ist",
                "Self only; Tam and other walkers are not protected by this.",
                "Nur sie selbst; Tam und andere Walker sind dadurch nicht geschützt.",
            ),
        ),
    ),
    "Elspeth, Sun's Champion": Profile(
        "0c9015eab106e5f2",
        frozenset({"attacks"}),
        (
            _fact(
                "attacks",
                "planeswalkers you control",
                "declared attackers",
                "+1 creates three 1/1 Soldier tokens that can block in later combats.",
                "+1 erzeugt drei 1/1-Soldaten-Spielsteine, die in späteren Kämpfen blocken können.",
                "Elspeth on the battlefield and the ability resolves; tokens survive until combat",
                "Elspeth auf dem Spielfeld und die Fähigkeit verrechnet; Spielsteine überleben bis zum Kampf",
                "Future blockers, not an immediate answer",
                "Zukünftige Blocker, keine sofortige Antwort",
                "Blockers do not stop evasion or damage that bypasses blocking.",
                "Blocker stoppen keine Ausweichfähigkeit oder Schaden, der Blocken umgeht.",
            ),
        ),
    ),
    "Crawlspace": Profile(
        "3553e0e3a6dd20f4",
        frozenset({"attacks"}),
        (),
        "Player only: caps creatures attacking you, not your planeswalkers.",
        "Nur Spieler: deckelt Angreifer auf dich, nicht auf deine Planeswalker.",
    ),
    "Ghostly Prison": Profile(
        "4855567076dcb70b",
        frozenset({"attacks"}),
        (),
        "Player only: tax on creatures attacking you, not your planeswalkers.",
        "Nur Spieler: Steuer auf Angreifer auf dich, nicht auf deine Planeswalker.",
    ),
    "Heroic Intervention": Profile(
        "959e375069def674",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "permanents you control",
                "destroy / targeted removal",
                "Permanents you control gain hexproof and indestructible until end of turn.",
                "Permanente unter deiner Kontrolle erhalten Hexproof und Unzerstörbarkeit bis "
                "zum Ende des Zuges.",
                "Cast and resolved before the removal resolves; mana available",
                "Gewirkt und verrechnet, bevor das Removal verrechnet; Mana verfügbar",
                "Until end of turn",
                "Bis zum Ende des Zuges",
                "Does not protect against untargeted exile, sacrifice, bounce, damage or "
                "0-loyalty loss; a later wipe after expiry is not covered.",
                "Schützt nicht vor ungezieltem Exil, Opfern, Zurückschicken, Schaden oder "
                "Loyalitätsverlust auf 0; ein späterer Wipe nach Ablauf ist nicht abgedeckt.",
            ),
        ),
    ),
    "Teferi's Protection": Profile(
        "dcdf961cf45711bb",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "you and permanents you control",
                "removal / board wipe",
                "Your permanents phase out and you gain protection from everything until your next turn.",
                "Deine Permanenten phasen aus und du erhältst Schutz vor allem bis zu deinem "
                "nächsten Zug.",
                "Cast and resolved before the wipe resolves; mana available",
                "Gewirkt und verrechnet, bevor der Wipe verrechnet; Mana verfügbar",
                "Until your next turn (phase in before untap)",
                "Bis zu deinem nächsten Zug (Phasen vor dem Enttappen)",
                "Not an answer after the wipe has resolved; a later wipe after expiry is not covered.",
                "Keine Antwort, nachdem der Wipe verrechnet ist; ein späterer Wipe nach Ablauf "
                "ist nicht abgedeckt.",
            ),
        ),
    ),
    "Ripples of Potential": Profile(
        "5f395604bb65ead0",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "chosen permanents with counters",
                "removal / board wipe",
                "Proliferate, then chosen permanents that had a counter put on them this way phase out.",
                "Wuchern, dann phasen gewählte Permanente aus, auf die so eine Marke gelegt wurde.",
                "Only permanents that received a counter this way; cast before the wipe resolves",
                "Nur Permanente, die so eine Marke erhalten haben; vor Verrechnung des Wipes wirken",
                "Phase out until your next untap step",
                "Ausphasen bis zu deinem nächsten Enttappsegment",
                "No blanket board protection; permanents without counters stay.",
                "Kein pauschaler Boardschutz; Permanente ohne Marken bleiben.",
            ),
        ),
    ),
    "Counterspell": Profile(
        "6e7e3fa9bb231a1c",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "the targeted spell",
                "counterable spell on the stack",
                "Counter target spell.",
                "Neutralisiere einen Zauberspruch deiner Wahl.",
                "Spell still on the stack and counterable; {U}{U} available",
                "Zauber noch auf dem Stapel und neutralisierbar; {U}{U} verfügbar",
                "Before resolution only",
                "Nur vor der Verrechnung",
                "Does not protect against abilities, already-resolved spells or uncounterable spells.",
                "Schützt nicht vor Fähigkeiten, bereits verrechneten oder nicht neutralisierbaren "
                "Zaubern.",
            ),
        ),
    ),
    "Fierce Guardianship": Profile(
        "2a8b6e6d5ccf1ed4",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "the targeted noncreature spell",
                "counterable noncreature spell",
                "Counter target noncreature spell; free only if you control a commander.",
                "Neutralisiere einen Nichtkreaturen-Zauber deiner Wahl; nur kostenlos, wenn du "
                "einen Commander kontrollierst.",
                "Noncreature spell on the stack; alternate cost needs your commander on the battlefield",
                "Nichtkreaturen-Zauber auf dem Stapel; Alternativkosten brauchen deinen Commander "
                "auf dem Spielfeld",
                "Before resolution only",
                "Nur vor der Verrechnung",
                "Creature spells and abilities are not covered; without Tam it costs {2}{U}.",
                "Kreaturenzauber und Fähigkeiten sind nicht abgedeckt; ohne Tam kostet es {2}{U}.",
            ),
        ),
    ),
    "Sanctum Lurker": Profile(
        "1a39e47ea0d617cb",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "planeswalkers you control",
                "0-loyalty state-based action",
                "Planeswalkers you control aren't put into graveyards for having 0 loyalty.",
                "Planeswalker unter deiner Kontrolle werden nicht für 0 Loyalität in Friedhöfe gelegt.",
                "Sanctum Lurker on the battlefield",
                "Sanctum Lurker auf dem Spielfeld",
                "While Sanctum Lurker is on the battlefield",
                "Solange Sanctum Lurker auf dem Spielfeld ist",
                "0-loyalty survival only; not protection from removal, exile or combat damage.",
                "Nur Überleben bei 0 Loyalität; kein Schutz vor Removal, Exil oder Kampfschaden.",
            ),
        ),
    ),
    "Semester's End": Profile(
        "c89dfb25f6b7e85e",
        frozenset({"removal"}),
        (
            _fact(
                "removal",
                "target creatures/planeswalkers you control",
                "removal / board wipe",
                "Exile any number of target creatures and/or planeswalkers you control; they "
                "return at the next end step with an additional counter.",
                "Schicke beliebig viele Kreaturen und/oder Planeswalker deiner Wahl unter deiner "
                "Kontrolle ins Exil; sie kommen im nächsten Endsegment mit einer zusätzlichen "
                "Marke zurück.",
                "Cast before the wipe resolves; targets chosen on cast",
                "Vor Verrechnung des Wipes wirken; Ziele beim Wirken wählen",
                "Return at the beginning of the next end step",
                "Rückkehr zu Beginn des nächsten Endsegments",
                "Preemptive temporary exile, not graveyard recovery; untargeted permanents stay.",
                "Vorbeugendes vorübergehendes Exil, keine Friedhof-Wiederherstellung; nicht "
                "gewählte Permanente bleiben.",
            ),
        ),
    ),
    "Primevals' Glorious Rebirth": Profile(
        "4dcd9f5fd9214aec",
        frozenset({"recovery"}),
        (
            _fact(
                "recovery",
                "legendary permanent cards in your graveyard",
                "walkers in graveyard",
                "Return all legendary permanent cards from your graveyard to the battlefield.",
                "Bringe alle legendären Permanent-Karten aus deinem Friedhof aufs Spielfeld zurück.",
                "Legendary sorcery: cast only while you control a legendary creature or planeswalker; "
                "on an empty board after a wipe it may be uncastable",
                "Legendäre Hexerei: nur wirken, solange du eine legendäre Kreatur oder einen "
                "Planeswalker kontrollierst; auf leerem Board nach einem Wipe evtl. nicht wirkbar",
                "Sorcery speed, {5}{W}{B}",
                "Hexerei-Geschwindigkeit, {5}{W}{B}",
                "Graveyard only; exiled cards and the command zone are not recoverable this way, "
                "and nonlegendary permanents stay in the graveyard.",
                "Nur Friedhof; exilierte Karten und die Kommandozone sind so nicht zurückholbar, "
                "und nichtlegendäre Permanente bleiben im Friedhof.",
            ),
        ),
    ),
}


class Slot(TypedDict):
    name: str
    quantity: int
    oracle_text: str | None


class CardRow(TypedDict):
    name: str
    quantity: int
    status: Literal["positive", "assessed_negative", "unknown"]
    facts: list[Fact]
    negative_en: str
    negative_de: str


class RowAnswer(TypedDict):
    row: Row
    positive_copies: int
    assessed_copies: int
    total_copies: int
    unassessed_copies: int
    complete: bool
    cards: list[CardRow]


class Answer(TypedDict):
    status: Literal["available", "missing_draft", "empty_draft"]
    total_copies: int
    positive_union_copies: int
    rows: list[RowAnswer]
    commander_note_en: str
    commander_note_de: str


def assess(slots: list[Slot]) -> Answer:
    """Assess noncommander draft slots; quantities are physical copies."""
    total = sum(slot["quantity"] for slot in slots)
    rows: list[RowAnswer] = []
    union: set[int] = set()
    for row in ROWS:
        cards: list[CardRow] = []
        positive = assessed = 0
        for index, slot in enumerate(slots):
            profile = REGISTRY.get(slot["name"])
            if profile is not None and (
                slot["oracle_text"] is None or _digest(slot["oracle_text"]) != profile.digest
            ):
                profile = None  # changed or missing Oracle text invalidates the profile
            facts = [f for f in profile.facts if f["row"] == row] if profile else []
            if facts:
                status: Literal["positive", "assessed_negative", "unknown"] = "positive"
                positive += slot["quantity"]
                union.add(index)
            elif profile is not None and row in profile.assessed:
                status = "assessed_negative"
            else:
                status = "unknown"
            if profile is not None and row in profile.assessed:
                assessed += slot["quantity"]
            if status != "unknown" or profile is not None:
                cards.append(
                    {
                        "name": slot["name"],
                        "quantity": slot["quantity"],
                        "status": status,
                        "facts": facts,
                        "negative_en": profile.negative_en if profile and row == "attacks" else "",
                        "negative_de": profile.negative_de if profile and row == "attacks" else "",
                    }
                )
        rows.append(
            {
                "row": row,
                "positive_copies": positive,
                "assessed_copies": assessed,
                "total_copies": total,
                "unassessed_copies": total - assessed,
                "complete": assessed == total and total > 0,
                "cards": cards,
            }
        )
    return {
        "status": "available" if total else "empty_draft",
        "total_copies": total,
        "positive_union_copies": sum(slots[i]["quantity"] for i in union),
        "rows": rows,
        "commander_note_en": "Tam recast from the command zone costs {1}{G}{U} plus {2} "
        "for each previous cast from the command zone (not per removal). The commander "
        "is context and is not counted in any row.",
        "commander_note_de": "Tam aus der Kommandozone erneut zu wirken kostet {1}{G}{U} "
        "plus {2} für jedes frühere Wirken aus der Kommandozone (nicht pro Removal). "
        "Der Commander ist Kontext und wird in keiner Zeile gezählt.",
    }


def _resolve(db: sqlite3.Connection, card_id: str) -> Slot | None:
    oracle_id = card_id.removeprefix("scryfall:") if card_id.startswith("scryfall:") else None
    if oracle_id is None:
        row = db.execute("SELECT oracle_id FROM card WHERE card_id = ?", (card_id,)).fetchone()
        oracle_id = row[0] if row and isinstance(row[0], str) else None
    if oracle_id:
        row = db.execute(
            "SELECT name, oracle_text FROM scryfall_card WHERE oracle_id = ? LIMIT 1",
            (oracle_id,),
        ).fetchone()
        if row and isinstance(row[0], str):
            return {
                "name": row[0],
                "quantity": 0,
                "oracle_text": row[1] if isinstance(row[1], str) else None,
            }
    row = db.execute(
        "SELECT oracle_name, oracle_text FROM card_fact WHERE card_id = ? LIMIT 1", (card_id,)
    ).fetchone()
    if row and isinstance(row[0], str):
        return {
            "name": row[0],
            "quantity": 0,
            "oracle_text": row[1] if isinstance(row[1], str) else None,
        }
    return None


def _read_verified(db: sqlite3.Connection, expected: VariantView) -> Answer:
    authority, _tam = tam_shortlist_store._verified_variant(db, expected)
    view = authority.view
    entries: list[tuple[str, int]] = []
    if view.draft_stamp:
        row = db.execute(
            "SELECT cards FROM deck_draft WHERE deck_id = ? AND branch = ?",
            (view.deck_id, view.branch),
        ).fetchone()
        if row is None:
            raise ShortlistRefused("variant_unavailable")
        try:
            payload = json.loads(row[0])
        except (TypeError, ValueError):
            raise ShortlistRefused("variant_unavailable") from None
        for item in payload if isinstance(payload, list) else []:
            if isinstance(item, dict) and item.get("zone") == "main":
                entries.append((str(item.get("card_id", "")), int(item.get("quantity", 0))))
    else:
        entries = [
            (str(r[0]), int(r[1]))
            for r in db.execute(
                "SELECT card_id, quantity FROM deck_revision_card "
                "WHERE revision_id = ? AND zone = 'main'",
                (view.revision_id,),
            )
        ]
    slots: list[Slot] = []
    for card_id, quantity in entries:
        if quantity <= 0:
            continue
        slot = _resolve(db, card_id)
        if slot is None:
            slot = {"name": card_id, "quantity": 0, "oracle_text": None}
        slot["quantity"] = quantity
        slots.append(slot)
    return assess(slots)


def read_local(directory: str | Path | None, expected: VariantView) -> Answer:
    """Read an existing current-schema protection snapshot without preparing it."""
    try:
        folder = Path(directory).resolve() if directory is not None else studio_data_dir()
        if folder.is_relative_to(_repository_root()):
            raise ShortlistRefused("store_unavailable")
        with tam_finder_evidence.read_snapshot(folder) as db:
            row = db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            if row is None or row[0] != str(SCHEMA_VERSION):
                raise ShortlistRefused("store_unavailable")
            return _read_verified(db, expected)
    except (sqlite3.Error, OSError, RuntimeError):
        raise ShortlistRefused("store_unavailable") from None
