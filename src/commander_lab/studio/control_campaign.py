"""Control campaign of a SIMULATE plan: control arms as blocks and a PASS/FAIL_CLOSED gate in
front of the main arms (#1927, phase 2a: backend and CLI).

A *campaign* wraps ordinary experiment plans. The #1528 plan (base B36; negative N36, positive
P27, analytic hypergeometric check; main V38 and V40) is four series and one check, so one
``ExperimentPlan`` (exactly one variant) cannot hold it. A campaign lives beside the experiment
index, in ``games/experiments/campaigns/<campaign_id>/``; the index only reads ``exp-*``
folders, so there is no schema change and no migration:

* ``campaign.json``: written once, before the first control game (SR8: the plan is a file before
  the first game). It holds the blocks, one registered record per member (plan SHA, seeds,
  fingerprints), the detection limits shown before the start and the acknowledgements, and its
  own ``campaign_sha``. A file that does not match its SHA is never trusted (state UNKNOWN).
* ``gate.json``: the mutable state (member experiment ids, released main arms, history).

Members run as normal experiments (``experiments.start_experiment``: start gate #1926, seed
register, own ``plan.json``). Controls have purpose ``control`` (outside the Holm family, their
seeds count as used for later confirmations); main arms are started one by one by
:func:`start_main`, the manual pull gate: it recomputes the gate from the result files at that
moment, refuses unless the gate is PASS (or the gate mode is ``off``) and records the gate
snapshot in the plan record and in the series file of every released main arm. Nothing chains
into a main arm on its own.

Evidence binding: a control covers the main arms only when ``table_hash``, ``pilot_fingerprint``,
``engine_pin`` and the base ``deck_hash`` are equal now (else the control is UNKNOWN, never PASS).
A bridge JAR that differs from the JAR the controls played on blocks the main arms unless the
explicit #1926 style confirmation is given; it is recorded.

Trust limits (read before relying on the files): ``campaign_sha`` and the ``integrity_sha`` of
``gate.json`` (members and released main arms) are integrity checksums against accidents and
casual hand edits and are not a signature: whoever can write the folder can rewrite both. Every member
experiment also carries a marker (campaign id, block id, role) in its plan record, which the
gate reads back, so a gate file cannot lend it another campaign's control. ``_LOCK`` is
per-process only; across processes the exclusive ``release-<block>.lock`` marker file and the
experiment ids keep a main arm from starting twice. A crash between marker and start leaves a
stale marker: check that no start is running and that ``gate.json`` does not list the block as
released, then delete the ``release-<block>.lock`` file by hand (the refusal message says so).

Everything here is ``SIMULATED_RESULT``, tier-list weight 0. Real-engine control runs are
``NOT_RUN`` in the cloud container: this module is tested with fake players and fixtures only,
and the gate can never report PASS from an empty or absent result (``control_stats``).
"""

from __future__ import annotations

import contextlib
import itertools
import json
import os
import re
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final, Literal, NamedTuple, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import card_outcomes, control_stats, experiments, paired_comparison, paired_series
from .deck_series import (
    MAX_FILE_BYTES,
    STATUS_COMPLETED,
    experiments_folder,
    plan_intact,
    plan_record,
    plan_sha,
    read_series_file,
    recorded_campaign,
    series_status,
)
from .decks import revision_rows
from .experiments import ArmRef, ExperimentPlan
from .games import games_folder
from .launch import engine_state
from .start_gate import values_from_resolved
from .store import StudioStore, now_utc
from .table_spec import TableSpec, sha256_of

SCHEMA_CAMPAIGN: Final = "studio-control-campaign-1"
SCHEMA_GATE: Final = "studio-control-gate-1"
SCHEMA_VIEW: Final = "studio-control-gate-view-1"
DATA_CLASS: Final = "SIMULATED_RESULT"
GATE_ON: Final = "hold_main_until_controls_pass"
GATE_OFF: Final = "off"
CAMPAIGN_ID_PATTERN: Final = re.compile(r"^camp-[A-Za-z0-9_-]{1,90}$")
BLOCK_ID_PATTERN: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
JAR_PASS: Final = "PASS"
JAR_FAIL: Final = "FAIL"
JAR_UNKNOWN: Final = "UNKNOWN"
_SEQ = itertools.count(1)
_LOCK = threading.RLock()


class CampaignRefused(ValueError):
    """A campaign cannot be registered or advanced (validation, seeds, drift, state)."""


class GateRefused(RuntimeError):
    """The gate does not allow the main arms (not PASS, or the bridge JAR differs and no
    confirmation was given). Nothing was started or written."""


# -- model ------------------------------------------------------------------------------------


class ControlBlock(BaseModel):
    """One control: ``negative`` (identical arms), ``positive`` (known contrast) or
    ``analytic`` (hypergeometric check of the first hands of its ``sources``)."""

    model_config = ConfigDict(extra="forbid")

    block_id: str
    type: Literal["negative", "positive", "analytic"]
    variant: ArmRef | None = None
    budget_pairs: int | None = Field(
        default=None, ge=paired_comparison.MIN_BUDGET_PAIRS, le=paired_comparison.MAX_BUDGET_PAIRS
    )
    first_seed: int | None = Field(default=None, ge=0, le=2_000_000_000)
    expect_direction: Literal["variant_worse", "variant_better"] | None = None
    contrast_pp: float | None = Field(default=None, gt=0.0, le=100.0)
    acknowledge_below_detection_limit: bool = False
    sources: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> ControlBlock:
        if not BLOCK_ID_PATTERN.fullmatch(self.block_id):
            raise ValueError(f"invalid block id: {self.block_id!r}")
        engine = (self.variant, self.budget_pairs, self.first_seed)
        if self.type == "analytic":
            if (
                any(item is not None for item in engine)
                or self.expect_direction
                or self.contrast_pp
            ):
                raise ValueError("an analytic control has no arm, budget, seed or contrast")
            if not self.sources:
                raise ValueError("an analytic control names its source controls")
            return self
        if any(item is None for item in engine):
            raise ValueError(
                f"control {self.block_id}: variant, budget_pairs and first_seed needed"
            )
        if self.sources:
            raise ValueError("only an analytic control has sources")
        if self.type == "positive":
            if self.expect_direction is None or self.contrast_pp is None:
                raise ValueError(
                    f"positive control {self.block_id}: expect_direction and contrast_pp needed"
                )
        elif self.expect_direction or self.contrast_pp or self.acknowledge_below_detection_limit:
            raise ValueError("a negative control declares no contrast or direction")
        return self


class MainBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_id: str
    variant: ArmRef
    budget_pairs: int = Field(
        ge=paired_comparison.MIN_BUDGET_PAIRS, le=paired_comparison.MAX_BUDGET_PAIRS
    )
    first_seed: int = Field(ge=0, le=2_000_000_000)
    purpose: Literal["exploration", "confirmation"] = "confirmation"
    look_every_pairs: int = Field(default=4, ge=1, le=paired_comparison.MAX_BUDGET_PAIRS)
    threshold_pp: float = Field(default=paired_comparison.DEFAULT_THRESHOLD_PP, ge=-50, le=50)
    significance_level: float = Field(
        default=paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL, gt=0.0, lt=0.5
    )

    @model_validator(mode="after")
    def _check(self) -> MainBlock:
        if not BLOCK_ID_PATTERN.fullmatch(self.block_id):
            raise ValueError(f"invalid block id: {self.block_id!r}")
        return self


class CampaignPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_name: Literal["studio-control-campaign-plan-1"] = Field(
        default="studio-control-campaign-plan-1", alias="schema"
    )
    question: str = Field(min_length=1, max_length=500)
    question_kind: Literal["package", "axis", "single_swap"]
    deck_id: str = Field(min_length=1, max_length=200)
    base: ArmRef
    table: TableSpec
    gate_mode: Literal["hold_main_until_controls_pass", "off"] = GATE_ON
    controls: list[ControlBlock] = Field(min_length=1, max_length=12)
    main: list[MainBlock] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def _check(self) -> CampaignPlan:
        ids = [b.block_id for b in self.controls] + [b.block_id for b in self.main]
        if len(set(ids)) != len(ids):
            raise ValueError("block ids must be unique across controls and main arms")
        engine = {b.block_id for b in self.controls if b.type != "analytic"}
        for block in self.controls:
            for source in block.sources:
                if source not in engine:
                    raise ValueError(
                        f"analytic control {block.block_id}: source {source!r} is not an engine control"
                    )
        if self.gate_mode == GATE_ON and not engine:
            raise ValueError("a gate needs at least one control that plays games")
        return self


def engine_controls(plan: CampaignPlan) -> list[ControlBlock]:
    return [b for b in plan.controls if b.type != "analytic"]


def member_plan(plan: CampaignPlan, block: ControlBlock | MainBlock) -> ExperimentPlan:
    """The ordinary experiment plan of one engine block. Controls play one fixed look
    (``look_every_pairs == budget_pairs``, as the A1 plan of #1528: no alpha spending, no
    early stop)."""
    if isinstance(block, ControlBlock):
        if block.variant is None or block.budget_pairs is None or block.first_seed is None:
            raise CampaignRefused(f"control {block.block_id} plays no games")
        return ExperimentPlan(
            question=f"{plan.question} [control {block.block_id}]",
            question_kind=plan.question_kind,
            deck_id=plan.deck_id,
            base=plan.base,
            variants=[block.variant],
            table=plan.table,
            purpose="control",
            budget_pairs=block.budget_pairs,
            look_every_pairs=block.budget_pairs,
            first_seed=block.first_seed,
        )
    return ExperimentPlan(
        question=f"{plan.question} [main {block.block_id}]",
        question_kind=plan.question_kind,
        deck_id=plan.deck_id,
        base=plan.base,
        variants=[block.variant],
        table=plan.table,
        purpose=block.purpose,
        budget_pairs=block.budget_pairs,
        look_every_pairs=block.look_every_pairs,
        threshold_pp=block.threshold_pp,
        significance_level=block.significance_level,
        first_seed=block.first_seed,
    )


def structure(plan: CampaignPlan) -> dict[str, object]:
    """The structure of a campaign without seeds and store ids: roles, types, budgets, purposes,
    deck relations as declared, gate mode, Holm membership. Used by the 1:1 rebuild test."""
    holm = sorted(b.block_id for b in plan.main if b.purpose == "confirmation")
    return {
        "gate_mode": plan.gate_mode,
        "table_seats": plan.table.seats,
        "controls": [
            {
                "block_id": b.block_id,
                "type": b.type,
                "purpose": None if b.type == "analytic" else "control",
                "budget_pairs": b.budget_pairs,
                "fixed_budget": None if b.type == "analytic" else True,
                "expect_direction": b.expect_direction,
                "sources": list(b.sources),
            }
            for b in plan.controls
        ],
        "main": [
            {"block_id": b.block_id, "purpose": b.purpose, "budget_pairs": b.budget_pairs}
            for b in plan.main
        ],
        "holm_family": holm,
        "shared_main_seed_block": len({b.first_seed for b in plan.main}) == 1,
    }


# -- files ------------------------------------------------------------------------------------


def campaigns_folder(data_folder: str | Path) -> Path:
    return experiments_folder(data_folder) / "campaigns"


def validate_campaign_id(campaign_id: str) -> str:
    if not CAMPAIGN_ID_PATTERN.fullmatch(campaign_id):
        raise ValueError(f"invalid campaign id: {campaign_id!r}")
    return campaign_id


def _dict(value: object) -> dict[str, object]:
    return cast(dict[str, object], value) if isinstance(value, dict) else {}


def _list(value: object) -> list[object]:
    return cast(list[object], value) if isinstance(value, list) else []


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _read(path: Path) -> dict[str, object] | None:
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return raw if isinstance(raw, dict) else None


