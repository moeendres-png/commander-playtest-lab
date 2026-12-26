"""Chulane whole-deck diagnostics (Refs #2310): exact-scope, read-only, descriptive.

One saved revision or one explicitly stamped draft is resolved on the server in a
single read-only transaction (the ``tam_protection.read_local`` snapshot pattern:
``mode=ro``, ``query_only``, no store preparation, no migration, rollback). Slots
that do not resolve stay in the snapshot and in every denominator; coverage is
always reported first and an incomplete snapshot turns every dependent total into
``None`` (unknown), never 0.

``project`` is pure over the resolved snapshot. It reports integrity facts, exact
land-only hypergeometric mana figures (number contract, class EXAKT), engine
dependencies from a digest-bound mechanism registry (tri-state per card:
positive / assessed_negative / unknown), a protection matrix by effect, object
and timing, separate recovery scenarios, table sizes 6/7/8 as opponent counts
5/6/7 only, and manual finite-finisher examples with prerequisites. Role and
text-fit matches are hints in their own section and never count as positive.
There is no score, rating, usage figure, price, simulation result or automatic
swap anywhere in the payload. Nothing here decides rules; the Rules Core stays
the binding check for play.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from . import castability, deck_facts, land_advisor, number_contract
from .chulane_textfit import evaluate_chulane_textfit
from .decklist_import import COMMANDER_NAME
from .decks import RevisionCard, deck_hash, validate_rows
from .store import DATABASE_NAME, SCHEMA_VERSION, studio_data_dir

SCHEMA = "studio-chulane-diagnostics-1"
REGISTRY_VERSION = "chulane-mechanisms-2"

RefusalCode = Literal["unknown_scope", "stale_scope", "store_unavailable", "commander_mismatch"]


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _sequence(value: object) -> Sequence[object]:
    return value if isinstance(value, Sequence) and not isinstance(value, str) else []


class DiagnosticsRefused(Exception):
    """The requested scope cannot be answered; ``code`` is the stable reason."""

    def __init__(self, code: RefusalCode) -> None:
        super().__init__(code)
        self.code: RefusalCode = code


@dataclass(frozen=True, slots=True)
class ScopeRequest:
    """One exact list: a saved revision, or a draft identified by its stamp."""

    kind: Literal["revision", "draft"]
    deck_id: str
    branch: str
    revision_id: str | None = None
    draft_stamp: str | None = None
    expected_hash: str | None = None

    def echo(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "deck_id": self.deck_id,
            "branch": self.branch,
            "revision_id": self.revision_id,
            "draft_stamp": self.draft_stamp,
            "expected_hash": self.expected_hash,
        }


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _digest(payload: object) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _text_digest(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.replace("\u2212", "-").replace("\u2019", "'")).strip()
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


# --- read-only snapshot -----------------------------------------------------------

_SLOT_COLUMNS = (
    "oracle_name, engine_name, oracle_id, color_identity, is_basic_land, "
    "commander_legal, type_line, oracle_text, mana_cost, mana_value, "
    "produced_mana, layout, fact_source, game_changer"
)


def _validate_request(request: ScopeRequest) -> None:
    if request.kind not in ("revision", "draft"):
        raise ValueError("kind must be revision or draft")
    if not request.deck_id.strip() or not request.branch.strip():
        raise ValueError("deck_id and branch are required")
    if request.kind == "revision" and not (request.revision_id or "").strip():
        raise ValueError("revision scope requires revision_id")
    if request.kind == "draft" and not (request.draft_stamp or "").strip():
        raise ValueError("draft scope requires draft_stamp")


def _merged(entries: Sequence[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """Merge duplicate (zone, card_id) slots; every slot stays accounted for."""
    merged: dict[tuple[str, str], int] = {}
    for zone, card_id, quantity in entries:
        if zone not in ("main", "commander") or not card_id or quantity <= 0:
            raise DiagnosticsRefused("store_unavailable")
        merged[(zone, card_id)] = merged.get((zone, card_id), 0) + quantity
    return [(zone, card_id, qty) for (zone, card_id), qty in sorted(merged.items())]


def _scope_entries(db: sqlite3.Connection, request: ScopeRequest) -> list[tuple[str, str, int]]:
    deck = db.execute("SELECT 1 FROM deck WHERE deck_id = ?", (request.deck_id,)).fetchone()
    if deck is None:
        raise DiagnosticsRefused("unknown_scope")
    head_row = db.execute(
        "SELECT revision_id FROM deck_branch WHERE deck_id = ? AND branch = ?",
        (request.deck_id, request.branch),
    ).fetchone()
    if request.kind == "revision":
        revision = db.execute(
            "SELECT deck_id FROM deck_revision WHERE revision_id = ?",
            (request.revision_id,),
        ).fetchone()
        if revision is None or str(revision[0]) != request.deck_id:
            raise DiagnosticsRefused("unknown_scope")
        if head_row is None:
            raise DiagnosticsRefused("unknown_scope")
        if str(head_row[0]) != request.revision_id:
            raise DiagnosticsRefused("stale_scope")
        rows = db.execute(
            "SELECT zone, card_id, quantity FROM deck_revision_card WHERE revision_id = ?",
            (request.revision_id,),
        ).fetchall()
        return _merged([(str(r[0]), str(r[1]), int(r[2])) for r in rows])
    draft = db.execute(
        "SELECT cards, base_revision_id, updated_at FROM deck_draft "
        "WHERE deck_id = ? AND branch = ?",
        (request.deck_id, request.branch),
    ).fetchone()
    if draft is None:
        raise DiagnosticsRefused("unknown_scope")
    if str(draft[2]) != request.draft_stamp:
        raise DiagnosticsRefused("stale_scope")
    if request.revision_id is not None and (
        draft[1] is None or str(draft[1]) != request.revision_id
    ):
        raise DiagnosticsRefused("stale_scope")
    try:
        payload = json.loads(str(draft[0]))
    except (TypeError, ValueError):
        raise DiagnosticsRefused("store_unavailable") from None
    if not isinstance(payload, list):
        raise DiagnosticsRefused("store_unavailable")
    entries: list[tuple[str, str, int]] = []
    for item in payload:
        if not isinstance(item, Mapping):
            raise DiagnosticsRefused("store_unavailable")
        quantity = item.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool):
            raise DiagnosticsRefused("store_unavailable")
        entries.append((str(item.get("zone", "")), str(item.get("card_id", "")), quantity))
    return _merged(entries)


def _resolve_slot(
    db: sqlite3.Connection, zone: str, card_id: str, quantity: int
) -> dict[str, object]:
    """One slot with its facts, or explicitly unresolved. Never filtered away."""
    row = db.execute(
        f"SELECT {_SLOT_COLUMNS} FROM card_fact WHERE card_id = ?", (card_id,)
    ).fetchone()
    if row is None and card_id.startswith("scryfall:"):
        row = db.execute(
            "SELECT name, name, oracle_id, color_identity, "
            "CASE WHEN type_line LIKE 'Basic %Land%' THEN 1 ELSE 0 END, "
            "CASE WHEN commander_legality = 'legal' THEN 1 ELSE 0 END, "
            "type_line, oracle_text, mana_cost, mana_value, produced_mana, layout, "
            "'scryfall', game_changer FROM scryfall_card WHERE oracle_id = ?",
            (card_id.removeprefix("scryfall:"),),
        ).fetchone()
    inventory = db.execute(
        "SELECT available_lower_bound, reserved FROM inventory WHERE card_id = ?",
        (card_id,),
    ).fetchone()
    slot: dict[str, object] = {
        "card_id": card_id,
        "zone": zone,
        "quantity": quantity,
        "resolved": row is not None,
        "name": None,
        "engine_name": None,
        "oracle_id": None,
        "color_identity": None,
        "is_basic_land": None,
        "commander_legal": None,
        "type_line": None,
        "oracle_text": None,
        "mana_cost": None,
        "mana_value": None,
        "produced_mana": None,
        "layout": None,
        "fact_source": None,
        "game_changer": None,
        "available_lower_bound": None if inventory is None else inventory[0],
        "reserved": None if inventory is None else inventory[1],
        "roles": None,
    }
    if row is not None:
        keys = (
            "name",
            "engine_name",
            "oracle_id",
            "color_identity",
            "is_basic_land",
            "commander_legal",
            "type_line",
            "oracle_text",
            "mana_cost",
            "mana_value",
            "produced_mana",
            "layout",
            "fact_source",
            "game_changer",
        )
        slot.update(dict(zip(keys, row, strict=True)))
    oracle_id = slot["oracle_id"]
    if isinstance(oracle_id, str) and oracle_id:
        roles = [
            str(r[0])
            for r in db.execute(
                "SELECT role FROM card_role WHERE oracle_id = ? ORDER BY role", (oracle_id,)
            )
        ]
        # No role row means no role data (unknown), never "no roles".
        slot["roles"] = roles or None
    return slot


def resolve_snapshot(directory: str | Path | None, request: ScopeRequest) -> dict[str, object]:
    """Resolve one exact scope read-only; refuse stale, unknown or foreign scopes.

    One transaction, always rolled back; the store file is opened ``mode=ro``
    and never prepared or migrated. Unresolved slots are kept.
    """
    _validate_request(request)
    try:
        folder = Path(directory).resolve() if directory is not None else studio_data_dir()
        if folder.is_relative_to(_repository_root()):
            raise DiagnosticsRefused("store_unavailable")
        path = folder / DATABASE_NAME
        db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=1)
        try:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            try:
                version = db.execute(
                    "SELECT value FROM meta WHERE key = 'schema_version'"
                ).fetchone()
                if version is None or str(version[0]) != str(SCHEMA_VERSION):
                    raise DiagnosticsRefused("store_unavailable")
                entries = _scope_entries(db, request)
                slots = [_resolve_slot(db, zone, card_id, qty) for zone, card_id, qty in entries]
                alternatives = _ramp_options(db, slots)
            finally:
                db.rollback()
        finally:
            db.close()
    except DiagnosticsRefused:
        raise
    except (sqlite3.Error, OSError, RuntimeError, ValueError):
        raise DiagnosticsRefused("store_unavailable") from None
    digest = deck_hash(RevisionCard(card_id, quantity, zone) for zone, card_id, quantity in entries)
    if request.expected_hash is not None and request.expected_hash != digest:
        raise DiagnosticsRefused("stale_scope")
    commanders = [slot for slot in slots if slot["zone"] == "commander"]
    commander_copies = sum(int(str(slot["quantity"])) for slot in commanders)
    if (
        commander_copies != 1
        or len(commanders) != 1
        or not commanders[0]["resolved"]
        or commanders[0]["name"] != COMMANDER_NAME
    ):
        raise DiagnosticsRefused("commander_mismatch")
    total = sum(int(str(slot["quantity"])) for slot in slots)
    resolved = sum(int(str(slot["quantity"])) for slot in slots if slot["resolved"])
    fact_payload = [{key: slot[key] for key in sorted(slot) if key != "roles"} for slot in slots]
    roles_payload = [
        {"card_id": slot["card_id"], "zone": slot["zone"], "roles": slot["roles"]} for slot in slots
    ]
    return {
        "schema": SCHEMA,
        "scope": request.echo(),
        "deck_hash": digest,
        "coverage": {
            "total_copies": total,
            "resolved_copies": resolved,
            "unresolved_copies": total - resolved,
            "complete": resolved == total and total > 0,
            "commander": COMMANDER_NAME,
            "unresolved_slots": [
                {
                    "card_id": slot["card_id"],
                    "zone": slot["zone"],
                    "quantity": slot["quantity"],
                }
                for slot in slots
                if not slot["resolved"]
            ],
        },
        "fact_fingerprint": _digest(fact_payload),
        "roles_fingerprint": _digest(roles_payload),
        "slots": slots,
        "ramp_options": alternatives,
    }


# --- mechanism registry (digest-bound, tri-state) ----------------------------------
# Each mechanism is a named Oracle-text pattern with explicit non-equivalences.
# A card is positive only on a pattern match against its stored Oracle text;
# known text without a match is assessed_negative for that mechanism; missing
# text or an unresolved slot is unknown. Role/text-fit hints never promote.


@dataclass(frozen=True, slots=True)
class Mechanism:
    id: str
    label_en: str
    label_de: str
    pattern: re.Pattern[str]
    timing_en: str
    timing_de: str
    not_en: str
    not_de: str

    @property
    def digest(self) -> str:
        return _digest([REGISTRY_VERSION, self.id, self.pattern.pattern])[:16]


def _mech(
    id: str,
    en: str,
    de: str,
    pattern: str,
    timing_en: str,
    timing_de: str,
    not_en: str,
    not_de: str,
) -> Mechanism:
    return Mechanism(
        id,
        en,
        de,
        re.compile(pattern, re.IGNORECASE),
        timing_en,
        timing_de,
        not_en,
        not_de,
    )


# Bounded textual witnesses, not a rules parser. A draw must be the controller's
# payoff, not the trigger condition or an opponent's choice. Keep caps on the
# same Oracle ability line. Limit activations to reusable symbol and life costs;
# e.g. sacrificing the source is not an engine.
_ABILITY_START = r"(?:^|(?<=\n))(?:[\w ]+ — )?"
_DRAW_EFFECT = (
    r"[ \t]*(?:if [^,.\n]+, )?(?:you may pay (?:\{[^}\n]+\})+\. If you do, )?"
    r"(?:put (?:a|one) [\w+/-]+ counter on [^,.:\n]+, then )?"
    r"(?:you gain \d+ life and )?(?:you (?:may )?)?draw (?:a|one|two|three|four|five|six|seven|X) (?:additional )?cards?\b"
)
_DRAW_ENGINE = (
    r"(?:(?:whenever |at the beginning of )[^,.\n]+,|(?:\{[^}\n]+\}(?:, )?)+"
    r"(?:pay (?:\d+ life|life equal to [^,.:\n]+))?:)" + _DRAW_EFFECT
)
_DRAW_LIMIT = (
    r"(?:[^,.\n]*\bfirst time each turn\b|[^\n\"“”]*\b"
    r"(?:this ability triggers|activate(?: only as a sorcery and)?|you can draw this way)"
    r" (?:only once each turn|only once during each of your turns|only once per turn)\b)"
)


MECHANISMS: tuple[Mechanism, ...] = (
    _mech(
        "creature_cast_trigger",
        "Creature-cast trigger",
        "Kreaturen-Wirk-Trigger",
        r"whenever you cast (?:a|another|one or more) creature spells?\b",
        "On casting a creature spell, before it resolves",
        "Beim Wirken eines Kreaturenzaubers, vor dessen Verrechnung",
        "Entering the battlefield is not casting: ETB, token creation and blink "
        "do not trigger a cast trigger.",
        "Ins Spiel kommen ist kein Wirken: ETB, Token-Erzeugung und Blink lösen "
        "keinen Wirk-Trigger aus.",
    ),
    _mech(
        "creature_etb_draw",
        "Creature-ETB draw",
        "Kreaturen-ETB-Ziehen",
        _ABILITY_START
        + r"whenever (?:another |a |one or more (?:other )?)?(?:nontoken )?creatures?\b[^,.\n]*"
        + r"\benters?\b[^,.\n]*,"
        + _DRAW_EFFECT,
        "Recognized draw triggers when creatures enter; coverage is not exhaustive.",
        "Erkannte Zieh-Trigger beim Eintritt von Kreaturen; nicht vollständig.",
        "An ETB draw is not a cast trigger; a countered creature spell draws nothing here.",
        "ETB-Ziehen ist kein Wirk-Trigger; ein neutralisierter Kreaturenzauber zieht hier nichts.",
    ),
    _mech(
        "token_production",
        "Token production",
        "Token-Erzeugung",
        r"\bcreate\b[^.\n]*\btokens?\b",
        "As the creating effect resolves",
        "Bei Verrechnung des erzeugenden Effekts",
        "Tokens entering are not creature spells cast.",
        "Ins Spiel kommende Token sind keine gewirkten Kreaturenzauber.",
    ),
    _mech(
        "blink",
        "Blink (exile and return)",
        "Blink (ins Exil und zurück)",
        r"\bexile\b[^.\n]*\breturn\b[^.\n]*\bto the battlefield\b",
        "Exile, then return as stated (immediately or at the next end step)",
        "Ins Exil, dann zurück wie angegeben (sofort oder im nächsten Endsegment)",
        "A blinked creature enters again but is not cast again.",
        "Eine geblinkte Kreatur kommt erneut ins Spiel, wird aber nicht erneut gewirkt.",
    ),
    _mech(
        "landfall_trigger",
        "Landfall trigger",
        "Landfall-Trigger",
        r"\blandfall\b|whenever (?:a|one or more) lands?(?: you control)? enters?\b",
        "When a land enters the battlefield under your control",
        "Wenn ein Land unter deiner Kontrolle ins Spiel kommt",
        "A landfall trigger is not an extra land drop; it needs a land entering.",
        "Ein Landfall-Trigger ist kein zusätzliches Land pro Zug; er braucht ein "
        "ins Spiel kommendes Land.",
    ),
    _mech(
        "extra_land_drop",
        "Extra land drop",
        "Zusätzliches Land pro Zug",
        r"play (?:an|one or more|two|three|\d+) additional lands?\b"
        r"|put a land card from your hand onto the battlefield\b",
        "During your main phase with priority, as a land play or effect",
        "In deiner Hauptphase mit Priorität, als Landspiel oder Effekt",
        "An extra drop is not a landfall trigger by itself; the land entering is.",
        "Ein zusätzliches Land ist allein kein Landfall-Trigger; das ins Spiel "
        "kommende Land ist es.",
    ),
    _mech(
        "ramp_to_battlefield",
        "Land ramp to battlefield",
        "Land-Ramp aufs Spielfeld",
        r"search your library for (?:a|up to \w+) (?:basic )?lands?[^.\n]*"
        r"put (?:it|them|that card) onto the battlefield\b",
        "As the search effect resolves; tapped state as printed",
        "Bei Verrechnung des Sucheffekts; getappt wie aufgedruckt",
        "Ramp to hand is not ramp to the battlefield; it still needs a land drop.",
        "Ramp auf die Hand ist kein Ramp aufs Spielfeld; er braucht noch ein Landspiel.",
    ),
    _mech(
        "ramp_to_hand",
        "Land ramp to hand",
        "Land-Ramp auf die Hand",
        r"search your library for (?:a|up to \w+) (?:basic )?lands?[^.\n]*"
        r"put (?:it|them|that card) into your hand\b",
        "As the search effect resolves; the land is in hand afterwards",
        "Bei Verrechnung des Sucheffekts; das Land ist danach auf der Hand",
        "A land in hand is not mana on the battlefield until played.",
        "Ein Land auf der Hand ist kein Mana auf dem Spielfeld, bis es gespielt wird.",
    ),
    _mech(
        "draw_once_per_turn",
        "Draw capped once per turn",
        "Ziehen, einmal pro Zug gedeckelt",
        _ABILITY_START + "(?=" + _DRAW_LIMIT + ")" + _DRAW_ENGINE,
        "Explicit per-turn limits on recognized draw abilities only.",
        "Nur ausdrückliche Zug-Limits bei erkannten Ziehfähigkeiten.",
        "A capped draw does not scale with more triggers in the same turn.",
        "Gedeckeltes Ziehen skaliert nicht mit weiteren Triggern im selben Zug.",
    ),
    _mech(
        "draw_repeatable",
        "Repeatable draw",
        "Wiederholbares Ziehen",
        _ABILITY_START + "(?!" + _DRAW_LIMIT + ")" + _DRAW_ENGINE,
        "Recognized recurring draw wording only; this does not cover all abilities.",
        "Nur erkannte wiederkehrende Ziehtexte; nicht alle Fähigkeiten sind abgedeckt.",
        "Counted separately from once-per-turn draw; a card can appear in both rows "
        "only when its text states both.",
        "Getrennt vom Einmal-pro-Zug-Ziehen gezählt; eine Karte steht nur in beiden "
        "Zeilen, wenn ihr Text beides sagt.",
    ),
    _mech(
        "bounce_own",
        "Bounce own permanent",
        "Eigenes Permanent auf die Hand",
        r"return (?:target |another |up to one )?(?:creature|permanent)s? you control"
        r"[^.\n]*to (?:its|their) owner'?s? hands?\b",
        "As printed; recasting costs full mana and triggers cast triggers again",
        "Wie aufgedruckt; erneutes Wirken kostet volles Mana und löst Wirk-Trigger erneut aus",
        "Bounce is not blink: the card leaves, and returning needs a new cast.",
        "Bounce ist kein Blink: Die Karte geht, und die Rückkehr braucht neues Wirken.",
    ),
    _mech(
        "recursion",
        "Recursion from graveyard",
        "Rekursion aus dem Friedhof",
        r"return[^.\n]*\bfrom your graveyard\b[^.\n]*\bto (?:your hand|the battlefield)\b",
        "As printed; the graveyard must still hold the card",
        "Wie aufgedruckt; der Friedhof muss die Karte noch enthalten",
        "Recursion does nothing against graveyard exile.",
        "Rekursion hilft nicht gegen Friedhof-Exil.",
    ),
    _mech(
        "untap",
        "Untap effect",
        "Enttap-Effekt",
        r"\buntap (?:target|all|another|up to)\b",
        "As printed; untapped permanents can be used again the same turn",
        "Wie aufgedruckt; enttappte Permanents sind im selben Zug erneut nutzbar",
        "Untap is not ramp: no new land enters and no landfall triggers.",
        "Enttappen ist kein Ramp: Kein neues Land kommt ins Spiel, kein Landfall.",
    ),
)

REGISTRY_DIGEST = _digest(
    [[mech.id, mech.pattern.pattern] for mech in MECHANISMS] + [REGISTRY_VERSION]
)

# Role tags that merely hint at a mechanism. Hints are listed separately and
# never make a card positive (missing role data is unknown, not negative).
_ROLE_HINTS: dict[str, str] = {
    "landfall": "landfall_trigger",
    "land_ramp": "ramp_to_battlefield",
    "card_draw": "draw_repeatable",
    "bounce": "bounce_own",
    "flicker": "blink",
    "recursion": "recursion",
    "token_production": "token_production",
    "untapper": "untap",
}


def _slot_text(slot: Mapping[str, object]) -> str | None:
    text = slot.get("oracle_text")
    return text if isinstance(text, str) and text.strip() else None


def _assess_row(
    mechanism: Mechanism, slots: Sequence[Mapping[str, object]], complete: bool
) -> dict[str, object]:
    total = sum(int(str(slot["quantity"])) for slot in slots)
    positive = assessed = 0
    cards: list[dict[str, object]] = []
    for slot in slots:
        quantity = int(str(slot["quantity"]))
        text = _slot_text(slot) if slot.get("resolved") else None
        match = mechanism.pattern.search(text) if text else None
        if match:
            status = "positive"
            positive += quantity
            assessed += quantity
            cards.append(
                {
                    "card_id": slot["card_id"],
                    "name": slot.get("name"),
                    "quantity": quantity,
                    "status": status,
                    "matched_phrase": match.group(0).strip(),
                    "text_digest": _text_digest(text or ""),
                    "mechanism_digest": mechanism.digest,
                }
            )
        elif text:
            assessed += quantity
    return {
        "id": mechanism.id,
        "label_en": mechanism.label_en,
        "label_de": mechanism.label_de,
        "timing_en": mechanism.timing_en,
        "timing_de": mechanism.timing_de,
        "not_en": mechanism.not_en,
        "not_de": mechanism.not_de,
        "mechanism_digest": mechanism.digest,
        # Dependent total: unknown (null) while coverage is incomplete, never 0.
        "positive_copies": positive if complete else None,
        "assessed_copies": assessed,
        "unassessed_copies": total - assessed,
        "total_copies": total,
        "complete": complete and assessed == total,
        "cards": cards,
    }


def _ramp_options(
    db: sqlite3.Connection, slots: Sequence[Mapping[str, object]]
) -> dict[str, object] | None:
    """Snapshot-bound manual evidence, narrowly scoped to land-search creatures."""
    if any(
        not s.get("resolved")
        or not s.get("oracle_id")
        or not s.get("name")
        or s.get("color_identity") is None
        for s in slots
    ):
        return None
    rows = [_row_dict(s) for s in slots]
    if validate_rows(rows, owned_only=True):  # type: ignore[arg-type]
        return None
    ids = {s["oracle_id"] for s in slots}
    names = {str(s["name"]).casefold() for s in slots}
    if len(ids) != len(slots) or len(names) != len(slots):
        return None
    mech = next(m for m in MECHANISMS if m.id == "ramp_to_battlefield")

    # Stronger than a registry hit: admit only a complete direct ability line.
    # No reminder text, granted abilities, transfers or unmodelled instructions.
    direct = re.compile(
        r"(?:(?:\{[0-9GWU]+\}, )?Sacrifice this creature: "
        r"|When this creature enters, you may (?:sacrifice a land\. If you do, )?)"
        r"search your library for (?:a basic land card, put (?:it|that card)"
        r"|up to two basic land cards, put them) onto the battlefield tapped, then shuffle\.",
        re.IGNORECASE,
    )

    def witness(slot: Mapping[str, object]) -> bool:
        text = _slot_text(slot) or ""
        return (
            slot.get("zone") == "main"
            and slot.get("layout") == "normal"
            and slot.get("fact_source") == "scryfall"
            and "Creature" in str(slot.get("type_line")).split(" — ")[0].split()
            and mech.pattern.search(text) is not None
            and any(direct.fullmatch(line) for line in text.splitlines())
        )

    def evidence(slot: Mapping[str, object]) -> dict[str, object]:
        return {
            key: slot.get(key)
            for key in (
                "card_id",
                "oracle_id",
                "name",
                "mana_cost",
                "oracle_text",
                "available_lower_bound",
            )
        }

    sources = [evidence(s) for s in slots if witness(s)]
    if not sources:
        return None
    options = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for card_id, oid, name, colours, text in db.execute(
        "SELECT c.card_id,c.oracle_id,c.oracle_name,c.color_identity,c.oracle_text "
        "FROM card_fact c JOIN inventory i USING(card_id) LEFT JOIN card_mark m USING(card_id) "
        "WHERE c.commander_legal=1 AND i.available_lower_bound>0 AND i.reserved>=0 AND i.owned_lower_bound>=i.available_lower_bound+i.reserved "
        "AND COALESCE(m.excluded,0)=0 AND c.layout='normal' AND c.type_line LIKE '%Creature%' "
        "ORDER BY c.oracle_name COLLATE NOCASE,c.card_id"
    ):
        if (
            not oid
            or oid in ids
            or not name
            or name.casefold() in names
            or colours is None
            or not set(colours) <= set("GWU")
            or not mech.pattern.search(text or "")
        ):
            continue
        slot = _resolve_slot(db, "main", card_id, 1)
        if witness(slot) and oid not in seen_ids and name.casefold() not in seen_names:
            options.append(evidence(slot))
            seen_ids.add(oid)
            seen_names.add(name.casefold())
    return {"sources": sources, "options": options, "mechanism_digest": mech.digest}


def _hints(slots: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Role and text-fit hints, kept apart from assessed positives."""
    out: list[dict[str, object]] = []
    for slot in slots:
        if not slot.get("resolved"):
            continue
        roles = slot.get("roles")
        if isinstance(roles, list):
            for role in roles:
                mechanism = _ROLE_HINTS.get(str(role))
                if mechanism:
                    out.append(
                        {
                            "card_id": slot["card_id"],
                            "name": slot.get("name"),
                            "quantity": slot["quantity"],
                            "source": "role",
                            "hint": str(role),
                            "mechanism": mechanism,
                        }
                    )
        text = _slot_text(slot)
        if text:
            fit = evaluate_chulane_textfit(
                type_line=str(slot.get("type_line") or ""),
                oracle_text=text,
                mana_value=slot.get("mana_value")  # type: ignore[arg-type]
                if isinstance(slot.get("mana_value"), int | float)
                else None,
                produced_mana=str(slot.get("produced_mana") or ""),
            )
            for match in fit["matches"]:
                out.append(
                    {
                        "card_id": slot["card_id"],
                        "name": slot.get("name"),
                        "quantity": slot["quantity"],
                        "source": "textfit",
                        "hint": match["rule_id"],
                        "mechanism": None,
                        "matched_phrase": match["matched_phrase"],
                    }
                )
    return out


