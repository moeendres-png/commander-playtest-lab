"""Batch simulation runner and analysis for Commander Studio (Meilenstein 5).

Runs series of games in isolated processes with deterministic seeds,
aggregates win rates with explicit denominators and Wilson confidence intervals,
records card telemetry, and persists results into StudioStore (simulation_run and simulation_card).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from commander_lab.bridge_qualification import (
    BRIDGE_AHEAD,
    BRIDGE_ALIGNED,
    BRIDGE_UNKNOWN,
    QUALIFICATION_REASON_OUTSIDE_SEAT_RANGE,
    apply_seat_range_qualification,
    bridge_qualification,
    outside_qualified_seat_range,
    seat_qualification_fields,
    seat_range_qualified,
)
from commander_lab.qualification.current_boundary.bridge_launcher import (
    canonical_xmage_engine_pin as canonical_xmage_engine_pin,
)

from . import cache, launch, series_reservation
from .decks import DECK_SIZE, lab_snapshot
from .game_pool import kill_process_tree
from .games import COHORT_PLAYED, COHORT_SIMULATED, game_cohort, games_folder, read_game
from .launch import (
    ENGINE_COMMAND_ENV,
    POD_PRESETS,
    SeriesEngine,
    checked_series_settings,
    command_text,
    engine_state,
    pod_opponent_ids,
    preflight_snapshot_cards,
    resolve_opponent_paths,
    series_engine,
    validate_commander_snapshot_size,
)
from .launch import (
    bridge_jar_sha256 as command_bridge_jar_sha256,
)
from .store import DataClass, StudioStore, now_utc

# What ``save_batch_to_store`` writes (``cache.write``): the series tables, its source row and
# the commander binding of that source.
_SERIES_WRITES = frozenset({cache.Group.SIMULATION, cache.Group.IMPORT})

PILOT_POLICY = "GenericCommanderPilot 1.0.0"


def _preflight_snapshot_cards(label: str, snapshot: dict[str, object]) -> None:
    """Fail closed before batch start if a deck snapshot has unsupported or unknown cards."""
    preflight_snapshot_cards(label, snapshot)


def _atomic_write_json(path: Path, payload: Mapping[str, object]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp.{os.getpid()}")
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    try:
        with tmp.open("w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise
    return path


def _as_int(value: object, default: int = 0) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, (float, str)):
        try:
            return int(value)
        except ValueError:
            return default
    return default


def _as_float(value: object, default: float = 0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def wilson_interval_unrounded(
    wins: float, total: int, confidence: float = 0.95
) -> tuple[float, float]:
    """Unrounded Wilson score confidence interval for a binomial proportion."""
    if total <= 0:
        return (0.0, 0.0)
    p = max(0.0, min(1.0, wins / total))
    z = 2.576 if confidence >= 0.99 else 1.95996
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    variance_term = (p * (1.0 - p)) / total + (z * z) / (4.0 * total * total)
    spread = (z * math.sqrt(max(0.0, variance_term))) / denom
    return (max(0.0, center - spread), min(1.0, center + spread))


def wilson_score_interval(wins: float, total: int, confidence: float = 0.95) -> tuple[float, float]:
    """Wilson score confidence interval for a binomial proportion.

    Guarantees no false certainty or fabricated claims: for 0 or small denominators,
    the interval explicitly reflects the large uncertainty.
    """
    lower, upper = wilson_interval_unrounded(wins, total, confidence)
    return (round(lower, 4), round(upper, 4))


#: Playgroup 4-seat win-rate reference (static constant, no network fetch; #1527, G-SIM Punkt 4).
#: Direct comparison is valid ONLY when ``table_size == 4``.
PLAYGROUP_SEAT_CURVE_REFERENCE: dict[str, object] = {
    "source": "Playgroup",
    "as_of": "2026-11-16",
    "table_size": 4,
    "n": 300240,
    "seats": [
        {"seat": 1, "win_rate_pct": 29.1},
        {"seat": 2, "win_rate_pct": 25.7},
        {"seat": 3, "win_rate_pct": 23.6},
        {"seat": 4, "win_rate_pct": 21.5},
    ],
    "caveats": (
        "Casual, Selbstangabe, Sitz nicht randomisiert, Unentschieden ausgeschlossen; "
        "Referenz gilt nur für 4 Sitze."
    ),
}

CONSISTENCY_ORIGIN_EXACT = "exact_calculated"
CONSISTENCY_ORIGIN_ENGINE_PILOT_INDEPENDENT = "engine_pilot_independent"
CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT = "engine_pilot_dependent"

CONSISTENCY_ORIGIN_LABELS: dict[str, str] = {
    CONSISTENCY_ORIGIN_EXACT: "Exakt gerechnet",
    CONSISTENCY_ORIGIN_ENGINE_PILOT_INDEPENDENT: "Engine, pilotunabhängig",
    CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT: "Engine, pilotabhängig",
}


def _playgroup_reference_copy() -> dict[str, object]:
    raw_seats = PLAYGROUP_SEAT_CURVE_REFERENCE["seats"]
    seats_copy = [dict(item) for item in raw_seats] if isinstance(raw_seats, list) else []
    return {
        "source": PLAYGROUP_SEAT_CURVE_REFERENCE["source"],
        "as_of": PLAYGROUP_SEAT_CURVE_REFERENCE["as_of"],
        "table_size": PLAYGROUP_SEAT_CURVE_REFERENCE["table_size"],
        "n": PLAYGROUP_SEAT_CURVE_REFERENCE["n"],
        "seats": seats_copy,
        "caveats": PLAYGROUP_SEAT_CURVE_REFERENCE["caveats"],
    }


def _derive_pilot_fingerprint(style: float | None = None) -> str | None:
    """Derive the real pilot code/data fingerprint; returns None if pilot data is unavailable."""
    try:
        from commander_lab.models.pilots import PilotStrength

        from .pilot_fingerprint import pilot_fingerprint
        from .play import studio_policy_version

        return pilot_fingerprint(
            policy_version=studio_policy_version(),
            strength=PilotStrength.NEAR_OPTIMAL_HEURISTIC.value,
            style=style,
        )
    except (ImportError, OSError, ValueError):
        return None


def _fmt_win_count(wins: float) -> str:
    rounded = round(wins, 4)
    return str(int(rounded)) if float(rounded).is_integer() else str(round(rounded, 2))


def _resolve_starting_seat(game: Mapping[str, object], table_size: int) -> int | None:
    """Resolve 0-based ``starting_player_seat`` from explicit field or ``seed % table_size``.

    Fail-closed: returns ``None`` if neither a valid ``starting_player_seat`` nor an integer
    ``seed`` is present (never guesses 0).
    """
    raw_start = game.get("starting_player_seat")
    if type(raw_start) is int and 0 <= raw_start < table_size:
        return raw_start
    raw_seed = game.get("seed")
    if type(raw_seed) is int:
        return raw_seed % table_size
    return None


def compute_seat_curve(
    games: Sequence[Mapping[str, object]],
    *,
    table_size: int | None,
) -> dict[str, object]:
    """Turn-order seat win-rate curve (1..table_size) with 95% Wilson CI and Playgroup reference.

    Each game maps its 0-based ``winner_seats`` to 0-based turn-order position
    ``(winner_seat - starting_seat) % table_size`` where ``starting_seat`` comes from
    ``starting_player_seat`` or ``seed % table_size`` (matching ``full_game.py``). Seat 1 is
    the starting player. Games without a resolvable starting seat are NOT guessed (fail-closed)
    and are counted in ``games_without_starting_seat``.
    Direct comparison against ``PLAYGROUP_SEAT_CURVE_REFERENCE`` is enabled ONLY when
    ``table_size == 4``; for any other or unknown table size, no reference value is fabricated.
    """
    valid_size = type(table_size) is int and table_size >= 2
    reference_comparable = valid_size and table_size == 4
    ref_by_seat: dict[int, float] = {1: 29.1, 2: 25.7, 3: 23.6, 4: 21.5}
    seats_out: list[dict[str, object]] = []
    mapped_winner_positions: list[list[int]] = []
    unmapped_games = 0

    if valid_size and table_size is not None:
        for game in games:
            start = _resolve_starting_seat(game, table_size)
            if start is None:
                unmapped_games += 1
                continue
            raw_ws = game.get("winner_seats")
            ws_list = (
                raw_ws
                if isinstance(raw_ws, Sequence) and not isinstance(raw_ws, (str, bytes))
                else ()
            )
            mapped = [
                (w - start) % table_size for w in ws_list if type(w) is int and 0 <= w < table_size
            ]
            mapped_winner_positions.append(mapped)

        total_mapped = len(mapped_winner_positions)
        for seat_idx in range(table_size):
            seat_num = seat_idx + 1
            wins = sum(
                (1.0 / len(ws)) if ws and seat_idx in ws else 0.0 for ws in mapped_winner_positions
            )
            win_rate = round(wins / total_mapped, 4) if total_mapped > 0 else None
            win_rate_pct = round(win_rate * 100.0, 1) if win_rate is not None else None
            if total_mapped > 0:
                ci_low, ci_high = wilson_score_interval(wins, total_mapped, confidence=0.95)
                ci95: list[float] | None = [ci_low, ci_high]
                ci95_pct: list[float] | None = [round(ci_low * 100.0, 1), round(ci_high * 100.0, 1)]
            else:
                ci95 = None
                ci95_pct = None
            seats_out.append(
                {
                    "seat": seat_num,
                    "wins": round(wins, 4),
                    "games": total_mapped,
                    "n_of_N": f"{_fmt_win_count(wins)}/{total_mapped}"
                    if total_mapped > 0
                    else "unbekannt",
                    "win_rate": win_rate,
                    "win_rate_pct": win_rate_pct,
                    "ci95": ci95,
                    "ci95_pct": ci95_pct,
                    "reference_win_rate_pct": (
                        ref_by_seat.get(seat_num) if reference_comparable else None
                    ),
                }
            )
    else:
        total_mapped = 0

    if reference_comparable:
        reference_note = (
            "Direkter Vergleich mit Playgroup-Referenz (4 Sitze, n = 300.240, Stand 2026-11-16; "
            "Casual, Selbstangabe, Sitz nicht randomisiert, Unentschieden ausgeschlossen)."
        )
    elif valid_size:
        reference_note = (
            f"Playgroup-Referenz gilt nur für 4 Sitze (diese Serie: {table_size} Sitze); "
            "kein direkter Vergleich."
        )
    else:
        reference_note = (
            "Playgroup-Referenz gilt nur für 4 Sitze (Tischgröße unbekannt); "
            "kein direkter Vergleich."
        )

    return {
        "table_size": table_size if valid_size else None,
        "games_completed": total_mapped,
        "games_without_starting_seat": unmapped_games,
        "seats": seats_out,
        "reference": _playgroup_reference_copy(),
        "reference_comparable": reference_comparable,
        "reference_note": reference_note,
    }


def _normalize_omission_by_kind(raw: object) -> dict[str, dict[str, object]] | None:
    if not isinstance(raw, Mapping):
        return None
    out: dict[str, dict[str, object]] = {}
    for kind_name, raw_entry in raw.items():
        if not isinstance(kind_name, str) or not isinstance(raw_entry, Mapping):
            return None
        om = raw_entry.get("omissions")
        opp = raw_entry.get("opportunities")
        if not (type(om) is int and type(opp) is int and opp >= 0 and 0 <= om <= opp):
            return None
        cleaned: dict[str, object] = {
            "omissions": om,
            "opportunities": opp,
            "rate": round(om / opp, 4) if opp > 0 else None,
            "display": f"{om}/{opp}" if opp > 0 else "unbekannt",
        }
        turn_limit = raw_entry.get("turn_limit")
        if turn_limit is not None:
            if type(turn_limit) is not int or turn_limit < 1:
                return None
            cleaned["turn_limit"] = turn_limit
        out[kind_name] = cleaned
    return out or None


def _normalize_pilot_omissions(
    pilot_omissions: Mapping[str, object] | None,
) -> dict[str, object]:
    """Normalize pilot omissions audit data; missing or invalid data is ALWAYS 'unbekannt'/None."""
    unknown: dict[str, object] = {
        "status": "unbekannt",
        "series": None,
        "by_seat": None,
        "display": "unbekannt",
    }
    if not isinstance(pilot_omissions, Mapping):
        return unknown
    raw_series = pilot_omissions.get("series")
    series_entry: dict[str, object] | None = None
    if raw_series is not None:
        if not isinstance(raw_series, Mapping):
            return unknown
        om = raw_series.get("omissions")
        opp = raw_series.get("opportunities")
        if not (type(om) is int and type(opp) is int and opp > 0 and 0 <= om <= opp):
            return unknown
        series_entry = {
            "omissions": om,
            "opportunities": opp,
            "rate": round(om / opp, 4),
            "display": f"{om}/{opp}",
        }
        series_by_kind = _normalize_omission_by_kind(raw_series.get("by_kind"))
        if series_by_kind is not None:
            series_entry["by_kind"] = series_by_kind

    raw_seats = pilot_omissions.get("by_seat")
    seats_out: list[dict[str, object]] | None = None
    if raw_seats is not None:
        if not isinstance(raw_seats, list):
            return unknown
        parsed_seats: list[dict[str, object]] = []
        for entry in raw_seats:
            if not isinstance(entry, Mapping):
                return unknown
            seat = entry.get("seat")
            om = entry.get("omissions")
            opp = entry.get("opportunities")
            if not (
                type(seat) is int
                and seat >= 1
                and type(om) is int
                and type(opp) is int
                and opp > 0
                and 0 <= om <= opp
            ):
                return unknown
            seat_entry: dict[str, object] = {
                "seat": seat,
                "omissions": om,
                "opportunities": opp,
                "rate": round(om / opp, 4),
                "display": f"{om}/{opp}",
            }
            seat_by_kind = _normalize_omission_by_kind(entry.get("by_kind"))
            if seat_by_kind is not None:
                seat_entry["by_kind"] = seat_by_kind
            parsed_seats.append(seat_entry)
        if parsed_seats:
            seats_out = parsed_seats

    if series_entry is None and seats_out is None:
        return unknown
    out: dict[str, object] = {
        "status": "measured",
        "series": series_entry,
        "by_seat": seats_out,
        "display": str(series_entry["display"]) if series_entry is not None else "gemessen",
    }
    for meta_key, min_val in (
        ("commander_turn_limit", 1),
        ("games_audited", 0),
        ("games_requested", 0),
        ("total_decisions", 0),
    ):
        meta_val = pilot_omissions.get(meta_key)
        if type(meta_val) is int and meta_val >= min_val:
            out[meta_key] = meta_val
    return out


def build_validity_block(
    *,
    seat_curve: Mapping[str, object],
    pilot_fingerprint: str | None = None,
    pods: str | Sequence[object] | None = None,
    engine_version: str | None = None,
    pilot_omissions: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Canonical validity block for every SIMULATE series result (#1527, G-SIM Punkt 4)."""
    fp_text = (
        pilot_fingerprint.strip()
        if isinstance(pilot_fingerprint, str) and pilot_fingerprint.strip()
        else "unbekannt"
    )
    if isinstance(pods, str) and pods.strip():
        pods_text = pods.strip()
    elif isinstance(pods, Sequence) and not isinstance(pods, (str, bytes)):
        cleaned = [str(p).strip() for p in pods if p is not None and str(p).strip()]
        pods_text = ", ".join(cleaned) if cleaned else "unbekannt"
    else:
        pods_text = "unbekannt"
    ver_text = (
        engine_version.strip()
        if isinstance(engine_version, str) and engine_version.strip()
        else "unbekannt"
    )
    omissions_block = _normalize_pilot_omissions(pilot_omissions)
    validity_statement = (
        f"Gilt für diese Piloten (Fingerabdruck: {fp_text}), "
        f"diese Pods ({pods_text}), "
        f"diese Engine-Version ({ver_text}); "
        "keine Aussage über menschliches Spiel."
    )
    return {
        "data_class": DataClass.SIMULATED_RESULT.value,
        "seat_curve": dict(seat_curve),
        "pilot_omissions": omissions_block,
        "pilot_fingerprint": fp_text,
        "pods": pods_text,
        "engine_version": ver_text,
        "validity_statement": validity_statement,
    }