def _campaign_sha(body: Mapping[str, object]) -> str:
    return sha256_of({"plan": body.get("plan"), "registered": body.get("registered")})


class _Loaded(NamedTuple):
    campaign: dict[str, object]
    plan: CampaignPlan
    gate: dict[str, object]
    folder: Path


def _gate_sha(gate: Mapping[str, object]) -> str:
    """Integrity checksum of what decides the gate: the member links and the released arms."""
    return sha256_of(
        {
            "campaign_sha": gate.get("campaign_sha"),
            "members": gate.get("members"),
            "released": gate.get("released"),
        }
    )


def _load(data_folder: str | Path, campaign_id: str) -> _Loaded:
    """The campaign and its gate file; refuses a file that does not match its SHA."""
    validate_campaign_id(campaign_id)
    folder = campaigns_folder(data_folder) / campaign_id
    campaign = _read(folder / "campaign.json")
    gate = _read(folder / "gate.json")
    if campaign is None or gate is None:
        raise KeyError(campaign_id)
    if campaign.get("schema") != SCHEMA_CAMPAIGN or campaign.get("campaign_id") != campaign_id:
        raise CampaignRefused("campaign.json is not a campaign file of this id")
    sha = _campaign_sha(campaign)
    if campaign.get("campaign_sha") != sha or gate.get("campaign_sha") != sha:
        raise CampaignRefused("campaign.json or gate.json does not match the registered SHA")
    if gate.get("integrity_sha") != _gate_sha(gate):
        raise CampaignRefused(
            "gate.json does not match its integrity checksum (hand-edited members or released arms?)"
        )
    plan = CampaignPlan.model_validate(campaign["plan"])
    return _Loaded(campaign, plan, gate, folder)


def _update_gate(
    loaded: _Loaded, change: Callable[[dict[str, object]], None], event: str
) -> dict[str, object]:
    """Atomic read-modify-write of ``gate.json`` under the campaign lock."""
    with _LOCK:
        fresh = _read(loaded.folder / "gate.json")
        if fresh is None or fresh.get("campaign_sha") != loaded.gate.get("campaign_sha"):
            raise CampaignRefused("gate.json vanished or changed identity")
        change(fresh)
        fresh["integrity_sha"] = _gate_sha(fresh)
        history = _list(fresh.get("history"))
        history.append({"at": now_utc(), "event": event})
        fresh["history"] = history
        experiments._write_json(loaded.folder / "gate.json", fresh)
        return fresh


# -- registration -----------------------------------------------------------------------------


def _seed_range(resolved: Mapping[str, object]) -> tuple[int, int]:
    seeds = _dict(resolved.get("seeds"))
    return int(str(seeds["first"])), int(str(seeds["last"]))


def _detection_limit(plan: CampaignPlan, block: ControlBlock) -> dict[str, object]:
    """What the budget of a positive control can detect, shown before the start (#2041 table)."""
    if block.budget_pairs is None or block.contrast_pp is None:
        raise CampaignRefused(f"control {block.block_id} has no budget or contrast")
    seats_per_seed = len(plan.table.tested_seats())
    cost = _dict(
        paired_series.planned_with_cost_table(
            block.budget_pairs, seats_per_seed, plan.table.seats, target_pp=block.contrast_pp
        ).get("cost_table")
    )
    return {
        "contrast_pp": block.contrast_pp,
        "budget_pairs": block.budget_pairs,
        "budget_detectable_pp_low": cost.get("budget_detectable_pp_low"),
        "budget_detectable_pp_high": cost.get("budget_detectable_pp_high"),
        "pairs_needed_low": cost.get("target_pairs_needed_low"),
        "pairs_needed_high": cost.get("target_pairs_needed_high"),
        "below_detection_limit": bool(cost.get("below_detection_limit")),
        "basis": "planning band (conservative pair sd), a plan and not a measurement",
        "acknowledged": block.acknowledge_below_detection_limit,
    }


def _register_member(
    store: StudioStore, data_path: Path, plan: CampaignPlan, block: ControlBlock | MainBlock
) -> dict[str, object]:
    member = member_plan(plan, block)
    is_control = isinstance(block, ControlBlock)
    resolved = experiments.resolve_plan(store, member, allow_foreign_variant_deck=is_control)
    raw = member.model_dump(by_alias=True, mode="json")
    arms = _list(resolved.get("arms"))
    table = _dict(resolved.get("table"))
    first, last = _seed_range(resolved)
    jar = experiments.current_bridge_sha(data_path)
    return {
        "block_id": block.block_id,
        "role": "control" if is_control else "main",
        "type": block.type if isinstance(block, ControlBlock) else "main",
        "plan_sha": plan_sha(raw, resolved),
        "seeds": {"first": first, "last": last},
        "table_hash": resolved.get("table_hash"),
        "pilot_fingerprint": table.get("pilot_fingerprint"),
        "base_deck_hash": _dict(arms[0]).get("deck_hash") if arms else None,
        "variant_deck_hash": _dict(arms[1]).get("deck_hash") if len(arms) > 1 else None,
        "fingerprints": values_from_resolved(resolved, jar),
    }


def _check_seed_blocks(registered: Sequence[Mapping[str, object]]) -> None:
    """Control blocks are disjoint from each other and from every main block; main blocks may
    share (common random numbers on the same base, as V38/V40 of #1528)."""
    spans = [(str(r["block_id"]), str(r["role"]), _dict(r["seeds"])) for r in registered]
    for (a_id, a_role, a), (b_id, b_role, b) in itertools.combinations(spans, 2):
        if a_role == "main" and b_role == "main":
            continue
        if int(str(a["first"])) <= int(str(b["last"])) and int(str(b["first"])) <= int(
            str(a["last"])
        ):
            raise CampaignRefused(
                f"seed blocks of {a_id} ({a['first']}..{a['last']}) and {b_id} "
                f"({b['first']}..{b['last']}) overlap; controls need disjoint seeds"
            )