# --- protection matrix: effect x object x timing -----------------------------------


@dataclass(frozen=True, slots=True)
class Protection:
    effect: str
    object_en: str
    object_de: str
    timing: str  # as_printed | activated | triggered | instant
    pattern: re.Pattern[str]
    covers_en: str
    covers_de: str
    not_en: str
    not_de: str


def _prot(
    effect: str,
    obj_en: str,
    obj_de: str,
    timing: str,
    pattern: str,
    covers_en: str,
    covers_de: str,
    not_en: str,
    not_de: str,
) -> Protection:
    return Protection(
        effect,
        obj_en,
        obj_de,
        timing,
        re.compile(pattern, re.IGNORECASE),
        covers_en,
        covers_de,
        not_en,
        not_de,
    )


def _grant_pattern(keyword: str) -> str:
    """Regex matching granted ``keyword`` forms without self-only keywords or ``loses``."""
    target = (
        r"target (?:(?:artifact|enchantment|planeswalker|nonland|land) )?"
        r"(?:or )?(?:creatures?|permanents?)"
    )
    tail = rf"(?:also )?(?:have|has|gains?)\s+(?:(?:(?!\bloses?\b)[^\n.;]){{0,60}}?(?:,\s*|\band\s+))?{keyword}\b"
    group = r"(?:other |commander )?(?:(?:creature )?tokens|creatures?|permanents?) you control"
    # "with flying", "with a +1/+1 counter on it"; "this ..." or "it ..." starts the next clause
    qualifier = r"(?: with (?:(?!\bthis\b|(?<!\bon )\bit\b)[^\n.;,:]){1,40}?)?"
    # "as long as a creature you control has ..." is a condition, not a grant
    stated = "".join(
        rf"(?<!\bas long as {word})" for word in ("", "a ", "an ", "another ", "a commander ")
    )
    return (
        rf"\b{stated}{group}{qualifier} (?:get [^\n.;]{{0,30}}?\band )?{tail}"
        rf"|\b{target}(?: you control)? (?:each )?(?:gets? [^\n.;]{{0,30}}?\band )?{tail}"
        rf"|\b{stated}(?:equipped|enchanted) (?:creature|permanent) (?:gets [^\n.;]{{0,30}}?\band )?{tail}"
        rf"|\b{target}[^\n.]*\.\s*it {tail}"
        # "gains" only: "if that creature has ..." is a condition, not a grant
        rf"|\bthat creature (?:gets [^\n.;]{{0,30}}?\band )?(?=(?:also )?gains){tail}"
    )


