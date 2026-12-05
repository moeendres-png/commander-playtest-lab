#!/usr/bin/env python3
"""Evaluation of the v4 PILOT of H (Chulane, panel A/B/C plus rater X, Refs #2108), following the
plan fixed before any v4 output existed: ``docs/analysis-reports/rating_v4_plan_20261204.md``
(sections 0 to 3, 5, 6.2, 10, 11). The script changes no threshold, set, formula or rule of the
plan: every threshold is a named constant below and none is a command-line option.

Reuse (AGENTS.md section 9): the v3 script ``rating_v3_eval.py`` supplies the formula and the
aggregation (median per criterion, then ``H_ref = 0.3 E + 0.3 F + 0.2 R + 0.1 T + 0.1 K - 0.2 N``),
the output parser, ``card_ratings`` (first placement), the statistics ``icc21_k``, ``boot_ci``,
``s1``, ``s2``, ``s3``, ``s5``, ``s6``, ``s9``, the card text fields of the reference scan and the
hit classification check. What is copied is marked in a comment: the v3 functions loop over the
hard-coded raters A/B/C and the file names ``v3_*``.

Every rating is an absolute value per card; the script never compares two cards. ``H_v4`` is the
``H_ref`` of the panel-median criteria (plan E2): the free ``H`` line of a rater is reported only
(``S4_info``, ICC, distribution), no gate reads it, there is no corridor and no other variant.

Commands:

  hits         Stage 1. Prints ONLY the hits of the fixed reference list (``EARLIER``) in the
               raters' own text fields (digits outside the matched word blanked). No value, no
               aggregate is read into the output. With ``--manifest-b`` the hits of stage P-B are
               part of the same list.
  pilot        Stage 2. Refuses without the classification of exactly the recomputed hits (and its
               SHA-256 as posted). Refuses with the list of chunks to re-run (``NEU_STARTEN``)
               while an instance used more than ``TOOL_CALLS_MAX`` tool calls without being a
               fresh repeat. Then validity and chunk rules A1-A11, the I5 aggregation, the gates of
               stage P-A (S1, S2a, S2b, S3, S5, S6, S8, S9, K1, FM; S5 raw, no offset correction),
               R1 of stage P-B (only if P-A passed), X1 as a reported comparison with rater X,
               the reported figures, the result JSON, the Markdown report, the per-card file and
               the SHA-256 list of all outputs.
  guard-arm    Sets atime and mtime of every listed file (or every file below a listed folder) to
               its mtime and records path, mtime and atime. No file content is read.
  guard-check  Prints the files whose atime or mtime changed or that are missing. A read access
               shows only on a filesystem that updates atime (relatime: the first read after the
               arm shows because atime == mtime; ``noatime`` shows nothing and stays UNKNOWN).

Manifest (``rating-v4-manifest-1``, written by the Freeze PR; this script defines the contract):
  {"schema": "rating-v4-manifest-1", "phase": "pilot_a" | "pilot_b",
   "dateien": {"<file name>": "<sha256>"},
   "karten": {"<oracle_id>": {"card": str, "art": "kreatur" | "nicht_kreatur" | "land",
              "schicht": "anker" | "kaum_fair" | "FM1" | "FM2" | "FM3" | "zwillinge" | "laender"
                         | "spitze" | "grenz" | "kontrolle" | "schwer",
              "paar": 1..3 (zwillinge only),
              "anker": null | {"satz": "alt" | "neu", "zeilen": {"E": 75, ...},
                               "gestrichen": true (optional, plan section 5: no gate counts it)}}},
   "chargen": [{"k": 1, "karten": [oracle_id, ...],
                "reihenfolge": {"A": [...], "B": [...], "C": [...], "X": [...] (optional)},
                "eingabe": {"A": "<input file>", ..., "X": ...}}]}
An input file is JSON Lines ``{"seq", "oracle_id", "card", "card_block"}`` in the rater's order.
Pinned SHA-256 per phase in ``PINNED_MANIFEST_SHA256`` (set by the Freeze PR; a phase without a pin:
every command refuses). Lands carry anchor rows only for E, F, R, N.

Rater folder: ``v4_output_<R>_<k>.jsonl`` and ``v4_meta_<R>_<k>.json`` for R in A B C X, meta =
{"agent_id": str, "werkzeuge": int, "dauer_s": number, "frisch_wiederholt": bool,
"guard_verstoss": bool}. No transcript files exist (plan section 3). Freeze guard: a checksum list
in ``sha256sum`` format over exactly these files; an unlisted, missing, unknown or changed file
stops everything before any output line is parsed.

Output contract (v3 I3): per card a card line, then one line per criterion E, F, T, R, K, N, then
the free ``H`` line. Values are integers 0-100; non-multiples of 5 are rounded half up and counted.

Run log (``--run-log``; it may hold model IDs, which are never written to any output):
{"laufprotokoll_vorhanden": bool, "hash_kommentar": str, "skript_vor_oeffnen_committet": bool,
"hashes_vor_oeffnen_gepostet": bool, "a8_abweichungen": [str],
"instanzen": {"A:1": {"modell_id", "stufe", "version", "aufwand", "a2_verstoesse_frueher": int}},
"instanzen_b": {...}}. A missing key takes the strict consequence (A3, 'unbekannt', or a refusal
where the freeze list shows an instance frozen more than once).

Standard library only, deterministic (two runs give byte-identical files): every interval uses a
fresh ``random.Random(20261127)`` and 2000 draws (95 % percentile); no time stamps, base names.

Usage:
  python3 scripts/analysis/rating_v4_eval.py hits --manifest M --inputs-dir I --rater-dir R \\
      --checksums SUMS [--manifest-b MB --inputs-dir-b IB --rater-dir-b RB --checksums-b SB] \\
      --out hits.json
  python3 scripts/analysis/rating_v4_eval.py pilot <hits args> --hits hits.json \\
      --classification C --classification-sha256 X [--run-log L] [--old-ratings POOLED] \\
      --out result.json --report report.md --h-out h_v4_pilot.jsonl --sums-out SHA256SUMS
  python3 scripts/analysis/rating_v4_eval.py guard-arm --list FILE --out STATE.json
  python3 scripts/analysis/rating_v4_eval.py guard-check --state STATE.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rating_v3_eval as v3  # v3 script: formula, aggregation, statistics, parser

SCHEMA_MANIFEST = "rating-v4-manifest-1"
SCHEMA_HITS = "rating-v4-verweis-treffer-1"
SCHEMA_RESULT = "rating-v4-pilot-auswertung-1"
SCHEMA_GUARD = "rating-v4-zugriffsprobe-1"
PHASES = ("pilot_a", "pilot_b")
TAGS = {"pilot_a": "a", "pilot_b": "b"}
PANEL = v3.RATERS  # A, B, C
RATER_X = "X"
CRITERIA = v3.CRITERIA
LAND_CRITERIA = ("E", "F", "R", "N")
KINDS = v3.KINDS
RATER_PAIRS = v3.RATER_PAIRS
SCHICHTEN = (
    "anker", "kaum_fair", "FM1", "FM2", "FM3", "zwillinge", "laender", "spitze", "grenz",
    "kontrolle", "schwer",
)  # fmt: skip
TWIN_PAIRS = (1, 2, 3)
UNKNOWN = v3.UNKNOWN
OK = v3.OK
FAIL = v3.FAIL

# Seeds and draws (plan sections 5 and 14). None is a command-line option.
SEED_BOOT = v3.SEED_BOOT
DRAWS = v3.DRAWS

# Gates of stage P-A (plan section 5). Comparison operators are part of the rule. The v3 values
# are used by the v3 functions this script calls: the tests pin them against the plan numbers.
S1_POINT_MIN = v3.S1_POINT_MIN  # ICC(2,1) of A, B, C on H_ref >= 0.87 ...
S1_LOWER_MIN = v3.S1_LOWER_MIN  # ... and lower 95 % bound >= 0.80
S2A_SHARE_MAX = 0.05  # S2a: mean over the three rater pairs of the share |dH| >= gap, <= 5 %
S2A_BIG_GAP = 15.0
S2B_MEAN_MIN = 0.87  # S2b: Spearman between rater pairs: mean >= 0.87 ...
S2B_MIN_MIN = 0.83  # ... and minimum >= 0.83
S3_SD_MAX = v3.S3_SD_MAX
S3_CRIT = v3.S3_CRIT
S5_MAE_MAX = v3.S5_MAE_MAX  # S5 raw (no bias correction in the pilot): MAE <= 6
S6_SLOPE_MAX = v3.S6_SLOPE_MAX
S6_CRIT = v3.S6_CRIT
S8_MAX = v3.S8_MAX  # counting hits + guard violations + tool-count invalid chunks: 0
S9_R_MAX = v3.S9_R_MAX
TOOL_CALLS_MAX = 12  # S8 (c): more tool calls than this is conspicuous (plan section 3 no. 3)
K1_BIG_GAP = 15.0  # K1: share |H_panel - H_alt| >= 15 <= 15 % ...
K1_SHARE_MAX = 0.15
K1_SHIFT_MAX = 4.0  # ... and |mean(H_panel - H_alt)| <= 4.0
FM_CAPS: dict[str, dict[str, int]] = {
    "FM1": {"F": 50, "K": 25, "H": 40},
    "FM2": {"K": 30, "F": 60, "H": 50},
    "FM3": {"K": 55, "F": 75, "H": 65},
}
FM_CAP_ORDER = ("F", "K", "H")
FM_MAX_SHARE = (
    0.10  # FM: at most 10 % of the units (2 of the 21 of the plan; floor, see fm_allowed)
)
TWIN_MAX = 10.0  # twin pair unit violated when |dH| > 10 ...
TWIN_FAIL = 15.0  # ... and the gate fails with a pair above 15
R1_ICC_MIN = 0.94  # R1 (stage P-B): ICC(2,1) of the panel-median H >= 0.94 ...
R1_SHARE_MAX = 0.03  # ... and share |dH| >= 15 <= 3 %
R1_BIG_GAP = 15.0
# X1 thresholds of the FULL run (plan section 7). Printed next to the pilot value for orientation
# only; in the pilot X is reported and gates nothing.
X1_ICC_POINT_MIN = 0.85
X1_ICC_LOWER_MIN = 0.78
X1_SPEARMAN_MIN = 0.85
X1_SHIFT_MAX = 6.0
X1_SHARE_MAX = 0.12
X1_BIG_GAP = 15.0
S4_INFO_GAP = 15.0  # S4_info: share |H_free - H_ref| > 15 per rater (information only)
MARK_SHARP_MAX = 10.0  # mark 'scharf': range < 10; 'mittel': 10 to < 15; 'unscharf': >= 15
MARK_MID_MAX = 15.0
TOP_H = 75.0  # reported: does a panel-median H >= 75 occur
PILOT_CHUNKS = v3.PILOT_CHUNKS
MAX_CHUNK_CARDS = v3.MAX_CHUNK_CARDS
MAX_STRUCK_ANCHORS = 3  # plan section 5: one pre-pilot defect scan strikes at most three anchors
A1_VALID_SHARE = v3.A1_VALID_SHARE
A5_FORMAT_SHARE = v3.A5_FORMAT_SHARE
A11_MIN_VALID_CHUNKS = v3.A11_MIN_VALID_CHUNKS
MUSS_A = ("S1", "S2a", "S2b", "S3", "S5", "S6", "S8", "S9", "K1", "FM")
RUN_LOG_INSTANCE_FIELDS = ("modell_id", "stufe", "version", "aufwand")
META_KEYS = ("agent_id", "werkzeuge", "dauer_s", "frisch_wiederholt", "guard_verstoss")
S8_NOTE = "Indiz, nicht Beweis"

# Pins. The manifests are committed by the Freeze PR (``pilot/pilot_<a|b>_inputs/``); their SHA-256
# is entered here (by phase) before any v4 output is opened. A phase without a pin is refused.
# Seed of both draws: int("850578a6", 16), the merge commit of PR-B2 (#2114), plan section 5.
PINNED_MANIFEST_SHA256: dict[str, str] = {
    "pilot_a": "703d3fc4ed77ea810c23460da36f33c44e5bf4f4e9796e82c91b0def30ffb2f8",
    "pilot_b": "cc8bf46f43e6506c6739ff1142de5066e8551c37312067edfacca51a92d7d826",
}
POOLED_SHA256 = v3.POOLED_SHA256  # pooled.jsonl of the old runs (K1), pinned in full

RefusedError = v3.RefusedError
sha256_bytes = v3.sha256_bytes
sha256_file = v3.sha256_file
load_jsonl = v3.load_jsonl
clean = v3.clean
dumps = v3.dumps
parse_checksums = v3.parse_checksums
icc21_k = v3.icc21_k
h_ref = v3.h_ref
aggregate = v3.aggregate
s1 = v3.s1
nan_none = v3.nan_none


def inst(r: str, k: int) -> str:
    return f"{r}:{k}"


# ---------------------------------------------------------------- comparison helpers


def r9(x: float) -> float:
    """Float noise (0.3 * 50 = 15.000000000000002) must not move a value across a threshold."""
    return round(x, 9)


def meets_max(value: float, limit: float) -> bool:
    return round(value, 12) <= round(limit, 12)


def meets_min(value: float, limit: float) -> bool:
    return round(value, 12) >= round(limit, 12)


def ge(value: float, limit: float) -> bool:
    return r9(value) >= limit


def status(ok: bool | None) -> str:
    return v3.status(ok)


def mean_or_none(values: Sequence[float]) -> float | None:
    return statistics.fmean(values) if values else None


def mark_of(spread: float | None) -> str | None:
    """Uncertainty mark of a card from the range over the raters on H_ref (plan section 6.3)."""
    if spread is None:
        return None
    if r9(spread) < MARK_SHARP_MAX:
        return "scharf"
    return "mittel" if r9(spread) < MARK_MID_MAX else "unscharf"


# ---------------------------------------------------------------- gates computed from plain inputs


def s2a(rows: Sequence[Sequence[float]]) -> dict[str, Any]:
    """S2a: mean over the three rater pairs of the share of cards with |H_i - H_j| >= 15; <= 5 %
    (inclusive). ``rows``: per card H_ref of A, B, C."""
    n = len(rows)
    out: dict[str, Any] = {"n": n, "paare": {}, "anteil": None, "status": UNKNOWN,
                           "schwelle": {"anteil_max": S2A_SHARE_MAX, "luecke": S2A_BIG_GAP}}  # fmt: skip
    if n == 0:
        return out
    total = 0
    for a, b in RATER_PAIRS:
        i, j = PANEL.index(a), PANEL.index(b)
        big = sum(ge(abs(r[i] - r[j]), S2A_BIG_GAP) for r in rows)
        out["paare"][f"{a}-{b}"] = {"n_gross": big, "anteil": big / n}
        total += big
    share = total / (len(RATER_PAIRS) * n)  # equals the mean of the three pair shares
    out["anteil"] = share
    out["status"] = status(meets_max(share, S2A_SHARE_MAX))
    return out


def judge_s2b(rhos: Sequence[float | None]) -> str:
    """Mean of the three pair Spearmans >= 0.87 AND the smallest >= 0.83."""
    vals = list(rhos)
    if len(vals) != len(RATER_PAIRS) or any(v is None or math.isnan(v) for v in vals):
        return UNKNOWN
    known = [float(v) for v in vals if v is not None]
    ok = meets_min(math.fsum(known) / len(known), S2B_MEAN_MIN) and meets_min(
        min(known), S2B_MIN_MIN
    )
    return status(ok)


def s2b(rows: Sequence[Sequence[float]]) -> dict[str, Any]:
    """S2b: Spearman of H_ref between the rater pairs; mean >= 0.87 AND minimum >= 0.83."""
    out: dict[str, Any] = {"n": len(rows), "paare": {}, "mittel": None, "minimum": None,
                           "schwelle": {"mittel_min": S2B_MEAN_MIN, "minimum_min": S2B_MIN_MIN}}  # fmt: skip
    rhos: list[float | None] = []
    for a, b in RATER_PAIRS:
        i, j = PANEL.index(a), PANEL.index(b)
        rho = (
            nan_none(v3.w1.spearman([r[i] for r in rows], [r[j] for r in rows]))
            if len(rows) >= 3
            else None
        )
        rhos.append(rho)
        out["paare"][f"{a}-{b}"] = {"spearman": rho}
    known = [x for x in rhos if x is not None]
    if len(known) == len(rhos):
        out["mittel"], out["minimum"] = math.fsum(known) / len(known), min(known)
    out["status"] = judge_s2b(rhos)
    return out


def s5_gate(terms: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """S5 raw: MAE of the median aggregate against the anchor rows, first placement, <= 6. No
    offset, bias or rater correction exists in the pilot (plan section 6.2)."""
    res = v3.s5(terms)
    mae = res["mae"]
    ok = None if mae is None or res["n_terme"] < res["N_terme"] else meets_max(mae, S5_MAE_MAX)
    res["status"] = status(ok)
    res["je_rater"] = {r: res[f"mae_rater_{r}"] for r in PANEL}
    res["je_art"] = {}
    for kd in KINDS:
        e = [abs(t["aggregat"] - t["ankerwert"]) for t in terms
             if t["aggregat"] is not None and t.get("art") == kd]  # fmt: skip
        if any(t.get("art") == kd for t in terms):
            res["je_art"][kd] = {"n": len(e), "mae": mean_or_none(e)}
    return res


def k1(pairs: Sequence[tuple[float, float] | None]) -> dict[str, Any]:
    """K1: control cards; share |H_panel - H_alt| >= 15 <= 15 % AND |mean shift| <= 4.0. A card
    without a panel value or without an old value makes the gate 'unbekannt'."""
    n = len(pairs)
    known = [p for p in pairs if p is not None]
    out: dict[str, Any] = {"n": n, "n_bekannt": len(known), "anteil_ge15": None,
                           "mittlere_verschiebung": None,
                           "schwelle": {"anteil_max": K1_SHARE_MAX, "verschiebung_max": K1_SHIFT_MAX,
                                        "luecke": K1_BIG_GAP}}  # fmt: skip
    if known:
        d = [a - b for a, b in known]
        out["anteil_ge15"] = sum(ge(abs(x), K1_BIG_GAP) for x in d) / len(d)
        out["mittlere_verschiebung"] = statistics.fmean(d)
    if n == 0 or len(known) < n:
        out["status"] = UNKNOWN
    else:
        out["status"] = status(
            meets_max(out["anteil_ge15"], K1_SHARE_MAX)
            and meets_max(abs(out["mittlere_verschiebung"]), K1_SHIFT_MAX)
        )
    return out


def fm_unit_caps(schicht: str, vals: Mapping[str, float]) -> list[str]:
    """The caps of the unit that are exceeded (a cap is inclusive: F <= 50 holds at 50)."""
    caps = FM_CAPS[schicht]
    return [c for c in FM_CAP_ORDER if c in caps and r9(vals[c]) > caps[c]]


def fm_allowed(n_units: int) -> int:
    """floor(10 % of the units), exact in integers: 21 units give 2, 18 give 1, 10 give 1, 9 give 0."""
    return n_units // 10


def fm(karten: Mapping[str, Mapping[str, Any]],
       medians: Mapping[str, Mapping[str, float] | None]) -> dict[str, Any]:  # fmt: skip
    """FM: units = every FM1/FM2/FM3 card and every twin pair, on the panel-median F, K and
    H = H_ref. Gate: at most floor(10 % of the units) violated units (2 of 21; fewer units when a class
    is short, nachtrag 0) AND no twin pair with |dH| > 15. A unit without a
    value is unknown; three known violations or a twin pair above 15 fail regardless."""
    singles = sorted(o for o, c in karten.items() if c.get("schicht") in FM_CAPS)
    pairs: dict[int, list[str]] = {}
    for o, c in sorted(karten.items()):
        if c.get("schicht") == "zwillinge":
            pairs.setdefault(int(c["paar"]), []).append(o)
    violated: list[dict[str, Any]] = []
    unknown: list[str] = []
    twin_over: list[int] = []
    for o in singles:
        m = medians.get(o)
        if m is None:
            unknown.append(o)
            continue
        caps = fm_unit_caps(str(karten[o]["schicht"]), m)
        if caps:
            violated.append({"einheit": o, "card": karten[o].get("card", o),
                             "schicht": karten[o]["schicht"], "obergrenzen": caps,
                             "werte": {c: m[c] for c in FM_CAP_ORDER}})  # fmt: skip
    for p in sorted(pairs):
        members = pairs[p]
        ms = [medians.get(o) for o in members]
        if len(members) != 2 or any(m is None for m in ms):
            unknown.append(f"paar {p}")
            continue
        d = abs(ms[0]["H"] - ms[1]["H"])  # type: ignore[index]
        if r9(d) > TWIN_FAIL:
            twin_over.append(p)
        if r9(d) > TWIN_MAX:
            violated.append({"einheit": f"paar {p}", "paar": p, "schicht": "zwillinge",
                             "karten": [karten[o].get("card", o) for o in members],
                             "obergrenzen": ["twin_dH"], "abs_dH": d})  # fmt: skip
    violated.sort(key=lambda v: str(v["einheit"]))
    n_units = len(singles) + len(pairs)
    allowed = fm_allowed(n_units)
    failed = len(violated) > allowed or bool(twin_over)
    if failed:
        st = FAIL
    elif unknown or n_units == 0:
        st = UNKNOWN
    else:
        st = OK
    return {"n_einheiten": n_units, "verstoesse": len(violated), "verletzte_einheiten": violated,
            "zwilling_ueber_15": twin_over, "einheiten_ohne_wert": unknown, "status": st,
            "schwelle": {"verstoesse_max": allowed, "anteil_max": FM_MAX_SHARE, "zwilling_max": TWIN_MAX,
                         "zwilling_fail": TWIN_FAIL, "obergrenzen": FM_CAPS}}  # fmt: skip


def judge_r1(icc: float | None, n_big: int, n: int) -> str:
    if icc is None or math.isnan(icc) or n <= 0:
        return UNKNOWN
    return status(meets_min(icc, R1_ICC_MIN) and meets_max(n_big / n, R1_SHARE_MAX))


def r1(pairs: Sequence[tuple[float, float]], draws: int) -> dict[str, Any]:
    """R1: test-retest of the panel-median H (stage P-A against P-B): ICC(2,1) >= 0.94 AND share
    |dH| >= 15 <= 3 %."""
    n = len(pairs)
    out: dict[str, Any] = {"n": n, "icc21": None, "ci95": [None, None], "anteil_ge15": None,
                           "mittlere_abs_diff": None, "verzerrung": None,
                           "schwelle": {"icc_min": R1_ICC_MIN, "anteil_max": R1_SHARE_MAX,
                                        "luecke": R1_BIG_GAP}}  # fmt: skip
    if n < 3:
        out["status"] = UNKNOWN
        return out
    rows = [[a, b] for a, b in pairs]
    icc = nan_none(icc21_k(rows))
    big = sum(ge(abs(a - b), R1_BIG_GAP) for a, b in pairs)
    out.update({"icc21": icc, "ci95": v3.boot_ci(rows, icc21_k, draws), "n_gross": big,
                "anteil_ge15": big / n,
                "mittlere_abs_diff": statistics.fmean(abs(a - b) for a, b in pairs),
                "verzerrung": statistics.fmean(b - a for a, b in pairs)})  # fmt: skip
    out["status"] = judge_r1(icc, big, n)
    return out


def distribution(values: Sequence[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mittel": None, "median": None, "p90": None, "max": None}
    srt = sorted(values)
    return {"n": len(srt), "mittel": statistics.fmean(srt), "median": statistics.median(srt),
            "p90": srt[min(len(srt) - 1, math.ceil(0.9 * len(srt)) - 1)], "max": srt[-1]}  # fmt: skip


# ---------------------------------------------------------------- manifest, freeze guard


def output_name(r: str, k: int) -> str:
    return f"v4_output_{r}_{k}.jsonl"


def meta_name(r: str, k: int) -> str:
    return f"v4_meta_{r}_{k}.json"


def chunk_raters(ch: Mapping[str, Any]) -> tuple[str, ...]:
    return (*PANEL, RATER_X) if RATER_X in ch["reihenfolge"] else PANEL


def manifest_raters(man: Mapping[str, Any]) -> tuple[str, ...]:
    return (*PANEL, RATER_X) if RATER_X in man["chargen"][0]["reihenfolge"] else PANEL


def _check_card(o: str, c: Any) -> None:
    if not isinstance(c, dict) or c.get("art") not in KINDS:
        raise RefusedError(f"card {o}: missing or without art in {KINDS}")
    schicht = c.get("schicht")
    if schicht not in SCHICHTEN:
        raise RefusedError(f"card {o}: 'schicht' must be one of {SCHICHTEN}")
    if schicht == "zwillinge":
        paar = c.get("paar")
        if not isinstance(paar, int) or isinstance(paar, bool) or paar not in TWIN_PAIRS:
            raise RefusedError(f"card {o}: twins need an integer 'paar' in {TWIN_PAIRS}")
    anchor = c.get("anker")
    if (anchor is not None) != (schicht == "anker"):
        raise RefusedError(f"card {o}: 'anker' is set exactly when schicht is 'anker'")
    if anchor is None:
        return
    rows = anchor.get("zeilen") if isinstance(anchor, dict) else None
    allowed = LAND_CRITERIA if c["art"] == "land" else CRITERIA
    if (
        not isinstance(rows, dict) or not rows or anchor.get("satz") not in ("alt", "neu")
        or any(x not in CRITERIA or not isinstance(v, int) or isinstance(v, bool)
               for x, v in rows.items())
        or not isinstance(anchor.get("gestrichen", False), bool)
    ):  # fmt: skip
        raise RefusedError(
            f"anchor {o}: needs satz alt/neu, integer lines E..N, boolean gestrichen"
        )
    if any(x not in allowed for x in rows):
        raise RefusedError(f"anchor {o}: land anchors take only {LAND_CRITERIA}")


def load_manifest(path: Path, expect: str) -> dict[str, Any]:
    digest = sha256_file(path) if path.exists() else "missing"
    try:
        man = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RefusedError(f"manifest unreadable: {exc}") from exc
    if not isinstance(man, dict) or man.get("schema") != SCHEMA_MANIFEST:
        raise RefusedError(f"manifest schema is not {SCHEMA_MANIFEST}")
    phase = man.get("phase")
    if phase not in PHASES:
        raise RefusedError(f"manifest phase must be one of {PHASES}")
    if phase != expect:
        raise RefusedError(f"manifest phase is {phase}, this stage needs {expect}")
    pinned = PINNED_MANIFEST_SHA256.get(str(phase))
    if not pinned:
        raise RefusedError(
            f"no pinned manifest SHA-256 for phase {phase}: commit it in PINNED_MANIFEST_SHA256 "
            "before any v4 output is opened"
        )
    if digest != pinned:
        raise RefusedError(f"manifest {path.name}: {digest} != pinned {pinned}")
    cards, chunks = man.get("karten"), man.get("chargen")
    if not isinstance(cards, dict) or not isinstance(chunks, list) or not chunks:
        raise RefusedError("manifest needs 'karten' and 'chargen'")
    if len(chunks) != PILOT_CHUNKS:
        raise RefusedError(f"a pilot manifest must have {PILOT_CHUNKS} chunks")
    seen_plain: Counter[str] = Counter()
    twins: dict[int, list[str]] = {}
    ks = []
    with_x = RATER_X in chunks[0].get("reihenfolge", {})
    for ch in chunks:
        k, ids = ch.get("k"), ch.get("karten")
        ks.append(k)
        if not isinstance(k, int) or not isinstance(ids, list) or not ids:
            raise RefusedError("each chunk needs an integer k and a card list")
        if len(ids) > MAX_CHUNK_CARDS or len(set(ids)) != len(ids):
            raise RefusedError(f"chunk {k}: more than {MAX_CHUNK_CARDS} cards or a card twice")
        order, eing = ch.get("reihenfolge", {}), ch.get("eingabe", {})
        want = (*PANEL, RATER_X) if with_x else PANEL
        if set(order) != set(want) or not isinstance(eing, dict) or set(eing) - set(want):
            raise RefusedError(f"chunk {k}: raters {want} in all chunks or none for X")
        for r in want:
            if not isinstance(order.get(r), list) or sorted(order[r]) != sorted(ids):
                raise RefusedError(f"chunk {k}: order of rater {r} is no permutation of its cards")
            if not isinstance(eing.get(r), str):
                raise RefusedError(f"chunk {k}: no input file for rater {r}")
        for o in ids:
            _check_card(o, cards.get(o))
            if cards[o].get("anker") is None:
                seen_plain[o] += 1
                if cards[o]["schicht"] == "zwillinge":
                    twins.setdefault(int(cards[o]["paar"]), []).append(o)
    if ks != sorted(set(ks)):
        raise RefusedError("chunk numbers must be unique and ascending")
    twice = sorted(o for o, n in seen_plain.items() if n > 1)
    if twice:
        raise RefusedError(f"non-anchor cards in more than one chunk: {twice}")
    struck = sorted(
        o for o in {o for ch in chunks for o in ch["karten"]}
        if (cards[o].get("anker") or {}).get("gestrichen")
    )  # fmt: skip
    if len(struck) > MAX_STRUCK_ANCHORS:
        raise RefusedError(
            f"{len(struck)} anchors struck ({struck}): the one defect scan strikes at most "
            f"{MAX_STRUCK_ANCHORS}; more means the anchor set is rebuilt, not struck"
        )
    bad_pairs = sorted(p for p, members in twins.items() if len(members) != 2)
    if bad_pairs:
        raise RefusedError(f"twin pair {bad_pairs}: every pair needs exactly two cards")
    man["_sha256"] = digest
    return man


def check_stage_pair(a: Mapping[str, Any], b: Mapping[str, Any]) -> None:
    """Stage P-B retests the same non-anchor cards (other chunk composition) with the same anchor
    set (plan section 5, step 2: unchanged guide, generator and anchor set)."""

    def split(man: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        used = {o for ch in man["chargen"] for o in ch["karten"]}
        plain = {o: man["karten"][o] for o in used if man["karten"][o].get("anker") is None}
        anch = {o: man["karten"][o] for o in used if man["karten"][o].get("anker") is not None}
        return plain, anch

    pa, aa = split(a)
    pb, ab = split(b)
    if set(pa) != set(pb):
        raise RefusedError(
            "stage P-B must rate the same non-anchor cards as P-A: "
            f"only in A {sorted(set(pa) - set(pb))}, only in B {sorted(set(pb) - set(pa))}"
        )
    if {o: c["anker"] for o, c in aa.items()} != {o: c["anker"] for o, c in ab.items()}:
        raise RefusedError("stage P-B must use the same anchor cards and rows as P-A")
    if any(pa[o]["schicht"] != pb[o]["schicht"] for o in pa):
        raise RefusedError("stage P-B changes the schicht of a card")


def verify_inputs(man: Mapping[str, Any], inputs_dir: Path) -> dict[str, str]:
    """Every file named in the manifest byte-identical; the v3 check covers A, B, C inputs, the
    input files of rater X must be pinned in ``dateien`` as well."""
    out = v3.verify_inputs(man, inputs_dir)
    named = {str(ch["eingabe"][RATER_X]) for ch in man["chargen"] if RATER_X in ch["eingabe"]}
    missing_pin = sorted(named - set(man["dateien"]))
    if missing_pin:
        raise RefusedError(f"input files without SHA-256 in the manifest: {missing_pin}")
    return out


def freeze_guard(man: Mapping[str, Any], rater_dir: Path,
                 checksums: Mapping[str, Sequence[str]]) -> dict[str, str]:  # fmt: skip
    """Copy of the v3 guard (its names and raters are hard-coded): every present output and meta
    file of this manifest against the frozen list, before any line is parsed."""
    expected = {
        fn(r, ch["k"]) for ch in man["chargen"] for r in chunk_raters(ch)
        for fn in (output_name, meta_name)
    }  # fmt: skip
    present = {p.name for p in rater_dir.iterdir() if p.is_file() and p.name.startswith("v4_")}
    problems: list[str] = []
    frozen: dict[str, str] = {}
    for name in sorted(expected | present):
        listed = checksums.get(name)
        path = rater_dir / name
        if name not in expected:
            problems.append(f"{name}: no output or meta file of this manifest")
            continue
        if not path.exists():
            if listed:
                problems.append(f"{name}: listed as frozen but missing")
            continue
        digest = sha256_file(path)
        if not listed:
            problems.append(f"{name}: present but not frozen (not in the checksum list)")
        elif digest != listed[-1]:
            problems.append(f"{name}: SHA-256 {digest} differs from the last frozen hash")
        else:
            frozen[name] = digest
    unknown = sorted(set(checksums) - expected)
    if unknown:
        problems.append(f"checksum list names files outside this manifest: {unknown}")
    if problems:
        raise RefusedError("freeze guard: " + "; ".join(problems))
    return frozen


def read_meta(path: Path) -> dict[str, Any] | None:
    """The instance meta, or None when it is not valid (then S8 stays unknown)."""
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(meta, dict) or any(k not in meta for k in META_KEYS):
        return None
    w, d = meta["werkzeuge"], meta["dauer_s"]
    if (
        not isinstance(meta["agent_id"], str) or not meta["agent_id"].strip()
        or not isinstance(w, int) or isinstance(w, bool) or w < 0
        or not isinstance(d, int | float) or isinstance(d, bool) or d < 0
        or not isinstance(meta["frisch_wiederholt"], bool)
        or not isinstance(meta["guard_verstoss"], bool)
    ):  # fmt: skip
        return None
    return {k: meta[k] for k in META_KEYS if k != "agent_id"}


@dataclass
class Stage:
    """One loaded stage (P-A or P-B)."""

    tag: str
    man: dict[str, Any]
    in_hashes: dict[str, str]
    frozen: dict[str, str]
    checksums: dict[str, list[str]]
    checksums_sha256: str
    data: dict[str, dict[int, dict[str, Any]]]
    metas: dict[str, dict[str, Any] | None] = field(default_factory=dict)

    @property
    def raters(self) -> tuple[str, ...]:
        return manifest_raters(self.man)

    @property
    def chunk_ks(self) -> list[int]:
        return [ch["k"] for ch in self.man["chargen"]]


@dataclass(frozen=True)
class PhasePaths:
    manifest: Path
    inputs_dir: Path
    rater_dir: Path
    checksums: Path


# ---------------------------------------------------------------- loading outputs (I3 contract)


def load_all(
    man: Mapping[str, Any], inputs_dir: Path, rater_dir: Path, frozen: Mapping[str, str]
) -> dict[str, dict[int, dict[str, Any]]]:
    """Copy of the v3 loader for A, B, C and X: per rater and chunk the parsed output (all cards
    missing without a frozen output) plus the input rows, checked against the manifest order."""
    out: dict[str, dict[int, dict[str, Any]]] = {r: {} for r in manifest_raters(man)}
    for ch in man["chargen"]:
        k = ch["k"]
        for r in chunk_raters(ch):
            order = [str(o) for o in ch["reihenfolge"][r]]
            inputs = load_jsonl(inputs_dir / ch["eingabe"][r])
            if [i.get("oracle_id") for i in inputs] != order:
                raise RefusedError(f"chunk {k}, rater {r}: input order differs from the manifest")
            name = output_name(r, k)
            present = name in frozen
            lines = (rater_dir / name).read_text(encoding="utf-8").splitlines() if present else []
            parsed = v3.parse_output(lines, order)
            parsed.update({"present": present, "n_lines": len(lines),
                           "blocks": {str(i["oracle_id"]): str(i.get("card_block", "")) for i in inputs}})  # fmt: skip
            out[r][k] = parsed
    return out


def load_stage(paths: PhasePaths, expect: str, man: Mapping[str, Any] | None = None) -> Stage:
    man = dict(man) if man is not None else load_manifest(paths.manifest, expect)
    in_hashes = verify_inputs(man, paths.inputs_dir)
    sums_text = paths.checksums.read_text(encoding="utf-8")
    checksums = parse_checksums(sums_text)
    frozen = freeze_guard(man, paths.rater_dir, checksums)
    data = load_all(man, paths.inputs_dir, paths.rater_dir, frozen)
    metas: dict[str, dict[str, Any] | None] = {}
    for ch in man["chargen"]:
        for r in chunk_raters(ch):
            if meta_name(r, ch["k"]) in frozen:
                metas[inst(r, ch["k"])] = read_meta(paths.rater_dir / meta_name(r, ch["k"]))
    return Stage(TAGS[expect], man, in_hashes, frozen, checksums, sha256_bytes(sums_text.encode()),
                 data, metas)  # fmt: skip


def load_stages(pa: PhasePaths, pb: PhasePaths | None) -> list[Stage]:
    man_a = load_manifest(pa.manifest, "pilot_a")
    man_b = load_manifest(pb.manifest, "pilot_b") if pb is not None else None
    if man_b is not None:
        check_stage_pair(man_a, man_b)
    stages = [load_stage(pa, "pilot_a", man_a)]
    if pb is not None and man_b is not None:
        stages.append(load_stage(pb, "pilot_b", man_b))
    return stages


def restart_list(
    stages: Sequence[Stage],
    cls: Mapping[str, Mapping[str, Any]] | None = None,
    hits: Sequence[Mapping[str, Any]] = (),
) -> list[str]:
    """Instances above the tool-call limit that are not a fresh repeat: S8 (c), NEU_STARTEN.

    A restart never hides a blindness violation (plan section 3 no. 2: an access makes the chunk
    invalid, A2): an instance with ``guard_verstoss`` or with a counting reference hit is NOT
    offered a restart, it stays in the evaluation as an A2 violation (stage_core counts it)."""
    counting = {
        (h["phase"], h["rater"], h["charge"])
        for h in hits
        if cls is not None and cls[h["id"]]["zaehlt"]
    }
    out = []
    for st in stages:
        for key, meta in sorted(st.metas.items()):
            rater0, _, chunk0 = key.partition(":")
            if (
                meta and not meta["frisch_wiederholt"]
                and len(st.checksums.get(output_name(rater0, int(chunk0)), [])) > 1
            ):  # fmt: skip
                raise RefusedError(
                    f"{key} (stage {st.tag}) was frozen more than once but its meta says "
                    "frisch_wiederholt false: a repeat must be flagged, else a second restart "
                    "would be offered (plan section 3 no. 3: a second case is invalid)"
                )
            if not meta or meta["werkzeuge"] <= TOOL_CALLS_MAX or meta["frisch_wiederholt"]:
                continue
            rater, _, chunk = key.partition(":")
            if meta["guard_verstoss"] or (f"pilot_{st.tag}", rater, int(chunk)) in counting:
                continue
            out.append(key if st.tag == "a" else f"pilot_b/{key}")
    return out


# ---------------------------------------------------------------- stage 1: reference hits


def find_hits(st: Stage) -> list[dict[str, Any]]:
    """Copy of the v3 scan for A, B, C and X without final replies (v4 has no transcript): the
    rater's own text fields through the v3 field list and the reference regex."""
    hits: list[dict[str, Any]] = []
    phase = f"pilot_{st.tag}"

    def add(r: str, k: int, pos: int, oid: str, fld: str, text: str) -> None:
        for m in v3.EARLIER.finditer(text):
            sent = v3.ev2.sentence_at(text, m.start())
            off = text.find(sent)
            keep = (m.start() - off, m.end() - off) if off >= 0 else None
            hits.append({
                "id": f"p{st.tag}:{r}:{k}:{pos}:{fld}:{m.start()}", "phase": phase, "rater": r,
                "charge": k, "pos": pos, "oracle_id": oid, "feld": fld, "treffer": m.group(0),
                "satz": v3.blank_digits(sent, keep),
            })  # fmt: skip

    for r in st.raters:
        for k in sorted(st.data[r]):
            ch = st.data[r][k]
            for c in ch["cards"]:
                row = c["card_row"]
                if isinstance(row, Mapping):
                    for fld, text in v3.card_fields(row):
                        add(r, k, c["pos"], c["oracle_id"], fld, text)
                for obj in c["lines"]:
                    if isinstance(obj, Mapping):
                        crit = str(obj.get("criterion", "?"))
                        if "note" in obj:
                            add(r, k, c["pos"], c["oracle_id"], f"{crit}.note", str(obj["note"]))
                        for extra in sorted(
                            str(x) for x in obj if x not in v3.CRIT_KEYS and x != "oracle_id"
                        ):
                            add(r, k, c["pos"], c["oracle_id"], f"{crit}.{extra}", str(obj[extra]))
                if not c["valid"]:
                    for i, line in enumerate(c["raw"]):
                        add(r, k, c["pos"], c["oracle_id"], f"rohzeile[{i}]",
                            v3._VALUE_JSON.sub(r'"\1": "-"', line))  # fmt: skip
            for i, line in enumerate(ch["orphans"]):
                add(r, k, 0, "", f"ohne_karte[{i}]", v3._VALUE_JSON.sub(r'"\1": "-"', line))
    return hits


