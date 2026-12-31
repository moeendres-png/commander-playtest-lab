"""The table setting shared by SIMULATE and PLAY (``TableSpec``, B2, #1658).

One versioned JSON object says who sits at the table and how the games are seated: the number
of seats, the opponents (repository precons or any Studio deck state, E15 Q6), how opponents are
chosen, which seats the tested deck takes and the pilot profile. Its SHA-256 (``table_hash``,
over canonical JSON) is written into every plan and result. This module is the only place the
table is defined; the pool (S1) and PLAY (P1) build on it.

Rules: the seat count is checked against the released SIMULATE maximum (``launch.MAX_RELEASED_SEATS``,
today eight, #1672; PLAY has its own lock ``launch.MAX_RELEASED_PLAY_SEATS``); an unknown deck is an error,
never replaced; there is no ``seed_step`` (consecutive seeds, so the starting seat
``seed % seats`` rotates). Opponent rotation and draw are part of the model but not yet run:
asking for them is an explicit error until the follow-up package.
"""

from __future__ import annotations

import hashlib
import json
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .launch import MAX_SEATS, MIN_SEATS, validate_released_seat_count

SCHEMA: Final = "studio-table-spec-1"
DEFAULT_STYLE = 0.5
STRENGTH: Final = "near_optimal_heuristic"
#: Opponent modes of the model; only ``fixed`` runs in B2a (#1658, comment of the builder).
OPPONENT_MODES = ("fixed", "rotation", "draw")
RUNNABLE_OPPONENT_MODES = ("fixed",)
#: Wall-clock limit of one pool game per seat count (S1, #1660; extended to 5-8 seats): a game in
#: flight this long with no answer is given up as ``TimeLimit``. Two to four seats keep 1,800 s;
#: five to eight seats scale conservatively by +900 s per additional seat up to 5,400 s at 8 seats.
GAME_WALL_LIMIT_SECONDS: Final[dict[int, float]] = {
    2: 1800.0,
    3: 1800.0,
    4: 1800.0,
    5: 2700.0,
    6: 3600.0,
    7: 4500.0,
    8: 5400.0,
}


def game_wall_limit_seconds(seats: int) -> float:
    """The wall-clock limit of one game at a table of ``seats`` seats."""
    limit = GAME_WALL_LIMIT_SECONDS.get(int(seats))
    if limit is None:
        raise ValueError(
            f"keine Wandzeit-Grenze für {seats} Sitze festgelegt (unterstützt: 2 bis 8 Sitze)"
        )
    return limit


class PilotProfile(BaseModel):
    """The pilot of every seat; the fingerprint is filled in when a plan is resolved."""

    model_config = ConfigDict(extra="forbid")

    style: float = Field(default=DEFAULT_STYLE, ge=0.0, le=1.0)
    strength: Literal["near_optimal_heuristic"] = STRENGTH


class TableSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_name: Literal["studio-table-spec-1"] = Field(default=SCHEMA, alias="schema")
    seats: int = Field(ge=MIN_SEATS, le=MAX_SEATS)
    opponent_mode: Literal["fixed", "rotation", "draw"] = "fixed"
    #: ``fixed``: the opponents in seat order after the tested deck (precon id or deck state).
    opponents: list[str] = Field(default_factory=list, max_length=MAX_SEATS - 1)
    #: ``rotation``: several fixed tables, balanced per block (modelled, not yet run).
    opponent_tables: list[list[str]] | None = None
    #: ``draw``: opponents drawn from this pool with ``draw_seed`` (modelled, not yet run).
    draw_pool: list[str] | None = None
    draw_seed: int | None = None
    #: ``rotate``: the tested deck takes every seat in turn; ``fixed``: seat 0 only.
    seat_policy: Literal["rotate", "fixed"] = "rotate"
    pilot: PilotProfile = Field(default_factory=PilotProfile)

    @field_validator("draw_seed", mode="before")
    @classmethod
    def _reject_bool_draw_seed(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("draw_seed muss eine Ganzzahl sein, kein Wahrheitswert")
        return value

    @model_validator(mode="after")
    def _check(self) -> TableSpec:
        validate_released_seat_count(self.seats - 1)
        needed = self.seats - 1
        if self.opponent_mode == "fixed":
            if (
                self.opponent_tables is not None
                or self.draw_pool is not None
                or self.draw_seed is not None
            ):
                raise ValueError(
                    "Modus 'fixed' erlaubt keine Angaben zu opponent_tables, "
                    "draw_pool oder draw_seed"
                )
            if len(self.opponents) != needed:
                raise ValueError(
                    f"ein Tisch mit {self.seats} Sitzen braucht {needed} Gegner, "
                    f"angegeben sind {len(self.opponents)}"
                )
            cleaned = [o.strip() for o in self.opponents]
            if any(not o for o in cleaned):
                raise ValueError("leere Gegner-Kennung")
            if len(set(cleaned)) != len(cleaned):
                raise ValueError("Gegner-Decks dürfen nicht doppelt vorkommen")
        elif self.opponent_mode == "rotation":
            if self.opponents or self.draw_pool is not None or self.draw_seed is not None:
                raise ValueError(
                    "Modus 'rotation' erlaubt keine Angaben zu opponents, draw_pool oder draw_seed"
                )
            if not self.opponent_tables:
                raise ValueError(
                    "Modus 'rotation' braucht mindestens einen Tisch in opponent_tables"
                )
            for idx, table in enumerate(self.opponent_tables):
                if len(table) != needed:
                    raise ValueError(
                        f"Tisch {idx + 1} in opponent_tables braucht {needed} Gegner, "
                        f"angegeben sind {len(table)}"
                    )
                cleaned = [o.strip() for o in table]
                if any(not o for o in cleaned):
                    raise ValueError(f"leere Gegner-Kennung in opponent_tables[{idx}]")
                if len(set(cleaned)) != len(cleaned):
                    raise ValueError(
                        f"Gegner-Decks in opponent_tables[{idx}] dürfen nicht doppelt vorkommen"
                    )
        elif self.opponent_mode == "draw":
            if self.opponents or self.opponent_tables is not None:
                raise ValueError(
                    "Modus 'draw' erlaubt keine Angaben zu opponents oder opponent_tables"
                )
            if not self.draw_pool:
                raise ValueError("Modus 'draw' braucht einen nicht-leeren draw_pool")
            cleaned = [o.strip() for o in self.draw_pool]
            if any(not o for o in cleaned):
                raise ValueError("leere Gegner-Kennung im draw_pool")
            if len(set(cleaned)) != len(cleaned):
                raise ValueError("Gegner-Decks im draw_pool dürfen nicht doppelt vorkommen")
            if len(cleaned) < needed:
                raise ValueError(
                    f"draw_pool braucht mindestens {needed} Gegner für {self.seats} Sitze, "
                    f"angegeben sind {len(cleaned)}"
                )
            if self.draw_seed is None:
                raise ValueError("Modus 'draw' braucht einen gültigen ganzzahligen draw_seed")
        return self

    def ensure_runnable(self) -> None:
        """Refuse what the model holds but B2a cannot play yet (explicit, never a fallback)."""
        if self.opponent_mode not in RUNNABLE_OPPONENT_MODES:
            raise ValueError(
                f"Gegner-Modus {self.opponent_mode!r} ist modelliert, aber noch nicht umgesetzt "
                "(Folgepaket zu #1658); heute läuft nur 'fixed'"
            )
        if self.pilot.style != DEFAULT_STYLE:
            raise ValueError(
                f"gepaarte Serien spielen heute mit Stil {DEFAULT_STYLE}; ein anderer Stil ist "
                "noch nicht umgesetzt"
            )

    def game_wall_limit_seconds(self) -> float:
        """A method, not a field: the table hash of existing tables stays as it is."""
        return game_wall_limit_seconds(self.seats)

    def tested_seats(self) -> list[int]:
        return list(range(self.seats)) if self.seat_policy == "rotate" else [0]

    def canonical(self) -> dict[str, object]:
        return self.model_dump(by_alias=True, mode="json")


def canonical_json(value: object) -> bytes:
    """The one serialization every hash of B2 is taken over."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


def sha256_of(value: object) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def table_hash(resolved_table: dict[str, object]) -> str:
    """SHA-256 of a resolved table (the spec with deck hashes and pilot fingerprint)."""
    return sha256_of(resolved_table)