PROTECTION: tuple[Protection, ...] = (
    _prot(
        "hexproof",
        "creatures/permanents you control",
        "Kreaturen/Permanents unter deiner Kontrolle",
        "as_printed",
        _grant_pattern("hexproof"),
        "Targeted removal and targeted bounce/exile by opponents",
        "Gezieltes Removal und gezielter Bounce/Exil durch Gegner",
        "Hexproof does not stop a non-targeted board wipe, sacrifice effects or "
        "non-targeted exile.",
        "Hexproof stoppt keinen ungezielten Board Wipe, keine Opfer-Effekte und "
        "keinen ungezielten Exil.",
    ),
    _prot(
        "indestructible",
        "creatures/permanents you control",
        "Kreaturen/Permanents unter deiner Kontrolle",
        "as_printed",
        _grant_pattern("indestructible"),
        "Destroy effects and lethal damage, including destroy-based wipes",
        "Zerstörungs-Effekte und tödlichen Schaden, auch zerstörungsbasierte Wipes",
        "Indestructible does not stop exile, sacrifice, bounce or -X/-X.",
        "Unzerstörbar stoppt keinen Exil, kein Opfern, keinen Bounce und kein -X/-X.",
    ),
    _prot(
        "phase_out",
        "creatures/permanents you control",
        "Kreaturen/Permanents unter deiner Kontrolle",
        "instant",
        r"\bphase (?:out|in)\b|\bphases out\b",
        "Most removal and wipes while phased out; auras/equipment phase with it",
        "Das meiste Removal und Wipes im ausgeblendeten Zustand; Auren/Ausrüstung blenden mit aus",
        "Phasing is not exile and not a blink: no enters trigger on return.",
        "Ausblenden ist kein Exil und kein Blink: kein Ins-Spiel-Trigger bei Rückkehr.",
    ),
    _prot(
        "counterspell",
        "spells on the stack",
        "Zauber auf dem Stapel",
        "instant",
        r"\bcounter target (?:spell|creature spell|noncreature spell)\b",
        "One spell on the stack, including a wipe or removal spell",
        "Einen Zauber auf dem Stapel, auch einen Wipe- oder Removal-Zauber",
        "A counterspell does nothing against an ability or a resolved permanent.",
        "Ein Neutralisierer hilft nicht gegen eine Fähigkeit oder ein verrechnetes Permanent.",
    ),
    _prot(
        "damage_prevention",
        "creatures/players",
        "Kreaturen/Spieler",
        "instant",
        r"\bprevent (?:all |the next )?(?:combat )?damage\b",
        "Damage as printed, for the stated objects and duration",
        "Schaden wie aufgedruckt, für die genannten Objekte und Dauer",
        "Prevention does not stop destroy, exile or sacrifice without damage.",
        "Verhinderung stoppt kein Zerstören, Exil oder Opfern ohne Schaden.",
    ),
)


