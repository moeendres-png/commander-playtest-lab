"""Check externally recorded session provenance against the frozen 57-slot plan."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta

_SLOTS = ("A", "B", "C")
_STAGES = ("preflight", "pilot")
_DECKS = ("tam", "chulane")
_MAIN = {"cards", "mechanics", "pairs", "edges"}
_RECEIPT_FIELDS = {
    "session_key",
    "session_id",
    "slot",
    "verified_model_family",
    "packet_sha256",
    "response_sha256",
    "started_utc",
    "ended_utc",
}
_HEX = re.compile(r"[a-f0-9]{64}")


def _utc(value: object) -> datetime:
    if not isinstance(value, str) or "T" not in value or not value.endswith("Z"):
        raise ValueError("UTC timestamp required")
    return datetime.fromisoformat(value)


def _digest(value: object) -> bool:
    return isinstance(value, str) and _HEX.fullmatch(value) is not None and value != "0" * 64


def plan_sessions(plan: object) -> dict[str, dict]:
    """Require the declared slots and kinds at the original 24 plus 33 session counts."""
    if not isinstance(plan, dict) or plan.get("schema") != "V2_SUCCESSOR_SESSION_PLAN_V1":
        raise ValueError("invalid session plan")
    rows = plan.get("sessions")
    if not isinstance(rows, list) or len(rows) != 57:
        raise ValueError("expected 57 planned sessions")
    base = {"cards": 12, "mechanics": 6, "pairs": 8, "ghol": 6}
    pilot = {"cards": 60, "mechanics": 12, "pairs": 24, "ghol": 24, "retest": 12}
    expected = {}
    for deck in _DECKS:
        for stage in _STAGES:
            kinds = (
                base
                if stage == "preflight"
                else pilot | ({"edges": 12} if deck == "chulane" else {})
            )
            for kind, size in kinds.items():
                for slot in _SLOTS:
                    expected[f"{deck}-{stage}-{kind}-{slot}"] = (deck, stage, kind, slot, size)
    checked = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid planned session")
        key = row.get("session_key")
        fields = tuple(row.get(field) for field in ("deck", "stage", "kind", "slot", "n_items"))
        if (
            not isinstance(key, str)
            or key in checked
            or expected.get(key) != fields
            or row.get("fresh_session") is not True
            or row.get("one_packet_only") is not True
        ):
            raise ValueError("mismatched planned session")
        checked[key] = row
    return checked


def verify_schedule(plan: object, records: object, stage: str) -> dict:
    """Check the plan and an already independently authenticated session ledger."""
    sessions = plan_sessions(plan)
    if stage not in _STAGES or not isinstance(records, list):
        raise ValueError("stage or ledger invalid")
    permitted = {
        key for key, row in sessions.items() if stage == "pilot" or row["stage"] == "preflight"
    }
    entries, errors, seen = {}, [], set()
    for record in records:
        if not isinstance(record, dict) or set(record) != _RECEIPT_FIELDS:
            raise ValueError("invalid session ledger entry")
        key, sid, family = (
            record[k] for k in ("session_key", "session_id", "verified_model_family")
        )
        if (
            not isinstance(key, str)
            or key in entries
            or key not in permitted
            or record["slot"] != sessions[key]["slot"]
            or not isinstance(sid, str)
            or not sid.strip()
            or sid in seen
            or not isinstance(family, str)
            or not family.strip()
            or not all(_digest(record[k]) for k in ("packet_sha256", "response_sha256"))
        ):
            raise ValueError("session identity or binding mismatch")
        start, end = (_utc(record[k]) for k in ("started_utc", "ended_utc"))
        if end < start:
            raise ValueError("session ended before it started")
        entries[key] = (record, start, end)
        seen.add(sid)
    missing = sorted(permitted - entries.keys())
    if missing:
        errors.append("SESSION_LEDGER_INCOMPLETE")
    for slot in _SLOTS:
        for phase in _STAGES[: _STAGES.index(stage) + 1]:
            active = [
                (sessions[key]["kind"], start, end)
                for key, (_, start, end) in entries.items()
                if sessions[key]["slot"] == slot and sessions[key]["stage"] == phase
            ]
            main_end = [end for kind, _, end in active if kind in _MAIN]
            hol_starts = [start for kind, start, _ in active if kind == "ghol"]
            initial_end = [end for kind, _, end in active if kind != "retest"]
            retest_starts = [start for kind, start, _ in active if kind == "retest"]
            if main_end and hol_starts and min(hol_starts) < max(main_end):
                errors.append(f"GHOL_BEFORE_MAIN_LOCK:{phase}:{slot}")
            if (
                initial_end
                and retest_starts
                and min(retest_starts) < max(initial_end) + timedelta(hours=24)
            ):
                errors.append(f"RETEST_BEFORE_24H_LOCK:{slot}")
    families = {
        slot: sorted(
            {rec["verified_model_family"] for rec, _, _ in entries.values() if rec["slot"] == slot}
        )
        for slot in _SLOTS
    }
    if any(len(values) != 1 for values in families.values()):
        errors.append("STAFFING_FAMILY_UNVERIFIED_OR_CHANGED")
    return {
        "planned": len(permitted),
        "observed": len(entries),
        "by_slot": dict(Counter(rec["slot"] for rec, _, _ in entries.values())),
        "verified_model_family_count": len(
            {values[0] for values in families.values() if len(values) == 1}
        ),
        "issues": errors,
        "missing": missing,
    }
