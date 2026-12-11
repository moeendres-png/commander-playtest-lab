"""Exact bounded mana-payment check for one hypothetical TAM scenario (Refs #2278).

This is build analysis, not a rules engine: XMage stays the sole rules
authority. The scenario is fixed before the payment -- selected available
resources, Tam's state, one goal -- and the answer is one of three:
``payable`` (with a witness allocation), ``not_payable`` (only when every
selected resource is fully modelled), or ``unknown`` (missing state or
unmodelled mana modes). Unknown is never zero and never a negative.

Only exact modes from the merged parser (``tam_decision.ManaMode``) plus a
small name-bound registry for the cards whose input/output the parser does
not carry (Interplanar Beacon, Cascading Cataracts, Command Tower bound to
Tam's five-colour identity, Bloom Tender / Faeburrow Elder / Plaza of
Heroes with explicitly given board colours) can prove a payment. Granted
abilities, type/colour changes, amplification, conditional and other
unmodelled modes stay unknown: they can turn a negative into ``unknown``
but never prove a positive. No probabilities, no simulation, no freely
entered costs -- goal costs come from the canonical mana cost string.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Mapping, Sequence
from typing import Literal, NotRequired, TypedDict

from .tam_decision import ManaMode

COLORS = "WUBRG"
Purpose = Literal["cast_tam", "cast_walker", "activation"]
Outcome = Literal["payable", "not_payable", "unknown"]
TamState = Literal["command_zone", "on_board", "on_board_unable"]

# Tam, the Possibility: {1}{G}{U}, activation {W}{U}{B}{R}{G} plus tap.
TAM_COST = "{1}{G}{U}"
TAM_ACTIVATION_COST = "{W}{U}{B}{R}{G}"


class Resource(TypedDict):
    """One selected hypothetical resource; ids must be distinct."""

    id: str
    name: str
    modes: Sequence[ManaMode]
    tapped: NotRequired[bool]
    unable_to_tap: NotRequired[bool]
    # Explicitly assumed colours among permanents (Bloom Tender, Plaza);
    # absent means the board fact is missing, so the mode stays unknown.
    board_colors: NotRequired[Sequence[str]]
    chosen_color: NotRequired[str]


class Payment(TypedDict):
    purpose: Purpose
    generic: int
    pips: dict[str, int]
    legendary: NotRequired[bool]


class WitnessEntry(TypedDict):
    resource: str
    produces: str
    pays: str


class Result(TypedDict):
    outcome: Outcome
    reason: str
    witness: list[WitnessEntry]
    remaining: list[str]


class _Unit(TypedDict):
    owner: str
    source: str
    colors: frozenset[str]  # empty frozenset = colourless {C}
    restriction: str | None


_SYMBOL = re.compile(r"\{([^}]+)\}")


def parse_cost(mana_cost: str) -> Payment | None:
    """Canonical mana cost -> generic + coloured pips; None if unmodelled.

    Hybrid, Phyrexian, X and other symbols are not silently dropped:
    they make the cost unmodelled (``None`` -> unknown), never cheaper.
    """
    generic = 0
    pips: dict[str, int] = {}
    rest = mana_cost.strip()
    if not rest:
        return None
    for symbol in _SYMBOL.findall(rest):
        if symbol.isdigit():
            generic += int(symbol)
        elif symbol in COLORS:
            pips[symbol] = pips.get(symbol, 0) + 1
        elif symbol == "C":
            pips["C"] = pips.get("C", 0) + 1
        else:
            return None
    if _SYMBOL.sub("", rest).strip():
        return None
    return {"purpose": "cast_walker", "generic": generic, "pips": pips}


def _registry_units(resource: Resource) -> list[tuple[list[_Unit], int]] | None:
    """Exact options for name-bound cards; None = no registry entry.

    Each inner list is one activation option (the resource taps once).
    An empty outer list means the card is registered but its board fact
    is missing, so it stays unknown rather than producing nothing.
    """
    name = resource["name"]
    source = name

    def unit(colors: str, restriction: str | None = None) -> _Unit:
        return {
            "owner": resource["id"],
            "source": source,
            "colors": frozenset(colors),
            "restriction": restriction,
        }

    if name in ("Command Tower", "Arcane Signet", "Chromatic Lantern", "Glistening Sphere"):
        # Bound to Tam's colour identity, which is all five colours.
        return [([unit(COLORS)], 0)]
    if name == "Interplanar Beacon":
        # {1}, {T}: two mana of different colours, planeswalker spells
        # only. The {1} input is modelled in _options via paid_inputs.
        # Plus its plain {T}: Add {C} mode, which needs no input.
        return [
            ([unit(a, "planeswalker"), unit(b, "planeswalker")], 1)
            for a, b in itertools.combinations(COLORS, 2)
        ] + [([unit("")], 0)]
    if name == "Gilded Lotus":
        # {T}: Add three mana of any one colour -- exact quantity and
        # same-colour constraint, never three independent wild mana.
        return [([unit(color) for _ in range(3)], 0) for color in COLORS]
    if name == "Delighted Halfling":
        return [([unit("")], 0), ([unit(COLORS, "legendary")], 0)]
    if name in ("Plains", "Island", "Swamp", "Mountain", "Forest",
                "Snow-Covered Plains", "Snow-Covered Island", "Snow-Covered Swamp",
                "Snow-Covered Mountain", "Snow-Covered Forest"):
        color = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}[
            name.removeprefix("Snow-Covered ")
        ]
        return [([unit(color)], 0)]
    if name == "River of Tears":
        # Base mode is exactly {U}; the conditional {B} replacement is
        # unmodelled, so a negative stays unknown (see _options).
        return [([unit("U")], 0)]
    if name == "Cascading Cataracts":
        # {5}, {T}: five mana of any combination of colours.
        return [([unit(COLORS) for _ in range(5)], 5)]
    if name in ("Bloom Tender", "Faeburrow Elder", "Plaza of Heroes"):
        board = resource.get("board_colors")
        if board is None:
            return []
        colors = [c for c in COLORS if c in set(board)]
        if name == "Plaza of Heroes":
            restriction = "legendary"
            # Plaza also has an unrestricted {C} mode; keep both options.
            options = [([unit("".join(colors), restriction)], 0)] if colors else []
            return [*options, ([unit("")], 0)]
        # One mana of each colour among permanents you control.
        return [([unit(c) for c in colors], 0)] if colors else []
    return None


def _options(resource: Resource) -> tuple[list[tuple[list[_Unit], int]], bool]:
    """(activation options with generic input cost, has_unknown_mode)."""
    if resource["name"] == "Mycosynth Lattice":
        # Payment substitution wording must not become a proven
        # conversion here; the card is unmodelled in V1.
        return [], True
    registry = _registry_units(resource)
    if registry is not None:
        if resource["name"] == "River of Tears":
            return registry, True
        # Registry cards may also carry a plain colourless mode the
        # registry already covers (Plaza, Beacon); do not double-count.
        return registry, not registry
    options: list[tuple[list[_Unit], int]] = []
    unknown = False
    for mode in resource["modes"]:
        kind = mode["kind"]
        colors = [c for c in COLORS if c in mode["colors"]]
        restriction = mode.get("restriction")
        if kind in ("free", "cast_only") and colors and mode.get("amount") == 1:
            options.append(
                (
                    [
                        {
                            "owner": resource["id"],
                            "source": resource["name"],
                            "colors": frozenset(colors),
                            "restriction": restriction,
                        }
                    ],
                    0,
                )
            )
        elif kind == "colorless" and mode.get("amount"):
            options.append(
                (
                    [
{
                            "owner": resource["id"],
                            "source": resource["name"],
                            "colors": frozenset(),
                            "restriction": restriction,
                        }
                        for _ in range(int(mode["amount"]))  # type: ignore[arg-type]
                    ],
                    0,
                )
            )
        elif kind == "chosen_on_entry" and resource.get("chosen_color") in COLORS:
            options.append(
                (
                    [
                        {
                            "owner": resource["id"],
                            "source": resource["name"],
                            "colors": frozenset(str(resource["chosen_color"])),
                            "restriction": restriction,
                        }
                    ],
                    0,
                )
            )
        elif kind == "substitution":
            continue  # handled as a payment modifier, produces nothing
        else:
            # Unverified free/cast-only modes: the parser carries
            # colours, not exact quantity (Gilded Lotus adds three of
            # one colour), so they are hints, never payment proof.
            # Paid without registry input, conditional, granted,
            # type/colour change, amplification, board-bound colours,
            # colourless without a literal amount: unmodelled.
            unknown = True
    if not resource["modes"]:
        unknown = True
    return options, unknown


def _substitution_purposes(resources: Sequence[Resource]) -> set[Purpose]:
    """Purposes whose coloured pips may be paid with any colour.

    Oath of Nissa (restriction planeswalker) covers casting planeswalker
    spells; an unrestricted substitution (Chromatic Orrery) covers every
    purpose. The resource must be available (untapped, able to tap).
    """
    purposes: set[Purpose] = set()
    for resource in resources:
        if resource.get("tapped") or resource.get("unable_to_tap"):
            continue
        if resource["name"] == "Mycosynth Lattice":
            continue
        for mode in resource["modes"]:
            if mode["kind"] != "substitution":
                continue
            restriction = mode.get("restriction")
            if restriction is None:
                purposes.update(("cast_tam", "cast_walker", "activation"))
            elif restriction == "planeswalker":
                purposes.add("cast_walker")
            elif restriction == "legendary":
                purposes.add("cast_tam")
    return purposes


def _eligible(unit: _Unit, payment: Payment) -> bool:
    restriction = unit["restriction"]
    if restriction is None:
        return True
    if restriction == "planeswalker":
        return payment["purpose"] == "cast_walker"
    if restriction == "legendary":
        return payment["purpose"] == "cast_tam" or (
            payment["purpose"] == "cast_walker" and bool(payment.get("legendary"))
        )
    return False  # other_spell pays none of these goals


def _assign(
    units: Sequence[_Unit],
    payments: Sequence[Payment],
    generic_inputs: int,
    substitution: set[Purpose],
) -> list[WitnessEntry] | None:
    """Backtracking assignment of distinct units to pips and generic.

    Greedy is not enough (one W-only plus one W/U source for {W}{U}), so
    every pip slot tries every remaining eligible unit. Colourless units
    pay generic and {C} pips, never a coloured pip (unless a substitution
    for that purpose converts the payment).
    """
    slots: list[tuple[Payment | None, str | None]] = []
    for payment in payments:
        for color, count in sorted(payment["pips"].items()):
            slots.extend([(payment, color)] * count)
    # Generic slots after coloured pips; a restricted unit may pay only
    # its own purpose's generic, never another goal's. Paid-mode inputs
    # are unrestricted generic mana (payment None).
    for payment in payments:
        slots.extend([(payment, None)] * payment["generic"])
    slots.extend([(None, None)] * generic_inputs)
    used = [False] * len(units)
    witness: list[WitnessEntry] = []

    def pays_label(payment: Payment | None, color: str | None) -> str:
        if payment is None:
            return "paid-mode input"
        purpose = {
            "cast_tam": "cast Tam",
            "cast_walker": "cast planeswalker",
            "activation": "Tam activation",
        }[payment["purpose"]]
        return f"{purpose} {{{color}}}" if color else f"{purpose} generic"

    def search(slot_index: int) -> bool:
        if slot_index == len(slots):
            return True
        payment, color = slots[slot_index]
        for i, unit in enumerate(units):
            if used[i]:
                continue
            if payment is not None and not _eligible(unit, payment):
                continue
            if color == "C":
                if unit["colors"]:
                    continue
            elif color is not None and color not in unit["colors"]:
                if payment is None or payment["purpose"] not in substitution:
                    continue
            used[i] = True
            witness.append(
                {
                    "resource": unit["source"],
                    "produces": color
                    if color in unit["colors"]
                    else ("".join(sorted(unit["colors"], key=COLORS.index)) or "C"),
                    "pays": pays_label(payment, color),
                }
            )
            if search(slot_index + 1):
                return True
            witness.pop()
            used[i] = False
        return False

    if search(0):
        remaining = [
            f"{unit['source']} {''.join(sorted(unit['colors'], key=COLORS.index)) or 'C'}"
            for i, unit in enumerate(units)
            if not used[i]
        ]
        return witness + [{"resource": "", "produces": "", "pays": r} for r in remaining]
    return None


def check_payment(
    *,
    resources: Sequence[Resource],
    payments: Sequence[Payment],
    tam_state: TamState = "command_zone",
    unknown_effects: bool = False,
) -> Result:
    """One hypothetical scenario: payable / not payable / unknown.

    ``unknown_effects`` records that an unmodelled modifier may change
    costs or restrict sources; then no positive witness is claimed
    unless the scenario explicitly excludes it (the default assumption
    list of the UI does, and says so).
    """
    ids = [r["id"] for r in resources]
    if len(set(ids)) != len(ids):
        return {
            "outcome": "unknown",
            "reason": "duplicate_resource",
            "witness": [],
            "remaining": [],
        }
    if unknown_effects:
        return {
            "outcome": "unknown",
            "reason": "unknown_effects",
            "witness": [],
            "remaining": [],
        }
    purposes = {p["purpose"] for p in payments}
    if "activation" in purposes:
        if tam_state == "command_zone":
            # Casting Tam and activating her in one budget would imply
            # she enters able to tap; the scenario is fixed beforehand.
            return {
                "outcome": "unknown",
                "reason": "tam_not_on_board",
                "witness": [],
                "remaining": [],
            }
        if tam_state == "on_board_unable":
            return {
                "outcome": "not_payable",
                "reason": "tam_unable_to_tap",
                "witness": [],
                "remaining": [],
            }
    available = [r for r in resources if not r.get("tapped") and not r.get("unable_to_tap")]
    substitution = _substitution_purposes(available)
    per_resource: list[list[tuple[list[_Unit], int]]] = []
    has_unknown = False
    for resource in available:
        options, unknown = _options(resource)
        has_unknown = has_unknown or unknown
        # Not using a resource is always an option; a paid mode can
        # never pay its own input because its units only enter the
        # pool together with the input requirement, and assignment
        # consumes distinct units for inputs and goal alike. A paid
        # resource alone therefore cannot bootstrap (M08/M09).
        per_resource.append([([], 0), *options])
    for choice in itertools.product(*per_resource) if per_resource else [()]:
        units: list[_Unit] = []
        inputs = 0
        for produced, paid in choice:
            units.extend(produced)
            inputs += paid
        # A paid mode's own output must not fund its input: require the
        # input to be coverable by other resources' units. Assignment
        # below treats inputs as generic slots; to exclude self-funding
        # we additionally require enough non-self units for the inputs
        # of each paid resource in the chosen combination.
        self_funded = False
        for resource, (produced, paid) in zip(available, choice, strict=True):
            if paid:
                others = [u for u in units if u["owner"] != resource["id"]]
                if len(others) < paid:
                    self_funded = True
        if self_funded:
            continue
        assigned = _assign(units, payments, inputs, substitution)
        if assigned is not None:
            witness = [w for w in assigned if w["resource"]]
            remaining = [w["pays"] for w in assigned if not w["resource"]]
            return {
                "outcome": "payable",
                "reason": "witness",
                "witness": witness,
                "remaining": remaining,
            }
    if has_unknown:
        return {
            "outcome": "unknown",
            "reason": "unmodelled_modes",
            "witness": [],
            "remaining": [],
        }
    return {"outcome": "not_payable", "reason": "exhaustive", "witness": [], "remaining": []}


def scenario_payments(
    *,
    goal: Literal["cast_tam", "cast_walker", "activation", "walker_and_activation"],
    walker_cost: str | None = None,
    walker_legendary: bool = False,
    commander_tax: int = 0,
    tam_state: TamState = "command_zone",
) -> list[Payment] | None:
    """Goal payments from canonical costs; None = unmodelled cost.

    Tam's discount (planeswalker spells cost {1} less while she is on
    the board) reduces generic only, never a coloured pip. Commander
    tax is an explicit nonnegative assumption, never auto-derived.
    """
    if commander_tax < 0:
        return None
    payments: list[Payment] = []
    if goal == "cast_tam":
        cost = parse_cost(TAM_COST)
        assert cost is not None
        payments.append(
            {
                "purpose": "cast_tam",
                "generic": cost["generic"] + commander_tax,
                "pips": cost["pips"],
                "legendary": True,
            }
        )
    if goal in ("cast_walker", "walker_and_activation"):
        if not walker_cost:
            return None
        cost = parse_cost(walker_cost)
        if cost is None:
            return None
        generic = cost["generic"]
        if tam_state in ("on_board", "on_board_unable"):
            generic = max(0, generic - 1)
        payments.append(
            {
                "purpose": "cast_walker",
                "generic": generic,
                "pips": cost["pips"],
                "legendary": walker_legendary,
            }
        )
    if goal in ("activation", "walker_and_activation"):
        cost = parse_cost(TAM_ACTIVATION_COST)
        assert cost is not None
        payments.append({"purpose": "activation", "generic": 0, "pips": cost["pips"]})
    return payments


def check_scenario(
    *,
    resources: Sequence[Resource],
    goal: Literal["cast_tam", "cast_walker", "activation", "walker_and_activation"],
    walker_cost: str | None = None,
    walker_legendary: bool = False,
    commander_tax: int = 0,
    tam_state: TamState = "command_zone",
    unknown_effects: bool = False,
) -> Result:
    payments = scenario_payments(
        goal=goal,
        walker_cost=walker_cost,
        walker_legendary=walker_legendary,
        commander_tax=commander_tax,
        tam_state=tam_state,
    )
    if payments is None:
        return {"outcome": "unknown", "reason": "unmodelled_cost", "witness": [], "remaining": []}
    return check_payment(
        resources=resources, payments=payments, tam_state=tam_state, unknown_effects=unknown_effects
    )


def resource_from_modes(
    resource_id: str,
    name: str,
    modes: Sequence[Mapping[str, object]],
    **state: object,
) -> Resource:
    """Build a Resource from projection mode dicts (UI/API shape)."""
    parsed: list[ManaMode] = []
    for mode in modes:
        entry: ManaMode = {
            "kind": mode["kind"],  # type: ignore[typeddict-item]
            "colors": [str(c) for c in mode.get("colors", [])],  # type: ignore[union-attr]
            "restriction": mode.get("restriction"),  # type: ignore[typeddict-item]
        }
        if isinstance(mode.get("amount"), int):
            entry["amount"] = int(mode["amount"])  # type: ignore[arg-type]
        parsed.append(entry)
    resource: Resource = {"id": resource_id, "name": name, "modes": parsed}
    for key in ("tapped", "unable_to_tap", "board_colors", "chosen_color"):
        if key in state:
            resource[key] = state[key]  # type: ignore[literal-required]
    return resource
