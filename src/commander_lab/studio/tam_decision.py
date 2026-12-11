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
from typing import Literal, NotRequired, TypedDict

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
    "substitution",
    # Granted abilities, type/colour changes and amplification are not
    # this card's own production; they stay separate kinds so no
    # consumer can mistake them for a proven free source.
    "granted",
    "type_change",
    "color_change",
    "amplification",
    # Own colourless production (Chromatic Orrery's five {C}): visible
    # with its literal amount, but it pays no coloured symbol.
    "colorless",
]

# Exact spending target of a restricted mode; never widened to a generic
# casting permission. ``legendary`` does not cover nonlegendary walkers,
# ``other_spell`` (e.g. creature-only mana) covers no walker at all.
Restriction = Literal["planeswalker", "legendary", "other_spell"]


class ManaMode(TypedDict):
    """One parsed mana ability: what it can pay, under which qualifier.

    ``colors`` are the colours this mode itself can produce; an empty
    list means the colours depend on the board (conditional source) --
    or, for kind ``colorless``, that the mode produces no colour at
    all -- never that every colour is available. ``restriction`` keeps
    the exact spending target, ``face`` the card face the ability is
    on, ``amount`` the literal colourless amount where printed.
    """

    kind: ModeKind
    colors: list[str]
    restriction: NotRequired[Restriction | None]
    face: NotRequired[str]
    amount: NotRequired[int]