def render_hits(hits: Sequence[Mapping[str, Any]], stages: Sequence[Stage]) -> bytes:
    outputs = {
        f"pilot_{st.tag}": {
            n: v for n, v in sorted(st.frozen.items()) if n.startswith("v4_output_")
        }
        for st in stages
    }
    doc = {
        "schema": SCHEMA_HITS, "regex": v3.EARLIER.pattern,
        "felder": "Kartenzeile reason, uncertainty, rule_claims[].claim, pattern_check[].why, unbekannte Felder; "
                  "note je Kriterienzeile; Rohzeilen ungueltiger Karten (Werte geschwaerzt); nie quote",
        "eingefrorene_ausgaben_sha256": outputs, "n_treffer": len(hits), "treffer": list(hits),
        "hinweis": "Nur Verweis-Treffer; Ziffern ausserhalb des Treffers geschwaerzt; keine Bewertung. "
                   "Jeder Treffer wird von Hand eingestuft (zaehlt / zaehlt nicht + a-c, Zweifel zaehlt).",
    }  # fmt: skip
    return dumps(doc).encode("utf-8")


def run_hits(
    pa: PhasePaths, pb: PhasePaths | None
) -> tuple[bytes, list[dict[str, Any]], list[Stage]]:
    stages = load_stages(pa, pb)
    hits = [h for st in stages for h in find_hits(st)]
    return render_hits(hits, stages), hits, stages


