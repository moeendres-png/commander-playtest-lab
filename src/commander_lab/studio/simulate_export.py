"""One-click result report of a stored SIMULATE run (#1929, SIMULATE B13).

A stored run is an indexed experiment (or legacy series): its plan record
(``games/experiments/<id>/plan.json``), its paired series file
(``games/<series_id>.paired.json``) and its series manifest
(``games/series/<id>/manifest.json``, B12). This module renders exactly that
stored state — aggregated read-only by :func:`deck_series.experiment_detail`,
the same computation the result views use — into one self-contained HTML file
plus a JSON file with the same numbers, so a run can be read and shared
without Studio access.

Data honesty: every value comes from the stored run; what is not stored is
shown as missing (``None`` in JSON, "nicht gespeichert" in HTML), never
invented or derived. Every output carries the ``SIMULATED_RESULT`` framing and
the run's stored validity statement verbatim; no number stands without its
n/N. The export is a local file (or a local download via the web route): no
hosting, no upload, no network (AGENTS.md section 12).
"""

from __future__ import annotations

import html
import json
import os
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from . import deck_series, paired_comparison, series_record
from .look_design import FUTILITY_STOP
from .store import StudioStore

SCHEMA_EXPORT: Final = "studio-simulate-export-1"
DATA_CLASS: Final = "SIMULATED_RESULT"
#: The fixed framing sentence of every report head; the run-specific validity
#: statement of the stored validity block follows it verbatim.
FRAMING_SENTENCE: Final = (
    "SIMULATED_RESULT — Ergebnis einer Simulation (KI-Piloten, Engine XMage). "
    "Keine Aussage über echte Spielstärke oder menschliches Spiel."
)
_MAX_MANIFEST_BYTES: Final = 2_000_000


def _shows_decision(method: object) -> bool:
    return (
        isinstance(method, Mapping)
        and method.get("mode") == "decide"
        and method.get("shows_significance") is True
    )