# Guide-evidence coverage, counted 2026-12-11 from
# data/research/tam_evidence_20261211/tam_guide_evidence_{1,2}.json:
# 184 positive guide statements on 106 raw names (106 resolved Oracle
# identities, 0 unresolved; the frozen 2026-12-11 stand was 183/105/104
# with 1 unresolved name, split into Shalai, Voice of Plenty + Silent
# Arbiter); 25 of the 32 packaged
# starter cards are among them. Descriptive snapshot only; not a score,
# not rank coverage, no auto cut/add suggestion.
GUIDE_COVERAGE = {
    "recommended_rows": 184,
    "recommended_cards": 106,
    "resolved_identities": 106,
    "unresolved_names": 0,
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
    mana_modes: list[ManaMode]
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


def _eligible(mode: ManaMode, purpose: Literal["cast", "activation"]) -> bool:
    restriction = mode.get("restriction")
    if purpose == "activation":
        return restriction is None and mode["kind"] != "substitution"
    return restriction in (None, "planeswalker", "legendary")


def mana_purposes(
    *,
    modes: Sequence[ManaMode] = (),
    jobs: Sequence[str] = (),
) -> tuple[ManaPurpose, ManaPurpose]:
    """Two mana purposes from separate modes; absence of proof is unknown.

    Each purpose reads only the modes that can legally pay it, with that
    mode's own colours and qualifier: creature-only mana casts no
    walker, legendary-only mana is conditional for casting (a
    nonlegendary walker cannot use it), paid/conditional/restricted
    colours never leak into a proven purpose, and an independent free
    mode (even a single colour, e.g. a basic Forest) proves both
    purposes for its colours. Colourless mana never pays a coloured
    symbol. Every mode stays visible in the projection; the single
    purpose status never claims the other modes do not exist.
    """
    job_set = set(jobs)

    def colors_for(purpose: Literal["cast", "activation"], kind: ModeKind) -> list[str]:
        found: set[str] = set()
        for mode in modes:
            if mode["kind"] == kind and _eligible(mode, purpose):
                # Legendary-restricted mana is conditional-grade for
                # casting, handled separately below, never proven.
                if purpose == "cast" and mode.get("restriction") == "legendary":
                    continue
                found.update(mode["colors"])
        return [c for c in _COLORS if c in found]

    def legendary_cast_colors() -> list[str]:
        found: set[str] = set()
        for mode in modes:
            if mode.get("restriction") == "legendary" and mode["kind"] in (
                "cast_only",
                "substitution",
                "free",
            ):
                found.update(mode["colors"])
        return [c for c in _COLORS if c in found]

    cast: ManaPurpose = _purpose("unknown")
    activation: ManaPurpose = _purpose("unknown")
    free = colors_for("cast", "free")
    if free:
        cast = _purpose("proven", free)
        activation = _purpose("proven", colors_for("activation", "free"))
    if cast["status"] == "unknown":
        walker_only = colors_for("cast", "cast_only") + [
            c
            for c in colors_for("cast", "substitution")
            if any(
                mode["kind"] == "substitution" and mode.get("restriction") is not None
                for mode in modes
            )
        ]
        if walker_only:
            cast = _purpose("cast_only", walker_only)
    graded: tuple[Literal["chosen_on_entry", "paid", "conditional"], ...] = (
        "chosen_on_entry",
        "paid",
        "conditional",
    )
    for status in graded:
        # Granted abilities and basic-land-type changes depend on the
        # board (a permanent that can use them), so they grade as
        # conditional, never proven; colour changes and amplification
        # produce nothing themselves and prove no purpose alone.
        extra: tuple[ModeKind, ...] = ("granted", "type_change") if status == "conditional" else ()
        cast_colors = colors_for("cast", status)
        activation_colors = colors_for("activation", status)
        for kind in extra:
            cast_colors = [
                c for c in _COLORS if c in set(cast_colors) | set(colors_for("cast", kind))
            ]
            activation_colors = [
                c
                for c in _COLORS
                if c in set(activation_colors) | set(colors_for("activation", kind))
            ]
        if cast["status"] == "unknown" and cast_colors:
            cast = _purpose(status, cast_colors)
        if activation["status"] == "unknown" and activation_colors:
            activation = _purpose(status, activation_colors)
    # Unrestricted payment substitution (Chromatic Orrery) converts
    # existing mana; alone it proves no colour, so both purposes stay
    # conditional with the convertible colours, never proven.
    if any(mode["kind"] == "substitution" and mode.get("restriction") is None for mode in modes):
        if cast["status"] == "unknown":
            cast = _purpose("conditional", colors_for("cast", "substitution"))
        if activation["status"] == "unknown":
            activation = _purpose("conditional", list(_COLORS))
    if cast["status"] == "unknown" and legendary_cast_colors():
        cast = _purpose("conditional", legendary_cast_colors())
    # Every parsed coloured mode spending-restricted or a casting
    # substitution: none can pay Tam's activated ability. A
    # board-bound conditional-colour mode keeps this unknown instead.
    if (
        activation["status"] == "unknown"
        and any(mode["colors"] for mode in modes)
        and all(not _eligible(mode, "activation") for mode in modes if mode["colors"])
        and not any(mode["kind"] == "conditional" and not mode["colors"] for mode in modes)
    ):
        activation = _purpose("not_for_activation")

    # Authored jobs are reviewed mechanics, not guide opinion. A job
    # alone never proves coloured payment: without a parsed mode it
    # only marks the purpose conditional with unknown colours.
    if "tam_symbol" in job_set and activation["status"] == "unknown":
        activation = _purpose("conditional")
    if "conditional_symbol" in job_set and activation["status"] == "unknown":
        activation = _purpose("conditional")
    if "walker_cast_only" in job_set:
        if cast["status"] == "unknown":
            cast = _purpose("conditional")
        if activation["status"] == "unknown":
            activation = _purpose("not_for_activation")
    if "legendary_cast_only" in job_set and cast["status"] == "unknown":
        cast = _purpose("conditional")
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
    # A resolved identity needs an Oracle ID; a canonical name alone
    # (or an alias without an ID) stays unresolved/unknown.
    resolved_ids = {
        str(row["oracle_id"])
        for row in recommended
        if isinstance(row.get("oracle_id"), str) and str(row["oracle_id"]).strip()
    }
    resolved_names = {
        str(row["canonical"])
        for row in recommended
        if isinstance(row.get("oracle_id"), str)
        and str(row["oracle_id"]).strip()
        and isinstance(row.get("canonical"), str)
        and str(row["canonical"]).strip()
    }
    unresolved = {
        str(row["card"])
        for row in recommended
        if not (isinstance(row.get("oracle_id"), str) and str(row["oracle_id"]).strip())
    }
    pack = set(pack_names)
    return {
        "recommended_rows": len(recommended),
        "recommended_cards": len(raw_names),
        "resolved_identities": len(resolved_ids),
        "unresolved_names": len(unresolved),
        "in_finder_pack": len(resolved_names & pack),
        "pack_size": len(pack),
        "missing_from_pack": sorted(resolved_names - pack),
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
        "mana_modes": [dict(mode) for mode in modes],  # type: ignore[misc]
        "walker_functions": walker_functions(guide_roles=guide_roles, jobs=jobs),
        "planeswalker_subtypes": planeswalker_subtypes(type_line),
        "planeswalker_subtypes_alternative": subtypes_are_alternative(type_line),
        "guide_coverage": dict(GUIDE_COVERAGE),
    }
