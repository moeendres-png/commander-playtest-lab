"""Run manifest and verification replay for SIMULATE experiments (#1928).

Stores a deterministic reproducibility manifest (``run_manifest.json``) and
sample-based replay verification results (``verification.json``) alongside each
experiment folder without modifying SQLite schema or original run results.
"""

from __future__ import annotations

import contextlib
import importlib.metadata
import json
import os
import re
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Final

from . import play, series_record
from .games import games_folder
from .run_modes import infer_run_mode
from .store import now_utc
from .table_spec import sha256_of

SCHEMA_MANIFEST: Final = "studio-run-manifest-1"
SCHEMA_HISTORICAL_MANIFEST: Final = "studio-run-manifest-2"
SCHEMA_VERIFICATION: Final = "studio-run-verification-1"
DEFAULT_SAMPLE_K: Final = 3

_EXP_ID_RE: Final = re.compile(r"^[A-Za-z0-9._-]+$")
_SHA256_RE: Final = re.compile(r"[0-9a-f]{64}")
_CHECKED_AT_RE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_RECEIPT_FIELDS: Final = frozenset(
    {
        "schema",
        "data_class",
        "status",
        "label",
        "matched",
        "total",
        "mismatched_seeds",
        "deck_hash_mismatches",
        "checked_at",
        "manifest_sha256",
    }
)
ReplayFn = Callable[[Mapping[str, object], Mapping[str, object]], str | None]


def _validate_experiment_id(experiment_id: str) -> str:
    if not experiment_id or not _EXP_ID_RE.fullmatch(experiment_id) or ".." in experiment_id:
        raise ValueError(f"Ungültige Experiment-ID: {experiment_id!r}")
    return experiment_id


def _experiment_dir(data_folder: str | Path, experiment_id: str) -> Path:
    own_id = _validate_experiment_id(experiment_id)
    return games_folder(data_folder) / "experiments" / own_id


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


def _read_json_dict(path: Path) -> dict[str, object] | None:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return raw if isinstance(raw, dict) else None


def _studio_code_version() -> dict[str, object]:
    try:
        pkg_version: str | None = importlib.metadata.version("commander-playtest-lab")
    except importlib.metadata.PackageNotFoundError:
        pkg_version = None
    git_commit: str | None = None
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode == 0:
            candidate = proc.stdout.strip()
            if candidate:
                git_commit = candidate
    except (OSError, subprocess.SubprocessError):
        git_commit = None
    return {
        "package_version": pkg_version,
        "git_commit": git_commit,
    }


def _journal_samples(data_folder: str | Path, series_id: str | None) -> list[dict[str, object]]:
    if not series_id:
        return []
    try:
        journal_path = series_record.series_folder(data_folder, series_id) / "journal.jsonl"
    except ValueError:
        return []
    if not journal_path.is_file():
        return []
    samples: list[dict[str, object]] = []
    try:
        lines = journal_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for line in lines:
        text = line.strip()
        if not text:
            continue
        try:
            entry = json.loads(text)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        sha = entry.get("semantic_transcript_sha256")
        if not isinstance(sha, str) or not sha:
            continue
        samples.append(
            {
                "seed": entry.get("seed"),
                "arm": entry.get("arm"),
                "seat": entry.get("seat"),
                "game_key": entry.get("game_key"),
                "semantic_transcript_sha256": sha,
            }
        )
    samples.sort(
        key=lambda item: (str(item.get("seed")), str(item.get("arm")), str(item.get("seat")))
    )
    return samples


def build_run_manifest(
    detail: Mapping[str, object],
    data_folder: str | Path,
    *,
    journal_entries: Sequence[Mapping[str, object]] | None = None,
) -> dict[str, object]:
    """Legacy replay-write format, not a source of historical provenance."""
    return _build_run_manifest(
        detail,
        data_folder,
        schema=SCHEMA_MANIFEST,
        code_version=_studio_code_version(),
        policy_provenance={"policy_version": play.POLICY_VERSION},
        journal_entries=journal_entries,
    )


