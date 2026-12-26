"""Experiment: one question about a deck, planned in a file before the first game (B2, #1658).

An experiment names a question (package, axis, single swap), the base deck state, its variant
arm(s), the table (``TableSpec``), budget, looks, threshold, seed plan, purpose (exploration,
confirmation, control) and stop rule. The plan is resolved (deck hashes, pilot fingerprint,
seeds, ``table_hash``) and written to ``experiments/<id>/plan.json`` with its SHA-256 before
the series starts; the series carries the plan SHA into its result. A result whose plan SHA does
not match its plan file never counts. The seed register (the index) refuses a confirmation on
seeds an exploration of the same deck already used. This is the core of #1525.

The store keeps only an additive index (``experiment``, ``experiment_arm``); raw data stays in
files, and :func:`rebuild_index` rebuilds the index from plan, run, decision and the old
``*.paired.json`` files. Adopting a variant sets the deck's ``main`` branch to the variant and
writes the decision to the row and to ``decision.json`` (E15 Q2: the click is the Owner's
decision on the Chulane base; ``data/decks/chulane_current.txt`` is never touched here). Every
number of an experiment stays ``SIMULATED_RESULT``.
"""

from __future__ import annotations

import contextlib
import itertools
import json
import os
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final, Literal, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from . import paired_comparison, paired_series, start_gate
from .deck_series import (
    EXPERIMENT_ID_PATTERN,
    EXPERIMENT_SELECT,
    entry_for_experiment,
    experiments_folder,
    plan_sha,
    read_series_file,
    recorded_campaign,
    recorded_deviation,
    row_status,
    withdraw_blocked_reasons,
)
from .games import games_folder
from .launch import _precons, bridge_jar_sha256, engine_state
from .pilot_fingerprint import pilot_fingerprint
from .play import POLICY_VERSION, snapshot_deck_hash
from .run_modes import (
    RUN_MODE_PRESETS as RUN_MODE_PRESETS,
)
from .run_modes import (
    RunMode as RunMode,
)
from .run_modes import (
    StopRule as StopRule,
)
from .run_modes import (
    apply_run_mode_preset as apply_run_mode_preset,
)
from .run_modes import (
    infer_run_mode as infer_run_mode,
)
from .run_modes import (
    method_declaration as method_declaration,
)
from .store import StudioStore, now_utc
from .table_spec import TableSpec, sha256_of, table_hash

SCHEMA_PLAN: Final = "studio-experiment-plan-1"
SCHEMA_RECORD = "studio-experiment-record-1"
SCHEMA_DECISION = "studio-experiment-decision-1"
SCHEMA_WITHDRAW: Final = "studio-experiment-withdraw-1"
DATA_CLASS = "SIMULATED_RESULT"
LEGACY_QUESTION = "Alt-Serie ohne Plan (vor #1658)"
MAX_FILE_BYTES = 2_000_000
_SAFE_ID = EXPERIMENT_ID_PATTERN
_SEQ = itertools.count(1)
_SEQ_LOCK = threading.Lock()


class ArmRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision_id: str = Field(min_length=1, max_length=200)