def register_campaign(
    store: StudioStore, data_folder: str | Path, plan: CampaignPlan
) -> dict[str, object]:
    """Validate, resolve and write ``campaign.json`` and ``gate.json``; no game is started.

    Refuses: unresolvable arms, a negative control whose copy deck differs from the base
    (``deck_hash``), overlapping seed blocks, a seed overlap that ``check_seed_register`` forbids,
    and a positive control below its detection limit without the recorded acknowledgement
    (the limit is shown in the return value and in ``campaign.json``)."""
    data_path = Path(data_folder).resolve()
    registered: list[dict[str, object]] = []
    limits: dict[str, object] = {}
    blocks: list[ControlBlock | MainBlock] = [*engine_controls(plan), *plan.main]
    for block in blocks:
        entry = _register_member(store, data_path, plan, block)
        registered.append(entry)
        if (
            isinstance(block, ControlBlock)
            and block.type == "negative"
            and (
                entry["variant_deck_hash"] is None
                or entry["variant_deck_hash"] != entry["base_deck_hash"]
            )
        ):
            raise CampaignRefused(
                f"negative control {block.block_id}: the copy deck is not identical to the "
                "base (deck_hash differs)"
            )
        if isinstance(block, ControlBlock) and block.type == "positive":
            limit = _detection_limit(plan, block)
            limits[block.block_id] = limit
            if limit["below_detection_limit"] and not block.acknowledge_below_detection_limit:
                raise CampaignRefused(
                    f"positive control {block.block_id}: {block.budget_pairs} pairs detect about "
                    f"{limit['budget_detectable_pp_low']} to {limit['budget_detectable_pp_high']} pp, "
                    f"the declared contrast is {block.contrast_pp} pp (needs {limit['pairs_needed_low']} "
                    f"to {limit['pairs_needed_high']} pairs); set "
                    "acknowledge_below_detection_limit to start anyway"
                )
        seeds = _dict(entry["seeds"])
        experiments.check_seed_register(
            store,
            plan.deck_id,
            "confirmation"
            if isinstance(block, MainBlock) and block.purpose == "confirmation"
            else "control",
            int(str(seeds["first"])),
            int(str(seeds["last"])),
            data_folder=data_path,
        )
    _check_seed_blocks(registered)
    body: dict[str, object] = {
        "plan": plan.model_dump(by_alias=True, mode="json"),
        "registered": {
            "members": registered,
            "engine_pin": engine_state(data_path).get("pin"),
            "detection_limits": limits,
            "unapplied_criteria": control_stats.unapplied_criteria(),
            "criteria_notes": [control_stats.analytic_method_note()],
        },
    }
    sha = _campaign_sha(body)
    with _LOCK:
        seq = next(_SEQ)
    campaign_id = validate_campaign_id(f"camp-{int(time.time())}-{seq}-{sha[:10]}")
    folder = campaigns_folder(data_path) / campaign_id
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.mkdir(exist_ok=False)
    except OSError as error:
        raise CampaignRefused(f"campaign folder {campaign_id} cannot be created") from error
    record: dict[str, object] = {
        "schema": SCHEMA_CAMPAIGN,
        "data_class": DATA_CLASS,
        "campaign_id": campaign_id,
        "created_at": now_utc(),
        **body,
        "campaign_sha": sha,
    }
    experiments._write_json(folder / "campaign.json", record)
    experiments._write_json(
        folder / "gate.json",
        {
            "schema": SCHEMA_GATE,
            "data_class": DATA_CLASS,
            "campaign_id": campaign_id,
            "campaign_sha": sha,
            "members": {},
            "released": {},
            "integrity_sha": _gate_sha({"campaign_sha": sha, "members": {}, "released": {}}),
            "history": [{"at": now_utc(), "event": "registered"}],
        },
    )
    return {
        "campaign_id": campaign_id,
        "campaign_sha": sha,
        "data_class": DATA_CLASS,
        "gate_mode": plan.gate_mode,
        "members": registered,
        "detection_limits": limits,
        "unapplied_criteria": control_stats.unapplied_criteria(),
        "criteria_notes": [control_stats.analytic_method_note()],
    }


# -- reading the evidence ---------------------------------------------------------------------


class HandSample(NamedTuple):
    """The first dealt hand of the tested seat of one game (None: not readable)."""

    seed: int
    seat: int
    revision_id: str
    hand: tuple[str, ...] | None


class ArmLands(NamedTuple):
    library: int
    lands: int
    land_names: frozenset[str]


HandReader = Callable[[Path, Mapping[str, object]], list[HandSample]]
LandCounter = Callable[[StudioStore, str], ArmLands | None]


def _hands_from_exposures(
    games: Mapping[str, Mapping[str, object]], raw: Mapping[str, object]
) -> list[HandSample]:
    result = _dict(raw.get("result"))
    refs = {"base": _text(raw.get("base_ref")), "variant": _text(raw.get("variant_ref"))}
    out: list[HandSample] = []
    for item in _list(result.get("pairs")):
        pair = _dict(item)
        seed, seat = pair.get("seed"), pair.get("seat")
        if not isinstance(seed, int) or not isinstance(seat, int):
            continue
        for arm, key in (("base", "base_game_id"), ("variant", "variant_game_id")):
            revision = refs[arm]
            if revision is None:
                continue
            game_id = pair.get(key)
            game = games.get(game_id) if isinstance(game_id, str) else None
            hand: tuple[str, ...] | None = None
            if game is not None:
                for row in _list(game.get("seats")):
                    seat_row = _dict(row)
                    first_hand = seat_row.get("first_dealt_hand")
                    if (
                        seat_row.get("seat") == seat
                        and isinstance(first_hand, list)
                        and all(isinstance(card, str) for card in first_hand)
                    ):
                        hand = tuple(first_hand)
            out.append(HandSample(seed, seat, revision, hand))
    return out


def default_hand_reader(data_folder: Path, raw: Mapping[str, object]) -> list[HandSample]:
    """First dealt hands of the tested seat for every pair of a stored paired series, read from
    the game logs by game id; a game without a log or a hand gives ``hand=None``."""
    report = card_outcomes.load_exposures(games_folder(data_folder))
    games = {g["game_id"]: g for g in report["exposures"] if isinstance(g.get("game_id"), str)}
    return _hands_from_exposures(games, raw)