def project_historical_manifest(
    detail: Mapping[str, object], data_folder: str | Path
) -> dict[str, object]:
    """Read-time projection from stored run inputs, never from the reader's environment."""
    provenance = detail.get("provenance")
    return _build_run_manifest(
        detail,
        data_folder,
        schema=SCHEMA_HISTORICAL_MANIFEST,
        # The existing run writers do not capture the Studio commit or package version.
        code_version={"git_commit": None, "package_version": None},
        policy_provenance={
            # Reference only the policies observed in the stored result, not a claim that
            # the entire run used one version, even if only one version was recorded.
            "policy_version": None,
            "recorded_decision_policies": (
                provenance.get("recorded_decision_policies")
                if isinstance(provenance, Mapping)
                else None
            ),
        },
    )


def _build_run_manifest(
    detail: Mapping[str, object],
    data_folder: str | Path,
    *,
    schema: str,
    code_version: Mapping[str, object],
    policy_provenance: Mapping[str, object],
    journal_entries: Sequence[Mapping[str, object]] | None = None,
) -> dict[str, object]:
    experiment_id = str(detail.get("experiment_id") or "")
    exp_raw = detail.get("experiment")
    exp_meta: Mapping[str, object] = exp_raw if isinstance(exp_raw, Mapping) else {}
    res_raw = detail.get("result")
    result_meta: Mapping[str, object] = res_raw if isinstance(res_raw, Mapping) else {}
    prov_raw = detail.get("provenance")
    provenance: Mapping[str, object] = prov_raw if isinstance(prov_raw, Mapping) else {}
    arms_obj = detail.get("arms")
    arms_raw: Sequence[object] = arms_obj if isinstance(arms_obj, Sequence) else ()
    arms = [
        {
            "role": arm.get("role"),
            "arm_index": arm.get("arm_index"),
            "revision_id": arm.get("revision_id"),
            "deck_hash": arm.get("deck_hash"),
        }
        for arm in arms_raw
        if isinstance(arm, Mapping)
    ]
    series_id = result_meta.get("series_id")
    if journal_entries is not None:
        samples = [
            {
                "seed": entry.get("seed"),
                "arm": entry.get("arm"),
                "seat": entry.get("seat"),
                "game_key": entry.get("game_key"),
                "semantic_transcript_sha256": entry.get("semantic_transcript_sha256"),
            }
            for entry in journal_entries
            if isinstance(entry.get("semantic_transcript_sha256"), str)
            and entry.get("semantic_transcript_sha256")
        ]
    else:
        samples = _journal_samples(
            data_folder, str(series_id) if isinstance(series_id, str) and series_id else None
        )

    plan_raw = detail.get("plan")
    plan_dict: Mapping[str, object] = plan_raw if isinstance(plan_raw, Mapping) else {}
    mode = infer_run_mode(
        run_mode=detail.get("run_mode") or plan_dict.get("run_mode"),
        purpose=detail.get("purpose") or plan_dict.get("purpose"),
        stop_rule=plan_dict.get("stop_rule"),
    )
    body: dict[str, object] = {
        "schema": schema,
        "data_class": "SIMULATED_RESULT",
        "experiment_id": experiment_id,
        "plan_sha": exp_meta.get("plan_sha"),
        "run_mode": mode,
        "method_declaration": detail.get("method_declaration"),
        "seeds": detail.get("seeds"),
        "table_hash": detail.get("table_hash"),
        "arms": arms,
        "provenance": {
            "engine_pin": provenance.get("engine_pin"),
            "bridge_jar_sha256": provenance.get("bridge_jar_sha256"),
            "bridge_state": provenance.get("bridge_state"),
            "pilot_fingerprint": provenance.get("pilot_fingerprint"),
            **policy_provenance,
        },
        "code_version": dict(code_version),
        "transcript_samples": samples,
    }
    body["manifest_sha256"] = sha256_of(body)
    return body


def save_run_manifest(
    data_folder: str | Path, experiment_id: str, manifest: Mapping[str, object]
) -> Path:
    """Persist ``run_manifest.json`` atomically under the experiment directory."""
    path = _experiment_dir(data_folder, experiment_id) / "run_manifest.json"
    return _atomic_write_json(path, manifest)


def load_run_manifest(data_folder: str | Path, experiment_id: str) -> dict[str, object] | None:
    """Load ``run_manifest.json`` if present and valid."""
    path = _experiment_dir(data_folder, experiment_id) / "run_manifest.json"
    return _read_json_dict(path)


def save_verification(
    data_folder: str | Path, experiment_id: str, verification: Mapping[str, object]
) -> Path:
    """Persist ``verification.json`` atomically under the experiment directory."""
    path = _experiment_dir(data_folder, experiment_id) / "verification.json"
    return _atomic_write_json(path, verification)


