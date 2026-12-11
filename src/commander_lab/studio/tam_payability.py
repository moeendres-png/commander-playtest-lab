"""Exact bounded mana-payment check for one hypothetical TAM scenario (Refs #2278).

This is build analysis, not a rules engine: XMage stays the sole rules
authority. The scenario is fixed before the payment -- selected available
resources, Tam's state, one goal -- and the answer is one of three:
``payable`` (with a witness allocation), ``not_payable`` (only when every
selected resource is fully modelled), or ``unknown`` (missing state or
unmodelled mana modes). Unknown is never zero and never a negative.

Only exact modes from the merged parser (``tam_decision.ManaMode``) plus a
small name-bound registry for the cards whose input/output the parser does
not carry (Interplanar Beacon, Cascading Cataracts, Plaza of Heroes,
Command Tower bound to Tam's five-colour identity, Bloom Tender /
Faeburrow Elder with explicitly given board colours) can prove a payment.
Registered cards with further unmodelled printed modes (Chromatic
Lantern's granted ability, Glistening Sphere's corrupted mode) keep
negatives unknown. Granted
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
# Hard search bounds: an exhausted budget is ``unknown``, never a
# negative and never an unbounded UI freeze (Refs #2278).
MAX_RESOURCES = 32
MAX_SEARCH_NODES = 30_000
MAX_GENERIC = 30
MAX_PIPS = 20
MAX_AMOUNT = 20
MAX_TAX = 20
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
    # Colours among legendary permanents you control (Plaza of Heroes'
    # third mode); absent means that mode stays unknown.
    legendary_colors: NotRequired[Sequence[str]]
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
    if generic > MAX_GENERIC or sum(pips.values()) > MAX_PIPS:
        return None
    return {"purpose": "cast_walker", "generic": generic, "pips": pips}


def _registry_units(
    resource: Resource, land_played: bool | None = None
) -> tuple[list[tuple[list[_Unit], int]], bool] | None:
    """Exact options for name-bound cards; None = no registry entry.

    Returns (options, has_unknown_mode). Each inner list is one
    activation option (the resource taps once). A registered card whose
    further printed modes are not modelled (Chromatic Lantern's granted
    land ability, Glistening Sphere's corrupted mode) reports
    ``has_unknown_mode`` so a negative stays ``unknown`` instead of the
    registry silently suppressing those modes.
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

    if name in ("Command Tower", "Arcane Signet"):
        # Bound to Tam's colour identity, which is all five colours.
        return [([unit(COLORS)], 0)], False
    if name == "Chromatic Lantern":
        # Own {T}: any colour is exact; "Lands you control have
        # '{T}: Add one mana of any color'" is granted production the
        # scenario does not model, so negatives stay unknown.
        return [([unit(COLORS)], 0)], True
    if name == "Glistening Sphere":
        # Base mode is one mana of any colour; the corrupted mode
        # (three mana of any one colour) is unmodelled.
        return [([unit(COLORS)], 0)], True
    if name == "Interplanar Beacon":
        # {1}, {T}: two mana of different colours, planeswalker spells
        # only. The {1} input is modelled via the paid count. Plus its
        # plain {T}: Add {C} mode, which needs no input.
        options = [
            ([unit(a, "planeswalker"), unit(b, "planeswalker")], 1)
            for a, b in itertools.combinations(COLORS, 2)
        ]
        return [*options, ([unit("")], 0)], False
    if name == "Gilded Lotus":
        # {T}: Add three mana of any one colour -- exact quantity and
        # same-colour constraint, never three independent wild mana.
        return [([unit(color) for _ in range(3)], 0) for color in COLORS], False
    if name == "Delighted Halfling":
        return [([unit("")], 0), ([unit(COLORS, "legendary")], 0)], False
    basics = {
        "Plains": "W",
        "Island": "U",
        "Swamp": "B",
        "Mountain": "R",
        "Forest": "G",
    }
    basic_name = name.removeprefix("Snow-Covered ")
    if basic_name in basics:
        return [([unit(basics[basic_name])], 0)], False
    if name == "River of Tears":
        # "{T}: Add {U}. If you played a land this turn, add {B}
        # instead." The replacement is mandatory, so the colour is
        # exact only when the land-play fact is stated; with the fact
        # unknown the resource proves nothing and a negative stays
        # unknown (never a proven {U}).
        if land_played is None:
            return [], True
        return [([unit("B" if land_played else "U")], 0)], False
    if name == "Cascading Cataracts":
        # {T}: Add {C}; and {5}, {T}: five mana of any combination.
        return [([unit("")], 0), ([unit(COLORS) for _ in range(5)], 5)], False
    if name == "Plaza of Heroes":
        # {T}: Add {C}; {T}: one mana of any colour, legendary spells
        # only; {T}: one mana of any colour among legendary
        # permanents you control (unrestricted). The third mode is
        # exact only with the legendary colours stated; without them
        # a negative stays unknown instead of silently dropping it.
        options = [([unit("")], 0), ([unit(COLORS, "legendary")], 0)]
        legendary = resource.get("legendary_colors")
        if legendary is None:
            return options, True
        legendary_str = "".join(c for c in COLORS if c in set(legendary))
        if legendary_str:
            options.append(([unit(legendary_str)], 0))
        return options, False
    if name in ("Bloom Tender", "Faeburrow Elder"):
        board = resource.get("board_colors")
        if board is None:
            return [], True
        # One mana of each colour among permanents you control. The
        # Tender is itself green and the Elder is green and white, so
        # their own colours are always among those colours even when
        # the stated board colours omit them; without that, {G} (and
        # the Elder's {W}) would be a false exhaustive negative.
        own = {"G", "W"} if name == "Faeburrow Elder" else {"G"}
        colors = [c for c in COLORS if c in set(board) | own]
        return [([unit(c) for c in colors], 0)], False
    return None


def _options(
    resource: Resource, land_played: bool | None = None
) -> tuple[list[tuple[list[_Unit], int]], bool]:
    """(activation options with generic input cost, has_unknown_mode)."""
    if resource["name"] == "Mycosynth Lattice":
        # Payment substitution wording must not become a proven
        # conversion here; the card is unmodelled in V1.
        return [], True
    registry = _registry_units(resource, land_played)
    if registry is not None:
        return registry

    def unit(colors: str, restriction: str | None) -> _Unit:
        return {
            "owner": resource["id"],
            "source": resource["name"],
            "colors": frozenset(colors),
            "restriction": restriction,
        }

    options: list[tuple[list[_Unit], int]] = []
    unknown = False
    for mode in resource["modes"]:
        kind = mode["kind"]
        colors = [c for c in COLORS if c in mode["colors"]]
        restriction = mode.get("restriction")
        amount = mode.get("amount")
        if kind in ("free", "cast_only") and colors and amount != 0:
            # The parser sets ``amount`` only for colourless modes, so a
            # real free/cast-only mode carries none. One unit of a
            # listed colour is a conservative under-approximation of
            # any such printed production (a dual land, Gilded Lotus'
            # three of one colour): a witness using it is feasible,
            # and it never invents mana the card cannot make.
            options.append(([unit("".join(colors), restriction)], 0))
        elif kind == "colorless" and amount is not None and 1 <= amount <= MAX_AMOUNT:
            options.append(([unit("", restriction) for _ in range(amount)], 0))
        elif kind == "chosen_on_entry":
            chosen = resource.get("chosen_color")
            if chosen is not None and chosen in COLORS:
                options.append(([unit(chosen, restriction)], 0))
            else:
                unknown = True
        elif kind == "substitution":
            continue  # handled as a payment modifier, produces nothing
        else:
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
    purpose. Substitution is a static ability: a tapped or
    summoning-sick Oath/Orrery still converts the payment, so the tap
    state never gates it (only its own mana production is gated).
    """
    purposes: set[Purpose] = set()
    for resource in resources:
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


class _SearchLimit(Exception):
    """Budget exhausted: the answer is unknown, never a negative."""


def _assign(
    units: Sequence[_Unit],
    payments: Sequence[Payment],
    inputs: Sequence[tuple[str, int]],
    substitution: set[Purpose],
    ranks: Mapping[str, int],
    budget: list[int],
) -> list[WitnessEntry] | None:
    """Backtracking assignment of distinct units to pips and generic.

    Greedy is not enough (one W-only plus one W/U source for {W}{U}), so
    every pip slot tries every remaining eligible unit. Colourless units
    pay generic and {C} pips, never a coloured pip (unless a substitution
    for that purpose converts the payment).

    Paid-mode inputs are slots owned by the paid resource: only
    unrestricted mana may pay them (restricted mana is never washed
    through a paid input), and only from a resource sequenced strictly
    earlier -- an unpaid resource or an earlier paid activation. Two
    paid modes therefore cannot bootstrap each other without seed mana.
    """
    slots: list[tuple[Payment | None, str | None, str | None]] = []
    for payment in payments:
        for color, count in sorted(payment["pips"].items()):
            slots.extend([(payment, color, None)] * count)
    # Generic slots after coloured pips; a restricted unit may pay only
    # its own purpose's generic, never another goal's.
    for payment in payments:
        slots.extend([(payment, None, None)] * payment["generic"])
    for owner, count in inputs:
        slots.extend([(None, None, owner)] * count)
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
        budget[0] -= 1
        if budget[0] < 0:
            raise _SearchLimit
        if slot_index == len(slots):
            return True
        payment, color, input_owner = slots[slot_index]
        tried: set[tuple[frozenset[str], str | None, int]] = set()
        for i, unit in enumerate(units):
            if used[i]:
                continue
            # Identical units are interchangeable at this slot; trying
            # a second one after the first failed proves nothing new.
            signature = (unit["colors"], unit["restriction"], ranks.get(unit["owner"], -1))
            if signature in tried:
                continue
            tried.add(signature)
            if input_owner is not None:
                if unit["restriction"] is not None:
                    continue
                if ranks.get(unit["owner"], -1) >= ranks[input_owner]:
                    continue
            elif payment is not None and not _eligible(unit, payment):
                continue
            if color == "C":
                if unit["colors"]:
                    continue
            elif (
                color is not None
                and color not in unit["colors"]
                and (payment is None or payment["purpose"] not in substitution)
            ):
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
    land_played: bool | None = None,
) -> Result:
    """One hypothetical scenario: payable / not payable / unknown.

    ``land_played`` is the stated land-play fact for River of Tears
    (played a land this turn, not merely put one into play); ``None``
    means the fact is missing and River proves nothing.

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
    if len(available) > MAX_RESOURCES:
        return {
            "outcome": "unknown",
            "reason": "search_limit",
            "witness": [],
            "remaining": [],
        }
    substitution = _substitution_purposes(resources)
    per_resource: list[list[tuple[list[_Unit], int]]] = []
    has_unknown = False
    for resource in available:
        options, unknown = _options(resource, land_played)
        has_unknown = has_unknown or unknown
        # Producing options first so a witness is found before the
        # budget is spent on combinations that use nothing; not using
        # a resource stays an option.
        per_resource.append([*options, ([], 0)])
    budget = [MAX_SEARCH_NODES]
    try:
        for choice in itertools.product(*per_resource) if per_resource else [()]:
            budget[0] -= 1
            if budget[0] < 0:
                raise _SearchLimit
            units: list[_Unit] = []
            inputs: list[tuple[str, int]] = []
            for resource, (produced, paid) in zip(available, choice, strict=True):
                units.extend(produced)
                if paid:
                    inputs.append((resource["id"], paid))
            # Sequence the paid activations: try every order; an input
            # may only be paid by unrestricted mana from an unpaid
            # resource or an earlier paid activation (seed proof).
            paid_owners = [owner for owner, _ in inputs]
            # Lazy permutations, charged against the budget per order:
            # materialising every order first (11 paid modes = 11!
            # tuples) would bypass the bound entirely and freeze
            # before the first assignment is even tried.
            orders = itertools.permutations(paid_owners) if paid_owners else [()]
            for order in orders:
                budget[0] -= 1
                if budget[0] < 0:
                    raise _SearchLimit
                ranks = {owner: index for index, owner in enumerate(order)}
                assigned = _assign(units, payments, inputs, substitution, ranks, budget)
                if assigned is not None:
                    witness = [w for w in assigned if w["resource"]]
                    remaining = [w["pays"] for w in assigned if not w["resource"]]
                    return {
                        "outcome": "payable",
                        "reason": "witness",
                        "witness": witness,
                        "remaining": remaining,
                    }
    except _SearchLimit:
        return {
            "outcome": "unknown",
            "reason": "search_limit",
            "witness": [],
            "remaining": [],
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
    if commander_tax < 0 or commander_tax > MAX_TAX:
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
    land_played: bool | None = None,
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
        resources=resources,
        payments=payments,
        tam_state=tam_state,
        unknown_effects=unknown_effects,
        land_played=land_played,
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
        raw_colors = mode.get("colors")
        colors = (
            [str(c) for c in raw_colors]
            if isinstance(raw_colors, Sequence) and not isinstance(raw_colors, str)
            else []
        )
        entry: ManaMode = {
            "kind": mode["kind"],  # type: ignore[typeddict-item]
            "colors": colors,
            "restriction": mode.get("restriction"),  # type: ignore[typeddict-item]
        }
        amount = mode.get("amount")
        if isinstance(amount, int) and not isinstance(amount, bool):
            entry["amount"] = amount
        parsed.append(entry)
    resource: Resource = {"id": resource_id, "name": name, "modes": parsed}
    tapped = state.get("tapped")
    if isinstance(tapped, bool):
        resource["tapped"] = tapped
    unable = state.get("unable_to_tap")
    if isinstance(unable, bool):
        resource["unable_to_tap"] = unable
    board = state.get("board_colors")
    if isinstance(board, Sequence) and not isinstance(board, str):
        resource["board_colors"] = [str(c) for c in board]
    legendary = state.get("legendary_colors")
    if isinstance(legendary, Sequence) and not isinstance(legendary, str):
        resource["legendary_colors"] = [str(c) for c in legendary]
    chosen = state.get("chosen_color")
    if isinstance(chosen, str):
        resource["chosen_color"] = chosen
    return resource