def build_run_report(
    store: StudioStore, data_folder: str | Path, experiment_id: str
) -> dict[str, object]:
    """The export report of one stored run, from the stored state only.

    Raises ``ValueError`` for an id the index cannot hold and ``KeyError`` for
    an id the index does not hold. Read-only: writes no row and no file.
    """
    if not deck_series.valid_index_id(experiment_id):
        raise ValueError(f"ungültige Experiment-ID: {experiment_id!r}")
    detail = deck_series.experiment_detail(store, data_folder, experiment_id)
    if detail is None:
        raise KeyError(experiment_id)
    entry = detail["result"]
    if not isinstance(entry, dict):
        raise ValueError(f"Ergebnis-Eintrag ist keine Map: {experiment_id!r}")
    experiment = detail["experiment"] if isinstance(detail["experiment"], dict) else None
    series_id = str(entry["series_id"])
    plan = detail["plan"] if isinstance(detail["plan"], dict) else None
    table = detail["table"] if isinstance(detail["table"], dict) else None
    validity_block = (
        entry["validity_block"] if isinstance(entry.get("validity_block"), dict) else None
    )
    manifest = _manifest_summary(data_folder, series_id)
    controls = _controls(detail, entry, data_folder, series_id)
    method = detail.get("method_declaration")
    shows_decision = _shows_decision(method)
    stop_reason = entry["stop_reason"]
    if not shows_decision:
        if stop_reason == "BUDGET_EXHAUSTED":
            stop_reason = "Pair budget reached"
        elif stop_reason == FUTILITY_STOP:
            stop_reason = "Stopped early: a decision within the budget had become unlikely"
        elif isinstance(stop_reason, str) and (
            stop_reason == "DECIDED" or stop_reason.startswith("DECIDED_")
        ):
            if not isinstance(method, Mapping) or method.get("mode") not in ("estimate", "explore"):
                stop_reason = "Recorded stopping rule reached (method unknown)"
            else:
                stop_reason = (
                    "Pair budget reached"
                    if entry["pairs_attempted"] == entry["pairs_planned"]
                    else "Planned stopping rule reached"
                )
    report: dict[str, object] = {
        "schema": SCHEMA_EXPORT,
        "data_class": DATA_CLASS,
        "kind": "simulate_run_report",
        "framing_sentence": FRAMING_SENTENCE,
        "run": {
            "experiment_id": detail["experiment_id"],
            "series_id": series_id,
            "status": entry["status"],
            "status_text": entry["status_text"],
            "counts_as_result": entry["counts_as_result"],
            "created_at": detail["created_at"],
            "legacy": detail["legacy"],
            "legacy_identity": entry.get("legacy_identity"),
            "plan_state": detail["plan_state"],
        },
        "question": {
            "question": detail["question"],
            "question_kind": experiment.get("question_kind") if experiment else None,
            "purpose": detail["purpose"],
            "run_mode": detail.get("run_mode"),
            "method_declaration": method,
            "deck_id": detail["deck_id"],
        },
        "plan": {
            "plan_sha": experiment.get("plan_sha") if experiment else None,
            "table_hash": detail["table_hash"],
            "fields": plan,
            "table": table,
            "tested_seats": detail["tested_seats"],
            "seeds": detail["seeds"],
            "plan_units": entry.get("plan_units"),
            "plan_units_match_result": entry.get("plan_units_match_result"),
        },
        "policies": {
            "pilot_fingerprint": _provenance(detail).get("pilot_fingerprint"),
            "pilots": entry["pilots"],
            "table_pilot": table.get("pilot") if isinstance(table, dict) else None,
        },
        "arms": detail["arms"],
        "conditions_line": _build_conditions_line(detail, entry, validity_block),
        "results": {
            "pairs_planned": entry["pairs_planned"],
            "pairs_completed": entry["pairs_completed"],
            "pairs_derived": _pairs_derived(entry),
            "pairs_attempted": entry["pairs_attempted"],
            "pairs_censored": entry["pairs_censored"],
            "difference_pp": entry["difference_pp"],
            "difference_ci95_pp": entry["difference_ci95_pp"],
            "decision_ci_pp": entry["decision_ci_pp"] if shows_decision else None,
            "decision_level_pct": entry["decision_level_pct"] if shows_decision else None,
            "stop_reason": stop_reason,
            "seeds_completed": entry["seeds"],
            "table_size": entry["table_size"],
            "table_size_check": entry["table_size_check"],
            "table_size_source": entry["table_size_source"],
            "slot_alignment_state": entry["slot_alignment_state"],
            "identity_acceptance": entry.get("identity_acceptance"),
            "error": entry["error"],
        },
        "controls": controls,
        "validity_block": validity_block,
        "consistency_table": entry["consistency_table"],
        "manifest": manifest,
        "run_manifest": detail.get("run_manifest"),
        "verification": detail.get("verification"),
        "provenance": {
            **_provenance(detail),
            "bridge_jar_sha256s": entry["bridge_jar_sha256s"],
            "bridge_qualification_states": entry["bridge_qualification_states"],
            "covered_by_sealed_epoch": entry["covered_by_sealed_epoch"],
            "sources": detail["sources"],
        },
        "decision": (
            {
                "decision": experiment.get("decision"),
                "decision_text": experiment.get("decision_text"),
                "decision_at": experiment.get("decision_at"),
                "decision_note": experiment.get("decision_note"),
                "decision_tested": experiment.get("decision_tested"),
            }
            if experiment
            else None
        ),
    }
    completeness = _completeness(report)
    report["completeness"] = completeness
    report["complete"] = all(bool(item["present"]) for item in completeness)
    return report


def _provenance(detail: Mapping[str, object]) -> dict[str, object]:
    raw = detail.get("provenance")
    return dict(raw) if isinstance(raw, dict) else {}


def _manifest_summary(data_folder: str | Path, series_id: str) -> dict[str, object]:
    """The stored series manifest (B12), summarised; missing stays missing."""
    try:
        folder = series_record.series_folder(data_folder, series_id)
    except ValueError:
        return {"present": False, "readable": False}
    path = folder / "manifest.json"
    if not path.is_file():
        return {"present": False, "readable": False}
    try:
        if path.stat().st_size > _MAX_MANIFEST_BYTES:
            return {"present": True, "readable": False}
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {"present": True, "readable": False}
    if not isinstance(raw, dict):
        return {"present": True, "readable": False}
    games = raw.get("games")
    return {
        "present": True,
        "readable": True,
        "schema": raw.get("schema"),
        "series_id": raw.get("series_id"),
        "game_key_schema": raw.get("game_key_schema") or series_record.LEGACY_GAME_KEY_SCHEMA,
        "created_at": raw.get("created_at"),
        "table_hash": raw.get("table_hash"),
        "games_named": len(games) if isinstance(games, list) else None,
        "sha256": series_record.file_sha256(path),
    }