def load_verification(data_folder: str | Path, experiment_id: str) -> dict[str, object] | None:
    """Load ``verification.json`` if present and valid."""
    path = _experiment_dir(data_folder, experiment_id) / "verification.json"
    return _read_json_dict(path)


def load_historical_verification(
    data_folder: str | Path, experiment_id: str, manifest: Mapping[str, object]
) -> dict[str, object] | None:
    """Expose a receipt only if the matching, intact v2 manifest was actually saved."""
    digest = manifest.get("manifest_sha256")
    if manifest.get("schema") != SCHEMA_HISTORICAL_MANIFEST or not isinstance(digest, str):
        return None
    verification = load_verification(data_folder, experiment_id)
    if (
        verification is None
        or verification.get("schema") != SCHEMA_VERIFICATION
        or verification.get("experiment_id", experiment_id) != experiment_id
        or verification.get("manifest_sha256") != digest
    ):
        return None
    saved = load_run_manifest(data_folder, experiment_id)
    if (
        saved is None
        or saved.get("schema") != SCHEMA_HISTORICAL_MANIFEST
        or saved.get("experiment_id") != experiment_id
        or saved.get("manifest_sha256") != digest
    ):
        return None
    try:
        saved_digest = sha256_of(
            {key: value for key, value in saved.items() if key != "manifest_sha256"}
        )
    except (ValueError, RecursionError):
        return None
    if saved_digest != digest or not _valid_historical_receipt(verification, manifest):
        return None
    return verification


def _ordered_members(values: Sequence[object], source: Iterable[object]) -> bool:
    """Match without inventing seed/arm associations, retaining repeated values and order."""
    remaining = iter(source)
    return all(
        any(type(observed) is type(value) and observed == value for observed in remaining)
        for value in values
    )


def _valid_historical_receipt(
    receipt: Mapping[str, object], manifest: Mapping[str, object]
) -> bool:
    """Validate the writer's verification-1 contract, not the fact of a replay.

    Never reinterpret a claimed outcome or forward unknown metadata to an export. In
    particular JSON's permissive nonfinite constants cannot appear in any admitted field.
    """
    if receipt.keys() - {"experiment_id"} != _RECEIPT_FIELDS:
        return False
    checked_at = receipt["checked_at"]
    if (
        receipt["data_class"] != "SIMULATED_RESULT"
        or not isinstance(checked_at, str)
        or not _CHECKED_AT_RE.fullmatch(checked_at)
    ):
        return False
    try:
        datetime.fromisoformat(checked_at)
    except ValueError:
        return False

    matched, total = receipt["matched"], receipt["total"]
    samples = manifest.get("transcript_samples")
    if (
        type(matched) is not int
        or type(total) is not int
        or not isinstance(samples, list)
        or not 0 <= matched <= total <= len(samples)
        or (total == 0 and samples)
    ):
        return False
    seeds, decks = receipt["mismatched_seeds"], receipt["deck_hash_mismatches"]
    arms = manifest.get("arms")
    if (
        not isinstance(seeds, list)
        or any(seed is not None and type(seed) is not int for seed in seeds)
        or not isinstance(decks, list)
        or any(not isinstance(deck, str) or not deck for deck in decks)
        or not isinstance(arms, list)
        or not _ordered_members(
            decks, (arm.get("revision_id") for arm in arms if isinstance(arm, Mapping))
        )
    ):
        return False

    status, label = receipt["status"], receipt["label"]
    if status == "UNKNOWN":
        return (
            matched == 0
            and not seeds
            and not decks
            and label
            == (
                "UNBEKANNT (kein aktiver Replay-Runner)"
                if total
                else "UNBEKANNT (keine Transkript-Stichproben)"
            )
        )
    if status == "ABWEICHUNG" and label == "ABWEICHUNG (Deck-Hash geändert)":
        return matched == 0 and not seeds and bool(decks)

    # A callback ran for this receipt shape. The selected prefix must cover every
    # claimed comparison, and each named mismatch must belong to that prefix.
    selected = samples[:total]
    if (
        not total
        or len(seeds) != total - matched
        or not _ordered_members(
            seeds, (sample.get("seed") for sample in selected if isinstance(sample, Mapping))
        )
    ):
        return False
    for sample in selected:
        sha = sample.get("semantic_transcript_sha256") if isinstance(sample, Mapping) else None
        if not isinstance(sha, str) or not _SHA256_RE.fullmatch(sha):
            return False
    if seeds or decks:
        return status == "ABWEICHUNG" and label == f"ABWEICHUNG ({len(seeds)}/{total} Seeds)"
    return status == "REPRODUZIERT" and label == f"REPRODUZIERT {matched}/{total}"


