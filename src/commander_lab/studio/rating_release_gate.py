"""Fail-closed qualification gate and H-only S-F tierlist / production-import guard (#2108).

No live S-F tier or production rating import is ever activated unless all qualification gates
(two independent model families, operative rater isolation, verified external custodian,
48-case nonland first read, 48-case follow-up QA, and fresh land calibration) carry a matching
signed receipt with PASS status. UNKNOWN and NOT_RUN are never PASS.

H alone determines the S-F tierlist. Deck-fit, usage, price, ownership, and simulation remain
strictly separate and never enter H or tier assignment.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final, Literal
from uuid import UUID

SUPPORTED_DECKS: Final[tuple[Literal["chulane", "tam"], ...]] = ("chulane", "tam")
SUPPORTED_PLAYERS: Final[tuple[int, ...]] = (6, 7, 8)
SUPPORTED_BRACKETS: Final[tuple[int, ...]] = (3, 4, 5)

SF_BANDS: Final[tuple[tuple[int, int, str], ...]] = (
    (90, 100, "S"),
    (75, 85, "A"),
    (60, 70, "B"),
    (45, 55, "C"),
    (25, 40, "D"),
    (0, 20, "F"),
)

CARPET_OF_FLOWERS_OID: Final = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412"
RECEIPT_SCHEMA: Final = "cpl.rating_release_receipt.v1"
IMPORT_SCHEMA: Final = "cpl.qualified_rating_import.v1"

REQUIRED_GATES: Final[tuple[str, ...]] = (
    "two_independent_model_families",
    "operative_rater_isolation",
    "external_custodian_verified",
    "first_read_2108",
    "option_a_followup_2108",
    "fresh_land_panels_qualified",
    "carpet_of_flowers_hold_preserved",
    "no_fabricated_values",
)

FORBIDDEN_MIXED_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "usage_weight",
        "deck_fit_weight",
        "price_weight",
        "ownership_weight",
        "simulation_weight",
        "composite_score",
        "mixed_formula",
    }
)

_SHA256_RE: Final = re.compile(r"^[0-9a-f]{64}$")
_LAND_ALTERNATIVES: Final[list[str]] = ["L1", "L2", "L3"]


class ReleaseGateBlockedError(RuntimeError):
    """Raised whenever production import or live S-F activation fails a qualification gate."""


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def _is_canonical_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _unique_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key!r}")
        out[key] = value
    return out


def _reject_constant(token: str) -> object:
    raise ValueError(f"non-finite JSON constant not allowed: {token!r}")


def _loads_strict(text: str) -> object:
    return json.loads(
        text,
        object_pairs_hook=_unique_object_pairs,
        parse_constant=_reject_constant,
    )


def _contains_forbidden_mixed_key(payload: object) -> str | None:
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            if str(key) in FORBIDDEN_MIXED_FIELDS:
                return str(key)
            nested = _contains_forbidden_mixed_key(value)
            if nested is not None:
                return nested
    elif isinstance(payload, list):
        for item in payload:
            nested = _contains_forbidden_mixed_key(item)
            if nested is not None:
                return nested
    return None


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def validate_context(deck: str, players: int, bracket: int) -> tuple[str, int, int]:
    """Validate strict (deck, players, bracket) context; rejects B2, 4P, and invalid types."""
    if not isinstance(deck, str) or deck not in SUPPORTED_DECKS:
        raise ValueError(f"unsupported commander deck: {deck!r}")
    if type(players) is not int or players not in SUPPORTED_PLAYERS:
        raise ValueError(f"unsupported table size (expected 6, 7, or 8): {players!r}")
    if type(bracket) is not int or bracket not in SUPPORTED_BRACKETS:
        raise ValueError(f"unsupported bracket (expected 3, 4, or 5): {bracket!r}")
    return deck, players, bracket


def h_to_sf_tier(h: int | None) -> str | None:
    """Map an integer 5-step working H score (0..100) alone to an S-F tier, or None."""
    if h is None:
        return None
    if type(h) is not int or h < 0 or h > 100 or h % 5 != 0:
        raise ValueError(f"H must be an integer multiple of 5 in 0..100 or None, got {h!r}")
    for lo, hi, tier in SF_BANDS:
        if lo <= h <= hi:
            return tier
    raise ValueError(f"H outside S-F bands: {h!r}")


def default_unqualified_gates() -> dict[str, dict[str, str]]:
    """Return the honest fail-closed gate statuses until external qualification receipts arrive."""
    return {
        "two_independent_model_families": {
            "status": "BLOCKED_SINGLE_FAMILY_RUNTIME",
            "detail": "Runtime exposes a single model family only; independent family B missing.",
        },
        "operative_rater_isolation": {
            "status": "BLOCKED_SHARED_VM_WORKSPACE",
            "detail": "Shared VM/worktree alone does not establish operative rater isolation.",
        },
        "external_custodian_verified": {
            "status": "BLOCKED_NO_EXTERNAL_CUSTODIAN",
            "detail": "No external signed custody anchor or original-byte receipt verified.",
        },
        "first_read_2108": {
            "status": "NOT_RUN",
            "detail": "48-case nonland first read remains NOT_RUN pending external isolation.",
        },
        "option_a_followup_2108": {
            "status": "NOT_RUN",
            "detail": "48-case Option-A follow-up QA remains NOT_RUN pending external isolation.",
        },
        "fresh_land_panels_qualified": {
            "status": "EXHAUSTED_0_OF_8",
            "detail": (
                "Frozen predicates exhausted (0/8 straightforward, 0/8 timing); "
                "historical C3/C4 are prior-exposed and never count as fresh."
            ),
        },
        "carpet_of_flowers_hold_preserved": {
            "status": "PASS",
            "detail": "Carpet of Flowers remains HOLD (h=None) for Chulane and H=75 for TAM.",
        },
        "no_fabricated_values": {
            "status": "PASS",
            "detail": "No fabricated ratings, no 0 EUR fallback, and no mixed-formula S-F scores.",
        },
    }


def _find_receipt_path(data_folder: Path, deck: str, players: int, bracket: int) -> Path | None:
    context_receipt = (
        data_folder / "qualified_ratings" / f"{deck}_{players}p_b{bracket}_receipt.json"
    )
    if context_receipt.is_file():
        return context_receipt
    shared_receipt = data_folder / "rating_qualification_receipt.json"
    if shared_receipt.is_file():
        return shared_receipt
    return None


def evaluate_release_gate(
    deck: str,
    players: int,
    bracket: int,
    *,
    data_folder: Path | None = None,
    receipt: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Evaluate fail-closed S-F tierlist and production-import gate for one exact context."""
    deck, players, bracket = validate_context(deck, players, bracket)
    gates = default_unqualified_gates()
    blocking_gates: list[str] = []
    receipt_sha256: str | None = None
    loaded_receipt: Mapping[str, object] | None = receipt

    if loaded_receipt is None and data_folder is not None:
        receipt_path = _find_receipt_path(Path(data_folder), deck, players, bracket)
        if receipt_path is not None:
            try:
                raw_bytes = receipt_path.read_bytes()
                receipt_sha256 = hashlib.sha256(raw_bytes).hexdigest()
                parsed = _loads_strict(raw_bytes.decode("utf-8"))
                if not isinstance(parsed, Mapping):
                    raise ValueError("receipt must be a JSON object")
                loaded_receipt = parsed
            except (OSError, UnicodeDecodeError, ValueError) as exc:
                blocking_gates.append(f"receipt_invalid:{exc}")
                loaded_receipt = None

    if loaded_receipt is None:
        if not blocking_gates:
            blocking_gates.extend(
                name for name in REQUIRED_GATES if gates[name]["status"] != "PASS"
            )
        return {
            "schema": "cpl.rating_release_gate_eval.v1",
            "deck": deck,
            "players": players,
            "bracket": bracket,
            "release_status": "STOP",
            "live_sf_tiers_enabled": False,
            "evidence_only": True,
            "h_only_tier_rule": True,
            "gates": gates,
            "blocking_gates": blocking_gates,
            "land_alternatives_not_activated": list(_LAND_ALTERNATIVES),
            "receipt_sha256": receipt_sha256,
        }

    if receipt_sha256 is None:
        canonical = json.dumps(
            loaded_receipt, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        receipt_sha256 = hashlib.sha256(canonical).hexdigest()

    if loaded_receipt.get("schema") != RECEIPT_SCHEMA:
        blocking_gates.append("receipt_schema_mismatch")

    r_deck = loaded_receipt.get("deck")
    r_players = loaded_receipt.get("players")
    r_bracket = loaded_receipt.get("bracket")
    if (
        r_deck != deck
        or type(r_players) is not int
        or r_players != players
        or type(r_bracket) is not int
        or r_bracket != bracket
    ):
        blocking_gates.append("context_mismatch")

    if loaded_receipt.get("c3_c4_counted_as_fresh") is not False:
        blocking_gates.append("c3_c4_prior_exposure_violation")
    if loaded_receipt.get("h_only_tier_rule") is not True:
        blocking_gates.append("h_only_tier_rule_violation")
    if loaded_receipt.get("carpet_of_flowers_chulane_hold_preserved") is not True:
        blocking_gates.append("carpet_of_flowers_hold_violation")

    fam_a = loaded_receipt.get("family_a_id")
    fam_b = loaded_receipt.get("family_b_id")
    if (
        not isinstance(fam_a, str)
        or not fam_a.strip()
        or not isinstance(fam_b, str)
        or not fam_b.strip()
        or fam_a.strip().casefold() == fam_b.strip().casefold()
    ):
        blocking_gates.append("distinct_model_families_required")

    for pin_field in (
        "dataset_sha256",
        "manifest_sha256",
        "custodian_attestation_sha256",
        "family_a_attestation_sha256",
        "family_b_attestation_sha256",
    ):
        if not _is_sha256(loaded_receipt.get(pin_field)):
            blocking_gates.append(f"missing_or_invalid_pin:{pin_field}")

    raw_gates = loaded_receipt.get("gates")
    if not isinstance(raw_gates, Mapping):
        blocking_gates.append("receipt_gates_missing")
    else:
        for gate_name in REQUIRED_GATES:
            entry = raw_gates.get(gate_name)
            if isinstance(entry, Mapping):
                status = str(entry.get("status") or "UNKNOWN")
                detail = str(entry.get("detail") or "")
            elif isinstance(entry, str):
                status = entry
                detail = ""
            else:
                status = "MISSING"
                detail = "Gate missing from receipt."
            gates[gate_name] = {"status": status, "detail": detail}
            if status != "PASS":
                blocking_gates.append(gate_name)

    passed = len(blocking_gates) == 0
    return {
        "schema": "cpl.rating_release_gate_eval.v1",
        "deck": deck,
        "players": players,
        "bracket": bracket,
        "release_status": "PASS" if passed else "STOP",
        "live_sf_tiers_enabled": passed,
        "evidence_only": not passed,
        "h_only_tier_rule": True,
        "gates": gates,
        "blocking_gates": blocking_gates,
        "land_alternatives_not_activated": list(_LAND_ALTERNATIVES),
        "receipt_sha256": receipt_sha256,
    }


def _parse_and_validate_dataset_bytes(
    raw_bytes: bytes,
    *,
    deck: str,
    players: int,
    bracket: int,
) -> list[dict[str, object]]:
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ReleaseGateBlockedError("dataset is not valid UTF-8") from exc

    rows: list[dict[str, object]] = []
    seen_oids: set[str] = set()
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            obj = _loads_strict(stripped)
        except ValueError as exc:
            raise ReleaseGateBlockedError(f"invalid JSON on dataset line {line_no}: {exc}") from exc
        if not isinstance(obj, dict):
            raise ReleaseGateBlockedError(f"dataset line {line_no} is not a JSON object")
        forbidden_key = _contains_forbidden_mixed_key(obj)
        if forbidden_key is not None:
            raise ReleaseGateBlockedError(
                f"forbidden mixed-formula field {forbidden_key!r} on line {line_no}"
            )

        oid = obj.get("oracle_id")
        if not _is_canonical_uuid(oid):
            raise ReleaseGateBlockedError(f"invalid oracle_id on line {line_no}")
        oid_str = str(oid)
        if oid_str in seen_oids:
            raise ReleaseGateBlockedError(f"duplicate oracle_id on line {line_no}: {oid_str}")
        seen_oids.add(oid_str)

        name = obj.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ReleaseGateBlockedError(f"missing card name on line {line_no}")

        row_deck = obj.get("deck")
        if row_deck is not None and row_deck != deck:
            raise ReleaseGateBlockedError(f"deck mismatch on line {line_no}: {row_deck!r}")
        row_players = obj.get("players")
        if row_players is not None and (type(row_players) is not int or row_players != players):
            raise ReleaseGateBlockedError(f"players mismatch on line {line_no}: {row_players!r}")
        row_bracket = obj.get("bracket")
        if row_bracket is not None and (type(row_bracket) is not int or row_bracket != bracket):
            raise ReleaseGateBlockedError(f"bracket mismatch on line {line_no}: {row_bracket!r}")

        status = str(obj.get("status") or obj.get("rating_status") or "").strip()
        raw_h = obj.get("h") if "h" in obj else obj.get("h_working")
        is_hold = status.casefold() == "hold"

        if (
            deck == "chulane"
            and oid_str == CARPET_OF_FLOWERS_OID
            and (not is_hold or raw_h is not None)
            and obj.get("scenario_evidence_verified") is not True
        ):
            raise ReleaseGateBlockedError(
                "Carpet of Flowers on Chulane must remain HOLD (h=None) "
                "without verified scenario evidence"
            )

        if is_hold:
            if raw_h is not None:
                raise ReleaseGateBlockedError(f"HOLD row must have h=None on line {line_no}")
            tier = None
            norm_status = "hold"
        else:
            if status not in {"reviewed", "RATED"}:
                raise ReleaseGateBlockedError(
                    f"unqualified or provisional status {status!r} cannot enter production import"
                )
            try:
                tier = h_to_sf_tier(raw_h)
            except ValueError as exc:
                raise ReleaseGateBlockedError(f"invalid H on line {line_no}: {exc}") from exc
            if tier is None:
                raise ReleaseGateBlockedError(f"non-HOLD row missing numeric H on line {line_no}")
            norm_status = "reviewed"

        role = str(obj.get("role") or obj.get("primary_role") or "").strip()
        reason = str(obj.get("reason") or obj.get("rationale") or "").strip()
        limit = obj.get("limit") if "limit" in obj else obj.get("limitations")
        pool_status = str(obj.get("pool_status") or "relevant_within_budget")
        rows.append(
            {
                "oracle_id": oid_str,
                "name": name.strip(),
                "land": bool(obj.get("land", False)),
                "status": norm_status,
                "h": raw_h,
                "tier": tier,
                "role": role,
                "reason": reason,
                "limit": str(limit) if isinstance(limit, str) and limit else None,
                "pool_status": pool_status,
                "version": str(obj.get("version") or "qualified-v1"),
            }
        )

    if not rows:
        raise ReleaseGateBlockedError("dataset contains zero rating rows")
    return rows


def production_import_dataset(
    data_folder: Path,
    deck: str,
    players: int,
    bracket: int,
    *,
    dataset_path: Path,
    receipt_path: Path,
    repo_root: Path | None = None,
) -> dict[str, object]:
    """Fail-closed production import: validates receipt + hashes + rows outside Git repo."""
    deck, players, bracket = validate_context(deck, players, bracket)
    target_dir = Path(data_folder).resolve()
    root = (repo_root if repo_root is not None else _default_repo_root()).resolve()
    if target_dir.is_relative_to(root):
        raise ReleaseGateBlockedError(
            f"refusing to write production rating store inside repository: {target_dir}"
        )

    try:
        receipt_bytes = Path(receipt_path).read_bytes()
        receipt_sha256 = hashlib.sha256(receipt_bytes).hexdigest()
        receipt_obj = _loads_strict(receipt_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ReleaseGateBlockedError(f"cannot read valid qualification receipt: {exc}") from exc
    if not isinstance(receipt_obj, Mapping):
        raise ReleaseGateBlockedError("qualification receipt must be a JSON object")

    gate_eval = evaluate_release_gate(deck, players, bracket, receipt=receipt_obj)
    if gate_eval["live_sf_tiers_enabled"] is not True:
        raise ReleaseGateBlockedError(
            f"release gate STOP for {deck} {players}p B{bracket}: {gate_eval['blocking_gates']}"
        )

    try:
        dataset_bytes = Path(dataset_path).read_bytes()
    except OSError as exc:
        raise ReleaseGateBlockedError(f"cannot read dataset file: {exc}") from exc

    dataset_sha256 = hashlib.sha256(dataset_bytes).hexdigest()
    if dataset_sha256 != receipt_obj.get("dataset_sha256"):
        raise ReleaseGateBlockedError("dataset SHA-256 does not match qualification receipt pin")

    rows = _parse_and_validate_dataset_bytes(
        dataset_bytes, deck=deck, players=players, bracket=bracket
    )

    out_dir = target_dir / "qualified_ratings"
    stem = f"{deck}_{players}p_b{bracket}"
    jsonl_out = out_dir / f"{stem}.jsonl"
    json_out = out_dir / f"{stem}.json"
    receipt_out = out_dir / f"{stem}_receipt.json"

    payload = {
        "schema": IMPORT_SCHEMA,
        "deck": deck,
        "players": players,
        "bracket": bracket,
        "dataset_sha256": dataset_sha256,
        "receipt_sha256": receipt_sha256,
        "h_only_tier_rule": True,
        "live_sf_tiers_enabled": True,
        "row_count": len(rows),
        "rows": rows,
    }
    _atomic_write_bytes(jsonl_out, dataset_bytes)
    _atomic_write_bytes(
        json_out,
        (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    )
    _atomic_write_bytes(receipt_out, receipt_bytes)
    return {
        "status": "IMPORTED",
        "deck": deck,
        "players": players,
        "bracket": bracket,
        "row_count": len(rows),
        "dataset_sha256": dataset_sha256,
        "receipt_sha256": receipt_sha256,
        "out_json": str(json_out),
    }


def load_qualified_ratings(
    data_folder: Path | None, deck: str, players: int, bracket: int
) -> dict[str, dict[str, object]] | None:
    """Load context-scoped qualified ratings only when receipt and hashes re-verify cleanly."""
    deck, players, bracket = validate_context(deck, players, bracket)
    if data_folder is None:
        return None
    root = Path(data_folder)
    stem = f"{deck}_{players}p_b{bracket}"
    q_dir = root / "qualified_ratings"
    receipt_path = q_dir / f"{stem}_receipt.json"
    jsonl_path = q_dir / f"{stem}.jsonl"
    json_path = q_dir / f"{stem}.json"
    if not receipt_path.is_file() or not jsonl_path.is_file() or not json_path.is_file():
        return None

    try:
        receipt_bytes = receipt_path.read_bytes()
        receipt_obj = _loads_strict(receipt_bytes.decode("utf-8"))
        if not isinstance(receipt_obj, Mapping):
            return None
        gate_eval = evaluate_release_gate(deck, players, bracket, receipt=receipt_obj)
        if gate_eval["live_sf_tiers_enabled"] is not True:
            return None

        jsonl_bytes = jsonl_path.read_bytes()
        actual_dataset_sha = hashlib.sha256(jsonl_bytes).hexdigest()
        if actual_dataset_sha != receipt_obj.get("dataset_sha256"):
            return None

        stored_payload = _loads_strict(json_path.read_text(encoding="utf-8"))
        if not isinstance(stored_payload, Mapping):
            return None
        if stored_payload.get("schema") != IMPORT_SCHEMA:
            return None
        if stored_payload.get("dataset_sha256") != actual_dataset_sha:
            return None
        if stored_payload.get("receipt_sha256") != hashlib.sha256(receipt_bytes).hexdigest():
            return None

        verified_rows = _parse_and_validate_dataset_bytes(
            jsonl_bytes, deck=deck, players=players, bracket=bracket
        )
    except (OSError, UnicodeDecodeError, ValueError, ReleaseGateBlockedError):
        return None

    by_oid: dict[str, dict[str, object]] = {}
    for row in verified_rows:
        oid = str(row["oracle_id"])
        by_oid[oid] = dict(row)
    return by_oid
