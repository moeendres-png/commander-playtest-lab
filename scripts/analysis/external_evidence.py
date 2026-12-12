"""Deck Fit Score research prototype: bounded additive external evidence.

G = clamp(H + delta, 0, 100), delta = 1.5*U + 2.0*P + 0.5*Q, |delta| <= 4.
Blind judgment H is never mutated; H, each component, delta and G are
reported separately. Missing family weights are NOT renormalized: a missing
signal stays null (unknown, not measured neutrality) and contributes no
points, so a single qualifying family can move G by at most its own weight.

Signals are discounted by reliability and context-transfer factors
(E = s * r * t). Context factors are capped at 1.0 / 0.5 / 0.25 / 0 by
commander/strategy/table-size fit.

Bracket weighting (owner decision 2026-12-12): B2 is irrelevant, B3 is the
basis, B5 is important, B4 is most important. Each bracket cohort is still
computed separately (own counts, shrinkage, role reference, min-n gate;
raw counts are never pooled across brackets). Within one evidence family
the qualifying bracket signals are combined as a bracket-weighted mean

    F = sum_b w_b * v_b / sum_b w_b,
    w = {B2: 0, B3: 1.0, B4: 2.0, B5: 1.5},

where v_b = raw_b * reliability * context_factor. The family contribution
is WEIGHTS[family] * F, so the +-4 cap and the single-bracket behaviour
(only B3 present = previous model, exactly) are preserved. B2 evidence is
recorded with status BRACKET_WEIGHT_ZERO and contributes nothing; it also
never enters the denominator. A bracket weight never overrides a min-n or
quality gate: e.g. a B5 cohort below min-n stays INSUFFICIENT_N despite
w_B5 = 1.5. Missing brackets are not imputed and missing families are
still not renormalized. Cast-vs-library playgroup data is descriptive only;
only matched-winrate evidence may feed P. Guide evidence needs at least two
independent fitting votes. Simulation, price, ownership, salt and views are
excluded by construction: they have no input field here.

Research prototype only: provisional, calibration NOT_ESTABLISHED, no
production activation. Parameters are frozen test hypotheses.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

CAP = 4.0
WEIGHTS = {"U": 1.5, "P": 2.0, "Q": 0.5}  # points; sum = CAP, never renormalized
MIN_N_USAGE = 100
MIN_N_PLAYGROUP_GROUP = 200
MIN_GUIDE_SOURCES = 2
MAX_PILOT_CONCENTRATION = 0.15
SHRINKAGE_USAGE = 50.0
SHRINKAGE_PLAYGROUP = 200.0
U_SCALE = 0.20
P_SCALE_PP = 10.0
CONTEXT_FACTORS = (0.0, 0.25, 0.5, 1.0)
# Owner bracket weighting: B2 irrelevant, B3 basis, B5 important, B4 most.
BRACKET_WEIGHTS = {"B2": 0.0, "B3": 1.0, "B4": 2.0, "B5": 1.5}
MODEL_ID = "DECK-FIT-SCORE-RESEARCH-V3"


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def round5_half_up(x: float) -> float:
    """Round to nearest 5, ties up (Python round() ties-to-even is wrong here)."""
    return math.floor(x / 5.0 + 0.5) * 5.0


@dataclass
class Signal:
    family: str  # "U" | "P" | "Q"
    source_id: str
    evidence_family_id: str
    lineage_id: str
    quality: float = 1.0
    payload: dict = field(default_factory=dict)
    context_factor: float = 1.0
    reliability_factor: float = 1.0
    cohort: str = "B3"
    evidence_kind: str = ""
    pilot_concentration: float | None = None
    stale: bool = False
    partial: bool = False


def _count(x):
    return type(x) is int and x >= 0


def usage_raw(n_with, n_decks, p_role, *, min_n=MIN_N_USAGE, shrinkage=SHRINKAGE_USAGE):
    if (
        not (_count(n_with) and _count(n_decks))
        or not (0.0 <= p_role <= 1.0)
        or type(p_role) is bool
        or not math.isfinite(p_role)
    ):
        raise ValueError("invalid usage counts/reference")
    if min_n <= 0 or shrinkage < 0 or not math.isfinite(shrinkage):
        raise ValueError("invalid min_n/shrinkage")
    if n_decks < min_n:
        return {"status": "INSUFFICIENT_N", "raw": None, "n": n_decks, "n_with": n_with}
    p_shrunk = (n_with + shrinkage * p_role) / (n_decks + shrinkage)
    se = math.sqrt(max(p_shrunk * (1 - p_shrunk), 0.0) / n_decks)
    l95_dev = (p_shrunk - p_role) - 1.96 * se
    raw = min(1.0, max(0.0, l95_dev) / U_SCALE)
    return {
        "status": "OK",
        "raw": raw,
        "n": n_decks,
        "n_with": n_with,
        "p_shrunk": p_shrunk,
        "p_role": p_role,
        "l95_deviation": l95_dev,
    }


def playgroup_raw(
    ci_low_pp,
    ci_high_pp,
    n_cast,
    n_library,
    *,
    min_n=MIN_N_PLAYGROUP_GROUP,
    shrinkage=SHRINKAGE_PLAYGROUP,
):
    if not (math.isfinite(ci_low_pp) and math.isfinite(ci_high_pp)) or ci_low_pp > ci_high_pp:
        raise ValueError("invalid CI")
    if not (_count(n_cast) and _count(n_library)):
        raise ValueError("playgroup counts must be finite non-negative integers")
    if min_n <= 0 or shrinkage < 0 or not math.isfinite(shrinkage):
        raise ValueError("invalid min_n/shrinkage")
    n_eff = min(n_cast, n_library)
    if n_eff < min_n:
        return {"status": "INSUFFICIENT_N", "raw": None, "n_eff": n_eff}
    d_star = ci_low_pp if ci_low_pp > 0 else (ci_high_pp if ci_high_pp < 0 else 0.0)
    raw = _clip(n_eff / (n_eff + shrinkage) * d_star / P_SCALE_PP, -1.0, 1.0)
    return {
        "status": "OK",
        "raw": raw,
        "n_eff": n_eff,
        "d_star_pp": d_star,
        "ci_pp": [ci_low_pp, ci_high_pp],
        "n_cast": n_cast,
        "n_library": n_library,
    }


def guide_raw(votes, table_fit=1.0):
    """votes: mapping source_id -> +1/-1 (independence is by source identity)."""
    if table_fit != 1.0:
        raise ValueError("table_fit removed: context_factor is the single Q factor t")
    if not votes:
        return {"status": "NO_EVIDENCE", "raw": None, "n": 0}
    if not isinstance(votes, dict):
        raise ValueError("guide votes must map source_id to +1/-1")
    if any(not isinstance(k, str) or not k.strip() for k in votes):
        raise ValueError("guide source ids must be non-empty")
    if any(type(v) is not int or v not in (1, -1) for v in votes.values()):
        raise ValueError("guide votes must be int +1/-1")
    if len(votes) < MIN_GUIDE_SOURCES:
        return {
            "status": "INSUFFICIENT_SOURCES",
            "raw": None,
            "n": len(votes),
            "votes": dict(votes),
        }
    raw = sum(votes.values()) / (len(votes) + 2)
    return {
        "status": "OK",
        "raw": raw,
        "n": len(votes),
        "votes": dict(votes),
        "table_fit": table_fit,
    }


_COMPUTE = {
    "U": lambda p: usage_raw(p["n_with"], p["n_decks"], p["p_role"]),
    "P": lambda p: playgroup_raw(p["ci_low_pp"], p["ci_high_pp"], p["n_cast"], p["n_library"]),
    "Q": lambda p: guide_raw(p["votes"], p.get("table_fit", 1.0)),
}


def _eligibility(s: Signal) -> str | None:
    if type(s.quality) is bool or not math.isfinite(s.quality) or not (0.0 <= s.quality <= 1.0):
        raise ValueError("quality must be finite in [0,1]")
    if type(s.context_factor) is bool or s.context_factor not in CONTEXT_FACTORS:
        raise ValueError("context_factor must be one of 0/0.25/0.5/1")
    if not (0.0 <= s.reliability_factor <= 1.0):
        raise ValueError("reliability_factor in [0,1]")
    if s.stale:
        return "STALE"
    if s.partial:
        return "PARTIAL"
    if s.cohort not in BRACKET_WEIGHTS:
        # Unknown/pooled cohort label (e.g. an all-bracket aggregate):
        # never a bracket signal, never pooled into one.
        return "CONTEXT_MISMATCH"
    if BRACKET_WEIGHTS[s.cohort] == 0.0:
        return "BRACKET_WEIGHT_ZERO"
    if s.context_factor == 0.0:
        return "CONTEXT_MISMATCH"
    allowed = {"U": {"inclusion"}, "Q": {"guide"}, "P": {"matched_winrate", "cast_vs_library"}}
    if s.evidence_kind not in allowed[s.family]:
        return "CONTEXT_MISMATCH"
    if s.family == "P":
        if s.evidence_kind != "matched_winrate":
            return "DESCRIPTIVE_ONLY"
        if s.pilot_concentration is None:
            return "UNKNOWN_PILOT_CONCENTRATION"
        if not math.isfinite(s.pilot_concentration) or not (
            0.0 <= s.pilot_concentration <= MAX_PILOT_CONCENTRATION
        ):
            return "PILOT_CONCENTRATION"
    if s.family == "Q" and s.payload.get("loop_only"):
        return "CONTEXT_MISMATCH"
    return None


def combine(h, signals):
    return _combine(h, signals, cap=CAP, weights=WEIGHTS)


def _combine(h, signals, *, cap, weights):
    """Combine blind H with bounded external evidence.

    No renormalization across families. Within a family, qualifying bracket
    signals form the bracket-weighted mean F (see module docstring); the
    family contribution is weights[family] * F.
    """
    if type(h) is bool or not math.isfinite(h) or not (0.0 <= h <= 100.0):
        raise ValueError("H out of range")
    weights = dict(weights)
    for s in signals:  # validate every signal, even ones later dropped
        if s.family not in WEIGHTS:
            raise ValueError(f"unknown family {s.family}")
        _eligibility(s)
    # One signal per (family, bracket cohort); eligible beats blocked, then
    # quality, then a deterministic payload tie-break (order-free). The same
    # lineage in different brackets is distinct cohort evidence, not a
    # duplicate; duplicates are only dropped within the same cohort.
    ordered = sorted(
        signals,
        key=lambda s: (
            _eligibility(s) is not None,
            -s.quality,
            s.source_id,
            repr(sorted(s.payload.items())),
        ),
    )
    kept, dropped, seen = [], [], set()
    for s in ordered:
        keys = {
            (s.family, s.cohort),
            (s.evidence_family_id, s.cohort),
            ("lineage:" + s.lineage_id, s.cohort),
        }
        if keys & seen:
            dropped.append(s.source_id)
            continue
        seen |= keys
        kept.append(s)
    # First pass: per-signal raw values and bracket-weighted family means.
    computed = {}
    for s in kept:
        blocked = _eligibility(s)
        computed[id(s)] = (
            {"status": blocked, "raw": None} if blocked else _COMPUTE[s.family](s.payload)
        )
    family_value, family_weight_sum = {}, {}
    for s in sorted(kept, key=lambda s: (s.family, s.cohort, s.source_id)):
        r = computed[id(s)]
        if r["raw"] is None:
            continue
        w_b = BRACKET_WEIGHTS[s.cohort]
        v_b = r["raw"] * s.reliability_factor * s.context_factor
        family_value[s.family] = family_value.get(s.family, 0.0) + w_b * v_b
        family_weight_sum[s.family] = family_weight_sum.get(s.family, 0.0) + w_b
    for fam in family_value:
        family_value[fam] /= family_weight_sum[fam]
    components, delta = {}, 0.0
    for fam, value in family_value.items():
        delta += weights[fam] * value
    for s in kept:
        r = computed[id(s)]
        contribution = None
        if r["raw"] is not None:
            # Allocated share of the family contribution; shares sum to it.
            contribution = (
                weights[s.family]
                * BRACKET_WEIGHTS[s.cohort]
                * r["raw"]
                * s.reliability_factor
                * s.context_factor
                / family_weight_sum[s.family]
            )
        r.update(
            source_id=s.source_id,
            evidence_family_id=s.evidence_family_id,
            lineage_id=s.lineage_id,
            context_factor=s.context_factor,
            reliability_factor=s.reliability_factor,
            cohort=s.cohort,
            bracket_weight=BRACKET_WEIGHTS.get(s.cohort),
            evidence_kind=s.evidence_kind,
            weight_points=weights[s.family],
            contribution_points=(None if contribution is None else round(contribution, 4)),
        )
        components[s.family + ":" + s.cohort + ":" + s.source_id] = r
    delta = _clip(delta, -cap, cap)
    qualifying = sorted({k.split(":")[0] for k, v in components.items() if v["raw"] is not None})
    return {
        "model": MODEL_ID,
        "H": h,
        "delta": round(delta, 4),
        "G": round(_clip(h + delta, 0, 100), 4),
        "components": components,
        "bracket_weights": dict(BRACKET_WEIGHTS),
        "family_aggregates": {
            fam: {
                "value": round(value, 4),
                "bracket_weight_sum": family_weight_sum[fam],
                "contribution_points": round(weights[fam] * value, 4),
            }
            for fam, value in sorted(family_value.items())
        },
        "dropped_duplicate_sources": sorted(dropped),
        "qualifying_families": qualifying,
        "missing_families": [f for f in ("U", "P", "Q") if f not in qualifying],
        "status": "OK" if qualifying else "BLIND_ONLY",
        "calibration": "NOT_ESTABLISHED",
        "production": "BLOCKED",
    }


def validate_context_rows(rows, *, expected=None):
    """Identity contract: unique (deck, oracle_id); returns counts/overlap."""
    keys = [(r["deck"], r["oracle_id"]) for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate oracle key in deck context")
    if expected is not None and len(rows) != expected:
        raise ValueError(f"expected {expected} rows, got {len(rows)}")
    by_deck = {}
    for deck, oid in keys:
        by_deck.setdefault(deck, set()).add(oid)
    decks = sorted(by_deck)
    from collections import Counter

    overlap = sum(1 for c in Counter(oid for _, oid in keys).values() if c > 1)
    return {
        "rows": len(rows),
        "unique_ids": len({oid for _, oid in keys}),
        "overlap": overlap,
        "per_deck": {d: len(by_deck[d]) for d in decks},
    }


def verify_sha256(data: bytes, expected_hex: str) -> bool:
    return hashlib.sha256(data).hexdigest() == expected_hex.lower()


def atomic_replace(current, candidate, validate):
    """Failed snapshot import keeps the previous valid state (T34/T37)."""
    try:
        if validate(candidate) is False:
            return current, False
    except Exception:
        return current, False
    return candidate, True
