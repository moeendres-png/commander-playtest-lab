"""Strict fail-closed loader for Chulane Rating v4.1 (4-layer architecture, #2108).

Reads the derived 922-card dataset ``data/card_understanding/card_understanding_v4.jsonl``
(built deterministically by ``scripts/analysis/build_card_understanding_v4.py`` from the frozen
Rating v4 Final run and M2 blind arbitration) alongside optional Stage-2 artefacts (sub-package
context add-on and role-internal PRePair Best-Worst Scaling Bradley-Terry fits).

Archived rubric v2.1 (``card_understanding.py``, ``card_understanding_v2_1.jsonl``, ``pooled.jsonl``)
stays completely untouched so historical tests and provenance remain intact.

Fail-closed guarantees:
* Missing dataset file raises ``DatasetNotFoundError`` (never an empty dict).
* Any malformed line, unknown/missing field, wrong version/rubric/commander/bracket, out-of-range
  score, off-grid ``H_hol`` (must be a multiple of 5 in 0..100), or duplicate ``oracle_id`` fails
  the entire load with up to ``MAX_ERRORS`` line numbers.
* Optional Stage-2 overlays (context add-on, BWS fits) report unavailability cleanly when absent,
  and fail closed with ``UnderstandingDataError`` when present but malformed.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Final, NotRequired, TypedDict

from .card_understanding import DatasetNotFoundError, UnderstandingDataError

SCHEMA_ROW: Final = "card-understanding-v4-1"
SCHEMA_META: Final = "card-understanding-v4-meta-1"
DATASET_VERSION: Final = "v4.1"
DATASET_RUBRIC: Final = "chulane-rubric-v4-final-k1k5"
DATASET_COMMANDER: Final = "Chulane, Teller of Tales"
DATASET_BRACKET: Final = 3
PRIMARY_METRIC: Final = "H_hol"
STEP: Final = 5
MAX_ERRORS: Final = 10

CRITERIA: Final[tuple[str, ...]] = ("K1", "K2", "K3", "K4", "K5", "N_risk")
PANEL_RATERS: Final[tuple[str, ...]] = ("R1", "R2", "R3")
BANDS: Final[tuple[str, ...]] = ("S", "A", "B", "C", "D", "F")
RISK_BANDS: Final[tuple[str, ...]] = ("niedrig", "mittel", "hoch", "sehr_hoch")
SPAN_MARKS: Final[tuple[str, ...]] = ("scharf", "mittel", "unscharf")
CONTEXT_MODES: Final[tuple[str, ...]] = ("standalone", "paket_abhaengig", "board_wipe", "land")
CONFIDENCE_LEVELS: Final[tuple[str, ...]] = ("high", "medium", "low")
CARD_ARTS: Final[tuple[str, ...]] = ("kreatur", "nicht_kreatur", "land")

_REPO_ROOT: Final = Path(__file__).resolve().parents[3]
DATASET_PATH: Final = _REPO_ROOT / "data" / "card_understanding" / "card_understanding_v4.jsonl"
META_PATH: Final = _REPO_ROOT / "data" / "card_understanding" / "card_understanding_v4.meta.json"
CONTEXT_SUMMARY_PATH: Final = (
    _REPO_ROOT
    / "data"
    / "research"
    / "chulane_rubric_v4_20261204"
    / "stage2_context_addon"
    / "context_addon_summary.json"
)
BWS_SUMMARY_PATH: Final = (
    _REPO_ROOT
    / "data"
    / "research"
    / "chulane_rubric_v4_20261204"
    / "stage2_slot_bws"
    / "bws_fits_summary.json"
)
BWS_FITS_PATH: Final = (
    _REPO_ROOT
    / "data"
    / "research"
    / "chulane_rubric_v4_20261204"
    / "stage2_slot_bws"
    / "bws_fit_results.json"
)

_REQUIRED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "schema",
        "version",
        "rubric",
        "commander",
        "bracket",
        "oracle_id",
        "card",
        "art",
        "mana_value",
        "mana_cost",
        "type_line",
        "main_role",
        "roles",
        "game_changer",
        "in_active_deck",
        "subpackage_tags",
        "context_mode",
        "primary_metric",
        "H_hol",
        "band",
        "G_hol_raters",
        "G_hol_span",
        "G_hol_span_pre",
        "G_hol_marke",
        "N_risk",
        "n_risk_band",
        "H_ref",
        "band_ref",
        "G_ref",
        "G_ref_pre",
        "G_raw",
        "G_nodbl",
        "konsistenz_delta",
        "konsistenz_flag_gt12",
        "scores",
        "scores_pre",
        "rater_G_ref",
        "rater_scores",
        "n_rater",
        "n_rater_pre",
        "spannweite",
        "spannweite_pre",
        "sd",
        "marke",
        "marke_pre",
        "vetoes",
        "adjudiziert",
        "dropped_raters",
        "adjudication_note",
        "arbitration_review",
        "claim_audit_flags",
        "schicht",
        "confidence",
        "uncertainty",
        "reason",
        "notes",
        "rule_claims",
        "representative_rater",
        "rater_tier",
    }
)


class UnderstandingV4Row(TypedDict):
    """One validated line of ``card_understanding_v4.jsonl``."""

    schema: str
    version: str
    rubric: str
    commander: str
    bracket: int
    oracle_id: str
    card: str
    art: str
    mana_value: float
    mana_cost: str
    type_line: str
    main_role: str
    roles: list[str]
    game_changer: bool
    in_active_deck: bool
    subpackage_tags: list[str]
    context_mode: str
    primary_metric: str
    H_hol: float
    band: str
    G_hol_raters: dict[str, int]
    G_hol_span: float
    G_hol_span_pre: float
    G_hol_marke: str
    N_risk: float
    n_risk_band: str
    H_ref: int
    band_ref: str
    G_ref: float
    G_ref_pre: float
    G_raw: float
    G_nodbl: float
    konsistenz_delta: float
    konsistenz_flag_gt12: bool
    scores: dict[str, float]
    scores_pre: dict[str, float]
    rater_G_ref: dict[str, float]
    rater_scores: dict[str, dict[str, int]]
    n_rater: int
    n_rater_pre: int
    spannweite: float
    spannweite_pre: float
    sd: float
    marke: str
    marke_pre: str
    vetoes: list[str]
    adjudiziert: bool
    dropped_raters: list[str]
    adjudication_note: str | None
    arbitration_review: dict[str, object] | None
    claim_audit_flags: list[dict[str, object]]
    schicht: str
    confidence: str
    uncertainty: str
    reason: str
    notes: dict[str, str]
    rule_claims: list[dict[str, object]]
    representative_rater: str
    rater_tier: str


class ContextAddonEntry(TypedDict):
    """Optional Stage-2 conditional sub-package add-on record for one card."""

    oracle_id: str
    card: str
    H_ctx_median: float
    K3_ctx_median: float
    H_ctx_passes: list[int]
    K3_ctx_passes: list[int]
    delta_H_ctx_vs_standalone: float
    depends_on_package: str
    confidence: str
    n_passes: int
    reasons: NotRequired[list[str]]


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        num = float(value)
    except OverflowError:
        return None
    return num if math.isfinite(num) else None


def _non_empty_str(raw: dict[str, object], key: str) -> str:
    val = raw.get(key)
    if not isinstance(val, str) or not val.strip():
        raise UnderstandingDataError(f"{key} must be a non-empty string")
    return val


def _score_range(raw: dict[str, object], key: str, lo: float, hi: float) -> float:
    num = _finite(raw.get(key))
    if num is None or not (lo <= num <= hi):
        raise UnderstandingDataError(f"{key} must be a finite number in {lo:g}..{hi:g}")
    return num


def _criteria_scores(value: object, key: str) -> dict[str, float]:
    if not isinstance(value, dict):
        raise UnderstandingDataError(f"{key} must be an object")
    if set(value.keys()) != set(CRITERIA):
        raise UnderstandingDataError(f"{key} must have exact criteria {list(CRITERIA)}")
    out: dict[str, float] = {}
    for crit in CRITERIA:
        num = _finite(value[crit])
        lo, hi = (-40.0, 40.0) if crit == "K3" else (0.0, 100.0)
        if num is None or not (lo <= num <= hi):
            raise UnderstandingDataError(f"{key}.{crit} must be in {lo:g}..{hi:g}")
        out[crit] = num
    return out


def parse_row(raw: object) -> UnderstandingV4Row:
    """Validate one decoded JSON object from ``card_understanding_v4.jsonl``."""
    if not isinstance(raw, dict):
        raise UnderstandingDataError("a line must be a JSON object")
    keys = set(raw.keys())
    unknown = sorted(str(k) for k in keys - _REQUIRED_KEYS)
    if unknown:
        raise UnderstandingDataError(f"unknown fields {unknown}")
    missing = sorted(str(k) for k in _REQUIRED_KEYS - keys)
    if missing:
        raise UnderstandingDataError(f"missing required fields {missing}")

    if raw["schema"] != SCHEMA_ROW:
        raise UnderstandingDataError(f"schema {raw['schema']!r} != {SCHEMA_ROW!r}")
    if raw["version"] != DATASET_VERSION:
        raise UnderstandingDataError(f"version {raw['version']!r} != {DATASET_VERSION!r}")
    if raw["rubric"] != DATASET_RUBRIC:
        raise UnderstandingDataError(f"rubric {raw['rubric']!r} != {DATASET_RUBRIC!r}")
    if raw["commander"] != DATASET_COMMANDER:
        raise UnderstandingDataError(f"commander {raw['commander']!r} != {DATASET_COMMANDER!r}")
    if isinstance(raw["bracket"], bool) or raw["bracket"] != DATASET_BRACKET:
        raise UnderstandingDataError(f"bracket must be {DATASET_BRACKET}")
    if raw["primary_metric"] != PRIMARY_METRIC:
        raise UnderstandingDataError(f"primary_metric must be {PRIMARY_METRIC!r}")

    art = _non_empty_str(raw, "art")
    if art not in CARD_ARTS:
        raise UnderstandingDataError(f"art must be one of {list(CARD_ARTS)}")
    context_mode = _non_empty_str(raw, "context_mode")
    if context_mode not in CONTEXT_MODES:
        raise UnderstandingDataError(f"context_mode must be one of {list(CONTEXT_MODES)}")
    band = _non_empty_str(raw, "band")
    band_ref = _non_empty_str(raw, "band_ref")
    if band not in BANDS or band_ref not in BANDS:
        raise UnderstandingDataError(f"band/band_ref must be one of {list(BANDS)}")
    n_risk_band = _non_empty_str(raw, "n_risk_band")
    if n_risk_band not in RISK_BANDS:
        raise UnderstandingDataError(f"n_risk_band must be one of {list(RISK_BANDS)}")
    for mark_key in ("marke", "marke_pre", "G_hol_marke"):
        if raw[mark_key] not in SPAN_MARKS:
            raise UnderstandingDataError(f"{mark_key} must be one of {list(SPAN_MARKS)}")
    confidence = _non_empty_str(raw, "confidence")
    if confidence not in CONFIDENCE_LEVELS:
        raise UnderstandingDataError(f"confidence must be one of {list(CONFIDENCE_LEVELS)}")

    h_hol = _score_range(raw, "H_hol", 0.0, 100.0)
    # Panel median of 3 (step 5) or 2 after drop (step 2.5)
    doubled = h_hol * 2.0
    if not math.isclose(doubled, round(doubled), abs_tol=1e-9) or round(doubled) % 5 != 0:
        raise UnderstandingDataError(f"H_hol={h_hol:g} must lie on the 2.5/5-point grid")
    n_risk = _score_range(raw, "N_risk", 0.0, 100.0)
    g_ref = _score_range(raw, "G_ref", 0.0, 100.0)
    g_ref_pre = _score_range(raw, "G_ref_pre", 0.0, 100.0)
    g_nodbl = _score_range(raw, "G_nodbl", 0.0, 100.0)
    g_raw = _finite(raw["G_raw"])
    if g_raw is None:
        raise UnderstandingDataError("G_raw must be a finite number")
    h_ref = raw["H_ref"]
    if isinstance(h_ref, bool) or not isinstance(h_ref, int) or not (0 <= h_ref <= 100):
        raise UnderstandingDataError("H_ref must be an integer in 0..100")

    scores = _criteria_scores(raw["scores"], "scores")
    scores_pre = _criteria_scores(raw["scores_pre"], "scores_pre")
    if not math.isclose(scores["N_risk"], n_risk, abs_tol=1e-9):
        raise UnderstandingDataError("N_risk does not match scores.N_risk")

    g_hol_raters_raw = raw["G_hol_raters"]
    if not isinstance(g_hol_raters_raw, dict) or set(g_hol_raters_raw.keys()) != set(PANEL_RATERS):
        raise UnderstandingDataError("G_hol_raters must map R1, R2, R3")
    g_hol_raters: dict[str, int] = {}
    for rater in PANEL_RATERS:
        val = g_hol_raters_raw[rater]
        if isinstance(val, bool) or not isinstance(val, int) or not (0 <= val <= 100) or val % 5:
            raise UnderstandingDataError(f"G_hol_raters.{rater} must be a 5-step int in 0..100")
        g_hol_raters[rater] = val

    rater_g_ref_raw = raw["rater_G_ref"]
    if not isinstance(rater_g_ref_raw, dict) or set(rater_g_ref_raw.keys()) != set(PANEL_RATERS):
        raise UnderstandingDataError("rater_G_ref must map R1, R2, R3")
    rater_g_ref: dict[str, float] = {}
    for rater in PANEL_RATERS:
        val = _finite(rater_g_ref_raw[rater])
        if val is None or not (0.0 <= val <= 100.0):
            raise UnderstandingDataError(f"rater_G_ref.{rater} must be in 0..100")
        rater_g_ref[rater] = val

    rater_scores_raw = raw["rater_scores"]
    if not isinstance(rater_scores_raw, dict) or set(rater_scores_raw.keys()) != set(PANEL_RATERS):
        raise UnderstandingDataError("rater_scores must map R1, R2, R3")
    expected_rs_keys = set(CRITERIA) | {"G_hol"}
    rater_scores: dict[str, dict[str, int]] = {}
    for rater in PANEL_RATERS:
        rmap = rater_scores_raw[rater]
        if not isinstance(rmap, dict) or set(rmap.keys()) != expected_rs_keys:
            raise UnderstandingDataError(f"rater_scores.{rater} keys mismatch")
        parsed_r: dict[str, int] = {}
        for k in expected_rs_keys:
            v = rmap[k]
            lo, hi = (-40, 40) if k == "K3" else (0, 100)
            if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
                raise UnderstandingDataError(f"rater_scores.{rater}.{k} invalid")
            parsed_r[k] = v
        rater_scores[rater] = parsed_r

    for bool_key in ("game_changer", "in_active_deck", "konsistenz_flag_gt12", "adjudiziert"):
        if not isinstance(raw[bool_key], bool):
            raise UnderstandingDataError(f"{bool_key} must be boolean")

    for str_list_key in ("roles", "subpackage_tags", "vetoes", "dropped_raters"):
        val = raw[str_list_key]
        if not isinstance(val, list) or any(not isinstance(x, str) for x in val):
            raise UnderstandingDataError(f"{str_list_key} must be a list of strings")

    for str_key in ("mana_cost", "type_line", "main_role", "uncertainty"):
        if not isinstance(raw[str_key], str):
            raise UnderstandingDataError(f"{str_key} must be a string")

    notes = raw["notes"]
    if not isinstance(notes, dict) or any(
        not isinstance(k, str) or not isinstance(v, str) for k, v in notes.items()
    ):
        raise UnderstandingDataError("notes must map strings to strings")

    claims = raw["rule_claims"]
    if not isinstance(claims, list) or any(not isinstance(x, dict) for x in claims):
        raise UnderstandingDataError("rule_claims must be a list of objects")

    cflags = raw["claim_audit_flags"]
    if not isinstance(cflags, list) or any(not isinstance(x, dict) for x in cflags):
        raise UnderstandingDataError("claim_audit_flags must be a list of objects")

    arb_rev = raw["arbitration_review"]
    if arb_rev is not None and not isinstance(arb_rev, dict):
        raise UnderstandingDataError("arbitration_review must be an object or null")

    adj_note = raw["adjudication_note"]
    if adj_note is not None and not isinstance(adj_note, str):
        raise UnderstandingDataError("adjudication_note must be a string or null")

    n_rater = raw["n_rater"]
    n_rater_pre = raw["n_rater_pre"]
    if (
        isinstance(n_rater, bool)
        or not isinstance(n_rater, int)
        or n_rater < 1
        or isinstance(n_rater_pre, bool)
        or not isinstance(n_rater_pre, int)
        or n_rater_pre < 1
    ):
        raise UnderstandingDataError("n_rater and n_rater_pre must be integers >= 1")

    return {
        "schema": SCHEMA_ROW,
        "version": DATASET_VERSION,
        "rubric": DATASET_RUBRIC,
        "commander": DATASET_COMMANDER,
        "bracket": DATASET_BRACKET,
        "oracle_id": _non_empty_str(raw, "oracle_id"),
        "card": _non_empty_str(raw, "card"),
        "art": art,
        "mana_value": _score_range(raw, "mana_value", 0.0, 100.0),
        "mana_cost": str(raw["mana_cost"]),
        "type_line": str(raw["type_line"]),
        "main_role": str(raw["main_role"]),
        "roles": [str(x) for x in raw["roles"]],  # type: ignore[union-attr]
        "game_changer": bool(raw["game_changer"]),
        "in_active_deck": bool(raw["in_active_deck"]),
        "subpackage_tags": [str(x) for x in raw["subpackage_tags"]],  # type: ignore[union-attr]
        "context_mode": context_mode,
        "primary_metric": PRIMARY_METRIC,
        "H_hol": h_hol,
        "band": band,
        "G_hol_raters": g_hol_raters,
        "G_hol_span": _score_range(raw, "G_hol_span", 0.0, 100.0),
        "G_hol_span_pre": _score_range(raw, "G_hol_span_pre", 0.0, 100.0),
        "G_hol_marke": str(raw["G_hol_marke"]),
        "N_risk": n_risk,
        "n_risk_band": n_risk_band,
        "H_ref": h_ref,
        "band_ref": band_ref,
        "G_ref": g_ref,
        "G_ref_pre": g_ref_pre,
        "G_raw": g_raw,
        "G_nodbl": g_nodbl,
        "konsistenz_delta": _score_range(raw, "konsistenz_delta", -100.0, 100.0),
        "konsistenz_flag_gt12": bool(raw["konsistenz_flag_gt12"]),
        "scores": scores,
        "scores_pre": scores_pre,
        "rater_G_ref": rater_g_ref,
        "rater_scores": rater_scores,
        "n_rater": n_rater,
        "n_rater_pre": n_rater_pre,
        "spannweite": _score_range(raw, "spannweite", 0.0, 100.0),
        "spannweite_pre": _score_range(raw, "spannweite_pre", 0.0, 100.0),
        "sd": _score_range(raw, "sd", 0.0, 100.0),
        "marke": str(raw["marke"]),
        "marke_pre": str(raw["marke_pre"]),
        "vetoes": [str(x) for x in raw["vetoes"]],  # type: ignore[union-attr]
        "adjudiziert": bool(raw["adjudiziert"]),
        "dropped_raters": [str(x) for x in raw["dropped_raters"]],  # type: ignore[union-attr]
        "adjudication_note": adj_note,
        "arbitration_review": dict(arb_rev) if arb_rev is not None else None,
        "claim_audit_flags": [dict(x) for x in cflags],
        "schicht": _non_empty_str(raw, "schicht"),
        "confidence": confidence,
        "uncertainty": str(raw["uncertainty"]),
        "reason": _non_empty_str(raw, "reason"),
        "notes": {str(k): str(v) for k, v in notes.items()},
        "rule_claims": [dict(x) for x in claims],
        "representative_rater": _non_empty_str(raw, "representative_rater"),
        "rater_tier": _non_empty_str(raw, "rater_tier"),
    }


def parse_lines(lines: list[str]) -> dict[str, UnderstandingV4Row]:
    """Decode and validate all lines by ``oracle_id``; fail closed on any error."""
    rows: dict[str, UnderstandingV4Row] = {}
    errors: list[str] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = parse_row(json.loads(line))
        except json.JSONDecodeError as error:
            errors.append(f"line {number}: not valid JSON ({error.msg})")
            continue
        except UnderstandingDataError as error:
            errors.append(f"line {number}: {error}")
            continue
        except (ValueError, OverflowError, RecursionError) as error:
            errors.append(f"line {number}: cannot be decoded ({type(error).__name__})")
            continue
        oid = row["oracle_id"]
        if oid in rows:
            errors.append(f"line {number}: oracle_id {oid} appears twice")
            continue
        rows[oid] = row
    if errors:
        shown = "; ".join(errors[:MAX_ERRORS])
        more = f" (+{len(errors) - MAX_ERRORS} more)" if len(errors) > MAX_ERRORS else ""
        raise UnderstandingDataError(f"{len(errors)} broken v4.1 line(s): {shown}{more}")
    return rows


def load(path: Path | None = None) -> dict[str, UnderstandingV4Row]:
    """Load ``card_understanding_v4.jsonl`` (fail closed on missing or broken file)."""
    target = DATASET_PATH if path is None else path
    if not target.is_file():
        raise DatasetNotFoundError(f"Datensatz v4.1 nicht gefunden: {target.name}")
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise UnderstandingDataError(
            f"v4.1 data file cannot be read ({type(error).__name__})"
        ) from error
    return parse_lines(text.splitlines())


def stamp(path: Path | None = None) -> tuple[str, int, int] | None:
    target = DATASET_PATH if path is None else path
    try:
        st = os.stat(target)
    except OSError:
        return None
    return (str(target), st.st_size, st.st_mtime_ns)


_CACHE: dict[str, tuple[tuple[str, int, int], dict[str, UnderstandingV4Row]]] = {}


def load_cached(path: Path | None = None) -> dict[str, UnderstandingV4Row]:
    """Cached ``load()`` keyed by file identity (path, size, mtime_ns)."""
    found = stamp(path)
    if found is None:
        return load(path)
    key = str(DATASET_PATH if path is None else path)
    hit = _CACHE.get(key)
    if hit is not None and hit[0] == found:
        return hit[1]
    rows = load(path)
    _CACHE[key] = (found, rows)
    return rows


def load_meta(path: Path | None = None) -> dict[str, object]:
    """Load ``card_understanding_v4.meta.json`` (fail closed)."""
    target = META_PATH if path is None else path
    if not target.is_file():
        raise DatasetNotFoundError(f"Metadaten v4.1 nicht gefunden: {target.name}")
    try:
        doc = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise UnderstandingDataError(
            f"v4.1 metadata cannot be read ({type(error).__name__})"
        ) from error
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA_META:
        raise UnderstandingDataError(f"v4.1 metadata schema must be {SCHEMA_META!r}")
    return doc


def load_optional_json_map(path: Path, *, expected_key: str) -> dict[str, dict[str, object]] | None:
    """Load an optional Stage-2 JSON summary mapping ``oracle_id -> record`` (None if absent)."""
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise UnderstandingDataError(
            f"Stage-2 summary {path.name} cannot be read ({type(error).__name__})"
        ) from error
    if not isinstance(doc, dict) or not isinstance(doc.get(expected_key), dict):
        raise UnderstandingDataError(
            f"Stage-2 summary {path.name} lacks object field {expected_key!r}"
        )
    raw_map = doc[expected_key]
    out: dict[str, dict[str, object]] = {}
    for oid, rec in raw_map.items():
        if not isinstance(rec, dict):
            raise UnderstandingDataError(f"Stage-2 summary {path.name} entry {oid!r} not an object")
        out[str(oid)] = dict(rec)
    return out


def load_optional_json(
    path: Path, *, expected_schema: str | None = None
) -> dict[str, object] | None:
    """Load an optional Stage-2 JSON document (None if absent; fail closed if malformed)."""
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise UnderstandingDataError(
            f"Stage-2 document {path.name} cannot be read ({type(error).__name__})"
        ) from error
    if not isinstance(doc, dict):
        raise UnderstandingDataError(f"Stage-2 document {path.name} must be a JSON object")
    if expected_schema is not None and doc.get("schema") != expected_schema:
        raise UnderstandingDataError(
            f"Stage-2 document {path.name} schema {doc.get('schema')!r} != {expected_schema!r}"
        )
    return doc
