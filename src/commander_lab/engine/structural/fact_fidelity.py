from __future__ import annotations

import re

from commander_lab.models import Color

_SIMPLE_COLOR_SYMBOL = re.compile(r"\{([WUBRG])\}")


def simple_color_requirements(mana_cost: str | None) -> dict[Color, int]:
    """Count only unambiguous W/U/B/R/G pips.

    Hybrid, Phyrexian, variable and alternative costs are intentionally not collapsed into
    false exact requirements. Their decision use is handled by the mechanics-fidelity gate.
    """

    if not mana_cost:
        return {}
    counts: dict[Color, int] = {}
    for symbol in _SIMPLE_COLOR_SYMBOL.findall(mana_cost.upper()):
        color = Color(symbol)
        counts[color] = counts.get(color, 0) + 1
    return counts