def verify_manifest_replay(
    manifest: Mapping[str, object],
    *,
    k: int = DEFAULT_SAMPLE_K,
    replay_fn: ReplayFn | None = None,
    current_deck_hashes: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Verify reproducibility by replaying up to ``k`` sampled games from ``manifest``.

    Never alters the original experiment result. Returns ``REPRODUZIERT`` when all
    checked samples and deck hashes match, ``ABWEICHUNG`` when any sample or deck
    hash diverges, or ``UNKNOWN`` when no samples or replay runner are available.
    """
    if k < 1:
        raise ValueError("Stichprobengröße k muss mindestens 1 sein")
    deck_mismatches: list[str] = []
    if current_deck_hashes is not None:
        arms_obj = manifest.get("arms")
        arms: Sequence[object] = arms_obj if isinstance(arms_obj, Sequence) else ()
        for arm in arms:
            if not isinstance(arm, Mapping):
                continue
            rev_id = str(arm.get("revision_id") or "")
            expected_hash = arm.get("deck_hash")
            if (
                rev_id
                and rev_id in current_deck_hashes
                and current_deck_hashes[rev_id] != expected_hash
            ):
                deck_mismatches.append(rev_id)

    samples_raw = manifest.get("transcript_samples")
    samples = (
        [s for s in samples_raw if isinstance(s, Mapping)]
        if isinstance(samples_raw, Sequence)
        else []
    )
    selected = samples[:k]
    if not selected:
        status = "ABWEICHUNG" if deck_mismatches else "UNKNOWN"
        return {
            "schema": SCHEMA_VERIFICATION,
            "data_class": "SIMULATED_RESULT",
            "status": status,
            "label": (
                "ABWEICHUNG (Deck-Hash geändert)"
                if deck_mismatches
                else "UNBEKANNT (keine Transkript-Stichproben)"
            ),
            "matched": 0,
            "total": 0,
            "mismatched_seeds": [],
            "deck_hash_mismatches": deck_mismatches,
            "checked_at": now_utc(),
            "manifest_sha256": manifest.get("manifest_sha256"),
        }

    if replay_fn is None:
        status = "ABWEICHUNG" if deck_mismatches else "UNKNOWN"
        return {
            "schema": SCHEMA_VERIFICATION,
            "data_class": "SIMULATED_RESULT",
            "status": status,
            "label": (
                "ABWEICHUNG (Deck-Hash geändert)"
                if deck_mismatches
                else "UNBEKANNT (kein aktiver Replay-Runner)"
            ),
            "matched": 0,
            "total": len(selected),
            "mismatched_seeds": [],
            "deck_hash_mismatches": deck_mismatches,
            "checked_at": now_utc(),
            "manifest_sha256": manifest.get("manifest_sha256"),
        }

    matched = 0
    mismatched_seeds: list[object] = []
    for sample in selected:
        expected_sha = sample.get("semantic_transcript_sha256")
        actual_sha = replay_fn(manifest, sample)
        if isinstance(actual_sha, str) and actual_sha == expected_sha:
            matched += 1
        else:
            mismatched_seeds.append(sample.get("seed"))

    total = len(selected)
    if matched == total and not deck_mismatches:
        status = "REPRODUZIERT"
        label = f"REPRODUZIERT {matched}/{total}"
    else:
        status = "ABWEICHUNG"
        label = f"ABWEICHUNG ({len(mismatched_seeds)}/{total} Seeds)"
    return {
        "schema": SCHEMA_VERIFICATION,
        "data_class": "SIMULATED_RESULT",
        "status": status,
        "label": label,
        "matched": matched,
        "total": total,
        "mismatched_seeds": mismatched_seeds,
        "deck_hash_mismatches": deck_mismatches,
        "checked_at": now_utc(),
        "manifest_sha256": manifest.get("manifest_sha256"),
    }
