"""Pure integrated 4-8P player-scaling contract and working companion lookup (#2108).

Replaces separate bracket x seat matrices with ONE evaluation per card and commander
anchored at 6 players (``anchor_players = 6``) plus explicit 4-8P scaling deltas
(focus ``6-8P``):

- ``direction`` in ``{"positive", "neutral", "negative", "conditional", "nonlinear"}``
- ``mechanism`` in ``{"direct", "indirect", "both", "none"}``
- ``deltas`` over seats ``4..8``, each an integer multiple of 5 in ``[-15, +15]`` with
  ``deltas["6"] == 0`` (enforcing zero double-weighting at the 6-player anchor).

Nothing in this module reads network resources or imports ``decks`` or ``card_assessments``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

SUPPORTED_PLAYERS: Final[tuple[int, ...]] = (4, 5, 6, 7, 8)
ANCHOR_PLAYERS: Final[int] = 6
FOCUS_PLAYERS: Final[tuple[int, ...]] = (6, 7, 8)
MIN_DELTA: Final[int] = -15
MAX_DELTA: Final[int] = 15
DELTA_STEP: Final[int] = 5

SCALING_DIRECTIONS: Final[frozenset[str]] = frozenset(
    {"positive", "neutral", "negative", "conditional", "nonlinear"}
)
SCALING_MECHANISMS: Final[frozenset[str]] = frozenset({"direct", "indirect", "both", "none"})
SCALING_CONFIDENCES: Final[frozenset[str]] = frozenset(
    {"qualified", "verified_rules_companion", "working_single", "unassessed"}
)


def _normalize_deltas(raw_deltas: object) -> dict[str, int]:
    if not isinstance(raw_deltas, Mapping):
        raise ValueError("player_scaling.deltas must be a mapping over seats 4..8")
    normalized: dict[str, int] = {}
    for seat in SUPPORTED_PLAYERS:
        key = str(seat)
        if key in raw_deltas:
            val = raw_deltas[key]
        elif seat in raw_deltas:
            val = raw_deltas[seat]
        else:
            raise ValueError(f"player_scaling.deltas missing seat {seat}")
        if type(val) is not int or val < MIN_DELTA or val > MAX_DELTA or val % DELTA_STEP != 0:
            raise ValueError(
                f"player_scaling.deltas[{key!r}] must be multiple of {DELTA_STEP} in "
                f"[{MIN_DELTA}, {MAX_DELTA}], got {val!r}"
            )
        normalized[key] = val
    expected_keys = {str(s) for s in SUPPORTED_PLAYERS} | set(SUPPORTED_PLAYERS)
    unknown = [k for k in raw_deltas if k not in expected_keys]
    if unknown:
        raise ValueError(f"unexpected seat keys in player_scaling.deltas: {unknown!r}")
    if normalized[str(ANCHOR_PLAYERS)] != 0:
        raise ValueError(
            "player_scaling.deltas['6'] must be 0 to prevent double-weighting at the 6P anchor"
        )
    return normalized


def validate_player_scaling(raw: Mapping[str, object]) -> dict[str, object]:
    """Validate and canonicalize a ``player_scaling`` record."""
    if not isinstance(raw, Mapping):
        raise ValueError("player_scaling must be a mapping")
    anchor = raw.get("anchor_players", ANCHOR_PLAYERS)
    if type(anchor) is not int or anchor != ANCHOR_PLAYERS:
        raise ValueError(f"player_scaling.anchor_players must equal 6, got {anchor!r}")

    direction = raw.get("direction")
    if not isinstance(direction, str) or direction not in SCALING_DIRECTIONS:
        raise ValueError(f"invalid player_scaling.direction: {direction!r}")

    mechanism = raw.get("mechanism")
    if not isinstance(mechanism, str) or mechanism not in SCALING_MECHANISMS:
        raise ValueError(f"invalid player_scaling.mechanism: {mechanism!r}")

    deltas = _normalize_deltas(raw.get("deltas"))
    seq = [deltas[str(seat)] for seat in SUPPORTED_PLAYERS]

    if direction == "neutral":
        if any(v != 0 for v in seq) or mechanism != "none":
            raise ValueError("neutral scaling requires all deltas == 0 and mechanism == 'none'")
    elif direction == "positive":
        if mechanism == "none":
            raise ValueError("positive scaling requires mechanism != 'none'")
        if any(seq[i] > seq[i + 1] for i in range(len(seq) - 1)) or not any(v != 0 for v in seq):
            raise ValueError(
                "positive scaling deltas must be monotonic non-decreasing (4<=5<=6<=7<=8) "
                "with at least one non-zero shift"
            )
    elif direction == "negative":
        if mechanism == "none":
            raise ValueError("negative scaling requires mechanism != 'none'")
        if any(seq[i] < seq[i + 1] for i in range(len(seq) - 1)) or not any(v != 0 for v in seq):
            raise ValueError(
                "negative scaling deltas must be monotonic non-increasing (4>=5>=6>=7>=8) "
                "with at least one non-zero shift"
            )
    elif direction == "nonlinear" and (mechanism == "none" or not any(v != 0 for v in seq)):
        raise ValueError("nonlinear scaling requires mechanism != 'none' and non-zero delta")

    note_raw = raw.get("note", "")
    if note_raw is None:
        note = ""
    elif isinstance(note_raw, str):
        note = note_raw.strip()
    else:
        raise ValueError("player_scaling.note must be a string")
    if direction in {"conditional", "nonlinear"} and not note:
        raise ValueError(f"{direction} scaling requires a non-empty rules-grounded note")

    confidence = raw.get("confidence", "qualified")
    if not isinstance(confidence, str) or confidence not in SCALING_CONFIDENCES:
        raise ValueError(f"invalid player_scaling.confidence: {confidence!r}")

    return {
        "anchor_players": ANCHOR_PLAYERS,
        "direction": direction,
        "mechanism": mechanism,
        "deltas": deltas,
        "note": note,
        "confidence": confidence,
    }


def scaling_delta(scaling: Mapping[str, object] | None, players: int) -> int | None:
    """Return integer H adjustment for ``players``, or None when scaling is unassessed off-anchor."""
    if type(players) is not int or players not in SUPPORTED_PLAYERS:
        raise ValueError(f"unsupported table size (expected 4..8): {players!r}")
    if scaling is None:
        return 0 if players == ANCHOR_PLAYERS else None
    deltas = scaling.get("deltas")
    if not isinstance(deltas, Mapping):
        return 0 if players == ANCHOR_PLAYERS else None
    raw = deltas.get(str(players), deltas.get(players))
    if type(raw) is not int:
        return 0 if players == ANCHOR_PLAYERS else None
    return raw


def effective_h(
    h_base: int | None, scaling: Mapping[str, object] | None, players: int
) -> int | None:
    """Derive effective integer 5-step H(players) from anchor H_base + validated delta."""
    if type(players) is not int or players not in SUPPORTED_PLAYERS:
        raise ValueError(f"unsupported table size (expected 4..8): {players!r}")
    if h_base is None:
        return None
    if type(h_base) is not int or h_base < 0 or h_base > 100 or h_base % DELTA_STEP != 0:
        raise ValueError(f"H_base must be integer multiple of 5 in 0..100 or None, got {h_base!r}")
    delta = scaling_delta(scaling, players)
    if delta is None:
        return h_base
    return max(0, min(100, h_base + delta))


def is_scaling_affected(scaling: Mapping[str, object] | None) -> bool:
    """True when the card's effectiveness shifts across 4..8 seats or is conditional/nonlinear."""
    if scaling is None:
        return False
    direction = scaling.get("direction")
    if direction in {"conditional", "nonlinear"}:
        return True
    deltas = scaling.get("deltas")
    if not isinstance(deltas, Mapping):
        return False
    return any(
        isinstance(deltas.get(str(s)), int) and deltas[str(s)] != 0 for s in SUPPORTED_PLAYERS
    )


