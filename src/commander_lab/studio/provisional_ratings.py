"""Owner-local PROVISIONAL working ratings for the Studio finder (#2108).

A separate lane next to the qualified path. It holds working judgments (6P anchor ``h_base`` plus
4-8P ``player_scaling``) that have not passed any qualification gate:

- The files live outside Git under ``<data_folder>/provisional_ratings/`` and are verified against
  a manifest (SHA-256 and row count) on every read.
- Nothing here is a receipt, a custody claim or an isolation flag; the manifest says
  ``qualified: false`` and ``provisional: true`` and a manifest that claims otherwise is refused.
- A rejected file yields no rows at all, never a partial set.
- Rows never carry bracket, price, ownership, usage or simulation values, and they never grant
  an S-F tier on their own; the qualified gate in ``rating_release_gate`` is not touched.
- Land rows (``land: true``) may be written only with the explicit ``allow_lands`` switch (#2462);
  a land then gets a provisional star tier in the lane, never the qualified one.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Final

from . import player_scaling, rating_release_gate

SCHEMA: Final = "cpl.provisional_working_ratings.v1"
FOLDER_NAME: Final = "provisional_ratings"
MANIFEST_NAME: Final = "manifest.json"
PROVISIONAL_SOURCE: Final = "provisional_working"
PROVISIONAL_VERSION: Final = "provisional"
STATUS_OK: Final = "ok"
STATUS_HOLD: Final = "hold"
_SCALING_CONFIDENCE: Final = "working_single"
SCALING_SUFFIX: Final = "_scaling"
CORRECTIONS_SUFFIX: Final = "_corrections"

_REQUIRED_KEYS: Final[frozenset[str]] = frozenset({"oracle_id", "name", "h_base", "status"})
_ALLOWED_KEYS: Final[frozenset[str]] = _REQUIRED_KEYS | {
    "player_scaling",
    "role",
    "reason",
    "limit",
    "basis",
    "land",
}
# A scaling supplement row carries a scaling only: never an H, a status, a tier or a land flag.
_SCALING_REQUIRED_KEYS: Final[frozenset[str]] = frozenset(
    {"oracle_id", "name", "player_scaling", "basis"}
)
# A correction row names one provisional H it replaces (``h_old``) and the H that replaces it
# (``h_new``). It never carries a scaling, a status, a land flag, a tier or a bracket.
_CORRECTION_KEYS: Final[frozenset[str]] = frozenset(
    {"commander", "oracle_id", "name", "h_old", "h_new", "reason", "source", "decided_at"}
)
_DATE_PATTERN: Final = re.compile(r"\d{4}-\d{2}-\d{2}")


class ProvisionalRatingsError(ValueError):
    """A provisional rating file, manifest or row failed validation (fail closed)."""


def _validate_deck(deck: str) -> str:
    if not isinstance(deck, str) or deck not in rating_release_gate.SUPPORTED_DECKS:
        raise ValueError(f"unsupported commander deck: {deck!r}")
    return deck


def _optional_text(obj: Mapping[str, object], key: str, line_no: int) -> str:
    value = obj.get(key, "")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProvisionalRatingsError(f"{key} must be text on row {line_no}")
    return value.strip()


def _validate_scaling(raw: object, line_no: int) -> dict[str, object] | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ProvisionalRatingsError(f"player_scaling must be an object on row {line_no}")
    candidate = dict(raw)
    # A provisional row never claims the qualified confidence level.
    candidate.setdefault("confidence", _SCALING_CONFIDENCE)
    if candidate["confidence"] != _SCALING_CONFIDENCE:
        raise ProvisionalRatingsError(
            f"provisional player_scaling confidence must be {_SCALING_CONFIDENCE!r} (row {line_no})"
        )
    try:
        return player_scaling.validate_player_scaling(candidate)
    except ValueError as exc:
        raise ProvisionalRatingsError(f"invalid player_scaling on row {line_no}: {exc}") from exc


def validate_row(obj: object, line_no: int = 0) -> dict[str, object]:
    """Validate one provisional row and return its canonical form (raises on any defect)."""
    if not isinstance(obj, Mapping):
        raise ProvisionalRatingsError(f"row {line_no} is not a JSON object")
    forbidden = rating_release_gate._contains_forbidden_mixed_key(obj)
    if forbidden is not None:
        raise ProvisionalRatingsError(
            f"forbidden mixed/bracket field {forbidden!r} (row {line_no})"
        )
    missing = sorted(_REQUIRED_KEYS - set(obj))
    if missing:
        raise ProvisionalRatingsError(f"row {line_no} lacks required keys {missing}")
    unknown = sorted(str(k) for k in obj if k not in _ALLOWED_KEYS)
    if unknown:
        raise ProvisionalRatingsError(f"unexpected keys {unknown} on row {line_no}")

    oid = obj["oracle_id"]
    if not rating_release_gate._is_canonical_uuid(oid):
        raise ProvisionalRatingsError(f"invalid oracle_id on row {line_no}")
    name = obj["name"]
    if not isinstance(name, str) or not name.strip():
        raise ProvisionalRatingsError(f"missing card name on row {line_no}")
    land = obj.get("land", False)
    if type(land) is not bool:
        raise ProvisionalRatingsError(f"land must be a boolean on row {line_no}")

    status = obj["status"]
    h_base = obj["h_base"]
    if status == STATUS_OK:
        if (
            type(h_base) is not int
            or h_base < 0
            or h_base > 100
            or h_base % player_scaling.DELTA_STEP != 0
        ):
            raise ProvisionalRatingsError(
                f"ok row needs integer H in 0..100 step 5 on row {line_no}: {h_base!r}"
            )
    elif status == STATUS_HOLD:
        if h_base is not None:
            raise ProvisionalRatingsError(f"hold row must have h_base null on row {line_no}")
    else:
        raise ProvisionalRatingsError(f"status must be 'ok' or 'hold' on row {line_no}: {status!r}")

    limit = obj.get("limit")
    if limit is not None and not isinstance(limit, str):
        raise ProvisionalRatingsError(f"limit must be text or null on row {line_no}")
    return {
        "oracle_id": str(oid),
        "name": name.strip(),
        "land": land,
        "status": status,
        "h_base": h_base,
        "player_scaling": _validate_scaling(obj.get("player_scaling"), line_no),
        "role": _optional_text(obj, "role", line_no),
        "reason": _optional_text(obj, "reason", line_no),
        "limit": limit.strip() if isinstance(limit, str) and limit.strip() else None,
        "basis": _optional_text(obj, "basis", line_no),
    }


def _parse_rows(raw_bytes: bytes) -> dict[str, dict[str, object]]:
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProvisionalRatingsError("provisional file is not valid UTF-8") from exc
    rows: dict[str, dict[str, object]] = {}
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = rating_release_gate._loads_strict(line)
        except ValueError as exc:
            raise ProvisionalRatingsError(f"invalid JSON on row {line_no}: {exc}") from exc
        row = validate_row(obj, line_no)
        oid = str(row["oracle_id"])
        if oid in rows:
            raise ProvisionalRatingsError(f"duplicate oracle_id on row {line_no}: {oid}")
        rows[oid] = row
    if not rows:
        raise ProvisionalRatingsError("provisional file contains zero rows")
    return rows


def validate_scaling_row(obj: object, line_no: int = 0) -> dict[str, object]:
    """Validate one scaling-supplement row (raises on any defect)."""
    if not isinstance(obj, Mapping):
        raise ProvisionalRatingsError(f"row {line_no} is not a JSON object")
    forbidden = rating_release_gate._contains_forbidden_mixed_key(obj)
    if forbidden is not None:
        raise ProvisionalRatingsError(
            f"forbidden mixed/bracket field {forbidden!r} (row {line_no})"
        )
    missing = sorted(_SCALING_REQUIRED_KEYS - set(obj))
    if missing:
        raise ProvisionalRatingsError(f"row {line_no} lacks required keys {missing}")
    unknown = sorted(str(k) for k in obj if k not in _SCALING_REQUIRED_KEYS)
    if unknown:
        raise ProvisionalRatingsError(f"unexpected keys {unknown} on scaling row {line_no}")
    oid = obj["oracle_id"]
    if not rating_release_gate._is_canonical_uuid(oid):
        raise ProvisionalRatingsError(f"invalid oracle_id on row {line_no}")
    name = obj["name"]
    if not isinstance(name, str) or not name.strip():
        raise ProvisionalRatingsError(f"missing card name on row {line_no}")
    scaling = _validate_scaling(obj["player_scaling"], line_no)
    if scaling is None:
        raise ProvisionalRatingsError(f"scaling row {line_no} needs a player_scaling object")
    return {
        "oracle_id": str(oid),
        "name": name.strip(),
        "player_scaling": scaling,
        "basis": _optional_text(obj, "basis", line_no),
    }


def _parse_scaling_rows(raw_bytes: bytes) -> dict[str, dict[str, object]]:
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProvisionalRatingsError("provisional scaling file is not valid UTF-8") from exc
    rows: dict[str, dict[str, object]] = {}
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = rating_release_gate._loads_strict(line)
        except ValueError as exc:
            raise ProvisionalRatingsError(f"invalid JSON on row {line_no}: {exc}") from exc
        row = validate_scaling_row(obj, line_no)
        oid = str(row["oracle_id"])
        if oid in rows:
            raise ProvisionalRatingsError(f"duplicate oracle_id on row {line_no}: {oid}")
        rows[oid] = row
    if not rows:
        raise ProvisionalRatingsError("provisional scaling file contains zero rows")
    return rows


def _correction_h(obj: Mapping[str, object], key: str, line_no: int) -> int:
    value = obj[key]
    if type(value) is not int or value < 0 or value > 100 or value % player_scaling.DELTA_STEP != 0:
        raise ProvisionalRatingsError(
            f"{key} needs integer H in 0..100 step 5 on correction row {line_no}"
        )
    return value


def _correction_text(obj: Mapping[str, object], key: str, line_no: int) -> str:
    value = obj[key]
    if not isinstance(value, str) or not value.strip():
        raise ProvisionalRatingsError(f"{key} must be non-empty text on correction row {line_no}")
    return value.strip()


def validate_correction_row(
    obj: object, line_no: int = 0, deck: str | None = None
) -> dict[str, object]:
    """Validate one correction row (raises on any defect); ``deck`` pins its commander."""
    if not isinstance(obj, Mapping):
        raise ProvisionalRatingsError(f"row {line_no} is not a JSON object")
    forbidden = rating_release_gate._contains_forbidden_mixed_key(obj)
    if forbidden is not None:
        raise ProvisionalRatingsError(
            f"forbidden mixed/bracket field {forbidden!r} (row {line_no})"
        )
    missing = sorted(_CORRECTION_KEYS - set(obj))
    if missing:
        raise ProvisionalRatingsError(f"row {line_no} lacks required keys {missing}")
    unknown = sorted(str(k) for k in obj if k not in _CORRECTION_KEYS)
    if unknown:
        raise ProvisionalRatingsError(f"unexpected keys {unknown} on correction row {line_no}")
    commander = obj["commander"]
    if (
        not isinstance(commander, str)
        or commander not in rating_release_gate.SUPPORTED_DECKS
        or (deck is not None and commander != deck)
    ):
        raise ProvisionalRatingsError(f"bad commander on correction row {line_no}")
    oid = obj["oracle_id"]
    if not rating_release_gate._is_canonical_uuid(oid):
        raise ProvisionalRatingsError(f"invalid oracle_id on row {line_no}")
    h_old = _correction_h(obj, "h_old", line_no)
    h_new = _correction_h(obj, "h_new", line_no)
    if h_new == h_old:
        raise ProvisionalRatingsError(f"h_new must differ from h_old on correction row {line_no}")
    decided_at = obj["decided_at"]
    if not isinstance(decided_at, str) or not _DATE_PATTERN.fullmatch(decided_at):
        raise ProvisionalRatingsError(f"decided_at must be YYYY-MM-DD on correction row {line_no}")
    try:
        date.fromisoformat(decided_at)
    except ValueError as exc:
        raise ProvisionalRatingsError(f"invalid decided_at on correction row {line_no}") from exc
    return {
        "commander": commander,
        "oracle_id": str(oid),
        "name": _correction_text(obj, "name", line_no),
        "h_old": h_old,
        "h_new": h_new,
        "reason": _correction_text(obj, "reason", line_no),
        "source": _correction_text(obj, "source", line_no),
        "decided_at": decided_at,
    }


def _parse_correction_rows(raw_bytes: bytes, deck: str) -> dict[str, dict[str, object]]:
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProvisionalRatingsError("provisional corrections file is not valid UTF-8") from exc
    rows: dict[str, dict[str, object]] = {}
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = rating_release_gate._loads_strict(line)
        except ValueError as exc:
            raise ProvisionalRatingsError(f"invalid JSON on row {line_no}: {exc}") from exc
        row = validate_correction_row(obj, line_no, deck)
        oid = str(row["oracle_id"])
        if oid in rows:
            raise ProvisionalRatingsError(f"duplicate oracle_id on row {line_no}: {oid}")
        rows[oid] = row
    if not rows:
        raise ProvisionalRatingsError("provisional corrections file contains zero rows")
    return rows


def _outside_repo(data_folder: Path, repo_root: Path | None) -> Path:
    target = Path(data_folder).resolve()
    root = repo_root if repo_root is not None else rating_release_gate._default_repo_root()
    if target.is_relative_to(root.resolve()):
        raise ProvisionalRatingsError(f"refusing provisional ratings inside repository: {target}")
    return target


def _read_manifest(path: Path) -> Mapping[str, object]:
    try:
        manifest = rating_release_gate._loads_strict(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ProvisionalRatingsError(f"cannot read manifest: {exc}") from exc
    if not isinstance(manifest, Mapping):
        raise ProvisionalRatingsError("manifest must be a JSON object")
    forbidden = rating_release_gate._contains_forbidden_mixed_key(manifest)
    if forbidden is not None:
        raise ProvisionalRatingsError(f"forbidden mixed/bracket field {forbidden!r} in manifest")
    if manifest.get("schema") != SCHEMA:
        raise ProvisionalRatingsError("manifest schema mismatch")
    if manifest.get("qualified") is not False or manifest.get("provisional") is not True:
        raise ProvisionalRatingsError("manifest must declare qualified=false and provisional=true")
    if not isinstance(manifest.get("decks"), Mapping):
        raise ProvisionalRatingsError("manifest decks missing")
    return manifest


def _read_verified(folder: Path, deck: str) -> dict[str, dict[str, object]] | None:
    manifest_path = folder / MANIFEST_NAME
    rows_path = folder / f"{deck}.jsonl"
    if folder.is_symlink() or manifest_path.is_symlink() or rows_path.is_symlink():
        raise ProvisionalRatingsError("symlinks are not accepted in the provisional store")
    if not folder.is_dir() or not manifest_path.is_file() or not rows_path.is_file():
        return None
    manifest = _read_manifest(manifest_path)
    decks = manifest["decks"]
    entry = decks.get(deck) if isinstance(decks, Mapping) else None
    if not isinstance(entry, Mapping):
        return None
    raw_bytes = rows_path.read_bytes()
    pinned = entry.get("sha256")
    if (
        not rating_release_gate._is_sha256(pinned)
        or hashlib.sha256(raw_bytes).hexdigest() != pinned
    ):
        raise ProvisionalRatingsError("provisional file SHA-256 does not match the manifest")
    rows = _parse_rows(raw_bytes)
    count = entry.get("row_count")
    if type(count) is not int or count != len(rows):
        raise ProvisionalRatingsError("provisional row_count does not match the manifest")
    return rows


def load_provisional_ratings(
    data_folder: Path | None,
    deck: str,
    *,
    repo_root: Path | None = None,
) -> dict[str, dict[str, object]] | None:
    """Return verified provisional rows by oracle id, or ``None`` (never a partial set)."""
    deck = _validate_deck(deck)
    if data_folder is None:
        return None
    try:
        target = _outside_repo(Path(data_folder), repo_root)
        return _read_verified(target / FOLDER_NAME, deck)
    except (OSError, ValueError):
        return None


def _read_verified_scaling(folder: Path, deck: str) -> dict[str, dict[str, object]] | None:
    manifest_path = folder / MANIFEST_NAME
    scaling_path = folder / f"{deck}{SCALING_SUFFIX}.jsonl"
    if folder.is_symlink() or manifest_path.is_symlink() or scaling_path.is_symlink():
        raise ProvisionalRatingsError("symlinks are not accepted in the provisional store")
    if not folder.is_dir() or not manifest_path.is_file() or not scaling_path.is_file():
        return None
    manifest = _read_manifest(manifest_path)
    decks = manifest["decks"]
    deck_entry = decks.get(deck) if isinstance(decks, Mapping) else None
    entry = deck_entry.get("scaling") if isinstance(deck_entry, Mapping) else None
    if not isinstance(entry, Mapping):
        return None
    raw_bytes = scaling_path.read_bytes()
    pinned = entry.get("sha256")
    if (
        not rating_release_gate._is_sha256(pinned)
        or hashlib.sha256(raw_bytes).hexdigest() != pinned
    ):
        raise ProvisionalRatingsError("scaling file SHA-256 does not match the manifest")
    rows = _parse_scaling_rows(raw_bytes)
    count = entry.get("row_count")
    if type(count) is not int or count != len(rows):
        raise ProvisionalRatingsError("scaling row_count does not match the manifest")
    return rows


def load_provisional_scaling(
    data_folder: Path | None,
    deck: str,
    *,
    repo_root: Path | None = None,
) -> dict[str, dict[str, object]] | None:
    """Return verified scaling-supplement rows by oracle id, or ``None`` (never partial)."""
    deck = _validate_deck(deck)
    if data_folder is None:
        return None
    try:
        target = _outside_repo(Path(data_folder), repo_root)
        return _read_verified_scaling(target / FOLDER_NAME, deck)
    except (OSError, ValueError):
        return None


def _read_verified_corrections(folder: Path, deck: str) -> dict[str, dict[str, object]] | None:
    manifest_path = folder / MANIFEST_NAME
    corrections_path = folder / f"{deck}{CORRECTIONS_SUFFIX}.jsonl"
    if folder.is_symlink() or manifest_path.is_symlink() or corrections_path.is_symlink():
        raise ProvisionalRatingsError("symlinks are not accepted in the provisional store")
    if not folder.is_dir() or not manifest_path.is_file() or not corrections_path.is_file():
        return None
    manifest = _read_manifest(manifest_path)
    decks = manifest["decks"]
    deck_entry = decks.get(deck) if isinstance(decks, Mapping) else None
    entry = deck_entry.get("corrections") if isinstance(deck_entry, Mapping) else None
    if not isinstance(entry, Mapping):
        return None
    raw_bytes = corrections_path.read_bytes()
    pinned = entry.get("sha256")
    if (
        not rating_release_gate._is_sha256(pinned)
        or hashlib.sha256(raw_bytes).hexdigest() != pinned
    ):
        raise ProvisionalRatingsError("corrections file SHA-256 does not match the manifest")
    rows = _parse_correction_rows(raw_bytes, deck)
    count = entry.get("row_count")
    if type(count) is not int or count != len(rows):
        raise ProvisionalRatingsError("corrections row_count does not match the manifest")
    return rows


def load_provisional_corrections(
    data_folder: Path | None,
    deck: str,
    *,
    repo_root: Path | None = None,
) -> dict[str, dict[str, object]] | None:
    """Return verified correction rows by oracle id, or ``None`` (never a partial set)."""
    deck = _validate_deck(deck)
    if data_folder is None:
        return None
    try:
        target = _outside_repo(Path(data_folder), repo_root)
        return _read_verified_corrections(target / FOLDER_NAME, deck)
    except (OSError, ValueError):
        return None


def _canonical_bytes(rows: Sequence[Mapping[str, object]]) -> bytes:
    ordered = sorted(rows, key=lambda r: str(r["oracle_id"]))
    return "".join(
        json.dumps(r, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n" for r in ordered
    ).encode("utf-8")


def write_provisional_ratings(
    data_folder: Path,
    deck_rows: Mapping[str, Sequence[Mapping[str, object]]],
    repo_root: Path | None = None,
    *,
    allow_lands: bool = False,
) -> dict[str, int]:
    """Validate and atomically write provisional rows; returns the row count per deck.

    Land rows (``land: true``) are refused unless ``allow_lands`` is set explicitly (#2462).
    """
    for deck in deck_rows:
        _validate_deck(deck)
    target = _outside_repo(Path(data_folder), repo_root)
    folder = target / FOLDER_NAME
    if folder.is_symlink():
        raise ProvisionalRatingsError("provisional store folder must not be a symlink")

    payloads: dict[str, tuple[bytes, int]] = {}
    for deck, rows in deck_rows.items():
        seen: set[str] = set()
        clean: list[dict[str, object]] = []
        for index, raw in enumerate(rows, start=1):
            row = validate_row(raw, index)
            if row["land"] is True and not allow_lands:
                raise ProvisionalRatingsError(f"land rows are not part of the lane (row {index})")
            oid = str(row["oracle_id"])
            if oid in seen:
                raise ProvisionalRatingsError(f"duplicate oracle_id on row {index}: {oid}")
            seen.add(oid)
            clean.append(row)
        if not clean:
            raise ProvisionalRatingsError(f"no rows to write for {deck}")
        payloads[deck] = (_canonical_bytes(clean), len(clean))

    manifest_path = folder / MANIFEST_NAME
    decks = _previous_decks(manifest_path)
    for deck, (data, count) in payloads.items():
        entry: dict[str, object] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "row_count": count,
        }
        for kept_key in ("scaling", "corrections"):
            kept = decks.get(deck, {}).get(kept_key)
            if isinstance(kept, Mapping):
                entry[kept_key] = dict(kept)  # supplement and corrections pins survive a rewrite
        decks[deck] = entry
    for deck, (data, _count) in payloads.items():
        rating_release_gate._atomic_write_bytes(folder / f"{deck}.jsonl", data)
    _write_manifest(manifest_path, decks)
    return {deck: count for deck, (_data, count) in payloads.items()}


def _previous_decks(manifest_path: Path) -> dict[str, dict[str, object]]:
    decks: dict[str, dict[str, object]] = {}
    if manifest_path.is_file() and not manifest_path.is_symlink():
        try:
            old = _read_manifest(manifest_path)["decks"]
            if isinstance(old, Mapping):
                for deck_name, entry in old.items():
                    if deck_name in rating_release_gate.SUPPORTED_DECKS and isinstance(
                        entry, Mapping
                    ):
                        decks[str(deck_name)] = dict(entry)
        except ProvisionalRatingsError:
            return {}
    return decks


def _write_manifest(manifest_path: Path, decks: Mapping[str, object]) -> None:
    manifest = {"schema": SCHEMA, "qualified": False, "provisional": True, "decks": decks}
    rating_release_gate._atomic_write_bytes(
        manifest_path,
        (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


def write_provisional_scaling(
    data_folder: Path,
    deck_rows: Mapping[str, Sequence[Mapping[str, object]]],
    repo_root: Path | None = None,
) -> dict[str, int]:
    """Validate and atomically write scaling-supplement rows; returns the row count per deck.

    The rows file and every other manifest entry stay as they are; only the per-deck
    ``scaling`` pin is added or replaced.
    """
    for deck in deck_rows:
        _validate_deck(deck)
    target = _outside_repo(Path(data_folder), repo_root)
    folder = target / FOLDER_NAME
    if folder.is_symlink():
        raise ProvisionalRatingsError("provisional store folder must not be a symlink")

    payloads: dict[str, tuple[bytes, int]] = {}
    for deck, rows in deck_rows.items():
        seen: set[str] = set()
        clean: list[dict[str, object]] = []
        for index, raw in enumerate(rows, start=1):
            row = validate_scaling_row(raw, index)
            oid = str(row["oracle_id"])
            if oid in seen:
                raise ProvisionalRatingsError(f"duplicate oracle_id on row {index}: {oid}")
            seen.add(oid)
            clean.append(row)
        if not clean:
            raise ProvisionalRatingsError(f"no scaling rows to write for {deck}")
        payloads[deck] = (_canonical_bytes(clean), len(clean))

    manifest_path = folder / MANIFEST_NAME
    decks: dict[str, object] = dict(_previous_decks(manifest_path))
    for deck, (data, count) in payloads.items():
        previous = decks.get(deck)
        entry = dict(previous) if isinstance(previous, Mapping) else {}
        entry["scaling"] = {"sha256": hashlib.sha256(data).hexdigest(), "row_count": count}
        decks[deck] = entry
    for deck, (data, _count) in payloads.items():
        rating_release_gate._atomic_write_bytes(folder / f"{deck}{SCALING_SUFFIX}.jsonl", data)
    _write_manifest(manifest_path, decks)
    return {deck: count for deck, (_data, count) in payloads.items()}


def write_provisional_corrections(
    data_folder: Path,
    deck_rows: Mapping[str, Sequence[Mapping[str, object]]],
    repo_root: Path | None = None,
) -> dict[str, int]:
    """Validate and atomically write correction rows; returns the row count per deck.

    The rows file, the scaling supplement and every other manifest entry stay as they are; only
    the per-deck ``corrections`` pin is added or replaced.
    """
    for deck in deck_rows:
        _validate_deck(deck)
    target = _outside_repo(Path(data_folder), repo_root)
    folder = target / FOLDER_NAME
    if folder.is_symlink():
        raise ProvisionalRatingsError("provisional store folder must not be a symlink")

    payloads: dict[str, tuple[bytes, int]] = {}
    for deck, rows in deck_rows.items():
        seen: set[str] = set()
        clean: list[dict[str, object]] = []
        for index, raw in enumerate(rows, start=1):
            row = validate_correction_row(raw, index, deck)
            oid = str(row["oracle_id"])
            if oid in seen:
                raise ProvisionalRatingsError(f"duplicate oracle_id on row {index}: {oid}")
            seen.add(oid)
            clean.append(row)
        if not clean:
            raise ProvisionalRatingsError(f"no correction rows to write for {deck}")
        payloads[deck] = (_canonical_bytes(clean), len(clean))

    manifest_path = folder / MANIFEST_NAME
    decks: dict[str, object] = dict(_previous_decks(manifest_path))
    for deck, (data, count) in payloads.items():
        previous = decks.get(deck)
        entry = dict(previous) if isinstance(previous, Mapping) else {}
        entry["corrections"] = {"sha256": hashlib.sha256(data).hexdigest(), "row_count": count}
        decks[deck] = entry
    for deck, (data, _count) in payloads.items():
        rating_release_gate._atomic_write_bytes(folder / f"{deck}{CORRECTIONS_SUFFIX}.jsonl", data)
    _write_manifest(manifest_path, decks)
    return {deck: count for deck, (_data, count) in payloads.items()}
