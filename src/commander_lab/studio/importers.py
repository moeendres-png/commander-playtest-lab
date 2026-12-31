"""Importers of the Studio: original files in, rows with their source out.

Each importer reads one original file, records it as a source (bound to its SHA-256) and
writes rows that point back to that source. Nothing is invented: a missing value stays NULL
and means unknown, never zero.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from .catalog import name_resolver
from .decks import RevisionCard, create_revision
from .store import DataClass, StudioStore, sha256_file


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _real(value: object) -> float | None:
    if value is None or value == "":
        return None
    return float(value) if isinstance(value, int | float) else float(str(value))


# One card_printing row before resolution:
# (card_id, set_code, collector_number, lang, finish, copies, distinct_printings, ref_status)


def _snapshot_from_name(path: Path) -> str | None:
    import re

    for candidate in (path.name, path.parent.name):
        m = re.search(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})", candidate)
        if m:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return None


def import_lab_deck_snapshot(
    store: StudioStore,
    path: str | Path,
    *,
    deck_id: str | None = None,
    name: str | None = None,
    branch: str = "main",
) -> dict[str, object]:
    """Import an on-disk Lab deck snapshot JSON (``DECKBAU_INTERFACE.md``) as a revision."""
    snapshot_path = Path(path)
    payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("cards"), list):
        raise ValueError(f"{snapshot_path.name}: no cards list")
    source_id = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title=snapshot_path.name,
        sha256=sha256_file(snapshot_path),
        snapshot_date=_text(payload.get("date")) or _snapshot_from_name(snapshot_path),
    )
    resolved_deck_id = (
        deck_id or str(payload.get("deck_id") or "deck").split("/")[-1].strip() or "deck"
    )
    resolved_name = name or str(payload.get("name") or resolved_deck_id)
    public = {name: f"scryfall:{oracle_id}" for name, oracle_id in name_resolver(store).items()}
    cards: list[RevisionCard] = []
    for entry in payload["cards"]:
        if not isinstance(entry, Mapping):
            continue
        card_name = _text(entry.get("oracle_name"))
        if card_name is None:
            raise ValueError(f"{snapshot_path.name}: card entry without oracle_name")
        card_id = store.card_id_by_oracle_or_name(None, card_name) or public.get(card_name)
        if card_id is None:
            raise ValueError(f"card not found in the public card data: {card_name}")
        quantity = int(entry.get("quantity", 1))
        zone = str(entry.get("zone") or "main")
        cards.append(RevisionCard(card_id, quantity, zone))
    revision_id = create_revision(
        store,
        deck_id=resolved_deck_id,
        name=resolved_name,
        cards=cards,
        note=f"imported from {snapshot_path.name}",
        source_id=source_id,
        branch=branch,
    )
    return {
        "deck_id": resolved_deck_id,
        "branch": branch,
        "revision_id": revision_id,
        "entries": len(cards),
    }


def _import_one_simulation_file(
    store: StudioStore,
    file_path: Path,
    *,
    engine_pin: str,
    pilot_policy: str,
) -> dict[str, object]:
    payload = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("plan"), dict):
        raise ValueError(f"{file_path.name}: not a deckbau_eval simulation report")
    plan = payload["plan"]
    summary = payload.get("summary")
    if not isinstance(summary, dict):
        raise ValueError(f"{file_path.name}: missing summary")
    missing = [key for key in ("games_planned",) if plan.get(key) is None] + [
        key
        for key in ("games_completed", "games_failed", "wins_fractional")
        if summary.get(key) is None
    ]
    if missing:
        raise ValueError(f"{file_path.name}: missing {', '.join(missing)}; unknown is never 0")
    source_id = store.register_source(
        data_class=DataClass.SIMULATED_RESULT,
        title=file_path.name,
        sha256=sha256_file(file_path),
    )
    pod = str(plan.get("pod") or "unknown")
    deck_id = str(plan.get("deck_id") or "custom/chulane")
    run_id = f"{deck_id}:{pod}:{file_path.stem}"
    raw_sha = (
        plan.get("bridge_jar_sha256")
        or summary.get("bridge_jar_sha256")
        or payload.get("bridge_jar_sha256")
    )
    bridge_jar_sha256 = str(raw_sha) if isinstance(raw_sha, str) and raw_sha else None
    raw_qual = (
        plan.get("bridge_qualification_state")
        or summary.get("bridge_qualification_state")
        or payload.get("bridge_qualification_state")
    )
    bridge_qualification_state = (
        str(raw_qual) if isinstance(raw_qual, str) and raw_qual else "UNKNOWN"
    )
    if bridge_qualification_state == "ALIGNED_WITH_SEALED_EPOCH" and not bridge_jar_sha256:
        bridge_qualification_state = "UNKNOWN"
    games_planned = int(plan["games_planned"])
    games_completed = int(summary["games_completed"])
    games_failed = int(summary["games_failed"])
    wins_fractional = float(summary["wins_fractional"])
    win_rate = _real(summary.get("win_rate_completed_games"))
    mean_rounds = _real(summary.get("mean_rounds"))
    hrt = summary.get("hand_residence_turns")
    hrt_dict = hrt if isinstance(hrt, dict) else {}
    dwell_raw = str(hrt_dict.get("status") or "UNKNOWN")
    hand_dwell_status = "UNKNOWN" if dwell_raw in {"NOT_MEASURED", "UNKNOWN"} else dwell_raw
    rotted_by_card: dict[str, int] = {}
    for entry in hrt_dict.get("castable_but_uncast", []):
        if isinstance(entry, dict) and entry.get("card"):
            rotted_by_card[str(entry["card"])] = int(entry.get("games_rotted") or 0)
    opportunities = hrt_dict.get("per_card_cast_opportunities", [])
    card_rows: list[tuple[object, ...]] = []
    for entry in opportunities if isinstance(opportunities, list) else []:
        if not isinstance(entry, dict) or not entry.get("card"):
            continue
        c_name = str(entry["card"])
        c_id = store.card_id_by_oracle_or_name(None, c_name)
        raw_q = entry.get("first_cast_round_quartiles")
        q_map = raw_q if isinstance(raw_q, dict) else {}
        raw_reached = entry.get("first_cast_round_games_reached")
        raw_not_reached = entry.get("first_cast_round_games_not_reached")
        raw_basis = entry.get("first_cast_round_basis")
        card_rows.append(
            (
                run_id,
                c_id,
                c_name,
                games_completed,
                int(entry.get("games_offered") or 0),
                int(entry.get("games_cast_after_offer") or 0),
                rotted_by_card.get(c_name, 0),
                int(entry.get("offered_castable") or 0),
                int(entry.get("cast") or 0),
                _real(entry.get("mean_first_cast_round")),
                int(raw_reached) if isinstance(raw_reached, int) else None,
                int(raw_not_reached) if isinstance(raw_not_reached, int) else None,
                q_map.get("q1") if isinstance(q_map.get("q1"), int) else None,
                q_map.get("median") if isinstance(q_map.get("median"), int) else None,
                q_map.get("q3") if isinstance(q_map.get("q3"), int) else None,
                str(raw_basis) if isinstance(raw_basis, str) and raw_basis else None,
            )
        )
    raw_fp = summary.get("pilot_fingerprint")
    pilot_fingerprint = str(raw_fp).strip() if isinstance(raw_fp, str) and raw_fp.strip() else None
    with store.connection as db:
        db.execute("DELETE FROM simulation_card WHERE run_id = ?", (run_id,))
        db.execute(
            "INSERT OR REPLACE INTO simulation_run(run_id, deck_id, pod, engine_pin, "
            "bridge_jar_sha256, bridge_qualification_state, pilot_fingerprint, "
            "pilot_policy, seeds, games_planned, games_completed, games_failed, "
            "wins_fractional, win_rate, mean_rounds, hand_dwell_status, source_id, "
            "games_drawn, games_decided) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                deck_id,
                pod,
                engine_pin,
                bridge_jar_sha256,
                bridge_qualification_state,
                pilot_fingerprint,
                pilot_policy,
                json.dumps(plan.get("seeds") or []),
                games_planned,
                games_completed,
                games_failed,
                wins_fractional,
                win_rate,
                mean_rounds,
                hand_dwell_status,
                source_id,
                # a deckbau_eval report does not say which base its win rate has: the draws are
                # unknown, NULL and never 0 (Schema 22a, #1856)
                None,
                None,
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
    return {
        "run_id": run_id,
        "pod": pod,
        "games_completed": games_completed,
        "cards": len(card_rows),
    }


def import_simulation_report(
    store: StudioStore,
    path: str | Path,
    *,
    engine_pin: str | None = None,
    pilot_policy: str = "tuned",
) -> dict[str, object]:
    """Import one ``deckbau_eval.py`` JSON report or a folder of ``chulane_*_seeds*.json`` reports."""
    engine_pin = engine_pin or "UNKNOWN"  # the report itself names no engine commit
    target = Path(path)
    if target.is_dir():
        files = sorted(
            p for p in target.glob("chulane_*_seeds*.json") if not p.name.endswith("_summary.json")
        )
        if not files:
            raise ValueError(f"{target}: no chulane_*_seeds*.json simulation reports found")
        runs = [
            _import_one_simulation_file(
                store, file_path, engine_pin=engine_pin, pilot_policy=pilot_policy
            )
            for file_path in files
        ]
        return {"runs": len(runs), "details": runs}
    return _import_one_simulation_file(
        store, target, engine_pin=engine_pin, pilot_policy=pilot_policy
    )