def _controls(
    detail: Mapping[str, object],
    entry: Mapping[str, object],
    data_folder: str | Path,
    series_id: str,
) -> list[dict[str, object]]:
    """The checks the stored run itself carries, as PASS/FAIL rows.

    A check the stored state cannot decide is ``UNKNOWN``, never PASS
    (AGENTS.md section 4); a bridge result ahead of the sealed epoch is
    ``NOT_SEALED``, never PASS either.
    """
    controls: list[dict[str, object]] = []
    plan_state = detail.get("plan_state")
    if entry.get("status") == "plan_mismatch":
        controls.append(
            {
                "key": "plan_integrity",
                "label": "Plan-Integrität (Plan-SHA stimmt mit Plan und Serie überein)",
                "status": "FAIL",
                "detail": "entry.status=plan_mismatch: Serie und Plan stimmen nicht überein (das Ergebnis zählt nicht für diesen Plan)",
            }
        )
    elif plan_state == "intact":
        controls.append(
            {
                "key": "plan_integrity",
                "label": "Plan-Integrität (Plan-SHA stimmt mit Plan und Serie überein)",
                "status": "PASS",
                "detail": "plan_state=intact",
            }
        )
    elif plan_state == "mismatch":
        controls.append(
            {
                "key": "plan_integrity",
                "label": "Plan-Integrität (Plan-SHA stimmt mit Plan und Serie überein)",
                "status": "FAIL",
                "detail": "plan_state=mismatch: das Ergebnis zählt nicht für diesen Plan",
            }
        )
    elif plan_state == "legacy":
        controls.append(
            {
                "key": "plan_integrity",
                "label": "Plan-Integrität (Plan-SHA stimmt mit Plan und Serie überein)",
                "status": "UNKNOWN",
                "detail": "Alt-Serie ohne Plan (vor #1658): keine Plan-SHA gespeichert",
            }
        )
    else:
        controls.append(
            {
                "key": "plan_integrity",
                "label": "Plan-Integrität (Plan-SHA stimmt mit Plan und Serie überein)",
                "status": "UNKNOWN",
                "detail": f"plan_state={plan_state}: Plan-Datei fehlt oder unlesbar",
            }
        )
    guard: dict[str, object] | None = None
    guard_error: str | None = None
    try:
        guard = series_record.series_guard(data_folder, series_id)
    except (series_record.ManifestMismatch, OSError, ValueError) as error:
        guard = None
        guard_error = type(error).__name__
    if guard_error is not None:
        controls.append(
            {
                "key": "determinism_guard",
                "label": "Determinismus-Wächter (gleicher Spielschlüssel, gleiches Transkript)",
                "status": "UNKNOWN",
                "detail": f"Journal/Manifest nicht prüfbar ({guard_error})",
            }
        )
    elif guard is None:
        controls.append(
            {
                "key": "determinism_guard",
                "label": "Determinismus-Wächter (gleicher Spielschlüssel, gleiches Transkript)",
                "status": "UNKNOWN",
                "detail": "kein Journal gespeichert (nichts gespielt oder Chunk-Pfad)",
            }
        )
    elif guard["violation"]:
        controls.append(
            {
                "key": "determinism_guard",
                "label": "Determinismus-Wächter (gleicher Spielschlüssel, gleiches Transkript)",
                "status": "FAIL",
                "detail": "DETERMINISM_VIOLATION im Journal",
            }
        )
    elif guard["unguarded"] is None:
        controls.append(
            {
                "key": "determinism_guard",
                "label": "Determinismus-Wächter (gleicher Spielschlüssel, gleiches Transkript)",
                "status": "UNKNOWN",
                "detail": "kein abgeschlossenes Spiel im Journal: nichts vergleichbar",
            }
        )
    else:
        controls.append(
            {
                "key": "determinism_guard",
                "label": "Determinismus-Wächter (gleicher Spielschlüssel, gleiches Transkript)",
                "status": "PASS",
                "detail": (
                    f"keine Verletzung; unbewacht {guard['unguarded']} von "
                    f"{guard['finished']} abgeschlossenen Spielen; "
                    f"vergleichbare Schlüssel: {guard['comparable_keys']}"
                ),
            }
        )
    table_check = entry.get("table_size_check")
    if table_check == "consistent":
        controls.append(
            {
                "key": "table_size_check",
                "label": "Tischgröße (Plan gegen gespielte Partien geprüft)",
                "status": "PASS",
                "detail": f"Tischgröße {entry.get('table_size')} ({entry.get('table_size_source')})",
            }
        )
    elif table_check == "mismatch":
        controls.append(
            {
                "key": "table_size_check",
                "label": "Tischgröße (Plan gegen gespielte Partien geprüft)",
                "status": "FAIL",
                "detail": "gespielte Partien zeigen eine andere oder mehrere Tischgrößen",
            }
        )
    else:
        controls.append(
            {
                "key": "table_size_check",
                "label": "Tischgröße (Plan gegen gespielte Partien geprüft)",
                "status": "UNKNOWN",
                "detail": f"Prüfung: {table_check}",
            }
        )
    acceptance = paired_comparison.read_result_identity_acceptance(
        entry,
        counts_as_result=(
            entry.get("counts_as_result") is True
            and entry.get("legacy_identity") is False
            and entry.get("plan_units_match_result") is True
        ),
    )
    if acceptance.get("status") == "VERIFIED":
        controls.append(
            {
                "key": "identity_acceptance",
                "label": "Identitäts-Acceptance (erwartete Revision/Hash/Engine/Bridge/Pilot geprüft)",
                "status": "PASS",
                "detail": f"VERIFIED, {acceptance.get('games_checked')} Partien geprüft",
            }
        )
    elif acceptance.get("status") == "MISMATCH":
        controls.append(
            {
                "key": "identity_acceptance",
                "label": "Identitäts-Acceptance (erwartete Revision/Hash/Engine/Bridge/Pilot geprüft)",
                "status": "FAIL",
                "detail": f"MISMATCH: {acceptance.get('mismatched')}",
            }
        )
    else:
        controls.append(
            {
                "key": "identity_acceptance",
                "label": "Identitäts-Acceptance (erwartete Revision/Hash/Engine/Bridge/Pilot geprüft)",
                "status": "UNKNOWN",
                "detail": (
                    "UNKNOWN/legacy: keine qualifizierte Exact-Revision-Acceptance "
                    f"(fehlend: {acceptance.get('missing')}; "
                    f"abgelehnt: {acceptance.get('result_blockers') or '-'})"
                ),
            }
        )
    covered = entry.get("covered_by_sealed_epoch")
    states = entry.get("bridge_qualification_states")
    states_text = ", ".join(str(s) for s in states) if isinstance(states, list) and states else None
    if covered is True:
        controls.append(
            {
                "key": "bridge_qualification",
                "label": "Bridge durch die versiegelte Qualifikations-Epoche gedeckt",
                "status": "PASS",
                "detail": states_text or "covered_by_sealed_epoch=true",
            }
        )
    elif covered is False:
        controls.append(
            {
                "key": "bridge_qualification",
                "label": "Bridge durch die versiegelte Qualifikations-Epoche gedeckt",
                "status": "NOT_SEALED",
                "detail": states_text or "BRIDGE_AHEAD_OF_QUALIFICATION",
            }
        )
    else:
        controls.append(
            {
                "key": "bridge_qualification",
                "label": "Bridge durch die versiegelte Qualifikations-Epoche gedeckt",
                "status": "UNKNOWN",
                "detail": "kein Qualifikations-Stand gespeichert",
            }
        )
    return controls


