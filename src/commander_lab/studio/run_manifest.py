"""Run manifest for SIMULATE experiments (#1928): a read-time projection of the stored run inputs,
shown with the experiment and in its export. Nothing is written and no SQLite schema changes.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from . import series_record
from .run_modes import infer_run_mode
from .table_spec import sha256_of

SCHEMA_HISTORICAL_MANIFEST: Final = "studio-run-manifest-2"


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


def project_historical_manifest(
    detail: Mapping[str, object], data_folder: str | Path
) -> dict[str, object]:
    """Read-time projection from stored run inputs, never from the reader's environment."""
    provenance = detail.get("provenance")
    return _build_run_manifest(
        detail,
        data_folder,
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
    code_version: Mapping[str, object],
    policy_provenance: Mapping[str, object],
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
        "schema": SCHEMA_HISTORICAL_MANIFEST,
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