def _protection(slots: Sequence[Mapping[str, object]], complete: bool) -> list[dict[str, object]]:
    total = sum(int(str(slot["quantity"])) for slot in slots)
    cells: list[dict[str, object]] = []
    for entry in PROTECTION:
        positive = assessed = 0
        cards: list[dict[str, object]] = []
        for slot in slots:
            quantity = int(str(slot["quantity"]))
            text = _slot_text(slot) if slot.get("resolved") else None
            match = entry.pattern.search(text) if text else None
            if match:
                positive += quantity
                assessed += quantity
                cards.append(
                    {
                        "card_id": slot["card_id"],
                        "name": slot.get("name"),
                        "quantity": quantity,
                        "status": "positive",
                        "matched_phrase": match.group(0).strip(),
                        "text_digest": _text_digest(text or ""),
                    }
                )
            elif text:
                assessed += quantity
        cells.append(
            {
                "effect": entry.effect,
                "object_en": entry.object_en,
                "object_de": entry.object_de,
                "timing": entry.timing,
                "covers_en": entry.covers_en,
                "covers_de": entry.covers_de,
                "not_en": entry.not_en,
                "not_de": entry.not_de,
                "positive_copies": positive if complete else None,
                "assessed_copies": assessed,
                "unassessed_copies": total - assessed,
                "total_copies": total,
                "complete": complete and assessed == total,
                "cards": cards,
            }
        )
    return cells