def _completeness(report: Mapping[str, object]) -> list[dict[str, object]]:
    """The issue's required fields, each marked present or missing (#1929).

    Missing means: not stored in the run. The export shows the gap instead of
    filling it; ``complete`` is only true when every field is stored.
    """

    def section(key: str) -> Mapping[str, object]:
        raw = report.get(key)
        return raw if isinstance(raw, Mapping) else {}

    arms = report.get("arms")
    arms_ok = (
        isinstance(arms, list)
        and len(arms) > 0
        and all(
            isinstance(arm, Mapping)
            and isinstance(arm.get("deck_hash"), str)
            and bool(arm.get("deck_hash"))
            for arm in arms
        )
    )
    validity = section("validity_block")
    manifest = section("manifest")
    results = section("results")
    plan = section("plan")
    fields: list[tuple[str, bool]] = [
        ("Frage", bool(section("question").get("question"))),
        ("Plan (Plan-Datei)", isinstance(plan.get("fields"), Mapping)),
        ("plan_sha", bool(plan.get("plan_sha"))),
        ("Modus (purpose)", bool(section("question").get("purpose"))),
        (
            "Policies (Piloten-Fingerabdruck)",
            bool(section("policies").get("pilot_fingerprint")),
        ),
        ("Arme mit Deck-Hashes", arms_ok),
        (
            "Ergebnisse mit n/N",
            results.get("pairs_completed") is not None and results.get("pairs_planned") is not None,
        ),
        ("Ergebnisse mit CI", results.get("difference_ci95_pp") is not None),
        ("Kontrollen (PASS/FAIL)", isinstance(report.get("controls"), list)),
        ("Zensuren n/N", results.get("pairs_censored") is not None),
        ("Gültigkeitsblock", bool(validity.get("validity_statement"))),
        ("Manifest", bool(manifest.get("present") and manifest.get("readable"))),
    ]
    return [{"field": name, "present": present} for name, present in fields]


