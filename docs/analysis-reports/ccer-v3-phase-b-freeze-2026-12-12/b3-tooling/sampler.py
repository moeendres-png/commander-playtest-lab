#!/usr/bin/env python3
"""CCER Phase B, Lane B3: deterministic sampling / blinding tooling.

Contract sizes (per commander/context, frozen by the lane assignment):
    rule controls 24, method pilot 48, calibration 120, holdout 120,
    pairs 60 (partition of the 120 holdout items, B1 v3 W10),
    retest exactly 12 (subset of calibration, B1 v3).

Design rules enforced here, fail-closed (HoldError, never a silent
fallback, never a seed change, never a quota quietly filled from
another cell):

* Global oracle_id disjointness: across stages AND across
  contexts/commanders (the 815 TAM/Chulane overlap ids can be drawn
  at most once in total), plus a burned/exclusion set.
* Context key (commander, bracket B3 only, pod_size 6 only (B1 v3
  reference seat; other seats UNKNOWN), strategy+version,
  snapshot) on every artifact; contexts are never pooled.  A draw
  covers exactly the contexts listed in the config; seats not listed
  are NOT covered (UNKNOWN), the tooling never labels them covered.
* Stratification: primary role (7 values incl. rest class) for every
  stage; cross-cutting flags (weak/new/rare, booleans only, definitions
  are freeze inputs) via minimum quotas + deterministic in-cell repair;
  holdout additionally by delta_class with exact class totals.
  The sampler only ever sees delta_class, never a delta value.
* Deterministic HMAC-SHA256 hash-rank draw; stage seeds derived from a
  custodian secret + frame hash + contract hash (commitments only in
  the output).  Replacement lists = remaining ranked cards of the same
  cell after removing everything drawn/burned, frozen order.
* Replacement only before the first rating of a stage, same cell,
  preserving disjointness, the burned/exclusion set and flag quotas
  (checked against the sealed frame/config, HOLD + unmutated result
  if no candidate preserves them); calibration replacement is
  forbidden because pairs/retest
  are seed-derived commitments (see apply_replacement docstring).
* Blinding helpers: pseudonymous item_ids, package allowlist +
  deny-scan, hash-chained access log, stage state machine guard.

No real card data is read or produced by the synthetic test path.
Production use is BLOCKED until freeze B0-B4 is closed; this module
contains no rating, no H/delta computation and no production output.
Stdlib only, Python >= 3.12.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

DOMAIN = "ccer-b3/v2"
ROLES = ("lands", "ramp", "protection", "removal", "engines", "finishers", "other")
FLAGS = ("weak", "new", "rare_mechanic")
DELTA_CLASSES = ("DELTA_UNKNOWN", "DELTA_ZERO", "DELTA_POS", "DELTA_NEG")
STAGE_SIZES = {"rule": 24, "method": 48, "calibration": 120, "holdout": 120}
# Draw order protects the sealed holdout first, then calibration.
DRAW_ORDER = ("holdout", "calibration", "method", "rule")
PAIRS_N = 60
RETEST_N = 12
HOLDOUT_DELTA_TOTALS = {"DELTA_UNKNOWN": 30, "DELTA_ZERO": 42,
                        "DELTA_POS": 24, "DELTA_NEG": 24}


class HoldError(RuntimeError):
    """Fail-closed HOLD: stop, report, never heal silently."""


# ---------------------------------------------------------------- hashes
def canonical(obj: Any) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_obj(obj: Any) -> str:
    return sha256_hex(canonical(obj))


def _hmac_hex(key: bytes, *parts: str) -> str:
    msg = "|".join((DOMAIN, *parts)).encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_ITEM_ID = re.compile(r"^[0-9a-f]{16}$")


def _strict_int(value: Any, what: str) -> int:
    # bool is an int subclass and float/str coercion hides type errors
    # in frozen inputs; both are HOLD, never silently converted.
    if type(value) is not int:
        raise HoldError(f"{what} must be an int, got {type(value).__name__}: HOLD")
    return value


def _strict_str(value: Any, what: str, *, allow_empty: bool = False) -> str:
    if type(value) is not str or (not allow_empty and not value.strip()):
        raise HoldError(f"{what} must be a non-empty string: HOLD")
    return value


def _strict_dict(value: Any, what: str, allowed: set[str]) -> dict[str, Any]:
    if type(value) is not dict:
        raise HoldError(f"{what} must be an object: HOLD")
    extra = set(value) - allowed
    if extra:
        raise HoldError(f"{what} has non-allowlisted fields {sorted(extra)}: HOLD")
    return value


# ---------------------------------------------------------------- inputs
@dataclass(frozen=True)
class Card:
    oracle_id: str
    card_digest: str
    primary_role: str
    flags: tuple[bool, bool, bool]  # weak, new, rare_mechanic
    delta_class: str

    def flag(self, name: str) -> bool:
        return self.flags[FLAGS.index(name)]


@dataclass(frozen=True)
class Context:
    commander: str
    bracket: str
    pod_size: int
    strategy_id: str
    strategy_version: str
    snapshot_id: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "_key",
            "|".join(
                [
                    self.commander,
                    self.bracket,
                    f"{self.pod_size}P",
                    f"{self.strategy_id}@{self.strategy_version}",
                    self.snapshot_id,
                ]
            ),
        )

    @property
    def key(self) -> str:
        return self._key  # type: ignore[attr-defined]

    def as_dict(self) -> dict[str, Any]:
        return {
            "commander": self.commander,
            "bracket": self.bracket,
            "pod_size": self.pod_size,
            "strategy_id": self.strategy_id,
            "strategy_version": self.strategy_version,
            "snapshot_id": self.snapshot_id,
        }


CONTEXT_FIELDS = {
    "commander",
    "bracket",
    "pod_size",
    "strategy_id",
    "strategy_version",
    "snapshot_id",
}
CARD_FIELDS = {"oracle_id", "card_digest", "primary_role", "flags", "delta_class"}


def parse_context(raw: dict[str, Any]) -> Context:
    _strict_dict(raw, "context", CONTEXT_FIELDS)
    missing = CONTEXT_FIELDS - set(raw)
    if missing:
        raise HoldError(f"context missing fields {sorted(missing)}: HOLD")
    ctx = Context(
        commander=_strict_str(raw["commander"], "commander"),
        bracket=_strict_str(raw["bracket"], "bracket"),
        pod_size=_strict_int(raw["pod_size"], "pod_size"),
        strategy_id=_strict_str(raw["strategy_id"], "strategy_id"),
        strategy_version=_strict_str(raw["strategy_version"], "strategy_version"),
        snapshot_id=_strict_str(raw["snapshot_id"], "snapshot_id"),
    )
    if ctx.pod_size != 6:
        raise HoldError(f"pod_size {ctx.pod_size} != 6: HOLD (B1 v3 "
                        "reference seat only; other seats UNKNOWN)")
    if ctx.bracket != "B3":
        raise HoldError(f"bracket {ctx.bracket!r} != 'B3': HOLD (B1 v3)")
    return ctx


def parse_card(raw: dict[str, Any]) -> Card:
    # Allowlist: the sampler must never receive delta/H/usage/price/owner.
    _strict_dict(raw, "frame card", CARD_FIELDS)
    missing = CARD_FIELDS - set(raw)
    if missing:
        raise HoldError(f"frame card missing fields {sorted(missing)}: HOLD")
    flags_raw = _strict_dict(raw["flags"], "flags", set(FLAGS))
    if set(flags_raw) != set(FLAGS):
        raise HoldError(
            f"flags must name exactly {list(FLAGS)}, got {sorted(flags_raw)}: HOLD"
        )
    for name in FLAGS:
        if type(flags_raw[name]) is not bool:
            raise HoldError(f"flag {name} must be a bool: HOLD")
    card = Card(
        oracle_id=_strict_str(raw["oracle_id"], "oracle_id"),
        card_digest=_strict_str(raw["card_digest"], "card_digest"),
        primary_role=_strict_str(raw["primary_role"], "primary_role"),
        flags=tuple(flags_raw[f] for f in FLAGS),  # type: ignore[assignment]
        delta_class=_strict_str(raw["delta_class"], "delta_class"),
    )
    if card.primary_role not in ROLES:
        raise HoldError(f"unknown primary_role {card.primary_role!r}: HOLD")
    if card.delta_class not in DELTA_CLASSES:
        raise HoldError(
            f"delta_class {card.delta_class!r} invalid/missing: HOLD "
            "(DELTA_UNKNOWN is a value, a missing classification is an error)"
        )
    if not _HEX64.match(card.card_digest):
        raise HoldError("card_digest is not a SHA-256 hex digest: HOLD")
    return card


@dataclass
class Frame:
    contexts: list[Context]
    cards: dict[str, list[Card]]  # context key -> cards

    _frame_hash: str = field(default="", repr=False)

    @property
    def frame_hash(self) -> str:
        if self._frame_hash:
            return self._frame_hash
        # Globally sorted rows: the hash must not depend on the order
        # contexts (or cards) happen to be listed in the frame file.
        # Draw order is a separate, explicit config value.
        rows = sorted(
            [
                ctx.key,
                c.oracle_id,
                c.card_digest,
                c.primary_role,
                list(c.flags),
                c.delta_class,
            ]
            for ctx in self.contexts
            for c in self.cards[ctx.key]
        )
        self._frame_hash = hash_obj(rows)
        return self._frame_hash

    def overlap_report(self) -> dict[str, Any]:
        sets = {
            ctx.key: {c.oracle_id for c in self.cards[ctx.key]} for ctx in self.contexts
        }
        # Canonical key order: the report is part of the sealed
        # result, so neither the pair key nor frame_n may depend on
        # the order contexts happen to be listed in the frame file
        # (same rule as frame_hash above).  Pair keys are built from
        # sorted((a, b)) explicitly, not from iteration order.
        keys = sorted(sets)
        pair = {}
        for i, a in enumerate(keys):
            for b in keys[i + 1 :]:
                lo, hi = sorted((a, b))
                pair[f"{lo} ∩ {hi}"] = len(sets[a] & sets[b])
        union = set().union(*sets.values()) if sets else set()
        return {
            "frame_n": {k: len(sets[k]) for k in keys},
            "pairwise_overlap": pair,
            "union_n": len(union),
        }


def parse_frame(raw: dict[str, Any]) -> Frame:
    _strict_dict(raw, "frame", {"contexts"})
    entries = raw.get("contexts")
    if type(entries) is not list or not entries:
        raise HoldError("frame contexts must be a non-empty list: HOLD")
    contexts, cards = [], {}
    digest_by_id: dict[str, str] = {}
    for entry in entries:
        _strict_dict(entry, "frame context entry", {"context", "cards"})
        if set(entry) != {"context", "cards"}:
            raise HoldError("frame context entry needs context+cards: HOLD")
        ctx = parse_context(entry["context"])
        if ctx.key in cards:
            raise HoldError(f"duplicate context {ctx.key}: HOLD")
        if type(entry["cards"]) is not list or not entry["cards"]:
            raise HoldError(f"context {ctx.key} cards must be a non-empty list: HOLD")
        parsed = [parse_card(c) for c in entry["cards"]]
        ids = [c.oracle_id for c in parsed]
        if len(ids) != len(set(ids)):
            raise HoldError(f"duplicate oracle_id inside context {ctx.key}: HOLD")
        for card in parsed:
            # Same oracle_id in two contexts is the overlap pool; the
            # card facts digest must agree, role/flags/delta may be
            # context-bound and differ.
            known = digest_by_id.setdefault(card.oracle_id, card.card_digest)
            if known != card.card_digest:
                raise HoldError(
                    f"card_digest mismatch for {card.oracle_id} across contexts: HOLD"
                )
        contexts.append(ctx)
        cards[ctx.key] = parsed
    return Frame(contexts, cards)


# ---------------------------------------------------------------- config
@dataclass
class Config:
    contract_hash: str
    retest_n: int
    role_minimums: dict[str, int]  # stage -> min per named role (not "other")
    flag_minimums: dict[str, dict[str, int]]  # stage -> flag -> min
    holdout_delta_totals: dict[str, int]  # exact, sums to 120
    holdout_role_minimum: int
    burned_oracle_ids: tuple[str, ...] = ()
    context_order: tuple[str, ...] = ()  # commander keys in draw order

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_hash": self.contract_hash,
            "retest_n": self.retest_n,
            "role_minimums": self.role_minimums,
            "flag_minimums": self.flag_minimums,
            "holdout_delta_totals": self.holdout_delta_totals,
            "holdout_role_minimum": self.holdout_role_minimum,
            "burned_oracle_ids": sorted(self.burned_oracle_ids),
            "context_order": list(self.context_order),
            "stage_sizes": STAGE_SIZES,
            "pairs_n": PAIRS_N,
        }

    @property
    def config_hash(self) -> str:
        return hash_obj(self.as_dict())


CONFIG_FIELDS = {
    "contract_hash",
    "retest_n",
    "role_minimums",
    "flag_minimums",
    "holdout_delta_totals",
    "holdout_role_minimum",
    "burned_oracle_ids",
    "context_order",
    "stage_sizes",
    "pairs_n",
}
CONFIG_REQUIRED = {
    "contract_hash",
    "retest_n",
    "role_minimums",
    "flag_minimums",
    "holdout_delta_totals",
}


def parse_config(raw: dict[str, Any]) -> Config:
    _strict_dict(raw, "config", CONFIG_FIELDS)
    missing = CONFIG_REQUIRED - set(raw)
    if missing:
        raise HoldError(f"config missing fields {sorted(missing)}: HOLD")
    # Stage sizes are contract values, not free parameters.
    if "stage_sizes" in raw:
        sizes = _strict_dict(raw["stage_sizes"], "stage_sizes", set(STAGE_SIZES))
        sizes = {k: _strict_int(v, f"stage_sizes.{k}") for k, v in sizes.items()}
        if sizes != STAGE_SIZES:
            raise HoldError(
                f"stage_sizes {sizes} != contract {STAGE_SIZES}: HOLD "
                "(size change needs an amendment, not a config edit)"
            )
    if "pairs_n" in raw and _strict_int(raw["pairs_n"], "pairs_n") != PAIRS_N:
        raise HoldError("pairs_n != 60: HOLD (amendment required)")
    contract_hash = _strict_str(raw["contract_hash"], "contract_hash")
    role_raw = _strict_dict(raw["role_minimums"], "role_minimums", set(STAGE_SIZES))
    if set(role_raw) != set(STAGE_SIZES):
        raise HoldError("role_minimums must name all 4 stages: HOLD")
    role_minimums = {
        stage: _strict_int(role_raw[stage], f"role_minimums.{stage}")
        for stage in STAGE_SIZES
    }
    flag_raw = _strict_dict(raw["flag_minimums"], "flag_minimums", set(STAGE_SIZES))
    if set(flag_raw) != set(STAGE_SIZES):
        raise HoldError("flag_minimums must name all 4 stages: HOLD")
    flag_minimums: dict[str, dict[str, int]] = {}
    for stage in STAGE_SIZES:
        per_flag = _strict_dict(flag_raw[stage], f"flag_minimums.{stage}", set(FLAGS))
        if set(per_flag) != set(FLAGS):
            raise HoldError(f"flag_minimums.{stage} must name all flags: HOLD")
        flag_minimums[stage] = {
            f: _strict_int(per_flag[f], f"flag_minimums.{stage}.{f}") for f in FLAGS
        }
    delta_raw = _strict_dict(
        raw["holdout_delta_totals"], "holdout_delta_totals", set(DELTA_CLASSES)
    )
    if set(delta_raw) != set(DELTA_CLASSES):
        raise HoldError("holdout_delta_totals must name all 4 delta classes: HOLD")
    burned_raw = raw.get("burned_oracle_ids", [])
    order_raw = raw.get("context_order", [])
    for name, value in (
        ("burned_oracle_ids", burned_raw),
        ("context_order", order_raw),
    ):
        if type(value) is not list:
            raise HoldError(f"{name} must be a list: HOLD")
        for item in value:
            _strict_str(item, f"{name} entry")
        if len(value) != len(set(value)):
            raise HoldError(f"{name} has duplicates: HOLD")
    cfg = Config(
        contract_hash=contract_hash,
        retest_n=_strict_int(raw["retest_n"], "retest_n"),
        role_minimums=role_minimums,
        flag_minimums=flag_minimums,
        holdout_delta_totals={
            k: _strict_int(delta_raw[k], f"holdout_delta_totals.{k}")
            for k in DELTA_CLASSES
        },
        holdout_role_minimum=_strict_int(
            raw.get("holdout_role_minimum", 0), "holdout_role_minimum"
        ),
        burned_oracle_ids=tuple(burned_raw),
        context_order=tuple(order_raw),
    )
    if cfg.retest_n != RETEST_N:
        raise HoldError(f"retest_n {cfg.retest_n} != {RETEST_N}: HOLD "
                        "(B1 v3 exact, amendment required)")
    if cfg.holdout_delta_totals != HOLDOUT_DELTA_TOTALS:
        raise HoldError(f"holdout_delta_totals {cfg.holdout_delta_totals} "
                        f"!= contract {HOLDOUT_DELTA_TOTALS}: HOLD")
    if any(v < 0 for v in cfg.holdout_delta_totals.values()):
        raise HoldError("negative delta quota: HOLD")
    named_roles = len(ROLES) - 1  # minimum applies per named role, not "other"
    for stage, size in STAGE_SIZES.items():
        minimum = cfg.role_minimums[stage]
        if minimum < 0 or named_roles * minimum > size:
            raise HoldError(
                f"role_minimums.{stage}={minimum} infeasible for n={size}: HOLD"
            )
        for flag, need in cfg.flag_minimums[stage].items():
            if need < 0 or need > size:
                raise HoldError(
                    f"flag_minimums.{stage}.{flag}={need} outside 0..{size}: HOLD"
                )
    if cfg.holdout_role_minimum < 0 or (
        named_roles * cfg.holdout_role_minimum > STAGE_SIZES["holdout"]
    ):
        raise HoldError("holdout_role_minimum infeasible for n=120: HOLD")
    return cfg


# ---------------------------------------------------------------- allocation
def allocate(
    n: int, weights: dict[str, int], minimums: dict[str, int], caps: dict[str, int]
) -> dict[str, int]:
    """Deterministic allocation: minimums first, rest proportional to
    weights (largest remainder, tie-break key ascending), capped at
    caps with redistribution.  Exact sum n or HoldError."""
    _strict_int(n, "allocation n")
    if n < 0:
        raise HoldError("allocation n negative: HOLD")
    for name, mapping in (
        ("weights", weights),
        ("minimums", minimums),
        ("caps", caps),
    ):
        if type(mapping) is not dict:
            raise HoldError(f"allocation {name} must be an object: HOLD")
        for k, v in mapping.items():
            _strict_str(k, f"allocation {name} key")
            if _strict_int(v, f"allocation {name}.{k}") < 0:
                raise HoldError(f"allocation {name}.{k} negative: HOLD")
    if set(caps) != set(weights) or not set(minimums) <= set(weights):
        raise HoldError("allocation weights/minimums/caps keys disagree: HOLD")
    keys = sorted(weights)
    if sum(caps[k] for k in keys) < n:
        raise HoldError(f"allocation infeasible: caps sum {sum(caps.values())} < n={n}")
    alloc = {k: 0 for k in keys}
    for k in keys:
        # A minimum above its cap is infeasible, never silently capped
        # down to the cap (that would redefine the quota).
        if minimums.get(k, 0) > caps[k]:
            raise HoldError(
                f"allocation minimum {minimums[k]} > cap {caps[k]} for {k}: HOLD"
            )
        alloc[k] = minimums.get(k, 0)
    if sum(alloc.values()) > n:
        raise HoldError(f"minimums sum {sum(alloc.values())} > n={n}: HOLD")
    while sum(alloc.values()) < n:
        remaining = n - sum(alloc.values())
        open_keys = [k for k in keys if alloc[k] < caps[k]]
        if not open_keys:
            raise HoldError("allocation infeasible after caps: HOLD")
        total_w = sum(max(weights[k], 0) for k in open_keys)
        if total_w == 0:
            # No proportional signal left: fill in key order, deterministically.
            for k in open_keys:
                take = min(remaining, caps[k] - alloc[k])
                alloc[k] += take
                remaining -= take
                if remaining == 0:
                    break
            break
        quotas = {k: remaining * max(weights[k], 0) / total_w for k in open_keys}
        floors = {k: min(int(quotas[k]), caps[k] - alloc[k]) for k in open_keys}
        for k in open_keys:
            alloc[k] += floors[k]
        leftover = n - sum(alloc.values())
        # Largest remainder, tie-break key ascending; one each per pass.
        order = sorted(open_keys, key=lambda k: (-(quotas[k] - int(quotas[k])), k))
        progressed = True
        while leftover > 0 and progressed:
            progressed = False
            for k in order:
                if leftover == 0:
                    break
                if alloc[k] < caps[k]:
                    alloc[k] += 1
                    leftover -= 1
                    progressed = True
        if leftover > 0 and not progressed:
            raise HoldError("allocation stuck at caps: HOLD")
        # Loop again only if caps truncated the proportional step.
        if sum(alloc.values()) == n:
            break
    return alloc


# ---------------------------------------------------------------- draw
@dataclass
class CellDraw:
    cell_id: str
    quota: int
    drawn: list[str] = field(default_factory=list)  # oracle_ids, rank order
    replacements: list[str] = field(default_factory=list)  # frozen order
    # Available cell population at draw time (after exclusions from
    # earlier stages/contexts): denominator of the nominal inclusion
    # probability quota / available_n stored in the sealed result.
    available_n: int = 0

    @property
    def inclusion_probability(self) -> float:
        return self.quota / self.available_n if self.available_n else 0.0


@dataclass
class StageDraw:
    context_key: str
    stage: str
    cells: dict[str, CellDraw]
    flag_repairs: list[dict[str, str]] = field(default_factory=list)

    @property
    def drawn_ids(self) -> list[str]:
        return [oid for cell in self.cells.values() for oid in cell.drawn]

    @property
    def list_hash(self) -> str:
        return hash_obj(
            {
                "context": self.context_key,
                "stage": self.stage,
                "cells": {
                    cid: {"drawn": c.drawn, "replacements": c.replacements}
                    for cid, c in sorted(self.cells.items())
                },
            }
        )


class Sampler:
    def __init__(self, frame: Frame, config: Config, custodian_secret: bytes):
        if type(custodian_secret) is not bytes:
            raise HoldError("custodian secret must be bytes: HOLD")
        if len(custodian_secret) < 16:
            raise HoldError("custodian secret too short (<16 bytes): HOLD")
        self.frame, self.config, self._secret = frame, config, custodian_secret
        self.excluded: set[str] = set(config.burned_oracle_ids)
        self.draws: dict[tuple[str, str], StageDraw] = {}
        self._ran = False
        self._seed_cache: dict[tuple[str, str], bytes] = {}

    # -- seeds: commitments are public, seeds stay with the custodian.
    def stage_seed(self, context_key: str, stage: str) -> bytes:
        cache_key = (context_key, stage)
        if cache_key not in self._seed_cache:
            material = _hmac_hex(
                self._secret,
                self.frame.frame_hash,
                self.config.contract_hash,
                context_key,
                stage,
            )
            self._seed_cache[cache_key] = bytes.fromhex(material)
        return self._seed_cache[cache_key]

    def seed_commitments(self) -> dict[str, str]:
        return {
            f"{ctx.key}|{stage}": sha256_hex(self.stage_seed(ctx.key, stage))
            for ctx in self.frame.contexts
            for stage in (*DRAW_ORDER, "pairs", "retest", "order")
        }

    def _ranked(
        self, ctx: Context, stage: str, cell_id: str, pool: list[Card]
    ) -> list[Card]:
        seed = self.stage_seed(ctx.key, stage)
        return sorted(
            pool,
            key=lambda c: (
                _hmac_hex(seed, ctx.key, stage, cell_id, c.oracle_id),
                c.oracle_id,
            ),
        )

    def _cell_plan(
        self, ctx: Context, stage: str, available: list[Card]
    ) -> dict[str, int]:
        """cell_id -> quota.  Holdout cells are role x delta_class with
        exact delta-class totals; other stages are role cells."""
        n = STAGE_SIZES[stage]
        if stage == "holdout":
            plan: dict[str, int] = {}
            for dclass in DELTA_CLASSES:
                total = self.config.holdout_delta_totals[dclass]
                pool = [c for c in available if c.delta_class == dclass]
                if len(pool) < total:
                    raise HoldError(
                        f"{ctx.key} holdout {dclass}: frame offers {len(pool)} "
                        f"available, quota {total}: HOLD (no filling from "
                        "another delta class)"
                    )
                weights = {
                    r: sum(1 for c in pool if c.primary_role == r) for r in ROLES
                }
                alloc = allocate(total, weights, {}, weights)
                for role, quota in alloc.items():
                    if quota:
                        plan[f"{role}|{dclass}"] = quota
            return plan
        weights = {r: sum(1 for c in available if c.primary_role == r) for r in ROLES}
        minimums = {
            r: (self.config.role_minimums[stage] if r != "other" else 0) for r in ROLES
        }
        return {r: q for r, q in allocate(n, weights, minimums, weights).items() if q}

    def _cell_pool(self, stage: str, cell_id: str, available: list[Card]) -> list[Card]:
        if stage == "holdout":
            role, dclass = cell_id.split("|")
            return [
                c
                for c in available
                if c.primary_role == role and c.delta_class == dclass
            ]
        return [c for c in available if c.primary_role == cell_id]

    def draw_stage(self, ctx: Context, stage: str) -> StageDraw:
        available = [
            c for c in self.frame.cards[ctx.key] if c.oracle_id not in self.excluded
        ]
        plan = self._cell_plan(ctx, stage, available)
        by_id = {c.oracle_id: c for c in self.frame.cards[ctx.key]}
        cells: dict[str, CellDraw] = {}
        ranked_by_cell: dict[str, list[Card]] = {}
        for cell_id in sorted(plan):
            pool = self._cell_pool(stage, cell_id, available)
            ranked = self._ranked(ctx, stage, cell_id, pool)
            ranked_by_cell[cell_id] = ranked
            if len(ranked) < plan[cell_id]:
                raise HoldError(
                    f"{ctx.key} {stage} cell {cell_id}: "
                    f"{len(ranked)} available < quota {plan[cell_id]}: HOLD"
                )
            cells[cell_id] = CellDraw(
                cell_id,
                plan[cell_id],
                [c.oracle_id for c in ranked[: plan[cell_id]]],
                available_n=len(pool),
            )
        draw = StageDraw(ctx.key, stage, cells)
        self._repair_flags(ctx, stage, draw, ranked_by_cell, by_id)
        if stage == "holdout":
            self._check_holdout_role_minimum(ctx, draw, by_id)
        drawn = draw.drawn_ids
        if len(drawn) != STAGE_SIZES[stage] or len(set(drawn)) != len(drawn):
            raise HoldError(f"{ctx.key} {stage}: size/disjointness broken: HOLD")
        overlap = set(drawn) & self.excluded
        if overlap:
            raise HoldError(
                f"{ctx.key} {stage}: drawn ids already excluded "
                f"{sorted(overlap)[:5]}: HOLD"
            )
        self.excluded.update(drawn)
        self.draws[(ctx.key, stage)] = draw
        # Replacement lists only after this stage is fixed; they are
        # pruned again at the end against everything drawn anywhere.
        for cell_id, cell in cells.items():
            cell.replacements = [
                c.oracle_id
                for c in ranked_by_cell[cell_id]
                if c.oracle_id not in set(cell.drawn)
            ]
        return draw

    def _check_holdout_role_minimum(
        self, ctx: Context, draw: StageDraw, by_id: dict[str, Card]
    ) -> None:
        minimum = self.config.holdout_role_minimum
        if minimum <= 0:
            return
        counts = {r: 0 for r in ROLES}
        for oid in draw.drawn_ids:
            counts[by_id[oid].primary_role] += 1
        short = {r: counts[r] for r in ROLES if r != "other" and counts[r] < minimum}
        if short:
            raise HoldError(
                f"{ctx.key} holdout role minimum {minimum} missed "
                f"{short}: HOLD (report Ist/Soll, do not redefine)"
            )

    def _repair_flags(
        self,
        ctx: Context,
        stage: str,
        draw: StageDraw,
        ranked_by_cell: dict[str, list[Card]],
        by_id: dict[str, Card],
    ) -> None:
        minimums = self.config.flag_minimums[stage]
        for flag in FLAGS:  # frozen flag order
            need = minimums.get(flag, 0)
            while sum(1 for oid in draw.drawn_ids if by_id[oid].flag(flag)) < need:
                swapped = False
                for cell_id in sorted(draw.cells):
                    cell = draw.cells[cell_id]
                    drawn_set = set(cell.drawn)
                    # lowest-ranked drawn non-flag card of this cell
                    out_candidates = [
                        oid
                        for oid in reversed(cell.drawn)
                        if not by_id[oid].flag(flag)
                        and self._keeps_other_flags(draw, by_id, oid, minimums)
                    ]
                    in_candidates = [
                        c.oracle_id
                        for c in ranked_by_cell[cell_id]
                        if c.oracle_id not in drawn_set
                        and c.oracle_id not in self.excluded
                        and c.oracle_id not in set(draw.drawn_ids)
                        and c.flag(flag)
                    ]
                    if out_candidates and in_candidates:
                        out_id, in_id = out_candidates[0], in_candidates[0]
                        cell.drawn[cell.drawn.index(out_id)] = in_id
                        draw.flag_repairs.append(
                            {"flag": flag, "cell": cell_id, "out": out_id, "in": in_id}
                        )
                        swapped = True
                        break
                if not swapped:
                    have = sum(1 for oid in draw.drawn_ids if by_id[oid].flag(flag))
                    raise HoldError(
                        f"{ctx.key} {stage}: flag quota {flag} {have}/{need} "
                        "not repairable inside cells: HOLD (no quota lowering)"
                    )

    @staticmethod
    def _keeps_other_flags(
        draw: StageDraw, by_id: dict[str, Card], out_id: str, minimums: dict[str, int]
    ) -> bool:
        for flag in FLAGS:
            need = minimums.get(flag, 0)
            have = sum(1 for oid in draw.drawn_ids if by_id[oid].flag(flag))
            if by_id[out_id].flag(flag) and have - 1 < need:
                return False
        return True

    # -- derived structures: pairs from holdout, retest from calibration
    def make_pairs(self, ctx: Context) -> list[tuple[str, str]]:
        calib = self.draws[(ctx.key, "holdout")].drawn_ids
        if len(calib) != 2 * PAIRS_N:
            raise HoldError("holdout size != 120, cannot form 60 pairs: HOLD")
        by_id = {c.oracle_id: c for c in self.frame.cards[ctx.key]}
        seed = self.stage_seed(ctx.key, "pairs")
        ranked = sorted(
            calib,
            key=lambda oid: (
                _hmac_hex(seed, ctx.key, "pairs", by_id[oid].primary_role, oid),
                oid,
            ),
        )
        pairs: list[tuple[str, str]] = []
        leftovers: list[str] = []
        for role in ROLES:
            group = [oid for oid in ranked if by_id[oid].primary_role == role]
            for i in range(0, len(group) - 1, 2):
                pairs.append((group[i], group[i + 1]))
            if len(group) % 2:
                leftovers.append(group[-1])
        leftovers.sort(
            key=lambda oid: (_hmac_hex(seed, ctx.key, "pairs", "rest", oid), oid)
        )
        if len(leftovers) % 2:
            raise HoldError("odd leftover count in pairing: HOLD")
        for i in range(0, len(leftovers), 2):
            pairs.append((leftovers[i], leftovers[i + 1]))
        flat = [oid for pair in pairs for oid in pair]
        if len(pairs) != PAIRS_N or sorted(flat) != sorted(calib):
            raise HoldError("pairing is not a partition of holdout: HOLD")
        return pairs

    def pair_position(
        self, ctx: Context, pair: tuple[str, str], rater_pseudonym: str
    ) -> tuple[str, str]:
        seed = self.stage_seed(ctx.key, "order")
        digest = _hmac_hex(
            seed, ctx.key, "pair_position", rater_pseudonym, pair[0], pair[1]
        )
        return pair if int(digest[:2], 16) % 2 == 0 else (pair[1], pair[0])

    def make_retest(self, ctx: Context) -> list[str]:
        calib = self.draws[(ctx.key, "calibration")].drawn_ids
        by_id = {c.oracle_id: c for c in self.frame.cards[ctx.key]}
        weights = {
            r: sum(1 for oid in calib if by_id[oid].primary_role == r) for r in ROLES
        }
        minimums = {r: (1 if r != "other" and weights[r] else 0) for r in ROLES}
        alloc = allocate(self.config.retest_n, weights, minimums, weights)
        seed = self.stage_seed(ctx.key, "retest")
        chosen: list[str] = []
        for role in ROLES:
            group = sorted(
                (oid for oid in calib if by_id[oid].primary_role == role),
                key=lambda oid: (_hmac_hex(seed, ctx.key, "retest", role, oid), oid),
            )
            chosen.extend(group[: alloc[role]])
        if len(chosen) != self.config.retest_n or not set(chosen) <= set(calib):
            raise HoldError("retest is not an exact calibration subset: HOLD")
        return chosen

    def rater_order(
        self, ctx: Context, stage: str, oracle_ids: list[str], rater_pseudonym: str
    ) -> list[str]:
        seed = self.stage_seed(ctx.key, "order")
        return sorted(
            oracle_ids,
            key=lambda oid: (
                _hmac_hex(seed, ctx.key, "order", stage, rater_pseudonym, oid),
                oid,
            ),
        )

    def item_id(self, ctx: Context, stage: str, oracle_id: str) -> str:
        return _hmac_hex(self._secret, ctx.key, "item", stage, oracle_id)[:16]

    # -- full draw
    def run(self) -> dict[str, Any]:
        # One Sampler instance = one draw.  Re-entry would draw against
        # the already-mutated exclusion set and silently produce a
        # different, uncommitted sample; a second draw needs a fresh
        # instance (and, in production, a new commitment/amendment).
        if self._ran or self.draws:
            raise HoldError("sampler re-entry: HOLD (one instance, one draw)")
        self._ran = True
        order = list(self.config.context_order) or [c.key for c in self.frame.contexts]
        by_key = {c.key: c for c in self.frame.contexts}
        if sorted(order) != sorted(by_key):
            raise HoldError("context_order does not match frame contexts: HOLD")
        result: dict[str, Any] = {
            "domain": DOMAIN,
            "frame_hash": self.frame.frame_hash,
            "config_hash": self.config.config_hash,
            "contract_hash": self.config.contract_hash,
            "overlap": self.frame.overlap_report(),
            "seed_commitments": self.seed_commitments(),
            "contexts": {},
            "replacement_log": [],
        }
        all_drawn: set[str] = set(self.config.burned_oracle_ids)
        for key in order:
            ctx = by_key[key]
            for stage in DRAW_ORDER:
                self.draw_stage(ctx, stage)
            all_drawn.update(
                oid
                for stage in DRAW_ORDER
                for oid in self.draws[(key, stage)].drawn_ids
            )
        # Prune replacement lists against everything drawn/burned anywhere:
        # a replacement may never resurrect an item used in another
        # stage/context (global disjointness incl. the overlap pool).
        for draw in self.draws.values():
            for cell in draw.cells.values():
                cell.replacements = [
                    oid for oid in cell.replacements if oid not in all_drawn
                ]
        for key in order:
            ctx = by_key[key]
            pairs = self.make_pairs(ctx)
            retest = self.make_retest(ctx)
            by_id = {c.oracle_id: c for c in self.frame.cards[key]}
            stages = {}
            for stage in STAGE_SIZES:
                draw = self.draws[(key, stage)]
                stages[stage] = {
                    "n": len(draw.drawn_ids),
                    "list_hash": draw.list_hash,
                    "cells": {
                        cid: {
                            "quota": c.quota,
                            "available_n": c.available_n,
                            # Nominal: quota / available at draw time.
                            # Flag repair swaps inside the cell, so the
                            # realised probability of flag cards differs;
                            # flag_repairs + flag_counts document that.
                            "inclusion_probability": c.inclusion_probability,
                            "drawn": c.drawn,
                            "replacements": c.replacements,
                        }
                        for cid, c in sorted(draw.cells.items())
                    },
                    "flag_repairs": draw.flag_repairs,
                    "flag_counts": {
                        f: sum(1 for oid in draw.drawn_ids if by_id[oid].flag(f))
                        for f in FLAGS
                    },
                    "flag_minimums": dict(self.config.flag_minimums[stage]),
                }
            calib_ids = self.draws[(key, "calibration")].drawn_ids
            result["contexts"][key] = {
                "context": ctx.as_dict(),
                "stages": stages,
                # Delta-class composition of the (not delta-stratified)
                # calibration stage plus the frame base rates, so the
                # calibration delta mix is auditable/weightable instead
                # of silently whatever the role draw produced.
                "calibration_delta_class_counts": {
                    d: sum(1 for oid in calib_ids if by_id[oid].delta_class == d)
                    for d in DELTA_CLASSES
                },
                "frame_delta_class_counts": {
                    d: sum(1 for c in self.frame.cards[key] if c.delta_class == d)
                    for d in DELTA_CLASSES
                },
                "pairs": [list(p) for p in pairs],
                "pairs_hash": hash_obj({"context": key, "pairs": pairs}),
                "retest": retest,
                "retest_hash": hash_obj({"context": key, "retest": retest}),
            }
        drawn_total = [
            oid
            for key in order
            for stage in STAGE_SIZES
            for oid in self.draws[(key, stage)].drawn_ids
        ]
        if len(drawn_total) != len(set(drawn_total)):
            raise HoldError("global disjointness violated: HOLD")
        result["drawn_total"] = len(drawn_total)
        result["drawn_distinct_oracle_ids"] = len(set(drawn_total))
        result["result_hash"] = _result_hash(result)
        return result


def _result_hash(result: dict[str, Any]) -> str:
    """Hash of the sealed draw core.  Excludes result_hash itself and
    replacement_log: log entries chain old->new result hashes, so
    including the log would be circular.  Everything else (lists,
    pairs, retest, quotas, inclusion probabilities) is covered."""
    return hash_obj(
        {k: v for k, v in result.items() if k not in ("result_hash", "replacement_log")}
    )


def _stage_list_hash(context_key: str, stage: str, cells: dict[str, Any]) -> str:
    return hash_obj(
        {
            "context": context_key,
            "stage": stage,
            "cells": {
                cid: {"drawn": c["drawn"], "replacements": c["replacements"]}
                for cid, c in sorted(cells.items())
            },
        }
    )


def apply_replacement(
    draw_result: dict[str, Any],
    context_key: str,
    stage: str,
    out_oracle_id: str,
    *,
    ratings_started: bool,
    reason_code: str,
    frame: Frame,
    config: Config,
) -> dict[str, Any]:
    """Replace one drawn item from the frozen same-cell replacement list.

    Only before the first rating of the stage, only with a reason code,
    and only against the frame/config the sealed result was drawn from
    (hashes must match -- flag quotas cannot be checked from the result
    alone, it deliberately carries no per-card flags).

    Candidate selection is deterministic in frozen list order, skipping
    candidates on the config's burned/exclusion list (never drawn
    again, replacement included), candidates that are drawn anywhere
    (sequential replacements) and candidates whose substitution would
    break a flag minimum of the stage.  If no candidate survives
    those checks: HOLD, and the result is left completely unmutated
    (all checks run before any mutation).  Skipped candidates are
    named in the protocol entry, per skip reason.

    Calibration and holdout replacement are forbidden here (HOLD):
    retest (calibration) and pairs (holdout), item_ids,
    item_ids and rater orders are seed-derived commitments over the
    calibration list, and this function by design never sees the
    custodian secret, so it cannot faithfully re-derive them.  Slot
    inheritance would silently change the pairing mechanism.  Remedy
    is a custodian re-derivation under a recorded amendment with new
    pairs_hash/retest_hash commitments before the first rating, or
    the missing-value rule -- never a quiet list edit.

    On success the stage list_hash, pairs_hash, retest_hash (unchanged
    outside calibration, shown old/new as proof) and result_hash are
    recomputed; the returned protocol entry and the entry appended to
    result["replacement_log"] carry every old/new hash.
    """
    if type(ratings_started) is not bool:
        raise HoldError("ratings_started must be a bool: HOLD")
    if ratings_started:
        raise HoldError(
            "replacement after ratings started: HOLD "
            "(missing value instead, no imputation)"
        )
    _strict_str(reason_code, "reason_code")
    if stage not in STAGE_SIZES:
        raise HoldError(f"unknown stage {stage!r}: HOLD")
    if stage in ("calibration", "holdout"):
        raise HoldError(
            f"{stage} replacement forbidden: HOLD (retest/pairs are "
            "seed-derived commitments; custodian re-derivation under a "
            "recorded amendment or missing value, see docstring)"
        )
    if type(draw_result) is not dict or type(draw_result.get("contexts")) is not dict:
        raise HoldError("draw result malformed: HOLD")
    if draw_result.get("frame_hash") != frame.frame_hash:
        raise HoldError("frame does not match sealed result frame_hash: HOLD")
    if draw_result.get("config_hash") != config.config_hash:
        raise HoldError("config does not match sealed result config_hash: HOLD")
    if draw_result.get("contract_hash") != config.contract_hash:
        raise HoldError("contract_hash mismatch: HOLD")
    if _result_hash(draw_result) != draw_result.get("result_hash"):
        raise HoldError("sealed result_hash does not verify: HOLD (tampered?)")
    ctx_entry = draw_result["contexts"].get(context_key)
    if type(ctx_entry) is not dict or type(ctx_entry.get("stages")) is not dict:
        raise HoldError(f"unknown context {context_key!r}: HOLD")
    stage_entry = ctx_entry["stages"].get(stage)
    if type(stage_entry) is not dict or type(stage_entry.get("cells")) is not dict:
        raise HoldError(f"unknown stage {stage!r} for context: HOLD")
    if context_key not in frame.cards:
        raise HoldError(f"context {context_key!r} not in frame: HOLD")
    by_id = {c.oracle_id: c for c in frame.cards[context_key]}
    if out_oracle_id not in by_id:
        raise HoldError(f"{out_oracle_id} not in frame context: HOLD")
    try:
        drawn_everywhere = {
            oid
            for c in draw_result["contexts"].values()
            for s in c["stages"].values()
            for cell in s["cells"].values()
            for oid in cell["drawn"]
        }
    except (KeyError, TypeError, AttributeError) as exc:
        raise HoldError(f"draw result malformed: HOLD ({exc})") from exc
    stage_drawn = [
        oid for cell in stage_entry["cells"].values() for oid in cell["drawn"]
    ]
    for oid in stage_drawn:
        if oid not in by_id:
            raise HoldError(f"drawn id {oid} not in frame context: HOLD")
    minimums = config.flag_minimums[stage]
    counts_before = {
        f: sum(1 for oid in stage_drawn if by_id[oid].flag(f)) for f in FLAGS
    }
    for cell_id, cell in stage_entry["cells"].items():
        if out_oracle_id not in cell["drawn"]:
            continue
        out_card = by_id[out_oracle_id]
        # Cell membership of the outgoing card must match its frame
        # facts; a mismatch means the sealed lists were tampered with.
        if stage == "holdout":
            role, dclass = cell_id.split("|")
            if (out_card.primary_role, out_card.delta_class) != (role, dclass):
                raise HoldError(f"outgoing card not in cell {cell_id}: HOLD")
        elif out_card.primary_role != cell_id:
            raise HoldError(f"outgoing card not in cell {cell_id}: HOLD")
        burned = set(config.burned_oracle_ids)
        skipped_burned: list[str] = []
        skipped_drawn: list[str] = []
        skipped_flag_quota: list[str] = []
        chosen: str | None = None
        counts_after: dict[str, int] | None = None
        for cand in cell["replacements"]:
            # Burned ids are excluded forever; a replacement list
            # containing one (run() prunes them, so this is defence
            # in depth against a crafted/inconsistent sealed list)
            # must never resurrect it.
            if cand in burned:
                skipped_burned.append(cand)
                continue
            if cand in drawn_everywhere:
                skipped_drawn.append(cand)
                continue
            if cand not in by_id:
                raise HoldError(f"replacement candidate {cand} not in frame: HOLD")
            cand_card = by_id[cand]
            if stage == "holdout":
                role, dclass = cell_id.split("|")
                if (cand_card.primary_role, cand_card.delta_class) != (role, dclass):
                    raise HoldError(
                        f"replacement candidate {cand} not in cell {cell_id}: HOLD"
                    )
            elif cand_card.primary_role != cell_id:
                raise HoldError(
                    f"replacement candidate {cand} not in cell {cell_id}: HOLD"
                )
            trial = {
                f: counts_before[f]
                - (1 if out_card.flag(f) else 0)
                + (1 if cand_card.flag(f) else 0)
                for f in FLAGS
            }
            if any(trial[f] < minimums[f] for f in FLAGS):
                skipped_flag_quota.append(cand)
                continue
            chosen, counts_after = cand, trial
            break
        if chosen is None or counts_after is None:
            raise HoldError(
                f"no usable replacement in cell {cell_id} (flag quotas "
                f"{minimums}, counts {counts_before}, "
                f"skipped burned {skipped_burned}, "
                f"skipped drawn {skipped_drawn}, "
                f"skipped for quota {skipped_flag_quota}): HOLD, "
                "result unmutated"
            )
        # Pairs derive from holdout, retest from calibration; replacement
        # in both is forbidden above, so these hashes must not
        # move; verify from the stored lists before mutating anything.
        if (
            hash_obj({"context": context_key, "pairs": ctx_entry["pairs"]})
            != (ctx_entry["pairs_hash"])
            or hash_obj({"context": context_key, "retest": ctx_entry["retest"]})
            != (ctx_entry["retest_hash"])
        ):
            raise HoldError("pairs/retest hash does not verify: HOLD")
        # All checks passed; only now mutate.
        old_list_hash = stage_entry["list_hash"]
        old_pairs_hash = ctx_entry["pairs_hash"]
        old_retest_hash = ctx_entry["retest_hash"]
        old_result_hash = draw_result["result_hash"]
        cell["drawn"][cell["drawn"].index(out_oracle_id)] = chosen
        cell["replacements"].remove(chosen)
        stage_entry["list_hash"] = _stage_list_hash(
            context_key, stage, stage_entry["cells"]
        )
        stage_entry["flag_counts"] = counts_after
        draw_result["result_hash"] = _result_hash(draw_result)
        entry = {
            "context": context_key,
            "stage": stage,
            "cell": cell_id,
            "out": out_oracle_id,
            "in": chosen,
            "reason": reason_code,
            "skipped_burned": skipped_burned,
            "skipped_drawn": skipped_drawn,
            "skipped_flag_quota": skipped_flag_quota,
            "flag_counts_before": counts_before,
            "flag_counts_after": counts_after,
            "flag_minimums": dict(minimums),
            "old_list_hash": old_list_hash,
            "new_list_hash": stage_entry["list_hash"],
            "old_pairs_hash": old_pairs_hash,
            "new_pairs_hash": ctx_entry["pairs_hash"],
            "old_retest_hash": old_retest_hash,
            "new_retest_hash": ctx_entry["retest_hash"],
            "old_result_hash": old_result_hash,
            "new_result_hash": draw_result["result_hash"],
        }
        draw_result.setdefault("replacement_log", []).append(entry)
        return entry
    raise HoldError(f"{out_oracle_id} is not drawn in {context_key}/{stage}: HOLD")


# ---------------------------------------------------------------- blinding
PACKAGE_FIELDS = {
    "item_id",
    "commander",
    "bracket",
    "pod_size",
    "strategy",
    "card_name",
    "mana_cost",
    "type_line",
    "oracle_text",
    "power_toughness",
    "rubric",
    "form",
}
# Form fields are the frozen answer schema; a prefilled value is
# leakage (someone else's rating), so every value must be None.
FORM_FIELDS = {"k1", "k2", "k3", "k4", "holistic", "justification", "reason_code"}
DENY_TOKENS = (
    "usage",
    "price",
    "owned",
    "ownership",
    "collection",
    "delta",
    "holdout",
    "calibration",
    "retest",
    "replacement",
    "oracle_id",
    "oracleid",
    "card_digest",
    "digest",
    "seed",
    "secret",
    "custodian",
    "commitment",
    "edhrec",
    "topdeck",
    "cardmarket",
    "tcgplayer",
    "scryfall",
    "guide",
    "simulation",
    "stratum",
    "strata",
    "quota",
    "inclusion",
    "probability",
    "weight",
    "burned",
    "excluded",
    "unblind",
    "blind_eval",
    "ground_truth",
    "ground truth",
    "answer_key",
    "reference_score",
    "prior_score",
    "h_score",
    "g_score",
    "delta_class",
    "rare_mechanic",
    "primary_role",
    "cell_id",
    "stage_id",
    "pair_id",
    "list_hash",
    "frame_hash",
    "result_hash",
    "gate_threshold",
)


def validate_package(package: dict[str, Any]) -> None:
    """Allowlist + deny-scan, fail-closed.  Card name/oracle text are
    allowed content; structural leakage (fields/tokens) is not.

    Every PACKAGE_FIELDS field is required (power_toughness/mana_cost
    may be an empty string for lands etc., but the field must exist so
    its absence cannot encode information).  item_id must be the
    pseudonymous 16-hex form produced by Sampler.item_id -- anything
    else (an oracle_id, a UUID, a running number) is HOLD."""
    _strict_dict(package, "package", PACKAGE_FIELDS)
    missing = PACKAGE_FIELDS - set(package)
    if missing:
        raise HoldError(f"package missing fields {sorted(missing)}: HOLD")
    _strict_str(package["item_id"], "item_id")
    if not _ITEM_ID.match(package["item_id"]):
        raise HoldError("item_id is not pseudonymous 16-hex (oracle_id leak?): HOLD")
    for name in (
        "commander",
        "bracket",
        "strategy",
        "card_name",
        "type_line",
        "oracle_text",
        "rubric",
    ):
        _strict_str(package[name], name)
    for name in ("mana_cost", "power_toughness"):
        _strict_str(package[name], name, allow_empty=True)
    if _strict_int(package["pod_size"], "pod_size") != 6:
        raise HoldError("package pod_size != 6: HOLD (B1 v3)")
    form = _strict_dict(package["form"], "form", FORM_FIELDS)
    if not form:
        raise HoldError("package form empty: HOLD")
    prefilled = [k for k, v in form.items() if v is not None]
    if prefilled:
        raise HoldError(f"package form prefilled {sorted(prefilled)}: HOLD")
    # Scan structural fields only; oracle_text/card_name/type_line are
    # card facts.
    structural = {
        k: v
        for k, v in package.items()
        if k not in ("oracle_text", "card_name", "type_line")
    }
    blob = canonical(structural).decode().lower()
    hits = [tok for tok in DENY_TOKENS if tok in blob]
    if hits:
        raise HoldError(f"package deny-scan hits {hits}: HOLD")


ACCESS_LOG_FIELDS = {
    "role",
    "artifact_hash",
    "purpose",
    "timestamp",
    "prev",
    "log_hash",
}


class AccessLog:
    """Append-only, hash-chained log for sealed artifacts.

    verify() checks schema + chain; verify(expected_head=...) also
    pins the head hash, which is the only way truncation of trailing
    entries is detectable.  The head hash belongs in the freeze
    protocol / a second channel, never only next to the log itself."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    @property
    def head_hash(self) -> str:
        return self.entries[-1]["log_hash"] if self.entries else "GENESIS"

    def append(
        self, role: str, artifact_hash: str, purpose: str, timestamp: str
    ) -> str:
        _strict_str(role, "access log role")
        _strict_str(purpose, "access log purpose")
        _strict_str(artifact_hash, "artifact_hash")
        if not _HEX64.match(artifact_hash):
            raise HoldError("artifact_hash is not a SHA-256 hex digest: HOLD")
        _check_timestamp(timestamp)
        entry = {
            "role": role,
            "artifact_hash": artifact_hash,
            "purpose": purpose,
            "timestamp": timestamp,
            "prev": self.head_hash,
        }
        entry["log_hash"] = hash_obj(entry)
        self.entries.append(entry)
        return entry["log_hash"]

    def verify(self, expected_head: str | None = None) -> bool:
        if expected_head is not None and expected_head != self.head_hash:
            return False
        prev = "GENESIS"
        for entry in self.entries:
            if type(entry) is not dict or set(entry) != ACCESS_LOG_FIELDS:
                return False
            if any(
                type(entry[k]) is not str or not entry[k] for k in ACCESS_LOG_FIELDS
            ):
                return False
            if not _HEX64.match(entry["artifact_hash"]):
                return False
            if not _HEX64.match(entry["log_hash"]):
                return False
            if entry["prev"] != prev:
                return False
            try:
                _check_timestamp(entry["timestamp"])
            except HoldError:
                return False
            body = {k: entry[k] for k in ACCESS_LOG_FIELDS - {"log_hash"}}
            if entry["log_hash"] != hash_obj(body):
                return False
            prev = entry["log_hash"]
        return True

    @classmethod
    def from_entries(
        cls, entries: list[dict[str, Any]], *, expected_head: str | None = None
    ) -> AccessLog:
        if type(entries) is not list:
            raise HoldError("access log entries must be a list: HOLD")
        log = cls()
        log.entries = [dict(e) if type(e) is dict else e for e in entries]
        if not log.verify(expected_head=expected_head):
            raise HoldError("access log schema/chain/head verification failed: HOLD")
        return log


