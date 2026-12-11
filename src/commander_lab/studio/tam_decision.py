"""Descriptive TAM decision projection (Refs #2260).

Pure, read-only classification over Oracle-validated mana modes and
already-attributed Finder facts. It never scores, ranks or recommends:
unknown stays unknown (never zero), guide evidence is written-guide
evidence for a standard four-player context (not measured games), and no
large-pod suitability is inferred from it. A guide role or a catalogue
``produced_mana`` hint alone never proves that mana can legally pay a
purpose; only a parsed mana mode (cost, condition, spending restriction,
possible colours) or an authored job does.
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

ModeKind = Literal[
    "free",
    "paid",
    "conditional",
    "chosen_on_entry",
    "cast_only",
    "restricted",
]


class ManaMode(TypedDict):
    """One parsed mana ability: what it can pay, under which qualifier."""

    kind: ModeKind
    colors: list[str]


# Guide-evidence coverage, counted 2026-12-11 from
# data/research/tam_evidence_20261211/tam_guide_evidence_{1,2}.json:
# 183 positive guide statements on 105 raw names (104 resolved Oracle
# identities, 1 unresolved name left unassigned); 25 of the 32 packaged
# starter cards are among them. Descriptive snapshot only; not a score,
# not rank coverage, no auto cut/add suggestion.
GUIDE_COVERAGE = {
    "recommended_rows": 183,
    "recommended_cards": 105,
    "resolved_identities": 104,
    "unresolved_names": 1,
    "in_finder_pack": 25,
    "pack_size": 32,
    "retrieved_at": "2026-12-11",
    "table_evidence": "four_player",
}


class ManaPurpose(TypedDict):
    status: ManaStatus
    colors: list[str]


class WalkerFunction(TypedDict):
    function: str
    evidence: Literal["guide", "job"]


class Decision(TypedDict):
    cast_planeswalkers: ManaPurpose
    tam_activation: ManaPurpose
    walker_functions: list[WalkerFunction]
    planeswalker_subtypes: list[str]
    planeswalker_subtypes_alternative: bool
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


def _mode_colors(modes: Sequence[ManaMode], kind: ModeKind) -> list[str]:
    found: set[str] = set()
    for mode in modes:
        if mode["kind"] == kind:
            found.update(mode["colors"])
    return [c for c in _COLORS if c in found]


def mana_purposes(
    *,
    modes: Sequence[ManaMode] = (),
    jobs: Sequence[str] = (),
) -> tuple[ManaPurpose, ManaPurpose]:
    """Two mana purposes from separate modes; absence of proof is unknown.

    Each purpose reads only the modes that can legally pay it, with that
    mode's own colours: restricted/paid/conditional colours never leak
    into a proven purpose, and an independent free mode (even a single
    colour, e.g. a basic Forest) proves both purposes for its colours.
    Colourless mana never pays a coloured activation symbol.
    """
    job_set = set(jobs)
    free = _mode_colors(modes, "free")
    cast_only = _mode_colors(modes, "cast_only")
    chosen = _mode_colors(modes, "chosen_on_entry")
    paid = _mode_colors(modes, "paid")
    conditional = _mode_colors(modes, "conditional")
    has_restricted = any(mode["kind"] in ("cast_only", "restricted") for mode in modes)

    cast: ManaPurpose = _purpose("unknown")
    activation: ManaPurpose = _purpose("unknown")
    if free:
        cast = _purpose("proven", free)
        activation = _purpose("proven", free)
    if cast["status"] == "unknown" and cast_only:
        cast = _purpose("cast_only", cast_only)
    for status, colors in (
        ("chosen_on_entry", chosen),
        ("paid", paid),
        ("conditional", conditional),
    ):
        if colors:
            if cast["status"] == "unknown":
                cast = _purpose(status, colors)  # type: ignore[arg-type]
            if activation["status"] == "unknown":
                activation = _purpose(status, colors)  # type: ignore[arg-type]
    if activation["status"] == "unknown" and has_restricted:
        # Every parsed coloured mode is spending-restricted: it cannot
        # pay Tam's activated ability.
        activation = _purpose("not_for_activation")

    # Authored jobs are reviewed mechanics, not guide opinion. They fill
    # only what the parsed modes did not already prove, and a cast-only
    # job never overwrites an independently proven activation mode.
    if "tam_symbol" in job_set and activation["status"] != "proven":
        activation = _purpose("proven", free)
    if "conditional_symbol" in job_set and activation["status"] == "unknown":
        activation = _purpose("conditional", conditional)
    if job_set & {"walker_cast_only", "legendary_cast_only"}:
        if cast["status"] == "unknown":
            cast = _purpose("cast_only", cast_only)
        if activation["status"] == "unknown":
            activation = _purpose("not_for_activation")
    return cast, activation


def walker_functions(*, guide_roles: Sequence[str], jobs: Sequence[str]) -> list[WalkerFunction]:
    """Protection/recovery/combat functions with provenance; no win-rate.

    Guide-described roles and authored mechanical jobs stay labelled as
    different evidence types instead of one unqualified function list.
    """
    found: list[WalkerFunction] = [
        {"function": role, "evidence": "guide"}
        for role in ("protection", "recovery")
        if role in set(guide_roles)
    ]
    found.extend({"function": job, "evidence": "job"} for job in _WALKER_JOBS if job in set(jobs))
    return found


def planeswalker_subtypes(type_line: str) -> list[str]:
    """Walker subtypes per face; duplicates across a board count once."""
    subtypes: list[str] = []
    for face in type_line.split(" // "):
        head, sep, tail = face.partition("—")
        if sep and "Planeswalker" in head.split():
            for token in tail.split():
                if token not in subtypes:
                    subtypes.append(token)
    return subtypes


def subtypes_are_alternative(type_line: str) -> bool:
    """True when walker subtypes depend on which face is assumed."""
    faces = type_line.split(" // ")
    if len(faces) < 2:
        return False
    return (
        any("Planeswalker" in face.partition("—")[0].split() for face in faces)
        and not all("Planeswalker" in face.partition("—")[0].split() for face in faces)
    ) or len(
        {tuple(planeswalker_subtypes(face)) for face in faces if planeswalker_subtypes(face)}
    ) > 1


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
    """Descriptive guide-evidence coverage; missing cards are a gap, not a cut.

    Raw names, resolved Oracle identities and unresolved names are counted
    separately; a row without a name is malformed and never counted as a
    card called "None".
    """
    recommended = [
        row
        for row in rows
        if row.get("kind") == "recommended"
        and isinstance(row.get("card"), str)
        and str(row["card"]).strip()
    ]
    raw_names = {str(row["card"]) for row in recommended}
    resolved = {
        str(row["canonical"])
        for row in recommended
        if isinstance(row.get("canonical"), str) and str(row["canonical"]).strip()
    }
    unresolved = {
        str(row["card"])
        for row in recommended
        if not (isinstance(row.get("canonical"), str) and str(row["canonical"]).strip())
    }
    pack = set(pack_names)
    return {
        "recommended_rows": len(recommended),
        "recommended_cards": len(raw_names),
        "resolved_identities": len(resolved),
        "unresolved_names": len(unresolved),
        "in_finder_pack": len(resolved & pack),
        "pack_size": len(pack),
        "missing_from_pack": sorted(resolved - pack),
    }


def decision_projection(
    *,
    type_line: str,
    modes: Sequence[ManaMode] = (),
    guide_roles: Sequence[str] = (),
    jobs: Sequence[str] = (),
) -> Decision:
    cast, activation = mana_purposes(modes=modes, jobs=jobs)
    return {
        "cast_planeswalkers": cast,
        "tam_activation": activation,
        "walker_functions": walker_functions(guide_roles=guide_roles, jobs=jobs),
        "planeswalker_subtypes": planeswalker_subtypes(type_line),
        "planeswalker_subtypes_alternative": subtypes_are_alternative(type_line),
        "guide_coverage": dict(GUIDE_COVERAGE),
    }