def render_report_json(report: Mapping[str, object]) -> str:
    """The JSON rendering of the report; the HTML carries the same numbers."""
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def export_run_report(
    store: StudioStore, data_folder: str | Path, experiment_id: str, out_dir: str | Path
) -> dict[str, object]:
    """Write the HTML and JSON report of a stored run into ``out_dir`` (local files).

    Returns the two paths and the completeness flag. The writes are atomic
    (temp file, then replace), like the plan writes of ``experiments``.
    """
    report = build_run_report(store, data_folder, experiment_id)
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    html_path = target / f"{experiment_id}.report.html"
    json_path = target / f"{experiment_id}.report.json"
    _write_text(html_path, render_report_html(report))
    _write_text(json_path, render_report_json(report))
    return {
        "experiment_id": experiment_id,
        "html_path": str(html_path),
        "json_path": str(json_path),
        "complete": report["complete"],
        "data_class": DATA_CLASS,
    }


def _write_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


# -- HTML rendering ------------------------------------------------------------


def _build_conditions_line(
    detail: Mapping[str, object],
    entry: Mapping[str, object],
    validity_block: Mapping[str, object] | None,
) -> str:
    """Build a compact single-line conditions label (seats, optional policy, pilot, mode, seeds)."""
    raw_seats = entry.get("table_size")
    seats = (
        f"{raw_seats} Sitze (Pod)"
        if type(raw_seats) is int and raw_seats > 0
        else "Sitze: unbekannt"
    )
    raw_policy = detail.get("mulligan_policy")
    policy = (
        f"Policy: {raw_policy.strip()}"
        if isinstance(raw_policy, str) and raw_policy.strip()
        else None
    )
    pilot = (validity_block or {}).get("pilot_fingerprint") or "unbekannt"
    mode = detail.get("run_mode") or "Unknown"
    reused = entry.get("baseline_reuse")
    reused_count = reused.get("reused_count") if isinstance(reused, Mapping) else None
    if isinstance(reused_count, int | float) and not isinstance(reused_count, bool):
        seed_origin = "wiederverwendet" if int(reused_count) > 0 else "frisch"
    else:
        seed_origin = "unbekannt"
    parts = [seats, policy, f"Pilot: {pilot}", f"Modus: {mode}", f"Seeds: {seed_origin}"]
    line = " · ".join(part for part in parts if part is not None)
    derived = _pairs_derived(entry)
    if derived:
        line += (
            f" · Paare: {_val(entry.get('pairs_completed'))} ausgewertet, davon {derived} "
            "mit abgeleiteter, nicht gespielter Variante"
        )
    return line