def build_consistency_table(rows: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Structure consistency metrics into the three canonical origin classes (#1527)."""
    grouped: dict[str, list[dict[str, object]]] = {key: [] for key in CONSISTENCY_ORIGIN_LABELS}
    normalized_rows: list[dict[str, object]] = []
    for row in rows:
        origin = str(row.get("origin_class") or "")
        if origin not in CONSISTENCY_ORIGIN_LABELS:
            raise ValueError(f"unknown consistency origin_class: {origin!r}")
        entry = dict(row)
        entry["origin_label"] = CONSISTENCY_ORIGIN_LABELS[origin]
        normalized_rows.append(entry)
        grouped[origin].append(entry)
    return {
        "data_class": DataClass.SIMULATED_RESULT.value,
        "origin_classes": [
            {"key": key, "label": label} for key, label in CONSISTENCY_ORIGIN_LABELS.items()
        ],
        "rows": normalized_rows,
        "by_origin_class": grouped,
    }


def _norm_card_name(name: str) -> str:
    return name.split(" // ", 1)[0].split(" (", 1)[0].strip().casefold()


def _resolve_seat_plan(
    header: Mapping[str, object],
    candidate_seat: int,
    override: Mapping[str, object] | None,
) -> Mapping[str, object] | None:
    if isinstance(override, Mapping):
        return override
    raw_seats = header.get("seats")
    if not isinstance(raw_seats, list):
        return None
    for entry in raw_seats:
        if isinstance(entry, Mapping) and entry.get("seat") == candidate_seat:
            plan = entry.get("deck_plan")
            return plan if isinstance(plan, Mapping) else None
    if 0 <= candidate_seat < len(raw_seats):
        entry = raw_seats[candidate_seat]
        if isinstance(entry, Mapping):
            plan = entry.get("deck_plan")
            return plan if isinstance(plan, Mapping) else None
    return None


def _plan_name_bucket(plan: Mapping[str, object], key: str) -> set[str]:
    raw = plan.get(key)
    if not isinstance(raw, (list, tuple, set, frozenset)):
        return set()
    return {_norm_card_name(item) for item in raw if isinstance(item, str) and item.strip()}


def _player_for_seat(players: object, candidate_seat: int) -> Mapping[str, object] | None:
    if not isinstance(players, list) or candidate_seat < 0:
        return None
    for entry in players:
        if isinstance(entry, Mapping) and entry.get("seat") == candidate_seat:
            return entry
    if candidate_seat < len(players):
        entry = players[candidate_seat]
        if isinstance(entry, Mapping):
            return entry
    return None


def _compute_plan_telemetry(
    plan: Mapping[str, object],
    frames: Sequence[Mapping[str, object]],
    candidate_seat: int,
    offered_cards: set[str],
    cast_cards: Mapping[str, int],
) -> dict[str, object]:
    combos_raw = plan.get("combos")
    combos_parsed: list[tuple[str, frozenset[str]]] = []
    combo_cards_from_lines: set[str] = set()
    if isinstance(combos_raw, (list, tuple)):
        for idx, item in enumerate(combos_raw):
            if not isinstance(item, Mapping):
                continue
            raw_cards = item.get("cards")
            if not isinstance(raw_cards, (list, tuple)):
                continue
            folded = frozenset(
                _norm_card_name(c) for c in raw_cards if isinstance(c, str) and c.strip()
            )
            if len(folded) < 2:
                continue
            cid = str(item.get("combo_id") or f"combo-{idx}")
            combos_parsed.append((cid, folded))
            combo_cards_from_lines.update(folded)

    role_sets: dict[str, set[str]] = {
        "combo_card": _plan_name_bucket(plan, "combo_cards") | combo_cards_from_lines,
        "key_card": _plan_name_bucket(plan, "key_cards"),
        "engine": _plan_name_bucket(plan, "engines"),
        "answer": _plan_name_bucket(plan, "answers"),
    }
    if not combos_parsed and not any(role_sets.values()):
        return {}

    combos_assembled: set[str] = set()
    combos_deployed: set[str] = set()
    min_assembled_round: int | None = None
    min_deployed_round: int | None = None
    command_seen: set[str] = set()

    for frame in frames:
        c_player = _player_for_seat(frame.get("players"), candidate_seat)
        if c_player is None:
            continue
        turn = frame.get("turn")
        turn_int = turn if isinstance(turn, int) else None
        command_zone: set[str] = set()
        cmd = c_player.get("command")
        if isinstance(cmd, list):
            for cname in cmd:
                if isinstance(cname, str) and cname and cname != "(verdeckt)":
                    norm_cmd = _norm_card_name(cname)
                    command_zone.add(norm_cmd)
                    command_seen.add(norm_cmd)
        if not combos_parsed:
            continue
        deployed_zone: set[str] = set()
        bf = c_player.get("battlefield")
        if isinstance(bf, list):
            for perm in bf:
                if isinstance(perm, Mapping):
                    pname = perm.get("name")
                    if isinstance(pname, str) and pname and pname != "(verdeckt)":
                        deployed_zone.add(_norm_card_name(pname))
        hand_zone: set[str] = set()
        hand = c_player.get("hand")
        if isinstance(hand, list):
            for hname in hand:
                if isinstance(hname, str) and hname and hname != "(verdeckt)":
                    hand_zone.add(_norm_card_name(hname))
        assembled_zone = deployed_zone | hand_zone | command_zone
        for cid, cset in combos_parsed:
            if cset <= assembled_zone:
                combos_assembled.add(cid)
                if turn_int is not None and (
                    min_assembled_round is None or turn_int < min_assembled_round
                ):
                    min_assembled_round = turn_int
            if cset <= deployed_zone:
                combos_deployed.add(cid)
                if turn_int is not None and (
                    min_deployed_round is None or turn_int < min_deployed_round
                ):
                    min_deployed_round = turn_int

    offered_norm = {_norm_card_name(c) for c in offered_cards} | command_seen
    cast_norm = {_norm_card_name(c) for c in cast_cards}
    roles_stats: dict[str, dict[str, int]] = {}
    for role_key, card_set in role_sets.items():
        cast_hits = card_set & cast_norm
        offered_hits = card_set & (offered_norm | cast_hits)
        roles_stats[role_key] = {
            "in_plan": len(card_set),
            "offered": len(offered_hits),
            "cast": len(cast_hits),
        }

    return {
        "has_plan": True,
        "provenance": str(plan.get("provenance") or "abgeleitet, nicht gemessen"),
        "combo_lines_in_plan": len(combos_parsed),
        "combos_assembled": sorted(combos_assembled),
        "combos_deployed": sorted(combos_deployed),
        "combo_assembled": bool(combos_assembled),
        "combo_deployed": bool(combos_deployed),
        "first_combo_assembled_round": min_assembled_round,
        "first_combo_deployed_round": min_deployed_round,
        "roles": roles_stats,
    }


@dataclass
class GameSummary:
    game_id: str
    seed: int
    status: str  # "finished" | "failed"
    winner_seats: list[int] = field(default_factory=list)
    decision_count: int = 0
    rounds: int = 0
    candidate_won: bool = False
    failure_class: str | None = None
    failure_message: str | None = None
    log_path: str | None = None
    bridge_jar_sha256: str | None = None
    bridge_qualification_state: str | None = None
    covered_by_sealed_epoch: bool = False
    table_size: int | None = None
    starting_player_seat: int | None = None
    pilot_fingerprint: str | None = None
    engine_pin: str | None = None
    observed_cards: dict[str, dict[str, object]] = field(default_factory=dict)
    plan_telemetry: dict[str, object] = field(default_factory=dict)
    seat_placements: dict[int, int] = field(default_factory=dict)

    @property
    def seat_range_qualified(self) -> bool | None:
        return seat_range_qualified(self.table_size)

    @property
    def outside_qualified_seat_range(self) -> bool:
        return outside_qualified_seat_range(self.table_size)

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "game_id": self.game_id,
            "seed": self.seed,
            "status": self.status,
            "winner_seats": self.winner_seats,
            "decision_count": self.decision_count,
            "rounds": self.rounds,
            "candidate_won": self.candidate_won,
            "failure_class": self.failure_class,
            "failure_message": self.failure_message,
            "log_path": self.log_path,
            "bridge_jar_sha256": self.bridge_jar_sha256,
            "bridge_qualification_state": self.bridge_qualification_state,
            "covered_by_sealed_epoch": self.covered_by_sealed_epoch,
            **seat_qualification_fields(self.table_size),
        }
        if self.table_size is not None:
            payload["table_size"] = self.table_size
        if self.starting_player_seat is not None:
            payload["starting_player_seat"] = self.starting_player_seat
        if self.pilot_fingerprint is not None:
            payload["pilot_fingerprint"] = self.pilot_fingerprint
        if self.engine_pin is not None:
            payload["engine_pin"] = self.engine_pin
        if self.plan_telemetry:
            payload["plan_telemetry"] = self.plan_telemetry
        if self.seat_placements:
            payload["seat_placements"] = {
                str(seat): rank for seat, rank in sorted(self.seat_placements.items())
            }
        return payload


def _derive_seat_placements(
    frames: Sequence[Mapping[str, object]],
    winner_seats: Sequence[int],
    table_size: int | None,
) -> dict[int, int]:
    """Derive per-seat placements (1 = winner, 2..N = reverse elimination order) from logs.

    Classified as MODELED (#1828 Paket 2): uses only engine-published ``winner_seats`` and
    chronological ``players[].lost`` frame transitions. Seats without a recorded win or observed
    ``lost: true`` transition stay unassigned (reported as unknown), never guessed.
    """
    placements: dict[int, int] = {}
    winners = {int(seat) for seat in winner_seats if type(seat) is int and seat >= 0}
    for seat in winners:
        placements[seat] = 1
    first_lost_frame: dict[int, int] = {}
    for frame_idx, frame in enumerate(frames):
        raw_players = frame.get("players")
        if not isinstance(raw_players, list):
            continue
        for player in raw_players:
            if not isinstance(player, Mapping):
                continue
            raw_seat = player.get("seat")
            if isinstance(raw_seat, bool) or not isinstance(raw_seat, int):
                continue
            seat = raw_seat
            if seat < 0 or seat in winners:
                continue
            if table_size is not None and seat >= table_size:
                continue
            if player.get("lost") is True and seat not in first_lost_frame:
                first_lost_frame[seat] = frame_idx
    if not first_lost_frame:
        return placements
    if not winners and (type(table_size) is not int or table_size < 2):
        # Draw without known table size: survival count of non-lost seats is unknown
        return placements
    unobserved_non_winners = (
        max(0, table_size - len(winners) - len(first_lost_frame))
        if type(table_size) is int and table_size >= 2
        else 0
    )
    # Longest survival (highest frame index where lost=True first appears) gets best rank after
    # winners and any seats whose loss was not observed (survived to end/draw).
    grouped_by_frame: dict[int, list[int]] = {}
    for seat, lost_idx in first_lost_frame.items():
        grouped_by_frame.setdefault(lost_idx, []).append(seat)
    next_rank = (len(winners) + 1 if winners else 1) + unobserved_non_winners
    for lost_idx in sorted(grouped_by_frame, reverse=True):
        group = grouped_by_frame[lost_idx]
        for seat in group:
            placements[seat] = next_rank
        next_rank += len(group)
    return placements


def aggregate_placements(
    games: Sequence[GameSummary],
    table_size: int | None,
    seat_labels: Sequence[str | None] = (),
) -> dict[str, object] | None:
    """Aggregate modeled per-seat placement distributions across finished games (#1828)."""
    finished = [g for g in games if g.status == "finished"]
    if type(table_size) is not int or table_size < 2 or not finished:
        return None
    total_games = len(finished)
    by_seat: list[dict[str, object]] = []
    for seat in range(table_size):
        rank_counts = Counter[int]()
        unknown_count = 0
        known_ranks: list[int] = []
        for g in finished:
            rank = g.seat_placements.get(seat)
            if type(rank) is int and 1 <= rank <= table_size:
                rank_counts[rank] += 1
                known_ranks.append(rank)
            else:
                unknown_count += 1
        by_seat.append(
            {
                "seat": seat + 1,
                "label": seat_labels[seat] if seat < len(seat_labels) else None,
                "games": total_games,
                "ranks": {str(r): rank_counts.get(r, 0) for r in range(1, table_size + 1)},
                "unknown": unknown_count,
                "mean_placement": round(sum(known_ranks) / len(known_ranks), 2)
                if known_ranks
                else None,
            }
        )
    return {
        "data_class": "MODELED",
        "provenance": (
            "abgeleitet aus Spielverlauf (winner_seats + players[].lost), "
            "keine Engine-Platzierungsmeldung"
        ),
        "games": total_games,
        "by_seat": by_seat,
    }


def extract_game_log_telemetry(
    data_folder: str | Path,
    game_id: str,
    candidate_seat: int = 0,
    *,
    deck_plan: Mapping[str, object] | None = None,
) -> GameSummary:
    """Read a recorded game log and extract candidate-seat telemetry and outcome."""
    try:
        data = read_game(data_folder, game_id, start=0, count=1000)
    except (KeyError, ValueError, OSError) as exc:
        return GameSummary(
            game_id=game_id,
            seed=0,
            status="failed",
            failure_class="ReadGameError",
            failure_message=str(exc),
        )

    hdr_raw = data.get("header")
    hdr = hdr_raw if isinstance(hdr_raw, dict) else {}
    seed = _as_int(hdr.get("seed"), 0)
    cohort = game_cohort(hdr)
    if cohort != COHORT_SIMULATED:
        # A game with a human seat (#1662), or of unreadable cohort, is never a simulated game:
        # it enters no batch summary, card telemetry or stored simulation run.
        return GameSummary(
            game_id=game_id,
            seed=seed,
            status="failed",
            failure_class="PlayedGameExcluded" if cohort == COHORT_PLAYED else "CohortUnknown",
            failure_message=f"game log of cohort {cohort}, not {COHORT_SIMULATED}",
        )
    result_raw = data.get("result")
    result = result_raw if isinstance(result_raw, dict) else {}
    status = str(result.get("status") or ("running" if data.get("running") else "failed"))
    raw_sha = hdr.get("bridge_jar_sha256") or result.get("bridge_jar_sha256")
    bridge_jar_sha256 = str(raw_sha) if isinstance(raw_sha, str) and raw_sha else None
    raw_qual = hdr.get("bridge_qualification_state") or result.get("bridge_qualification_state")
    bridge_qualification_state = str(raw_qual) if isinstance(raw_qual, str) and raw_qual else None
    raw_seats_hdr = hdr.get("seats")
    table_size = (
        len(raw_seats_hdr) if isinstance(raw_seats_hdr, list) and len(raw_seats_hdr) >= 2 else None
    )
    covered_by_sealed_epoch = (
        bool(hdr.get("covered_by_sealed_epoch"))
        and bridge_qualification_state == BRIDGE_ALIGNED
        and bridge_jar_sha256 is not None
        and not outside_qualified_seat_range(table_size)
    )
    raw_winners = result.get("winner_seats")
    winner_seats: list[int] = (
        [_as_int(s) for s in raw_winners if isinstance(s, (int, float, str))]
        if isinstance(raw_winners, list)
        else []
    )
    candidate_won = candidate_seat in winner_seats
    decision_count = _as_int(result.get("decision_count") or data.get("total"), 0)

    # Collect all frames (paginating if the log exceeds 1000 frames)
    raw_frames = data.get("frames")
    frames: list[dict[str, object]] = (
        [f for f in raw_frames if isinstance(f, dict)] if isinstance(raw_frames, list) else []
    )
    total_frames = _as_int(data.get("total"), len(frames))
    offset = len(frames)
    while offset < total_frames:
        try:
            more = read_game(data_folder, game_id, start=offset, count=1000)
        except (KeyError, ValueError, OSError):
            break
        more_frames = more.get("frames")
        if not isinstance(more_frames, list) or not more_frames:
            break
        batch_frames = [f for f in more_frames if isinstance(f, dict)]
        if not batch_frames:
            break
        frames.extend(batch_frames)
        offset += len(more_frames)

    # Scan frames for turn count and candidate cards in hand / cast
    max_turn = 0
    offered_cards: set[str] = set()
    cast_cards: dict[str, int] = {}
    first_cast_round: dict[str, int] = {}

    for frame in frames:
        turn = frame.get("turn")
        if isinstance(turn, int) and turn > max_turn:
            max_turn = turn

        # If actor is candidate seat, extract hand cards
        seat = frame.get("seat")
        c_player = _player_for_seat(frame.get("players"), candidate_seat)
        if c_player is not None:
            hand = c_player.get("hand")
            if isinstance(hand, list):
                for c in hand:
                    if isinstance(c, str) and c and c != "(verdeckt)":
                        offered_cards.add(c)

        # Check if candidate seat made a cast decision
        if seat == candidate_seat:
            dc = frame.get("decision_class")
            chosen = frame.get("chosen")
            source = frame.get("source")
            if dc in {"play_land", "cast_spell"} and isinstance(chosen, list):
                for item in chosen:
                    if isinstance(item, str) and item:
                        card_name = item.split(" (")[0].strip()
                        cast_cards[card_name] = cast_cards.get(card_name, 0) + 1
                        if card_name not in first_cast_round and isinstance(turn, int):
                            first_cast_round[card_name] = turn
            elif isinstance(source, str) and source and dc in {"cast_spell", "play_land"}:
                cast_cards[source] = cast_cards.get(source, 0) + 1
                if source not in first_cast_round and isinstance(turn, int):
                    first_cast_round[source] = turn

    card_telemetry: dict[str, dict[str, object]] = {}
    for card in offered_cards | set(cast_cards.keys()):
        was_cast = card in cast_cards
        card_telemetry[card] = {
            "offered": card in offered_cards,
            "cast": was_cast,
            "cast_count": cast_cards.get(card, 0),
            "first_cast_round": first_cast_round.get(card),
        }

    resolved_plan = _resolve_seat_plan(hdr, candidate_seat, deck_plan)
    plan_telemetry = (
        _compute_plan_telemetry(resolved_plan, frames, candidate_seat, offered_cards, cast_cards)
        if resolved_plan is not None
        else {}
    )

    raw_start_hdr = hdr.get("starting_player_seat")
    starting_player_seat = (
        raw_start_hdr
        if type(raw_start_hdr) is int and (table_size is None or 0 <= raw_start_hdr < table_size)
        else None
    )
    raw_fp_hdr = hdr.get("pilot_fingerprint")
    pilot_fp = (
        str(raw_fp_hdr).strip() if isinstance(raw_fp_hdr, str) and raw_fp_hdr.strip() else None
    )
    raw_pin_hdr = hdr.get("engine_commit")
    engine_pin = raw_pin_hdr if isinstance(raw_pin_hdr, str) and raw_pin_hdr else None
    seat_placements = (
        _derive_seat_placements(frames, winner_seats, table_size) if status == "finished" else {}
    )

    return GameSummary(
        game_id=game_id,
        seed=seed,
        status=status,
        winner_seats=winner_seats,
        decision_count=decision_count,
        rounds=max_turn,
        candidate_won=candidate_won,
        failure_class=str(result["failure_class"]) if "failure_class" in result else None,
        failure_message=str(result["failure_message"]) if "failure_message" in result else None,
        log_path=str(games_folder(data_folder) / f"{game_id}.jsonl.gz"),
        bridge_jar_sha256=bridge_jar_sha256,
        bridge_qualification_state=bridge_qualification_state,
        covered_by_sealed_epoch=covered_by_sealed_epoch,
        table_size=table_size,
        starting_player_seat=starting_player_seat,
        pilot_fingerprint=pilot_fp,
        engine_pin=engine_pin,
        observed_cards=card_telemetry,
        plan_telemetry=plan_telemetry,
        seat_placements=seat_placements,
    )


def _aggregate_plan_summary(
    successful: Sequence[GameSummary],
) -> dict[str, object] | None:
    planned = [g for g in successful if g.plan_telemetry.get("has_plan")]
    if not planned:
        return None
    planned_n = len(planned)
    assembled_n = sum(1 for g in planned if g.plan_telemetry.get("combo_assembled"))
    deployed_n = sum(1 for g in planned if g.plan_telemetry.get("combo_deployed"))
    role_summary: dict[str, dict[str, object]] = {}
    for role in ("combo_card", "key_card", "engine", "answer"):
        offered_sum = 0
        cast_sum = 0
        for g in planned:
            roles_map = g.plan_telemetry.get("roles")
            if isinstance(roles_map, Mapping):
                entry = roles_map.get(role)
                if isinstance(entry, Mapping):
                    offered_sum += _as_int(entry.get("offered"), 0)
                    cast_sum += _as_int(entry.get("cast"), 0)
        role_summary[role] = {
            "offered_total": offered_sum,
            "cast_total": cast_sum,
            "cast_after_offer_rate": round(cast_sum / offered_sum, 4) if offered_sum > 0 else None,
        }
    return {
        "data_class": DataClass.SIMULATED_RESULT.value,
        "games_with_plan": planned_n,
        "games_completed": len(successful),
        "combo_assembled_games": assembled_n,
        "combo_deployed_games": deployed_n,
        "combo_assembly_rate": round(assembled_n / planned_n, 4),
        "combo_deployment_rate": round(deployed_n / planned_n, 4),
        "roles": role_summary,
    }


def censored_round_quartiles(reached_rounds: Sequence[int], games: int) -> dict[str, int | None]:
    """Quartiles of a first-event round over all ``games``; ``None`` where it was not reached.

    A game in which the event never happened stays in the denominator as "later than the
    game lasted": the nearest-rank quantile ``ceil(q * games)`` over the reached rounds in
    order is ``None`` once that rank lies among the games that never reached it. So the
    median is ``None`` when fewer than half of the games reached the event, instead of a
    mean over only the games that did (which reads early whatever the card does).
    """
    ordered = sorted(reached_rounds)
    quartiles: dict[str, int | None] = {}
    for label, share in (("q1", 0.25), ("median", 0.5), ("q3", 0.75)):
        rank = math.ceil(share * games)
        quartiles[label] = ordered[rank - 1] if games > 0 and 1 <= rank <= len(ordered) else None
    return quartiles


#: ``failure_class`` of a row the series itself wrote when the user stopped it: an aborted game,
#: its own class (G-SIM point 2), never a failed one.
CANCELLED_CLASS = "Cancelled"


def latest_row_per_game(games: Sequence[GameSummary]) -> list[GameSummary]:
    """The latest row of each game, first seen first (#1852).

    A resumed series plays a stopped seed again; the old ``Cancelled`` row of it must not stay next
    to the new result in any count. The game id names the seed of a series
    (``batch-<id>-s<seed>``) and is always set, while the ``seed`` of a failed row can be a
    default 0 (an unreadable log): keyed by seed, two such failures would count as one.
    """
    latest: dict[str, GameSummary] = {}
    for game in games:
        latest[game.game_id] = game
    return list(latest.values())


def _is_cancelled(game: GameSummary) -> bool:
    return game.status != "finished" and game.failure_class == CANCELLED_CLASS


def _is_draw(game: GameSummary) -> bool:
    """A game the engine finished without a winner. Whether the engine ever does that is UNKNOWN
    (no log or test shows it); the class exists so that it is never counted as a loss."""
    return game.status == "finished" and not game.winner_seats


#: Names of the failure classes a replay counts apart, in the order of their weight: a game that
#: ran into a time limit at any attempt stays a ``timeout``, a failure is never downgraded by a
#: later stop, and an aborted game (``cancelled``) is not a failure at all.
REPLAY_CLASSES = ("timeout", "failed", "cancelled")
#: failure class a resume records for a game whose log exists but cannot be read (it counts as
#: not finished and is played again); the replay history classifies it as ``failed``.
UNREADABLE_LOG_CLASS = "LogUnreadable"
_TIMEOUT_MARKERS = ("timeout", "timelimit")


def replay_class_of(failure_class: str | None, *, cancelled: bool) -> str:
    """The class of one dropped row: ``cancelled``, ``timeout`` or ``failed`` (unknown: failed)."""
    if cancelled:
        return "cancelled"
    text = (failure_class or "").lower()
    return "timeout" if any(marker in text for marker in _TIMEOUT_MARKERS) else "failed"


@dataclass
class ReplayedFailure:
    """A game whose failed or stopped row a resume dropped to play its seed again (#1857).

    The final figures count only the latest row of a game; this is the trace of the rows that were
    replaced, so a failure does not vanish from the record (G-SIM point 2). ``attempts`` is the
    number of dropped rows of the game over all resumes, ``kind`` the heaviest class of them (see
    ``REPLAY_CLASSES``), ``last_error_class`` the raw ``failure_class`` of the latest dropped row
    (None: the row named none, unknown).
    """

    game_id: str
    seed: int | None
    kind: str
    attempts: int
    last_error_class: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "game_id": self.game_id,
            "seed": self.seed,
            "class": self.kind,
            "attempts": self.attempts,
            "last_error_class": self.last_error_class,
        }

    def merged_with(self, kind: str, last_error_class: str | None) -> ReplayedFailure:
        """This entry plus one more dropped row of the same game."""
        weight = {name: index for index, name in enumerate(REPLAY_CLASSES)}
        heaviest = min((self.kind, kind), key=lambda name: weight.get(name, len(weight)))
        return ReplayedFailure(
            game_id=self.game_id,
            seed=self.seed,
            kind=heaviest,
            attempts=self.attempts + 1,
            last_error_class=last_error_class,
        )