def _companion_entry(
    direction: str,
    mechanism: str,
    d4: int,
    d5: int,
    d7: int,
    d8: int,
    note: str,
) -> dict[str, object]:
    return validate_player_scaling(
        {
            "anchor_players": ANCHOR_PLAYERS,
            "direction": direction,
            "mechanism": mechanism,
            "deltas": {"4": d4, "5": d5, "6": 0, "7": d7, "8": d8},
            "note": note,
            "confidence": "verified_rules_companion",
        }
    )


# Rules-companion 4/6/8-seat scaling entries verified against exact Scryfall Oracle text
# in docs/analysis-reports/card-judgments-v5-seats-and-freeze-readiness-20261213.md,
# option-a-seat-controls-20261213.md, and seats-v2/v3/v4.md (research-judgments.zip).
# Keyed by card oracle name; applied identically to matching oracle_ids per commander.
_COMPANION_SCALING_BY_NAME: Final[dict[str, dict[str, object]]] = {
    "Smothering Tithe": _companion_entry(
        "positive",
        "direct",
        -5,
        -5,
        5,
        5,
        "Je Zug zieht jeder Gegner mindestens 1 Karte: 3/5/7 Auslöser pro Umlauf bei 4/6/8P.",
    ),
    "Esper Sentinel": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Erster Nichtkreaturzauber pro Gegnerzug triggert 3/5/7 Mal pro Umlauf bei 4/6/8P.",
    ),
    "Mangara, the Diplomat": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Skaliert pro Gegnerzug mit Zweit-Zaubern oder Mehrfach-Angriffen (3/5/7 pro Umlauf).",
    ),
    "Oath of Liliana": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Nicht-zielende APNAP-Opferung trifft alle Gegner (3/5/7 bei 4/6/8P); max. 1 Zombie/Zug.",
    ),
    "Lotho, Corrupt Shirriff": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Zweiter Zauber jedes Spielers im Zug liefert mehr Schätze bei 6-8P (3/5/7 Gegner).",
    ),
    "Authority of the Consuls": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Gegnerische Kreaturen kommen getappt ins Spiel + Lebensgewinn linear je Gegnerzahl.",
    ),
    "Drumbellower": _companion_entry(
        "positive",
        "direct",
        -5,
        -5,
        5,
        10,
        "Enttappt alle eigenen Kreaturen in jedem Gegner-Enttappsegment (3/5/7 Fenster je Umlauf).",
    ),
    "Ethereal Investigator": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Ermitteln erzeugt 3/5/7 Clues pro Gegnerzahl beim Eintritt; zweiter Zug-Effekt skaliert nicht.",
    ),
    "Narset, Parter of Veils": _companion_entry(
        "positive",
        "indirect",
        -5,
        0,
        5,
        5,
        "Begrenzt Extrazüge auf 1 pro Zug über bis zu 5/7 gegnerische Züge bei 6-8P.",
    ),
    "Cut a Deal": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Zieht genau 1 Karte pro Gegner (3/5/7 bei 4/6/8P), Gegner ziehen jeweils 1.",
    ),
    "Archivist of Oghma": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Mehr gegnerische Such-Aktionen und Züge am 6-8P-Tisch erhöhen Auslösechancen.",
    ),
    "Rhystic Study": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Triggert auf jeden gegnerischen Zauber: Steuer- oder Kartendruck wächst von 4P zu 8P.",
    ),
    "Trouble in Pairs": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Zweite Karte, zweiter Zauber oder Mehrkreaturen-Angriff über 3/5/7 gegnerische Züge.",
    ),
    "Grand Arbiter Augustin IV": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Statische Steuer belastet 3/5/7 Gegner gleichzeitig ohne Abzug bei eigenen Sprüchen.",
    ),
    "Silent Arbiter": _companion_entry(
        "nonlinear",
        "direct",
        5,
        5,
        -5,
        -10,
        "Nichtlinear: Begrenzt auf 1 Angreifer je Kampf; 6P überlebt 6-Loyalitäts-Walker knapp, 7-8P tötet.",
    ),
    "Baird, Steward of Argive": _companion_entry(
        "negative",
        "direct",
        5,
        0,
        -5,
        -5,
        "1-Mana-Steuer je Angreifer bremst bei genügend Mana gegen 6-8 Gegner deutlich schwächer.",
    ),
    "Sphere of Safety": _companion_entry(
        "negative",
        "direct",
        5,
        0,
        -5,
        -5,
        "Ohne weitere Verzauberungen skaliert 1 Mana je Angriff bei 6-8 Gegnern wie Baird nach unten.",
    ),
    "Onakke Oathkeeper": _companion_entry(
        "negative",
        "direct",
        5,
        0,
        -5,
        -5,
        "Steuert nur Angriffe auf Planeswalker (nicht auf dich); Schutzwert fällt bei 7-8P.",
    ),
    "Avatar of Growth": _companion_entry(
        "nonlinear",
        "both",
        5,
        0,
        -5,
        -10,
        "Nichtlinear: Eigene Kostenersparnis cappt bei GG (6P), Gegner-Landgeschenke steigen auf 14 (8P).",
    ),
    "Charismatic Conqueror": _companion_entry(
        "conditional",
        "direct",
        0,
        0,
        5,
        5,
        "Bedingt: Gegnerwahl (Tappen vs. Vampir-Token); mehr Gegner erhöhen Token-/Tempo-Summe bei 6-8P.",
    ),
    "Kitesail Larcenist": _companion_entry(
        "conditional",
        "direct",
        -5,
        0,
        5,
        5,
        "Bedingt: Bis zu 1 Ziel je Spieler (3/5/7 Neutralisierungen), abhängig vom Überleben am Board.",
    ),
    "Consuming Tide": _companion_entry(
        "conditional",
        "both",
        -5,
        0,
        5,
        5,
        "Bedingt: Mehr gebouncte Karten bei 6-8P, Handgrößen-Draw bleibt strikt von Mehrhand abhängig.",
    ),
    "Propaganda": _companion_entry(
        "neutral",
        "none",
        0,
        0,
        0,
        0,
        "Schützt nur dich, nicht deine Planeswalker; für TAM neutral über 4-8P.",
    ),
    "Glimpse of Nature": _companion_entry(
        "neutral",
        "none",
        0,
        0,
        0,
        0,
        "Skaliert ausschließlich über eigene Kreaturenzauber im eigenen Zug, sitzunabhängig.",
    ),
    "Arid Mesa": _companion_entry(
        "neutral",
        "none",
        0,
        0,
        0,
        0,
        "Fetchland liefert stets genau 1 getyptes Land unabhängig von 4-8 Spielern.",
    ),
    "Canopy Vista": _companion_entry(
        "neutral",
        "none",
        0,
        0,
        0,
        0,
        "Prüft ausschließlich eigene Standardländer beim Eintritt, sitzunabhängig.",
    ),
    "Rejuvenating Springs": _companion_entry(
        "conditional",
        "indirect",
        0,
        0,
        0,
        0,
        "Bedingt: Prüft >=2 aktive Gegner; bei 4-8 Startsitzen zuverlässiger ungetappt als im 1v1.",
    ),
    "Ugin, Eye of the Storms": _companion_entry(
        "neutral",
        "none",
        0,
        0,
        0,
        0,
        "Cast-Trigger wählt jeweils 1 farbiges Ziel pro eigenem Cast unabhängig von der Spielerzahl.",
    ),
    "Teyo, Geometric Tactician": _companion_entry(
        "negative",
        "indirect",
        0,
        0,
        -5,
        -5,
        "Richtungswahl schützt weiter nur vor je einem Nachbarn; Bedrohungsumfang anderer Gegner steigt.",
    ),
    "Killer Service": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Erzeugt genau 1 Food pro Gegnerzahl (3/5/7 bei 4/6/8P) beim Eintritt.",
    ),
    "Soul's Attendant": _companion_entry(
        "positive",
        "direct",
        -5,
        0,
        5,
        5,
        "Lebensgewinn auf jeden gegnerischen Kreatureneintritt wächst mit aktiver Spielerzahl.",
    ),
}


def companion_scaling_for_name(name: str) -> dict[str, object] | None:
    """Return copy of a blind-verified 4-8P rules-companion scaling record, or None."""
    entry = _COMPANION_SCALING_BY_NAME.get(name)
    if entry is None:
        return None
    raw_deltas = entry["deltas"]
    return {
        **entry,
        "deltas": dict(raw_deltas) if isinstance(raw_deltas, Mapping) else {},
    }