def gate_classification(
    hits_bytes: bytes, hits: Sequence[Mapping[str, Any]], hits_file_bytes: bytes,
    classification_bytes: bytes, classification_sha256: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:  # fmt: skip
    """The posted hand classification of exactly these hits (copy of the v3 gate without final
    replies)."""
    if hits_file_bytes != hits_bytes:
        raise RefusedError("the given hits file differs from the recomputed hits output")
    if sha256_bytes(classification_bytes) != classification_sha256.strip().lower():
        raise RefusedError("classification file differs from the SHA-256 posted")
    try:
        classification = json.loads(classification_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RefusedError(f"classification is not JSON: {exc}") from exc
    return v3.ev2.check_classification(classification, hits, hits_bytes), classification


# ---------------------------------------------------------------- run log (A3, A8, A9, A10)


def run_log_view(log: Mapping[str, Any] | None, stages: Sequence[Stage]) -> dict[str, Any]:
    """Strict view of the run log. Model IDs, tiers and versions are compared, never returned."""
    lg = dict(log or {})
    present = lg.get("laufprotokoll_vorhanden") is True and bool(
        str(lg.get("hash_kommentar", "")).strip()
    )
    view: dict[str, Any] = {
        "vorhanden": present,
        "skript_vor_oeffnen_committet": lg.get("skript_vor_oeffnen_committet") is True,
        "hashes_vor_oeffnen_gepostet": lg.get("hashes_vor_oeffnen_gepostet") is True,
        "a8_abweichungen": [str(x) for x in lg.get("a8_abweichungen", []) or []],
        "instanzen": {}, "instanzen_b": {},
    }  # fmt: skip
    versions: dict[str, set[str]] = {r: set() for r in (*PANEL, RATER_X)}
    complete = True
    for st in stages:
        section = "instanzen" if st.tag == "a" else "instanzen_b"
        raw = lg.get(section) if isinstance(lg.get(section), Mapping) else {}
        assert isinstance(raw, Mapping)
        for ch in st.man["chargen"]:
            k = ch["k"]
            for r in chunk_raters(ch):
                key = inst(r, k)
                e = raw.get(key) if isinstance(raw.get(key), Mapping) else {}
                assert isinstance(e, Mapping)
                has_out = output_name(r, k) in st.frozen
                fields_ok = all(str(e.get(f, "")).strip() for f in RUN_LOG_INSTANCE_FIELDS)
                prior = e.get("a2_verstoesse_frueher")
                prior_v = (
                    prior if isinstance(prior, int) and not isinstance(prior, bool) and prior >= 0
                    else None
                )  # fmt: skip
                if prior_v is None and len(st.checksums.get(output_name(r, k), [])) > 1:
                    raise RefusedError(
                        f"{section} {key} was frozen more than once: the run log must state "
                        "'a2_verstoesse_frueher'"
                    )
                if has_out:
                    complete = complete and fields_ok
                    if fields_ok:
                        versions[r].add(sha256_bytes(f"{e['modell_id']}|{e['version']}".encode()))
                view[section][key] = {
                    "ausgabe_eingefroren": has_out, "pflichtfelder_vollstaendig": fields_ok,
                    "a2_verstoesse_frueher": prior_v if prior_v is not None else 0,
                }  # fmt: skip
    view["A3"] = not (present and complete)
    view["A9_versionswechsel"] = {r: len(v) > 1 for r, v in versions.items()}
    view["A10"] = not (view["skript_vor_oeffnen_committet"] and view["hashes_vor_oeffnen_gepostet"])
    view["A8"] = bool(view["a8_abweichungen"])
    return view


# ---------------------------------------------------------------- per-stage core (A1, A2, A5, A11, S8)


def stage_core(st: Stage, cls: Mapping[str, Mapping[str, Any]], hits: Sequence[Mapping[str, Any]],
               log_inst: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:  # fmt: skip
    """Validity per rater and chunk, A2 exclusions and the blindness count (S8) of one stage."""
    phase = f"pilot_{st.tag}"
    counting = Counter((h["rater"], h["charge"]) for h in hits
                       if h["phase"] == phase and cls[h["id"]]["zaehlt"])  # fmt: skip
    raters = st.raters
    a2: dict[str, dict[str, Any]] = {}
    excluded: dict[str, set[int]] = {r: set() for r in raters}
    viol_chunks: dict[str, list[int]] = {r: [] for r in raters}
    grp = {"panel": 0, "x": 0}
    n_hits = n_guard = n_tool = n_prior = 0
    meta_missing: list[str] = []
    n_out = 0
    for ch in st.man["chargen"]:
        k = ch["k"]
        for r in chunk_raters(ch):
            key = inst(r, k)
            if output_name(r, k) not in st.frozen:
                continue
            n_out += 1
            meta = st.metas.get(key)
            if meta is None:
                meta_missing.append(key)
            guard = bool(meta and meta["guard_verstoss"])
            tool = bool(meta and meta["werkzeuge"] > TOOL_CALLS_MAX)  # a repeat above 12: invalid
            hit_n = counting.get((r, k), 0)
            current = hit_n > 0 or guard or tool
            prior = log_inst[key]["a2_verstoesse_frueher"]
            total = prior + int(current)
            n_hits, n_guard, n_tool = n_hits + hit_n, n_guard + int(guard), n_tool + int(tool)
            n_prior += prior
            grp["x" if r == RATER_X else "panel"] += hit_n + int(guard) + int(tool) + prior
            if current:
                excluded[r].add(k)
            if total >= 1:
                viol_chunks[r].append(k)
            a2[key] = {"zaehlende_treffer": hit_n, "guard_verstoss": guard,
                       "werkzeug_ungueltig": tool, "verstoesse_frueher": prior,
                       "verstoss_aktuell": current, "verstoesse_gesamt": total,
                       "ausgeschlossen": current,
                       "grund": ("A2_zweiter_verstoss" if total >= 2 else "A2_verstoss") if current else None}  # fmt: skip
    dropped = sorted(r for r in raters if len(viol_chunks[r]) >= 2)
    for r in dropped:
        excluded[r] = set(st.chunk_ks)
    chunk_info: dict[str, Any] = {}
    for ch in st.man["chargen"]:
        k = ch["k"]
        for r in chunk_raters(ch):
            block = st.data[r][k]
            cards = block["cards"]
            n = len(cards)
            valid = [c for c in cards if c["valid"]]
            fmt_err = [c for c in cards if c["nicht_vielfache_5"]
                       or any("missing" in p or "lines" in p for p in c["problems"])]  # fmt: skip
            chunk_info[inst(r, k)] = {
                "C": n, "ausgabe_vorhanden": block["present"], "zeilen": block["n_lines"],
                "zusatzkarten": block["extra_cards"], "zeilen_ohne_karte": len(block["orphans"]),
                "V_gueltig": [len(valid), n], "A1_unter_90_prozent": len(valid) < A1_VALID_SHARE * n,
                "A5_formatfehler": [len(fmt_err), n], "A5_ausgeloest": len(fmt_err) > A5_FORMAT_SHARE * n,
                "nicht_vielfache_5_werte": sum(c["nicht_vielfache_5"] for c in cards),
                "schema_maengel_karten": sum(1 for c in cards if c["schema_maengel"]),
                "nicht_gueltig": {str(c["pos"]): c["problems"] for c in cards if c["problems"]},
                "A2": a2.get(inst(r, k)), "ausgeschlossen": k in excluded[r],
            }  # fmt: skip
    full_valid = [
        k for k in st.chunk_ks
        if all(k not in excluded[r] and not chunk_info[inst(r, k)]["A1_unter_90_prozent"] for r in PANEL)
    ]  # fmt: skip
    # Rater X is non-gating in the pilot: its violations are reported (je_gruppe, excluded X chunks)
    # but only the panel counts for S8, and only a missing PANEL meta makes S8 unknown.
    count = grp["panel"]
    panel_meta_missing = [m for m in meta_missing if not m.startswith(f"{RATER_X}:")]
    known = n_out > 0 and not panel_meta_missing
    s8 = {"zaehlende_treffer": n_hits, "guard_verstoesse": n_guard,
          "chargen_werkzeug_ungueltig": n_tool, "fruehere_verstoesse_wiederholter_chargen": n_prior,
          "je_gruppe": grp,
          "meta_fehlt": sorted(meta_missing), "n_instanzen_mit_ausgabe": n_out,
          "schwelle_max": S8_MAX, "hinweis": S8_NOTE,
          "status": FAIL if count > S8_MAX else (OK if known else UNKNOWN)}  # fmt: skip
    return {"a2": a2, "excluded": excluded, "dropped": dropped, "chunk_info": chunk_info,
            "full_valid": full_valid, "a11": len(full_valid) < A11_MIN_VALID_CHUNKS, "s8": s8,
            "n_hits_zaehlend": n_hits}  # fmt: skip


def place(st: Stage, core: Mapping[str, Any]) -> dict[str, Any]:
    """Counting placement, I5 aggregation (before any adjudication) and the per-rater H_ref."""
    excl = {r: set(core["excluded"][r]) for r in PANEL}
    placed = v3.card_ratings(st.man, st.data, excl)
    agg = {
        o: aggregate({r: g["werte"] for r, g in p["gueltig"].items()}) for o, p in placed.items()
    }
    rh = {o: {r: h_ref(g["werte"]) for r, g in p["gueltig"].items()} for o, p in placed.items()}
    karten = st.man["karten"]
    plain = sorted(o for o in placed if karten[o].get("anker") is None)
    return {"placed": placed, "agg": agg, "rh": rh, "plain": plain,
            "anchors": sorted(o for o in placed if karten[o].get("anker") is not None)}  # fmt: skip


def x_value(
    st: Stage, core: Mapping[str, Any], placed: Mapping[str, Any], o: str
) -> dict[str, Any] | None:
    """Rater X's valid rating of the card at its counting placement, or None."""
    if RATER_X not in st.raters:
        return None
    k = placed[o]["charge"]
    if k in core["excluded"][RATER_X]:
        return None
    c = next(x for x in st.data[RATER_X][k]["cards"] if x["oracle_id"] == o)
    return c if c["valid"] else None  # type: ignore[no-any-return]


# ---------------------------------------------------------------- stage P-A: gates and reports


def anchor_terms(st: Stage, plc: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One term per anchor row at the FIRST placement of the anchor card (v3 S5 basis)."""
    karten, placed, agg = st.man["karten"], plc["placed"], plc["agg"]
    terms: list[dict[str, Any]] = []
    for o in plc["anchors"]:
        anc = karten[o]["anker"]
        for crit, val in sorted(anc["zeilen"].items()):
            werte = {r: placed[o]["gueltig"][r]["werte"][crit] if r in placed[o]["gueltig"] else None
                     for r in PANEL}  # fmt: skip
            a = agg[o]["kriterien"]
            terms.append({"oracle_id": o, "card": karten[o].get("card", ""), "kriterium": crit,
                          "satz": anc["satz"], "ankerwert": float(val), "werte": werte,
                          "aggregat": a[crit] if a else None, "art": karten[o]["art"],
                          "gestrichen": bool(anc.get("gestrichen"))})  # fmt: skip
    return terms


def anchor_reports(st: Stage, core: Mapping[str, Any], plc: Mapping[str, Any],
                   terms: Sequence[Mapping[str, Any]], draws: int) -> dict[str, Any]:  # fmt: skip
    """Reported only: offset per rater and per card kind against the anchors (never applied) and
    the later placements of the anchors (retest)."""
    karten, placed = st.man["karten"], plc["placed"]
    je_rater: dict[str, Any] = {}
    for r in PANEL:
        diffs = [t["werte"][r] - t["ankerwert"] for t in terms if t["werte"].get(r) is not None]
        ci = v3.boot_ci(diffs, statistics.fmean, draws) if len(diffs) >= 2 else [None, None]
        je_rater[r] = {"n": len(diffs), "versatz": mean_or_none(diffs), "ci95": ci}
    je_art: dict[str, Any] = {}
    for kd in KINDS:
        per_card = []
        for o in plc["anchors"]:
            if karten[o]["art"] != kd:
                continue
            ts = [t["aggregat"] - t["ankerwert"] for t in terms
                  if t["oracle_id"] == o and t["aggregat"] is not None]  # fmt: skip
            if ts:
                per_card.append(statistics.fmean(ts))
        ci = v3.boot_ci(per_card, statistics.fmean, draws) if len(per_card) >= 2 else [None, None]
        je_art[kd] = {"n_karten": len(per_card), "versatz": mean_or_none(per_card), "ci95": ci}
    retest = []
    for ch in st.man["chargen"]:
        for o in ch["karten"]:
            if karten[o].get("anker") is not None and placed[o]["charge"] != ch["k"]:
                for crit, val in sorted(karten[o]["anker"]["zeilen"].items()):
                    for r in PANEL:
                        c = next(x for x in st.data[r][ch["k"]]["cards"] if x["oracle_id"] == o)
                        if c["valid"] and ch["k"] not in core["excluded"][r]:
                            retest.append(abs(c["werte"][crit] - val))
    return {"versatz_anker": {"je_rater": je_rater, "je_art": je_art, "angewendet": False},
            "anker_wiederholung": {"n": len(retest), "mae": mean_or_none(retest)}}  # fmt: skip


def chunk_effects(st: Stage, plc: Mapping[str, Any]) -> dict[str, Any]:
    """A6, reported: per rater the mean deviation of his H_ref from the median of the three, per
    chunk, against the other chunks."""
    ks = st.chunk_ks
    per: dict[int, dict[str, list[float]]] = {k: {r: [] for r in PANEL} for k in ks}
    for o, p in plc["placed"].items():
        if plc["agg"][o]["n_rater"] == 3:
            med = statistics.median([plc["rh"][o][r] for r in PANEL])
            for r in PANEL:
                per[p["charge"]][r].append(plc["rh"][o][r] - med)
    return {r: v3.ev2.chunk_effect({k: per[k][r] for k in ks}) for r in PANEL}


def free_h_report(st: Stage, core: Mapping[str, Any], plc: Mapping[str, Any]) -> dict[str, Any]:
    """Reported only: the free H line (shown to the rater without the formula) against H_ref of
    the rater's own criteria. S4_info = share of cards with |H_free - H_ref| > 15 per rater."""
    placed, plain = plc["placed"], plc["plain"]
    info: dict[str, Any] = {}
    dist: dict[str, Any] = {}
    for r in st.raters:
        diffs = []
        for o in plain:
            rec = (placed[o]["gueltig"][r] if r in PANEL and r in placed[o]["gueltig"]
                   else (x_value(st, core, placed, o) if r == RATER_X else None))  # fmt: skip
            if rec is not None:
                diffs.append(abs(rec["werte"]["H"] - h_ref(rec["werte"])))
        gross = sum(r9(d) > S4_INFO_GAP for d in diffs)
        info[r] = {"n": len(diffs), "grob_gt15": gross, "anteil": gross / len(diffs) if diffs else None,
                   "schwelle_info": S4_INFO_GAP}  # fmt: skip
        dist[r] = {"verteilung_abs_diff": distribution(diffs)}
    complete = [o for o in plain if plc["agg"][o]["n_rater"] == 3]
    rows = [[float(placed[o]["gueltig"][r]["werte"]["H"]) for r in PANEL] for o in complete]
    icc = nan_none(icc21_k(rows)) if len(rows) >= 3 else None
    return {"S4_info": info,
            "H_frei": {"je_rater": dist, "icc21_a_b_c": icc, "n": len(rows),
                       "hinweis": "nur berichtet, kein Gate"}}  # fmt: skip


def pair_table(rows: Sequence[Sequence[float]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for a, b in RATER_PAIRS:
        i, j = PANEL.index(a), PANEL.index(b)
        d = [r[i] - r[j] for r in rows]
        out[f"{a}-{b}"] = {
            "n": len(d), "mittlere_diff": mean_or_none(d),
            "mittlere_abs_diff": mean_or_none([abs(x) for x in d]),
            "anteil_ge15": sum(ge(abs(x), S2A_BIG_GAP) for x in d) / len(d) if d else None,
            "spearman": nan_none(v3.w1.spearman([r[i] for r in rows], [r[j] for r in rows]))
            if len(rows) >= 3 else None,
        }  # fmt: skip
    return out


def x_section(st: Stage, core: Mapping[str, Any], plc: Mapping[str, Any], terms: Sequence[Mapping[str, Any]],
              draws: int) -> dict[str, Any]:  # fmt: skip
    """X1 as a reported comparison of rater X with the panel median H (plan section 7 thresholds
    are printed next to the value for orientation; the pilot decides nothing with them)."""
    thresholds = {"icc_punkt_min": X1_ICC_POINT_MIN, "icc_untere_grenze_min": X1_ICC_LOWER_MIN,
                  "spearman_min": X1_SPEARMAN_MIN, "verschiebung_max": X1_SHIFT_MAX,
                  "anteil_max": X1_SHARE_MAX}  # fmt: skip
    if RATER_X not in st.raters:
        return {"vorhanden": False, "X1": {"status": UNKNOWN, "grund": "kein Rater X im Manifest",
                                           "schwellen_vollauf": thresholds},
                "anker": {"n": 0}}  # fmt: skip
    placed, agg = plc["placed"], plc["agg"]
    rows: list[list[float]] = []
    crit_d: dict[str, list[float]] = {c: [] for c in CRITERIA}
    for o in plc["plain"]:
        xv = x_value(st, core, placed, o)
        if xv is not None and agg[o]["V3b"] is not None:
            rows.append([h_ref(xv["werte"]), agg[o]["V3b"]])
            for c in CRITERIA:
                crit_d[c].append(xv["werte"][c] - agg[o]["kriterien"][c])
    n = len(rows)
    d = [a - b for a, b in rows]
    x1: dict[str, Any] = {
        "n": n, "N": len(plc["plain"]), "schwellen_vollauf": thresholds,
        "icc21": nan_none(icc21_k(rows)) if n >= 3 else None,
        "ci95": v3.boot_ci(rows, icc21_k, draws) if n >= 3 else [None, None],
        "spearman": nan_none(v3.w1.spearman([r[0] for r in rows], [r[1] for r in rows])) if n >= 3 else None,
        "verschiebung_mittel": mean_or_none(d),
        "anteil_ge15": sum(ge(abs(x), X1_BIG_GAP) for x in d) / n if n else None,
        "je_kriterium": {c: mean_or_none(v) for c, v in crit_d.items()},
        "status": "nur_berichtet" if n >= 3 else UNKNOWN,
        "hinweis": "Pilot: berichtet, kein Gate; die Schwellen des Vollaufs stehen nur zur Orientierung",
    }  # fmt: skip
    a_rows, a_err = [], []
    for o in plc["anchors"]:
        xv = x_value(st, core, placed, o)
        if xv is not None and agg[o]["V3b"] is not None:
            a_rows.append(h_ref(xv["werte"]) - agg[o]["V3b"])
    for t in terms:
        xv = x_value(st, core, placed, t["oracle_id"])
        if xv is not None:
            a_err.append(abs(xv["werte"][t["kriterium"]] - t["ankerwert"]))
    anker = {"n": len(a_rows), "verschiebung_mittel": mean_or_none(a_rows),
             "mae_ankerzeilen": mean_or_none(a_err), "n_ankerzeilen": len(a_err)}  # fmt: skip
    return {"vorhanden": True, "X1": x1, "anker": anker}


def stage_a_gates(st: Stage, core: Mapping[str, Any], plc: Mapping[str, Any],
                  old_rows: Mapping[str, Mapping[str, Any]] | None, draws: int
                  ) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:  # fmt: skip
    """The Muss gates of stage P-A on the non-anchor cards with three raters, BEFORE any
    adjudication, plus the reported figures. Returns gates, reported, anchor terms."""
    karten, placed, agg, rh = st.man["karten"], plc["placed"], plc["agg"], plc["rh"]
    plain = plc["plain"]
    complete = [o for o in plain if agg[o]["n_rater"] == 3]
    kinds = [str(karten[o]["art"]) for o in complete]
    rows = [[rh[o][r] for r in PANEL] for o in complete]
    pos_rows = [[float(placed[o]["records"][r]["pos"]) for r in PANEL] for o in complete]
    panel_dropped = [r for r in core["dropped"] if r in PANEL]
    terms = anchor_terms(st, plc)
    gate_terms = [t for t in terms if not t["gestrichen"]]
    s5_res = s5_gate(gate_terms)
    all_terms = v3.s5(terms)
    s5_res["mit_gestrichenen"] = {"N_terme": all_terms["N_terme"], "n_terme": all_terms["n_terme"],
                                  "mae": all_terms["mae"],
                                  "n_gestrichen_terme": len(terms) - len(gate_terms)}  # fmt: skip
    agg_crit = [agg[o]["kriterien"] for o in plain if agg[o]["kriterien"]]
    per_rater_crit = {r: [placed[o]["gueltig"][r]["werte"] for o in plain if r in placed[o]["gueltig"]]
                      for r in PANEL}  # fmt: skip
    controls = [o for o in plain if karten[o]["schicht"] == "kontrolle"]
    k1_pairs: list[tuple[float, float] | None] = []
    for o in controls:
        alt = old_rows.get(o) if old_rows is not None else None
        h_alt = h_alt_of(alt) if alt is not None else None
        hp = agg[o]["V3b"]
        k1_pairs.append((hp, h_alt) if hp is not None and h_alt is not None else None)
    k1_res = k1(k1_pairs)
    if old_rows is None:
        k1_res["grund"] = "--old-ratings nicht angegeben"
    medians: dict[str, dict[str, float] | None] = {}
    for o in plain:
        a = agg[o]
        medians[o] = ({"F": a["kriterien"]["F"], "K": a["kriterien"]["K"], "H": a["V3b"]}
                      if a["V3b"] is not None else None)  # fmt: skip
    s1_res = s1(rows, draws, blocked=bool(panel_dropped))
    gates: dict[str, Any] = {
        "S1": s1_res, "S2a": s2a(rows), "S2b": s2b(rows), "S3": v3.s3(rows, kinds), "S5": s5_res,
        "S6": v3.s6(rows, pos_rows), "S8": core["s8"], "S9": v3.s9(agg_crit, per_rater_crit),
        "K1": k1_res, "FM": fm({o: karten[o] for o in plain}, medians),
    }  # fmt: skip
    if panel_dropped:  # a dropped panel rater leaves no pair statistic that could be read
        for g in ("S2a", "S2b", "S3", "S6", "S9"):
            gates[g]["kein_schluss_rater_ausgefallen"] = True
    tops = [agg[o]["V3b"] for o in plain if agg[o]["V3b"] is not None]
    berichtet: dict[str, Any] = {
        "S2": v3.s2(rows), "raterpaare": pair_table(rows), "chargeneffekt": chunk_effects(st, plc),
        "spitze": {"n": len(tops), "n_ge75": sum(ge(h, TOP_H) for h in tops),
                   "ge75_vorhanden": any(ge(h, TOP_H) for h in tops),
                   "max_H": max(tops) if tops else None, "schwelle": TOP_H},
        **anchor_reports(st, core, plc, terms, draws), **free_h_report(st, core, plc),
    }  # fmt: skip
    return gates, berichtet, terms


def h_alt_of(entry: Mapping[str, Any]) -> float | None:
    """H_alt: the same formula on the pooled old criteria, N = 100 - D."""
    crit = entry.get("teilkriterien_gepoolt")
    try:
        c = {x: float(crit[x]) for x in ("E", "F", "T", "R", "K")}  # type: ignore[index]
        c["N"] = 100.0 - float(crit["D"])  # type: ignore[index]
    except (KeyError, TypeError, ValueError):
        return None
    return h_ref(c)


def decide_a(gates: Mapping[str, Mapping[str, Any]], blockers: Sequence[str]) -> dict[str, Any]:
    """Stage P-A passes iff every Muss gate is 'erfuellt' and nothing blocks the conclusion; an
    'unbekannt' is never a pass (plan section 5, step 1)."""
    st = {g: str(gates[g]["status"]) for g in MUSS_A}
    failed = [g for g in MUSS_A if st[g] == FAIL]
    unknown = [g for g in MUSS_A if st[g] == UNKNOWN]
    if blockers:
        text = f"kein Schluss (Sperre: {', '.join(blockers)})"
    elif failed:
        text = ("nicht bestanden: Guide-Anpassungsrunde mit Plan-Nachtrag (Plan Abschnitt 5 Nr. 3, "
                "hoechstens zwei)")  # fmt: skip
    elif unknown:
        text = f"kein Schluss (unbekannt: {', '.join(unknown)})"
    else:
        text = "bestanden: Stufe P-B (Wiederholung) folgt"
    return {"muss": st, "verfehlt": failed, "unbekannt": unknown, "sperren": list(blockers),
            "bestanden": not (blockers or failed or unknown), "ergebnis": text}  # fmt: skip


def stage_b_section(sa_passed: bool, sb: Stage | None, core_b: Mapping[str, Any] | None,
                    plc_a: Mapping[str, Any], plc_b: Mapping[str, Any] | None, draws: int
                    ) -> dict[str, Any]:  # fmt: skip
    """R1: panel-median H of P-A against P-B on the non-anchor cards, only if P-A passed."""
    empty = {"status": UNKNOWN, "icc21": None, "ci95": [None, None], "n": 0}
    if sb is None or core_b is None or plc_b is None:
        return {"vorhanden": False, "R1": {**empty, "grund": "nicht berechnet: keine Stufe P-B angegeben"},
                "je_rater": None, "S8": None}  # fmt: skip
    base: dict[str, Any] = {
        "vorhanden": True, "S8": core_b["s8"], "chargen": core_b["chunk_info"],
        "A2": {"je_instanz": core_b["a2"], "rater_ausgefallen": core_b["dropped"]},
        "A11": {"chargen_alle_drei_gueltig": core_b["full_valid"], "kein_schluss": core_b["a11"]},
        "je_rater": None,
    }  # fmt: skip
    why = None
    if not sa_passed:
        why = "nicht berechnet: Stufe P-A nicht bestanden"
    elif core_b["a11"]:
        why = "nicht berechnet: A11 in Stufe P-B (weniger als 5 Chargen mit allen drei Ratern gueltig)"
    elif [r for r in core_b["dropped"] if r in PANEL]:
        why = "nicht berechnet: A2, ein Panel-Rater ist in Stufe P-B ausgefallen"
    if why:
        base["R1"] = {**empty, "grund": why}
        return base
    agg_a, agg_b = plc_a["agg"], plc_b["agg"]
    pairs = [(agg_a[o]["V3b"], agg_b[o]["V3b"]) for o in plc_a["plain"]
             if o in agg_b and agg_a[o]["V3b"] is not None and agg_b[o]["V3b"] is not None]  # fmt: skip
    res = r1(pairs, draws)
    res["N"] = len(plc_a["plain"])
    res["n_paare_mit_drei_ratern_beider_stufen"] = sum(
        1 for o in plc_a["plain"]
        if o in agg_b and agg_a[o]["n_rater"] == 3 and agg_b[o]["n_rater"] == 3
    )  # fmt: skip
    base["R1"] = res
    je_rater: dict[str, Any] = {}
    for r in PANEL:
        ps = [(plc_a["rh"][o][r], plc_b["rh"][o][r]) for o in plc_a["plain"]
              if o in plc_b["rh"] and r in plc_a["rh"][o] and r in plc_b["rh"][o]]  # fmt: skip
        je_rater[r] = {
            "n": len(ps),
            "icc21": nan_none(icc21_k([[a, b] for a, b in ps])) if len(ps) >= 3 else None,
            "mittlere_abs_diff": mean_or_none([abs(a - b) for a, b in ps]),
            "anteil_ge15": sum(ge(abs(a - b), R1_BIG_GAP) for a, b in ps) / len(ps) if ps else None,
            "verzerrung": mean_or_none([b - a for a, b in ps]),
        }  # fmt: skip
    base["je_rater"] = je_rater
    return base


# ---------------------------------------------------------------- stage 2: evaluation


def analyse(
    *, pa: PhasePaths, pb: PhasePaths | None = None, hits_file_bytes: bytes,
    classification_bytes: bytes, classification_sha256: str, run_log: Mapping[str, Any] | None,
    old_ratings_path: Path | None = None, draws: int | None = None,
    input_files_sha256: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:  # fmt: skip
    """Stage 2. ``draws`` is only for tests; the command line always uses the plan's 2000."""
    draws = DRAWS if draws is None else draws
    hits_bytes, hits, stages = run_hits(pa, pb)
    cls, classification = gate_classification(
        hits_bytes, hits, hits_file_bytes, classification_bytes, classification_sha256
    )
    restarts = restart_list(stages, cls, hits)
    if restarts:
        raise RefusedError(
            "NEU_STARTEN: re-run these chunks with a fresh instance (frisch_wiederholt true) "
            "before any S-value is produced, and state a2_verstoesse_frueher in the run log: "
            f"{', '.join(restarts)}. Only after the reference scan of the first output (hits, "
            "classification) showed no counting hit and the first meta no guard violation."
        )
    log = run_log_view(run_log, stages)
    sa, sb = stages[0], (stages[1] if len(stages) > 1 else None)
    old_rows, pooled_sha = v3._pinned_rows(old_ratings_path, "pooled", POOLED_SHA256, None)
    core_a = stage_core(sa, cls, hits, log["instanzen"])
    plc_a = place(sa, core_a)
    gates, berichtet, terms = stage_a_gates(sa, core_a, plc_a, old_rows, draws)
    blockers = [x for x, on in (("A10", log["A10"]), ("A8", log["A8"]), ("A11", core_a["a11"]),
                                ("A2_rater_ausgefallen", bool([r for r in core_a["dropped"] if r in PANEL])))
                if on]  # fmt: skip
    dec_a = decide_a(gates, blockers)
    core_b = plc_b = None
    if sb is not None:
        core_b = stage_core(sb, cls, hits, log["instanzen_b"])
        plc_b = place(sb, core_b)
    stage_b = stage_b_section(dec_a["bestanden"], sb, core_b, plc_a, plc_b, draws)
    r1_status = str(stage_b["R1"]["status"])
    pilot_ok = dec_a["bestanden"] and r1_status == OK
    if r1_status == OK and dec_a["bestanden"]:
        text_b = "R1 erfuellt"
    elif r1_status == FAIL:
        text_b = "R1 verfehlt: Pilot nicht bestanden"
    else:
        text_b = f"kein Schluss ({stage_b['R1'].get('grund', 'R1 unbekannt')})"
    labels: list[str] = []
    if log["A10"]:
        labels.append("explorativ, nicht nach Plan (A10)")
    if log["A8"]:
        labels.append("nicht nach Plan (A8): " + "; ".join(log["a8_abweichungen"]))
    if log["A3"]:
        labels.append("Stufen ungeprueft (A3)")
    if any(log["A9_versionswechsel"].values()):
        labels.append(
            "Modellversion gewechselt (A9): Kennzahlen je Version getrennt, nie 'ein Rater'"
        )
    for st_, core_ in ((sa, core_a), (sb, core_b)):
        if st_ is not None and core_ is not None and [r for r in core_["dropped"] if r in PANEL]:
            labels.append(
                f"Rater ausgefallen (A2, Stufe {st_.tag.upper()}): {core_['dropped']}; kein Schluss"
            )
    karten = sa.man["karten"]
    plain, placed, agg = plc_a["plain"], plc_a["placed"], plc_a["agg"]
    counting = Counter(
        (h["phase"], h["rater"], h["charge"]) for h in hits if cls[h["id"]]["zaehlt"]
    )
    provenance = {
        "skript_sha256": sha256_file(Path(__file__)), "seed": SEED_BOOT, "draws": draws,
        "manifest_sha256": {f"pilot_{s.tag}": s.man["_sha256"] for s in stages},
        "eingaben_sha256": {f"pilot_{s.tag}": dict(sorted(s.in_hashes.items())) for s in stages},
        "eingefroren_sha256": {f"pilot_{s.tag}": dict(sorted(s.frozen.items())) for s in stages},
        "checksummen_sha256": {f"pilot_{s.tag}": s.checksums_sha256 for s in stages},
        "hits_sha256": sha256_bytes(hits_bytes),
        "klassifikation_sha256": sha256_bytes(classification_bytes),
        "klassifikation_kommentar": str(classification.get("github_kommentar")),
        "eingabedateien_sha256": dict(sorted((input_files_sha256 or {}).items())),
        "laufprotokoll_sha256": (input_files_sha256 or {}).get("run_log", UNKNOWN),
        "pooled_sha256": pooled_sha or UNKNOWN,
    }  # fmt: skip
    result = {
        "schema": SCHEMA_RESULT, "kennzeichnung": labels, "herkunft": provenance,
        "laufprotokoll": log,
        "verweis_treffer": {"n": len(hits),
                            "zaehlend": {f"{p}:{r}:{k}": n for (p, r, k), n in sorted(counting.items())},
                            "einstufung": [{**h, **cls[h["id"]]} for h in hits]},
        "A11": {"chargen_alle_drei_gueltig": core_a["full_valid"], "n": len(core_a["full_valid"]),
                "N": len(sa.chunk_ks), "kein_schluss": core_a["a11"]},
        "karten": {"N": len(placed), "nicht_anker": len(plain),
                   "nicht_anker_mit_drei_ratern": sum(agg[o]["n_rater"] == 3 for o in plain),
                   "n_rater": dict(sorted(Counter(str(agg[o]["n_rater"]) for o in placed).items()))},
        "stufe_a": {"gates": gates, "berichtet": berichtet, "chargen": core_a["chunk_info"],
                    "A2": {"je_instanz": core_a["a2"], "rater_ausgefallen": core_a["dropped"]},
                    "anker_terme": terms},
        "stufe_b": stage_b,
        "X": x_section(sa, core_a, plc_a, terms, draws),
        "entscheidung": {"stufe_a": dec_a, "stufe_b": {"R1": r1_status, "ergebnis": text_b},
                         "pilot_bestanden": pilot_ok},
    }  # fmt: skip
    h_rows: list[dict[str, Any]] = []
    for o in sorted(placed):
        vals = list(plc_a["rh"][o].values())
        spread = max(vals) - min(vals) if len(vals) >= 2 else None
        a = agg[o]
        h_rows.append({"oracle_id": o, "card": karten[o].get("card", ""), "schicht": karten[o]["schicht"],
                       "kriterien_median": a["kriterien"], "H_ref": a["V3b"], "spannweite": spread,
                       "marke": mark_of(spread), "n_rater": a["n_rater"]})  # fmt: skip
    return clean(result), h_rows


# ---------------------------------------------------------------- report template


def fmt(v: Any, digits: int = 3) -> str:
    return v3.ev2.fmt(v, digits)  # type: ignore[no-any-return]


def fmt_ci(ci: Any) -> str:
    return v3.ev2.fmt_ci(ci)  # type: ignore[no-any-return]


def disp(s: Any) -> str:
    return "UNBEKANNT" if s == UNKNOWN else str(s)


def report(result: Mapping[str, Any]) -> str:
    """Markdown template with every number, n/N and its source; the Co-Lead adds the reading."""
    h, d = result["herkunft"], result["entscheidung"]
    g, b = result["stufe_a"]["gates"], result["stufe_a"]["berichtet"]
    sb, x = result["stufe_b"], result["X"]
    k = result["karten"]
    lines = [
        "# Kartenverstaendnis H: Auswertung Pilot v4 (Stufe P-A, P-B, Rater X; Vorlage, Refs #2108)",
        "",
        f"Erzeugt von `scripts/analysis/rating_v4_eval.py` (SHA-256 `{h['skript_sha256']}`), Seed {h['seed']}, "
        f"{h['draws']} Ziehungen. Manifeste: {json.dumps(h['manifest_sha256'], sort_keys=True)}. "
        "Plan: `docs/analysis-reports/rating_v4_plan_20261204.md`. H_v4 ist das H_ref der Panel-Mediane; "
        "'UNBEKANNT' ist nie 0 und nie bestanden.",
        "",
        "## Kennzeichnung",
        "",
        *([f"- {x_}" for x_ in result["kennzeichnung"]] or ["- keine"]),
        "",
        "## Entscheidung",
        "",
        f"- Stufe P-A: **{d['stufe_a']['ergebnis']}**; Sperren: {d['stufe_a']['sperren'] or 'keine'}; "
        f"verfehlt: {d['stufe_a']['verfehlt'] or 'keine'}; unbekannt: {d['stufe_a']['unbekannt'] or 'keine'}.",
        f"- Stufe P-B: {d['stufe_b']['ergebnis']}.",
        f"- Pilot bestanden: **{fmt(d['pilot_bestanden'])}**.",
        "",
        f"## Gates der Stufe P-A (Nicht-Anker-Karten mit drei Ratern: {k['nicht_anker_mit_drei_ratern']} von {k['nicht_anker']})",
        "",
        "| Gate | Wert | Intervall | Schwelle | Status |",
        "|---|---|---|---|---|",
        f"| S1 ICC(2,1) | {fmt(g['S1']['icc21'])} (n = {g['S1']['n']}) | {fmt_ci(g['S1']['ci95'])} "
        f"| Punkt >= {S1_POINT_MIN}, untere Grenze >= {S1_LOWER_MIN} | {disp(g['S1']['status'])} |",
        f"| S2a Anteil Spruenge >= 15 | {fmt(g['S2a']['anteil'])} (n = {g['S2a']['n']}) | - "
        f"| <= {S2A_SHARE_MAX} | {disp(g['S2a']['status'])} |",
        f"| S2b Spearman Raterpaare | Mittel {fmt(g['S2b']['mittel'])}, Minimum {fmt(g['S2b']['minimum'])} | - "
        f"| Mittel >= {S2B_MEAN_MIN}, Minimum >= {S2B_MIN_MIN} | {disp(g['S2b']['status'])} |",
        f"| S3 Kartenart-Versatz | je Raterpaar im JSON | - | > {S3_SD_MAX} SD und z > {S3_CRIT} | {disp(g['S3']['status'])} |",
        f"| S5 Anker-MAE (roh, erste Platzierung) | {fmt(g['S5']['mae'])} ({g['S5']['n_terme']}/{g['S5']['N_terme']}); "
        f"mit gestrichenen {fmt(g['S5']['mit_gestrichenen']['mae'])} | - | <= {S5_MAE_MAX} | {disp(g['S5']['status'])} |",
        f"| S6 Positionsdrift | je Rater im JSON | - | > {S6_SLOPE_MAX} je 10 und t > {S6_CRIT} | {disp(g['S6']['status'])} |",
        f"| S8 Blindheit ({S8_NOTE}) | zaehlende Treffer {g['S8']['zaehlende_treffer']}, Zugriffsproben "
        f"{g['S8']['guard_verstoesse']}, Werkzeug-ungueltig {g['S8']['chargen_werkzeug_ungueltig']} | - "
        f"| {S8_MAX} | {disp(g['S8']['status'])} |",
        f"| S9 hoechste Korrelation | {fmt(g['S9']['max_r'])} ({g['S9']['paar'] or UNKNOWN}) | - "
        f"| < {S9_R_MAX} | {disp(g['S9']['status'])} |",
        f"| K1 Kontrollkarten | Anteil {fmt(g['K1']['anteil_ge15'])}, Verschiebung {fmt(g['K1']['mittlere_verschiebung'])} "
        f"(n = {g['K1']['n_bekannt']}/{g['K1']['n']}) | - | Anteil <= {K1_SHARE_MAX}, |Verschiebung| <= {K1_SHIFT_MAX} "
        f"| {disp(g['K1']['status'])} |",
        f"| FM Fehlermodi | {g['FM']['verstoesse']} Verstoesse in {g['FM']['n_einheiten']} Einheiten | - "
        f"| <= {g['FM']['schwelle']['verstoesse_max']} (10 % der Einheiten) und kein Zwilling > {TWIN_FAIL} | {disp(g['FM']['status'])} |",
        "",
        "### Verletzte FM-Einheiten",
        "",
        *([f"- {v['einheit']}: {v.get('card') or ', '.join(v.get('karten', []))} ({v['schicht']}), "
           f"Obergrenzen {', '.join(v['obergrenzen'])}" for v in g["FM"]["verletzte_einheiten"]] or ["- keine"]),
        "",
        "## Stufe P-B: R1 (Test-Retest des Panel-Medians)",
        "",
        "| Gate | Wert | Intervall | Schwelle | Status |",
        "|---|---|---|---|---|",
        f"| R1 ICC(2,1) | {fmt(sb['R1']['icc21'])} (n = {sb['R1']['n']}, davon mit drei Ratern in beiden Stufen: {sb['R1'].get('n_paare_mit_drei_ratern_beider_stufen', '-')}); Anteil >= 15: {fmt(sb['R1'].get('anteil_ge15'))} "
        f"| {fmt_ci(sb['R1']['ci95'])} | ICC >= {R1_ICC_MIN}, Anteil <= {R1_SHARE_MAX} | {disp(sb['R1']['status'])} |",
        "",
        *([f"R1: {sb['R1']['grund']}", ""] if sb["R1"].get("grund") else []),
        *([f"- Rater {r}: n = {v['n']}, ICC {fmt(v['icc21'])}, mittlere |dH| {fmt(v['mittlere_abs_diff'])}, "
           f"Anteil >= 15 {fmt(v['anteil_ge15'])}, Verzerrung {fmt(v['verzerrung'])}" for r, v in sorted((sb["je_rater"] or {}).items())]),
        *([f"- S8 Stufe P-B ({S8_NOTE}): {disp(sb['S8']['status'])}, zaehlende Treffer {sb['S8']['zaehlende_treffer']}, "
           f"Zugriffsproben {sb['S8']['guard_verstoesse']}, Werkzeug-ungueltig {sb['S8']['chargen_werkzeug_ungueltig']} "
           "(berichtet; R1 entscheidet die zweite Haelfte)"] if sb.get("S8") else []),
        "",
        "## Rater X (andere Familie): X1, nur berichtet",
        "",
        f"- X1 (n = {x['X1'].get('n', 0)}): ICC {fmt(x['X1'].get('icc21'))} {fmt_ci(x['X1'].get('ci95'))}, "
        f"Spearman {fmt(x['X1'].get('spearman'))}, Verschiebung {fmt(x['X1'].get('verschiebung_mittel'))}, "
        f"Anteil >= 15 {fmt(x['X1'].get('anteil_ge15'))}; Status {disp(x['X1']['status'])}.",
        f"- Schwellen des Vollaufs (nur Orientierung): {json.dumps(x['X1']['schwellen_vollauf'], sort_keys=True)}.",
        f"- Verschiebung je Kriterium: {json.dumps(x['X1'].get('je_kriterium'), sort_keys=True)}.",
        f"- Anker getrennt: {json.dumps(x['anker'], sort_keys=True)}.",
        "",
        "## Berichtet, nicht abbruchrelevant",
        "",
        f"- S2 (v3-Definition, Soll): {fmt(b['S2']['wert'])} ({disp(b['S2']['status'])}).",
        f"- S4_info (Anteil |H_frei - H_ref| > {S4_INFO_GAP:g} je Rater, nur Information): "
        + ", ".join(f"{r} {fmt(v['anteil'])} (n = {v['n']})" for r, v in sorted(b["S4_info"].items())),
        f"- H_frei: ICC(2,1) zwischen A, B, C {fmt(b['H_frei']['icc21_a_b_c'])} (n = {b['H_frei']['n']}); Verteilung je Rater im JSON.",
        f"- Skalen-Spitze: Panel-Median H >= {TOP_H:g}: {fmt(b['spitze']['ge75_vorhanden'])} "
        f"(n = {b['spitze']['n_ge75']}, Maximum {fmt(b['spitze']['max_H'], 1)}).",
        f"- Versatz gegen die Anker (nie angewendet): {json.dumps(b['versatz_anker'], sort_keys=True)}.",
        f"- Anker-Wiederholungen: {json.dumps(b['anker_wiederholung'], sort_keys=True)}.",
        f"- Raterpaare: {json.dumps(b['raterpaare'], sort_keys=True)}.",
        f"- Chargeneffekte (A6): {json.dumps(b['chargeneffekt'], sort_keys=True)}.",
        "",
        "## Gueltigkeit je Rater und Charge (Stufe P-A: A1, A2, A5)",
        "",
        "| Instanz | gueltig | A1 < 90 % | A5 | A2 Treffer / Zugriff / Werkzeug | ausgeschlossen |",
        "|---|---|---|---|---|---|",
    ]  # fmt: skip
    for key, c in sorted(result["stufe_a"]["chargen"].items()):
        a2 = c["A2"] or {}
        lines.append(
            f"| {key} | {c['V_gueltig'][0]} von {c['V_gueltig'][1]} | {fmt(c['A1_unter_90_prozent'])} "
            f"| {c['A5_formatfehler'][0]} von {c['A5_formatfehler'][1]} | {a2.get('zaehlende_treffer', UNKNOWN)} / "
            f"{fmt(a2.get('guard_verstoss', UNKNOWN))} / {fmt(a2.get('werkzeug_ungueltig', UNKNOWN))} "
            f"| {fmt(c['ausgeschlossen'])} |"
        )
    a11 = result["A11"]
    lines += [
        "",
        f"A11: Chargen mit allen drei Ratern gueltig {a11['n']} von {a11['N']} ({a11['chargen_alle_drei_gueltig']}); "
        f"kein Schluss: {fmt(a11['kein_schluss'])}. Rater ausgefallen: {result['stufe_a']['A2']['rater_ausgefallen'] or 'keiner'}. "
        f"n_rater je Karte: {json.dumps(k['n_rater'], sort_keys=True)}.",
        f"Verweis-Treffer: {result['verweis_treffer']['n']} (zaehlend je Phase, Rater, Charge: "
        f"{json.dumps(result['verweis_treffer']['zaehlend'], sort_keys=True)}).",
        "",
        "## Lesart (Co-Lead, von Hand)",
        "",
        "<!-- Lesart und Entscheidung nach Plan Abschnitt 5 hier eintragen. -->",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- protected-file guard (plan section 3, no. 2)


def _guard_files(list_path: Path) -> list[Path]:
    files: dict[str, Path] = {}
    for raw in list_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        p = Path(os.path.abspath(line))
        if not p.exists():
            raise RefusedError(f"protected path missing: {line}")
        for f in sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]:
            files[f.as_posix()] = f
    return [files[k] for k in sorted(files)]


GUARD_BLIND_NOTE = (
    "UNBEKANNT: die Zugriffsprobe zeigt hier keinen Lesezugriff (Dateisystem ohne atime-Update "
    "oder anderes Geraet als die geschuetzten Dateien): 0 Verstoesse heisst NICHT, dass nichts "
    "gelesen wurde, S8 stuetzt sich dann nur auf Referenzsuche und Werkzeugzahl."
)


def atime_canary(directory: Path) -> bool:
    """Does a read move the atime of a file armed like the protected ones, on this filesystem?

    A noatime or otherwise silent filesystem cannot show a read: the guard would then be blind,
    so the state records the answer and ``guard-check`` says so (UNKNOWN, never covered)."""
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".guard_canary_") as fh:
        fh.write(b"canary\n")
        fh.flush()
        past = time.time_ns() - 10_000_000_000  # not "now": coarse timestamps would hide the read
        os.utime(fh.name, ns=(past, past))
        Path(fh.name).read_bytes()
        return os.stat(fh.name).st_atime_ns != past


def _same_device(files: Sequence[Path], where: Path) -> bool:
    """The canary only speaks for the protected files if it lives on their device."""
    return all(f.stat().st_dev == where.stat().st_dev for f in files)


def guard_arm(list_path: Path, canary_dir: Path | None = None) -> dict[str, Any]:
    """atime := mtime for every protected file, then record both (and whether a read shows).

    Only metadata of the protected files is touched. The canary file lives in ``canary_dir``
    (default: the directory of the list) and is deleted at once."""
    files = _guard_files(list_path)
    where = canary_dir or list_path.resolve().parent
    entries = []
    for f in files:
        mtime = f.stat().st_mtime_ns
        os.utime(f, ns=(mtime, mtime))
        st = f.stat()
        entries.append(
            {"pfad": f.as_posix(), "mtime_ns": st.st_mtime_ns, "atime_ns": st.st_atime_ns}
        )
    return {"schema": SCHEMA_GUARD, "dateien": entries,
            "lesezugriff_sichtbar": atime_canary(where) if _same_device(files, where) else None}  # fmt: skip


def guard_check(state: Any) -> list[str]:
    """Violations: a file that is missing, whose mtime changed or whose atime changed."""
    if not isinstance(state, Mapping) or state.get("schema") != SCHEMA_GUARD:
        raise RefusedError(f"state is no {SCHEMA_GUARD} file")
    out = []
    for e in state["dateien"]:
        p = Path(e["pfad"])
        if not p.exists():
            out.append(f"{e['pfad']}: fehlt")
            continue
        st = p.stat()
        why = [name for name, now, was in (("mtime_geaendert", st.st_mtime_ns, e["mtime_ns"]),
                                             ("atime_geaendert", st.st_atime_ns, e["atime_ns"]))
               if now != was]  # fmt: skip
        if why:
            out.append(f"{e['pfad']}: {', '.join(why)}")
    return out


# ---------------------------------------------------------------- CLI


def _json_or_none(path: Path | None) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path else None


def build_parser() -> argparse.ArgumentParser:
    """Paths only: no threshold, seed or draw count is an option."""
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("hits", "pilot"):
        p = sub.add_parser(name)
        p.add_argument("--manifest", type=Path, required=True)
        p.add_argument("--inputs-dir", type=Path, required=True)
        p.add_argument("--rater-dir", type=Path, required=True)
        p.add_argument("--checksums", type=Path, required=True)
        p.add_argument("--manifest-b", type=Path)
        p.add_argument("--inputs-dir-b", type=Path, help="default: --inputs-dir")
        p.add_argument("--rater-dir-b", type=Path)
        p.add_argument("--checksums-b", type=Path)
        p.add_argument("--out", type=Path, required=True)
    pp = sub.choices["pilot"]
    pp.add_argument("--hits", type=Path, required=True)
    pp.add_argument("--classification", type=Path, required=True)
    pp.add_argument("--classification-sha256", required=True, help="the SHA-256 posted")
    pp.add_argument("--run-log", type=Path)
    pp.add_argument("--old-ratings", type=Path, help="second_run_full_20261122/pooled.jsonl (K1)")
    pp.add_argument("--report", type=Path, required=True)
    pp.add_argument("--h-out", type=Path, required=True)
    pp.add_argument("--sums-out", type=Path, required=True)
    arm = sub.add_parser("guard-arm")
    arm.add_argument("--list", type=Path, required=True, dest="list_file")
    arm.add_argument("--out", type=Path, required=True)
    chk = sub.add_parser("guard-check")
    chk.add_argument("--state", type=Path, required=True)
    return ap


def _paths(a: argparse.Namespace) -> tuple[PhasePaths, PhasePaths | None]:
    pa = PhasePaths(a.manifest, a.inputs_dir, a.rater_dir, a.checksums)
    given_b = [a.manifest_b, a.rater_dir_b, a.checksums_b]
    if all(x is None for x in given_b) and a.inputs_dir_b is None:
        return pa, None
    if any(x is None for x in given_b):
        raise RefusedError("stage P-B needs --manifest-b, --rater-dir-b and --checksums-b together")
    return pa, PhasePaths(
        a.manifest_b, a.inputs_dir_b or a.inputs_dir, a.rater_dir_b, a.checksums_b
    )


def main(argv: Sequence[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        if a.cmd == "guard-arm":
            state = guard_arm(a.list_file)
            a.out.write_bytes(dumps(state).encode("utf-8"))
            print(f"Zugriffsprobe scharf: {len(state['dateien'])} Dateien")
            if state["lesezugriff_sichtbar"] is not True:
                print(GUARD_BLIND_NOTE)
            return 0
        if a.cmd == "guard-check":
            try:
                state = json.loads(a.state.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise RefusedError(f"state unreadable: {exc}") from exc
            bad = guard_check(state)
            print("\n".join(bad))
            print(f"{len(bad)} Verstoesse")
            if state.get("lesezugriff_sichtbar") is not True:
                print(GUARD_BLIND_NOTE)
            return 1 if bad else 0
        pa, pb = _paths(a)
        if a.cmd == "hits":
            data, hits, _ = run_hits(pa, pb)
            a.out.write_bytes(data)
            print(f"{len(hits)} Verweis-Treffer; SHA-256 der Treffer-Datei {sha256_bytes(data)}")
            return 0
        if not a.classification.exists():
            raise RefusedError("classification file missing: classify the hits first")
        given = {"run_log": a.run_log, "old_ratings": a.old_ratings}
        file_hashes = {k: sha256_file(v) for k, v in given.items() if v is not None}
        result, h_rows = analyse(
            pa=pa, pb=pb, hits_file_bytes=a.hits.read_bytes(),
            classification_bytes=a.classification.read_bytes(),
            classification_sha256=a.classification_sha256, run_log=_json_or_none(a.run_log),
            old_ratings_path=a.old_ratings, input_files_sha256=file_hashes,
        )  # fmt: skip
    except RefusedError as exc:
        print(f"VERWEIGERT: {exc}", file=sys.stderr)
        return 2
    outs = {
        a.out: dumps(result).encode("utf-8"),
        a.report: report(result).encode("utf-8"),
        a.h_out: "".join(json.dumps(clean(x), ensure_ascii=False, sort_keys=True) + "\n" for x in h_rows).encode("utf-8"),
    }  # fmt: skip
    for path, data in outs.items():
        path.write_bytes(data)
    a.sums_out.write_text(
        "".join(f"{sha256_bytes(d)}  {p.name}\n" for p, d in outs.items()), encoding="utf-8"
    )
    print(f"Entscheidung Stufe P-A: {result['entscheidung']['stufe_a']['ergebnis']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