def replayed_failures_from_record(raw: object) -> list[ReplayedFailure]:
    """The replay history a saved series record holds; a record without it (older) gives none,
    an entry that is not readable is left out, an unreadable class counts as ``failed``."""
    if not isinstance(raw, list):
        return []
    entries: list[ReplayedFailure] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        game_id = item.get("game_id")
        attempts = item.get("attempts")
        if not isinstance(game_id, str) or not game_id:
            continue
        if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1:
            continue
        seed = item.get("seed")
        kind = item.get("class")
        last = item.get("last_error_class")
        entries.append(
            ReplayedFailure(
                game_id=game_id,
                seed=seed if isinstance(seed, int) and not isinstance(seed, bool) else None,
                kind=kind if isinstance(kind, str) and kind in REPLAY_CLASSES else "failed",
                attempts=attempts,
                last_error_class=last if isinstance(last, str) and last else None,
            )
        )
    return entries


def aggregate_batch_results(
    games: Sequence[GameSummary],
    deck_card_names: Sequence[str] | None = None,
    *,
    table_size: int | None = None,
    seat_labels: Sequence[str | None] = (),
    pilot_fingerprint: str | None = None,
    pod_name: str | None = None,
    engine_version: str | None = None,
    pilot_omissions: Mapping[str, object] | None = None,
    games_planned: int | None = None,
) -> dict[str, object]:
    """Aggregate multiple game outcomes into an objective simulation summary.

    Only the latest row of a game (a seed) counts (a resumed series replays a stopped seed). Classes, each
    apart from the others (G-SIM point 2): won or lost games (``games_decided``, the base of the
    win rate), draws (finished without a winner: ``games_drawn``, neither a win nor a loss and not
    in the win-rate base, as the seat curve's reference also excludes them), failed games and
    aborted ones (``games_cancelled``). ``games_planned`` is the planned N of the series; without
    it N is the number of rows.
    """
    games = latest_row_per_game(games)
    successful = [g for g in games if g.status == "finished"]
    decided = [g for g in successful if g.winner_seats]
    cancelled_count = sum(1 for g in games if _is_cancelled(g))
    failed = [g for g in games if g.status != "finished" and not _is_cancelled(g)]

    wins = sum((1.0 / len(g.winner_seats)) if 0 in g.winner_seats else 0.0 for g in decided)
    completed_count = len(successful)
    decided_count = len(decided)
    drawn_count = completed_count - decided_count
    win_rate = round(wins / decided_count, 4) if decided_count > 0 else None
    ci_lower: float | None
    ci_upper: float | None
    if decided_count > 0:
        ci_lower, ci_upper = wilson_score_interval(wins, decided_count)
    else:
        ci_lower, ci_upper = None, None
    failure_counts = Counter(
        (
            g.failure_class.strip()
            if isinstance(g.failure_class, str) and g.failure_class.strip()
            else "Unbekannt"
        )
        for g in failed
    )
    failure_summary = [
        {"reason": reason, "count": count}
        for reason, count in sorted(failure_counts.items(), key=lambda item: (-item[1], item[0]))
    ]

    mean_rounds = (
        round(sum(g.rounds for g in successful) / completed_count, 2)
        if completed_count > 0
        else None
    )

    # Resolve table_size from explicit argument or homogeneous game headers
    resolved_table_size = table_size
    header_sizes = sorted(
        {g.table_size for g in successful if isinstance(g.table_size, int) and g.table_size >= 2}
    )
    if resolved_table_size is None and len(header_sizes) == 1:
        resolved_table_size = header_sizes[0]

    any_outside_seat_range = outside_qualified_seat_range(resolved_table_size) or any(
        outside_qualified_seat_range(sz) for sz in header_sizes
    )
    seat_qual = seat_qualification_fields(resolved_table_size)
    if any_outside_seat_range:
        seat_qual = {
            **seat_qual,
            "seat_range_qualified": False,
            "outside_qualified_seat_range": True,
            "qualification_reason": QUALIFICATION_REASON_OUTSIDE_SEAT_RANGE,
        }

    bridge_shas = sorted({g.bridge_jar_sha256 for g in successful if g.bridge_jar_sha256})
    qual_states = sorted(
        {g.bridge_qualification_state for g in successful if g.bridge_qualification_state}
    )
    covered_by_sealed_epoch = (
        bool(successful)
        and not any_outside_seat_range
        and all(
            g.covered_by_sealed_epoch
            and g.bridge_qualification_state == BRIDGE_ALIGNED
            and g.bridge_jar_sha256 is not None
            and not outside_qualified_seat_range(g.table_size)
            for g in successful
        )
    )

    # Resolve pilot_fingerprint from game headers or explicit argument
    header_fps = sorted(
        {
            g.pilot_fingerprint
            for g in successful
            if isinstance(g.pilot_fingerprint, str) and g.pilot_fingerprint
        }
    )
    if len(header_fps) == 1:
        resolved_fp: str | None = header_fps[0]
    elif len(header_fps) > 1:
        resolved_fp = ", ".join(header_fps)
    else:
        resolved_fp = pilot_fingerprint

    seat_curve = compute_seat_curve(
        [
            {
                "winner_seats": g.winner_seats,
                "seed": g.seed,
                "starting_player_seat": g.starting_player_seat,
            }
            for g in decided
        ],
        table_size=resolved_table_size,
    )
    validity_block = build_validity_block(
        seat_curve=seat_curve,
        pilot_fingerprint=resolved_fp,
        pods=pod_name,
        engine_version=engine_version,
        pilot_omissions=pilot_omissions,
    )

    # Per-card aggregation
    card_names = set(deck_card_names or ())
    for g in successful:
        card_names.update(g.observed_cards.keys())

    cards_summary: list[dict[str, object]] = []
    for c_name in sorted(card_names):
        offered_games = sum(
            1 for g in successful if g.observed_cards.get(c_name, {}).get("offered")
        )
        # counted per game, never as a difference of totals: a card cast without ever being seen
        # in hand (from library or graveyard) is neither offered nor "cast after offer"
        offered_and_cast = sum(
            1
            for g in successful
            if (seen := g.observed_cards.get(c_name, {})).get("offered") and seen.get("cast")
        )
        total_casts = sum(
            _as_int(g.observed_cards.get(c_name, {}).get("cast_count"), 0) for g in successful
        )
        first_rounds = [
            _as_int(r)
            for g in successful
            if (r := g.observed_cards.get(c_name, {}).get("first_cast_round")) is not None
        ]
        mean_first_round = round(sum(first_rounds) / len(first_rounds), 2) if first_rounds else None
        rotted_games = offered_games - offered_and_cast
        reached_games = len(first_rounds)
        not_reached_games = completed_count - reached_games
        quartiles = censored_round_quartiles(first_rounds, completed_count)

        cards_summary.append(
            {
                "card_name": c_name,
                "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
                "games_completed": completed_count,
                "games_offered": offered_games,
                "games_cast_after_offer": offered_and_cast,
                "games_rotted": rotted_games,
                "offered_castable": offered_games,
                "cast_count": total_casts,
                # mean over the games in which the card was cast only (n below)
                "mean_first_cast_round": mean_first_round,
                "first_cast_round_basis": (
                    "mean over games_reached of games_completed only; quartiles nearest-rank "
                    "over all games_completed, a game that never cast it ranks as later than "
                    "the game lasted (None = not reached)"
                ),
                "first_cast_round_games_reached": reached_games,
                "first_cast_round_games_not_reached": not_reached_games,
                "first_cast_round_quartiles": quartiles,
            }
        )

    planned_count = games_planned if games_planned is not None else len(games)
    # The rounds statistic censors over the games that started (a finished row, a failed row or an
    # aborted one); a game that never started is missing data, not a censored game (#1852).
    started_count = len(games)
    not_started_count = max(0, planned_count - started_count)
    not_reached_count = started_count - completed_count
    not_started_text = (
        f"; {not_started_count} von {planned_count} geplanten nie gestartet (fehlend, nicht zensiert)"
        if not_started_count > 0
        else ""
    )
    rounds_quartiles = censored_round_quartiles(
        [g.rounds for g in successful],
        started_count,
    )
    consistency_rows: list[dict[str, object]] = [
        {
            "metric_id": "hypergeometric_curve",
            "label": "Hypergeometrie / Manakurve",
            "origin_class": CONSISTENCY_ORIGIN_EXACT,
            "n": None,
            "N": None,
            "n_of_N": "unbekannt",
            "value": None,
            "display": "separat aus Deckliste exakt berechnet",
            "is_time_to_event": False,
        },
        {
            "metric_id": "games_completed",
            "label": "Abgeschlossene Partien (vs. Abbrüche/Fehler)",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_INDEPENDENT,
            "n": completed_count,
            "N": planned_count,
            "n_of_N": f"{completed_count}/{planned_count}" if planned_count > 0 else "unbekannt",
            "value": round(completed_count / planned_count, 4) if planned_count > 0 else None,
            "display": (
                f"{completed_count}/{planned_count} abgeschlossen, {len(failed)} fehlgeschlagen, "
                f"{cancelled_count} abgebrochen, {drawn_count} unentschieden"
                if planned_count > 0
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
        {
            "metric_id": "win_rate",
            "label": "Siegrate (95 %-Wilson-CI)",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
            "n": round(wins, 4),
            "N": decided_count,
            "n_of_N": f"{_fmt_win_count(wins)}/{decided_count}"
            if decided_count > 0
            else "unbekannt",
            "value": win_rate,
            "ci95": [ci_lower, ci_upper] if decided_count > 0 else None,
            "display": (
                f"{round(win_rate * 100.0, 1)} % [{round(ci_lower * 100.0, 1)} %; {round(ci_upper * 100.0, 1)} %]"
                if win_rate is not None and ci_lower is not None and ci_upper is not None
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
        {
            "metric_id": "rounds_to_finish",
            "label": "Partiedauer bis Abschluss (zensiert)",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
            "n": completed_count,
            "N": started_count,
            "n_of_N": f"{completed_count}/{started_count}" if started_count > 0 else "unbekannt",
            "value": rounds_quartiles,
            "quartiles": rounds_quartiles,
            "reached": completed_count,
            "not_reached": not_reached_count,
            "started": started_count,
            "not_started": not_started_count,
            "not_reached_label": "nicht erreicht",
            "display": (
                "unbekannt"
                if started_count == 0
                else (
                    f"Median Runde {rounds_quartiles['median']} ({completed_count}/{started_count} erreicht, {not_reached_count} nicht erreicht{not_started_text})"
                    if rounds_quartiles.get("median") is not None
                    else f"nicht erreicht ({completed_count}/{started_count} erreicht, {not_reached_count} nicht erreicht{not_started_text})"
                )
            ),
            "is_time_to_event": True,
        },
    ]
    consistency_table = build_consistency_table(consistency_rows)

    draws = sum(1 for g in successful if not g.winner_seats)
    placements_modeled = aggregate_placements(
        successful, resolved_table_size, seat_labels=seat_labels
    )
    result_payload: dict[str, object] = {
        "data_class": DataClass.SIMULATED_RESULT.value,
        "games_planned": planned_count,
        "games_completed": completed_count,
        "games_decided": decided_count,
        "games_drawn": drawn_count,
        "games_failed": len(failed),
        "games_cancelled": cancelled_count,
        "draws": draws,
        "wins_fractional": round(wins, 2),
        "win_rate": win_rate,
        "win_rate_percent": round(win_rate * 100.0, 1) if win_rate is not None else None,
        "confidence_interval_95": {
            "lower": ci_lower,
            "upper": ci_upper,
            "lower_percent": round(ci_lower * 100.0, 1) if ci_lower is not None else None,
            "upper_percent": round(ci_upper * 100.0, 1) if ci_upper is not None else None,
        },
        "failure_summary": failure_summary,
        "mean_rounds": mean_rounds,
        "pilot_fingerprint": resolved_fp,
        "bridge_jar_sha256": bridge_shas[0] if len(bridge_shas) == 1 else None,
        "bridge_jar_sha256s": bridge_shas,
        "bridge_qualification_states": qual_states,
        "covered_by_sealed_epoch": covered_by_sealed_epoch,
        **seat_qual,
        "validity_block": validity_block,
        "consistency_table": consistency_table,
        "placements_modeled": placements_modeled,
        "cards": cards_summary,
    }
    plan_summary = _aggregate_plan_summary(successful)
    if plan_summary is not None:
        result_payload["plan_summary"] = plan_summary
    return result_payload


def interim_batch_summary(
    games: Sequence[GameSummary],
    *,
    games_planned: int,
    table_size: int | None,
    seat_labels: Sequence[str | None] = (),
    origin: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Key figures of the games a running or cancelled series has finished so far (#1828).

    Descriptive only: win counts and rates of this one series with ``n`` finished games out of
    ``games_planned`` and the 95 % Wilson interval of the shared aggregation. It has no pilot
    audit, no card table and no consistency table, and it is never stored. ``n == 0`` is
    unknown (``None``), never a 0 % rate or an interval. Games the series stopped itself
    (``Cancelled``) are counted apart from failed games, and draws (finished without a winner)
    apart from both: aborted runs and draws are their own classes, never a loss (G-SIM point 2).
    """
    # the latest row of a game counts: a resumed series plays a stopped seed again, and the old
    # ``Cancelled`` row of it must not stay next to the new result
    games = latest_row_per_game(games)
    figures = aggregate_batch_results(games, table_size=table_size, seat_labels=seat_labels)
    finished = [g for g in games if g.status == "finished"]
    decided = [g for g in finished if g.winner_seats]
    completed = len(finished)
    decided_count = len(decided)
    cancelled = sum(1 for g in games if _is_cancelled(g))
    failed = sum(1 for g in games if g.status != "finished") - cancelled
    by_seat: list[dict[str, object]] = []
    if type(table_size) is int and table_size >= 2:
        for seat in range(table_size):
            wins = sum(
                (1.0 / len(g.winner_seats)) if seat in g.winner_seats else 0.0 for g in decided
            )
            by_seat.append(
                {
                    "seat": seat + 1,
                    "label": seat_labels[seat] if seat < len(seat_labels) else None,
                    "wins": round(wins, 2),
                    "games": decided_count,
                    "n_of_N": f"{_fmt_win_count(wins)}/{decided_count}"
                    if decided_count > 0
                    else "unbekannt",
                    "win_rate": round(wins / decided_count, 4) if decided_count > 0 else None,
                }
            )
    return {
        "data_class": DataClass.SIMULATED_RESULT.value,
        "origin": dict(origin) if origin is not None else {},
        "games_planned": games_planned,
        "games_completed": completed,
        "games_decided": decided_count,
        "games_drawn": completed - decided_count,
        "games_failed": failed,
        "games_cancelled": cancelled,
        "draws": figures.get("draws", 0),
        "wins_fractional": figures["wins_fractional"],
        "win_rate": figures["win_rate"],
        "win_rate_percent": figures["win_rate_percent"],
        "confidence_interval_95": figures["confidence_interval_95"],
        "by_seat": by_seat,
        "placements_modeled": figures["placements_modeled"],
    }


def opponent_table(
    opponent_ids: Sequence[str] | None,
) -> tuple[str | None, str | None, int | None]:
    """The table a series played (#1688): ``opponent_ids`` as JSON in seat order, its hash
    and the table size (the candidate's seat included); ``(None, None, None)`` when the
    opponents are not known. The hash keeps the seat order: the seats do not rotate between
    games (the candidate sits in seat 0, the opponents follow in this order), so the same
    decks in another order are another table."""
    if opponent_ids is None:
        return None, None, None
    ids = [str(oid) for oid in opponent_ids]
    encoded = json.dumps(ids, ensure_ascii=False, separators=(",", ":"))
    return encoded, hashlib.sha256(encoded.encode("utf-8")).hexdigest(), 1 + len(ids)


def _stored_draw_classes(summary: Mapping[str, object]) -> tuple[int | None, int | None]:
    """``(games_drawn, games_decided)`` of a run's own classification (Schema 22a, #1856).

    Both come from the summary the series aggregated (``aggregate_batch_results``). A summary
    that lacks either one or carries a non-count stores NULL for both: unknown, never 0.
    """
    drawn = summary.get("games_drawn")
    decided = summary.get("games_decided")
    for value in (drawn, decided):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None, None
    return int(str(drawn)), int(str(decided))


def save_batch_to_store(
    store: StudioStore,
    batch: BatchSimulation,
    summary: dict[str, object],
) -> str:
    """Save an aggregated batch simulation into simulation_run and simulation_card."""
    run_id = f"batch-{batch.batch_id}"
    # the pin of the games as their logs name it, never today's (R2-06)
    engine_pin = batch.engine_pin_label(latest_row_per_game(batch._games)) or "unknown"

    shas_raw = summary.get("bridge_jar_sha256s")
    summary_shas = (
        [str(s) for s in shas_raw if isinstance(s, str) and s] if isinstance(shas_raw, list) else []
    )
    if len(summary_shas) > 1:
        bridge_jar_sha256: str | None = None
    elif len(summary_shas) == 1:
        bridge_jar_sha256 = summary_shas[0]
    else:
        raw_sha = summary.get("bridge_jar_sha256")
        bridge_jar_sha256 = (
            str(raw_sha)
            if isinstance(raw_sha, str) and raw_sha
            else getattr(batch, "bridge_jar_sha256", None)
        )

    states_raw = summary.get("bridge_qualification_states")
    summary_states = (
        {str(s) for s in states_raw if isinstance(s, str) and s}
        if isinstance(states_raw, list)
        else set()
    )
    batch_qual = getattr(batch, "bridge_qualification", {})
    batch_qual_status = (
        str(batch_qual.get("status"))
        if isinstance(batch_qual, Mapping) and batch_qual.get("status")
        else None
    )
    batch_table_size = batch._resolved_table_size()
    outside_seats = outside_qualified_seat_range(batch_table_size) or bool(
        summary.get("outside_qualified_seat_range")
    )
    covered = (
        bool(summary.get("covered_by_sealed_epoch"))
        and bool(bridge_jar_sha256)
        and not outside_seats
    )
    if BRIDGE_AHEAD in summary_states or batch_qual_status == BRIDGE_AHEAD:
        qual_state = BRIDGE_AHEAD
    elif (covered and (not summary_states or summary_states == {BRIDGE_ALIGNED})) or (
        outside_seats
        and bool(bridge_jar_sha256)
        and (
            summary_states == {BRIDGE_ALIGNED}
            or (not summary_states and batch_qual_status == BRIDGE_ALIGNED)
        )
    ):
        qual_state = BRIDGE_ALIGNED
    else:
        qual_state = BRIDGE_UNKNOWN

    # Create a reproducible content hash for source registration
    source_payload = json.dumps(
        {
            "run_id": run_id,
            "deck_id": batch.deck_id,
            "pod": batch.pod_name,
            "seeds": batch.seeds,
            "completed": summary.get("games_completed"),
            "execution": batch.execution(),
            "bridge_jar_sha256": bridge_jar_sha256,
            "bridge_qualification_state": qual_state,
        },
        sort_keys=True,
    )
    source_sha = hashlib.sha256(source_payload.encode("utf-8")).hexdigest()

    engine_flags = batch.engine.jvm_flags if batch.engine is not None else ()
    source_id = store.register_source(
        data_class=DataClass.SIMULATED_RESULT,
        title=(
            f"Studio Batch Simulation {batch.batch_id} ({batch.pod_name}); "
            f"workers={batch.workers} games_per_jvm={batch.games_per_jvm} "
            f"jvm_flags={' '.join(engine_flags)}"
        ),
        sha256=source_sha,
    )

    card_rows: list[tuple[object, ...]] = []
    cards_list = summary.get("cards")
    if isinstance(cards_list, list):
        for c in cards_list:
            if not isinstance(c, dict):
                continue
            card_name = str(c.get("card_name") or "")
            if not card_name:
                continue
            # Look up card_id in store if available
            row = store.connection.execute(
                "SELECT card_id FROM card WHERE oracle_name = ? LIMIT 1",
                (card_name,),
            ).fetchone()
            card_id = row[0] if row else None
            raw_q = c.get("first_cast_round_quartiles")
            quartiles_map = raw_q if isinstance(raw_q, Mapping) else {}
            raw_reached = c.get("first_cast_round_games_reached")
            raw_not_reached = c.get("first_cast_round_games_not_reached")
            raw_basis = c.get("first_cast_round_basis")
            card_rows.append(
                (
                    run_id,
                    card_id,
                    card_name,
                    int(c.get("games_completed") or 0),
                    int(c.get("games_offered") or 0),
                    int(c.get("games_cast_after_offer") or 0),
                    int(c.get("games_rotted") or 0),
                    int(c.get("offered_castable") or 0),
                    int(c.get("cast_count") or 0),
                    c.get("mean_first_cast_round"),
                    int(raw_reached) if isinstance(raw_reached, int) else None,
                    int(raw_not_reached) if isinstance(raw_not_reached, int) else None,
                    quartiles_map.get("q1") if isinstance(quartiles_map.get("q1"), int) else None,
                    quartiles_map.get("median")
                    if isinstance(quartiles_map.get("median"), int)
                    else None,
                    quartiles_map.get("q3") if isinstance(quartiles_map.get("q3"), int) else None,
                    str(raw_basis) if isinstance(raw_basis, str) and raw_basis else None,
                )
            )

    raw_fp = summary.get("pilot_fingerprint")
    pilot_fp = (
        str(raw_fp).strip()
        if isinstance(raw_fp, str) and raw_fp.strip()
        else getattr(batch, "pilot_fingerprint", None)
    )

    draw_classes = _stored_draw_classes(summary)
    with store.connection as db:
        db.execute("DELETE FROM simulation_card WHERE run_id = ?", (run_id,))
        db.execute(
            "INSERT OR REPLACE INTO simulation_run(run_id, deck_id, revision_id, deck_hash, "
            "opponent_ids, opponent_set_hash, table_size, pilot_fingerprint, "
            "pod, engine_pin, bridge_jar_sha256, bridge_qualification_state, "
            "pilot_policy, seeds, games_planned, games_completed, games_failed, "
            "wins_fractional, win_rate, mean_rounds, hand_dwell_status, source_id, "
            "games_drawn, games_decided) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                batch.deck_id,
                batch.revision_id or None,
                getattr(batch, "deck_hash", None),
                *opponent_table(batch.opponent_ids),
                pilot_fp,
                batch.pod_name,
                engine_pin,
                bridge_jar_sha256,
                qual_state,
                PILOT_POLICY,
                json.dumps(batch.seeds),
                _as_int(summary.get("games_planned"), len(batch.seeds)),
                _as_int(summary.get("games_completed"), 0),
                _as_int(summary.get("games_failed"), 0),
                _as_float(summary.get("wins_fractional"), 0.0),
                summary.get("win_rate"),
                summary.get("mean_rounds"),
                "NOT_MEASURED",
                source_id,
                *draw_classes,
            ),
        )
        db.executemany(
            "INSERT INTO simulation_card(run_id, card_id, card_name, games_completed, "
            "games_offered, games_cast_after_offer, games_rotted, offered_castable, "
            "cast_count, mean_first_cast_round, first_cast_round_games_reached, "
            "first_cast_round_games_not_reached, first_cast_round_q1, "
            "first_cast_round_median, first_cast_round_q3, first_cast_round_basis) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            card_rows,
        )
        # A series belongs to the commander of the deck revision it played; it is shown
        # only under that commander and never added to another commander's figures.
        db.execute(
            "DELETE FROM commander_binding WHERE kind = 'simulation_run' AND key = ?", (run_id,)
        )
        db.execute(
            "INSERT OR IGNORE INTO commander_binding(kind, key, commander_name, basis) "
            "SELECT 'simulation_run', ?, f.oracle_name, 'DECK_REVISION_COMMANDER' "
            "FROM deck_revision_card rc JOIN card_fact f ON f.card_id = rc.card_id "
            "WHERE rc.revision_id = ? AND rc.zone = 'commander'",
            (run_id, batch.revision_id),
        )

    return run_id


def _run_row_holds(store: StudioStore, batch_id: str, games_completed: int) -> bool:
    """True when the store already holds the series with this many finished games."""
    row = store.connection.execute(
        "SELECT games_completed FROM simulation_run WHERE run_id = ?", (f"batch-{batch_id}",)
    ).fetchone()
    return row is not None and int(row[0]) == games_completed


#: How a chunk of games is played: the seeds in, one summary per game out as each finishes.
ChunkRunner = Callable[[Sequence[int]], Iterator[GameSummary]]

CHUNK_SECONDS_PER_GAME = 300.0
RECORD_WRITE_ATTEMPTS = 5


def plan_chunks(seeds: Sequence[int], workers: int, games_per_jvm: int) -> list[list[int]]:
    """Split ``seeds`` into chunks, one engine process each, in seed order.

    No chunk is larger than ``games_per_jvm``. There are at least ``workers`` chunks (as far as
    there are games), so that every worker has work; the sizes differ by at most one.
    """
    total = len(seeds)
    if total == 0:
        return []
    count = max(-(-total // games_per_jvm), min(workers, total))
    base, extra = divmod(total, count)
    chunks: list[list[int]] = []
    start = 0
    for index in range(count):
        size = base + (1 if index < extra else 0)
        chunks.append(list(seeds[start : start + size]))
        start += size
    return chunks


class BatchSimulation:
    """Manages execution and status of a multi-game simulation series.

    The games of a series are split into chunks (``plan_chunks``). A chunk is played by one
    ``play-batch`` process, whose bridge JVM plays the chunk's games one after the other
    (``games_per_jvm``); ``workers`` chunks run at once. Every game has its own log, its own
    seed, its own row and its own status. Evidence and qualification lanes do not use this path.
    """

    def __init__(
        self,
        batch_id: str,
        data_folder: str | Path,
        deck_id: str,
        revision_id: str,
        pod_name: str,
        opponent_paths: list[Path],
        seeds: list[int],
        *,
        style: float | None = None,
        game_executor: Callable[..., dict[str, object]] | None = None,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        engine: SeriesEngine | None = None,
        chunk_runner: ChunkRunner | None = None,
        initial_games: Sequence[GameSummary] | None = None,
        bridge_jar_sha256: str | None = None,
        qualification: Mapping[str, object] | None = None,
        opponent_ids: Sequence[str] | None = None,
        record_pilot_audit: bool = False,
        replayed_failures: Sequence[ReplayedFailure] | None = None,
    ) -> None:
        self.batch_id = batch_id
        #: The opponents as asked for (None: the pod preset), so a resume plays the same table
        self.opponent_ids = list(opponent_ids) if opponent_ids is not None else None
        self.data_folder = Path(data_folder)
        self.deck_id = deck_id
        self.revision_id = revision_id
        self.pod_name = pod_name
        self.opponent_paths = opponent_paths
        self.seeds = list(seeds)
        self.style = style
        #: False only for a series loaded from a record that predates the stored style: it plays
        #: the default, and no record claims that this was its style
        self.style_known = True
        self.game_executor = game_executor
        self.chunk_runner = chunk_runner
        self.engine = engine
        self.record_pilot_audit = bool(record_pilot_audit)
        self.workers, requested = checked_series_settings(workers, games_per_jvm)
        # a launcher that cannot play several games per process (not java) says so here
        self.games_per_jvm = engine.games_per_jvm if engine is not None else requested
        self.bridge_jar_sha256: str | None = (
            bridge_jar_sha256
            if bridge_jar_sha256 is not None
            else (
                command_bridge_jar_sha256(self.data_folder, engine.command)
                if engine is not None
                else None
            )
        )
        resolved_size = self._resolved_table_size()
        self.bridge_qualification: dict[str, object] = apply_seat_range_qualification(
            dict(qualification) if qualification is not None else bridge_qualification(),
            resolved_size,
        )
        # The deck state the series plays (#1657): the seat's ``deck_hash`` of the game log
        # header, set from the own deck snapshot in ``run_worker``; None reads "Stand unbekannt".
        self.deck_hash: str | None = None
        # Real pilot code/data fingerprint (#1527); None when pilot data is unavailable.
        self.pilot_fingerprint: str | None = _derive_pilot_fingerprint(self.style)
        #: The engine pin the series started on (None: an old record that does not say)
        self.engine_pin: str | None = canonical_xmage_engine_pin()
        #: What a resume could not compare with the first part (R2-06)
        self.resume_unverified: list[str] = []

        # Track completed vs remaining seeds for resumable execution
        self._games: list[GameSummary] = list(initial_games or [])
        #: Games whose failed or stopped row a resume dropped, by game id (#1857): a trace in the
        #: record only, never an input of the figures (they count the latest row of a game).
        self._replayed: dict[str, ReplayedFailure] = {
            entry.game_id: entry for entry in (replayed_failures or [])
        }
        #: Rows of a loaded record that were not finished and that the load did not carry over
        #: (``from_saved_series``): a resume adds them to the replay history, see ``resume_batch``.
        self.record_dropped: list[tuple[str, str | None, bool]] = []
        #: The status the loaded record names (None: not loaded from a record)
        self.record_status: str | None = None
        completed_seeds = {g.seed for g in self._games if g.status == "finished"}
        remaining_seeds = [s for s in self.seeds if s not in completed_seeds]
        self.chunks = plan_chunks(remaining_seeds, self.workers, self.games_per_jvm)

        self.status = "pending" if remaining_seeds else "completed"
        self.current_index = len(self._games)
        self.current_game_id: str | None = None
        self.started_at: str | None = None
        #: Start of the current ``run_worker`` and the games already played then: a resumed series
        #: keeps its first ``started_at``, so a rate over this run counts from here (#1828).
        self.run_started_at: str | None = None
        self._played_at_run_start = 0
        self.ended_at: str | None = None
        self.error: str | None = None
        self.run_id: str | None = None
        #: The games folder that holds this series' id reservation (None: no process-wide claim)
        self.reserved_in: Path | None = None
        #: Set when ``run_worker`` is completely done (record written, claim released): a caller that
        #: ends its process on ``status == "completed"`` alone would kill the thread before that.
        self.worker_done = threading.Event()

        self._cancel_requested = False
        self._closing = False
        #: Set under the lock once ``run_worker`` has taken the result (no cancel is pending): the
        #: series then ends as ``completed``; a cancel that comes later is too late and ignored,
        #: so the status never stays ``running`` (#1852).
        self._finalizing = False
        #: Log ids of games the engine has played to their end (a progress signal that comes
        #: before the result: the log is closed after the engine process ends).
        self._played: set[str] = set()
        self._processes: set[subprocess.Popen[str]] = set()
        #: Seeds a chunk timeout left unstarted: not played (a resume plays them), never failed
        self._never_started: set[int] = set()
        #: One writer of the series record at a time, so an older snapshot never replaces a newer one
        self._record_lock = threading.Lock()
        #: The message of the last failed record write, while the record on disk is behind
        self._record_error: str | None = None
        self._summary: dict[str, object] | None = (
            self._aggregate_games(self._games) if not remaining_seeds else None
        )
        self._lock = threading.Lock()

    def _resolved_table_size(self) -> int | None:
        if self.opponent_paths:
            return 1 + len(self.opponent_paths)
        if self.opponent_ids is not None and self.opponent_ids:
            return 1 + len(self.opponent_ids)
        return None

    def _seat_labels(self, table_size: int | None) -> list[str | None]:
        labels: list[str | None] = [self.deck_id]
        if table_size is not None:
            ids = self.opponent_ids or []
            labels += [ids[i] if i < len(ids) else None for i in range(table_size - 1)]
        return labels

    def engine_pin_label(self, games: Sequence[GameSummary]) -> str | None:
        """The engine pins of the finished games as their logs name them, a game without one
        under the series' own pin; None when nothing is known (never today's pin, R2-06)."""
        pins = sorted(
            {g.engine_pin or self.engine_pin or "unknown" for g in games if g.status == "finished"}
        )
        if not pins:
            return self.engine_pin
        return None if pins == ["unknown"] else ", ".join(pins)

    def check_first_part(self, finished: Sequence[GameSummary], jar_sha: str | None) -> list[str]:
        """Refuse a resume whose bridge jar, engine pin or pilot differ from the first part,
        as a paired series does (R2-06). Returns the names of what cannot be compared."""
        fields = (
            (
                "bridge_jar_sha256",
                "Bridge JAR SHA",
                [([self.bridge_jar_sha256, *(g.bridge_jar_sha256 for g in finished)], jar_sha)],
            ),
            (
                "engine_pin",
                "Engine pin",
                [
                    (
                        [self.engine_pin, *(g.engine_pin for g in finished)],
                        canonical_xmage_engine_pin(),
                    )
                ],
            ),
            # the record names the pilot with its style, a game log the table's pilot
            (
                "pilot_fingerprint",
                "Pilot fingerprint",
                [
                    ([self.pilot_fingerprint], _derive_pilot_fingerprint(self.style)),
                    ([g.pilot_fingerprint for g in finished], _derive_pilot_fingerprint(None)),
                ],
            ),
        )
        unverified: list[str] = []
        for name, label, comparisons in fields:
            compared = False
            for values, current in comparisons:
                for value in values:
                    if not value or current is None:
                        continue
                    if value != current:
                        raise ValueError(
                            f"{label} differs from the first part of this series "
                            f"({value[:12]} != {current[:12]}): it cannot be resumed; "
                            "please start a new series."
                        )
                    compared = True
            if finished and not compared:
                unverified.append(name)
        return unverified

    def _aggregate_games(self, games: Sequence[GameSummary]) -> dict[str, object]:
        omissions: Mapping[str, object] | None = None
        if self.record_pilot_audit:
            from .pilot_audit import aggregate_series_omissions

            finished_ids = [g.game_id for g in games if g.status == "finished"]
            omissions = aggregate_series_omissions(self.data_folder, finished_ids)
        table_size = self._resolved_table_size()
        return aggregate_batch_results(
            games,
            games_planned=len(self.seeds),
            table_size=table_size,
            seat_labels=self._seat_labels(table_size),
            pilot_fingerprint=self.pilot_fingerprint,
            pod_name=self.pod_name,
            engine_version=self.engine_pin_label(games),
            pilot_omissions=omissions,
        )

    def game_id_of(self, seed: int) -> str:
        return f"batch-{self.batch_id}-s{seed}"

    def note_replayed(self, dropped: Sequence[tuple[str, str | None, bool]]) -> None:
        """Add the rows a resume drops to the replay history (takes the lock)."""
        with self._lock:
            self._note_replayed_locked(dropped)

    def _note_replayed_locked(self, dropped: Sequence[tuple[str, str | None, bool]]) -> None:
        """The same, caller holds the lock.

        Each item is ``(game_id, failure_class, cancelled)`` of one dropped row that was not
        finished. A game never started has no row and is never here (#1857). The seed comes from
        the plan, not from the row: a row of an unreadable log carries seed 0.
        """
        by_id = {self.game_id_of(seed): seed for seed in self.seeds}
        for game_id, failure_class, cancelled in dropped:
            kind = replay_class_of(failure_class, cancelled=cancelled)
            known = self._replayed.get(game_id)
            if known is None:
                self._replayed[game_id] = ReplayedFailure(
                    game_id=game_id,
                    seed=by_id.get(game_id),
                    kind=kind,
                    attempts=1,
                    last_error_class=failure_class,
                )
            else:
                self._replayed[game_id] = known.merged_with(kind, failure_class)

    def _replayed_in_order(self) -> list[dict[str, object]]:
        """The replay history for the record, in seed order (an unmapped game id last); caller
        holds the lock."""
        order = {self.game_id_of(seed): index for index, seed in enumerate(self.seeds)}
        entries = sorted(
            self._replayed.values(), key=lambda e: (order.get(e.game_id, len(order)), e.game_id)
        )
        return [entry.to_dict() for entry in entries]

    def execution(self) -> dict[str, object]:
        """The execution identity of the series: how its games were run, not what they were."""
        engine = self.engine
        return {
            "workers": self.workers,
            "games_per_jvm": self.games_per_jvm,
            "chunks": [list(chunk) for chunk in self.chunks],
            "jvm_flags": list(engine.jvm_flags) if engine is not None else [],
            "serial_gc": engine.serial_gc if engine is not None else False,
            "appcds": engine.appcds if engine is not None else False,
            "engine_command": list(engine.command) if engine is not None else [],
            "bridge_jar_sha256": self.bridge_jar_sha256,
            "bridge_qualification_state": self.bridge_qualification.get("status"),
            "record_pilot_audit": self.record_pilot_audit,
        }

    def cancel(self) -> None:
        """Gracefully request cancellation and terminate the active engine processes."""
        with self._lock:
            if self._finalizing:
                return  # the result is taken: the series completes, a late cancel changes nothing
            self._cancel_requested = True
            for process in self._processes:
                with contextlib.suppress(OSError):
                    process.terminate()

    def end_processes(self) -> None:
        """The Studio closes: end the engine processes, start no more, keep the rest resumable.

        They lead their own process groups, so Ctrl-C in the terminal does not reach them."""
        with self._lock:
            self._closing = True
            for process in self._processes:
                with contextlib.suppress(OSError):
                    process.terminate()

    @property
    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancel_requested

    def mark_played(self, game_id: str) -> None:
        """Count a game of this series as played by the engine; any other id is ignored."""
        if game_id not in {self.game_id_of(seed) for seed in self.seeds}:
            return
        with self._lock:
            self._played.add(game_id)

    def _games_played(self) -> int:
        """Games the engine played and that did not end as a failed row; caller holds the lock.

        A game announced as played can still end as a failed row (cancelled while its log was
        open, a failure after the drive): it is not counted as played, so played plus failed
        counts every game once.
        """
        finished = {g.game_id for g in self._games if g.status == "finished"}
        failed_only = {g.game_id for g in self._games if g.status != "finished"} - finished
        return len((self._played | finished) - failed_only)

    def _games_in_seed_order(self) -> list[GameSummary]:
        """The latest row of each game in seed order; ``_games`` keeps the history (#1852)."""
        order = {self.game_id_of(seed): index for index, seed in enumerate(self.seeds)}
        return sorted(
            latest_row_per_game(self._games), key=lambda game: order.get(game.game_id, len(order))
        )

    def _interim_summary(self, games: Sequence[GameSummary]) -> dict[str, object] | None:
        """The interim figures of a running or cancelled series; caller holds the lock."""
        if self.status not in ("pending", "running", "cancelled"):
            return None
        table_size = self._resolved_table_size()
        return interim_batch_summary(
            games,
            games_planned=len(self.seeds),
            table_size=table_size,
            seat_labels=self._seat_labels(table_size),
            origin={
                "batch_id": self.batch_id,
                "deck_id": self.deck_id,
                "revision_id": self.revision_id,
                "pod": self.pod_name,
                "deck_hash": self.deck_hash,
            },
        )

    def to_dict(self, *, live: bool = True) -> dict[str, object]:
        """The series as the monitor reads it; ``live=False`` is the saved record without the
        live-only keys (interim figures, observation time), so a record never holds an interim."""
        with self._lock:
            games = self._games_in_seed_order()
            table_size = self._resolved_table_size()
            seat_fields = seat_qualification_fields(table_size)
            outside_seats = bool(seat_fields["outside_qualified_seat_range"])
            if isinstance(self._summary, dict) and "covered_by_sealed_epoch" in self._summary:
                covered = bool(self._summary["covered_by_sealed_epoch"]) and not outside_seats
            else:
                covered = (
                    bool(self.bridge_qualification.get("covered_by_sealed_epoch", False))
                    and self.bridge_qualification.get("status") == BRIDGE_ALIGNED
                    and bool(self.bridge_jar_sha256)
                    and not outside_seats
                )
            validity_block = (
                self._summary.get("validity_block")
                if isinstance(self._summary, dict) and "validity_block" in self._summary
                else build_validity_block(
                    seat_curve=compute_seat_curve(
                        [
                            {
                                "winner_seats": g.winner_seats,
                                "seed": g.seed,
                                "starting_player_seat": g.starting_player_seat,
                            }
                            for g in games
                            if g.status == "finished" and g.winner_seats
                        ],
                        table_size=table_size,
                    ),
                    pilot_fingerprint=self.pilot_fingerprint,
                    pods=self.pod_name,
                    engine_version=self.engine_pin_label(games),
                )
            )
            consistency_table = (
                self._summary.get("consistency_table")
                if isinstance(self._summary, dict) and "consistency_table" in self._summary
                else None
            )
            payload: dict[str, object] = {
                "batch_id": self.batch_id,
                "seeds": list(self.seeds),
                "deck_id": self.deck_id,
                "revision_id": self.revision_id,
                "pod": self.pod_name,
                "opponent_ids": self.opponent_ids,
                "table_size": table_size,
                "pilot_fingerprint": self.pilot_fingerprint,
                "engine_pin": self.engine_pin,
                "status": self.status,
                "games_planned": len(self.seeds),
                "games_completed": sum(1 for g in games if g.status == "finished"),
                "games_failed": sum(
                    1 for g in games if g.status != "finished" and not _is_cancelled(g)
                ),
                "games_cancelled": sum(1 for g in games if _is_cancelled(g)),
                "games_drawn": sum(1 for g in games if _is_draw(g)),
                "games_played": self._games_played(),
                "current_index": self.current_index,
                "current_game_id": self.current_game_id,
                "started_at": self.started_at,
                "ended_at": self.ended_at,
                "error": self.error,
                "run_id": self.run_id,
                "deck_hash": self.deck_hash,
                "bridge_jar_sha256": self.bridge_jar_sha256,
                "bridge_qualification": dict(self.bridge_qualification),
                "covered_by_sealed_epoch": covered,
                **seat_fields,
                "record_pilot_audit": self.record_pilot_audit,
                "execution": self.execution(),
                "validity_block": validity_block,
                "consistency_table": consistency_table,
                "summary": self._summary,
                "games": [g.to_dict() for g in games],
                # #1857: the games a resume played again after a failed or stopped row; the
                # figures above count only the latest row of a game, this is the trace of the rest
                "replayed_failures": self._replayed_in_order(),
            }
            if self.style_known:
                payload["style"] = self.style
            if self.resume_unverified:
                payload["resume_unverified"] = list(self.resume_unverified)
            if live:
                # #1828: an interim of the games finished so far; ``summary`` stays the final one.
                # ``summary_partial``: what the figures show is not the whole series (running, or
                # stopped by the user). Never stored: not in the record, the store or a cache key.
                payload["summary_partial"] = self.status in ("pending", "running", "cancelled")
                payload["interim_summary"] = self._interim_summary(games)
                payload["observed_at"] = now_utc()
                payload["run_started_at"] = self.run_started_at
                payload["games_played_at_run_start"] = (
                    self._played_at_run_start if self.run_started_at is not None else None
                )
                payload["run_seeds_planned"] = sum(len(chunk) for chunk in self.chunks)
            return payload

    @classmethod
    def from_saved_series(
        cls,
        data_folder: str | Path,
        batch_id: str,
        *,
        opponent_paths: list[Path] | None = None,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        engine: SeriesEngine | None = None,
        chunk_runner: ChunkRunner | None = None,
        game_executor: Callable[..., dict[str, object]] | None = None,
        bridge_jar_sha256: str | None = None,
        qualification: Mapping[str, object] | None = None,
    ) -> BatchSimulation:
        """Construct a BatchSimulation from a saved series record for resumption.

        Raises KeyError when no record exists for ``batch_id`` and ValueError
        when the stored record is not valid JSON. Without explicit ``opponent_paths`` the
        opponents are the ``opponent_ids`` the record stores (since #1658). A record without
        them was written before the fix of the opponent lookup (whose games ran against a
        stand-in table) and is refused: one series never mixes two tables.
        """
        if not is_safe_batch_id(batch_id):
            raise KeyError(f"no series record found for batch_id {batch_id!r}")
        data_path = Path(data_folder)
        folder = games_folder(data_path)
        series_file = folder / f"{batch_id}.series.json"
        if not series_file.is_file():
            raise KeyError(f"no series record found for batch_id {batch_id!r}")
        try:
            raw = json.loads(series_file.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"corrupt series record for batch_id {batch_id!r}: {error}") from error

        planned_seeds: list[int]
        if "seeds" in raw and isinstance(raw["seeds"], list):
            planned_seeds = [int(s) for s in raw["seeds"]]
        else:
            exec_chunks = raw.get("execution", {}).get("chunks")
            if isinstance(exec_chunks, list):
                planned_seeds = [
                    int(s) for chunk in exec_chunks if isinstance(chunk, list) for s in chunk
                ]
            else:
                planned_seeds = [int(g["seed"]) for g in raw.get("games", []) if "seed" in g]

        # Scan for already completed games on disk
        completed_games: list[GameSummary] = []
        unreadable_logs: set[str] = set()
        for seed in planned_seeds:
            gid = f"batch-{batch_id}-s{seed}"
            if any(folder.glob(f"{gid}.jsonl*")):
                try:
                    summary = extract_game_log_telemetry(data_path, gid, candidate_seat=0)
                except Exception:
                    # a log that cannot be read counts as not finished (the resume plays the seed
                    # again), and the replay history says why instead of dropping it silently
                    unreadable_logs.add(gid)
                    continue
                if summary.status == "finished":
                    completed_games.append(summary)

        # The rows of the record that were not finished and whose game is not finished on disk
        # either: this load does not carry them over, a resume plays them again (#1857).
        finished_ids = {g.game_id for g in completed_games}
        record_dropped: list[tuple[str, str | None, bool]] = []
        raw_games = raw.get("games")
        # one row per game, the latest (as in memory); a record from before #1854 can hold two
        latest_rows: dict[str, dict[str, object]] = {}
        for row in raw_games if isinstance(raw_games, list) else []:
            row_key = row.get("game_id") if isinstance(row, dict) else None
            if isinstance(row, dict) and isinstance(row_key, str) and row_key:
                latest_rows[row_key] = row
        for row_id, row in latest_rows.items():
            if row_id in finished_ids:
                continue
            if row.get("status") == "finished" and row_id not in unreadable_logs:
                continue
            row_class = row.get("failure_class")
            failure_class = row_class if isinstance(row_class, str) and row_class else None
            if failure_class is None and row_id in unreadable_logs:
                failure_class = UNREADABLE_LOG_CLASS
            record_dropped.append((row_id, failure_class, failure_class == CANCELLED_CLASS))
        for gid in sorted(unreadable_logs - latest_rows.keys()):
            record_dropped.append((gid, UNREADABLE_LOG_CLASS, False))

        # Resolve opponents if needed: the stored ids, else the stored pod preset; an unknown
        # one is an error, never a stand-in deck (B2, #1658)
        raw_ids = raw.get("opponent_ids")
        stored_ids = [str(oid) for oid in raw_ids] if isinstance(raw_ids, list) else None
        opp_paths = list(opponent_paths or [])
        if not opp_paths:
            if stored_ids is None:
                raise ValueError(
                    f"Serie {batch_id} nennt ihre Gegner nicht (vor #1658 gestartet, ihre Partien "
                    "liefen gegen einen Ersatz-Tisch); nicht fortsetzbar, bitte neu starten"
                )
            opp_paths = resolve_opponent_paths(str(raw.get("pod") or "precon"), stored_ids)

        deck_id = str(raw.get("deck_id") or "chulane")
        revision_id = str(raw.get("revision_id") or "current")
        pod_name = str(raw.get("pod") or "precon")
        exec_info = raw.get("execution", {})
        saved_workers = exec_info.get("workers")
        saved_batch = exec_info.get("games_per_jvm")
        saved_audit = bool(
            exec_info.get("record_pilot_audit", raw.get("record_pilot_audit", False))
        )
        saved_sha = exec_info.get("bridge_jar_sha256") or raw.get("bridge_jar_sha256")
        resolved_sha = (
            bridge_jar_sha256
            if bridge_jar_sha256 is not None
            else (str(saved_sha) if isinstance(saved_sha, str) and saved_sha else None)
        )
        saved_style = raw.get("style")
        style = (
            float(saved_style)
            if isinstance(saved_style, int | float) and not isinstance(saved_style, bool)
            else None
        )
        saved_qual = raw.get("bridge_qualification")
        resolved_qual: Mapping[str, object] | None = (
            qualification
            if qualification is not None
            else (saved_qual if isinstance(saved_qual, dict) else None)
        )

        batch = cls(
            batch_id=batch_id,
            data_folder=data_path,
            deck_id=deck_id,
            revision_id=revision_id,
            pod_name=pod_name,
            opponent_paths=opp_paths,
            opponent_ids=stored_ids,
            seeds=planned_seeds,
            style=style,
            game_executor=game_executor,
            workers=workers if workers is not None else saved_workers,
            games_per_jvm=games_per_jvm if games_per_jvm is not None else saved_batch,
            engine=engine,
            chunk_runner=chunk_runner,
            initial_games=completed_games,
            bridge_jar_sha256=resolved_sha,
            qualification=resolved_qual,
            record_pilot_audit=saved_audit,
            replayed_failures=replayed_failures_from_record(raw.get("replayed_failures")),
        )
        batch.record_dropped = record_dropped
        batch.style_known = "style" in raw and (
            saved_style is None
            or (isinstance(saved_style, int | float) and not isinstance(saved_style, bool))
        )
        batch.record_status = str(raw.get("status") or "")
        saved_hash = raw.get("deck_hash")
        batch.deck_hash = saved_hash if isinstance(saved_hash, str) and saved_hash else None
        # what the first part ran on, never today's values (R2-06)
        saved_pin = raw.get("engine_pin")
        batch.engine_pin = saved_pin if isinstance(saved_pin, str) and saved_pin else None
        saved_pilot = raw.get("pilot_fingerprint")
        batch.pilot_fingerprint = (
            saved_pilot if isinstance(saved_pilot, str) and saved_pilot else None
        )
        saved_unverified = raw.get("resume_unverified")
        if isinstance(saved_unverified, list):
            batch.resume_unverified = [str(item) for item in saved_unverified]
        return batch

    def run_worker(
        self,
        store_factory: Callable[[], StudioStore] | None = None,
        own_deck_path: Path | None = None,
    ) -> None:
        """Main execution loop running in a background thread."""
        self.worker_done.clear()
        self.started_at = self.started_at or now_utc()
        with self._lock:
            self.run_started_at = now_utc()
            self._played_at_run_start = self._games_played()
            # a resumed series shows no stale final result next to its interim while it runs
            self._summary = None
            self._finalizing = False
            self._never_started = set()
            self.error = None
        self.status = "running"

        try:
            if own_deck_path is not None:
                from .play import snapshot_deck_hash

                self.deck_hash = snapshot_deck_hash(own_deck_path)
            # the record exists from the start on: a killed Studio still lists the series (R2-03)
            self._write_record()
            if self.chunks:
                if (
                    self.chunk_runner is None
                    and self.game_executor is None
                    and self.workers > 1
                    and len(self.chunks) > 1
                    and own_deck_path is not None
                    and not self.is_cancelled
                ):
                    self._warm_shared_card_repository(own_deck_path)
                with ThreadPoolExecutor(
                    max_workers=min(self.workers, len(self.chunks)),
                    thread_name_prefix=f"series-{self.batch_id}",
                ) as pool:
                    futures = [
                        pool.submit(self._run_chunk, chunk, own_deck_path) for chunk in self.chunks
                    ]
                    for future in futures:
                        future.result()

            # Finish batch
            # One decision under the lock: a stop requested by now ends the series as cancelled; a
            # later one is ignored by ``cancel``, so the series ends as completed (#1852).
            with self._lock:
                cancelled = self._cancel_requested
                never_started = bool(self._never_started)
                if cancelled:
                    self.status = "cancelled"
                else:
                    self._finalizing = True
                self.ended_at = now_utc()
                self._summary = self._aggregate_games(self._games_in_seed_order())

            # Persist into StudioStore if available
            if (
                not cancelled
                and not never_started
                and store_factory is not None
                and _as_int(self._summary.get("games_completed"), 0) > 0
            ):
                store = store_factory()
                try:
                    # the series rows and their source row: a known write of this process
                    with cache.write(store, _SERIES_WRITES):
                        self.run_id = save_batch_to_store(store, self, self._summary)
                finally:
                    store.close()

            # "completed" is published only once the record that says so is on disk (R2-25)
            final = "cancelled" if cancelled else "interrupted" if never_started else "completed"
            self._write_record(status=final)
            with self._lock:
                self.status = final
                self.error = None

        except Exception as exc:
            with self._lock:
                self.status = "failed"
                self.error = str(exc)
                self.ended_at = now_utc()
            try:
                self._write_record()
            except OSError as write_error:
                with self._lock:
                    self.error = f"{exc}; the series record could not be written: {write_error}"
        finally:
            # the run row and the record are written by now: the saved series holds the id itself
            self.release_reservation()
            self.worker_done.set()

    def release_reservation(self) -> None:
        """Give the id claim of ``start_batch`` back (#1707); safe to call twice."""
        folder = self.reserved_in
        if folder is not None:
            try:
                _release_claim(folder, self.batch_id)
            finally:
                self.reserved_in = None

    def _write_record(self, status: str | None = None) -> None:
        """Write the series record next to the game logs, atomically: results and the execution
        that made them. ``status`` is a final status that is not published yet. Raises ``OSError``.
        """
        path = games_folder(self.data_folder) / f"{self.batch_id}.series.json"
        with self._record_lock:
            record = self.to_dict(live=False)
            if status is not None:
                record["status"] = status
            if record["status"] in ("pending", "running"):
                record["owner_pid"] = os.getpid()
                record["pid_start_time"] = series_reservation.process_start_time(os.getpid())
            for attempt in range(1, RECORD_WRITE_ATTEMPTS + 1):
                try:
                    _atomic_write_json(path, record)
                    return
                except PermissionError:
                    # Windows refuses the replace while a reader holds the old record open
                    if attempt == RECORD_WRITE_ATTEMPTS:
                        raise
                    time.sleep(0.1)

    def _warm_shared_card_repository(self, own_deck_path: Path) -> None:
        """Materialize XMage's shared card repository once before parallel chunks launch (Refs #2100).

        When the shared ``cards.h2.mv.db`` is already verified (H2 header and matching
        ``cards.ready`` marker) this returns quickly; on a cold or unverified runtime directory
        it avoids N parallel JVMs simultaneously building N copies of the H2 card database and
        hitting the 120 s request timeout on every chunk's first game. Any
        engine startup error is logged to stderr so the chunk runners still record the explicit
        per-game public failure class rather than aborting before recording.
        """
        from commander_lab.engine.rules.full_game import (
            FullGameConformanceError,
            FullGameProtocolError,
            ensure_shared_card_repository,
        )
        from commander_lab.engine.rules.project import load_rules_deck_snapshot

        from .launch import engine_command
        from .play import _with_hash

        cmd = self.engine.command if self.engine is not None else engine_command(self.data_folder)
        if not cmd:
            return
        try:
            deck = _with_hash(load_rules_deck_snapshot(own_deck_path))
            ensure_shared_card_repository(cmd, deck=deck)
        except (
            FullGameProtocolError,
            FullGameConformanceError,
            OSError,
            ValueError,
            KeyError,
            TypeError,
        ) as exc:
            print(
                f"[studio] shared card repository warm-up skipped: {type(exc).__name__}",
                file=sys.stderr,
            )

    def _run_chunk(self, seeds: Sequence[int], own_deck_path: Path | None) -> None:
        """Play one chunk and record a row per game; a failure here is a failed row, never a crash."""
        if self.is_cancelled:
            return
        if self._left_for_resume(seeds):
            return
        runner = self.chunk_runner or self._chunk_runner(own_deck_path)
        reported: set[int] = set()
        by_game = {self.game_id_of(seed): seed for seed in seeds}
        with self._lock:
            self.current_game_id = self.game_id_of(seeds[0])
        try:
            for summary in runner(seeds):
                reported.add(by_game.get(summary.game_id, summary.seed))
                self._add_game(summary)
        except Exception as exc:
            for seed in seeds:
                if seed not in reported:
                    reported.add(seed)
                    self._add_game(self._failed(seed, type(exc).__name__, str(exc)))
        with self._lock:
            never_started = set(self._never_started)
        for seed in seeds:
            if seed in reported or seed in never_started:
                continue
            if self.is_cancelled and not self._log_exists(self.game_id_of(seed)):
                continue  # never started
            reason = "cancelled" if self.is_cancelled else "the chunk ended without this game"
            self._add_game(
                self._failed(seed, "Cancelled" if self.is_cancelled else "NotPlayed", reason)
            )

    def _left_for_resume(self, seeds: Sequence[int]) -> bool:
        """While the Studio closes, note ``seeds`` as not played: a resume plays them."""
        with self._lock:
            if self._closing:
                self._never_started.update(seeds)
            return self._closing

    def _add_game(self, summary: GameSummary) -> None:
        with self._lock:
            self._games.append(summary)
            self.current_index = len(self._games)
            self.current_game_id = summary.game_id
        try:
            self._write_record()
        except OSError as exc:
            # the games go on (their logs are the results); the final write decides the status
            with self._lock:
                self._record_error = f"The series record could not be written: {exc}"
                self.error = self._record_error
        else:
            with self._lock:
                if self.error is not None and self.error == self._record_error:
                    self.error = None
                    self._record_error = None

    def _failed(self, seed: int, failure_class: str, message: str) -> GameSummary:
        return GameSummary(
            game_id=self.game_id_of(seed),
            seed=seed,
            status="failed",
            failure_class=failure_class,
            failure_message=message,
        )

    def _log_exists(self, game_id: str) -> bool:
        return any(games_folder(self.data_folder).glob(f"{game_id}.jsonl*"))

    def _chunk_runner(self, own_deck_path: Path | None) -> ChunkRunner:
        if self.game_executor is not None:
            return lambda seeds: self._executor_chunk(seeds, own_deck_path)
        return lambda seeds: self._process_chunk(seeds, own_deck_path)

    def _executor_chunk(
        self, seeds: Sequence[int], own_deck_path: Path | None
    ) -> Iterator[GameSummary]:
        """Test or custom executor: the games of the chunk one after the other."""
        executor = self.game_executor
        if executor is None:
            return
        for seed in seeds:
            if self.is_cancelled:
                return
            game_id = self.game_id_of(seed)
            exec_res = executor(
                data_folder=self.data_folder,
                deck_paths=[own_deck_path, *self.opponent_paths]
                if own_deck_path
                else list(self.opponent_paths),
                seed=seed,
                game_id=game_id,
                style=self.style,
            )
            status = str(exec_res.get("status") or "finished")
            raw_winners = exec_res.get("winner_seats")
            winners: list[int] = (
                [_as_int(w) for w in raw_winners if isinstance(w, (int, float, str))]
                if isinstance(raw_winners, list)
                else []
            )
            raw_sha = exec_res.get("bridge_jar_sha256")
            game_sha = (
                str(raw_sha) if isinstance(raw_sha, str) and raw_sha else self.bridge_jar_sha256
            )
            raw_qual = exec_res.get("bridge_qualification_state")
            game_qual = (
                str(raw_qual)
                if isinstance(raw_qual, str) and raw_qual
                else str(self.bridge_qualification.get("status") or BRIDGE_UNKNOWN)
            )
            if game_sha is None and game_qual == BRIDGE_ALIGNED:
                game_qual = BRIDGE_UNKNOWN
            table_size = self._resolved_table_size()
            if "covered_by_sealed_epoch" in exec_res:
                game_covered = (
                    bool(exec_res.get("covered_by_sealed_epoch"))
                    and game_qual == BRIDGE_ALIGNED
                    and game_sha is not None
                    and not outside_qualified_seat_range(table_size)
                )
            else:
                game_covered = (
                    bool(self.bridge_qualification.get("covered_by_sealed_epoch", False))
                    and game_qual == BRIDGE_ALIGNED
                    and game_sha is not None
                    and not outside_qualified_seat_range(table_size)
                )
            yield GameSummary(
                game_id=game_id,
                seed=seed,
                status=status,
                winner_seats=winners,
                decision_count=_as_int(exec_res.get("decision_count"), 0),
                rounds=_as_int(exec_res.get("rounds"), 10),
                candidate_won=0 in winners,
                bridge_jar_sha256=game_sha,
                bridge_qualification_state=game_qual,
                covered_by_sealed_epoch=game_covered,
                table_size=table_size,
            )

    def _process_chunk(
        self, seeds: Sequence[int], own_deck_path: Path | None
    ) -> Iterator[GameSummary]:
        """Launch ``commander_lab.studio play-batch`` for the chunk in a child process.

        The child plays the games in one bridge JVM and prints one line per finished game; the
        summary of a game is read back from its log, as for a game played alone.
        """
        if own_deck_path is None:
            for seed in seeds:
                yield self._failed(seed, "NoDeck", "No own deck path provided")
            return

        cmd = [
            sys.executable,
            "-m",
            "commander_lab.studio",
            "--data",
            str(self.data_folder),
            "play-batch",
            "--deck",
            str(own_deck_path),
        ]
        for opp in self.opponent_paths:
            cmd.extend(["--deck", str(opp)])
        for seed in seeds:
            cmd.extend(["--game", f"{seed}:{self.game_id_of(seed)}"])
        if self.style is not None:
            cmd.extend(["--style", str(self.style)])
        if self.workers > 1:
            # parallel bridge JVMs would collide on the shared card database (#739)
            cmd.append("--private-card-repository")
        if self.record_pilot_audit:
            cmd.append("--record-pilot-audit")
        env = dict(os.environ)
        if self.engine is not None:
            env[ENGINE_COMMAND_ENV] = command_text(self.engine.command)

        out_file = games_folder(self.data_folder) / f"{self.batch_id}-chunk-s{seeds[0]}.out"
        expected = {self.game_id_of(seed): seed for seed in seeds}
        done: set[str] = set()
        timed_out = threading.Event()
        with out_file.open("w", encoding="utf-8") as err:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=err,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                # its own process group, so a kill also reaches the bridge JVM it started
                start_new_session=os.name != "nt",
            )
            with self._lock:
                self._processes.add(proc)
                if self._cancel_requested or self._closing:
                    with contextlib.suppress(OSError):
                        proc.terminate()

            def _expire() -> None:
                timed_out.set()
                kill_process_tree(proc, windows=os.name == "nt")

            watchdog = threading.Timer(CHUNK_SECONDS_PER_GAME * len(seeds), _expire)
            watchdog.daemon = True
            watchdog.start()
            try:
                if proc.stdout is not None:
                    for line in proc.stdout:
                        played_id = _played_game(line)
                        if played_id is not None:
                            if played_id in expected:
                                self.mark_played(played_id)
                            continue
                        game_id = _reported_game(line)
                        if game_id in expected and game_id not in done:
                            done.add(game_id)
                            yield extract_game_log_telemetry(
                                self.data_folder, game_id, candidate_seat=0
                            )
                code = proc.wait()
            finally:
                watchdog.cancel()
                if proc.poll() is None:
                    kill_process_tree(proc, windows=os.name == "nt")
                with self._lock:
                    self._processes.discard(proc)
        for game_id, seed in expected.items():
            if game_id in done:
                continue
            if self._closing:
                summary = extract_game_log_telemetry(self.data_folder, game_id, candidate_seat=0)
                if summary.status == "finished":
                    yield summary
                    continue
                self._left_for_resume([seed])
                if self._log_exists(game_id):  # started: it gets a row, and a resume its trace
                    yield self._failed(
                        seed, "StudioClosed", "The Studio was closed during this game"
                    )
                continue
            if timed_out.is_set():
                if not self._log_exists(game_id):
                    with self._lock:
                        self._never_started.add(seed)  # not played, resumable
                    continue
                limit = int(CHUNK_SECONDS_PER_GAME * len(seeds))
                yield self._failed(seed, "TimeoutExpired", f"Chunk timed out after {limit}s")
            elif self.is_cancelled:
                if self._log_exists(game_id):
                    yield self._failed(seed, "Cancelled", "The series was cancelled")
            elif self._log_exists(game_id):
                # the engine process ended before this game's log was closed
                summary = extract_game_log_telemetry(self.data_folder, game_id, candidate_seat=0)
                if summary.status == "finished":
                    yield summary
                else:
                    yield self._failed(
                        seed,
                        "ChunkProcessExited",
                        f"The engine process ended with exit code {code} during this game",
                    )
            else:
                yield self._failed(
                    seed, "ChunkProcessExited", f"The chunk process ended with exit code {code}"
                )


def _reported_game(line: str) -> str | None:
    """The game id of a ``play-batch`` result line; other output lines are ignored.

    A progress line (``_played_game``) names its game under another key and is not a result.
    """
    try:
        raw = json.loads(line)
    except ValueError:
        return None
    if isinstance(raw, dict) and isinstance(raw.get("game_id"), str):
        return str(raw["game_id"])
    return None


def _played_game(line: str) -> str | None:
    """The game id of a ``play-batch`` progress line (the engine played the game to its end)."""
    try:
        raw = json.loads(line)
    except ValueError:
        return None
    if (
        isinstance(raw, dict)
        and raw.get("event") == "played"
        and isinstance(raw.get("played_game_id"), str)
    ):
        return str(raw["played_game_id"])
    return None


BATCH_ID_ATTEMPTS = 1000
#: A claim that names no process is taken over once it is this old; it is written right after
#: it is created, so only a killed writer leaves it empty.
UNREADABLE_CLAIM_GRACE_SECONDS = 60.0

#: The id claims (folder, id) this process holds. A claim file with this process's PID that is
#: not listed here is the leftover of an earlier process that had the same PID.
_OWN_CLAIMS: set[tuple[str, str]] = set()


def _release_claim(folder: Path, batch_id: str) -> None:
    _OWN_CLAIMS.discard((str(folder), batch_id))
    series_reservation.release(folder, batch_id)


def _claim_abandoned(folder: Path, batch_id: str) -> bool:
    """True when the claim's process is gone; a fresh unreadable claim counts as held."""
    path = series_reservation.reservation_path(folder, batch_id)
    try:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raw = None
        # after the read, so that a claim recreated in between counts as fresh
        age = time.time() - path.stat().st_mtime
    except OSError:
        return False
    pid = raw.get("pid") if isinstance(raw, dict) else None
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return age > UNREADABLE_CLAIM_GRACE_SECONDS
    if pid == os.getpid():
        return (str(folder), batch_id) not in _OWN_CLAIMS
    return not series_reservation.is_lock_data_alive(raw)


def _claim_for_resume(folder: Path, batch_id: str) -> bool:
    """Claim the id of a saved series, taking over the claim of a killed process (R2-07)."""
    if not series_reservation.try_reserve(folder, batch_id):
        # one taker at a time: check and replace of a dead claim must not interleave
        try:
            with series_reservation.takeover_lock(folder):
                if not _claim_abandoned(folder, batch_id):
                    return False
                series_reservation.release(folder, batch_id)
                if not series_reservation.try_reserve(folder, batch_id):
                    return False
        except OSError:
            return False  # no lock (read-only folder, Windows lock timeout): treat as held
    _OWN_CLAIMS.add((str(folder), batch_id))
    return True


# A batch id becomes part of file names and glob patterns (``<id>.series.json``,
# ``batch-<id>-s*.jsonl*``). Generated ids always match; anything else (path separators, glob
# metacharacters, ``..``) is refused before it reaches the file system.
SAFE_BATCH_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def is_safe_batch_id(batch_id: str) -> bool:
    """True for an id the Studio itself could have generated."""
    return SAFE_BATCH_ID.fullmatch(batch_id) is not None


def batch_id_in_use(store: StudioStore, data_folder: Path, batch_id: str) -> bool:
    """True when a saved or failed series already owns ``batch_id`` (#1707, #1737)."""
    gdir = games_folder(data_folder)
    if (gdir / f"{batch_id}.series.json").exists():
        return True
    if gdir.is_dir() and (
        any(gdir.glob(f"batch-{batch_id}-s*.jsonl*")) or any(gdir.glob(f"{batch_id}-chunk-s*.out"))
    ):
        return True
    row = store.connection.execute(
        "SELECT 1 FROM simulation_run WHERE run_id = ?", (f"batch-{batch_id}",)
    ).fetchone()
    return row is not None


class BatchIdsExhausted(RuntimeError):
    """Every id of a start second is taken; nothing was started and nothing was changed."""

    def __init__(self, base: str) -> None:
        self.base = base
        super().__init__(
            f"batch id {base!r} and its {BATCH_ID_ATTEMPTS - 1} suffixed variants are all taken; "
            "no series was started and no existing one was changed"
        )


def free_batch_id(base: str, in_use: Callable[[str], bool]) -> str:
    """``base`` when free, else ``base-2``, ``base-3``, ...; a clear error, never an overwrite.

    A series that is already saved keeps its id (resume reads it back); a new series never takes
    an id that a run row, a series record or a running batch already holds (#1707). ``in_use``
    is asked in id order and the id it answers ``False`` for is the one returned, so a predicate
    may claim the id it approves (the cross-process reservation does) as its last step.
    """
    for attempt in range(1, BATCH_ID_ATTEMPTS + 1):
        candidate = base if attempt == 1 else f"{base}-{attempt}"
        if not in_use(candidate):
            return candidate
    raise BatchIdsExhausted(base)


class SimulationBatchManager:
    """Session-level registry and controller for batch simulation jobs."""

    def __init__(self) -> None:
        self._batches: dict[str, BatchSimulation] = {}
        #: Ids a resume is preparing right now (under ``_lock``)
        self._resuming: set[str] = set()
        self._lock = threading.Lock()

    def start_batch(
        self,
        store: StudioStore,
        data_folder: str | Path,
        *,
        revision_id: str,
        pod: str = "precon",
        opponent_ids: list[str] | None = None,
        table_size: int | None = None,
        games_count: int = 10,
        base_seed: int = 1000,
        style: float | None = None,
        game_executor: Callable[..., dict[str, object]] | None = None,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        chunk_runner: ChunkRunner | None = None,
        allow_unreleased_seats: bool = False,
        record_pilot_audit: bool = False,
    ) -> BatchSimulation:
        """Prepare and start a new batch simulation in a background thread.

        ``workers`` (1..16, default ``min(4, cpu count - 1)``) chunks of games run at once; one
        engine process plays up to ``games_per_jvm`` (1..24, default 16) games of its chunk.
        ``table_size`` (seats, 2 to 8) sizes a pod preset's table or checks explicit ``opponent_ids``.
        """
        data_path = Path(data_folder).resolve()
        used_workers, used_games_per_jvm = checked_series_settings(workers, games_per_jvm)

        if table_size is not None:
            launch.validate_released_seat_count(
                table_size - 1, allow_unreleased_seats=allow_unreleased_seats
            )
            if opponent_ids is None:
                opponent_ids = list(pod_opponent_ids(pod, table_size - 1))
            elif len(opponent_ids) + 1 != table_size:
                raise ValueError(
                    f"ein Tisch mit {table_size} Sitzen braucht {table_size - 1} Gegner, "
                    f"angegeben sind {len(opponent_ids)}"
                )

        # Unknown pod or deck id is an error before anything starts (B2, #1658): no other deck
        # takes the seat, so the series plays exactly the table that was asked for.
        opp_paths = resolve_opponent_paths(
            pod, opponent_ids, allow_unreleased_seats=allow_unreleased_seats
        )

        # Engine preflight check
        engine: SeriesEngine | None = None
        if game_executor is None and chunk_runner is None:
            engine = series_engine(data_path, used_games_per_jvm)
            if engine is None:
                state = engine_state(data_path)
                raise RuntimeError(str(state.get("reason") or "Engine is not ready"))

        # Snapshot the candidate deck
        snapshot = lab_snapshot(store, revision_id)
        _preflight_snapshot_cards("Deck", snapshot)
        raw_cards = snapshot.get("cards")
        real_engine = (
            game_executor is None
            and chunk_runner is None
            and (engine is None or len(engine.command) > 1)
        )
        total_cards = (
            sum(
                int(entry.get("quantity") or 0)
                for entry in raw_cards
                if isinstance(entry, Mapping) and not isinstance(entry.get("quantity"), bool)
            )
            if isinstance(raw_cards, list)
            else 0
        )
        if real_engine or total_cards > DECK_SIZE:
            validate_commander_snapshot_size(snapshot)
        raw_deck_id = snapshot.get("deck_id")
        deck_id = raw_deck_id.strip() if isinstance(raw_deck_id, str) else ""
        if not deck_id:
            raise ValueError(
                f"Deck-Snapshot für Revision {revision_id!r} hat keine gültige deck_id."
            )
        deck_folder = games_folder(data_path) / "decks"
        deck_folder.mkdir(parents=True, exist_ok=True)
        safe_rev = revision_id.replace("@", "-").replace("/", "-")
        own_deck_path = deck_folder / f"{safe_rev}.json"
        own_deck_path.write_text(
            json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        base_batch_id = (
            f"batch-{int(time.time())}-{re.sub(r'[^a-z0-9]+', '-', deck_id.lower())[:16]}"
        )
        seeds = [base_seed + i for i in range(games_count)]
        qual = apply_seat_range_qualification(bridge_qualification(), 1 + len(opp_paths))
        jar_sha = (
            command_bridge_jar_sha256(data_path, engine.command) if engine is not None else None
        )

        # The id is chosen and registered under one lock: two series that start in the same second
        # (#1707) never share an id, so neither overwrites the other's run row, series record or
        # game logs. The first id of a second keeps its old form; only a later one gets a suffix.
        # A series of another process (the server next to a CLI ``simulate``) has no entry here and,
        # while it runs, no run row or record either: the id is claimed with an exclusive file, as
        # the last check, so exactly one process owns it (series_reservation).
        claims = games_folder(data_path)

        def saved(candidate: str) -> bool:
            return batch_id_in_use(store, data_path, candidate)

        def taken(candidate: str) -> bool:
            return (
                candidate in self._batches
                or saved(candidate)
                or not series_reservation.claim_unless_used(claims, candidate, saved)
            )

        with self._lock:
            series_reservation.reap_stale(claims)
            batch_id = free_batch_id(base_batch_id, taken)
            try:
                batch = BatchSimulation(
                    batch_id=batch_id,
                    data_folder=data_path,
                    deck_id=deck_id,
                    revision_id=revision_id,
                    pod_name=pod,
                    opponent_paths=opp_paths,
                    opponent_ids=(
                        opponent_ids if opponent_ids is not None else list(POD_PRESETS[pod])
                    ),
                    seeds=seeds,
                    style=style,
                    game_executor=game_executor,
                    workers=used_workers,
                    games_per_jvm=used_games_per_jvm,
                    engine=engine,
                    chunk_runner=chunk_runner,
                    bridge_jar_sha256=jar_sha,
                    qualification=qual,
                    record_pilot_audit=record_pilot_audit,
                )
            except BaseException:
                series_reservation.release(claims, batch_id)  # no series, no claim
                raise
            _OWN_CLAIMS.add((str(claims), batch_id))
            batch.reserved_in = claims
            self._batches[batch_id] = batch

        # Store factory for persistence at end of run
        def _open_store() -> StudioStore:
            if store.path is not None:
                return StudioStore.open(store.path.parent)
            return StudioStore.open(data_path)

        try:
            thread = threading.Thread(
                target=batch.run_worker,
                kwargs={"store_factory": _open_store, "own_deck_path": own_deck_path},
                daemon=True,
            )
            thread.start()
        except BaseException:
            with self._lock:
                self._batches.pop(batch_id, None)
            batch.release_reservation()
            raise
        return batch

    def get_batch(self, batch_id: str) -> BatchSimulation | None:
        with self._lock:
            return self._batches.get(batch_id)

    def resume_batch(
        self,
        store: StudioStore,
        data_folder: str | Path,
        batch_id: str,
        *,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        chunk_runner: ChunkRunner | None = None,
        game_executor: Callable[..., dict[str, object]] | None = None,
    ) -> BatchSimulation:
        """Resume an incomplete or interrupted batch simulation."""
        data_path = Path(data_folder).resolve()
        if not is_safe_batch_id(batch_id):
            raise KeyError(f"no series record found for batch_id {batch_id!r}")
        claims = games_folder(data_path)
        with self._lock:
            existing = self._batches.get(batch_id)
            if batch_id in self._resuming or (
                existing is not None and existing.status in ("pending", "running")
            ):
                status = existing.status if existing is not None else "pending"
                raise RuntimeError(f"Batch {batch_id} is already active (status={status})")
            self._resuming.add(batch_id)
        try:
            if existing is not None and existing.reserved_in is not None:
                existing.worker_done.wait(10)  # the status flips before the claim is given back
            series_reservation.reap_stale(claims)
            if not _claim_for_resume(claims, batch_id):
                raise RuntimeError(f"Batch {batch_id} is already active in another Studio process")
            try:
                return self._resume_claimed(
                    store,
                    data_path,
                    batch_id,
                    existing,
                    workers=workers,
                    games_per_jvm=games_per_jvm,
                    chunk_runner=chunk_runner,
                    game_executor=game_executor,
                )
            except BaseException:
                _release_claim(claims, batch_id)
                raise
        finally:
            with self._lock:
                self._resuming.discard(batch_id)

    def _resume_claimed(
        self,
        store: StudioStore,
        data_path: Path,
        batch_id: str,
        existing: BatchSimulation | None,
        *,
        workers: int | None,
        games_per_jvm: int | None,
        chunk_runner: ChunkRunner | None,
        game_executor: Callable[..., dict[str, object]] | None,
    ) -> BatchSimulation:
        """``resume_batch`` with the id claimed; the claim goes to the returned series."""
        checked_series_settings(workers, games_per_jvm)
        if existing is None:
            batch = BatchSimulation.from_saved_series(
                data_path,
                batch_id,
                workers=workers,
                games_per_jvm=games_per_jvm,
                chunk_runner=chunk_runner,
                game_executor=game_executor,
            )
            dropped = batch.record_dropped
            status_before = batch.record_status
        else:
            batch = existing
            dropped = [
                (g.game_id, g.failure_class, _is_cancelled(g))
                for g in latest_row_per_game(batch._games)
                if g.status != "finished"
            ]
            status_before = batch.status
        # A resume without its own settings keeps the ones the series was started with.
        used_workers, used_games_per_jvm = checked_series_settings(
            batch.workers if workers is None else workers,
            batch.games_per_jvm if games_per_jvm is None else games_per_jvm,
        )

        completed_games = [g for g in batch._games if g.status == "finished"]
        completed_seeds = {g.seed for g in completed_games}
        remaining_seeds = [s for s in batch.seeds if s not in completed_seeds]

        safe_rev = batch.revision_id.replace("@", "-").replace("/", "-")
        deck_folder = games_folder(data_path) / "decks"
        own_deck_path = deck_folder / f"{safe_rev}.json"

        # Everything that can refuse the resume comes before the series changes or is listed
        engine: SeriesEngine | None = None
        if remaining_seeds:
            stand_ins = (game_executor, chunk_runner, batch.game_executor, batch.chunk_runner)
            if all(runner is None for runner in stand_ins):
                engine = series_engine(data_path, used_games_per_jvm)
                if engine is None:
                    state = engine_state(data_path)
                    raise RuntimeError(str(state.get("reason") or "Engine is not ready"))
            qual = apply_seat_range_qualification(
                bridge_qualification(), batch._resolved_table_size()
            )
            jar_sha = (
                command_bridge_jar_sha256(data_path, engine.command) if engine is not None else None
            )
            unverified = batch.check_first_part(completed_games, jar_sha)
            if not own_deck_path.is_file():
                snapshot = lab_snapshot(store, batch.revision_id)
                deck_folder.mkdir(parents=True, exist_ok=True)
                own_deck_path.write_text(
                    json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
                )

        # this check can raise (locked database): before the series changes or is listed
        saved = not remaining_seeds and _run_row_holds(store, batch_id, len(completed_games))

        with batch._lock:
            # The old rows of a replayed game are dropped below; their trace stays (#1857).
            # Only rows that exist are counted: a game never started has none.
            batch._note_replayed_locked(dropped)
            batch.record_dropped = []
            batch._games = completed_games
            batch._played = {g.game_id for g in completed_games}
            batch.chunks = plan_chunks(remaining_seeds, used_workers, used_games_per_jvm)
            batch._cancel_requested = False
            batch._closing = False
            batch._finalizing = False
            batch.reserved_in = games_folder(data_path)
            if remaining_seeds:
                batch.workers = used_workers
                batch.games_per_jvm = (
                    engine.games_per_jvm if engine is not None else used_games_per_jvm
                )
                batch.engine = engine
                if "pilot_fingerprint" not in unverified:
                    batch.pilot_fingerprint = _derive_pilot_fingerprint(batch.style)
                batch.resume_unverified = sorted({*batch.resume_unverified, *unverified})
                batch.bridge_qualification = apply_seat_range_qualification(
                    qual, batch._resolved_table_size()
                )
                if jar_sha is not None and "bridge_jar_sha256" not in unverified:
                    batch.bridge_jar_sha256 = jar_sha

        with self._lock:
            self._batches[batch_id] = batch

        def _open_store() -> StudioStore:
            if store.path is not None:
                return StudioStore.open(store.path.parent)
            return StudioStore.open(data_path)

        if not remaining_seeds:
            if saved:
                batch.run_id = f"batch-{batch_id}"
            if saved and status_before == "completed":
                batch.status = "completed"
                batch.error = None
                batch.release_reservation()
                batch.worker_done.set()
                return batch
            # Every game is played but the series was not finished (R2-04): run the finish
            # step here, with the recorded jar and pin, and save only what is not saved yet.
            batch.run_worker(
                store_factory=None if saved else _open_store,
                own_deck_path=own_deck_path
                if batch.deck_hash is None and own_deck_path.is_file()
                else None,
            )
            return batch

        prev_status = batch.status
        try:
            batch.status = "pending"
            thread = threading.Thread(
                target=batch.run_worker,
                kwargs={"store_factory": _open_store, "own_deck_path": own_deck_path},
                daemon=True,
            )
            thread.start()
        except BaseException:
            with batch._lock:
                batch.status = prev_status
                batch.reserved_in = None
            if existing is None:
                with self._lock:
                    self._batches.pop(batch_id, None)
            raise
        return batch

    def shutdown_all(self) -> None:
        """End the engine processes of every running series when the Studio closes."""
        with self._lock:
            batches = list(self._batches.values())
        for batch in batches:
            batch.end_processes()

    def cancel_batch(self, batch_id: str) -> bool:
        batch = self.get_batch(batch_id)
        if batch is None:
            return False
        batch.cancel()
        return True

    def list_batches(
        self, data_folder: str | Path | None = None, *, limit: int = 30
    ) -> list[dict[str, object]]:
        if limit <= 0:
            return []
        if data_folder is None:
            with self._lock:
                return [b.to_dict() for b in reversed(list(self._batches.values()))]

        target_folder = Path(data_folder).resolve()
        folder = games_folder(target_folder)
        by_id: dict[str, dict[str, object]] = {}
        if folder.is_dir():
            candidates: list[tuple[float, str, Path]] = []
            for path in folder.glob("*.series.json"):
                if path.is_symlink() or not path.is_file():
                    continue
                with contextlib.suppress(OSError):
                    candidates.append((path.stat().st_mtime, path.name, path))
            candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
            for _, _, path in candidates:
                if len(by_id) >= limit:
                    break
                if path.is_symlink() or not path.is_file():
                    continue
                with contextlib.suppress(OSError, ValueError):
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if not isinstance(raw, dict):
                        continue
                    bid = raw.get("batch_id")
                    if (
                        not isinstance(bid, str)
                        or not is_safe_batch_id(bid)
                        or path.name != f"{bid}.series.json"
                    ):
                        continue
                    by_id[bid] = normalize_disk_batch(raw, written_epoch=path.stat().st_mtime)
        with self._lock:
            for bid, batch in self._batches.items():
                if Path(batch.data_folder).resolve() == target_folder:
                    by_id[bid] = batch.to_dict()
        items = list(by_id.values())
        items.sort(
            key=lambda row: (
                1 if row.get("status") in {"running", "pending"} else 0,
                str(row.get("started_at") or ""),
                str(row.get("batch_id") or ""),
            ),
            reverse=True,
        )
        return items[:limit]


def normalize_disk_batch(
    raw: Mapping[str, object], *, written_epoch: float | None = None
) -> dict[str, object]:
    """Normalize a disk-only ``<batch_id>.series.json`` snapshot (fail-closed).

    If no active worker in this process owns the batch, a persisted ``running`` or ``pending``
    status belongs to an earlier process that exited before completion and is surfaced as
    ``interrupted`` rather than phantom-running. A record of another process that still lives
    (a CLI ``simulate`` next to the server) keeps its status. ``written_epoch`` (the file time)
    exposes a reused PID for a record without ``pid_start_time``.
    """
    out = dict(raw)
    owner = out.pop("owner_pid", None)
    start = out.pop("pid_start_time", None)
    if out.get("status") in {"running", "pending"} and not _is_other_live_process(
        owner, start, written_epoch
    ):
        out["status"] = "interrupted"
    return out


def _is_other_live_process(pid: object, start_time: object, written_epoch: float | None) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0 or pid == os.getpid():
        return False
    return series_reservation.is_lock_data_alive(
        {"pid": pid, "pid_start_time": start_time, "created_epoch": written_epoch}
    )


# Global manager singleton for web runtime
simulation_manager = SimulationBatchManager()
