"""Persistent, fail-closed 2-commander batch rating queue with 4-8P player scaling (#2108).

Builds a deterministic, SHA-256-sealed batch queue directly from PR #2447 filtered pool
outputs under the simplified directive:
- Two commander tracks only (``chulane``, ``tam``), anchored at ``6P`` with integrated
  ``4-8P`` player scaling (focus ``6-8P``).
- Zero bracket scoring, bracket weights, or bracket queues.
- Three blind lanes/phases: ``first_read`` (unrated), ``second_read`` (single-read),
  and additive ``scaling_enrichment`` (adds ``player_scaling`` to existing reviewed cards
  while preserving existing ``h_base``; no bulk re-rating).
- Full preservation of ``over_budget`` ratings, ``Carpet of Flowers`` ``HOLD``, unknown-price
  holds, and explicit C1-C4 calibration quarantine IDs.
- Dispatch and completion remain strictly fail-closed until independent external two-family
  custodian qualification clearance verifies (Option L3 unlocks ``nonland`` lane only while
  keeping ``land_lane`` locked until land qualification passes).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

from commander_lab.studio import card_assessments, player_scaling, rating_release_gate

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CALIBRATION_DIR = REPO_ROOT / "data" / "research" / "tam_land_calibration_20261214"

SCHEMA_VERSION = "cpl-2108-simplified-queue-v2"
CONTEXT_COMMANDERS: tuple[Literal["chulane", "tam"], ...] = ("chulane", "tam")
SUPPORTED_PLAYERS: tuple[int, ...] = player_scaling.SUPPORTED_PLAYERS
ANCHOR_PLAYERS: int = player_scaling.ANCHOR_PLAYERS
FOCUS_PLAYERS: tuple[int, ...] = player_scaling.FOCUS_PLAYERS
LEGACY_18_CONTEXT_ITEM_COUNT = 430220

FORBIDDEN_BRACKET_KEYS = frozenset(
    {
        "bracket",
        "bracket_adjustment",
        "bracket_weight",
        "bracket_score",
        "bracket_tier",
        "bracket_multiplier",
        "bracket_rating",
    }
)

REQUIRED_CLEARANCE_FIELDS = (
    "first_read_2108",
    "option_a_followup_2108",
    "land_qualification",
    "operative_isolation",
    "custodian_verified",
)


def _normalize_card_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    no_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    collapsed = re.sub(r"[^a-z0-9]+", " ", no_marks.casefold())
    return collapsed.strip()


def _extract_calibration_names(payload: Any, out: set[str]) -> None:
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            if key == "roster_names_sorted" and isinstance(value, Sequence):
                for item in value:
                    if isinstance(item, str) and item.strip():
                        out.add(item.strip())
            elif key == "name" and isinstance(value, str) and value.strip():
                out.add(value.strip())
            elif key in {"cases", "panels", "cards", "entries"} or (
                isinstance(key, str) and re.fullmatch(r"C[1-4]", key)
            ):
                _extract_calibration_names(value, out)
    elif isinstance(payload, list):
        for item in payload:
            _extract_calibration_names(item, out)


class QualificationBlockedError(RuntimeError):
    """Raised when dispatch or completion is attempted without valid qualification clearance."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    ) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    tmp_path.replace(path)