def _check_timestamp(value: Any) -> None:
    _strict_str(value, "timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise HoldError(f"timestamp {value!r} not ISO-8601: HOLD") from exc
    if parsed.tzinfo is None:
        raise HoldError(f"timestamp {value!r} has no timezone: HOLD")


STATES = (
    "FREEZE_OPEN",
    "FREEZE_CLOSED",
    "RULE",
    "METHOD",
    "MAIN_WAVE",
    "RETEST_PAIRS",
    "HUMAN_HOLDOUT",
    "BLIND_EVAL_FIXED",
    "UNBLINDED",
    "HOLDOUT_EVAL",
    "HOLD",
    "ABORT",
)
_TRANSITIONS = {
    "FREEZE_OPEN": {"FREEZE_CLOSED", "HOLD", "ABORT"},
    "FREEZE_CLOSED": {"RULE", "HOLD", "ABORT"},
    "RULE": {"METHOD", "HOLD", "ABORT"},
    "METHOD": {"MAIN_WAVE", "HOLD", "ABORT"},
    "MAIN_WAVE": {"RETEST_PAIRS", "HOLD", "ABORT"},
    "RETEST_PAIRS": {"HUMAN_HOLDOUT", "HOLD", "ABORT"},
    "HUMAN_HOLDOUT": {"BLIND_EVAL_FIXED", "HOLD", "ABORT"},
    "BLIND_EVAL_FIXED": {"UNBLINDED", "HOLD", "ABORT"},
    "UNBLINDED": {"HOLDOUT_EVAL", "HOLD", "ABORT"},
    "HOLDOUT_EVAL": set(),
    "HOLD": {"ABORT"},  # plus return to origin via check_transition only
    "ABORT": set(),
}


# States that may never be entered from HOLD, not even with a recorded
# decision and not even if HOLD was entered from them: unblinding is
# only legal as BLIND_EVAL_FIXED -> UNBLINDED, and holdout evaluation
# only as UNBLINDED -> HOLDOUT_EVAL.  A HOLD after unblinding therefore
# ends in ABORT (or a state-machine amendment), never in a resumed eval
# through the HOLD back door.
HOLD_EXIT_FORBIDDEN = {"UNBLINDED", "HOLDOUT_EVAL", "HOLD"}


def check_transition(
    current: str,
    target: str,
    *,
    recorded_decision: bool | str = False,
    hold_origin: str | None = None,
) -> None:
    """Guard one state transition, fail-closed.

    Leaving HOLD requires a recorded decision AND the state HOLD was
    entered from (hold_origin); the only legal exits are back to that
    origin state or ABORT.  UNBLINDED/HOLDOUT_EVAL are never reachable
    from HOLD.  recorded_decision may be True or a string naming the
    decided target state; a decision naming anything else (e.g. the
    literal "HOLD") does not authorise the exit."""
    if current not in _TRANSITIONS or target not in STATES:
        raise HoldError(f"unknown state {current}->{target}: HOLD")
    if current == "HOLD":
        if target == "ABORT":
            return
        if target in HOLD_EXIT_FORBIDDEN:
            raise HoldError(
                f"HOLD->{target} forbidden even with a decision: HOLD "
                "(unblinding/eval only via their direct predecessors)"
            )
        decided = recorded_decision is True or recorded_decision == target
        if not decided:
            raise HoldError("leaving HOLD needs a recorded decision: HOLD")
        if hold_origin is None or hold_origin not in STATES:
            raise HoldError("leaving HOLD needs its origin state: HOLD")
        if hold_origin in HOLD_EXIT_FORBIDDEN or hold_origin == "ABORT":
            raise HoldError(f"HOLD origin {hold_origin} cannot be re-entered: HOLD")
        if target != hold_origin:
            raise HoldError(
                f"HOLD exit only back to origin {hold_origin}, not {target}: HOLD"
            )
        return
    if target == "UNBLINDED" and current != "BLIND_EVAL_FIXED":
        raise HoldError("unblinding before blind evaluation is fixed: HOLD")
    if target not in _TRANSITIONS[current]:
        raise HoldError(f"transition {current}->{target} not allowed: HOLD")


# ---------------------------------------------------------------- synthetic
def synthetic_frame(
    tam_n: int = 1649, chulane_n: int = 6329, overlap_n: int = 815
) -> dict[str, Any]:
    """Synthetic frame with the Phase-A frame sizes / overlap count.
    IDs are invented (SYN-*); role/flag/delta patterns are deterministic
    test patterns, NOT card data and NOT a real draw."""
    if overlap_n > min(tam_n, chulane_n):
        raise HoldError("synthetic overlap larger than a frame")

    def make(
        prefix: str, n: int, shared: int, delta_nonzero_share: float, offset: int
    ) -> list[dict[str, Any]]:
        cards = []
        for i in range(n):
            oid = f"SYN-SHARED-{i:05d}" if i < shared else f"SYN-{prefix}-{i:05d}"
            role = ROLES[(i + offset) % len(ROLES)]
            # Deterministic pseudo-spread via hash of the synthetic id.
            h = int(hashlib.sha256(oid.encode()).hexdigest()[:8], 16)
            frac = (h % 1000) / 1000.0
            if frac < delta_nonzero_share:
                dclass = "DELTA_POS" if h % 2 else "DELTA_NEG"
            elif frac < delta_nonzero_share + 0.45:
                dclass = "DELTA_ZERO"
            else:
                dclass = "DELTA_UNKNOWN"
            cards.append(
                {
                    "oracle_id": oid,
                    "card_digest": hashlib.sha256(f"digest|{oid}".encode()).hexdigest(),
                    "primary_role": role,
                    "flags": {
                        "weak": h % 5 == 0,
                        "new": h % 7 == 0,
                        "rare_mechanic": h % 9 == 0,
                    },
                    "delta_class": dclass,
                }
            )
        return cards

    # Shared ids must carry identical digest; role/flags/delta may differ
    # per context (context-bound facts), the digest must not.
    return {
        "contexts": [
            {
                "context": {
                    "commander": "TAM",
                    "bracket": "B3",
                    "pod_size": 6,
                    "strategy_id": "synthetic",
                    "strategy_version": "0",
                    "snapshot_id": "synthetic",
                },
                "cards": make("TAM", tam_n, overlap_n, 115 / 1649, 0),
            },
            {
                "context": {
                    "commander": "Chulane",
                    "bracket": "B3",
                    "pod_size": 6,
                    "strategy_id": "synthetic",
                    "strategy_version": "0",
                    "snapshot_id": "synthetic",
                },
                "cards": make("CHU", chulane_n, overlap_n, 1028 / 6329, 3),
            },
        ]
    }


def default_config(context_keys: list[str]) -> dict[str, Any]:
    """Proposal quotas from the lane spec (freeze parameters, not
    measurements).  Holdout delta totals: determinable 90/120,
    nonzero 48/120 (POS 24 / NEG 24), unknown 30/120."""
    return {
        "contract_hash": hash_obj({"synthetic_contract": DOMAIN}),
        "retest_n": 12,
        "role_minimums": {"rule": 2, "method": 4, "calibration": 8, "holdout": 0},
        "flag_minimums": {
            "rule": {"weak": 4, "new": 3, "rare_mechanic": 3},
            "method": {"weak": 8, "new": 6, "rare_mechanic": 6},
            "calibration": {"weak": 20, "new": 15, "rare_mechanic": 15},
            "holdout": {"weak": 20, "new": 15, "rare_mechanic": 15},
        },
        "holdout_delta_totals": {
            "DELTA_UNKNOWN": 30,
            "DELTA_ZERO": 42,
            "DELTA_POS": 24,
            "DELTA_NEG": 24,
        },
        "holdout_role_minimum": 8,
        "burned_oracle_ids": [],
        "context_order": context_keys,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    syn = sub.add_parser("synthetic", help="synthetic test draw (no real data)")
    syn.add_argument("--seed", default="synthetic-test-seed-not-a-secret")
    syn.add_argument("--out", type=Path)
    draw = sub.add_parser("draw", help="draw from frame/config JSON files")
    draw.add_argument("--frame", type=Path, required=True)
    draw.add_argument("--config", type=Path, required=True)
    draw.add_argument(
        "--seed-file",
        type=Path,
        required=True,
        help="custodian secret file (never printed/committed)",
    )
    draw.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "synthetic":
            frame_raw = synthetic_frame()
            keys = [parse_context(e["context"]).key for e in frame_raw["contexts"]]
            sampler = Sampler(
                parse_frame(frame_raw),
                parse_config(default_config(keys)),
                args.seed.encode(),
            )
            result = sampler.run()
        else:
            frame_raw = json.loads(args.frame.read_text())
            config_raw = json.loads(args.config.read_text())
            secret = args.seed_file.read_bytes().strip()
            sampler = Sampler(parse_frame(frame_raw), parse_config(config_raw), secret)
            result = sampler.run()
            args.out.write_text(json.dumps(result, indent=2, sort_keys=True))
    except HoldError as exc:
        print(f"HOLD: {exc}", file=sys.stderr)
        return 2
    summary = {
        "frame_hash": result["frame_hash"],
        "config_hash": result["config_hash"],
        "result_hash": result["result_hash"],
        "overlap": result["overlap"],
        "drawn_total": result["drawn_total"],
        "drawn_distinct_oracle_ids": result["drawn_distinct_oracle_ids"],
        "contexts": {
            k: {
                "stages": {
                    s: {
                        "n": v["n"],
                        "list_hash": v["list_hash"],
                        "flag_repairs": len(v["flag_repairs"]),
                    }
                    for s, v in c["stages"].items()
                },
                "pairs": len(c["pairs"]),
                "retest": len(c["retest"]),
            }
            for k, c in result["contexts"].items()
        },
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    if args.cmd == "synthetic" and args.out:
        args.out.write_text(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