def default_land_counter(store: StudioStore, revision_id: str) -> ArmLands | None:
    """Library size and land count of a revision from its resolved cards (never from input)."""
    try:
        rows = revision_rows(store, revision_id)
    except KeyError:
        return None
    library, lands = 0, 0
    names: set[str] = set()
    for row in rows:
        if row["zone"] != "main":
            continue
        quantity = int(row["quantity"])
        library += quantity
        if "Land" in str(row["type_line"] or "").split(" // ")[0]:
            lands += quantity
            names.add(str(row["engine_name"] or row["oracle_name"]))
    return ArmLands(library, lands, frozenset(names))


def _deck_hash(store: StudioStore, revision_id: str) -> str | None:
    row = store.connection.execute(
        "SELECT deck_hash FROM deck_revision WHERE revision_id = ?", (revision_id,)
    ).fetchone()
    return None if row is None else str(row[0])


class _Context(NamedTuple):
    store: StudioStore
    data_path: Path
    loaded: _Loaded
    current: dict[str, object] | None  # values of the setup a main arm would start on now
    jar_now: str | None


def _current_binding(
    store: StudioStore, data_path: Path, plan: CampaignPlan
) -> dict[str, object] | None:
    """The binding values of the setup a main arm would start on now; None if unresolvable."""
    try:
        resolved = experiments.resolve_plan(store, member_plan(plan, plan.main[0]))
    except (KeyError, ValueError, OSError):
        return None
    arms = _list(resolved.get("arms"))
    return {
        "table_hash": resolved.get("table_hash"),
        "pilot_fingerprint": _dict(resolved.get("table")).get("pilot_fingerprint"),
        "engine_pin": engine_state(data_path).get("pin"),
        "base_deck_hash": _dict(arms[0]).get("deck_hash") if arms else None,
    }


_BINDING_FIELDS: Final = ("table_hash", "pilot_fingerprint", "engine_pin", "base_deck_hash")


def _mismatches(have: Mapping[str, object], now: Mapping[str, object] | None) -> list[str]:
    if now is None:
        return list(_BINDING_FIELDS)
    return [
        f
        for f in _BINDING_FIELDS
        if _text(have.get(f)) is None or _text(have.get(f)) != _text(now.get(f))
    ]


def _live_status(series_id: str) -> str | None:
    job = paired_series.paired_series_manager.get_job(series_id)
    return None if job is None else str(job.status)


class _Engine(NamedTuple):
    view: dict[str, object]
    raw: dict[str, object] | None


def _engine_control(ctx: _Context, block: ControlBlock) -> _Engine:
    registered = next(
        (
            _dict(m)
            for m in _list(_dict(ctx.loaded.campaign["registered"]).get("members"))
            if _dict(m).get("block_id") == block.block_id
        ),
        {},
    )
    members = _dict(ctx.loaded.gate.get("members"))
    exp_id = _text(members.get(block.block_id))
    view: dict[str, object] = {
        "block_id": block.block_id,
        "type": block.type,
        "experiment_id": exp_id,
        "series_id": None,
        "plan_sha": registered.get("plan_sha"),
        "state": control_stats.PENDING,
        "reason": "not started",
        "details": {},
        "binding_mismatch": [],
        "bridge_jar_sha256": None,
    }

    def done(state: str, reason: str, raw: dict[str, object] | None = None) -> _Engine:
        view["state"], view["reason"] = state, reason
        return _Engine(view, raw)

    if exp_id is None:
        return done(control_stats.PENDING, "not started")
    record = plan_record(ctx.data_path, exp_id)
    if (
        record is None
        or record.get("plan_sha") != registered.get("plan_sha")
        or record.get("plan_sha")
        != plan_sha(_dict(record.get("plan")), _dict(record.get("resolved")))
    ):
        return done(control_stats.NOT_RUN, "plan file missing or not the registered plan")
    marker = recorded_campaign(record) or {}
    if (
        marker.get("campaign_id") != ctx.loaded.campaign["campaign_id"]
        or marker.get("campaign_sha") != ctx.loaded.campaign["campaign_sha"]
        or marker.get("block_id") != block.block_id
        or marker.get("role") != "control"
    ):
        return done(
            control_stats.NOT_RUN,
            "the experiment belongs to another campaign or block (marker mismatch)",
        )
    run = _read(experiments_folder(ctx.data_path) / exp_id / "run.json")
    series_id = _text(run.get("series_id")) if run else None
    if series_id is None:
        return done(control_stats.NOT_RUN, "no series was started for this control")
    view["series_id"] = series_id
    live = _live_status(series_id)
    if live in ("pending", "running"):
        return done(control_stats.RUNNING, f"series {live}")
    raw = read_series_file(games_folder(ctx.data_path) / f"{series_id}.paired.json")
    if raw is None:
        return done(control_stats.NOT_RUN, "no result file")
    if raw.get("status") in ("pending", "running"):
        return done(control_stats.RUNNING, f"series {raw.get('status')}")
    if not plan_intact(record, raw):
        return done(control_stats.NOT_RUN, "the series does not belong to the registered plan")
    status = series_status(raw)
    if status != STATUS_COMPLETED:
        return done(
            control_stats.NOT_RUN, f"series is {status}: not a completed fixed-budget result"
        )
    result = _dict(raw.get("result"))
    view["bridge_jar_sha256"] = _text(raw.get("bridge_jar_sha256"))
    if result.get("pairs_completed") != block.budget_pairs:
        return done(
            control_stats.UNKNOWN,
            f"pairs_completed {result.get('pairs_completed')} differs from the planned "
            f"{block.budget_pairs}",
            raw,
        )
    if block.type == "negative":
        verdict = control_stats.negative_verdict(result)
    else:
        verdict = control_stats.positive_verdict(result, block.expect_direction or "")
    state, reason = str(verdict["state"]), str(verdict["reason"])
    view["details"] = verdict["details"]
    have = {
        "table_hash": _dict(record.get("resolved")).get("table_hash"),
        "pilot_fingerprint": _dict(_dict(record.get("resolved")).get("table")).get(
            "pilot_fingerprint"
        ),
        "engine_pin": _dict(record.get("provenance")).get("engine_pin"),
        "base_deck_hash": _dict(_list(_dict(record.get("resolved")).get("arms"))[0]).get(
            "deck_hash"
        )
        if _list(_dict(record.get("resolved")).get("arms"))
        else None,
    }
    wrong = _mismatches(have, ctx.current)
    view["binding_mismatch"] = wrong
    if state == control_stats.PASS and wrong:
        state = control_stats.UNKNOWN
        reason = "control does not cover this setup (changed: " + ", ".join(wrong) + ")"
    return done(state, reason, raw)