def _iter_jsonl_dicts(path: Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                yield obj


def _is_land_lane_row(row: Mapping[str, Any]) -> bool:
    type_line = str(row.get("type_line") or "").casefold()
    tokens = {tok.strip() for tok in re.split(r"[^a-z]+", type_line) if tok.strip()}
    return "land" in tokens


def _contains_bracket_key(obj: Any) -> str | None:
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            if isinstance(key, str):
                norm = key.strip().casefold()
                if norm == "bracket_scoring_removed":
                    if value is not True:
                        return key
                elif norm in FORBIDDEN_BRACKET_KEYS or norm.startswith("bracket_"):
                    return key
            nested = _contains_bracket_key(value)
            if nested is not None:
                return nested
    elif isinstance(obj, list):
        for item in obj:
            nested = _contains_bracket_key(item)
            if nested is not None:
                return nested
    return None


def _blind_item_from_row(
    row: Mapping[str, Any],
    *,
    commander: Literal["chulane", "tam"],
    phase: Literal["first_read", "second_read", "scaling_enrichment"],
    lane: Literal["nonland", "land_lane"],
) -> dict[str, Any]:
    """Minimal blind packet row: zero prices, zero working H, zero ownership, zero brackets."""
    item: dict[str, Any] = {
        "oracle_id": str(row["oracle_id"]),
        "name": str(row["name"]),
        "type_line": str(row.get("type_line") or ""),
        "layout": str(row.get("layout") or ""),
        "color_identity": str(row.get("color_identity") or ""),
        "commander": commander,
        "anchor_players": ANCHOR_PLAYERS,
        "supported_players": list(SUPPORTED_PLAYERS),
        "focus_players": list(FOCUS_PLAYERS),
        "phase": phase,
        "lane": lane,
        "blind_redacted": True,
        "request_integrated_player_scaling": True,
    }
    if phase == "scaling_enrichment":
        item["additive_only_preserve_h_base"] = True
    return item


def _chunk_items(items: Sequence[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    return [list(items[idx : idx + batch_size]) for idx in range(0, len(items), batch_size)]


def build_queue(
    *,
    pool_dir: Path,
    out_dir: Path,
    batch_size: int = 100,
    comparison_studio_dir: Path | None = None,
    calibration_dir: Path | None = DEFAULT_CALIBRATION_DIR,
    extra_quarantine_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """Build deterministic, SHA-256-sealed 2-commander simplified batch queue."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    controls = (
        card_assessments.land_controls("tam", comparison_studio_dir)
        if comparison_studio_dir is not None
        else card_assessments.land_controls("tam")
    )
    quarantine_ids: set[str] = set(controls.keys()) | {
        str(oid) for oid in extra_quarantine_ids if str(oid)
    }

    relevant_by_deck: dict[str, list[dict[str, Any]]] = {}
    over_budget_by_deck: dict[str, list[dict[str, Any]]] = {}
    price_unknown_by_deck: dict[str, list[dict[str, Any]]] = {}
    pool_full_name_oids: dict[str, set[str]] = {}
    pool_front_name_oids: dict[str, set[str]] = {}

    def _index_row_name(row: Mapping[str, Any]) -> None:
        raw_name = str(row.get("name") or "")
        oid = str(row.get("oracle_id") or "")
        if not raw_name or not oid:
            return
        pool_full_name_oids.setdefault(_normalize_card_name(raw_name), set()).add(oid)
        front = raw_name.split(" // ", 1)[0]
        pool_front_name_oids.setdefault(_normalize_card_name(front), set()).add(oid)

    for deck in CONTEXT_COMMANDERS:
        rel_rows = list(_iter_jsonl_dicts(pool_dir / f"relevante_karten_{deck}.jsonl"))
        rel_seen: set[str] = set()
        cleaned_rel: list[dict[str, Any]] = []
        for row in rel_rows:
            oid = str(row["oracle_id"])
            if oid in rel_seen:
                raise ValueError(f"duplicate relevant oracle_id in {deck}: {oid}")
            rel_seen.add(oid)
            cleaned_rel.append(dict(row))
            _index_row_name(row)
        cleaned_rel.sort(key=lambda r: (str(r["name"]), str(r["oracle_id"])))
        relevant_by_deck[deck] = cleaned_rel

        over_rows = [
            dict(r)
            for r in _iter_jsonl_dicts(
                pool_dir / f"bewertete_karten_ausserhalb_budget_{deck}.jsonl"
            )
        ]
        over_seen: set[str] = set()
        for row in over_rows:
            oid = str(row["oracle_id"])
            if oid in over_seen or oid in rel_seen:
                raise ValueError(f"duplicate/overlap over_budget oracle_id in {deck}: {oid}")
            over_seen.add(oid)
            _index_row_name(row)
        over_budget_by_deck[deck] = over_rows

        prob_rows = [
            dict(r)
            for r in _iter_jsonl_dicts(
                pool_dir / f"datenprobleme_und_ungeklaerte_preise_{deck}.jsonl"
            )
            if r.get("problem_type") == "preis_unbekannt"
        ]
        for row in prob_rows:
            oid = str(row["oracle_id"])
            if oid in rel_seen or oid in over_seen:
                raise ValueError(f"price_unknown overlaps relevant/over_budget in {deck}: {oid}")
            _index_row_name(row)
        price_unknown_by_deck[deck] = prob_rows

    if calibration_dir is not None and calibration_dir.is_dir():
        cal_names: set[str] = set()
        for path in sorted(calibration_dir.glob("*.json")):
            _extract_calibration_names(json.loads(path.read_text(encoding="utf-8")), cal_names)
        for raw_name in cal_names:
            norm = _normalize_card_name(raw_name)
            matched = pool_full_name_oids.get(norm) or pool_front_name_oids.get(norm)
            if matched:
                quarantine_ids.update(matched)

    batches_dir = out_dir / "batches"
    batches_dir.mkdir(parents=True, exist_ok=True)

    commanders_meta: dict[str, Any] = {}
    batch_registry: list[dict[str, Any]] = []
    manifest_hashes: list[str] = []

    for commander in CONTEXT_COMMANDERS:
        deck_rel_rows = relevant_by_deck[commander]
        over_preserved = over_budget_by_deck[commander]
        unk_holds = price_unknown_by_deck[commander]

        preserved_reviewed_ids: list[str] = []
        manual_hold_ids: list[str] = []
        quarantine_rel_ids: list[str] = []
        companion_seeded_count = 0

        raw_unrated_count = 0
        raw_unrated_nonland_count = 0
        raw_unrated_land_count = 0
        raw_single_count = 0
        raw_single_nonland_count = 0
        raw_single_land_count = 0

        buckets: dict[
            tuple[
                Literal["second_read", "first_read", "scaling_enrichment"],
                Literal["nonland", "land_lane"],
            ],
            list[dict[str, Any]],
        ] = {
            ("second_read", "nonland"): [],
            ("second_read", "land_lane"): [],
            ("first_read", "nonland"): [],
            ("first_read", "land_lane"): [],
            ("scaling_enrichment", "nonland"): [],
            ("scaling_enrichment", "land_lane"): [],
        }

        for row in deck_rel_rows:
            oid = str(row["oracle_id"])
            status = str(row.get("rating_status") or "unrated")
            lane: Literal["nonland", "land_lane"] = (
                "land_lane" if _is_land_lane_row(row) else "nonland"
            )

            if status == "hold":
                manual_hold_ids.append(oid)
            elif status == "reviewed":
                preserved_reviewed_ids.append(oid)
                if (
                    player_scaling.companion_scaling_for_name(str(row.get("name") or ""))
                    is not None
                ):
                    companion_seeded_count += 1
                if not isinstance(row.get("player_scaling"), Mapping) and oid not in quarantine_ids:
                    buckets[("scaling_enrichment", lane)].append(
                        _blind_item_from_row(
                            row,
                            commander=commander,
                            phase="scaling_enrichment",
                            lane=lane,
                        )
                    )
            elif status == "single":
                raw_single_count += 1
                if lane == "nonland":
                    raw_single_nonland_count += 1
                else:
                    raw_single_land_count += 1
                if oid in quarantine_ids:
                    quarantine_rel_ids.append(oid)
                else:
                    buckets[("second_read", lane)].append(
                        _blind_item_from_row(
                            row,
                            commander=commander,
                            phase="second_read",
                            lane=lane,
                        )
                    )
            elif status == "unrated":
                raw_unrated_count += 1
                if lane == "nonland":
                    raw_unrated_nonland_count += 1
                else:
                    raw_unrated_land_count += 1
                if oid in quarantine_ids:
                    quarantine_rel_ids.append(oid)
                else:
                    buckets[("first_read", lane)].append(
                        _blind_item_from_row(
                            row,
                            commander=commander,
                            phase="first_read",
                            lane=lane,
                        )
                    )
            else:
                raise ValueError(f"unexpected rating_status {status!r} for {oid}")

        cmd_batch_ids: list[str] = []
        cmd_queued_counts: Counter[str] = Counter()

        for phase_lit in ("second_read", "first_read", "scaling_enrichment"):
            phase_key: Literal["second_read", "first_read", "scaling_enrichment"] = phase_lit
            for lane_lit in ("nonland", "land_lane"):
                lane_key: Literal["nonland", "land_lane"] = lane_lit
                chunk_list = _chunk_items(buckets[(phase_key, lane_key)], batch_size)
                for idx, chunk in enumerate(chunk_list, start=1):
                    batch_id = f"{commander}__{phase_key}__{lane_key}__{idx:03d}"
                    rel_batch_path = Path("batches") / commander / f"{batch_id}.json"
                    payload: dict[str, Any] = {
                        "batch_id": batch_id,
                        "commander": commander,
                        "anchor_players": ANCHOR_PLAYERS,
                        "supported_players": list(SUPPORTED_PLAYERS),
                        "focus_players": list(FOCUS_PLAYERS),
                        "bracket_scoring_removed": True,
                        "scaling_model": "integrated_4_8p_with_6p_anchor_no_brackets",
                        "phase": phase_key,
                        "lane": lane_key,
                        "additive_only_preserve_h_base": phase_key == "scaling_enrichment",
                        "status": "blocked_qualification",
                        "blind_redacted": True,
                        "prior_context_transfer_allowed": False,
                        "card_count": len(chunk),
                        "oracle_ids": [item["oracle_id"] for item in chunk],
                        "items": chunk,
                    }
                    raw_bytes = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode(
                        "utf-8"
                    )
                    digest = _sha256_bytes(raw_bytes)
                    _atomic_write_text(out_dir / rel_batch_path, raw_bytes.decode("utf-8"))
                    manifest_hashes.append(f"{digest}  {rel_batch_path.as_posix()}")
                    cmd_batch_ids.append(batch_id)
                    cmd_queued_counts[f"{phase_key}_total"] += len(chunk)
                    cmd_queued_counts[f"{phase_key}_{lane_key}"] += len(chunk)
                    batch_registry.append(
                        {
                            "batch_id": batch_id,
                            "path": rel_batch_path.as_posix(),
                            "sha256": digest,
                            "commander": commander,
                            "anchor_players": ANCHOR_PLAYERS,
                            "supported_players": list(SUPPORTED_PLAYERS),
                            "phase": phase_key,
                            "lane": lane_key,
                            "additive_only_preserve_h_base": phase_key == "scaling_enrichment",
                            "status": "blocked_qualification",
                            "card_count": len(chunk),
                        }
                    )

        queued_second = cmd_queued_counts["second_read_total"]
        queued_first = cmd_queued_counts["first_read_total"]
        queued_scaling = cmd_queued_counts["scaling_enrichment_total"]
        conserved_relevant = (
            len(preserved_reviewed_ids)
            + len(manual_hold_ids)
            + len(quarantine_rel_ids)
            + queued_second
            + queued_first
        )
        if conserved_relevant != len(deck_rel_rows):
            raise ValueError(
                f"conservation mismatch in {commander}: {conserved_relevant} != {len(deck_rel_rows)}"
            )

        commanders_meta[commander] = {
            "commander": commander,
            "anchor_players": ANCHOR_PLAYERS,
            "supported_players": list(SUPPORTED_PLAYERS),
            "focus_players": list(FOCUS_PLAYERS),
            "bracket_scoring_removed": True,
            "prior_context_transfer_allowed": False,
            "relevant_total": len(deck_rel_rows),
            "preserved_reviewed": len(preserved_reviewed_ids),
            "scaling_enrichment_companion_seeded": companion_seeded_count,
            "manual_hold": len(manual_hold_ids),
            "manual_hold_ids": manual_hold_ids,
            "qualification_quarantine_in_relevant": len(quarantine_rel_ids),
            "qualification_quarantine_ids": sorted(quarantine_rel_ids),
            "raw_unrated_in_relevant": raw_unrated_count,
            "raw_unrated_nonland": raw_unrated_nonland_count,
            "raw_unrated_land_lane": raw_unrated_land_count,
            "raw_single_in_relevant": raw_single_count,
            "raw_single_nonland": raw_single_nonland_count,
            "raw_single_land_lane": raw_single_land_count,
            "second_read_queued": queued_second,
            "second_read_nonland": cmd_queued_counts["second_read_nonland"],
            "second_read_land_lane": cmd_queued_counts["second_read_land_lane"],
            "first_read_queued": queued_first,
            "first_read_nonland": cmd_queued_counts["first_read_nonland"],
            "first_read_land_lane": cmd_queued_counts["first_read_land_lane"],
            "scaling_enrichment_queued": queued_scaling,
            "scaling_enrichment_nonland": cmd_queued_counts["scaling_enrichment_nonland"],
            "scaling_enrichment_land_lane": cmd_queued_counts["scaling_enrichment_land_lane"],
            "over_budget_preserved_count": len(over_preserved),
            "price_unknown_hold_count": len(unk_holds),
            "batch_count": len(cmd_batch_ids),
            "conservation_verified": True,
        }

    preserved_index = {
        commander: {
            "over_budget_preserved": [
                {
                    "oracle_id": str(r["oracle_id"]),
                    "name": str(r["name"]),
                    "rating_status": str(r.get("rating_status") or "unknown"),
                    "rating_source": str(r.get("rating_source") or "unknown"),
                    "finder_status": str(r.get("finder_status") or "nicht_im_finder"),
                }
                for r in over_budget_by_deck[commander]
            ],
            "price_unknown_hold": [
                {
                    "oracle_id": str(r["oracle_id"]),
                    "name": str(r["name"]),
                    "problem_type": str(r.get("problem_type") or "preis_unbekannt"),
                }
                for r in price_unknown_by_deck[commander]
            ],
        }
        for commander in CONTEXT_COMMANDERS
    }
    preserved_bytes = (json.dumps(preserved_index, indent=2, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
    preserved_sha = _sha256_bytes(preserved_bytes)
    _atomic_write_text(out_dir / "preserved_records_index.json", preserved_bytes.decode("utf-8"))
    manifest_hashes.append(f"{preserved_sha}  preserved_records_index.json")

    total_first = sum(int(c["first_read_queued"]) for c in commanders_meta.values())
    total_second = sum(int(c["second_read_queued"]) for c in commanders_meta.values())
    total_scaling = sum(int(c["scaling_enrichment_queued"]) for c in commanders_meta.values())
    total_raw_slots = sum(
        int(c["raw_unrated_in_relevant"]) + int(c["raw_single_in_relevant"])
        for c in commanders_meta.values()
    )
    reduction_pct = round((1.0 - (total_raw_slots / LEGACY_18_CONTEXT_ITEM_COUNT)) * 100.0, 1)

    queue_manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": _utc_now_iso(),
        "batch_size": batch_size,
        "anchor_players": ANCHOR_PLAYERS,
        "supported_players": list(SUPPORTED_PLAYERS),
        "focus_players": list(FOCUS_PLAYERS),
        "bracket_scoring_removed": True,
        "scaling_model": "integrated_4_8p_with_6p_anchor_no_brackets",
        "qualification_lock": {
            "unlocked": False,
            "required_clearance": list(REQUIRED_CLEARANCE_FIELDS),
            "option_l3_unlocks_nonland_only": True,
            "note": (
                "Fail-closed: no mass dispatch until external two-family custody and qualification "
                "clear. Option L3 nonland_only_l3 unlocks nonland lane only while land_lane stays locked."
            ),
        },
        "global_quarantine_ids": sorted(quarantine_ids),
        "commanders": commanders_meta,
        "total_commanders": len(commanders_meta),
        "total_batches": len(batch_registry),
        "total_first_read_items": total_first,
        "total_second_read_items": total_second,
        "total_scaling_enrichment_items": total_scaling,
        "total_rating_slots_queued": total_first + total_second,
        "total_rating_slots_raw_in_relevant": total_raw_slots,
        "legacy_18_context_rating_slots": LEGACY_18_CONTEXT_ITEM_COUNT,
        "effort_reduction_vs_legacy_pct": reduction_pct,
        "total_queued_items": sum(b["card_count"] for b in batch_registry),
        "batches": batch_registry,
    }
    manifest_bytes = (json.dumps(queue_manifest, indent=2, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
    manifest_sha = _sha256_bytes(manifest_bytes)
    _atomic_write_text(out_dir / "queue_manifest.json", manifest_bytes.decode("utf-8"))
    manifest_hashes.append(f"{manifest_sha}  queue_manifest.json")

    _atomic_write_text(out_dir / "MANIFEST.sha256", "\n".join(sorted(manifest_hashes)) + "\n")
    return queue_manifest


def _utc_now_iso() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat()


def verify_queue(queue_dir: Path) -> dict[str, Any]:
    """Verify SHA-256 seals, bracket freedom, quarantine disjointness, blindness, and conservation."""
    manifest_path = queue_dir / "queue_manifest.json"
    sums_path = queue_dir / "MANIFEST.sha256"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unexpected queue schema_version: {manifest.get('schema_version')!r}")
    if manifest.get("bracket_scoring_removed") is not True:
        raise ValueError("bracket_scoring_removed must be strictly True")
    if (bad_key := _contains_bracket_key(manifest)) is not None:
        raise ValueError(f"forbidden bracket key in queue_manifest: {bad_key}")

    quarantine_ids = set(manifest["global_quarantine_ids"])

    recorded_sums: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        digest, rel = raw.split("  ", 1)
        recorded_sums[rel] = digest

    for required_rel in ("queue_manifest.json", "preserved_records_index.json"):
        if required_rel not in recorded_sums:
            raise ValueError(f"missing required sealed index in MANIFEST.sha256: {required_rel}")

    for rel, expected_digest in recorded_sums.items():
        target = queue_dir / rel
        if not target.is_file():
            raise ValueError(f"missing sealed queue file: {rel}")
        actual = _sha256_file(target)
        if actual != expected_digest:
            raise ValueError(f"sha256 mismatch for {rel}: {actual} != {expected_digest}")

    batches_by_cmd: dict[str, list[dict[str, Any]]] = {}
    for entry in manifest["batches"]:
        rel = entry["path"]
        if rel not in recorded_sums:
            raise ValueError(f"unsealed batch file: {rel}")
        payload = json.loads((queue_dir / rel).read_text(encoding="utf-8"))
        if payload.get("bracket_scoring_removed") is not True:
            raise ValueError(f"bracket_scoring_removed missing in {rel}")
        if (bad_batch_key := _contains_bracket_key(payload)) is not None:
            raise ValueError(f"forbidden bracket key {bad_batch_key!r} in {rel}")
        if (
            payload["card_count"] != len(payload["items"])
            or payload["card_count"] != entry["card_count"]
        ):
            raise ValueError(f"card_count mismatch in {rel}")
        if not payload.get("blind_redacted"):
            raise ValueError(f"batch missing blind_redacted marker: {rel}")
        for item in payload["items"]:
            oid = item["oracle_id"]
            if oid in quarantine_ids:
                raise ValueError(f"quarantine leak {oid} in batch {rel}")
            if (
                "h_working" in item
                or "price_cents" in item
                or "ownership_status" in item
                or _contains_bracket_key(item) is not None
            ):
                raise ValueError(f"unredacted or forbidden field in blind batch {rel}")
        batches_by_cmd.setdefault(str(entry["commander"]), []).append(payload)

    for commander, cmd_meta in manifest["commanders"].items():
        seen_rating_oids: set[str] = set()
        seen_scaling_oids: set[str] = set()
        counted_second = 0
        counted_first = 0
        counted_scaling = 0
        for batch in batches_by_cmd.get(commander, []):
            phase = batch["phase"]
            for item in batch["items"]:
                oid = item["oracle_id"]
                if phase == "scaling_enrichment":
                    if oid in seen_scaling_oids:
                        raise ValueError(
                            f"duplicate scaling_enrichment oracle_id {oid} in {commander}"
                        )
                    seen_scaling_oids.add(oid)
                    counted_scaling += 1
                else:
                    if oid in seen_rating_oids:
                        raise ValueError(f"duplicate oracle_id {oid} across batches in {commander}")
                    seen_rating_oids.add(oid)
                    if phase == "second_read":
                        counted_second += 1
                    elif phase == "first_read":
                        counted_first += 1
                    else:
                        raise ValueError(f"unexpected phase {phase!r} in {commander}")
        if seen_rating_oids & seen_scaling_oids:
            raise ValueError(f"scaling_enrichment overlaps rating batches in {commander}")
        if (
            counted_second != cmd_meta["second_read_queued"]
            or counted_first != cmd_meta["first_read_queued"]
        ):
            raise ValueError(f"batch item sum mismatch in {commander}")
        if counted_scaling != cmd_meta["scaling_enrichment_queued"]:
            raise ValueError(f"scaling_enrichment sum mismatch in {commander}")
        total = (
            cmd_meta["preserved_reviewed"]
            + cmd_meta["manual_hold"]
            + cmd_meta["qualification_quarantine_in_relevant"]
            + counted_second
            + counted_first
        )
        if total != cmd_meta["relevant_total"]:
            raise ValueError(
                f"conservation failed for {commander}: {total} != {cmd_meta['relevant_total']}"
            )

    return {
        "verified": True,
        "schema_version": manifest["schema_version"],
        "total_commanders": manifest["total_commanders"],
        "total_batches": manifest["total_batches"],
        "total_first_read_items": manifest["total_first_read_items"],
        "total_second_read_items": manifest["total_second_read_items"],
        "total_scaling_enrichment_items": manifest["total_scaling_enrichment_items"],
        "total_rating_slots_queued": manifest["total_rating_slots_queued"],
        "total_queued_items": manifest["total_queued_items"],
        "effort_reduction_vs_legacy_pct": manifest["effort_reduction_vs_legacy_pct"],
        "sealed_files": len(recorded_sums),
    }


def _loads_strict_json_object(raw_text: str) -> dict[str, Any]:
    def _reject_nan(val: str) -> Any:
        raise ValueError(f"non-finite JSON constant: {val}")

    parsed = json.loads(raw_text, parse_constant=_reject_nan)
    if not isinstance(parsed, dict):
        raise QualificationBlockedError("qualification clearance must be a JSON object")
    for value in parsed.values():
        if isinstance(value, float) and not math.isfinite(value):
            raise QualificationBlockedError("non-finite value in clearance")
    return parsed


def verify_clearance(
    clearance_path: Path,
    expected_sha256: str | None = None,
    *,
    required_lane: Literal["nonland", "land_lane"] = "nonland",
    commander: str | None = None,
) -> dict[str, Any]:
    """Fail-closed qualification clearance gate supporting full clearance and Option L3."""
    if not clearance_path.is_file():
        raise QualificationBlockedError(
            f"qualification clearance missing: {clearance_path} (dispatch blocked)"
        )
    actual_sha = _sha256_file(clearance_path)
    if expected_sha256 is not None and actual_sha != expected_sha256:
        raise QualificationBlockedError(
            f"qualification clearance sha256 mismatch: {actual_sha} != {expected_sha256}"
        )
    try:
        data = _loads_strict_json_object(clearance_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise QualificationBlockedError(f"invalid clearance JSON: {exc}") from exc

    if (bad_key := _contains_bracket_key(data)) is not None:
        raise QualificationBlockedError(f"forbidden bracket key in clearance: {bad_key}")

    # Full cpl.rating_release_receipt.v1 clearance support
    if data.get("schema") == rating_release_gate.RECEIPT_SCHEMA:
        target_deck = commander or str(data.get("deck") or "")
        if target_deck not in CONTEXT_COMMANDERS:
            raise QualificationBlockedError(f"invalid commander in receipt: {target_deck!r}")
        gate_eval = rating_release_gate.evaluate_release_gate(
            target_deck, ANCHOR_PLAYERS, receipt=data
        )
        if gate_eval.get("nonland_sf_tiers_enabled") is not True:
            raise QualificationBlockedError(
                f"release receipt blocked for {target_deck}: {gate_eval.get('blocking_gates')}"
            )
        if required_lane == "land_lane" and gate_eval.get("land_sf_tiers_enabled") is not True:
            raise QualificationBlockedError(
                f"land_lane locked for {target_deck}: land qualification is not PASS"
            )
        return dict(data)

    # Direct attestation clearance object support
    for field_name in ("first_read_2108", "option_a_followup_2108"):
        if data.get(field_name) != "PASS":
            raise QualificationBlockedError(
                f"qualification gate {field_name!r} is {data.get(field_name)!r}, not 'PASS'"
            )
    if data.get("operative_isolation") != "VERIFIED_TWO_FAMILIES":
        raise QualificationBlockedError(
            f"operative_isolation is {data.get('operative_isolation')!r}, not 'VERIFIED_TWO_FAMILIES'"
        )
    if data.get("custodian_verified") is not True:
        raise QualificationBlockedError("custodian_verified must be strictly True")

    if commander is not None:
        att_cmd = data.get("commander")
        if att_cmd is not None and att_cmd != commander:
            raise QualificationBlockedError(
                f"clearance commander {att_cmd!r} does not match {commander!r}"
            )
        if required_lane == "land_lane":
            land_cmd = data.get("land_evidence_commander")
            if land_cmd is not None and land_cmd != commander:
                raise QualificationBlockedError(
                    f"land_lane evidence is bound to {land_cmd!r}, not {commander!r}"
                )

    land_status = data.get("land_qualification")
    if land_status == "PASS":
        return dict(data)

    is_valid_l3 = (
        data.get("qualification_scope") == rating_release_gate.SCOPE_NONLAND_L3
        and isinstance(data.get("owner_l3_decision_ref"), str)
        and bool(str(data.get("owner_l3_decision_ref")).strip())
        and data.get("land_lane_hold") is True
    )
    if is_valid_l3:
        if required_lane == "land_lane":
            raise QualificationBlockedError(
                f"land_lane locked under Option L3: land_qualification is {land_status!r}"
            )
        return dict(data)

    raise QualificationBlockedError(
        f"qualification gate 'land_qualification' is {land_status!r}, not 'PASS'"
    )


def _update_manifest_digests(
    queue_dir: Path,
    manifest: Mapping[str, Any],
    updated_digests: Mapping[str, str],
) -> None:
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    _atomic_write_text(queue_dir / "queue_manifest.json", manifest_bytes.decode("utf-8"))
    all_updates = dict(updated_digests)
    all_updates["queue_manifest.json"] = _sha256_bytes(manifest_bytes)
    sums_path = queue_dir / "MANIFEST.sha256"
    entries: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        digest, rel = raw.split("  ", 1)
        entries[rel] = digest
    entries.update(all_updates)
    _atomic_write_text(
        sums_path,
        "\n".join(f"{digest}  {rel}" for rel, digest in sorted(entries.items())) + "\n",
    )


def _verify_sealed_indexes_before_mutation(queue_dir: Path) -> dict[str, str]:
    sums_path = queue_dir / "MANIFEST.sha256"
    if not sums_path.is_file():
        raise ValueError(f"missing MANIFEST.sha256 in {queue_dir}")
    recorded: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        digest, rel = raw.split("  ", 1)
        recorded[rel] = digest
    for required_rel in ("queue_manifest.json", "preserved_records_index.json"):
        expected = recorded.get(required_rel)
        if expected is None:
            raise ValueError(f"missing required sealed index in MANIFEST.sha256: {required_rel}")
        target = queue_dir / required_rel
        if not target.is_file():
            raise ValueError(f"missing sealed index file: {required_rel}")
        actual = _sha256_file(target)
        if actual != expected:
            raise ValueError(f"sha256 mismatch for {required_rel}: {actual} != {expected}")
    return recorded


def dispatch_batch(
    queue_dir: Path,
    batch_id: str,
    *,
    clearance_path: Path,
    expected_clearance_sha256: str | None = None,
) -> dict[str, Any]:
    """Dispatch one sealed blind batch ONLY after verified qualification clearance."""
    recorded = _verify_sealed_indexes_before_mutation(queue_dir)
    manifest = json.loads((queue_dir / "queue_manifest.json").read_text(encoding="utf-8"))
    matches = [entry for entry in manifest["batches"] if entry["batch_id"] == batch_id]
    if len(matches) != 1:
        raise ValueError(f"unknown batch_id: {batch_id}")
    entry = matches[0]
    required_lane: Literal["nonland", "land_lane"] = (
        "land_lane" if entry.get("lane") == "land_lane" else "nonland"
    )
    verify_clearance(
        clearance_path,
        expected_sha256=expected_clearance_sha256,
        required_lane=required_lane,
        commander=str(entry.get("commander") or ""),
    )

    rel = entry["path"]
    batch_path = queue_dir / rel
    actual_batch_sha = _sha256_file(batch_path)
    if recorded.get(rel) != actual_batch_sha or actual_batch_sha != entry["sha256"]:
        raise ValueError(f"batch digest mismatch before dispatch: {batch_id}")
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    if (
        entry.get("status") != "blocked_qualification"
        or batch.get("status") != "blocked_qualification"
    ):
        raise ValueError(
            f"invalid status transition for dispatch_batch {batch_id}: "
            f"entry={entry.get('status')!r}, batch={batch.get('status')!r}"
        )
    batch["status"] = "dispatched"
    entry["status"] = "dispatched"
    raw_batch = json.dumps(batch, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(batch_path, raw_batch)
    batch_digest = _sha256_bytes(raw_batch.encode("utf-8"))
    entry["sha256"] = batch_digest
    _update_manifest_digests(queue_dir, manifest, {rel: batch_digest})
    return {"batch_id": batch_id, "status": "dispatched", "card_count": batch["card_count"]}


def record_batch_completion(
    queue_dir: Path,
    batch_id: str,
    *,
    clearance_path: Path,
    result_sha256: str,
    expected_clearance_sha256: str | None = None,
) -> dict[str, Any]:
    """Record completion of a dispatched batch with result digest; requires clearance."""
    if not re.fullmatch(r"[0-9a-f]{64}", result_sha256):
        raise ValueError(f"invalid sha256 digest: {result_sha256!r}")
    recorded = _verify_sealed_indexes_before_mutation(queue_dir)
    manifest = json.loads((queue_dir / "queue_manifest.json").read_text(encoding="utf-8"))
    matches = [entry for entry in manifest["batches"] if entry["batch_id"] == batch_id]
    if len(matches) != 1:
        raise ValueError(f"unknown batch_id: {batch_id}")
    entry = matches[0]
    required_lane: Literal["nonland", "land_lane"] = (
        "land_lane" if entry.get("lane") == "land_lane" else "nonland"
    )
    verify_clearance(
        clearance_path,
        expected_sha256=expected_clearance_sha256,
        required_lane=required_lane,
        commander=str(entry.get("commander") or ""),
    )

    rel = entry["path"]
    batch_path = queue_dir / rel
    actual_batch_sha = _sha256_file(batch_path)
    if recorded.get(rel) != actual_batch_sha or actual_batch_sha != entry["sha256"]:
        raise ValueError(f"batch digest mismatch before recording: {batch_id}")
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    if entry.get("status") != "dispatched" or batch.get("status") != "dispatched":
        raise ValueError(
            f"invalid status transition for record_batch_completion {batch_id}: "
            f"entry={entry.get('status')!r}, batch={batch.get('status')!r}"
        )
    batch["status"] = "completed"
    batch["result_sha256"] = result_sha256
    entry["status"] = "completed"
    entry["result_sha256"] = result_sha256
    raw_batch = json.dumps(batch, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(batch_path, raw_batch)
    batch_digest = _sha256_bytes(raw_batch.encode("utf-8"))
    entry["sha256"] = batch_digest
    _update_manifest_digests(queue_dir, manifest, {rel: batch_digest})
    return {"batch_id": batch_id, "status": "completed", "result_sha256": result_sha256}


def status_summary(queue_dir: Path) -> dict[str, Any]:
    manifest = json.loads((queue_dir / "queue_manifest.json").read_text(encoding="utf-8"))
    by_status = Counter(entry["status"] for entry in manifest["batches"])
    return {
        "schema_version": manifest["schema_version"],
        "anchor_players": manifest["anchor_players"],
        "supported_players": manifest["supported_players"],
        "bracket_scoring_removed": manifest["bracket_scoring_removed"],
        "total_commanders": manifest["total_commanders"],
        "total_batches": manifest["total_batches"],
        "total_first_read_items": manifest["total_first_read_items"],
        "total_second_read_items": manifest["total_second_read_items"],
        "total_scaling_enrichment_items": manifest["total_scaling_enrichment_items"],
        "total_rating_slots_queued": manifest["total_rating_slots_queued"],
        "total_queued_items": manifest["total_queued_items"],
        "effort_reduction_vs_legacy_pct": manifest["effort_reduction_vs_legacy_pct"],
        "batch_status_counts": dict(sorted(by_status.items())),
        "qualification_unlocked": manifest["qualification_lock"]["unlocked"],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build")
    p_build.add_argument("--pool-dir", type=Path, required=True)
    p_build.add_argument("--out-dir", type=Path, required=True)
    p_build.add_argument("--batch-size", type=int, default=100)
    p_build.add_argument("--calibration-dir", type=Path, default=DEFAULT_CALIBRATION_DIR)

    p_status = sub.add_parser("status")
    p_status.add_argument("--queue-dir", type=Path, required=True)

    p_verify = sub.add_parser("verify")
    p_verify.add_argument("--queue-dir", type=Path, required=True)

    p_dispatch = sub.add_parser("dispatch")
    p_dispatch.add_argument("--queue-dir", type=Path, required=True)
    p_dispatch.add_argument("--batch-id", required=True)
    p_dispatch.add_argument("--clearance", type=Path, required=True)
    p_dispatch.add_argument("--clearance-sha256", default=None)

    p_record = sub.add_parser("record")
    p_record.add_argument("--queue-dir", type=Path, required=True)
    p_record.add_argument("--batch-id", required=True)
    p_record.add_argument("--clearance", type=Path, required=True)
    p_record.add_argument("--result-sha256", required=True)
    p_record.add_argument("--clearance-sha256", default=None)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "build":
        manifest = build_queue(
            pool_dir=args.pool_dir,
            out_dir=args.out_dir,
            batch_size=args.batch_size,
            calibration_dir=args.calibration_dir,
        )
        print(
            json.dumps(
                {
                    "schema_version": manifest["schema_version"],
                    "total_commanders": manifest["total_commanders"],
                    "total_batches": manifest["total_batches"],
                    "total_first_read_items": manifest["total_first_read_items"],
                    "total_second_read_items": manifest["total_second_read_items"],
                    "total_scaling_enrichment_items": manifest["total_scaling_enrichment_items"],
                    "total_rating_slots_queued": manifest["total_rating_slots_queued"],
                    "effort_reduction_vs_legacy_pct": manifest["effort_reduction_vs_legacy_pct"],
                    "total_queued_items": manifest["total_queued_items"],
                },
                indent=2,
            )
        )
        return 0
    if args.cmd == "status":
        print(json.dumps(status_summary(args.queue_dir), indent=2))
        return 0
    if args.cmd == "verify":
        print(json.dumps(verify_queue(args.queue_dir), indent=2))
        return 0
    if args.cmd == "dispatch":
        res = dispatch_batch(
            args.queue_dir,
            args.batch_id,
            clearance_path=args.clearance,
            expected_clearance_sha256=args.clearance_sha256,
        )
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "record":
        res = record_batch_completion(
            args.queue_dir,
            args.batch_id,
            clearance_path=args.clearance,
            result_sha256=args.result_sha256,
            expected_clearance_sha256=args.clearance_sha256,
        )
        print(json.dumps(res, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
