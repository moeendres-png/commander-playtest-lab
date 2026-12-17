"""Persistent, SHA-256-sealed 18-context rating batch queue with fail-closed qualification lock."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from commander_lab.studio import card_assessments

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CALIBRATION_DIR = REPO_ROOT / "data" / "research" / "tam_land_calibration_20261214"

CONTEXT_COMMANDERS: tuple[Literal["chulane", "tam"], ...] = ("chulane", "tam")
CONTEXT_BRACKETS: tuple[Literal[3, 4, 5], ...] = (3, 4, 5)
CONTEXT_SEATS: tuple[Literal[6, 7, 8], ...] = (6, 7, 8)
REQUIRED_CLEARANCE_FIELDS = (
    "first_read_2108",
    "option_a_followup_2108",
    "land_qualification",
    "operative_isolation",
    "custodian_verified",
)


def _normalize_card_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = ascii_folded.replace('""', '"').replace(" // ", " / ")
    return " ".join(cleaned.casefold().split())


def _extract_calibration_names(payload: object, out: set[str]) -> None:
    if isinstance(payload, Mapping):
        roster = payload.get("roster_names_sorted")
        if isinstance(roster, list):
            for entry in roster:
                if isinstance(entry, str) and entry:
                    out.add(entry)
        cases = payload.get("cases")
        if isinstance(cases, list):
            for case in cases:
                if isinstance(case, Mapping):
                    cname = case.get("name")
                    if isinstance(cname, str) and cname:
                        out.add(cname)
        for val in payload.values():
            if isinstance(val, (Mapping, list)):
                _extract_calibration_names(val, out)
    elif isinstance(payload, list):
        for item in payload:
            _extract_calibration_names(item, out)


class QualificationBlockedError(RuntimeError):
    """Raised when scale dispatch or recording is attempted before qualification clears."""


@dataclass(frozen=True, slots=True)
class QueueContextKey:
    commander: Literal["chulane", "tam"]
    players: Literal[6, 7, 8]
    bracket: Literal[3, 4, 5]

    @property
    def slug(self) -> str:
        return f"{self.commander}_{self.players}p_b{self.bracket}"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _iter_jsonl_dicts(path: Path) -> Iterable[Mapping[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            raw = line.strip()
            if raw:
                obj = json.loads(raw)
                if isinstance(obj, Mapping):
                    yield obj


def _is_land_lane_row(row: Mapping[str, Any]) -> bool:
    type_line = str(row.get("type_line") or "")
    front = type_line.split("//", 1)[0]
    return "Land" in front


def _blind_item_from_row(
    row: Mapping[str, Any],
    *,
    ctx: QueueContextKey,
    phase: Literal["first_read", "second_read"],
    lane: Literal["nonland", "land_lane"],
) -> dict[str, Any]:
    """Minimal blind packet row: zero prices, zero working H, zero ownership."""
    return {
        "oracle_id": str(row["oracle_id"]),
        "name": str(row["name"]),
        "type_line": str(row.get("type_line") or ""),
        "layout": str(row.get("layout") or ""),
        "color_identity": str(row.get("color_identity") or ""),
        "commander": ctx.commander,
        "players": ctx.players,
        "bracket": ctx.bracket,
        "phase": phase,
        "lane": lane,
        "blind_redacted": True,
    }


def _chunk_items(items: Sequence[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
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
    """Build deterministic, SHA-256-sealed 18-context batch queue from PR #2447 outputs."""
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

    contexts_meta: dict[str, Any] = {}
    batch_registry: list[dict[str, Any]] = []
    manifest_hashes: list[str] = []

    for commander in CONTEXT_COMMANDERS:
        deck_rel_rows = relevant_by_deck[commander]
        deck_over_rows = over_budget_by_deck[commander]
        deck_unk_rows = price_unknown_by_deck[commander]

        over_preserved = [
            {
                "oracle_id": str(r["oracle_id"]),
                "name": str(r["name"]),
                "rating_status": str(r.get("rating_status") or "unknown"),
                "rating_source": str(r.get("rating_source") or "unknown"),
                "finder_status": str(r.get("finder_status") or "nicht_im_finder"),
            }
            for r in deck_over_rows
        ]
        unk_holds = [
            {
                "oracle_id": str(r["oracle_id"]),
                "name": str(r["name"]),
                "has_rating": bool(r.get("has_rating")),
            }
            for r in deck_unk_rows
        ]

        for bracket in CONTEXT_BRACKETS:
            for players in CONTEXT_SEATS:
                ctx = QueueContextKey(commander=commander, players=players, bracket=bracket)
                is_6p_b3 = players == 6 and bracket == 3
                priority_tier = 1 if is_6p_b3 else (2 if bracket == 3 else 3)

                preserved_reviewed_ids: list[str] = []
                manual_hold_ids: list[str] = []
                quarantine_rel_ids: list[str] = []
                buckets: dict[
                    tuple[Literal["second_read", "first_read"], Literal["nonland", "land_lane"]],
                    list[dict[str, Any]],
                ] = {
                    ("second_read", "nonland"): [],
                    ("second_read", "land_lane"): [],
                    ("first_read", "nonland"): [],
                    ("first_read", "land_lane"): [],
                }

                for row in deck_rel_rows:
                    oid = str(row["oracle_id"])
                    lane: Literal["nonland", "land_lane"] = (
                        "land_lane" if _is_land_lane_row(row) else "nonland"
                    )
                    if not is_6p_b3:
                        # Strict context isolation: 6P/B3 H is never copied into B4/B5 or 7P/8P.
                        if oid in quarantine_ids:
                            quarantine_rel_ids.append(oid)
                        else:
                            buckets[("first_read", lane)].append(
                                _blind_item_from_row(row, ctx=ctx, phase="first_read", lane=lane)
                            )
                        continue

                    status = str(row.get("rating_status") or "unrated")
                    if status == "reviewed":
                        preserved_reviewed_ids.append(oid)
                    elif status == "hold":
                        manual_hold_ids.append(oid)
                    elif status == "single":
                        if oid in quarantine_ids:
                            quarantine_rel_ids.append(oid)
                        else:
                            buckets[("second_read", lane)].append(
                                _blind_item_from_row(row, ctx=ctx, phase="second_read", lane=lane)
                            )
                    elif status == "unrated":
                        if oid in quarantine_ids:
                            quarantine_rel_ids.append(oid)
                        else:
                            buckets[("first_read", lane)].append(
                                _blind_item_from_row(row, ctx=ctx, phase="first_read", lane=lane)
                            )
                    else:
                        raise ValueError(f"unexpected rating_status {status!r} for {oid}")

                ctx_batch_ids: list[str] = []
                ctx_queued_counts: Counter[str] = Counter()

                for phase_key in ("second_read", "first_read"):
                    phase_lit: Literal["second_read", "first_read"] = (
                        "second_read" if phase_key == "second_read" else "first_read"
                    )
                    for lane_key in ("nonland", "land_lane"):
                        lane_lit: Literal["nonland", "land_lane"] = (
                            "land_lane" if lane_key == "land_lane" else "nonland"
                        )
                        chunk_list = _chunk_items(buckets[(phase_lit, lane_lit)], batch_size)
                        for idx, chunk in enumerate(chunk_list, start=1):
                            batch_id = f"{ctx.slug}__{phase_lit}__{lane_lit}__{idx:03d}"
                            rel_batch_path = Path("batches") / ctx.slug / f"{batch_id}.json"
                            payload = {
                                "batch_id": batch_id,
                                "commander": commander,
                                "players": players,
                                "bracket": bracket,
                                "priority_tier": priority_tier,
                                "phase": phase_lit,
                                "lane": lane_lit,
                                "status": "blocked_qualification",
                                "blind_redacted": True,
                                "prior_context_transfer_allowed": False,
                                "card_count": len(chunk),
                                "oracle_ids": [item["oracle_id"] for item in chunk],
                                "items": chunk,
                            }
                            raw_bytes = (
                                json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
                            ).encode("utf-8")
                            digest = _sha256_bytes(raw_bytes)
                            _atomic_write_text(out_dir / rel_batch_path, raw_bytes.decode("utf-8"))
                            manifest_hashes.append(f"{digest}  {rel_batch_path.as_posix()}")
                            ctx_batch_ids.append(batch_id)
                            ctx_queued_counts[f"{phase_lit}_total"] += len(chunk)
                            ctx_queued_counts[f"{phase_lit}_{lane_lit}"] += len(chunk)
                            batch_registry.append(
                                {
                                    "batch_id": batch_id,
                                    "path": rel_batch_path.as_posix(),
                                    "sha256": digest,
                                    "commander": commander,
                                    "players": players,
                                    "bracket": bracket,
                                    "priority_tier": priority_tier,
                                    "phase": phase_lit,
                                    "lane": lane_lit,
                                    "status": "blocked_qualification",
                                    "card_count": len(chunk),
                                }
                            )

                queued_second = ctx_queued_counts["second_read_total"]
                queued_first = ctx_queued_counts["first_read_total"]
                conserved_relevant = (
                    len(preserved_reviewed_ids)
                    + len(manual_hold_ids)
                    + len(quarantine_rel_ids)
                    + queued_second
                    + queued_first
                )
                if conserved_relevant != len(deck_rel_rows):
                    raise ValueError(
                        f"conservation mismatch in {ctx.slug}: {conserved_relevant} != {len(deck_rel_rows)}"
                    )

                contexts_meta[ctx.slug] = {
                    "commander": commander,
                    "players": players,
                    "bracket": bracket,
                    "priority_tier": priority_tier,
                    "prior_context_transfer_allowed": False,
                    "relevant_total": len(deck_rel_rows),
                    "preserved_reviewed": len(preserved_reviewed_ids),
                    "manual_hold": len(manual_hold_ids),
                    "manual_hold_ids": manual_hold_ids,
                    "qualification_quarantine_in_relevant": len(quarantine_rel_ids),
                    "qualification_quarantine_ids": sorted(quarantine_rel_ids),
                    "second_read_queued": queued_second,
                    "second_read_nonland": ctx_queued_counts["second_read_nonland"],
                    "second_read_land_lane": ctx_queued_counts["second_read_land_lane"],
                    "first_read_queued": queued_first,
                    "first_read_nonland": ctx_queued_counts["first_read_nonland"],
                    "first_read_land_lane": ctx_queued_counts["first_read_land_lane"],
                    "over_budget_preserved_count": len(over_preserved),
                    "price_unknown_hold_count": len(unk_holds),
                    "batch_count": len(ctx_batch_ids),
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

    queue_manifest = {
        "schema_version": "cpl-2108-batch-queue-v1",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "batch_size": batch_size,
        "qualification_lock": {
            "unlocked": False,
            "required_clearance": list(REQUIRED_CLEARANCE_FIELDS),
            "note": "Fail-closed: no mass scale dispatch until external two-family custody + qualification gates PASS.",
        },
        "global_quarantine_ids": sorted(quarantine_ids),
        "contexts": contexts_meta,
        "total_contexts": len(contexts_meta),
        "total_batches": len(batch_registry),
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


def verify_queue(queue_dir: Path) -> dict[str, Any]:
    """Verify SHA-256 seals, quarantine disjointness, blindness, and 100% conservation."""
    manifest_path = queue_dir / "queue_manifest.json"
    sums_path = queue_dir / "MANIFEST.sha256"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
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

    batches_by_ctx: dict[str, list[dict[str, Any]]] = {}
    for entry in manifest["batches"]:
        rel = entry["path"]
        if rel not in recorded_sums:
            raise ValueError(f"unsealed batch file: {rel}")
        payload = json.loads((queue_dir / rel).read_text(encoding="utf-8"))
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
            if "h_working" in item or "price_cents" in item or "ownership_status" in item:
                raise ValueError(f"unredacted field in blind batch {rel}")
        batches_by_ctx.setdefault(
            f"{entry['commander']}_{entry['players']}p_b{entry['bracket']}", []
        ).append(payload)

    for slug, ctx in manifest["contexts"].items():
        seen_oids: set[str] = set()
        counted_second = 0
        counted_first = 0
        for batch in batches_by_ctx.get(slug, []):
            for item in batch["items"]:
                oid = item["oracle_id"]
                if oid in seen_oids:
                    raise ValueError(f"duplicate oracle_id {oid} across batches in {slug}")
                seen_oids.add(oid)
                if batch["phase"] == "second_read":
                    counted_second += 1
                else:
                    counted_first += 1
        if counted_second != ctx["second_read_queued"] or counted_first != ctx["first_read_queued"]:
            raise ValueError(f"batch item sum mismatch in {slug}")
        total = (
            ctx["preserved_reviewed"]
            + ctx["manual_hold"]
            + ctx["qualification_quarantine_in_relevant"]
            + counted_second
            + counted_first
        )
        if total != ctx["relevant_total"]:
            raise ValueError(
                f"context conservation failed for {slug}: {total} != {ctx['relevant_total']}"
            )

    return {
        "verified": True,
        "total_contexts": manifest["total_contexts"],
        "total_batches": manifest["total_batches"],
        "total_queued_items": manifest["total_queued_items"],
        "sealed_files": len(recorded_sums),
    }


def verify_clearance(clearance_path: Path, expected_sha256: str | None = None) -> dict[str, Any]:
    """Fail-closed qualification clearance gate."""
    if not clearance_path.is_file():
        raise QualificationBlockedError(
            f"qualification clearance missing: {clearance_path} (dispatch blocked)"
        )
    actual_sha = _sha256_file(clearance_path)
    if expected_sha256 is not None and actual_sha != expected_sha256:
        raise QualificationBlockedError(
            f"qualification clearance sha256 mismatch: {actual_sha} != {expected_sha256}"
        )
    data = json.loads(clearance_path.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise QualificationBlockedError("qualification clearance must be a JSON object")
    for field_name in (
        "first_read_2108",
        "option_a_followup_2108",
        "land_qualification",
    ):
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
    return dict(data)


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
    verify_clearance(clearance_path, expected_sha256=expected_clearance_sha256)
    recorded = _verify_sealed_indexes_before_mutation(queue_dir)
    manifest = json.loads((queue_dir / "queue_manifest.json").read_text(encoding="utf-8"))
    matches = [entry for entry in manifest["batches"] if entry["batch_id"] == batch_id]
    if len(matches) != 1:
        raise ValueError(f"unknown batch_id: {batch_id}")
    entry = matches[0]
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
    verify_clearance(clearance_path, expected_sha256=expected_clearance_sha256)
    if not re.fullmatch(r"[0-9a-f]{64}", result_sha256):
        raise ValueError(f"invalid sha256 digest: {result_sha256!r}")
    recorded = _verify_sealed_indexes_before_mutation(queue_dir)
    manifest = json.loads((queue_dir / "queue_manifest.json").read_text(encoding="utf-8"))
    matches = [entry for entry in manifest["batches"] if entry["batch_id"] == batch_id]
    if len(matches) != 1:
        raise ValueError(f"unknown batch_id: {batch_id}")
    entry = matches[0]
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
        "qualification_unlocked": manifest["qualification_lock"]["unlocked"],
        "total_contexts": manifest["total_contexts"],
        "total_batches": manifest["total_batches"],
        "total_queued_items": manifest["total_queued_items"],
        "batch_status_counts": dict(by_status),
        "contexts": manifest["contexts"],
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
        res = build_queue(
            pool_dir=args.pool_dir,
            out_dir=args.out_dir,
            batch_size=args.batch_size,
            calibration_dir=args.calibration_dir,
        )
        print(
            json.dumps(
                {
                    "total_contexts": res["total_contexts"],
                    "total_batches": res["total_batches"],
                    "total_queued_items": res["total_queued_items"],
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
        try:
            res = dispatch_batch(
                args.queue_dir,
                args.batch_id,
                clearance_path=args.clearance,
                expected_clearance_sha256=args.clearance_sha256,
            )
        except QualificationBlockedError as exc:
            print(json.dumps({"error": "QUALIFICATION_LOCKED", "detail": str(exc)}))
            return 2
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "record":
        try:
            res = record_batch_completion(
                args.queue_dir,
                args.batch_id,
                clearance_path=args.clearance,
                result_sha256=args.result_sha256,
                expected_clearance_sha256=args.clearance_sha256,
            )
        except QualificationBlockedError as exc:
            print(json.dumps({"error": "QUALIFICATION_LOCKED", "detail": str(exc)}))
            return 2
        print(json.dumps(res, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