# --- mana ---------------------------------------------------------------------------

_TAX_FACTS: tuple[dict[str, object], ...] = (
    {"previous_casts_from_command_zone": 0, "cost": "{2}{G}{W}{U}", "mana_value": 5},
    {"previous_casts_from_command_zone": 1, "cost": "{4}{G}{W}{U}", "mana_value": 7},
    {"previous_casts_from_command_zone": 2, "cost": "{6}{G}{W}{U}", "mana_value": 9},
)

_REQUIREMENTS: tuple[tuple[str, dict[str, int]], ...] = (
    ("G", {"G": 1}),
    ("U", {"U": 1}),
    ("W", {"W": 1}),
    ("GWU", {"G": 1, "W": 1, "U": 1}),
)


def _row_dict(slot: Mapping[str, object]) -> dict[str, object]:
    """A resolved slot in the row shape the existing fact modules read."""
    return {
        "card_id": slot["card_id"],
        "zone": slot["zone"],
        "quantity": slot["quantity"],
        "oracle_name": slot.get("name"),
        "engine_name": slot.get("engine_name"),
        "color_identity": slot.get("color_identity"),
        "is_basic_land": slot.get("is_basic_land"),
        "commander_legal": slot.get("commander_legal"),
        "type_line": slot.get("type_line"),
        "oracle_text": slot.get("oracle_text"),
        "mana_cost": slot.get("mana_cost"),
        "mana_value": slot.get("mana_value"),
        "produced_mana": slot.get("produced_mana"),
        "layout": slot.get("layout"),
        "fact_source": slot.get("fact_source"),
        "game_changer": slot.get("game_changer"),
        "available_lower_bound": slot.get("available_lower_bound"),
        "reserved": slot.get("reserved"),
    }


def _exact(
    numbers: list[dict[str, object]],
    id: str,
    label: str,
    value: float | None,
    *,
    n: int | None,
    total: int | None,
    bezug: str,
    quelle: str,
    hinweise: list[str],
) -> None:
    numbers.append(
        number_contract.zahl(
            id,
            label,
            value,
            klasse=number_contract.EXAKT,
            einheit="Anteil",
            quelle=quelle,
            n=n,
            N=total,
            bezug=bezug,
            hinweise=hinweise,
        )
    )