def _analytic_control(
    ctx: _Context,
    block: ControlBlock,
    engines: Mapping[str, _Engine],
    reader: HandReader,
    counter: LandCounter,
) -> dict[str, object]:
    view: dict[str, object] = {
        "block_id": block.block_id,
        "type": "analytic",
        "experiment_id": None,
        "state": control_stats.UNKNOWN,
        "reason": "",
        "details": {"arms": [], "alpha_source": control_stats.ANALYTIC_ALPHA_SOURCE},
    }
    source_states = {s: str(engines[s].view["state"]) for s in block.sources}
    if any(st in (control_stats.PENDING, control_stats.RUNNING) for st in source_states.values()):
        view["state"], view["reason"] = control_stats.PENDING, "waiting for the source controls"
        return view
    if control_stats.NOT_RUN in source_states.values():
        view["state"], view["reason"] = control_stats.NOT_RUN, "a source control has no result"
        return view
    by_hash: dict[str, dict[tuple[int, int], tuple[str, ...] | None]] = {}
    revision_of: dict[str, str] = {}
    for source in block.sources:
        raw = engines[source].raw
        if raw is None:
            view["state"], view["reason"] = control_stats.NOT_RUN, f"{source}: no result"
            return view
        for sample in reader(ctx.data_path, raw):
            digest = _deck_hash(ctx.store, sample.revision_id)
            if digest is None:
                continue
            revision_of.setdefault(digest, sample.revision_id)
            by_hash.setdefault(digest, {})[(sample.seed, sample.seat)] = sample.hand
    expected: dict[str, str] = {}  # registered deck hash -> the source control that named it
    for source in block.sources:
        registered = _member(ctx.loaded, source)
        for key in ("base_deck_hash", "variant_deck_hash"):
            digest = _text(registered.get(key))
            if digest is not None:
                expected.setdefault(digest, source)
    arms: list[dict[str, object]] = []
    states: list[str] = []
    for digest in sorted(expected):
        if digest not in by_hash:  # a registered deck without a single hand is not skipped
            states.append(control_stats.UNKNOWN)
            arms.append(
                {
                    "deck_hash": digest,
                    "revision_id": None,
                    "hands_total": 0,
                    "hands_usable": 0,
                    "state": control_stats.UNKNOWN,
                    "reason": f"no first dealt hand of the registered deck {digest[:12]} "
                    f"(named by {expected[digest]})",
                    "details": {},
                }
            )
            continue
        revision = revision_of[digest]
        deck = counter(ctx.store, revision)
        hands = by_hash[digest]
        usable = [h for h in hands.values() if h is not None and len(h) == control_stats.HAND_SIZE]
        counts = [sum(1 for name in h if name in deck.land_names) for h in usable] if deck else []
        verdict = control_stats.analytic_verdict(
            land_counts=counts,
            library=None if deck is None else deck.library,
            lands=None if deck is None else deck.lands,
        )
        states.append(str(verdict["state"]))
        arms.append(
            {
                "deck_hash": digest,
                "revision_id": revision,
                "hands_total": len(hands),
                "hands_usable": len(usable),
                **verdict,
            }
        )
    details = _dict(view["details"])
    details["arms"] = arms
    details["ignored_deck_hashes"] = sorted(set(by_hash) - set(expected))
    view["state"] = control_stats.fold_arms(states)
    if view["state"] == control_stats.PASS:
        view["reason"] = "every registered arm agrees with the exact law"
    elif not arms:
        view["reason"] = "no registered deck to check"
    elif view["state"] == control_stats.FAIL:
        view["reason"] = "an arm contradicts the exact law"
    else:
        view["reason"] = "; ".join(
            str(a["reason"]) for a in arms if a["state"] != control_stats.PASS
        )
    return view


def _jar_check(ctx: _Context, engines: Mapping[str, _Engine]) -> dict[str, object]:
    played = {
        str(e.view["bridge_jar_sha256"]) if e.view["bridge_jar_sha256"] else None
        for e in engines.values()
        if e.raw is not None
    }
    if not played or None in played or ctx.jar_now is None:
        status = JAR_UNKNOWN
    elif played == {ctx.jar_now}:
        status = JAR_PASS
    else:
        status = JAR_FAIL
    return {
        "status": status,
        "controls_played_on": sorted(p for p in played if p),
        "now": ctx.jar_now,
    }


