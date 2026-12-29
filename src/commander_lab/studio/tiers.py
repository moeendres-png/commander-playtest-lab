"""Model parameters of the counted spread ("Verbreitung (gezählt)") of one deck universe.

The spread itself is ``hits`` of ``denominator`` decks with its origin (``universe_view.py``); it
measures how often a card is played in the chosen decks, never how strong it is. Since Q1-b5
(#1680, decision E2) it has no level letters any more: the only scale with letters on the tier
page is the strength index S to D. What stays here is the one parameter the spread is read with:
``min_universe``, the smallest denominator whose share is still shown (a smaller universe is
"unbekannt", never 0). It is the only owner-set value a universe profile carries. ``MODEL_VERSION``
is reported with every answer so a figure can be checked.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

#: Version of the counted-spread model: the parameters of ``TierParams`` and the reason codes.
#: Bump it whenever either changes; views cite it next to the threshold they show.
MODEL_VERSION = "counted-spread-2"


class TierParamsDict(TypedDict):
    """The serialized form of ``TierParams``."""

    min_universe: int


@dataclass(frozen=True)
class TierParams:
    """Parameters of the counted spread. ``min_universe`` is the one value a universe
    profile may set."""

    min_universe: int = 30

    def __post_init__(self) -> None:
        if self.min_universe < 1:
            raise ValueError("tier parameter min_universe must be at least 1")

    def to_dict(self) -> TierParamsDict:
        return {"min_universe": self.min_universe}


def spread_reason(share: float | None, denominator: int, params: TierParams) -> str:
    """The mechanical reason code of one counted share; never a level letter. A denominator
    below ``min_universe`` and a missing share are unknown (the view shows no share)."""
    if denominator < params.min_universe:
        return "UNIVERSE_TOO_SMALL"
    if share is None:
        return "DENOMINATOR_MISSING"
    return "SHARE_COUNTED"