@dataclass(frozen=True, slots=True)
class _ManaKnowledge:
    """Availability of independent whole-list mana facts (not card strength)."""

    lands: bool
    colours: bool
    pips: bool
    blocker: str | None


def _mana_knowledge(
    resolved: Sequence[Mapping[str, object]],
    complete: bool,
    profile: Mapping[str, object],
) -> _ManaKnowledge:
    unknown_type = any(
        slot["zone"] == "main" and not str(slot.get("type_line") or "").strip() for slot in resolved
    )
    # Land advisor counts known direct sources and selected unknown/search reasons.
    # An unclassified land (including NULL Oracle text) breaks complete knowledge.
    unknown_colour = bool(profile["modal_land_backs"]) or any(
        castability.classify_land(_row_dict(slot))["class"]
        in (castability.LAND_UNKNOWN, castability.LAND_SEARCH)
        for slot in resolved
        if slot["zone"] == "main" and "Land" in str(slot.get("type_line") or "").split(" // ", 1)[0]
    )
    unknown_cost = any(
        slot["zone"] == "main"
        and "Land" not in str(slot.get("type_line") or "").split(" // ", 1)[0]
        and not isinstance(slot.get("mana_cost"), str)
        for slot in resolved
    )
    lands = complete and not unknown_type
    blocker = None
    if not complete:
        blocker = "coverage_incomplete"
    elif unknown_type:
        blocker = "unknown_type"
    elif unknown_colour:
        blocker = "colour_unknown_or_search"
    elif unknown_cost:
        blocker = "cost_unknown"
    return _ManaKnowledge(lands, lands and not unknown_colour, lands and not unknown_cost, blocker)


def _mana(
    resolved: Sequence[Mapping[str, object]], complete: bool, deck_digest: str
) -> tuple[dict[str, object], list[dict[str, object]]]:
    rows = [_row_dict(slot) for slot in resolved]
    profile = land_advisor.deck_profile(rows)
    basis = castability.LandBasis(rows)
    library = basis.lands + basis.nonland
    # A resolved card without a type line is unknown_type (PR1 semantics):
    # neither land nor nonland, so land counts and exact figures are unknown.
    unknown_type = sum(
        int(str(slot["quantity"]))
        for slot in resolved
        if slot["zone"] == "main" and not str(slot.get("type_line") or "").strip()
    )
    knowledge = _mana_knowledge(resolved, complete, profile)
    exact_known = knowledge.lands
    numbers: list[dict[str, object]] = []
    note = (
        []
        if exact_known
        else ["Coverage incomplete or unknown type: dependent totals are unknown (null), never 0."]
    )
    land_drops: list[dict[str, object]] = []
    for turn in range(1, 6):
        draws = 7 + turn
        exact = (
            castability.at_least_lands(library, basis.lands, draws, turn) if exact_known else None
        )
        value = None if exact is None else round(float(exact), 4)
        land_drops.append(
            {"turn": turn, "draws": draws, "minimum_lands": turn, "p_at_least": value}
        )
        _exact(
            numbers,
            f"chulane_land_drops_t{turn}",
            f"At least {turn} lands among {draws} cards seen by turn {turn}",
            value,
            n=None,
            total=None,
            bezug="Ziehungen (7 + Zug Karten, Multiplayer: jeder zieht in Zug 1)",
            quelle="castability.at_least_lands, exact hypergeometry over the resolved list",
            hinweise=[*note, f"deck_hash {deck_digest}"],
        )
    requirements: list[dict[str, object]] = []
    for label, need in _REQUIREMENTS:
        cells: list[dict[str, object]] = []
        for turn in range(1, 6):
            if knowledge.colours:
                result = castability.colour_probability(
                    basis.land_groups, basis.nonland, need, turn
                )
                p_colours: object = result["p_colours_given_lands"]
                on_curve = result["p_on_curve"]
                sources = result["sources"]
            else:
                p_colours = on_curve = None
                sources = {colour: None for colour in sorted(need)}
            cells.append(
                {
                    "turn": turn,
                    "draws": 7 + turn,
                    "sources": sources,
                    "p_colours_given_lands": p_colours,
                    "p_on_curve": on_curve,
                }
            )
            _exact(
                numbers,
                f"chulane_colours_{label.lower()}_t{turn}",
                f"Colours {label} given at least {turn} lands by turn {turn}",
                p_colours if isinstance(p_colours, float) else None,
                n=None,
                total=None,
                bezug="Ziehungen mit mindestens Zug-vielen Ländern (7 + Zug Karten)",
                quelle="castability.colour_probability, exact hypergeometry, lands only",
                hinweise=[
                    *note,
                    *(
                        [
                            "Colour sources unknown, search-dependent, or modal; this is not a measured zero."
                        ]
                        if exact_known and not knowledge.colours
                        else []
                    ),
                    f"deck_hash {deck_digest}",
                ],
            )
        requirements.append({"requirement": label, "need": need, "turns": cells})
    curve_known: dict[str, int] = {str(bucket): 0 for bucket in range(8)}
    curve_unknown = lands_main = 0
    for slot in resolved:
        if slot["zone"] != "main":
            continue
        quantity = int(str(slot["quantity"]))
        type_line = str(slot.get("type_line") or "")
        if not type_line.strip():
            continue  # unknown_type: neither land nor nonland curve entry
        if "Land" in type_line.split(" // ")[0]:
            lands_main += quantity
            continue
        mana_value = slot.get("mana_value")
        if isinstance(mana_value, int | float) and not isinstance(mana_value, bool):
            curve_known[str(min(7, int(mana_value)))] += quantity
        else:
            curve_unknown += quantity
    dependent = (
        {
            "lands": profile["lands"],
            "nonland": profile["nonland"],
            "library": library,
            "total_pips": profile["total_pips"] if knowledge.pips else None,
            "colours": profile["colours"] if knowledge.colours and knowledge.pips else None,
            "commander_pips": (
                profile["commander_pips"]
                if all(
                    isinstance(slot.get("mana_cost"), str)
                    for slot in resolved
                    if slot["zone"] == "commander"
                )
                else None
            ),
        }
        if exact_known
        else {
            "lands": None,
            "nonland": None,
            "library": None,
            "total_pips": None,
            "colours": None,
            "commander_pips": None,
        }
    )
    mana = {
        "complete": exact_known,
        "unknown_type": unknown_type,
        **dependent,
        "lands_unknown_colours": profile["lands_unknown_colours"],
        "lands_search": profile["lands_search"],
        "lands_search_unknown": profile["lands_search_unknown"],
        "modal_land_backs": profile["modal_land_backs"],
        "curve": {
            "known": curve_known,
            "unknown": curve_unknown,
            "unknown_type": unknown_type,
            "lands": lands_main,
            "note_en": "Known mana values of resolved nonland main-deck cards; "
            "unknown stays separate, never bucket 0.",
            "note_de": "Bekannte Manawerte aufgelöster Nichtland-Karten; unbekannt "
            "bleibt getrennt, nie Bucket 0.",
        },
        "land_drops": land_drops,
        "colour_requirements": requirements,
        "commander_tax": {
            "facts": [dict(fact) for fact in _TAX_FACTS],
            "note_en": "Cost facts only: each previous cast from the command zone "
            "adds {2} generic (2GWU, then 4GWU, then 6GWU). No castability claim "
            "for the taxed costs beyond the GWU colour row.",
            "note_de": "Nur Kostenfakten: Jedes frühere Wirken aus der Kommandozone "
            "addiert {2} generisch (2GWU, dann 4GWU, dann 6GWU). Keine "
            "Wirkbarkeits-Aussage zu den besteuerten Kosten über die GWU-Zeile hinaus.",
        },
        "method_en": "Land-only exact hypergeometry: 7 + T cards seen by turn T "
        "(multiplayer: every player draws on turn 1), no mulligan, no extra "
        "draw, no ramp. Colour figures are conditional on at least T lands.",
        "method_de": "Exakte Hypergeometrie nur über Länder: 7 + T Karten bis Zug T "
        "(Multiplayer: jeder zieht in Zug 1), kein Mulligan, kein Extraziehen, "
        "kein Ramp. Farbwerte sind bedingt auf mindestens T Länder.",
    }
    return mana, numbers