def evaluate_gate(
    store: StudioStore,
    data_folder: str | Path,
    campaign_id: str,
    *,
    hand_reader: HandReader | None = None,
    land_counter: LandCounter | None = None,
) -> dict[str, object]:
    """The gate computed from the files now. Read-only: it writes nothing. Whatever cannot
    be read or compared is UNKNOWN or NOT_RUN, never PASS."""
    data_path = Path(data_folder).resolve()
    try:
        loaded = _load(data_path, campaign_id)
    except CampaignRefused as error:
        return {
            "schema": SCHEMA_VIEW,
            "data_class": DATA_CLASS,
            "campaign_id": campaign_id,
            **control_stats.fold_gate({}),
            "reasons": [f"campaign files not trusted: {error}"],
            "controls": [],
            "main": [],
            "jar": {"status": JAR_UNKNOWN},
            "unapplied_criteria": control_stats.unapplied_criteria(),
            "criteria_notes": [control_stats.analytic_method_note()],
        }
    plan = loaded.plan
    ctx = _Context(
        store,
        data_path,
        loaded,
        _current_binding(store, data_path, plan),
        experiments.current_bridge_sha(data_path),
    )
    engines = {b.block_id: _engine_control(ctx, b) for b in engine_controls(plan)}
    cached_games: dict[str, Mapping[str, object]] | None = None

    def _cached_hand_reader(folder: Path, raw: Mapping[str, object]) -> list[HandSample]:
        nonlocal cached_games
        if cached_games is None:
            report = card_outcomes.load_exposures(games_folder(folder))
            cached_games = {
                g["game_id"]: g for g in report["exposures"] if isinstance(g.get("game_id"), str)
            }
        return _hands_from_exposures(cached_games, raw)

    active_hand_reader = hand_reader or _cached_hand_reader
    views: list[dict[str, object]] = []
    for block in plan.controls:
        if block.type == "analytic":
            views.append(
                _analytic_control(
                    ctx,
                    block,
                    engines,
                    active_hand_reader,
                    land_counter or default_land_counter,
                )
            )
        else:
            views.append(engines[block.block_id].view)
    gate_on = plan.gate_mode == GATE_ON
    fold = control_stats.fold_gate(
        {str(v["block_id"]): str(v["state"]) for v in views}, gate_on=gate_on
    )
    released = _dict(loaded.gate.get("released"))
    return {
        "schema": SCHEMA_VIEW,
        "data_class": DATA_CLASS,
        "campaign_id": campaign_id,
        "campaign_sha": loaded.campaign["campaign_sha"],
        "gate_mode": plan.gate_mode,
        **fold,
        "controls": views,
        "jar": _jar_check(ctx, engines),
        "main": [
            {
                "block_id": b.block_id,
                "state": "RELEASED"
                if b.block_id in released
                else ("HELD" if fold["blocking"] else "READY"),
                "experiment_id": _dict(released.get(b.block_id)).get("experiment_id"),
            }
            for b in plan.main
        ],
        "unapplied_criteria": control_stats.unapplied_criteria(),
        "criteria_notes": [control_stats.analytic_method_note()],
        "alpha_note": control_stats.ANALYTIC_ALPHA_SOURCE,
    }


# -- running ----------------------------------------------------------------------------------


def member_series_id(data_folder: str | Path, campaign_id: str, block_id: str) -> str | None:
    """The series id of a started member (control or released main arm), None if none yet."""
    data_path = Path(data_folder).resolve()
    loaded = _load(data_path, campaign_id)
    exp_id = _text(_dict(loaded.gate.get("members")).get(block_id)) or _text(
        _dict(_dict(loaded.gate.get("released")).get(block_id)).get("experiment_id")
    )
    if exp_id is None:
        return None
    run = _read(experiments_folder(data_path) / exp_id / "run.json")
    return _text(run.get("series_id")) if run else None


def _member(loaded: _Loaded, block_id: str) -> dict[str, object]:
    for item in _list(_dict(loaded.campaign["registered"]).get("members")):
        if _dict(item).get("block_id") == block_id:
            return _dict(item)
    raise CampaignRefused(f"block {block_id} is not registered")


def _marker(
    loaded: _Loaded, block_id: str, role: str, extra: Mapping[str, object]
) -> dict[str, object]:
    return {
        "campaign_id": loaded.campaign["campaign_id"],
        "campaign_sha": loaded.campaign["campaign_sha"],
        "block_id": block_id,
        "role": role,
        **extra,
    }


def _check_not_drifted(
    store: StudioStore,
    data_path: Path,
    plan: CampaignPlan,
    block: ControlBlock | MainBlock,
    registered: Mapping[str, object],
) -> ExperimentPlan:
    member = member_plan(plan, block)
    resolved = experiments.resolve_plan(
        store, member, allow_foreign_variant_deck=isinstance(block, ControlBlock)
    )
    now = plan_sha(member.model_dump(by_alias=True, mode="json"), resolved)
    if now != registered.get("plan_sha"):
        raise CampaignRefused(
            f"{block.block_id}: the resolved plan changed since registration (deck, table, "
            "pilot or stop rule); register a new campaign"
        )
    return member


def start_next_control(
    store: StudioStore,
    data_folder: str | Path,
    campaign_id: str,
    *,
    start_series: experiments.SeriesStarter | None = None,
) -> str | None:
    """Start the next engine control that has not started, one at a time. Returns its block id,
    or None when every engine control has started. Refuses while a control runs or after one
    closed the gate (FAIL_CLOSED stops the plan; nothing continues silently)."""
    data_path = Path(data_folder).resolve()
    with _LOCK:
        loaded = _load(data_path, campaign_id)
        view = evaluate_gate(store, data_path, campaign_id)
        states = {
            str(c["block_id"]): str(c["state"])
            for c in cast(list[dict[str, object]], view["controls"])
        }
        if control_stats.PENDING not in states.values():
            return None
        if view["state"] == control_stats.FAIL_CLOSED:
            raise GateRefused(
                "the gate is FAIL_CLOSED: " + "; ".join(cast(list[str], view["reasons"]))
            )
        engine_ids = [b.block_id for b in engine_controls(loaded.plan)]
        unsettled = [
            f"{b}: {states[b]}"
            for b in engine_ids
            if states.get(b) in (control_stats.NOT_RUN, control_stats.UNKNOWN)
        ]
        if unsettled:
            raise CampaignRefused(
                "a started control has no usable result (" + "; ".join(unsettled) + "); "
                "later controls do not start on top of it"
            )
        if control_stats.RUNNING in states.values():
            raise CampaignRefused("a control is still running; controls run one at a time")
        for block in engine_controls(loaded.plan):
            if states.get(block.block_id) != control_stats.PENDING:
                continue
            registered = _member(loaded, block.block_id)
            member = _check_not_drifted(store, data_path, loaded.plan, block, registered)
            started = experiments.start_experiment(
                store,
                data_path,
                member,
                start_series=start_series,
                expected=cast(dict[str, str | None], registered["fingerprints"]),
                campaign=_marker(loaded, block.block_id, "control", {"type": block.type}),
            )
            exp_id = str(started["experiment_id"])

            def link(
                gate: dict[str, object], key: str = block.block_id, value: str = exp_id
            ) -> None:
                _dict(gate["members"])[key] = value

            _update_gate(loaded, link, f"control {block.block_id} started")
            return block.block_id
    return None


