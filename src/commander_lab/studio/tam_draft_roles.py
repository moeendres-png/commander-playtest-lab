"""TAM draft role coverage (#2260), descriptive and read-only.

Counts describe physical slots and verified printed capabilities, not draws,
gameplay, or normative role quotas. No Guide, price or usage data feed them.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from . import (
    tam_abilities,
    tam_decision,
    tam_discovery,
    tam_finder_evidence,
    tam_protection,
    tam_shortlist_store,
)
from .store import StudioStore
from .tam_shortlist import ShortlistRefused, VariantView, _valid_key, _valid_oracle

Role = Literal[
    "land",
    "planeswalker",
    "ramp",
    "color_fixing",
    "tam_color_source",
    "walker_restricted_mana",
    "card_draw",
    "card_selection",
    "value_engine",
    "attack_protection",
    "removal_response",
    "recovery",
    "spot_interaction",
    "stack_interaction",
    "board_control",
    "loyalty_support",
    "finite_finisher",
]
ROLES: Final[tuple[Role, ...]] = (
    "land",
    "planeswalker",
    "ramp",
    "color_fixing",
    "tam_color_source",
    "walker_restricted_mana",
    "card_draw",
    "card_selection",
    "value_engine",
    "attack_protection",
    "removal_response",
    "recovery",
    "spot_interaction",
    "stack_interaction",
    "board_control",
    "loyalty_support",
    "finite_finisher",
)
Assessment = Literal["direct", "conditional", "assessed_absent", "unassessed"]
Assessed = Literal["direct", "conditional", "assessed_absent"]
FactSource = Literal["catalogue_type", "oracle_mana", "oracle_protection", "reviewed_profile"]


@dataclass(frozen=True, slots=True)
class Card:
    """Canonical catalogue parent row, not a local name match or face UUID."""

    oracle_id: str
    name: str
    type_line: str | None
    oracle_text: str | None


@dataclass(frozen=True, slots=True)
class Slot:
    card_id: str
    quantity: int
    card: Card | None = None


@dataclass(frozen=True, slots=True)
class RoleFact:
    role: Role
    assessment: Assessed


@dataclass(frozen=True, slots=True)
class Profile:
    """Optional server-owned, independently reviewed facts for one Oracle snapshot."""

    card_digest: str
    facts: tuple[RoleFact, ...]


def digest(card: Card) -> str:
    fields = (card.oracle_id, card.name, card.type_line, card.oracle_text)
    return hashlib.sha256(json.dumps(fields, ensure_ascii=True).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class SlotAssessment:
    card_id: str
    oracle_id: str | None
    quantity: int
    assessment: Assessment
    source: FactSource | None


@dataclass(frozen=True, slots=True)
class RoleCoverage:
    role: Role
    direct: int
    conditional: int
    assessed_absent: int
    unassessed: int
    cards: tuple[SlotAssessment, ...]


@dataclass(frozen=True, slots=True)
class Coverage:
    main_copies: int
    role_overlap_copies: int
    roles: tuple[RoleCoverage, ...]
    fixed_walker_subtypes: tuple[str, ...]
    face_dependent_walker_subtypes: tuple[str, ...]


def _printed_types(card: Card) -> tuple[dict[Role, Assessed], set[str], set[str]]:
    if not card.type_line:
        return {}, set(), set()
    lines = card.type_line.split(" // ")
    heads = [line.partition("—")[0].split() for line in lines]
    if not all(heads):
        return {}, set(), set()
    facts: dict[Role, Assessed] = {}
    roles_tokens: tuple[tuple[Role, str], ...] = (
        ("land", "Land"),
        ("planeswalker", "Planeswalker"),
    )
    for role, token in roles_tokens:
        hits = sum(token in head for head in heads)
        facts[role] = (
            "direct" if hits == len(heads) else "conditional" if hits else "assessed_absent"
        )
    choices = [set(tam_decision.planeswalker_subtypes(line)) for line in lines]
    shared = set.intersection(*choices)
    return facts, shared, set.union(*choices) - shared


def _mana(card: Card) -> dict[Role, Assessed]:
    """Describe printed production only, never turn speed, availability, or payability."""
    if card.type_line is None or card.oracle_text is None:
        return {}
    names = card.name.split(" // ")
    kinds = card.type_line.split(" // ")
    texts = card.oracle_text.split("\n//\n")
    if len(names) != len(kinds) or len(names) != len(texts):
        return {}
    facts: dict[Role, Assessed] = {}
    modes = tam_discovery._mana_modes(names, kinds, texts)
    distinct: set[str] = set()
    for mode in modes:
        kind, restriction = mode["kind"], mode.get("restriction")
        if restriction == "planeswalker" and kind in {
            "free",
            "paid",
            "conditional",
            "cast_only",
            "restricted",
            "chosen_on_entry",
        }:
            facts["walker_restricted_mana"] = "conditional"
        if restriction is not None or not mode["colors"]:
            continue
        if kind == "free" and len(names) == 1:
            facts["tam_color_source"] = "direct"
            distinct.update(mode["colors"])
        elif kind in {"free", "paid", "conditional", "chosen_on_entry"}:
            facts.setdefault("tam_color_source", "conditional")
            if len(set(mode["colors"])) > 1:
                facts.setdefault("color_fixing", "conditional")
    if len(distinct) > 1:
        facts["color_fixing"] = "direct"
    return facts


def _protection(card: Card) -> dict[Role, Assessed]:
    """Reuse the scoped exact-text registry, not general guide or keyword guesses."""
    rows: dict[tam_protection.Row, Role] = {
        "attacks": "attack_protection",
        "removal": "removal_response",
        "recovery": "recovery",
    }
    answer = tam_protection.assess(
        [{"name": card.name, "quantity": 1, "oracle_text": card.oracle_text}]
    )
    facts: dict[Role, Assessed] = {}
    for row in answer["rows"]:
        for entry in row["cards"]:
            if entry["status"] == "assessed_negative":
                facts[rows[row["row"]]] = "assessed_absent"
            elif any(f["threat"] != "0-loyalty state-based action" for f in entry["facts"]):
                # Registry mechanics have target, threat, timing, or board qualifications.
                facts[rows[row["row"]]] = "conditional"
    return facts


def assess(slots: Sequence[Slot], profiles: Mapping[str, Profile] | None = None) -> Coverage:
    """Pure counts over main slots only; no role targets, rankings, or board estimates.

    A missed profile is not a negative finding. Printed-type, scope-specific protection,
    and parsed mana facts come from the canonical card; only digest-bound reviewed
    profiles may add other facts. Duplicate local rows are refused, not counted twice.
    Multiple different local IDs for the same Oracle parent retain physical counts.
    """
    seen: set[str] = set()
    fixed: set[str] = set()
    possible: set[str] = set()
    by_role: dict[Role, list[SlotAssessment]] = {role: [] for role in ROLES}
    overlap = 0
    if len(slots) > 512:
        raise ShortlistRefused("variant_unavailable")
    for slot in slots:
        if (
            not _valid_key(slot.card_id, 200)
            or slot.card_id in seen
            or type(slot.quantity) is not int
            or not 1 <= slot.quantity <= 2**31 - 1
        ):
            raise ShortlistRefused("variant_unavailable")
        seen.add(slot.card_id)
        card = slot.card
        facts: dict[Role, Assessed] = {}
        sources: dict[Role, FactSource] = {}
        oid = None
        if card is not None and _valid_oracle(card.oracle_id):
            oid = card.oracle_id
            facts, shared, alternative = _printed_types(card)
            fixed.update(shared)
            possible.update(alternative)
            sources.update(dict.fromkeys(facts, "catalogue_type"))
            mana = _mana(card)
            facts.update(mana)
            sources.update(dict.fromkeys(mana, "oracle_mana"))
            protection = _protection(card)
            facts.update(protection)
            sources.update(dict.fromkeys(protection, "oracle_protection"))
            profile = profiles.get(oid) if profiles is not None else None
            if profile is not None and profile.card_digest == digest(card):
                profile_facts = {fact.role: fact.assessment for fact in profile.facts}
                if (
                    len(profile_facts) != len(profile.facts)
                    or any(role not in ROLES for role in profile_facts)
                    or any(
                        value not in {"direct", "conditional", "assessed_absent"}
                        for value in profile_facts.values()
                    )
                ):
                    raise ShortlistRefused("invalid_role_profile")
                for role, assessment in profile_facts.items():
                    if role not in facts:
                        facts[role] = assessment
                        sources[role] = "reviewed_profile"
        if sum(value in ("direct", "conditional") for value in facts.values()) > 1:
            overlap += slot.quantity
        for role, entries in by_role.items():
            state: Assessment = facts.get(role, "unassessed")
            entries.append(
                SlotAssessment(slot.card_id, oid, slot.quantity, state, sources.get(role))
            )
    return Coverage(
        main_copies=sum(slot.quantity for slot in slots),
        role_overlap_copies=overlap,
        roles=tuple(
            RoleCoverage(
                role,
                sum(c.quantity for c in cards if c.assessment == "direct"),
                sum(c.quantity for c in cards if c.assessment == "conditional"),
                sum(c.quantity for c in cards if c.assessment == "assessed_absent"),
                sum(c.quantity for c in cards if c.assessment == "unassessed"),
                tuple(cards),
            )
            for role, cards in by_role.items()
        ),
        fixed_walker_subtypes=tuple(sorted(fixed)),
        face_dependent_walker_subtypes=tuple(sorted(possible - fixed)),
    )


def _resolve(db: sqlite3.Connection, card_id: str) -> Card | None:
    oid: object
    if card_id.startswith("scryfall:"):
        oid = card_id.removeprefix("scryfall:")
        if db.execute(
            "SELECT 1 FROM card WHERE card_id = ? AND oracle_id IS NOT ?",
            (card_id, oid),
        ).fetchone():
            return None
    else:
        identity = db.execute("SELECT oracle_id FROM card WHERE card_id = ?", (card_id,)).fetchone()
        oid = identity[0] if identity else None
    if not _valid_oracle(oid):
        return None
    row = db.execute(
        "SELECT name, type_line, oracle_text, layout, mana_cost FROM scryfall_card WHERE oracle_id = ?",
        (oid,),
    ).fetchone()
    if row is None:
        return None
    name, line, oracle_text, layout, cost = row
    # Keep a legacy physical slot, but no role evidence for a known meld result.
    if not isinstance(name, str) or tam_abilities._known_walker_meld_result(oid, layout, cost):
        return None
    return Card(
        oid,
        name,
        line if isinstance(line, str) else None,
        oracle_text if isinstance(oracle_text, str) else None,
    )


def _scoped_slots(db: sqlite3.Connection, expected: VariantView) -> list[Slot]:
    authority, tam_id = tam_shortlist_store._verified_variant(db, expected)
    view = authority.view
    if view.draft_stamp:
        row = db.execute(
            "SELECT cards FROM deck_draft WHERE deck_id = ? AND branch = ?",
            (view.deck_id, view.branch),
        ).fetchone()
        if row is None:
            raise ShortlistRefused("variant_unavailable")
        # Scope authority already validated this same payload/shape in this transaction.
        entries = [
            (item["card_id"], item["quantity"])
            for item in json.loads(row[0])
            if item["zone"] == "main"
        ]
    else:
        entries = db.execute(
            "SELECT card_id, quantity FROM deck_revision_card WHERE revision_id = ? "
            "AND zone = 'main' ORDER BY card_id LIMIT 513",
            (view.revision_id,),
        ).fetchall()
    if len(entries) > 512:
        raise ShortlistRefused("variant_unavailable")
    slots = [Slot(cid, quantity, _resolve(db, cid)) for cid, quantity in entries]
    if any(slot.card and slot.card.oracle_id == tam_id for slot in slots):
        raise ShortlistRefused("variant_unavailable")
    return slots


def read(
    store: StudioStore, expected: VariantView, profiles: Mapping[str, Profile] | None = None
) -> Coverage:
    """Read the exact variant atomically from an already-open Studio store."""
    with tam_shortlist_store._transaction(store, write=False) as db:
        slots = _scoped_slots(db, expected)
    return assess(slots, profiles)


def read_local(
    directory: Path | str | None,
    expected: VariantView,
    profiles: Mapping[str, Profile] | None = None,
) -> Coverage:
    """Open an existing local store read-only; never create or migrate a database."""
    try:
        # The existing Finder reader sets query_only and already opens a transaction.
        with tam_finder_evidence.read_snapshot(directory) as db:
            slots = _scoped_slots(db, expected)
    except (sqlite3.Error, OSError, RuntimeError):
        raise ShortlistRefused("store_unavailable") from None
    return assess(slots, profiles)