# --- integrity, recovery, table sizes, finishers -------------------------------------


def _integrity(resolved: Sequence[Mapping[str, object]], complete: bool) -> dict[str, object]:
    rows = [_row_dict(slot) for slot in resolved]
    roles = {
        str(slot["card_id"]): [str(role) for role in _sequence(slot.get("roles"))]
        if isinstance(slot.get("roles"), list)
        else []
        for slot in resolved
    }
    issues = validate_rows(rows, owned_only=True)  # type: ignore[arg-type]
    bracket = deck_facts.bracket_facts(rows, roles=roles, combos=None)
    if not complete:
        # Dependent totals of the whole list are unknown, never the resolved part.
        for group in ("game_changers", "extra_turns", "mass_land_denial", "tutors"):
            section = bracket.get(group)
            if isinstance(section, dict):
                section["count"] = None
                if group == "tutors":
                    section["land_search"] = None
    gaps = deck_facts.data_gaps(rows, roles=roles, in_source_decks=None, has_edhrec=None)
    return {
        "complete": complete,
        "resolved_copies": sum(int(str(slot["quantity"])) for slot in resolved),
        "issues": [
            {
                "code": issue.code,
                "severity": issue.severity,
                "message": issue.message,
                "card_id": issue.card_id,
            }
            for issue in issues
        ],
        "bracket_facts": bracket,
        "data_gaps": gaps,
        "note_en": "Validation and bracket facts cover resolved slots only; combo "
        "data is not consulted (combos unknown, not zero).",
        "note_de": "Prüfung und Bracket-Fakten decken nur aufgelöste Slots ab; "
        "Kombo-Daten werden nicht herangezogen (Kombos unbekannt, nicht null).",
    }