def _pairs_derived(entry: Mapping[str, object]) -> int | None:
    """Completed pairs whose variant game was copied (#2523); ``None`` when the run says nothing."""
    summary = entry.get("derived_games")
    count = summary.get("derived_count") if isinstance(summary, Mapping) else None
    return count if type(count) is int else None


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _num(value: object) -> str:
    """A number exactly as the JSON rendering writes it (same digits)."""
    if isinstance(value, bool) or value is None:
        return _missing()
    if isinstance(value, (int, float)):
        return json.dumps(value)
    return _esc(value)


def _missing() -> str:
    return "nicht gespeichert (unbekannt)"


def _val(value: object) -> str:
    if value is None:
        return _missing()
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if isinstance(value, (int, float)):
        return _num(value)
    if isinstance(value, (list, tuple)):
        if not value:
            return _missing()
        return ", ".join(_val(item) for item in value)
    if isinstance(value, dict):
        return _esc(json.dumps(value, ensure_ascii=False))
    return _esc(value)


def _interval(value: object) -> str:
    if (
        isinstance(value, (list, tuple))
        and len(value) == 2
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    ):
        return f"{_num(value[0])} bis {_num(value[1])}"
    return _val(value)


def _row(label: str, value: object, *, raw_html: bool = False) -> str:
    rendered = str(value) if raw_html else _val(value)
    return f"<tr><th>{_esc(label)}</th><td>{rendered}</td></tr>"


def _section(title: str, rows: str) -> str:
    return f"<section><h2>{_esc(title)}</h2><table>{rows}</table></section>"