def start_main(
    store: StudioStore,
    data_folder: str | Path,
    campaign_id: str,
    *,
    block_ids: Sequence[str] | None = None,
    start_series: experiments.SeriesStarter | None = None,
    confirm_jar_deviation: bool = False,
    hand_reader: HandReader | None = None,
    land_counter: LandCounter | None = None,
) -> list[dict[str, object]]:
    """The manual pull gate: recompute the gate now and start the main arms only when it allows.

    Refuses (``GateRefused``) unless the gate is PASS, or the mode is ``off``. A bridge JAR that
    differs from the one the controls played on blocks too, unless ``confirm_jar_deviation``
    (the #1926 pattern): the confirmation is recorded in the plan record, the series file and
    ``gate.json``. Each main arm starts at most once (an exclusive release marker file)."""
    if block_ids is not None and len(set(block_ids)) != len(block_ids):
        raise CampaignRefused("a main block is named more than once; nothing was started")
    data_path = Path(data_folder).resolve()
    with _LOCK:
        loaded = _load(data_path, campaign_id)
        view = evaluate_gate(
            store, data_path, campaign_id, hand_reader=hand_reader, land_counter=land_counter
        )
        gate_on = loaded.plan.gate_mode == GATE_ON
        if view["blocking"]:
            raise GateRefused(
                f"gate {view['state']}: main arms not started ("
                + "; ".join(cast(list[str], view["reasons"]))
                + ")"
            )
        jar = _dict(view["jar"])
        jar_deviation = gate_on and jar["status"] != JAR_PASS
        if jar_deviation and not confirm_jar_deviation:
            raise GateRefused(
                f"bridge JAR check is {jar['status']} (controls played on "
                f"{jar.get('controls_played_on')}, now {jar.get('now')}); "
                "confirm the deviation explicitly to start"
            )
        released = _dict(loaded.gate.get("released"))
        wanted = (
            list(block_ids)
            if block_ids is not None
            else [b.block_id for b in loaded.plan.main if b.block_id not in released]
        )
        known = {b.block_id: b for b in loaded.plan.main}
        for name in wanted:
            if name not in known:
                raise CampaignRefused(f"{name} is not a main block of this campaign")
            if name in released:
                raise CampaignRefused(f"{name} was already released")
        if not wanted:
            raise CampaignRefused("every main arm was already released")
        snapshot = {
            "state": view["state"],
            "evaluated_at": now_utc(),
            "controls": {
                str(c["block_id"]): {
                    "state": c["state"],
                    "experiment_id": c.get("experiment_id"),
                    "plan_sha": c.get("plan_sha"),
                }
                for c in cast(list[dict[str, object]], view["controls"])
            },
            "gate_mode": loaded.plan.gate_mode,
            "jar": jar,
            "jar_deviation_confirmed": jar_deviation and confirm_jar_deviation,
            "confirm_flag_given": confirm_jar_deviation,
            "unapplied_criteria": control_stats.unapplied_criteria(),
            "criteria_notes": [control_stats.analytic_method_note()],
        }
        out: list[dict[str, object]] = []
        for name in wanted:
            block = known[name]
            registered = _member(loaded, name)
            member = _check_not_drifted(store, data_path, loaded.plan, block, registered)
            lock = loaded.folder / f"release-{name}.lock"
            try:
                handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError as error:
                raise CampaignRefused(
                    f"{name} is being released by another process, or a crash left its release "
                    f"marker behind. The lock of this module is per-process: if no start is "
                    f"running and gate.json does not list {name} as released, delete "
                    f"{lock.name} by hand and try again"
                ) from error
            os.close(handle)
            try:
                started = experiments.start_experiment(
                    store,
                    data_path,
                    member,
                    start_series=start_series,
                    expected=cast(dict[str, str | None], registered["fingerprints"]),
                    confirm_fingerprint_deviation=confirm_jar_deviation,
                    campaign=_marker(loaded, name, "main", {"gate_snapshot": snapshot}),
                )
            except BaseException:
                with contextlib.suppress(OSError):
                    lock.unlink()
                raise

            def release(
                gate: dict[str, object], key: str = name, result: dict[str, object] = started
            ) -> None:
                _dict(gate["released"])[key] = {
                    "experiment_id": result["experiment_id"],
                    "series_id": result["series_id"],
                    "released_at": now_utc(),
                    "gate_snapshot": snapshot,
                }

            _update_gate(loaded, release, f"main {name} released")
            out.append(started)
        return out


def campaign_status(
    store: StudioStore,
    data_folder: str | Path,
    campaign_id: str,
    *,
    hand_reader: HandReader | None = None,
    land_counter: LandCounter | None = None,
) -> dict[str, object]:
    """The report of a campaign: gate view, registered blocks and detection limits, history.
    Controls and main arms in one place (one audit trail); read-only."""
    view = evaluate_gate(
        store, data_folder, campaign_id, hand_reader=hand_reader, land_counter=land_counter
    )
    try:
        loaded = _load(Path(data_folder).resolve(), campaign_id)
    except CampaignRefused:
        return view
    registered = _dict(loaded.campaign["registered"])
    return {
        **view,
        "question": loaded.plan.question,
        "registered_members": registered.get("members"),
        "detection_limits": registered.get("detection_limits"),
        "history": loaded.gate.get("history"),
        "structure": structure(loaded.plan),
    }