def _recovery(
    engine: Sequence[Mapping[str, object]],
    protection: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    by_id = {str(row["id"]): row for row in engine}
    by_effect = {str(cell["effect"]): cell for cell in protection}

    def present(*ids: str) -> list[dict[str, object]]:
        return [
            {"id": id, "positive_copies": by_id[id]["positive_copies"]} for id in ids if id in by_id
        ]

    return [
        {
            "scenario": "commander_removed",
            "label_en": "Commander removed",
            "label_de": "Commander entfernt",
            "mechanisms": present("bounce_own", "blink"),
            "protection": [
                {"effect": effect, "positive_copies": by_effect[effect]["positive_copies"]}
                for effect in ("hexproof", "indestructible", "phase_out", "counterspell")
                if effect in by_effect
            ],
            "prerequisites_en": "Recast from the command zone at the taxed cost "
            "(see commander tax facts); engines that need Chulane pause meanwhile.",
            "prerequisites_de": "Erneut wirken aus der Kommandozone zu besteuerten "
            "Kosten (siehe Commander-Steuer); Engines, die Chulane brauchen, pausieren.",
        },
        {
            "scenario": "board_wipe",
            "label_en": "Board wipe",
            "label_de": "Board Wipe",
            "mechanisms": present("recursion", "bounce_own", "token_production"),
            "protection": [
                {"effect": effect, "positive_copies": by_effect[effect]["positive_copies"]}
                for effect in ("indestructible", "phase_out", "counterspell")
                if effect in by_effect
            ],
            "prerequisites_en": "Hexproof alone does not answer a non-targeted wipe; "
            "recovery needs cards in hand or graveyard plus mana to rebuild.",
            "prerequisites_de": "Hexproof allein beantwortet keinen ungezielten Wipe; "
            "Erholung braucht Karten auf Hand oder im Friedhof plus Mana zum Aufbau.",
        },
        {
            "scenario": "graveyard_exiled",
            "label_en": "Graveyard exiled",
            "label_de": "Friedhof ins Exil",
            "mechanisms": present("draw_repeatable", "draw_once_per_turn"),
            "protection": [],
            "prerequisites_en": "Recursion lines are gone; recovery is new cards "
            "drawn and mana already on the battlefield.",
            "prerequisites_de": "Rekursionslinien sind weg; Erholung sind neu gezogene "
            "Karten und Mana, das schon auf dem Spielfeld liegt.",
        },
        {
            "scenario": "hand_disruption",
            "label_en": "Hand disruption",
            "label_de": "Hand-Disruption",
            "mechanisms": present("draw_repeatable", "draw_once_per_turn", "creature_etb_draw"),
            "protection": [
                {
                    "effect": "counterspell",
                    "positive_copies": by_effect["counterspell"]["positive_copies"],
                }
            ]
            if "counterspell" in by_effect
            else [],
            "prerequisites_en": "Draw engines on the battlefield matter more than "
            "cards held; a capped draw refills at most once per turn.",
            "prerequisites_de": "Zieh-Engines auf dem Spielfeld zählen mehr als "
            "gehaltene Karten; gedeckeltes Ziehen füllt höchstens einmal pro Zug.",
        },
    ]


_TABLE_SIZES: tuple[dict[str, object], ...] = tuple(
    {
        "players": players,
        "opponents": players - 1,
        "note_en": f"{players} players means {players - 1} opponents: that many "
        "turns, removal windows and attack steps between your turns. Opponent "
        "count only; no strength figure is derived from it.",
        "note_de": f"{players} Spieler heißt {players - 1} Gegner: so viele Züge, "
        "Removal-Fenster und Angriffsschritte zwischen deinen Zügen. Nur die "
        "Gegnerzahl; daraus wird keine Stärkezahl abgeleitet.",
    }
    for players in (6, 7, 8)
)

_FINITE_FINISHERS: tuple[dict[str, object], ...] = (
    {
        "example_en": "Attack with a wide board plus a pump or evasion effect",
        "example_de": "Angriff mit breitem Board plus Pump- oder Evasion-Effekt",
        "prerequisites_en": "Creatures already on the battlefield, mana for the "
        "pump, no fog or wipe in response; damage is finite and combat-based.",
        "prerequisites_de": "Kreaturen schon auf dem Spielfeld, Mana für den Pump, "
        "kein Fog oder Wipe als Antwort; Schaden ist endlich und kampfbasiert.",
        "manual_example": True,
    },
    {
        "example_en": "Repeated landfall and cast triggers over several turns",
        "example_de": "Wiederholte Landfall- und Wirk-Trigger über mehrere Züge",
        "prerequisites_en": "Chulane or an equivalent engine stays on the "
        "battlefield, lands and creature spells keep coming; value accrues "
        "finitely per turn.",
        "prerequisites_de": "Chulane oder eine gleichwertige Engine bleibt auf dem "
        "Spielfeld, Länder und Kreaturenzauber kommen weiter; Wert entsteht "
        "endlich pro Zug.",
        "manual_example": True,
    },
    {
        "example_en": "Token board grown over turns, then one attack step",
        "example_de": "Über Züge gewachsenes Token-Board, dann ein Angriffsschritt",
        "prerequisites_en": "Token production resolved earlier, tokens survive "
        "until combat, blockers across 5-7 opponents accounted for manually.",
        "prerequisites_de": "Token-Erzeugung früher verrechnet, Token überleben bis "
        "zum Kampf, Blocker bei 5-7 Gegnern manuell eingerechnet.",
        "manual_example": True,
    },
)


def project(snapshot: Mapping[str, object]) -> dict[str, object]:
    """Pure projection of one resolved snapshot. Coverage always comes first."""
    coverage = snapshot["coverage"]
    if not isinstance(coverage, Mapping):
        raise ValueError("snapshot coverage is required")
    complete = coverage.get("complete") is True
    slots = [slot for slot in _sequence(snapshot["slots"]) if isinstance(slot, Mapping)]
    resolved = [slot for slot in slots if slot.get("resolved")]
    main_slots = [slot for slot in slots if slot["zone"] == "main"]
    mana, numbers = _mana(resolved, complete, str(snapshot["deck_hash"]))
    engine = [_assess_row(mech, main_slots, complete) for mech in MECHANISMS]
    protection = _protection(main_slots, complete)
    return {
        "schema": SCHEMA,
        "coverage": dict(coverage),
        "scope": dict(_mapping(snapshot["scope"])),
        "deck_hash": snapshot["deck_hash"],
        "fact_fingerprint": snapshot["fact_fingerprint"],
        "roles_fingerprint": snapshot["roles_fingerprint"],
        "registry": {"version": REGISTRY_VERSION, "digest": REGISTRY_DIGEST},
        "integrity": _integrity(resolved, complete),
        "mana": mana,
        "numbers": numbers,
        "engine": engine,
        "ramp_options": snapshot.get("ramp_options"),
        "protection": protection,
        "recovery": _recovery(engine, protection),
        "table_sizes": [dict(entry) for entry in _TABLE_SIZES],
        "finite_finishers": [dict(entry) for entry in _FINITE_FINISHERS],
        "hints": _hints(main_slots),
        "hints_note_en": "Role and text-fit hints only. A hint never makes a card "
        "positive in the engine or protection rows, and missing role data is "
        "unknown, not a missing mechanic.",
        "hints_note_de": "Nur Rollen- und Textfit-Hinweise. Ein Hinweis macht eine "
        "Karte nie positiv in Engine- oder Schutzzeilen, und fehlende Rollendaten "
        "sind unbekannt, keine fehlende Mechanik.",
        "method_en": "Descriptive diagnostics of one exact list: no score, rating, "
        "usage figure, price, simulation result or automatic change. Unknown is "
        "null, never 0.",
        "method_de": "Beschreibende Diagnostik einer exakten Liste: kein Score, "
        "kein Rating, keine Nutzungszahl, kein Preis, kein Simulationsergebnis, "
        "keine automatische Änderung. Unbekannt ist null, nie 0.",
    }


def diagnose(
    directory: str | Path | None,
    request: ScopeRequest,
    compare_request: ScopeRequest | None = None,
) -> dict[str, object]:
    """Resolve and project one scope, optionally against a second exact scope."""
    snapshot = resolve_snapshot(directory, request)
    payload = project(snapshot)
    if compare_request is not None:
        other = resolve_snapshot(directory, compare_request)
        payload["compare"] = {
            "scope": dict(_mapping(other["scope"])),
            "deck_hash": other["deck_hash"],
            "coverage": dict(_mapping(other["coverage"])),
            **compare(snapshot, other),
        }
    return payload


def _manabase(
    snapshot: Mapping[str, object],
) -> tuple[dict[str, int | None], dict[str, dict[str, int | None]], str | None]:
    coverage = snapshot["coverage"]
    slots = [slot for slot in _sequence(snapshot["slots"]) if isinstance(slot, Mapping)]
    resolved = [slot for slot in slots if slot.get("resolved")]
    profile = land_advisor.deck_profile([_row_dict(slot) for slot in resolved])
    knowledge = _mana_knowledge(
        resolved, isinstance(coverage, Mapping) and coverage.get("complete") is True, profile
    )
    colours = {
        str(entry["colour"]): entry
        for entry in _sequence(profile["colours"])
        if isinstance(entry, Mapping)
    }
    flat = {
        "lands": int(str(profile["lands"])) if knowledge.lands else None,
        "nonland": int(str(profile["nonland"])) if knowledge.lands else None,
        "total_pips": int(str(profile["total_pips"])) if knowledge.pips else None,
    }
    by_colour = {
        "land_sources": {
            colour: int(str(colours.get(colour, {}).get("land_sources", 0)))
            if knowledge.colours
            else None
            for colour in "GWU"
        },
        "pips": {
            colour: int(str(colours.get(colour, {}).get("pips", 0))) if knowledge.pips else None
            for colour in "GWU"
        },
    }
    return flat, by_colour, knowledge.blocker


def compare(
    snapshot_a: Mapping[str, object], snapshot_b: Mapping[str, object]
) -> dict[str, object]:
    """Slot deltas and manabase delta of two snapshots (B relative to A).

    A delta is only stated when both sides are known; otherwise it is null
    with a reason. Identical, fully resolved list and fact snapshots compare empty.
    """
    matching_fingerprints = all(
        snapshot_a.get(key) and snapshot_a.get(key) == snapshot_b.get(key)
        for key in ("deck_hash", "fact_fingerprint", "roles_fingerprint")
    )
    complete = all(
        _mapping(snapshot.get("coverage")).get("complete") is True
        for snapshot in (snapshot_a, snapshot_b)
    )
    if matching_fingerprints and complete:
        return {"slot_deltas": [], "manabase_delta": {}, "identical": True}

    def by_slot(snapshot: Mapping[str, object]) -> dict[tuple[str, str], Mapping[str, object]]:
        return {
            (str(slot["zone"]), str(slot["card_id"])): slot
            for slot in _sequence(snapshot["slots"])
            if isinstance(slot, Mapping)
        }

    slots_a, slots_b = by_slot(snapshot_a), by_slot(snapshot_b)
    deltas: list[dict[str, object]] = []
    for key in sorted(set(slots_a) | set(slots_b)):
        qty_a = int(str(slots_a[key]["quantity"])) if key in slots_a else 0
        qty_b = int(str(slots_b[key]["quantity"])) if key in slots_b else 0
        if qty_a == qty_b:
            continue
        named = slots_b.get(key) or slots_a[key]
        deltas.append(
            {
                "zone": key[0],
                "card_id": key[1],
                "name": named.get("name"),
                "quantity_a": qty_a,
                "quantity_b": qty_b,
                "delta": qty_b - qty_a,
            }
        )
    base_a, colours_a, reason_a = _manabase(snapshot_a)
    base_b, colours_b, reason_b = _manabase(snapshot_b)

    def difference(a: int | None, b: int | None) -> int | None:
        return None if a is None or b is None else b - a

    manabase_delta: dict[str, object] = {
        field: difference(base_a[field], base_b[field]) for field in base_a
    }
    for field in ("land_sources", "pips"):
        manabase_delta[field] = {
            colour: difference(colours_a[field][colour], colours_b[field][colour])
            for colour in "GWU"
        }
    manabase_delta["reason"] = reason_a or reason_b
    return {"slot_deltas": deltas, "manabase_delta": manabase_delta, "identical": False}