def render_report_html(report: Mapping[str, object]) -> str:
    """The self-contained HTML rendering: inline CSS only, no script, no
    external reference — readable offline, exactly the report's numbers."""

    def section(key: str) -> Mapping[str, object]:
        raw = report.get(key)
        return raw if isinstance(raw, Mapping) else {}

    run = section("run")
    question = section("question")
    plan = section("plan")
    fields_raw = plan.get("fields")
    plan_fields: Mapping[str, object] = fields_raw if isinstance(fields_raw, Mapping) else {}
    policies = section("policies")
    results = section("results")
    validity = section("validity_block")
    manifest = section("manifest")
    provenance = section("provenance")
    code = section("run_manifest").get("code_version")
    code_version: Mapping[str, object] = code if isinstance(code, Mapping) else {}
    decision = section("decision")
    arms_raw = report.get("arms")
    arms: list[object] = arms_raw if isinstance(arms_raw, list) else []
    controls_raw = report.get("controls")
    controls: list[object] = controls_raw if isinstance(controls_raw, list) else []
    completeness_raw = report.get("completeness")
    completeness: list[object] = completeness_raw if isinstance(completeness_raw, list) else []
    seeds_raw = plan.get("seeds")
    seeds: Mapping[str, object] = seeds_raw if isinstance(seeds_raw, Mapping) else {}
    validity_statement = validity.get("validity_statement")
    statement_html = (
        f'<p class="validity">{_esc(validity_statement)}</p>'
        if isinstance(validity_statement, str) and validity_statement
        else f'<p class="validity">{_esc(FRAMING_SENTENCE)} Gültigkeits-Satz des Laufs: '
        f"{_missing()}.</p>"
    )
    arm_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _val(arm.get("role") if isinstance(arm, Mapping) else None),
            _val(arm.get("revision_id") if isinstance(arm, Mapping) else None),
            _val(arm.get("deck_hash") if isinstance(arm, Mapping) else None),
        )
        for arm in arms
    )
    arms_section = (
        "<section><h2>Arme</h2><table><tr><th>Rolle</th><th>Revision</th>"
        f"<th>Deck-Hash</th></tr>{arm_rows}</table></section>"
        if arms
        else _section("Arme", _row("Arme", None))
    )
    control_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _val(c.get("label") if isinstance(c, Mapping) else None),
            _val(c.get("status") if isinstance(c, Mapping) else None),
            _val(c.get("detail") if isinstance(c, Mapping) else None),
        )
        for c in controls
    )
    controls_section = (
        "<section><h2>Kontrollen</h2><table><tr><th>Kontrolle</th><th>Ergebnis</th>"
        f"<th>Detail</th></tr>{control_rows}</table></section>"
    )
    completeness_rows = "".join(
        _row(
            str(item.get("field") if isinstance(item, Mapping) else "?"),
            "vorhanden" if isinstance(item, Mapping) and item.get("present") else "FEHLT",
        )
        for item in completeness
    )
    censored = results.get("pairs_censored")
    attempted = results.get("pairs_attempted")
    censored_text = (
        f"{_num(censored)} von {_num(attempted)} versuchten Paaren"
        if isinstance(censored, int) and isinstance(attempted, int)
        else _val(censored)
    )
    completed = results.get("pairs_completed")
    planned = results.get("pairs_planned")
    pairs_text = (
        f"{_num(completed)} von {_num(planned)} geplanten Paaren"
        if isinstance(completed, int) and isinstance(planned, int)
        else _val(completed)
    )
    if results.get("pairs_derived"):
        pairs_text += (
            f", davon {_num(results['pairs_derived'])} mit abgeleiteter, nicht gespielter Variante"
        )
    consistency = report.get("consistency_table")
    consistency_html = (
        f"<section><h2>Konsistenz-Tafel</h2><pre>{_esc(json.dumps(consistency, indent=2, ensure_ascii=False))}</pre></section>"
        if isinstance(consistency, Mapping)
        else _section("Konsistenz-Tafel", _row("Konsistenz-Tafel", None))
    )
    seat_curve = validity.get("seat_curve")
    seat_curve_html = (
        f"<section><h2>Sitz-Kurve (aus dem Gültigkeitsblock)</h2><pre>{_esc(json.dumps(seat_curve, indent=2, ensure_ascii=False))}</pre></section>"
        if isinstance(seat_curve, Mapping) and seat_curve
        else ""
    )
    method_decl = question.get("method_declaration")
    mode_badge = method_decl.get("badge") if isinstance(method_decl, Mapping) else "Unknown"
    mode_summary = method_decl.get("summary") if isinstance(method_decl, Mapping) else None
    decision_rows = (
        ""
        if not _shows_decision(method_decl)
        else (
            _row("Entscheidungs-CI (pp)", _interval(results.get("decision_ci_pp")), raw_html=True)
            + _row("Entscheidungs-Niveau (%)", results.get("decision_level_pct"))
        )
    )
    verification = report.get("verification")
    verify_label = (
        verification.get("label")
        if isinstance(verification, Mapping) and verification.get("label")
        else None
    )
    verify_seeds = (
        verification.get("mismatched_seeds")
        if isinstance(verification, Mapping)
        and isinstance(verification.get("mismatched_seeds"), list)
        else None
    )
    verify_html = (
        _section(
            "Verifikations-Replay",
            _row("Status", verify_label)
            + _row(
                "Geprüfte Stichproben", f"{verification.get('matched')}/{verification.get('total')}"
            )
            + _row("Abweichende Seeds", verify_seeds or None),
        )
        if isinstance(verification, Mapping)
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>SIMULATED_RESULT — {_esc(question.get("question") or run.get("experiment_id") or "Lauf")}</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 60rem; padding: 0 1rem; }}
.banner {{ background: #7c2d12; color: #fff; padding: 0.75rem 1rem; font-weight: 700; letter-spacing: 0.05em; }}
.validity {{ border-left: 0.25rem solid #7c2d12; padding-left: 0.75rem; }}
table {{ border-collapse: collapse; width: 100%; margin-bottom: 1.5rem; }}
th, td {{ border: 1px solid #ccc; padding: 0.35rem 0.6rem; text-align: left; vertical-align: top; }}
th {{ background: #f3f4f6; width: 16rem; }}
pre {{ background: #f3f4f6; padding: 0.75rem; overflow-x: auto; }}
footer {{ color: #555; font-size: 0.85rem; }}
</style>
</head>
<body>
<div class="banner">SIMULATED_RESULT</div>
<h1>{_esc(question.get("question") or "Simulationslauf")}</h1>
<p class="conditions-line">{_esc(report.get("conditions_line") or "")}</p>
<p>{_esc(FRAMING_SENTENCE)}</p>
{statement_html}
{_section("Lauf", _row("Experiment-ID", run.get("experiment_id")) + _row("Serien-ID", run.get("series_id")) + _row("Status", run.get("status_text")) + _row("Zählt als Ergebnis", run.get("counts_as_result")) + _row("Erstellt", run.get("created_at")) + _row("Plan-Stand", run.get("plan_state")))}
{_section("Frage und Plan", _row("Frage", question.get("question")) + _row("Frage-Art", question.get("question_kind")) + _row("Modus (purpose)", question.get("purpose")) + _row("Lauf-Modus", mode_badge) + _row("Methoden-Deklaration", mode_summary) + _row("Deck", question.get("deck_id")) + _row("plan_sha", plan.get("plan_sha")) + _row("table_hash", plan.get("table_hash")) + _row("Budget (Paare)", plan_fields.get("budget_pairs")) + _row("Look alle (Paare)", plan_fields.get("look_every_pairs")) + _row("Schwelle (pp)", plan_fields.get("threshold_pp")) + _row("Signifikanz-Niveau", plan_fields.get("significance_level")) + _row("Stopp-Regel", plan_fields.get("stop_rule")) + _row("Seeds (erster/letzter/Anzahl)", f"{_val(seeds.get('first'))} / {_val(seeds.get('last'))} / {_val(seeds.get('count'))}", raw_html=True) + _row("Getestete Sitze", plan.get("tested_seats")) + _row("Tischgröße (geprüft)", results.get("table_size")) + _row("Entscheidung", decision.get("decision_text")) + _row("Entscheidung am", decision.get("decision_at")))}
{arms_section}
{_section("Policies", _row("Piloten-Fingerabdruck", policies.get("pilot_fingerprint")) + _row("Piloten", policies.get("pilots")) + _row("Tabellen-Pilot (Plan)", policies.get("table_pilot")) + _row("Aufgezeichnete Entscheidungspolicies", provenance.get("recorded_decision_policies")))}
{_section("Ergebnisse", _row("Paare abgeschlossen (n/N)", pairs_text, raw_html=True) + _row("Paare versucht", results.get("pairs_attempted")) + _row("Differenz (pp)", results.get("difference_pp")) + _row("Differenz CI95 (pp)", _interval(results.get("difference_ci95_pp")), raw_html=True) + decision_rows + _row("Stopp-Grund", results.get("stop_reason")) + _row("Fehler", results.get("error")))}
{_section("Zensuren", _row("Zensierte Paare (n/N)", censored_text, raw_html=True))}
{controls_section}
{verify_html}
{_section("Gültigkeitsblock", _row("Gültigkeits-Satz", validity.get("validity_statement")) + _row("Piloten-Fingerabdruck", validity.get("pilot_fingerprint")) + _row("Pods", validity.get("pods")) + _row("Engine-Version", validity.get("engine_version")) + _row("Piloten-Auslassungen", validity.get("pilot_omissions")))}
{seat_curve_html}
{consistency_html}
{_section("Manifest (B12)", _row("Manifest gespeichert", manifest.get("present")) + _row("Manifest lesbar", manifest.get("readable")) + _row("Manifest-Schema", manifest.get("schema")) + _row("Spielschlüssel-Schema", manifest.get("game_key_schema")) + _row("Im Manifest benannte Spiele (N)", manifest.get("games_named")) + _row("Manifest erstellt", manifest.get("created_at")) + _row("Manifest SHA-256", manifest.get("sha256")))}
{_section("Herkunft", _row("Engine-Pin", provenance.get("engine_pin")) + _row("Bridge-JAR SHA-256", provenance.get("bridge_jar_sha256")) + _row("Bridge-JAR SHA-256 (Serie)", provenance.get("bridge_jar_sha256s")) + _row("Bridge-Stand", provenance.get("bridge_state")) + _row("Bridge-Qualifikations-Stände", provenance.get("bridge_qualification_states")) + _row("Durch versiegelte Epoche gedeckt", provenance.get("covered_by_sealed_epoch")) + _row("Studio-Code-Commit", code_version.get("git_commit")) + _row("Studio-Paketversion", code_version.get("package_version")))}
{_section("Vollständigkeit (Pflichtfelder des Exports)", completeness_rows + _row("Export vollständig", report.get("complete")))}
<footer>Erzeugt aus dem gespeicherten Lauf, Export-Schema {_esc(SCHEMA_EXPORT)}. Alle Angaben sind {_esc(DATA_CLASS)}; fehlende Angaben sind als fehlend ausgewiesen, nichts ist ergänzt oder abgeleitet.</footer>
</body>
</html>
"""
