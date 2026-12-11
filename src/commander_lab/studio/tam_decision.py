"""Descriptive TAM decision projection (Refs #2260).

Pure, read-only classification over already-attributed Finder facts. It never
scores, ranks or recommends: unknown stays unknown (never zero), guide
evidence is four-player-table evidence, and no large-pod suitability is
inferred from it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Literal, TypedDict

ManaStatus = Literal[
    "proven",
    "conditional",
    "paid",
    "chosen_on_entry",
    "cast_only",
    "not_for_activation",
    "unknown",
]

# Guide-evidence coverage, counted 2026-12-11 from
# data/research/tam_evidence_20261211/tam_guide_evidence_{1,2}.json
# (183 positive recommendations on 105 cards; 25 of those cards are in the
# 32-card Finder guide pack). Descriptive only; no auto cut/add suggestion.
GUIDE_COVERAGE = {
    "recommended_rows": 183,
    "recommended_cards": 105,
    "in_finder_pack": 25,
    "retrieved_at": "2026-12-11",
    "table_evidence": "four_player",
}


class ManaPurpose(TypedDict):
    status: ManaStatus
    colors: list[str]


class Decision(TypedDict):
    cast_planeswalkers: ManaPurpose
    tam_activation: ManaPurpose
    walker_functions: list[str]
    planeswalker_subtypes: list[str]
    guide_coverage: dict[str, object]


_WALKER_JOBS = (
    "self_combat",
    "team_combat",
    "blocker_now",
    "blocker_later",
    "wipe_response",
    "grave_rebuild",
)
_COLORS = "WUBRG"


def _purpose(status: ManaStatus, colors: Iterable[str] = ()) -> ManaPurpose:
    return {"status": status, "colors": [c for c in _COLORS if c in set(colors)]}


def mana_purposes(
    *,
    facts: Sequence[str],
    oracle_roles: Sequence[str],
    guide_roles: Sequence[str],
    jobs: Sequence[str],
    produced_colors: Sequence[str],
) -> tuple[ManaPurpose, ManaPurpose]:
    """Two mana purposes, classified separately; absence of proof is unknown."""
    fact_set, job_set = set(facts), set(jobs)
    roles = set(oracle_roles) | set(guide_roles)
    colors = [c for c in _COLORS if c in set(produced_colors)]

    cast: ManaPurpose = _purpose("unknown")
    activation: ManaPurpose = _purpose("unknown")

    if "walker_cast_only" in job_set or "legendary_cast_only" in job_set:
        # Restricted spell mana cannot pay Tam's activated ability.
        cast = _purpose("cast_only", colors)
        activation = _purpose("not_for_activation")
    if "tam_symbol" in job_set:
        activation = _purpose("proven", colors)
    if "conditional_symbol" in job_set and activation["status"] != "proven":
        activation = _purpose("conditional", colors)
    if "chosen_color_on_entry" in fact_set:
        chosen = _purpose("chosen_on_entry", colors)
        if cast["status"] == "unknown":
            cast = chosen
        if activation["status"] == "unknown":
            activation = {**chosen}
    if "paid_color_fixing" in fact_set:
        paid = _purpose("paid", colors)
        if cast["status"] == "unknown":
            cast = paid
        if activation["status"] == "unknown":
            activation = {**paid}
    if "conditional_fixing" in roles:
        conditional = _purpose("conditional", colors)
        if cast["status"] == "unknown":
            cast = conditional
        if activation["status"] == "unknown":
            activation = {**conditional}
    if colors and ("fixing" in roles or "fixing" in fact_set):
        proven = _purpose("proven", colors)
        if cast["status"] == "unknown":
            cast = proven
        if activation["status"] == "unknown":
            activation = {**proven}
    return cast, activation


def walker_functions(*, guide_roles: Sequence[str], jobs: Sequence[str]) -> list[str]:
    """Protection/recovery/combat functions as evidenced; no win-rate value."""
    found: list[str] = [role for role in ("protection", "recovery") if role in set(guide_roles)]
    found.extend(job for job in _WALKER_JOBS if job in set(jobs))
    return found


def planeswalker_subtypes(type_line: str) -> list[str]:
    """Subtypes per face; duplicates across a hypothetical board count once."""
    subtypes: list[str] = []
    for face in type_line.split(" // "):
        head, sep, tail = face.partition("—")
        if sep and "Planeswalker" in head:
            for token in tail.split():
                if token not in subtypes:
                    subtypes.append(token)
    return subtypes


def board_subtypes(type_lines: Iterable[str]) -> list[str]:
    """Deduped subtypes for a hypothetical board; not a guarantee display."""
    seen: list[str] = []
    for line in type_lines:
        for subtype in planeswalker_subtypes(line):
            if subtype not in seen:
                seen.append(subtype)
    return seen


def guide_coverage(
    rows: Iterable[Mapping[str, object]], pack_names: Iterable[str]
) -> dict[str, object]:
    """Descriptive guide-evidence coverage; missing cards are a gap, not a cut."""
    recommended = [row for row in rows if row.get("kind") == "recommended"]
    cards = {str(row.get("canonical") or row.get("card")) for row in recommended}
    pack = set(pack_names)
    return {
        "recommended_rows": len(recommended),
        "recommended_cards": len(cards),
        "in_finder_pack": len(cards & pack),
        "missing_from_pack": sorted(cards - pack),
    }


def decision_projection(
    *,
    type_line: str,
    facts: Sequence[str],
    oracle_roles: Sequence[str],
    guide_roles: Sequence[str],
    jobs: Sequence[str],
    produced_colors: Sequence[str],
) -> Decision:
    cast, activation = mana_purposes(
        facts=facts,
        oracle_roles=oracle_roles,
        guide_roles=guide_roles,
        jobs=jobs,
        produced_colors=produced_colors,
    )
    return {
        "cast_planeswalkers": cast,
        "tam_activation": activation,
        "walker_functions": walker_functions(guide_roles=guide_roles, jobs=jobs),
        "planeswalker_subtypes": planeswalker_subtypes(type_line),
        "guide_coverage": dict(GUIDE_COVERAGE),
    }
