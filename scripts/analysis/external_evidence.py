"""Model A: bounded additive external-evidence correction (ChatGPT design, 2026-12-12).

G = clamp(H + delta, 0, 100), |delta| <= 4. Blind judgment H is never mutated;
H, delta components and G are reported separately. Missing evidence yields
delta contribution None (never treated as a measured 0 for the card); if no
family qualifies, delta=0 with status NO_QUALIFYING_EVIDENCE.

Components (initial test parameters, frozen before validation):
- U usage: primary B3 cohort, shrinkage toward role reference, only the
  uncertainty-exceeding positive deviation counts:
  U_raw = min(1, max(0, L95(p_shrunk - p_role)) / 0.20), N>=100 effective decks.
- P playgroup: interval [L,U] pp, d* = L if L>0, U if U<0, else 0;
  P_raw = clip(n_eff/(n_eff+200) * d*/10, -1, 1), min group n>=200.
- Q guides: Q = sum(q_i)/(n+2) * t, q_i in {+1,-1}, t in [0,1] table fit.
Double counting: one signal per evidence_family_id; lineage_id recorded,
related sources (e.g. Archidekt/Moxfield -> EDHREC inclusion/synergy/lift)
share one family and contribute once (highest quality wins, rest flagged).
Weights U .4 / P .4 / Q .2 renormalized over qualifying families.
Simulation, price, ownership, salt, views are excluded by construction:
they have no input field here.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field

CAP = 4.0
WEIGHTS = {"U": 0.4, "P": 0.4, "Q": 0.2}
MIN_N_USAGE = 100
MIN_N_PLAYGROUP_GROUP = 200
SHRINKAGE_USAGE = 50.0      # pseudo-decks toward role reference
SHRINKAGE_PLAYGROUP = 200.0
U_SCALE = 0.20              # 20pp secured deviation = max raw signal
P_SCALE_PP = 10.0

def _clip(x, lo, hi): return max(lo, min(hi, x))

@dataclass
class Signal:
    family: str                 # "U" | "P" | "Q"
    source_id: str
    evidence_family_id: str
    lineage_id: str
    quality: float = 1.0        # tie-break within a family
    payload: dict = field(default_factory=dict)

def usage_raw(n_with: int, n_decks: int, p_role: float) -> dict:
    """Shrunk inclusion vs role/strategy reference; L95 via normal approx on shrunk p."""
    if not (0 <= n_with <= n_decks) or not (0.0 <= p_role <= 1.0):
        raise ValueError("invalid usage counts/reference")
    if n_decks < MIN_N_USAGE:
        return {"status": "BELOW_MIN_N", "raw": None, "n": n_decks, "n_with": n_with}
    p_shrunk = (n_with + SHRINKAGE_USAGE * p_role) / (n_decks + SHRINKAGE_USAGE)
    se = math.sqrt(max(p_shrunk * (1 - p_shrunk), 0.0) / n_decks)  # real n, pseudo-decks must not shrink uncertainty
    l95_dev = (p_shrunk - p_role) - 1.96 * se
    raw = min(1.0, max(0.0, l95_dev) / U_SCALE)
    return {"status": "OK", "raw": raw, "n": n_decks, "n_with": n_with, "p_shrunk": p_shrunk,
            "p_role": p_role, "l95_deviation": l95_dev}

def playgroup_raw(ci_low_pp: float, ci_high_pp: float, n_cast: int, n_library: int) -> dict:
    if not (math.isfinite(ci_low_pp) and math.isfinite(ci_high_pp)) or ci_low_pp > ci_high_pp:
        raise ValueError("invalid CI")
    n_eff = min(n_cast, n_library)
    if n_eff < MIN_N_PLAYGROUP_GROUP:
        return {"status": "BELOW_MIN_N", "raw": None, "n_eff": n_eff}
    d_star = ci_low_pp if ci_low_pp > 0 else (ci_high_pp if ci_high_pp < 0 else 0.0)
    raw = _clip(n_eff / (n_eff + SHRINKAGE_PLAYGROUP) * d_star / P_SCALE_PP, -1.0, 1.0)
    return {"status": "OK", "raw": raw, "n_eff": n_eff, "d_star_pp": d_star, "ci_pp": [ci_low_pp, ci_high_pp], "n_cast": n_cast, "n_library": n_library}

def guide_raw(votes: list[int], table_fit: float = 1.0) -> dict:
    if not votes:
        return {"status": "NO_EVIDENCE", "raw": None, "n": 0}
    if any(v not in (1, -1) for v in votes) or not (0.0 <= table_fit <= 1.0):
        raise ValueError("guide votes must be +1/-1, table_fit in [0,1]")
    raw = sum(votes) / (len(votes) + 2) * table_fit
    return {"status": "OK", "raw": raw, "n": len(votes), "votes": list(votes), "table_fit": table_fit}

_COMPUTE = {
    "U": lambda p: usage_raw(p["n_with"], p["n_decks"], p["p_role"]),
    "P": lambda p: playgroup_raw(p["ci_low_pp"], p["ci_high_pp"], p["n_cast"], p["n_library"]),
    "Q": lambda p: guide_raw(p["votes"], p.get("table_fit", 1.0)),
}

def combine(h: float, signals: list[Signal]) -> dict:
    if not (0.0 <= h <= 100.0):
        raise ValueError("H out of range")
    by_family: dict[str, Signal] = {}
    dropped = []
    for s in signals:
        if s.family not in WEIGHTS:
            raise ValueError(f"unknown family {s.family}")
        cur = by_family.get(s.evidence_family_id) or by_family.get("lineage:" + s.lineage_id)
        if cur is None or s.quality > cur.quality:
            if cur is not None: dropped.append(cur.source_id)
            by_family[s.evidence_family_id] = s; by_family["lineage:" + s.lineage_id] = s
        else:
            dropped.append(s.source_id)
    components, num, den = {}, 0.0, 0.0
    for s in {id(v): v for v in by_family.values()}.values():
        r = _COMPUTE[s.family](s.payload)
        r.update(source_id=s.source_id, evidence_family_id=s.evidence_family_id,
                 lineage_id=s.lineage_id)
        components[s.family + ":" + s.source_id] = r
        if r["raw"] is not None:
            num += WEIGHTS[s.family] * r["raw"]; den += WEIGHTS[s.family]
    if den == 0:
        return {"H": h, "delta": 0.0, "G": _clip(h, 0, 100), "components": components,
                "dropped_duplicate_sources": dropped, "status": "NO_QUALIFYING_EVIDENCE"}
    delta = _clip(CAP * num / den, -CAP, CAP)
    return {"H": h, "delta": round(delta, 3), "G": round(_clip(h + delta, 0, 100), 3),
            "components": components, "dropped_duplicate_sources": dropped, "status": "OK"}