class ExperimentPlan(BaseModel):
    """The plan as the user (web or CLI) writes it; everything else is derived from it."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_name: Literal["studio-experiment-plan-1"] = Field(default=SCHEMA_PLAN, alias="schema")
    question: str = Field(min_length=1, max_length=500)
    question_kind: Literal["package", "axis", "single_swap"]
    deck_id: str = Field(min_length=1, max_length=200)
    base: ArmRef
    variants: list[ArmRef] = Field(min_length=1, max_length=8)
    table: TableSpec
    purpose: Literal["exploration", "confirmation", "control"]
    budget_pairs: int = Field(
        ge=paired_comparison.MIN_BUDGET_PAIRS, le=paired_comparison.MAX_BUDGET_PAIRS
    )
    look_every_pairs: int = Field(default=4, ge=1, le=paired_comparison.MAX_BUDGET_PAIRS)
    threshold_pp: float = Field(default=paired_comparison.DEFAULT_THRESHOLD_PP, ge=-50, le=50)
    significance_level: float = Field(
        default=paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL, gt=0.0, lt=0.5
    )
    first_seed: int = Field(ge=0, le=2_000_000_000)
    stop_rule: StopRule = "obf_looks"
    run_mode: RunMode | None = None
    #: Values the plan registered earlier (output of ``registered_fingerprints``, #1926). The
    #: start gate compares them with the ones recomputed at the start. Excluded from the dump,
    #: so the key never enters ``plan_sha``: a plan without it hashes exactly as before.
    expected_fingerprints: dict[str, str | None] | None = Field(default=None, exclude=True)

    @model_serializer(mode="wrap")
    def _serialize_plan(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        data = handler(self)
        if isinstance(data, dict) and data.get("run_mode") is None:
            data.pop("run_mode", None)
        return dict(data)

    @model_validator(mode="after")
    def _check_variants(self) -> ExperimentPlan:
        seen: set[str] = set()
        for arm in self.variants:
            if arm.revision_id in seen:
                raise ValueError(f"Variante {arm.revision_id!r} darf nicht doppelt vorkommen")
            seen.add(arm.revision_id)
            if arm.revision_id == self.base.revision_id:
                raise ValueError("Basis und Variante müssen zwei verschiedene Stände sein")
        return self


class SeedOverlap(ValueError):
    """A confirmation would run on seeds an exploration of the same deck already used."""


class DecisionRefused(RuntimeError):
    """The decision cannot be recorded (already decided, legacy series, foreign deck)."""


class WithdrawRefused(RuntimeError):
    """The experiment plan cannot be withdrawn (already played, running, decided, or family active)."""


def validate_experiment_id(experiment_id: str) -> str:
    if not _SAFE_ID.fullmatch(experiment_id):
        raise ValueError(f"ungültige Experiment-ID: {experiment_id!r}")
    return experiment_id


def _write_json(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


def _read_json(path: Path) -> dict[str, object] | None:
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return raw if isinstance(raw, dict) else None


def _revision_deck(store: StudioStore, revision_id: str) -> tuple[str, str] | None:
    row = store.connection.execute(
        "SELECT deck_id, deck_hash FROM deck_revision WHERE revision_id = ?", (revision_id,)
    ).fetchone()
    return None if row is None else (str(row["deck_id"]), str(row["deck_hash"]))


def _opponent_hash(store: StudioStore, ref: str) -> str | None:
    """The deck hash of one opponent; unknown is an error, never a stand-in (M5)."""
    by_id = {deck_id: path for deck_id, _n, _c, _y, path in _precons()}
    if ref in by_id:
        return snapshot_deck_hash(by_id[ref])
    if paired_series.is_revision_ref(ref):
        snap = paired_series._snapshot_for_ref(store, ref)  # KeyError for an unknown state
        return str(snap["studio_deck_hash"])
    raise ValueError(f"Unbekanntes Gegner-Deck: {ref!r}")


def resolve_plan(
    store: StudioStore, plan: ExperimentPlan, *, allow_foreign_variant_deck: bool = False
) -> dict[str, object]:
    """The resolved plan: arms with deck hashes, the table with hashes and pilot fingerprint,
    seeds and tested seats, ``table_hash``; deterministic for the same plan and store.

    ``allow_foreign_variant_deck`` (#1927): a variant that belongs to another deck than the
    base is accepted for a ``control`` plan only (the copy deck of a negative control has its own
    ``deck_id``). For every other purpose, and for the base, the flag changes nothing."""
    plan.table.ensure_runnable()
    arms: list[dict[str, object]] = []
    base_found = _revision_deck(store, plan.base.revision_id)
    if base_found is None:
        raise KeyError(plan.base.revision_id)
    if base_found[0] != plan.deck_id:
        raise ValueError(f"{plan.base.revision_id} ist kein Stand des Decks {plan.deck_id}")
    arms.append({"role": "base", "revision_id": plan.base.revision_id, "deck_hash": base_found[1]})
    seen_variants: set[str] = set()
    for ref in plan.variants:
        if ref.revision_id in seen_variants:
            raise ValueError(f"Variante {ref.revision_id!r} darf nicht doppelt vorkommen")
        seen_variants.add(ref.revision_id)
        if ref.revision_id == plan.base.revision_id:
            raise ValueError("Basis und Variante müssen zwei verschiedene Stände sein")
        found = _revision_deck(store, ref.revision_id)
        if found is None:
            raise KeyError(ref.revision_id)
        foreign_ok = allow_foreign_variant_deck and plan.purpose == "control"
        if found[0] != plan.deck_id and not foreign_ok:
            raise ValueError(f"{ref.revision_id} ist kein Stand des Decks {plan.deck_id}")
        arms.append({"role": "variant", "revision_id": ref.revision_id, "deck_hash": found[1]})
    if len(plan.variants) != 1:
        raise ValueError(
            "mehrere Varianten in einem Experiment sind modelliert, aber noch nicht umgesetzt "
            "(heute genau eine Variante je Serie)"
        )
    tested = plan.table.tested_seats()
    count = -(-plan.budget_pairs // len(tested))
    table = {
        **plan.table.canonical(),
        "opponent_hashes": [_opponent_hash(store, ref) for ref in plan.table.opponents],
        "pilot_fingerprint": pilot_fingerprint(
            policy_version=POLICY_VERSION,
            strength=plan.table.pilot.strength,
            style=plan.table.pilot.style,
        ),
    }
    return {
        "arms": arms,
        "table": table,
        "table_hash": table_hash(table),
        "tested_seats": tested,
        "seeds": {
            "first": plan.first_seed,
            "last": plan.first_seed + count - 1,
            "count": count,
            "rule": "consecutive",
            "starting_seat_rule": "seed % seats",
        },
        # the stop rule is part of what is registered before the first game (#2490)
        "look_design": paired_series.current_look_design(
            plan.budget_pairs,
            seats_per_seed=len(tested),
            table_size=len(plan.table.opponents) + 1,
            purpose=plan.purpose,
        ).to_dict(),
    }


def current_bridge_sha(data_path: Path) -> str | None:
    """SHA-256 of the bridge JAR a series started now would play with; None when it cannot be
    determined (no engine command, no JAR file): the start gate treats that as UNKNOWN."""
    return bridge_jar_sha256(data_path)


class StartGateRefused(RuntimeError):
    """The pilot fingerprint, bridge JAR SHA or a deck hash differs from the registered plan
    (or is unknown) and no override was confirmed (#1926). Nothing was written or started."""


def registered_fingerprints(
    store: StudioStore, data_folder: str | Path, plan: ExperimentPlan
) -> dict[str, str | None]:
    """The gate values (pilot fingerprint, bridge JAR SHA, deck hashes) a registration of
    this plan records now; a caller keeps them and passes them back as ``expected``."""
    data_path = Path(data_folder).resolve()
    return start_gate.values_from_resolved(resolve_plan(store, plan), current_bridge_sha(data_path))


def start_gate_view(
    store: StudioStore, data_folder: str | Path, record: Mapping[str, object]
) -> dict[str, object]:
    """Readiness rows of a registered plan: the recorded values against the ones now.
    Read-only; whatever cannot be recomputed is UNKNOWN, never PASS."""
    data_path = Path(data_folder).resolve()
    provenance = record.get("provenance")
    stored = provenance.get("start_gate") if isinstance(provenance, Mapping) else None
    stored_fields = stored.get("fields") if isinstance(stored, Mapping) else None
    start_status: dict[str, str] = {}
    if isinstance(stored_fields, list) and stored_fields:
        # what the start was held to (an explicit or pinned expectation, else the values of its
        # own registration), not the values read live now
        expected: dict[str, str | None] = {}
        for f in stored_fields:
            if isinstance(f, Mapping):
                want = f.get("expected")
                expected[str(f["field"])] = want if isinstance(want, str) and want else None
                start_status[str(f["field"])] = str(f.get("status"))
    else:
        expected = start_gate.expected_from_record(record)
    try:
        plan = ExperimentPlan.model_validate(record["plan"])
        marker = recorded_campaign(record)
        current = start_gate.values_from_resolved(
            resolve_plan(
                store,
                plan,
                allow_foreign_variant_deck=marker is not None and marker.get("role") == "control",
            ),
            current_bridge_sha(data_path),
        )
    except Exception:  # fail closed: a plan that cannot be re-resolved is UNKNOWN
        current = {}
    source = stored.get("expected_source") if isinstance(stored, Mapping) else None
    gate = start_gate.start_gate(
        record,
        {name: current.get(name) for name in expected},
        expected=expected,
        expected_source=source if isinstance(source, str) else None,
    )
    deviated = {n.removeprefix(start_gate.NOTE_PREFIX) for n in recorded_deviation(record)}
    for f in cast(list[dict[str, object]], gate["fields"]):
        name = str(f["field"])
        if f["status"] == start_gate.PASS and name in deviated:
            f["status"] = start_gate.FAIL  # an override stays on record, whatever the value is now
        elif f["status"] == start_gate.PASS and start_status.get(name) == start_gate.NOT_COMPARED:
            f["status"] = start_gate.NOT_COMPARED  # the start never held it to anything
    gate["ok"] = all(
        f["status"] in (start_gate.PASS, start_gate.NOT_COMPARED)
        for f in cast(list[dict[str, object]], gate["fields"])
    )
    return {**gate, "rows": start_gate.readiness_rows(gate)}


def _legacy_series_seed_overlap(
    raw: Mapping[str, object], first: int, last: int
) -> tuple[int, int] | None:
    """Return ``(min_overlap, max_overlap)`` against ``[first, last]`` without materializing ranges."""
    overlap_low: int | None = None
    overlap_high: int | None = None

    def record(seed: int) -> None:
        nonlocal overlap_low, overlap_high
        if first <= seed <= last:
            overlap_low = seed if overlap_low is None else min(overlap_low, seed)
            overlap_high = seed if overlap_high is None else max(overlap_high, seed)

    def record_list(values: object) -> None:
        if isinstance(values, list):
            for s in values:
                if type(s) is int:
                    record(s)

    plan_units = raw.get("plan_units")
    if isinstance(plan_units, list):
        for unit in plan_units:
            if isinstance(unit, list) and unit and type(unit[0]) is int:
                record(unit[0])
    record_list(raw.get("seeds"))
    result = raw.get("result")
    if isinstance(result, Mapping):
        record_list(result.get("seeds"))
    seed_plan = raw.get("seed_plan")
    if isinstance(seed_plan, Mapping):
        record_list(seed_plan.get("seeds"))
        first_s = seed_plan.get("first")
        last_s = seed_plan.get("last")
        if type(first_s) is int and type(last_s) is int and first_s <= last_s:
            lo = max(first_s, first)
            hi = min(last_s, last)
            if lo <= hi:
                record(lo)
                record(hi)
    if overlap_low is None or overlap_high is None:
        return None
    return (overlap_low, overlap_high)


def _read_legacy_series_json(path: Path) -> Mapping[str, object]:
    """Read an unindexed ``paired-*.paired.json`` safely with size bounds; raise SeedOverlap on failure."""
    sid = path.name.removesuffix(".paired.json")
    try:
        if not path.is_file():
            raise SeedOverlap(
                f"Alt-Serie {sid} kann nicht sicher geprüft werden (keine reguläre Datei); "
                "Bestätigung wird vorsichtshalber blockiert"
            )
        with path.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise SeedOverlap(
                f"Alt-Serie {sid} überschreitet das Dateigrößenlimit ({MAX_FILE_BYTES} Bytes); "
                "Bestätigung wird vorsichtshalber blockiert"
            )
        raw = json.loads(data.decode("utf-8"))
    except SeedOverlap:
        raise
    except (OSError, ValueError, RecursionError, MemoryError) as exc:
        raise SeedOverlap(
            f"Alt-Serie {sid} ist unlesbar oder beschädigt ({type(exc).__name__}); "
            "Bestätigung wird vorsichtshalber blockiert"
        ) from exc
    if not isinstance(raw, dict):
        raise SeedOverlap(
            f"Alt-Serie {sid} hat ein ungültiges JSON-Format; "
            "Bestätigung wird vorsichtshalber blockiert"
        )
    return raw


def check_seed_register(
    store: StudioStore,
    deck_id: str,
    purpose: str,
    first: int,
    last: int,
    *,
    data_folder: str | Path | None = None,
) -> None:
    """A confirmation never runs on seeds used by any non-confirmation series of the deck (M3)."""
    if purpose != "confirmation":
        return
    row = store.connection.execute(
        "SELECT experiment_id, purpose, first_seed, last_seed FROM experiment WHERE deck_id = ? "
        "AND COALESCE(purpose, '') != 'confirmation' AND COALESCE(status, 'active') != 'withdrawn' "
        "AND first_seed IS NOT NULL AND last_seed IS NOT NULL "
        "AND first_seed <= ? AND last_seed >= ? ORDER BY first_seed LIMIT 1",
        (deck_id, last, first),
    ).fetchone()
    if row is not None:
        raw_purpose = str(row["purpose"] or "legacy")
        label = {
            "exploration": "Erkundung",
            "control": "Kontrolle",
        }.get(raw_purpose, "Alt-Serie")
        raise SeedOverlap(
            f"Bestätigung auf Seeds {first} bis {last} überschneidet die {label} "
            f"{row['experiment_id']} (Seeds {row['first_seed']} bis {row['last_seed']}); "
            "eine Bestätigung braucht neue Seeds"
        )
    if data_folder is None:
        return
    indexed_series = {
        str(r[0])
        for r in store.connection.execute(
            "SELECT series_id FROM experiment WHERE series_id IS NOT NULL "
            "AND (purpose = 'confirmation' OR (first_seed IS NOT NULL AND last_seed IS NOT NULL))"
        )
    }
    folder = games_folder(Path(data_folder).resolve())
    for path in sorted(folder.glob("paired-*.paired.json")):
        sid = path.name.removesuffix(".paired.json")
        if sid in indexed_series:
            continue
        raw = _read_legacy_series_json(path)
        if raw.get("base_deck_id") != deck_id and raw.get("variant_deck_id") != deck_id:
            continue
        overlap = _legacy_series_seed_overlap(raw, first, last)
        if overlap is not None:
            raise SeedOverlap(
                f"Bestätigung auf Seeds {first} bis {last} überschneidet die Alt-Serie "
                f"{sid} (Seeds {overlap[0]} bis {overlap[1]}); "
                "eine Bestätigung braucht neue Seeds"
            )


def _insert(
    store: StudioStore, row: Mapping[str, object], arms: Sequence[Mapping[str, object]]
) -> None:
    db = store.connection
    db.execute(
        "INSERT INTO experiment(experiment_id, deck_id, question, question_kind, purpose, "
        "base_revision_id, plan_sha, table_hash, first_seed, last_seed, series_id, engine_pin, "
        "bridge_jar_sha256, bridge_state, pilot_fingerprint, decision, status, decision_at, "
        "decision_note, decision_tested, decision_previous_revision_id, created_at) "
        "VALUES (:experiment_id, :deck_id, "
        ":question, :question_kind, :purpose, :base_revision_id, :plan_sha, :table_hash, "
        ":first_seed, :last_seed, :series_id, :engine_pin, :bridge_jar_sha256, :bridge_state, "
        ":pilot_fingerprint, :decision, :status, :decision_at, :decision_note, :decision_tested, "
        ":decision_previous_revision_id, "
        ":created_at)",
        {
            "question_kind": None,
            "plan_sha": None,
            "table_hash": None,
            "series_id": None,
            "engine_pin": None,
            "bridge_jar_sha256": None,
            "bridge_state": None,
            "pilot_fingerprint": None,
            "decision": "open",
            "status": "active",
            "decision_at": None,
            "decision_note": None,
            "decision_tested": None,
            "decision_previous_revision_id": None,
            **row,
        },
    )
    db.executemany(
        "INSERT OR IGNORE INTO experiment_arm(experiment_id, role, revision_id, deck_hash) "
        "VALUES (?, ?, ?, ?)",
        [(row["experiment_id"], a["role"], a["revision_id"], a.get("deck_hash")) for a in arms],
    )


def _row_from_record(
    record: Mapping[str, object],
) -> tuple[dict[str, object], list[dict[str, object]]]:
    plan = record["plan"]
    resolved = record["resolved"]
    if not isinstance(plan, dict) or not isinstance(resolved, dict):
        raise ValueError("plan record without plan")
    seeds = resolved["seeds"]
    table = resolved["table"]
    provenance = record.get("provenance")
    prov = provenance if isinstance(provenance, dict) else {}
    arms = [dict(a) for a in resolved["arms"]] if isinstance(resolved["arms"], list) else []
    if not isinstance(seeds, dict) or not isinstance(table, dict) or len(arms) != 2:
        raise ValueError("plan record incomplete")
    row: dict[str, object] = {
        "experiment_id": str(record["experiment_id"]),
        "deck_id": str(plan["deck_id"]),
        "question": str(plan["question"]),
        "question_kind": str(plan["question_kind"]),
        "purpose": str(plan["purpose"]),
        "base_revision_id": str(arms[0]["revision_id"]),
        "plan_sha": str(record["plan_sha"]),
        "table_hash": str(resolved["table_hash"]),
        "first_seed": int(str(seeds["first"])),
        "last_seed": int(str(seeds["last"])),
        "engine_pin": prov.get("engine_pin"),
        "bridge_jar_sha256": prov.get("bridge_jar_sha256"),
        "bridge_state": prov.get("bridge_state"),
        "pilot_fingerprint": table.get("pilot_fingerprint"),
        "created_at": str(record["created_at"]),
    }
    return row, arms


#: Starts the paired series of a plan from its settings (keyword arguments of ``start_series``).
SeriesStarter = Callable[[dict[str, object]], paired_series.PairedSeriesJob]


def _default_starter(store: StudioStore, data_path: Path) -> SeriesStarter:
    def start(settings: dict[str, object]) -> paired_series.PairedSeriesJob:
        return paired_series.paired_series_manager.start_series(store, data_path, **settings)  # type: ignore[arg-type]

    return start


def start_experiment(
    store: StudioStore,
    data_folder: str | Path,
    plan: ExperimentPlan,
    *,
    start_series: SeriesStarter | None = None,
    expected: Mapping[str, str | None] | None = None,
    confirm_fingerprint_deviation: bool = False,
    campaign: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Resolve and write the plan, index it, then start its paired series.

    ``campaign`` (#1927): the marker of a control campaign member (``campaign_id``,
    ``block_id``, ``role``, and for a released main arm the gate snapshot). It is written to
    ``provenance.campaign`` and to the ``experiment`` entry of the series file, never into the
    plan or the plan SHA: a plan started without it records exactly what it recorded before.
    Role ``control`` lets the variant sit in another deck (``resolve_plan``).

    Start gate (#1926): the pilot fingerprint, the bridge JAR SHA-256 and the deck hashes
    recomputed now must equal ``expected`` (values registered earlier, see
    ``registered_fingerprints``; default: the plan's ``expected_fingerprints``, else the values
    this registration records). A mismatch
    or an unknown value raises ``StartGateRefused`` before anything is written;
    ``confirm_fingerprint_deviation`` starts anyway and the experiment permanently carries
    ``Fingerabdruck-Abweichung: <field>`` (plan record, series result, history, detail).

    ``start_series`` gets the series settings of the plan and starts the series; the caller
    (web route, CLI) adds its execution settings there, so this module never sets how many
    games share an engine process (the reviewed list of batch callers, #1170).

    The plan file exists before the first game; a start that fails removes the plan and its
    index rows again. The caller declares the write to the cache (``cache.write``)."""
    from commander_lab.bridge_qualification import bridge_qualification

    data_path = Path(data_folder).resolve()
    raw_plan = plan.model_dump(by_alias=True, mode="json")
    foreign_ok = campaign is not None and campaign.get("role") == "control"
    resolved = (
        resolve_plan(store, plan, allow_foreign_variant_deck=True)
        if foreign_ok
        else resolve_plan(store, plan)
    )
    seeds = cast(dict[str, object], resolved["seeds"])
    check_seed_register(
        store,
        plan.deck_id,
        plan.purpose,
        int(str(seeds["first"])),
        int(str(seeds["last"])),
        data_folder=data_path,
    )
    sha = plan_sha(raw_plan, resolved)
    jar_sha = current_bridge_sha(data_path)
    current = start_gate.values_from_resolved(resolved, jar_sha)
    if expected is not None:
        expected_source, wanted = "explicit", expected
    elif plan.expected_fingerprints is not None:
        expected_source, wanted = "pinned", plan.expected_fingerprints
    else:
        expected_source, wanted = start_gate.THIS_REGISTRATION, current
    gate = start_gate.start_gate(
        {"resolved": resolved, "provenance": {"bridge_jar_sha256": jar_sha}},
        current,
        expected=wanted,
        expected_source=expected_source,
    )
    deviation = start_gate.deviation_notes(gate)
    if deviation and not confirm_fingerprint_deviation:
        raise StartGateRefused(start_gate.refusal_text(gate))
    with _SEQ_LOCK:
        seq = next(_SEQ)
    experiment_id = validate_experiment_id(f"exp-{int(time.time())}-{seq}-{sha[:10]}")
    qualification = bridge_qualification()
    record: dict[str, object] = {
        "schema": SCHEMA_RECORD,
        "data_class": DATA_CLASS,
        "experiment_id": experiment_id,
        "created_at": now_utc(),
        "plan": raw_plan,
        "resolved": resolved,
        "plan_sha": sha,
        "provenance": {
            "engine_pin": engine_state(data_path).get("pin"),
            "bridge_state": qualification.get("status"),
            "bridge_jar_sha256": jar_sha,  # the registered JAR; the series records its own
            "start_gate": gate,
            **({"fingerprint_deviation": deviation} if deviation else {}),
            **({"campaign": dict(campaign)} if campaign else {}),
        },
    }
    folder = experiments_folder(data_path) / experiment_id
    taken = store.connection.execute(
        "SELECT 1 FROM experiment WHERE experiment_id = ?", (experiment_id,)
    ).fetchone()
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:  # e.g. ``games/experiments`` is a file: not a collision
        raise RuntimeError(
            f"Experiment-Ordner für {experiment_id} kann nicht angelegt werden (Pfad belegt "
            "oder nicht beschreibbar); nichts gestartet"
        ) from error
    try:
        if taken is not None:
            raise FileExistsError(experiment_id)
        # exclusive: an id that already exists (two processes, same second, same plan) never
        # overwrites the plan, run or decision files of the existing experiment
        folder.mkdir(exist_ok=False)
    except FileExistsError as error:
        raise RuntimeError(
            f"Experiment {experiment_id} existiert schon; nichts überschrieben, bitte neu starten"
        ) from error
    row, arms = _row_from_record(record)
    inserted = False
    try:
        _write_json(folder / "plan.json", record)
        try:
            _insert(store, row, arms)
        except sqlite3.IntegrityError as error:
            # a concurrent rebuild indexed this call's fresh plan file first: that row is this
            # call's own (same id and plan SHA) and goes with it; any other row stays
            store.connection.rollback()
            with store.connection:
                store.connection.execute(
                    "DELETE FROM experiment_arm WHERE experiment_id = ? AND experiment_id IN "
                    "(SELECT experiment_id FROM experiment WHERE plan_sha = ?)",
                    (experiment_id, sha),
                )
                store.connection.execute(
                    "DELETE FROM experiment WHERE experiment_id = ? AND plan_sha = ?",
                    (experiment_id, sha),
                )
            raise RuntimeError(
                f"Index-Konflikt beim Start von {experiment_id} (gleichzeitiger Neuaufbau?); "
                "nichts gestartet, bitte neu starten"
            ) from error
        store.connection.commit()
        inserted = True
        starter = start_series or _default_starter(store, data_path)
        job = starter(
            dict(
                base_revision_id=str(arms[0]["revision_id"]),
                variant_revision_id=str(arms[1]["revision_id"]),
                pod="table",
                opponent_ids=list(plan.table.opponents),
                budget_pairs=plan.budget_pairs,
                look_every_pairs=plan.look_every_pairs,
                base_seed=plan.first_seed,
                rotate_seats=plan.table.seat_policy == "rotate",
                threshold_pp=plan.threshold_pp,
                significance_level=plan.significance_level,
                purpose=plan.purpose,
                run_mode=infer_run_mode(
                    run_mode=plan.run_mode, purpose=plan.purpose, stop_rule=plan.stop_rule
                ),
                stop_rule=plan.stop_rule,
                experiment={
                    "experiment_id": experiment_id,
                    "plan_sha": sha,
                    "table_hash": resolved["table_hash"],
                    **({"fingerprint_deviation": deviation} if deviation else {}),
                    **({"campaign": dict(campaign)} if campaign else {}),
                },
                table=resolved["table"],
                table_hash=resolved["table_hash"],
                look_design=resolved.get("look_design"),
            )
        )
    except Exception:
        store.connection.rollback()
        if inserted:  # only rows and files this call created are removed again
            with store.connection:
                store.connection.execute(
                    "DELETE FROM experiment_arm WHERE experiment_id = ?", (experiment_id,)
                )
                store.connection.execute(
                    "DELETE FROM experiment WHERE experiment_id = ?", (experiment_id,)
                )
        shutil.rmtree(folder, ignore_errors=True)
        raise
    with store.connection:
        updated = store.connection.execute(
            "UPDATE experiment SET series_id = ?, bridge_jar_sha256 = ? "
            "WHERE experiment_id = ? AND COALESCE(status, 'active') = 'active'",
            (job.series_id, job.bridge_jar_sha256, experiment_id),
        ).rowcount
        if updated != 1:
            with contextlib.suppress(Exception):
                paired_series.paired_series_manager.cancel_series(job.series_id)
            if hasattr(job, "cancel") and callable(job.cancel):
                with contextlib.suppress(Exception):
                    job.cancel()
            raise WithdrawRefused(
                f"Experiment {experiment_id} wurde während des Starts zurückgezogen oder geändert; "
                "Serie wurde abgebrochen"
            )
    _write_json(folder / "run.json", {"experiment_id": experiment_id, "series_id": job.series_id})
    return {
        "experiment_id": experiment_id,
        "plan_sha": sha,
        "table_hash": resolved["table_hash"],
        "seeds": seeds,
        "tested_seats": resolved["tested_seats"],
        "arms": arms,
        "series_id": job.series_id,
        "data_class": DATA_CLASS,
        **({"fingerprint_deviation": deviation} if deviation else {}),
    }


def decide(
    store: StudioStore,
    data_folder: str | Path,
    experiment_id: str,
    decision: Literal["adopted", "rejected"],
    note: str = "",
) -> dict[str, object]:
    """Adopt (``main`` := variant) or reject the variant; row and ``decision.json`` together.

    Adopting without a counted result is recorded as untested. The caller declares the write
    (``cache.write`` with DECKS and SIMULATION)."""
    validate_experiment_id(experiment_id)
    db = store.connection
    row = db.execute(f"{EXPERIMENT_SELECT} WHERE e.experiment_id = ?", (experiment_id,)).fetchone()
    if row is None:
        raise KeyError(experiment_id)
    if row["plan_sha"] is None:
        raise DecisionRefused("eine Alt-Serie ohne Plan kann nicht übernommen werden")
    if row_status(row) == "withdrawn":
        raise DecisionRefused("ein zurückgezogener Plan kann nicht entschieden werden")
    if row["decision"] != "open":
        raise DecisionRefused(f"Experiment ist bereits entschieden ({row['decision']})")
    if row["variant_revision_id"] is None:
        raise DecisionRefused("Experiment ohne Variante")
    variant_id = str(row["variant_revision_id"])
    found = _revision_deck(store, variant_id)
    if decision == "adopted" and (found is None or found[0] != row["deck_id"]):
        raise DecisionRefused(f"{variant_id} ist kein Stand des Decks {row['deck_id']}")
    previous = _main_revision(store, str(row["deck_id"]))
    if decision == "adopted" and previous != row["base_revision_id"]:
        # never overwrite a base that moved since the plan (another adoption, a saved state)
        raise DecisionRefused(
            f"main steht nicht mehr auf der Basis des Experiments ({row['base_revision_id']}), "
            f"sondern auf {previous}; nichts wurde überschrieben"
        )
    entry = entry_for_experiment(data_folder, row, store=store)
    tested = bool(entry["counts_as_result"])
    decided_at = now_utc()
    payload: dict[str, object] = {
        "schema": SCHEMA_DECISION,
        "experiment_id": experiment_id,
        "decision": decision,
        "decided_at": decided_at,
        "note": note,
        "tested": tested,
        "branch": "main" if decision == "adopted" else None,
        "revision_id": variant_id,
        "previous_revision_id": previous if decision == "adopted" else None,
    }
    with db:
        # conditional writes: what was read above must still hold inside the transaction
        changed = db.execute(
            "UPDATE experiment SET decision = ?, decision_at = ?, decision_note = ?, "
            "decision_tested = ?, decision_previous_revision_id = ? "
            "WHERE experiment_id = ? AND decision = 'open' "
            "AND COALESCE(status, 'active') = 'active'",
            (
                decision,
                decided_at,
                note,
                int(tested),
                payload["previous_revision_id"],
                experiment_id,
            ),
        ).rowcount
        if changed != 1:
            raise DecisionRefused("Experiment wurde inzwischen entschieden; nichts geändert")
        if decision == "adopted":
            moved = db.execute(
                "UPDATE deck_branch SET revision_id = ? WHERE deck_id = ? AND branch = 'main' "
                "AND revision_id = ?",
                (variant_id, row["deck_id"], row["base_revision_id"]),
            ).rowcount
            if moved != 1:
                raise DecisionRefused(
                    "main hat sich inzwischen bewegt und steht nicht mehr auf der Basis; "
                    "nichts wurde überschrieben"
                )
        # inside the transaction: a decision file that cannot be written undoes the row
        _write_json(experiments_folder(data_folder) / experiment_id / "decision.json", payload)
    return payload


def _main_revision(store: StudioStore, deck_id: str) -> str | None:
    row = store.connection.execute(
        "SELECT revision_id FROM deck_branch WHERE deck_id = ? AND branch = 'main'", (deck_id,)
    ).fetchone()
    return None if row is None else str(row[0])


def undo_decision(
    store: StudioStore, data_folder: str | Path, experiment_id: str
) -> dict[str, object]:
    """Take a decision back: after an adoption ``main`` returns to the stored previous state,
    but only while ``main`` still is the adopted variant. The experiment is open again; the
    undone decision stays in ``decision.json``. The caller declares the write."""
    validate_experiment_id(experiment_id)
    db = store.connection
    row = db.execute(f"{EXPERIMENT_SELECT} WHERE e.experiment_id = ?", (experiment_id,)).fetchone()
    if row is None:
        raise KeyError(experiment_id)
    if row["decision"] not in ("adopted", "rejected"):
        raise DecisionRefused("Experiment ist nicht entschieden, nichts zurückzunehmen")
    previous = row["decision_previous_revision_id"]
    if row["decision"] == "adopted":
        current = _main_revision(store, str(row["deck_id"]))
        if current != row["variant_revision_id"] or previous is None:
            raise DecisionRefused(
                f"main steht nicht mehr auf der übernommenen Variante (jetzt {current}); "
                "nichts wurde zurückgesetzt"
            )
    folder = experiments_folder(data_folder) / experiment_id
    undone = _read_json(folder / "decision.json")
    payload: dict[str, object] = {
        "schema": SCHEMA_DECISION,
        "experiment_id": experiment_id,
        "decision": "undone",
        "undone_at": now_utc(),
        "undone": undone,
        "restored_revision_id": previous if row["decision"] == "adopted" else None,
    }
    with db:
        changed = db.execute(
            "UPDATE experiment SET decision = 'open', decision_at = NULL, decision_note = NULL, "
            "decision_tested = NULL, decision_previous_revision_id = NULL "
            "WHERE experiment_id = ? AND decision = ?",
            (experiment_id, row["decision"]),
        ).rowcount
        if changed != 1:
            raise DecisionRefused("Entscheidung wurde inzwischen geändert; nichts zurückgesetzt")
        if row["decision"] == "adopted":
            moved = db.execute(
                "UPDATE deck_branch SET revision_id = ? WHERE deck_id = ? AND branch = 'main' "
                "AND revision_id = ?",
                (previous, row["deck_id"], row["variant_revision_id"]),
            ).rowcount
            if moved != 1:
                raise DecisionRefused(
                    "main steht nicht mehr auf der übernommenen Variante; nichts zurückgesetzt"
                )
        _write_json(folder / "decision.json", payload)
    return payload


def withdraw_experiment(
    store: StudioStore,
    data_folder: str | Path,
    experiment_id: str,
    note: str = "",
) -> dict[str, object]:
    """Withdraw an unplayed experiment plan (Owner 5a, #1658), strictly fail-closed.

    Writes ``withdraw.json`` atomically alongside ``plan.json`` and sets ``status='withdrawn'``
    conditionally so seeds are released and the plan is excluded from Holm families while
    remaining visible in the history. The caller declares the write (``cache.write``)."""
    validate_experiment_id(experiment_id)
    db = store.connection
    row = db.execute(f"{EXPERIMENT_SELECT} WHERE e.experiment_id = ?", (experiment_id,)).fetchone()
    if row is None:
        raise KeyError(experiment_id)
    reasons = withdraw_blocked_reasons(store, data_folder, row)
    if reasons:
        raise WithdrawRefused("; ".join(reasons))
    withdrawn_at = now_utc()
    payload: dict[str, object] = {
        "schema": SCHEMA_WITHDRAW,
        "experiment_id": experiment_id,
        "plan_sha": str(row["plan_sha"]),
        "status": "withdrawn",
        "withdrawn_at": withdrawn_at,
        "note": note,
    }
    folder = experiments_folder(data_folder) / experiment_id
    with db:
        changed = db.execute(
            "UPDATE experiment SET status = 'withdrawn' "
            "WHERE experiment_id = ? AND decision = 'open' "
            "AND COALESCE(status, 'active') = 'active'",
            (experiment_id,),
        ).rowcount
        if changed != 1:
            raise WithdrawRefused("Experiment wurde inzwischen geändert; nichts zurückgezogen")
        _write_json(folder / "withdraw.json", payload)
    return payload


def _legacy_row(
    store: StudioStore, raw: Mapping[str, object]
) -> tuple[dict[str, object], list[dict[str, object]]]:
    base, variant = str(raw["base_ref"]), str(raw["variant_ref"])
    found = _revision_deck(store, base) or _revision_deck(store, variant)
    plan = raw.get("seed_plan")
    seed_plan = plan if isinstance(plan, dict) else {}
    first, count = seed_plan.get("first_seed"), seed_plan.get("seeds_planned")
    ok = type(first) is int and type(count) is int and count > 0
    purpose = seed_plan.get("purpose")
    row: dict[str, object] = {
        "experiment_id": str(raw["series_id"]),
        "deck_id": found[0] if found else "",
        "question": LEGACY_QUESTION,
        "purpose": purpose if isinstance(purpose, str) else "unspecified",
        "base_revision_id": base,
        "first_seed": first if ok else None,
        "last_seed": int(str(first)) + int(str(count)) - 1 if ok else None,
        "series_id": str(raw["series_id"]),
        "created_at": str(raw.get("created_at") or ""),
    }
    arms: list[dict[str, object]] = [
        {"role": "base", "revision_id": base, "deck_hash": None},
        {"role": "variant", "revision_id": variant, "deck_hash": None},
    ]
    return row, arms


class RebuildRefused(RuntimeError):
    """A rebuild would lose indexed experiments whose plan files are gone."""


def rebuild_index(store: StudioStore, data_folder: str | Path) -> dict[str, int]:
    """Rebuild ``experiment``/``experiment_arm`` from the files (plan, run, decision; old
    ``*.paired.json`` without a plan as legacy rows). Everything is read first; when an indexed
    experiment has no readable plan file any more, nothing is replaced (``RebuildRefused``).
    The caller declares the write.

    The write lock is taken before the files are read (``BEGIN IMMEDIATE``): a start in
    another process that fails and removes its row and folder waits for the rebuild and then
    removes what the rebuild wrote, so no row without its plan file is left behind."""
    db = store.connection
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    try:
        return _rebuild(store, data_folder)
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise


def _rebuild(store: StudioStore, data_folder: str | Path) -> dict[str, int]:
    data_path = Path(data_folder).resolve()
    counts = {"experiments": 0, "legacy": 0, "skipped": 0}
    linked: set[str] = set()
    rows: list[tuple[dict[str, object], list[dict[str, object]]]] = []
    folder = experiments_folder(data_path)
    for plan_file in sorted(folder.glob("exp-*/plan.json")) if folder.is_dir() else []:
        record = _read_json(plan_file)
        try:
            if record is None or record.get("schema") != SCHEMA_RECORD:
                raise ValueError("not a plan record")
            validate_experiment_id(str(record["experiment_id"]))
            if plan_file.parent.name != record["experiment_id"]:
                raise ValueError("folder and id differ")
            row, arms = _row_from_record(record)
        except (KeyError, TypeError, ValueError):
            counts["skipped"] += 1
            continue
        run = _read_json(plan_file.parent / "run.json") or {}
        series_id = run.get("series_id")
        if isinstance(series_id, str):
            row["series_id"] = series_id
            linked.add(series_id)
            series_raw = read_series_file(games_folder(data_path) / f"{series_id}.paired.json")
            if series_raw is not None:
                jar = series_raw.get("bridge_jar_sha256")
                row["bridge_jar_sha256"] = jar if isinstance(jar, str) else None
        decision = _read_json(plan_file.parent / "decision.json") or {}
        if decision.get("schema") == SCHEMA_DECISION and decision.get("decision") in (
            "adopted",
            "rejected",
        ):
            row["decision"] = decision["decision"]
            row["decision_at"] = decision.get("decided_at")
            row["decision_note"] = decision.get("note")
            row["decision_tested"] = int(bool(decision.get("tested")))
            row["decision_previous_revision_id"] = decision.get("previous_revision_id")
        withdraw = _read_json(plan_file.parent / "withdraw.json") or {}
        if (
            withdraw.get("schema") == SCHEMA_WITHDRAW
            and withdraw.get("status") == "withdrawn"
            and withdraw.get("experiment_id") == row["experiment_id"]
            and withdraw.get("plan_sha") == row["plan_sha"]
            and row.get("decision", "open") == "open"
        ):
            row["status"] = "withdrawn"
        rows.append((row, arms))
        counts["experiments"] += 1
    games = games_folder(data_path)
    for path in sorted(games.glob("paired-*.paired.json")) if games.is_dir() else []:
        raw = read_series_file(path)
        if raw is None:
            continue
        if raw["series_id"] in linked or isinstance(raw.get("experiment"), dict):
            continue
        rows.append(_legacy_row(store, raw))
        counts["legacy"] += 1
    db = store.connection
    found = {str(row["experiment_id"]) for row, _arms in rows}
    lost = [
        str(r[0])
        for r in db.execute("SELECT experiment_id FROM experiment WHERE plan_sha IS NOT NULL")
        if str(r[0]) not in found
    ]
    if lost:
        raise RebuildRefused(
            f"{len(lost)} Experiment(e) im Index haben keine lesbare Plan-Datei mehr "
            f"(z. B. {lost[0]}); der Index bleibt unverändert"
        )
    with db:
        db.execute("DELETE FROM experiment_arm")
        db.execute("DELETE FROM experiment")
        for row, arms in rows:
            _insert(store, row, arms)
    return counts


def build_knockout_plan(
    *,
    deck_id: str,
    base_cards: Sequence[str],
    target_cards: Sequence[str],
    replacement_card: str,
    budget_pairs: int,
    first_seed: int,
    seats: int = 4,
    rotate_seats: bool = True,
) -> dict[str, object]:
    """Build a per-card knockout ablation plan with built-in identity negative control (#1924)."""
    if not target_cards:
        raise ValueError("Mindestens eine Zielkarte für Knockout erforderlich")
    if budget_pairs < paired_comparison.MIN_BUDGET_PAIRS:
        raise ValueError(f"Budget mindestens {paired_comparison.MIN_BUDGET_PAIRS} Paare")
    base_list = list(base_cards)
    seed_block = {
        "first_seed": int(first_seed),
        "last_seed": int(first_seed) + int(budget_pairs) - 1,
        "count": int(budget_pairs),
    }
    arms: list[dict[str, object]] = [
        {
            "arm_id": "knockout-neg-control",
            "role": "negative_control",
            "removed_card": None,
            "replacement_card": None,
            "cards": list(base_list),
            "seed_block": seed_block,
        }
    ]
    for idx, card in enumerate(target_cards, start=1):
        if card not in base_list:
            raise ValueError(f"Karte {card!r} ist nicht im Basis-Deck enthalten")
        mutated = list(base_list)
        mutated.remove(card)
        mutated.append(replacement_card)
        arms.append(
            {
                "arm_id": f"knockout-{idx}",
                "role": "ablation",
                "removed_card": card,
                "replacement_card": replacement_card,
                "cards": mutated,
                "seed_block": seed_block,
            }
        )
    return {
        "schema": "studio-knockout-plan-1",
        "data_class": "SIMULATED_RESULT",
        "deck_id": deck_id,
        "replacement_rule": f"-Karte + {replacement_card}",
        "budget_pairs": int(budget_pairs),
        "seats": int(seats),
        "rotate_seats": bool(rotate_seats),
        "seed_block": seed_block,
        "arms": arms,
    }


def rank_knockout_results(
    arm_results: Sequence[Mapping[str, object]],
    *,
    max_control_deviation_pp: float = 5.0,
) -> dict[str, object]:
    """Rank knockout ablation arms by Delta ± CI and validate the identity negative control (#1924)."""
    control = next((r for r in arm_results if r.get("role") == "negative_control"), None)
    if control is None:
        return {
            "schema": "studio-knockout-ranking-1",
            "data_class": "SIMULATED_RESULT",
            "valid": False,
            "status": "INVALID_CONTROL",
            "invalid_reason": "Negativkontrolle fehlt",
            "ranked": [],
        }
    ctrl_delta = control.get("delta_pp")
    if (
        not isinstance(ctrl_delta, (int, float))
        or abs(float(ctrl_delta)) > max_control_deviation_pp
    ):
        return {
            "schema": "studio-knockout-ranking-1",
            "data_class": "SIMULATED_RESULT",
            "valid": False,
            "status": "INVALID_CONTROL",
            "invalid_reason": f"Negativkontrolle weicht ab ({ctrl_delta} pp > {max_control_deviation_pp} pp)",
            "ranked": [],
        }

    ranked: list[dict[str, object]] = []
    for res in arm_results:
        if res.get("role") == "negative_control":
            continue
        delta_raw = res.get("delta_pp")
        delta = float(delta_raw) if isinstance(delta_raw, (int, float)) else 0.0
        ci_raw = res.get("ci95_pp")
        ci: list[float] | None = None
        if isinstance(ci_raw, Sequence) and len(ci_raw) == 2:
            lo, hi = ci_raw[0], ci_raw[1]
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
                ci = [float(lo), float(hi)]
        includes_zero = ci is None or (ci[0] <= 0.0 <= ci[1])
        ranked.append(
            {
                "arm_id": res.get("arm_id"),
                "removed_card": res.get("removed_card"),
                "replacement_card": res.get("replacement_card"),
                "delta_pp": delta,
                "ci95_pp": ci,
                "detection_limit_pp": res.get("detection_limit_pp"),
                "distinguishable": not includes_zero,
                "status": "nicht unterscheidbar" if includes_zero else "unterscheidbar",
            }
        )
    ranked.sort(key=lambda item: abs(float(str(item["delta_pp"]))), reverse=True)
    return {
        "schema": "studio-knockout-ranking-1",
        "data_class": "SIMULATED_RESULT",
        "valid": True,
        "status": "VALID",
        "negative_control_delta_pp": float(ctrl_delta),
        "ranked": ranked,
    }


def build_screening_plan(
    *,
    deck_id: str,
    base_revision_id: str,
    variant_revision_ids: Sequence[str],
    stage1_budget_pairs: int,
    stage2_budget_pairs: int,
    promote_k: int,
    first_seed: int,
    min_delta_pp: float = 0.0,
    seats: int = 4,
) -> dict[str, object]:
    """Build a pre-registered 2-stage screening plan (ERKUNDUNG -> Entscheiden, #1931)."""
    if len(variant_revision_ids) < 2:
        raise ValueError("Screening benötigt mindestens zwei Varianten")
    if promote_k < 1 or promote_k > len(variant_revision_ids):
        raise ValueError("promote_k muss zwischen 1 und Anzahl Varianten liegen")
    if stage1_budget_pairs < paired_comparison.MIN_BUDGET_PAIRS:
        raise ValueError(f"Stufe-1-Budget mindestens {paired_comparison.MIN_BUDGET_PAIRS} Paare")
    if stage2_budget_pairs < stage1_budget_pairs:
        raise ValueError("Stufe-2-Budget darf nicht kleiner als Stufe 1 sein")
    stage1_last_seed = int(first_seed) + int(stage1_budget_pairs) - 1
    stage2_first_seed = stage1_last_seed + 1
    arms: list[dict[str, object]] = [
        {
            "arm_id": "screening-neg-control",
            "role": "negative_control",
            "revision_id": base_revision_id,
            "run_mode": "explore",
            "badge": "ERKUNDUNG",
        }
    ]
    for idx, rev_id in enumerate(variant_revision_ids, start=1):
        if rev_id == base_revision_id:
            raise ValueError("Variante darf nicht mit Basis identisch sein")
        arms.append(
            {
                "arm_id": f"screen-{idx}",
                "role": "candidate",
                "revision_id": rev_id,
                "run_mode": "explore",
                "badge": "ERKUNDUNG",
            }
        )
    body: dict[str, object] = {
        "schema": "studio-screening-plan-1",
        "data_class": "SIMULATED_RESULT",
        "deck_id": deck_id,
        "base_revision_id": base_revision_id,
        "stage1_mode": "explore",
        "stage1_badge": "ERKUNDUNG",
        "stage1_budget_pairs": int(stage1_budget_pairs),
        "stage1_seed_block": {
            "first_seed": int(first_seed),
            "last_seed": stage1_last_seed,
            "count": int(stage1_budget_pairs),
        },
        "stage2_mode": "decide",
        "stage2_badge": "ENTSCHEIDEN",
        "stage2_budget_pairs": int(stage2_budget_pairs),
        "stage2_first_seed": stage2_first_seed,
        "promote_k": int(promote_k),
        "min_delta_pp": float(min_delta_pp),
        "promotion_rule": f"top_{int(promote_k)}_delta_ge_{float(min_delta_pp)}",
        "seats": int(seats),
        "arms": arms,
    }
    body["plan_sha"] = sha256_of(body)
    return body


def verify_screening_plan_intact(plan: Mapping[str, object]) -> bool:
    """Verify that pre-registered screening rules and budgets match ``plan_sha`` (#1931)."""
    recorded = plan.get("plan_sha")
    if not isinstance(recorded, str) or not recorded:
        return False
    body = {k: v for k, v in plan.items() if k != "plan_sha"}
    return sha256_of(body) == recorded


def evaluate_screening_stage(
    plan: Mapping[str, object],
    stage1_results: Sequence[Mapping[str, object]],
    *,
    max_control_deviation_pp: float = 5.0,
) -> dict[str, object]:
    """Evaluate Stage-1 screening results and build disjoint Stage-2 confirmation plans (#1931)."""
    if not verify_screening_plan_intact(plan):
        return {
            "schema": "studio-screening-eval-1",
            "data_class": "SIMULATED_RESULT",
            "valid": False,
            "status": "PLAN_TAMPERED",
            "promoted": [],
            "stage1_summary": [],
        }
    control = next((r for r in stage1_results if r.get("role") == "negative_control"), None)
    ctrl_delta = control.get("delta_pp") if control is not None else None
    if (
        control is None
        or not isinstance(ctrl_delta, (int, float))
        or abs(float(ctrl_delta)) > max_control_deviation_pp
    ):
        return {
            "schema": "studio-screening-eval-1",
            "data_class": "SIMULATED_RESULT",
            "valid": False,
            "status": "INVALID_CONTROL",
            "invalid_reason": f"Negativkontrolle ungültig ({ctrl_delta} pp)",
            "promoted": [],
            "stage1_summary": list(stage1_results),
        }

    promote_k = int(str(plan.get("promote_k") or 1))
    min_delta = float(str(plan.get("min_delta_pp") or 0.0))
    stage2_first_seed = int(str(plan.get("stage2_first_seed") or 1))
    stage2_budget = int(str(plan.get("stage2_budget_pairs") or 40))

    candidates = [r for r in stage1_results if r.get("role") != "negative_control"]
    candidates_sorted = sorted(
        candidates,
        key=lambda r: float(
            str(r.get("delta_pp") if isinstance(r.get("delta_pp"), (int, float)) else -999.0)
        ),
        reverse=True,
    )
    promoted_ids: set[str] = set()
    promoted: list[dict[str, object]] = []
    next_seed = stage2_first_seed
    for cand in candidates_sorted:
        if len(promoted) >= promote_k:
            break
        delta_val = cand.get("delta_pp")
        if not isinstance(delta_val, (int, float)) or float(delta_val) < min_delta:
            continue
        arm_id = str(cand.get("arm_id") or "")
        promoted_ids.add(arm_id)
        promoted.append(
            {
                "arm_id": arm_id,
                "revision_id": cand.get("revision_id"),
                "stage1_delta_pp": float(delta_val),
                "stage2_run_mode": "decide",
                "stage2_badge": "ENTSCHEIDEN",
                "stage2_budget_pairs": stage2_budget,
                "stage2_seed_block": {
                    "first_seed": next_seed,
                    "last_seed": next_seed + stage2_budget - 1,
                    "count": stage2_budget,
                },
            }
        )
        next_seed += stage2_budget

    stage1_summary = [
        {
            "arm_id": cand.get("arm_id"),
            "revision_id": cand.get("revision_id"),
            "n_pairs": cand.get("n_pairs"),
            "delta_pp": cand.get("delta_pp"),
            "run_mode": "explore",
            "badge": "ERKUNDUNG",
            "promoted": str(cand.get("arm_id") or "") in promoted_ids,
        }
        for cand in candidates_sorted
    ]
    return {
        "schema": "studio-screening-eval-1",
        "data_class": "SIMULATED_RESULT",
        "valid": True,
        "status": "PROMOTED" if promoted else "NONE_PROMOTED",
        "negative_control_delta_pp": float(ctrl_delta),
        "promoted": promoted,
        "stage1_summary": stage1_summary,
    }
