from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
AUTHORITY_PATH = REPO_ROOT / "qualification/CURRENT_PRE_FREEZE_CONTRACT.json"
SUCCESSOR_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_31.json"
)
V129_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_29.json"
)
V128_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_28.json"
)
V127_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_27.json"
)
V126_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_26.json"
)
V125_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_25.json"
)
V124_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_24.json"
)
PREDECESSOR_CONTRACT_PATH = V125_CONTRACT_PATH
V123_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_23.json"
)
V122_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_22.json"
)
V121_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_21.json"
)
V120_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_20.json"
)
V119_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_19.json"
)
V118_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_18.json"
)
V117_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_17.json"
)
V116_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_16.json"
)
V115_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_15.json"
)
V106_CONTRACT_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_6.json"
)
# The SLOT-04 lossless hidden-state errata (#255 comment 5925956587) for the six
# construct-and-project HIDDEN rows.
HIDDEN_ERRATA_IDS = [
    "HIDDEN_01",
    "HIDDEN_02",
    "HIDDEN_03",
    "HIDDEN_04",
    "HIDDEN_19",
    "HIDDEN_HONEYCARD_SENTINEL",
]
# The SLOT-04 event-scenario errata: a real reveal and a real look.
# In the order the successor contracts added them (1.0.9, 1.0.10, 1.0.11).
HIDDEN_EVENT_ERRATA_IDS = [
    "HIDDEN_07",
    "HIDDEN_08",
    "HIDDEN_09",
    "HIDDEN_14",
    "HIDDEN_18",
    "HIDDEN_17",
]
# The successor contract carries the adjudicated fixture errata from #255/441
# section C (the rows whose script began inside a cast, plus the MICRO_COSTS
# CR 307.1 fixture-defect correction), the CR 103.8a START-2 successor, and the
# SLOT-04 HIDDEN errata.
# The SLOT-04 lossless-library errata for AF07 rows outside the denominator (1.0.12).
CARD_LIBRARY_ERRATA_IDS = ["CARD_09", "CARD_12", "CARD_15", "CARD_27", "CARD_29"]
# The AF07 decision-script errata (1.0.13): CARD_09 keeps its place (its
# lossless-library overlay is carried inside it); the others are appended.
CARD_SCRIPT_ERRATA_IDS = [
    "CARD_01",
    "CARD_04",
    "CARD_05",
    "CARD_18",
    "CARD_23",
    "CARD_26",
    "CARD_08",
    "CARD_11",
    "CARD_21",
]
# Rows whose 1.0.12 lossless-library overlay travels inside a later
# decision-script erratum (they keep their place in the patch order).
CARRIED_LIBRARY_ERRATA_IDS = ["CARD_09", "CARD_15", "CARD_27", "CARD_12", "CARD_29"]
CARD_ERRATA_IDS = [*CARD_LIBRARY_ERRATA_IDS, *CARD_SCRIPT_ERRATA_IDS]
# The later SLOT-04 event-scenario errata (1.0.15): a scry and a pile split.
LATE_HIDDEN_EVENT_ERRATA_IDS = ["HIDDEN_10", "HIDDEN_13"]
# The SLOT-04 event-scenario errata (1.0.16): a look at a face-down exiled card
# that outlives its source, and a cloaked permanent's ward as a hidden source
# and a hidden ability.
BATCH5_HIDDEN_EVENT_ERRATA_IDS = ["HIDDEN_05", "HIDDEN_15", "HIDDEN_16"]
# Final XMage AF05 event rows in 1.0.17: shuffle invalidation, face-down
# exile invalidation, and controlled-player authority.
BATCH6_HIDDEN_EVENT_ERRATA_IDS = ["HIDDEN_11", "HIDDEN_06", "HIDDEN_12"]
# The AF07 obligation erratum (1.0.18): an obligation that conflicts with the
# card's Oracle text, versioned with its predecessor obligation preserved.
CARD_OBLIGATION_ERRATA_IDS = ["CARD_06"]
# The final AF07 decision-script errata (1.0.18): the obligation is untouched.
FINAL_CARD_SCRIPT_ERRATA_IDS = ["CARD_03", "CARD_22", "CARD_13"]
# The AF07 scenario errata (1.0.18): a frozen position the Comprehensive Rules
# make unreachable as recorded; every obligation key is untouched.
CARD_SCENARIO_ERRATA_IDS = ["CARD_10", "CARD_07"]
# The AF07 construction-vehicle obligation erratum (1.0.18): the obligation is
# restated at the natural turn-1 hand the vehicle reaches; its Rules content and
# predecessor obligation are preserved.
CARD_VEHICLE_OBLIGATION_ERRATA_IDS = ["CARD_16"]
# The AF07 causal-attachment scenario erratum (1.0.18): an attachment and a
# token the Rules Core must cause are reached through the engine's own equip
# activation on a card; every obligation key is untouched.
CARD_CAUSAL_SCENARIO_ERRATA_IDS = ["CARD_25"]
# The SLOT-04 lossless-library errata of the five replay/RNG rows (1.0.19):
# complete checkpoint hands and P1's complete library; the obligation keys are
# untouched. These rows are inside the provider denominator.
REPLAY_LIBRARY_ERRATA_IDS = [
    "REPLAY_CLEAN_PROCESS",
    "REPLAY_DECISION_TAPE",
    "REPLAY_EVENT_TAPE",
    "REPLAY_STATE_HASHES",
    "RNG_RULES_TAPE",
]
# The #456 residual errata (1.0.20), all inside the provider denominator:
# explicit casts the records' own procedures and required events name, CR
# 302.6 / 508.1f / 510 fixture-defect corrections, and one CR 103.8a obligation
# erratum (MICRO_CONTINUOUS_EFFECTS, on the CARD_16 precedent).
RESIDUAL_ERRATA_IDS = [
    "WS05-MP-TRIG-5",
    "WS05-MP-PRIO-3",
    "WS05-MP-PRIO-5",
    "MICRO_PRIORITY",
    "MICRO_STACK",
    "MICRO_PREVENTION",
    "PILOT_DECLARE_BLOCKER",
    "WS05-MP-BLOCK-4",
    "MICRO_REPLACEMENT",
    "MICRO_COPY",
    "MICRO_RULES_RANDOMNESS",
    "MICRO_CONTROL",
    "WS05-CMD-DMG-CONTROL",
    "WS05-CMD-PARTNER-TAX",
    "MICRO_CONTINUOUS_EFFECTS",
]
# The #441 Claude-lane errata (1.0.21, Owner-delegated contract authority,
# decided on #441 comment 5984201192). RNG_RULES_TAPE's 1.0.19 patch is
# superseded in place and extended, so it is changed already and not new.
CLAUDE_LANE_ERRATA_IDS = [
    "PILOT_CHOOSE_USE",
    "NEGATIVE_DEFAULT_YES_NO",
    "PILOT_PILE",
    "WS05-MP-TURN-3",
    "WS05-MP-TURN-5",
    "WS05-CMD-MULL-2",
    "WS05-CMD-MULL-4",
    "MICRO_LAYERS",
]
# The 1.0.28 midgame arrival pre-checkpoint history declarations (#634
# Coordinator ruling, 2026-10-09; refs #592, #626): every midgame_rows.ROWS
# registry record that lacked a keep for one of its own seats or the scoped
# priority pass-through. In the generator/registry order.
ARRIVAL_HISTORY_ERRATA_1_0_28_IDS = [
    "MICRO_TRIGGERS",
    "PILOT_PRIORITY",
    "PILOT_TARGET",
    "MICRO_TARGETS",
    "WS05-MP-COMBAT-4",
    "WS05-MP-COMBAT-5",
    "PILOT_DECLARE_ATTACKER",
    "WS05-CMD-TAX-2",
    "CARD_02",
    "WS05-CMD-TAX-4",
    "PILOT_ANNOUNCE_X",
    "WS05-CMD-START-3",
    "PILOT_TRIGGER_ORDER",
    "PILOT_CHOOSE_MODE",
    "MICRO_MODES",
    "PILOT_TARGET_AMOUNT",
    "PILOT_MULTI_AMOUNT",
    "MICRO_COSTS",
    "NEGATIVE_FIRST_OPTION",
    "NEGATIVE_GUI_DEFAULT",
    "NEGATIVE_RANDOM_OPTION",
    "NEGATIVE_SILENT_SKIP",
    "NEGATIVE_INTERNAL_AI",
    "PILOT_CHOOSE_USE",
    "PILOT_PILE",
    "NEGATIVE_DEFAULT_YES_NO",
    "PILOT_CHOICE",
    "PILOT_CHOOSE_ABILITY",
    "WS05-CMD-ZONE-GY-YES",
    "WS05-CMD-ZONE-GY-NO",
    "WS05-CMD-ZONE-EXILE-YES",
    "WS05-CMD-ZONE-EXILE-NO",
    "WS05-CMD-ZONE-HAND-YES",
    "WS05-CMD-ZONE-HAND-NO",
    "WS05-CMD-ZONE-LIB-YES",
    "WS05-CMD-ZONE-LIB-NO",
    "PILOT_CHOOSE_OBJECT",
    "PILOT_REPLACEMENT_EFFECT",
    "PILOT_MANA_PAYMENT",
    "MICRO_COMBAT",
    "WS05-CMD-DMG-SAME-21",
    "WS05-CMD-ELIM-4",
    "MICRO_ZONE_CHANGES",
    "MICRO_STATE_BASED_ACTIONS",
    "MICRO_PRIORITY",
    "MICRO_STACK",
    "WS05-MP-PRIO-3",
    "WS05-MP-PRIO-5",
    "WS05-MP-TRIG-3",
    "WS05-MP-TRIG-5",
    "WS05-MP-TURN-3",
    "WS05-MP-TURN-5",
    "MICRO_LAYERS",
    "MICRO_CONTINUOUS_EFFECTS",
    "MICRO_PREVENTION",
    "PILOT_DECLARE_BLOCKER",
    "WS05-CMD-PARTNER-TAX",
    "WS05-CMD-PARTNER-ZONE",
    "MICRO_CONTROL",
    "WS05-CMD-DMG-CONTROL",
    "MICRO_COPY",
    "MICRO_RULES_RANDOMNESS",
    "MICRO_MANA_PAYMENT",
    "WS05-MP-ELIM-OWNED-3",
    "WS05-MP-ELIM-STACK-3",
    "WS05-MP-ELIM-CONTROL-3",
    "WS05-MP-ELIM-PRIO-3",
    "WS05-MP-ELIM-5",
    "WS05-MP-ELIM-TURN-3",
    "WS05-CMD-PARTNER-DMG",
    "WS05-CMD-DMG-SPLIT",
]
CHANGED_FIXTURE_IDS = [
    "WS05-CMD-START-2",
    "MICRO_MODES",
    "NEGATIVE_FIRST_OPTION",
    "NEGATIVE_GUI_DEFAULT",
    "NEGATIVE_RANDOM_OPTION",
    "NEGATIVE_SILENT_SKIP",
    "PILOT_TARGET_AMOUNT",
    "PILOT_MULTI_AMOUNT",
    "MICRO_COSTS",
    *HIDDEN_ERRATA_IDS,
    *HIDDEN_EVENT_ERRATA_IDS,
    *CARD_ERRATA_IDS,
    *LATE_HIDDEN_EVENT_ERRATA_IDS,
    *BATCH5_HIDDEN_EVENT_ERRATA_IDS,
    *BATCH6_HIDDEN_EVENT_ERRATA_IDS,
    *CARD_OBLIGATION_ERRATA_IDS,
    *FINAL_CARD_SCRIPT_ERRATA_IDS,
    *CARD_SCENARIO_ERRATA_IDS,
    *CARD_VEHICLE_OBLIGATION_ERRATA_IDS,
    *CARD_CAUSAL_SCENARIO_ERRATA_IDS,
    *REPLAY_LIBRARY_ERRATA_IDS,
    *RESIDUAL_ERRATA_IDS,
    *CLAUDE_LANE_ERRATA_IDS,
    # Contract 1.0.24 (#441 Coordinator erratum, 2026-10-08): the
    # NEGATIVE_PARENT_CLASS_FALLBACK cast timing and cost consistency correction.
    "NEGATIVE_PARENT_CLASS_FALLBACK",
    # Contract 1.0.28 (#634 Coordinator ruling, 2026-10-09): the midgame
    # arrival-history declarations for every remaining midgame RowSpec record.
    # The fixtures already changed by an earlier erratum keep their place; the
    # generator appends the new ones in registry order.
    *[
        "MICRO_TRIGGERS",
        "PILOT_PRIORITY",
        "PILOT_TARGET",
        "MICRO_TARGETS",
        "WS05-MP-COMBAT-4",
        "WS05-MP-COMBAT-5",
        "PILOT_DECLARE_ATTACKER",
        "WS05-CMD-TAX-2",
        "CARD_02",
        "WS05-CMD-TAX-4",
        "PILOT_ANNOUNCE_X",
        "WS05-CMD-START-3",
        "PILOT_TRIGGER_ORDER",
        "PILOT_CHOOSE_MODE",
        "NEGATIVE_INTERNAL_AI",
        "PILOT_CHOICE",
        "PILOT_CHOOSE_ABILITY",
        "WS05-CMD-ZONE-GY-YES",
        "WS05-CMD-ZONE-GY-NO",
        "WS05-CMD-ZONE-EXILE-YES",
        "WS05-CMD-ZONE-EXILE-NO",
        "WS05-CMD-ZONE-HAND-YES",
        "WS05-CMD-ZONE-HAND-NO",
        "WS05-CMD-ZONE-LIB-YES",
        "WS05-CMD-ZONE-LIB-NO",
        "PILOT_CHOOSE_OBJECT",
        "PILOT_REPLACEMENT_EFFECT",
        "PILOT_MANA_PAYMENT",
        "MICRO_COMBAT",
        "WS05-CMD-DMG-SAME-21",
        "WS05-CMD-ELIM-4",
        "MICRO_ZONE_CHANGES",
        "MICRO_STATE_BASED_ACTIONS",
        "WS05-MP-TRIG-3",
        "WS05-CMD-PARTNER-ZONE",
        "MICRO_MANA_PAYMENT",
        "WS05-MP-ELIM-OWNED-3",
        "WS05-MP-ELIM-STACK-3",
        "WS05-MP-ELIM-CONTROL-3",
        "WS05-MP-ELIM-PRIO-3",
        "WS05-MP-ELIM-5",
        "WS05-MP-ELIM-TURN-3",
        "WS05-CMD-PARTNER-DMG",
        "WS05-CMD-DMG-SPLIT",
    ],
    # Contract 1.0.30 (#634 Coordinator ruling, 2026-10-09): every record any
    # arrival-using lane executes declares its obligation pass-through and its
    # record-bound mana sources. CARD_20 is the only record this adds to the
    # changed set (the other 104 are already changed by an earlier erratum).
    "CARD_20",
    # Contract 1.0.31 (#634): the actual-card campaign's arrival histories and
    # the campaign/replay-twin mana declarations. These five campaign records are
    # the ones no earlier erratum had changed.
    "CARD_14",
    "CARD_17",
    "CARD_19",
    "CARD_24",
    "CARD_28",
]
# Of those, the rows inside the 107-row provider denominator; the AF07 CARD
# rows are outside it, so correcting them leaves the denominator untouched.
DENOMINATOR_CHANGED_FIXTURE_IDS = [
    fixture
    for fixture in CHANGED_FIXTURE_IDS
    if fixture
    not in (
        *CARD_ERRATA_IDS,
        *CARD_OBLIGATION_ERRATA_IDS,
        *FINAL_CARD_SCRIPT_ERRATA_IDS,
        *CARD_SCENARIO_ERRATA_IDS,
        *CARD_VEHICLE_OBLIGATION_ERRATA_IDS,
        *CARD_CAUSAL_SCENARIO_ERRATA_IDS,
        # CARD_20 is executed by the probe's CAUSAL_ROWS but is not a
        # denominator row; its 1.0.30 declaration leaves the denominator alone.
        "CARD_20",
        # The 1.0.31 campaign records are AF07 corpus rows outside the denominator.
        "CARD_14",
        "CARD_17",
        "CARD_19",
        "CARD_24",
        "CARD_28",
    )
]
AF01_PATH = REPO_ROOT / "qualification/pre-freeze-successor/AF01_QUALIFICATION_BOUNDARY_V2.json"
AF_CATALOG_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/architecture_freeze_gate_catalog_v2.json"
)
AF_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/architecture_freeze_contract_v2.schema.json"
)
MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_31_SUCCESSOR.json"
)
V129_MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_29_SUCCESSOR.json"
)
V128_MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_28_SUCCESSOR.json"
)
V127_MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_27_SUCCESSOR.json"
)
V126_MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_26_SUCCESSOR.json"
)
V125_MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_25_SUCCESSOR.json"
)
V124_MATERIALIZATION_SCHEMA_PATH = (
    REPO_ROOT / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_24_SUCCESSOR.json"
)
RULES_AUTHORITY_PATH = REPO_ROOT / "qualification/pre-freeze-successor/CURRENT_RULES_AUTHORITY.json"


def _git_blob_identity(path: Path) -> str:
    """``git-blob:<sha1>`` of an LF-committed text file; CRLF is folded to LF first."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return "git-blob:" + hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _lineage_classes(patch: dict) -> list[str]:
    """The patch's correction class and every superseded class behind it."""
    classes = []
    current: dict | None = patch
    while current is not None:
        correction_class = current.get("correction_class")
        if correction_class is not None:
            classes.append(correction_class)
        current = current.get("superseded_successor_patch")
    return classes


def _current_patch(fixture_id: str) -> dict:
    """The current successor patch, after which later errata re-open a record."""
    return next(
        patch
        for patch in _json(SUCCESSOR_PATH)["record_successors"]
        if patch["fixture_id"] == fixture_id
    )


def _own_script(record: dict) -> list[dict]:
    """The record's own steps after its declared arrival-history prefix.

    The 1.0.28 arrival-history declarations (one pregame keep per seat and the
    scoped priority pass-through, optionally behind a 1.0.22 ``starting_player``
    step) precede the record's own steps; tests about a record's own erratum
    read the script after that prefix. The 1.0.30 declarations (the appended
    obligation pass-through and the inserted/completed ``mana_payment`` steps)
    are declarations, not the record's own erratum steps, so they are excluded
    here as well; the dedicated 1.0.30 test asserts them.
    """
    script = record.get("decision_script") or []
    index = 1 if script and script[0].get("decision_family") == "starting_player" else 0
    while index < len(script) and script[index].get("decision_family") in (
        "mulligan",
        "priority_pass_through",
    ):
        index += 1
    own = []
    for step in script[index:]:
        causal_step_id = str(step.get("causal_step_id") or "")
        if causal_step_id.startswith("priority-pass-obligation-"):
            continue
        if causal_step_id.startswith("mana-payment-"):
            continue
        if causal_step_id.startswith("declare-attackers-r1-p1"):
            # The 1.0.30 step A2 declaration: the knowledge lane's empty attack
            # set, inserted before the obligation pass-through. The dedicated
            # A2 test asserts it; it is not the record's own erratum step.
            continue
        own.append(step)
    return own


def _declared_object_additions(patch: dict) -> list[str]:
    """The objects an erratum declares it adds to the requested state."""
    added: list[str] = []
    for step in patch["append_native_procedure"]:
        added += list(step["details"].get("includes_requested_state_addition") or ())
    return added


def _declared_causal_casts(patch: dict) -> list[str]:
    """The stack objects an erratum declares it casts causally from hand instead."""
    cast: list[str] = []
    for step in patch["append_native_procedure"]:
        cast += list(step["details"].get("causal_stack_objects") or ())
    return cast


def _assert_objects_only_gain_declared_additions(
    record: dict, predecessor: dict, added: list[str], cast: tuple[str, ...] = ()
) -> None:
    """Every predecessor object is kept byte for byte; only declared ids are new.

    A declared causal cast is the one exception: that stack object starts in its
    controller's hand and nothing else about it changes.
    """
    objects = record["semantic_objects"]
    expected = [
        {**o, "zone": "hand"} if o["semantic_id"] in cast and o["zone"] == "stack" else o
        for o in predecessor["semantic_objects"]
    ]
    assert objects[: len(predecessor["semantic_objects"])] == expected
    assert [o["semantic_id"] for o in objects[len(predecessor["semantic_objects"]) :]] == added


def _resolver():
    path = REPO_ROOT / "scripts/resolve_pre_freeze_contract.py"
    spec = importlib.util.spec_from_file_location("pre_freeze_resolver", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_current_authority_preserves_history_and_lists_every_changed_fixture() -> None:
    authority = _json(AUTHORITY_PATH)
    assert authority["full107"]["denominator_count"] == 107
    assert authority["full107"]["changed_fixture_ids"] == CHANGED_FIXTURE_IDS
    assert authority["full107"]["unchanged_fixture_count"] == 107 - len(
        DENOMINATOR_CHANGED_FIXTURE_IDS
    )
    assert (
        authority["full107"]["evidence_survival"]["WS05-CMD-START-2"]
        == "REQUALIFICATION_REQUIRED_NATURAL_START_SCENARIO_ERRATUM"
    )
    # 1.0.28 re-opened MICRO_COSTS for its arrival history and 1.0.30 re-opens
    # it again for the declared passes/mana, so its current evidence class is
    # the 1.0.30 one; the CR 307.1 correction is preserved in the patch lineage
    # (superseded_successor_patch and the appended erratum steps).
    assert (
        authority["full107"]["evidence_survival"]["MICRO_COSTS"]
        == "REQUALIFICATION_REQUIRED_FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
    )
    assert (
        authority["full107"]["successor_contract"]
        == "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_31.json"
    )
    for fixture_id in HIDDEN_ERRATA_IDS:
        # 1.0.29 re-opened every HIDDEN_* record for its arrival history and
        # 1.0.30 re-opens it again for the declared obligation pass-through, so
        # the current evidence class is the 1.0.30 one; the lossless class is
        # preserved in the patch lineage (asserted by the 1.0.28 tests).
        assert authority["full107"]["evidence_survival"][fixture_id] == (
            "REQUALIFICATION_REQUIRED_FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
        )
    # Every changed fixture needs requalification; none may inherit credit.
    for fixture_id in CHANGED_FIXTURE_IDS:
        assert authority["full107"]["evidence_survival"][fixture_id].startswith(
            "REQUALIFICATION_REQUIRED"
        )
    assert (
        authority["full107"]["evidence_migration"]["common_comparison_runtime_credit"]
        == "FRESH_CURRENT_BOUNDARY_EXECUTION_REQUIRED_ALL_107"
    )
    assert authority["full107"]["evidence_migration"]["automatic_carry_forward"] is False
    assert "PROVIDER_SELECTION" in authority["forbidden_claims"]
    assert "ARCHITECTURE_FREEZE" in authority["forbidden_claims"]

    base = REPO_ROOT / authority["full107"]["historical_base_materialization"]
    assert (
        hashlib.sha256(base.read_bytes()).hexdigest()
        == authority["full107"]["historical_base_sha256"]
    )


def test_start2_successor_matches_cr1038a_shape_and_new_digest() -> None:
    successor = _json(SUCCESSOR_PATH)
    patch = successor["record_successors"][0]
    assert patch["fixture_id"] == "WS05-CMD-START-2"
    assert successor["rules_authority"]["rule"] == "103.8a"
    assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"

    resolver = _resolver()
    record = resolver.effective_record("WS05-CMD-START-2")
    # 1.0.22 (#441 comment 6007651998): a natural game start read at the first
    # mulligan decision, P1 the starting player holding the first priority.
    assert record["execution_entry_mode"] == "NATURAL_GAME_START"
    assert record["temporal_state"] == {
        "turn_number": 0,
        "phase": "pregame",
        "step": "mulligan",
        "active_player": "P1",
        "priority_player": "P1",
        "extra_turn_queue": [],
    }
    assert "starting_player:P1" in record["expected_events"]["required_events"]
    assert "first_turn_draw_step_skipped:true" in record["expected_events"]["required_events"]
    assert "draw_step_started:P1:turn1" in record["expected_events"]["forbidden_events"]
    assert "draw_step_draw:P1:turn1" in record["expected_events"]["forbidden_events"]
    assert record["requested_state_digest"] == patch["successor_requested_state_digest"]
    assert (
        resolver.requested_state_digest(record)
        == "32ea4e9c6b8e9fa07561d076585dffdf3b92daf0f08f6fb85f87ab5709f36eac"
    )
    # The obligation is the CR 103.8a one the 1.0.6 successor stated.
    assert (
        record["obligation_digest"]
        == "bda093c040b17cf9e3447fcea28bda7f62289f14c8eb0ed1d159e0accdb6e325"
    )
    assert "RSP" not in record["knowledge_state"]["channel_policy"]
    assert record["knowledge_state"]["channel_policy"].startswith(
        "Current candidate-neutral qualification-boundary"
    )
    for current_key in ("materialization_digest", "obligation_digest", "supersedes_record_digest"):
        assert current_key in record
    for historical_key in ("materialization_digest", "obligation_digest"):
        assert historical_key in record["historical_digests"]
    assert record["obligation_digest"] == resolver.obligation_digest(record)
    assert record["materialization_digest"] == resolver.materialization_digest(record)


def test_the_predecessor_successor_contract_is_preserved_byte_for_byte() -> None:
    """Historical overlays are provenance; the new contract supersedes them.

    This is the 1.0.21 step over 1.0.20 (kept as history); the 1.0.22 step is
    test_start2_mull_errata_supersede_their_overlays_in_place.
    """

    contract = _json(V121_CONTRACT_PATH)
    predecessor = _json(V120_CONTRACT_PATH)
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_20.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V120_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    # Every predecessor overlay is carried over unchanged, in order, digests
    # included, except the rows whose lossless-library overlay now travels
    # inside a decision-script erratum (checked below).
    carried = contract["record_successors"][: len(predecessor["record_successors"])]
    assert [patch["fixture_id"] for patch in carried] == [
        patch["fixture_id"] for patch in predecessor["record_successors"]
    ]
    for new, old in zip(carried, predecessor["record_successors"], strict=True):
        if new["correction_class"] == old["correction_class"]:
            assert new == old
            continue
        if new["fixture_id"] == "MICRO_COSTS":
            # The CR 307.1 erratum now also carries its CR 302.6 consequence
            # (checked in its own test). Exactly the declared keys change;
            # everything the predecessor carried is kept.
            declared = {
                "correction_class",
                "append_native_procedure",
                "predecessor_invalidity",
                "replace",
                "successor_requested_state_digest",
            }
            assert {key: value for key, value in new.items() if key not in declared} == {
                key: value for key, value in old.items() if key not in declared
            }
            previous_steps = old["append_native_procedure"]
            assert new["append_native_procedure"][: len(previous_steps)] == previous_steps
            assert len(new["append_native_procedure"]) == len(previous_steps) + 1
            assert set(new["replace"]) == set(old["replace"]) | {"semantic_objects"}
            assert new["replace"]["temporal_state"] == old["replace"]["temporal_state"]
            assert set(new["predecessor_invalidity"]) == set(old["predecessor_invalidity"]) | {
                "controlled_since_turn_began",
                "control_history_reason",
            }
            for key, value in old["predecessor_invalidity"].items():
                assert new["predecessor_invalidity"][key] == value
            continue
        if new["fixture_id"] == "RNG_RULES_TAPE":
            # 1.0.21 supersedes its 1.0.19 SLOT-04 overlay in place and extends
            # it: the deck, the erratum steps and the digest lineage are kept.
            assert new["superseded_successor_patch"]["correction_class"] == old["correction_class"]
            assert (
                new["superseded_successor_patch"]["successor_requested_state_digest"]
                == old["successor_requested_state_digest"]
            )
            assert new["replace"]["deck_state"] == old["replace"]["deck_state"]
            # The superseded erratum steps are lineage, never active procedure.
            steps = old["append_native_procedure"]
            assert new["superseded_successor_patch"]["append_native_procedure"] == steps
            active = {step["step_id"] for step in new["append_native_procedure"]}
            assert not active & {step["step_id"] for step in steps}
            assert (
                new["predecessor_requested_state_digest"]
                == old["predecessor_requested_state_digest"]
            )
            continue
        # A lossless-library overlay now carried inside a decision-script erratum.
        assert new["fixture_id"] in CARRIED_LIBRARY_ERRATA_IDS
        assert old["correction_class"] == "LOSSLESS_LIBRARY_MATERIALIZATION_ERRATUM_SLOT04"
        assert new["replace"]["deck_state"] == old["replace"]["deck_state"]
        assert new["append_native_procedure"][0] == old["append_native_procedure"][0]
        assert (
            new["predecessor_requested_state_digest"] == old["predecessor_requested_state_digest"]
        )
    # In 1.0.21 the CR 103.8a patch still equals the 1.0.6 original.
    start2 = next(
        patch
        for patch in contract["record_successors"]
        if patch["fixture_id"] == "WS05-CMD-START-2"
    )
    original = _json(V106_CONTRACT_PATH)["record_successors"][0]
    assert start2 == {**original, "correction_class": "OFFICIAL_RULES_AUTHORITY_CORRECTION"}


def test_inside_cast_errata_reach_the_opening_cast_through_the_legal_action_domain() -> None:
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base_bundle = _json(
        REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
    )
    errata = {
        patch["fixture_id"]: patch
        for patch in contract["record_successors"]
        if "FIXTURE_SCRIPT_CONTRACT_ERRATUM" in _lineage_classes(patch)
        # The 1.0.20 residual casts open a whole obligation, not an inside-cast
        # decision; test_residual_errata_* covers them (and the 1.0.21
        # Claude-lane errata are covered by their own test).
        and patch["fixture_id"] not in RESIDUAL_ERRATA_IDS
        and patch["fixture_id"] not in CLAUDE_LANE_ERRATA_IDS
    }
    assert set(errata) == {
        "MICRO_MODES",
        "NEGATIVE_FIRST_OPTION",
        "NEGATIVE_GUI_DEFAULT",
        "NEGATIVE_RANDOM_OPTION",
        "NEGATIVE_SILENT_SKIP",
        "PILOT_TARGET_AMOUNT",
        "PILOT_MULTI_AMOUNT",
    }
    for fixture_id, patch in errata.items():
        record = resolver.effective_record(fixture_id)
        own = _own_script(record)
        first = own[0]
        # The successor's first own step is an engine-offered cast; the
        # predecessor's first step (the inside-cast decision) is preserved after
        # it, so the intended obligation is unchanged.
        assert first["decision_family"] == "priority", fixture_id
        selection = first["selection"]
        assert selection["selector_kind"] == "semantic_action"
        assert selection["semantic_value"]["action"] == "cast"
        assert selection["matches_only_provider_offered_legal_options"] is True
        assert selection["on_zero_match"] == "FAIL_CLOSED"
        # The predecessor's own inside-cast step must survive at index 1. Compare
        # against the historical base record, not against the patch the resolver
        # just applied (which would be tautological).
        base_record = next(
            item for item in base_bundle["records"] if item["fixture_id"] == fixture_id
        )
        assert own[1:] == base_record["decision_script"]
        assert base_record["decision_script"][0]["decision_family"] != "priority"
        # The cast is payable only from the record's own explicit sources.
        assert record["action_cost_state"], fixture_id
        assert record["action_cost_state"][0]["payable"] is True
        assert record["action_cost_state"][0]["explicit_payment_sources"]
        assert "FIXTURE_SCRIPT_CONTRACT_ERRATUM" in _lineage_classes(_current_patch(fixture_id))
        assert "FIXTURE_SCRIPT_CONTRACT_ERRATUM" in _lineage_classes(patch)
        assert record["requested_state_digest"] == patch["successor_requested_state_digest"]
        assert record["requested_state_digest"] != patch["predecessor_requested_state_digest"]
        # The erratum is recorded on the record itself, and it explicitly
        # disclaims prose-derived action injection. (Later errata append their
        # own steps after it, so find it by shape.)
        erratum = next(
            step
            for step in record["native_procedure"]
            if "prose_derived_action_injection" in (step.get("details") or {})
        )
        assert erratum["operation"] == "FIXTURE_ERRATUM_RECORDED_BY_SUCCESSOR_CONTRACT"
        assert erratum["details"]["prose_derived_action_injection"] is False


def test_micro_costs_correction_makes_the_scripted_sorcery_legal_and_preserves_the_obligation() -> (
    None
):
    """CR 307.1: a sorcery needs its controller's own main phase."""

    resolver = _resolver()
    record = resolver.effective_record("MICRO_COSTS")
    assert record["temporal_state"] == {
        "active_player": "P2",
        "extra_turn_queue": [],
        "phase": "precombat_main",
        "priority_player": "P2",
        "step": "main",
        "turn_number": 1,
    }
    # The intended cost/interaction obligation is untouched: the scripted cast
    # and its target assignment, the required cost event and the postcondition
    # are the predecessor's.
    first = _own_script(record)[0]
    assert first["decision_family"] == "priority"
    assert first["selection"]["semantic_value"] == {
        "action": "cast",
        "object": "obj:micro-hex",
    }
    assert "cost_determined:base_plus_3_generic" in record["expected_events"]["required_events"]
    assert record["terminal_postconditions"] == [
        "Targeting two P1 commanders while Esior is controlled adds exactly {3} total, once."
    ]
    patch = next(
        item
        for item in _json(SUCCESSOR_PATH)["record_successors"]
        if item["fixture_id"] == "MICRO_COSTS"
    )
    assert "FIXTURE_DEFECT_CORRECTION_CR307_1_CR302_6" in _lineage_classes(patch)
    assert record["repair_provenance"]["correction_class"] == patch["correction_class"]
    erratum = next(
        step["details"]
        for step in record["native_procedure"]
        if (step.get("details") or {}).get("comprehensive_rules") == "307.1"
    )
    assert erratum["comprehensive_rules"] == "307.1"
    assert erratum["provider_semantics_used"] is False


def test_micro_costs_control_history_is_the_one_turn_1_of_p2_can_reach() -> None:
    """CR 302.6: with P2 active on turn 1, P1, P3 and P4 have had no turn, so none
    of their permanents has been controlled since its controller's turn began.
    The 1.0.18 correction declares exactly that; the obligation is untouched."""
    resolver = _resolver()
    record = resolver.effective_record("MICRO_COSTS")
    base = {
        item["fixture_id"]: item
        for item in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }["MICRO_COSTS"]
    active = record["temporal_state"]["active_player"]
    assert (active, record["temporal_state"]["turn_number"]) == ("P2", 1)
    before = {item["semantic_id"]: item for item in base["semantic_objects"]}
    assert [item["semantic_id"] for item in record["semantic_objects"]] == [
        item["semantic_id"] for item in base["semantic_objects"]
    ]
    corrected = []
    for item in record["semantic_objects"]:
        old = before[item["semantic_id"]]
        changed = {key for key in item if item[key] != old.get(key)}
        if item["zone"] != "battlefield" or item.get("controlled_since_turn_began") is None:
            assert not changed
            continue
        # The only reachable value: true only for the turn-1 active player's.
        assert item["controlled_since_turn_began"] is (item["controller"] == active)
        if changed:
            assert changed == {"controlled_since_turn_began"}
            corrected.append(item["semantic_id"])
    assert sorted(corrected) == [
        "obj:P1-commander",
        "obj:cost-a",
        "obj:cost-c",
        "obj:cost-d",
        "obj:micro-cmd-b",
    ]
    assert record["obligation_digest"] == base["obligation_digest"]
    erratum = next(
        step
        for step in record["native_procedure"]
        if step["step_id"] == "erratum-micro-costs-control-history"
    )
    assert erratum["details"]["comprehensive_rules"] == "302.6"
    assert erratum["details"]["obligation_changed"] is False
    assert sorted(erratum["details"]["corrected_objects"]) == sorted(corrected)


def test_lane_rows_bound_to_corrected_fixtures_agree_with_the_records() -> None:
    """Every registered lane row must be executable against its own record.

    A lane spec that names a mana source the record does not place, or a cast
    object the record does not carry, would fail at run time for a harness
    reason rather than an engine reason. This is a static consistency check over
    the corrected fixtures; it proves nothing about engine behaviour.
    """

    from commander_lab.qualification.current_boundary import midgame_rows as mr

    resolver = _resolver()
    corrected = [
        fixture_id for fixture_id in CHANGED_FIXTURE_IDS if fixture_id != "WS05-CMD-START-2"
    ]
    checked = list(corrected)
    assert checked, "nothing was checked: corrected is empty"
    for fixture_id in checked:
        if fixture_id not in mr.ROWS:
            continue
        record = resolver.effective_record(fixture_id)
        semantic_ids = {str(o["semantic_id"]) for o in record["semantic_objects"]}
        spec = mr.ROWS[fixture_id]
        for source in spec.mana_sources:
            assert source in semantic_ids, (fixture_id, source)
        priority_steps = [
            step for step in _own_script(record) if step["decision_family"] == "priority"
        ]
        # A row that spends declared mana casts through a scripted priority step;
        # a combat or state row (no mana sources) need not script one.
        assert priority_steps or not spec.mana_sources, fixture_id
        for step in priority_steps:
            target = step["selection"]["semantic_value"].get("object")
            if target is not None:
                assert target in semantic_ids, (fixture_id, target)


def test_the_materialization_receipt_names_every_corrected_fixture() -> None:
    """The receipt must agree with the authority, not with a hard-coded default.

    The effective manifest #255 reads advertised one corrected fixture while
    nine were in effect, because the receipt fell back to a literal whenever the
    bundle carried no changed set. The authority is the sole source.
    """

    from commander_lab.qualification.current_boundary.materialization import (
        load_effective_materialization,
    )

    authority = _json(AUTHORITY_PATH)
    materialization = load_effective_materialization(REPO_ROOT)
    receipt = materialization.receipt()
    assert receipt["changed_fixture_ids"] == authority["full107"]["changed_fixture_ids"]
    assert len(receipt["changed_fixture_ids"]) == len(CHANGED_FIXTURE_IDS)
    assert receipt["contract_id"] == "commander-lab.full107/1.0.31-successor"


def test_successor_overlay_does_not_mutate_other_records() -> None:
    authority = _json(AUTHORITY_PATH)
    base = _json(REPO_ROOT / authority["full107"]["historical_base_materialization"])
    effective = _resolver().load_effective_materialization()
    old = {record["fixture_id"]: record for record in base["records"]}
    new = {record["fixture_id"]: record for record in effective["records"]}

    assert (
        effective["schema_version"]
        == "commander-lab.semantic-fixture-materialization/1.0.31-successor"
    )
    assert effective["contract_id"] == "commander-lab.full107/1.0.31-successor"
    assert effective["protocol"] == base["protocol"]
    assert effective["protocol_role"] == "HISTORICAL_FIXTURE_ENCODING_PROVENANCE"
    assert effective["qualification_boundary"] == "commander-lab.pre-freeze-qualification/2.0.0"
    assert effective["common_fixture_manifest_sha256"] == base["common_fixture_manifest_sha256"]
    assert effective["historical_authority_lock"] == base["authority_lock"]
    assert effective["authority_lock"]["receipt_path"].endswith("CURRENT_RULES_AUTHORITY.json")
    assert (
        effective["supersedes"]["historical_canonical_bundle_digest"]
        == base["canonical_bundle_digest"]
    )
    assert effective["canonical_bundle_digest"] == _resolver().canonical_bundle_digest(effective)
    Draft202012Validator(_json(MATERIALIZATION_SCHEMA_PATH)).validate(effective)
    assert old.keys() == new.keys()
    for fixture_id in old:
        if fixture_id in CHANGED_FIXTURE_IDS:
            assert old[fixture_id] != new[fixture_id]
            # Lineage is preserved rather than rewritten: the predecessor's
            # digests survive under historical_digests and the successor names
            # the record it supersedes.
            assert (
                new[fixture_id]["supersedes_record_digest"]
                == old[fixture_id]["materialization_digest"]
            )
        else:
            assert old[fixture_id] == new[fixture_id]


def test_af01_uses_current_candidate_neutral_protocol_boundary() -> None:
    boundary = _json(AF01_PATH)
    config = _json(REPO_ROOT / "config/rules_engines.json")
    protocol_schema = _json(REPO_ROOT / "schemas/engine_adapter_protocol.schema.json")

    assert boundary["candidate_neutral"] is True
    assert boundary["transport"]["required_version"] == config["protocol_version"] == "2.0.0"
    assert protocol_schema["x-commander-lab-protocol-version"] == "2.0.0"
    assert boundary["required_handshake"]["messages"] == [
        "start_engine",
        "get_provider_version",
        "get_capabilities",
    ]
    assert (
        boundary["truthful_capability_requirements"][
            "client_may_not_infer_support_from_provider_name"
        ]
        is True
    )
    assert (
        boundary["rules_authority_invariants"]["adapter_or_pilot_legality_reconstruction_forbidden"]
        is True
    )
    assert boundary["fail_closed_invariants"][
        "unsupported_production_reachable_decision"
    ].startswith("TYPED_UNSUPPORTED")


def test_af_catalog_has_exact_required_gate_set_and_no_rsp11_af01_binding() -> None:
    catalog = _json(AF_CATALOG_PATH)
    ids = [gate["id"] for gate in catalog["gates"]]
    assert ids == [f"AF{i:02d}" for i in range(12)]
    assert all(gate["required"] is True for gate in catalog["gates"])
    af01 = next(gate for gate in catalog["gates"] if gate["id"] == "AF01")
    assert "RSP 1.1" not in af01["description"]
    assert "2.0.0" in af01["description"]
    assert catalog["qualification_boundary"] == "commander-lab.pre-freeze-qualification/2.0.0"


def test_freeze_schema_binds_current_boundary_without_claiming_freeze() -> None:
    schema = _json(AF_SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    props = schema["properties"]
    assert (
        props["qualification_boundary"]["const"] == "commander-lab.pre-freeze-qualification/2.0.0"
    )
    assert props["transport_protocol_version"]["const"] == "2.0.0"
    assert (
        props["protocol_schema_identity"]["const"]
        == "git-blob:9818d20ee1309e4fde522ffbfe5340eea5145d73"
    )
    # Drift guard: the const names the protocol schema file as it is now, so a
    # regenerated protocol schema must move the const (and the Freeze evidence) with it.
    assert props["protocol_schema_identity"]["const"] == _git_blob_identity(
        REPO_ROOT / "schemas/engine_adapter_protocol.schema.json"
    )
    assert props["architecture_winner"]["const"] is False
    assert props["gate_results"]["minItems"] == props["gate_results"]["maxItems"] == 12
    assert "evidence_refs" in props["gate_results"]["items"]["required"]

    legacy = _json(
        REPO_ROOT / "qualification/protocol/ws10r/architecture_freeze_gate_catalog_v1.json"
    )
    assert legacy["protocol"] == "commander-lab.rules-service/1.1.0"


def _freeze_result(verdict: str = "PASS", freeze_eligible: bool = True) -> dict:
    return {
        "schema_version": "architecture-freeze-result/2.0.0",
        "architecture_winner": False,
        "candidate": "fixture-candidate",
        "qualification_boundary": "commander-lab.pre-freeze-qualification/2.0.0",
        "transport_protocol_version": "2.0.0",
        "protocol_schema_identity": "git-blob:9818d20ee1309e4fde522ffbfe5340eea5145d73",
        "source_lock": {
            "provider_source": {
                "repository": "example/provider",
                "commit": "a" * 40,
                "tree": "b" * 40,
            },
            "adapter_source": {
                "repository": "example/adapter",
                "commit": "c" * 40,
                "tree": "d" * 40,
            },
            "build": {
                "artifact_identity": "candidate.jar",
                "artifact_sha256": "e" * 64,
            },
        },
        "truthful_capabilities": {
            "reported_by_provider": True,
            "runtime_kind": "external_rules_engine",
            "capabilities": {
                "commander_supported": True,
                "multiplayer_supported": True,
                "deck_import_supported": True,
                "legal_actions_supported": True,
                "action_submission_supported": True,
                "event_log_supported": True,
                "headless_supported": True,
                "seed_supported": True,
                "replay_supported": True,
                "game_shutdown_supported": True,
                "engine_shutdown_supported": True,
                "priority_visible": True,
                "stack_visible": True,
                "commander_tax_visible": True,
                "commander_damage_visible": True,
                "mulligan_supported": True,
                "target_selection_supported": True,
                "mode_selection_supported": True,
                "trigger_order_supported": True,
                "concede_supported": True,
                "starting_state_injection_supported": False,
                "scenario_injection_supported": False,
            },
            "required_capabilities": [
                "commander_supported",
                "multiplayer_supported",
                "deck_import_supported",
                "legal_actions_supported",
                "action_submission_supported",
                "event_log_supported",
                "headless_supported",
                "seed_supported",
                "replay_supported",
                "game_shutdown_supported",
                "engine_shutdown_supported",
            ],
            "missing_required_capabilities": [],
        },
        "gate_results": [
            {
                "gate_id": f"AF{i:02d}",
                "verdict": verdict,
                "reason": "test evidence",
                "evidence_refs": [f"artifact:AF{i:02d}"],
            }
            for i in range(12)
        ],
        "freeze_eligible": freeze_eligible,
    }


def test_freeze_schema_rejects_wrong_protocol_schema_identity() -> None:
    validator = Draft202012Validator(_json(AF_SCHEMA_PATH))
    invalid = _freeze_result()
    invalid["protocol_schema_identity"] = "git-blob:" + "0" * 40
    with pytest.raises(ValidationError):
        validator.validate(invalid)


def test_freeze_schema_requires_all_gate_ids_once_and_evidence_refs() -> None:
    validator = Draft202012Validator(_json(AF_SCHEMA_PATH))
    validator.validate(_freeze_result())

    duplicate = _freeze_result()
    duplicate["gate_results"][11]["gate_id"] = "AF10"
    with pytest.raises(ValidationError):
        validator.validate(duplicate)

    no_evidence = _freeze_result()
    no_evidence["gate_results"][0]["evidence_refs"] = []
    with pytest.raises(ValidationError):
        validator.validate(no_evidence)


def test_freeze_eligible_true_requires_all_pass() -> None:
    validator = Draft202012Validator(_json(AF_SCHEMA_PATH))
    invalid = _freeze_result()
    invalid["gate_results"][3]["verdict"] = "PARTIAL"
    with pytest.raises(ValidationError):
        validator.validate(invalid)

    not_eligible = _freeze_result(verdict="PARTIAL", freeze_eligible=False)
    validator.validate(not_eligible)


def test_current_rules_authority_binds_current_official_rules_page() -> None:
    """The receipt must bind the current official source byte-exactly.

    The subject of this test legitimately changed: the Coordinator adjudicated on
    2026-09-27 that the direct official 2026-09-25 capture supersedes the earlier
    2026-08-07 receipt. The protections are unchanged and are still asserted -
    fail-closed reproduction, an explicit supersession record that preserves the
    prior receipt rather than deleting it, and the claim that no blanket FULL107
    rerun is owed.
    """
    receipt = _json(RULES_AUTHORITY_PATH)
    successor = _json(SUCCESSOR_PATH)
    assert receipt["authority"] == "Wizards of the Coast (direct official capture)"
    assert receipt["authority_status"] == "CURRENT_OFFICIAL_SOURCE_DIRECTLY_VERIFIED"
    source = receipt["current_official_source"]
    assert source["resolved_official_txt_url"].endswith("MagicCompRules%2020260925.txt")
    assert source["effective_date"] == "2026-09-25"
    assert "September 25, 2026" in source["document_effective_date_text"]
    assert source["rule_103_8a_exact_text"].startswith("103.8a ")
    # Byte-exact identity is now claimed and must carry a real hash.
    assert source["byte_exact_sha256"] == (
        "8d860e451f20f38865b725b42d82feb714c725373dd8f3b32b8652b3eeb070ca"
    )
    assert source["byte_exact_status"] == "DIRECT_CAPTURE_AND_HASHED"
    assert source["official_txt_bytes"] == 977752
    # The capture was independently re-fetched and corroborated.
    reverified = source["independent_reverification"]
    assert reverified["effective_date_text_confirmed"] is True
    assert reverified["rule_103_8a_text_matches_capture_verbatim"] is True

    # The superseded receipt is recorded, not erased.
    supersedes = receipt["supersedes"]
    assert supersedes["effective_date"] == "2026-08-07"
    assert supersedes["disposition"] == "STALE_RECEIPT"
    assert supersedes["preserved_not_deleted"] is True
    assert "404" in supersedes["reason"]

    impact = receipt["rules_semantic_impact"]
    assert impact["FULL107_RUNTIME_EVIDENCE_INVALIDATED"] == "NO"
    assert impact["FULL107_BLANKET_RERUN_REQUIRED"] == "NO"
    assert receipt["reproduction"]["fail_closed_if_rules_page_target_changes"] is True
    assert receipt["reproduction"]["fail_closed_on_source_drift"] is True

    assert successor["rules_authority"]["current_authority_status"] == receipt["authority_status"]
    assert successor["rules_authority"]["semantic_basis_effective_date"] == "2026-09-25"
    # The byte-identity claim is now true and must agree with the receipt.
    assert successor["rules_authority"]["byte_identity_claim"] is True
    assert successor["rules_authority"]["byte_exact_sha256"] == source["byte_exact_sha256"]
    assert successor["rules_authority"]["freshness_conflict_resolved"] == "2026-09-27"


def test_freeze_schema_rejects_unbound_source_or_capabilities() -> None:
    validator = Draft202012Validator(_json(AF_SCHEMA_PATH))

    no_source = _freeze_result()
    no_source["source_lock"] = {}
    with pytest.raises(ValidationError):
        validator.validate(no_source)

    no_capabilities = _freeze_result()
    no_capabilities["truthful_capabilities"] = {}
    with pytest.raises(ValidationError):
        validator.validate(no_capabilities)

    missing_capability = _freeze_result()
    missing_capability["truthful_capabilities"]["missing_required_capabilities"] = [
        "legal_actions_supported"
    ]
    with pytest.raises(ValidationError):
        validator.validate(missing_capability)


def test_historical_full107_runtime_credit_is_not_automatically_promoted() -> None:
    authority = _json(AUTHORITY_PATH)
    migration = authority["full107"]["evidence_migration"]
    assert migration["protocol_boundary_changed"] is True
    assert migration["automatic_carry_forward"] is False
    assert migration["source_identity_alone_is_sufficient"] is False
    assert migration["impact_adjudication_required"] is True
    assert (
        migration["common_comparison_runtime_credit"]
        == "FRESH_CURRENT_BOUNDARY_EXECUTION_REQUIRED_ALL_107"
    )


def test_slot04_hidden_errata_make_the_hidden_state_lossless_without_changing_the_obligation() -> (
    None
):
    """#255 comment 5925956587: a partial library and an untyped face-down state
    fail closed, so the HIDDEN records are corrected and versioned.

    Each corrected record keeps every predecessor object and obligation; it gains
    exactly a typed face-down state and a complete checkpoint library and hands.
    """
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    errata = {
        patch["fixture_id"]: patch
        for patch in contract["record_successors"]
        if patch.get("correction_class") == "LOSSLESS_HIDDEN_STATE_MATERIALIZATION_ERRATUM_SLOT04"
    }
    assert sorted(errata) == sorted(HIDDEN_ERRATA_IDS)
    for fixture_id in HIDDEN_ERRATA_IDS:
        record = resolver.effective_record(fixture_id)
        predecessor = base[fixture_id]
        # The obligation is untouched: its digest is the predecessor's.
        assert record["obligation_digest"] == predecessor["obligation_digest"]
        assert record["expected_events"] == predecessor["expected_events"]
        assert record["terminal_postconditions"] == predecessor["terminal_postconditions"]
        assert (
            record["knowledge_state"]["viewer_states"]
            == predecessor["knowledge_state"]["viewer_states"]
        )
        # The requested state changed, so its digest moved and lineage survives.
        assert record["requested_state_digest"] != predecessor["requested_state_digest"]
        assert record["requested_state_digest"] == resolver.requested_state_digest(record)
        assert record["supersedes_record_digest"] == predecessor["materialization_digest"]
        assert record["historical_digests"]["obligation_digest"] == predecessor["obligation_digest"]
        # Objects: exactly the predecessor's, the face-down one now typed.
        typed = [o for o in record["semantic_objects"] if o.get("face_down_type")]
        assert [(o["semantic_id"], o["face_down_type"]) for o in typed] == [
            ("obj:facedown", "MANIFESTED")
        ]
        untyped = [
            {k: v for k, v in o.items() if k != "face_down_type"}
            for o in record["semantic_objects"]
        ]
        assert untyped == predecessor["semantic_objects"]
        # Deck state: one complete entry per player, template remainder exact.
        decks = {deck["player_id"]: deck for deck in record["deck_state"]}
        assert sorted(decks) == ["P1", "P2", "P3", "P4"]
        hands = {pid: deck["checkpoint_hand"]["template_count"] for pid, deck in decks.items()}
        # P1 is the active player of a four-player table: rule 103.8a skips the
        # first draw only in a two-player game, so P1 holds 7 + 1.
        assert hands == {"P1": 8, "P2": 7, "P3": 7, "P4": 7}
        for deck in decks.values():
            assert deck["library_template"] == {"card_identity": "Mountain", "count": 99}
            assert deck["checkpoint_hand"]["completeness"] == "COMPLETE"
        library = decks["P2"]["checkpoint_library"]
        assert library["completeness"] == "COMPLETE_TOP_TO_BOTTOM"
        assert library["runs"] == [
            {"semantic_id": "obj:hidden-lib-0"},
            {"card_identity": "Mountain", "count": 99 - hands["P2"]},
        ]
        # No other player's library is declared: it holds template cards only.
        assert all("checkpoint_library" not in decks[pid] for pid in ("P1", "P3", "P4"))
        assert "LOSSLESS_HIDDEN_STATE_MATERIALIZATION_ERRATUM_SLOT04" in _lineage_classes(
            _current_patch(fixture_id)
        )
        erratum = record["native_procedure"][-1]
        assert erratum["operation"] == "FIXTURE_ERRATUM_RECORDED_BY_SUCCESSOR_CONTRACT"
        assert erratum["details"]["obligation_changed"] is False
        assert erratum["details"]["provider_semantics_used"] is False
        assert errata[fixture_id]["predecessor_invalidity"]["untyped_face_down_objects"] == [
            "obj:facedown"
        ]
        assert errata[fixture_id]["predecessor_invalidity"]["partial_library_objects"] == [
            "obj:hidden-lib-0"
        ]


def test_the_other_hidden_records_keep_their_predecessor_bytes() -> None:
    """The HIDDEN_05-18 rows without an event-scenario erratum yet keep their
    predecessor bytes, so they still fail closed on the lossless lane."""
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    for index in range(5, 19):
        fixture_id = f"HIDDEN_{index:02d}"
        if fixture_id in (
            *HIDDEN_EVENT_ERRATA_IDS,
            *LATE_HIDDEN_EVENT_ERRATA_IDS,
            *BATCH5_HIDDEN_EVENT_ERRATA_IDS,
            *BATCH6_HIDDEN_EVENT_ERRATA_IDS,
        ):
            continue
        assert fixture_id not in CHANGED_FIXTURE_IDS
        record = resolver.effective_record(fixture_id)
        assert record == base[fixture_id]
        assert "deck_state" not in record
        assert not any(o.get("face_down_type") for o in record["semantic_objects"])


def test_the_successor_schema_types_the_face_down_state_and_the_deck_state() -> None:
    schema = _json(MATERIALIZATION_SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    effective = _resolver().load_effective_materialization()
    validator = Draft202012Validator(schema)
    validator.validate(effective)

    def mutated(fixture_id: str, mutate) -> dict:  # type: ignore[no-untyped-def]
        candidate = json.loads(json.dumps(effective))
        record = next(r for r in candidate["records"] if r["fixture_id"] == fixture_id)
        mutate(record)
        return candidate

    def manual(record: dict) -> None:
        next(o for o in record["semantic_objects"] if o.get("face_down"))["face_down_type"] = (
            "MANUAL"
        )

    def typed_face_up(record: dict) -> None:
        exile = next(o for o in record["semantic_objects"] if o["zone"] == "exile")
        exile["face_down_type"] = "MANIFESTED"

    def partial(record: dict) -> None:
        deck = next(d for d in record["deck_state"] if "checkpoint_library" in d)
        deck["checkpoint_library"]["completeness"] = "PARTIAL"

    for mutation in (manual, typed_face_up, partial):
        with pytest.raises(ValidationError):
            validator.validate(mutated("HIDDEN_04", mutation))
    # The 1.0.7 schema does not know the lossless shapes at all.
    with pytest.raises(ValidationError):
        Draft202012Validator(
            _json(
                REPO_ROOT
                / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_7_SUCCESSOR.json"
            )
        ).validate(effective)


def test_hidden_event_errata_add_a_real_event_and_keep_the_obligation() -> None:
    """HIDDEN_07, 08, 09, 14, 17 and 18 name a reveal, a look, a search, a
    hidden target, a copy and a private look but no event that causes one. The successor adds the causing objects and a decision script
    that only selects engine offers; the obligation and the lossless base state
    are unchanged."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    lossless = resolver.effective_record("HIDDEN_01")
    errata = {
        patch["fixture_id"]: patch
        for patch in contract["record_successors"]
        if patch.get("correction_class") == "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04"
        and patch["fixture_id"] not in LATE_HIDDEN_EVENT_ERRATA_IDS
        and patch["fixture_id"] not in BATCH5_HIDDEN_EVENT_ERRATA_IDS
        and patch["fixture_id"] not in BATCH6_HIDDEN_EVENT_ERRATA_IDS
    }
    assert sorted(errata) == sorted(HIDDEN_EVENT_ERRATA_IDS)
    added = {
        "HIDDEN_07": {"obj:hidden07-telepathy": "Telepathy", "obj:hidden07-island": "Island"},
        "HIDDEN_08": {"obj:hidden08-spy": "Orcish Spy"},
        "HIDDEN_09": {
            "obj:hidden09-portal": "Planar Portal",
            **{f"obj:hidden09-island-{i}": "Island" for i in range(1, 7)},
        },
        "HIDDEN_14": {
            "obj:hidden14-mastery": "Mastery of the Unseen",
            **{f"obj:hidden14-plains-{i}": "Plains" for i in range(1, 5)},
            "obj:hidden14-pyromancer": "Prodigal Pyromancer",
        },
        "HIDDEN_17": {
            "obj:hidden17-mastery": "Mastery of the Unseen",
            **{f"obj:hidden17-plains-{i}": "Plains" for i in range(1, 5)},
            "obj:hidden17-image": "Phantasmal Image",
            "obj:hidden17-island-1": "Island",
            "obj:hidden17-island-2": "Island",
        },
        "HIDDEN_18": {"obj:hidden18-spy": "Orcish Spy"},
    }
    p2_owned = {
        *added["HIDDEN_09"],
        *(semantic_id for semantic_id in added["HIDDEN_14"] if "pyromancer" not in semantic_id),
        *(
            semantic_id
            for semantic_id in added["HIDDEN_17"]
            if "mastery" in semantic_id or "plains" in semantic_id
        ),
    }
    for fixture_id in HIDDEN_EVENT_ERRATA_IDS:
        record = resolver.effective_record(fixture_id)
        predecessor = base[fixture_id]
        assert record["obligation_digest"] == predecessor["obligation_digest"]
        assert record["expected_events"] == predecessor["expected_events"]
        assert (
            record["knowledge_state"]["viewer_states"]
            == predecessor["knowledge_state"]["viewer_states"]
        )
        assert predecessor["decision_script"] == []
        assert record["deck_state"] == lossless["deck_state"]
        objects = {o["semantic_id"]: o for o in record["semantic_objects"]}
        for semantic_id, card in added[fixture_id].items():
            assert objects[semantic_id]["card_identity"] == card
            assert objects[semantic_id]["owner"] == ("P2" if semantic_id in p2_owned else "P1")
        assert len(objects) == len(lossless["semantic_objects"]) + len(added[fixture_id])
        for step in record["decision_script"]:
            selection = step["selection"]
            assert selection["matches_only_provider_offered_legal_options"] is True
            assert selection["on_zero_match"] == selection["on_multiple_match"] == "FAIL_CLOSED"
        assert "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04" in _lineage_classes(
            _current_patch(fixture_id)
        )
        erratum = errata[fixture_id]["append_native_procedure"][-1]["details"]
        assert erratum["obligation_changed"] is False
        assert erratum["prose_derived_action_injection"] is False


def test_card_library_errata_complete_the_library_and_keep_the_obligation() -> None:
    """CARD_09/12/15/27/29 name only the top library cards their obligation
    uses; under SLOT-04 a partial library fails closed, so the successor
    declares the complete checkpoint library and hands and changes nothing
    else. They are outside the provider denominator, which stays 107 rows."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    denominator = set(
        _json(REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json")["fixture_ids"]
    )
    errata = {
        patch["fixture_id"]: patch
        for patch in contract["record_successors"]
        if (
            patch.get("correction_class") == "LOSSLESS_LIBRARY_MATERIALIZATION_ERRATUM_SLOT04"
            or patch["fixture_id"] in CARRIED_LIBRARY_ERRATA_IDS
        )
        and patch["fixture_id"] not in REPLAY_LIBRARY_ERRATA_IDS
        and patch["fixture_id"] not in CLAUDE_LANE_ERRATA_IDS
    }
    assert sorted(errata) == CARD_LIBRARY_ERRATA_IDS
    assert contract["change_accounting"]["unchanged_provider_denominator_rows"] == 107 - len(
        DENOMINATOR_CHANGED_FIXTURE_IDS
    )
    for fixture_id in CARD_LIBRARY_ERRATA_IDS:
        assert fixture_id not in denominator
        script_erratum = fixture_id in CARRIED_LIBRARY_ERRATA_IDS
        added = _declared_object_additions(errata[fixture_id])
        assert sorted(errata[fixture_id]["replace"]) == (
            sorted(["decision_script", "deck_state", *(["semantic_objects"] if added else [])])
            if script_erratum
            else ["deck_state"]
        )
        record = resolver.effective_record(fixture_id)
        predecessor = base[fixture_id]
        assert record["obligation_digest"] == predecessor["obligation_digest"]
        _assert_objects_only_gain_declared_additions(record, predecessor, added)
        if not script_erratum:
            assert record["decision_script"] == predecessor["decision_script"]
        library_objects = sorted(
            (o for o in predecessor["semantic_objects"] if o["zone"] == "library"),
            key=lambda o: o["zone_position"],
        )
        p1 = next(d for d in record["deck_state"] if d["player_id"] == "P1")
        runs = p1["checkpoint_library"]["runs"]
        assert p1["checkpoint_library"]["completeness"] == "COMPLETE_TOP_TO_BOTTOM"
        assert [run.get("semantic_id") for run in runs[:-1]] == [
            o["semantic_id"] for o in library_objects
        ]
        assert runs[-1] == {"card_identity": "Mountain", "count": 99 - 8}
        assert all(d["checkpoint_hand"]["completeness"] == "COMPLETE" for d in record["deck_state"])


def test_card_script_errata_answer_the_engine_asked_decisions_and_keep_the_obligation() -> None:
    """The AF07 decision-script errata only add, reorder or retype the steps
    that answer decisions the Rules Core itself asks; the obligation, the
    objects and the denominator stay as they were."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    denominator = set(
        _json(REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json")["fixture_ids"]
    )
    errata = {
        patch["fixture_id"]: patch
        for patch in contract["record_successors"]
        if patch.get("correction_class") == "ACTUAL_CARD_DECISION_SCRIPT_ERRATUM"
    }
    assert sorted(errata) == sorted(
        [*CARRIED_LIBRARY_ERRATA_IDS, *CARD_SCRIPT_ERRATA_IDS, *FINAL_CARD_SCRIPT_ERRATA_IDS]
    )
    for fixture_id, patch in errata.items():
        assert fixture_id not in denominator
        record = resolver.effective_record(fixture_id)
        predecessor = base[fixture_id]
        assert record["obligation_digest"] == predecessor["obligation_digest"]
        cast = tuple(_declared_causal_casts(patch))
        _assert_objects_only_gain_declared_additions(
            record, predecessor, _declared_object_additions(patch), cast
        )
        if cast:
            # A causal cast replaces the predecessor's stack entries entirely.
            assert record["stack_state"] == []
            assert {entry["source_semantic_id"] for entry in predecessor["stack_state"]} == set(
                cast
            )
        assert record["expected_events"] == predecessor["expected_events"]
        assert record["terminal_postconditions"] == predecessor["terminal_postconditions"]
        assert (
            patch["predecessor_invalidity"]["predecessor_decision_script"]
            == (predecessor["decision_script"])
        )
        allowed = {"decision_script", "action_cost_state", "deck_state", "temporal_state"}
        if _declared_object_additions(patch):
            # Only an erratum that declares its added objects may touch them.
            allowed.add("semantic_objects")
        if _declared_causal_casts(patch):
            allowed.add("stack_state")
        assert set(patch["replace"]) <= allowed
        # Later errata append their own native procedure after it, so find the
        # 1.0.18 decision-script erratum by its class.
        erratum = next(
            step["details"]
            for step in record["native_procedure"]
            if (step.get("details") or {}).get("erratum_class")
            == "ACTUAL_CARD_DECISION_SCRIPT_ERRATUM"
        )
        assert erratum["erratum_class"] == "ACTUAL_CARD_DECISION_SCRIPT_ERRATUM"
        assert erratum["obligation_changed"] is False
        assert erratum["prose_derived_action_injection"] is False
        objects = {o["semantic_id"] for o in record["semantic_objects"]}
        for step in record["decision_script"]:
            assert step["forbidden_fallbacks"]
            assert step["selection"]["on_multiple_match"] == "FAIL_CLOSED"
            value = step["selection"]["semantic_value"]
            named = (
                [value]
                if isinstance(value, str)
                else value
                if isinstance(value, list)
                else [value.get("object")]
                if isinstance(value, dict) and "object" in value
                else list(value)
                if isinstance(value, dict)
                else []
            )
            for item in named:
                if isinstance(item, str) and item.startswith("obj:"):
                    assert item in objects, (fixture_id, item)


def test_late_hidden_event_errata_add_a_scry_and_a_pile_split() -> None:
    """HIDDEN_10 (scry knowledge) and HIDDEN_13 (pile metadata) name a scry and
    piles but no event that makes them. The successor adds Magma Jet (scry 2)
    and Fact or Fiction on top of the lossless base, with P1's requested
    library top as complete checkpoint library runs. The obligation is
    unchanged; HIDDEN_13 declares the cast's legal reveal of the five cards."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    lossless = resolver.effective_record("HIDDEN_01")
    patches = {
        patch["fixture_id"]: patch
        for patch in contract["record_successors"]
        if patch["fixture_id"] in LATE_HIDDEN_EVENT_ERRATA_IDS
    }
    assert sorted(patches) == sorted(LATE_HIDDEN_EVENT_ERRATA_IDS)
    expected_library = {
        "HIDDEN_10": ["Counterspell", "Brainstorm"],
        "HIDDEN_13": ["Counterspell", "Brainstorm", "Ponder", "Preordain", "Opt"],
    }
    for fixture_id in LATE_HIDDEN_EVENT_ERRATA_IDS:
        assert patches[fixture_id]["correction_class"] == "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04"
        record = resolver.effective_record(fixture_id)
        predecessor = base[fixture_id]
        assert record["obligation_digest"] == predecessor["obligation_digest"]
        assert record["expected_events"] == predecessor["expected_events"]
        assert predecessor["decision_script"] == []
        objects = {o["semantic_id"]: o for o in record["semantic_objects"]}
        library = sorted(
            (o for o in objects.values() if o["zone"] == "library" and o["owner"] == "P1"),
            key=lambda o: o["zone_position"],
        )
        assert [o["card_identity"] for o in library] == expected_library[fixture_id]
        p1 = next(d for d in record["deck_state"] if d["player_id"] == "P1")
        runs = p1["checkpoint_library"]["runs"]
        assert [run.get("semantic_id") for run in runs[:-1]] == [o["semantic_id"] for o in library]
        assert runs[-1] == {"card_identity": "Mountain", "count": 99 - 8}
        others = [d for d in record["deck_state"] if d["player_id"] != "P1"]
        assert others == [d for d in lossless["deck_state"] if d["player_id"] != "P1"]
        state = record["knowledge_state"]["viewer_states"][0]
        old_state = predecessor["knowledge_state"]["viewer_states"][0]
        for key, value in old_state.items():
            if key != "temporary_permissions":
                assert state[key] == value, (fixture_id, key)
        for step in record["decision_script"]:
            assert step["selection"]["on_multiple_match"] == "FAIL_CLOSED"
    h13 = resolver.effective_record("HIDDEN_13")["knowledge_state"]["viewer_states"][0]
    assert h13["temporary_permissions"] == [
        {"object": f"obj:hidden13-lib-{i}", "permission": "reveal", "viewer": "ALL_PLAYERS"}
        for i in range(5)
    ]
    h10 = resolver.effective_record("HIDDEN_10")["knowledge_state"]["viewer_states"][0]
    assert h10["temporary_permissions"] == []
    assert h10["known_library_ranges"] == [
        {"count": 2, "ordered": True, "player": "P1", "start": 0, "viewer": "P1"}
    ]


def test_batch6_hidden11_adds_ordered_look_then_native_shuffle_without_changing_obligation() -> (
    None
):
    contract = _json(V117_CONTRACT_PATH)
    predecessor = _json(V116_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    assert [patch["fixture_id"] for patch in added] == BATCH6_HIDDEN_EVENT_ERRATA_IDS

    patch = added[0]
    assert patch["fixture_id"] == "HIDDEN_11"
    assert patch["correction_class"] == "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04"
    assert patch["authority_overlay"]["comprehensive_rules_rule"] == "701.24a"
    assert patch["successor_requested_state_digest"] == (
        "b326e480861f33a9aabac35a2ce614725fed48bc7ac5e537fe2c19be0b0f2928"
    )

    record = resolver.effective_record("HIDDEN_11")
    old = base["HIDDEN_11"]
    assert record["requested_state_digest"] == patch["successor_requested_state_digest"]
    assert record["obligation_digest"] == old["obligation_digest"]
    assert record["expected_events"] == old["expected_events"]
    assert record["terminal_postconditions"] == old["terminal_postconditions"]
    assert "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04" in _lineage_classes(_current_patch("HIDDEN_11"))

    viewer = record["knowledge_state"]["viewer_states"][0]
    assert viewer["obligation"] == "shuffle invalidates order knowledge"
    assert viewer["invalidation_conditions"] == ["P2 library shuffled"]
    assert viewer["known_library_ranges"] == [
        {
            "before_event": "shuffle",
            "count": 3,
            "ordered": True,
            "player": "P2",
            "start": 0,
            "viewer": "P1",
        }
    ]

    assert [step["causal_step_id"] for step in _own_script(record)] == [
        "spy-look",
        "spy-target-p2",
        "elixir-shuffle",
    ]
    for step in record["decision_script"]:
        selection = step["selection"]
        assert selection["matches_only_provider_offered_legal_options"] is True
        assert selection["on_zero_match"] == selection["on_multiple_match"] == "FAIL_CLOSED"

    objects = {obj["semantic_id"]: obj for obj in record["semantic_objects"]}
    assert objects["obj:hidden11-spy"]["card_identity"] == "Orcish Spy"
    assert objects["obj:hidden11-elixir"]["card_identity"] == "Elixir of Immortality"
    assert [objects[f"obj:hidden11-lib-{i}"]["zone_position"] for i in (1, 2)] == [1, 2]

    p2 = next(deck for deck in record["deck_state"] if deck["player_id"] == "P2")
    assert p2["checkpoint_library"]["completeness"] == "COMPLETE_TOP_TO_BOTTOM"
    runs = p2["checkpoint_library"]["runs"]
    assert [run.get("semantic_id") for run in runs[:3]] == [
        "obj:hidden-lib-0",
        "obj:hidden11-lib-1",
        "obj:hidden11-lib-2",
    ]
    # The complete native library: the three requested cards over every template
    # card outside the hand (battlefield Mountains are requested objects, not
    # template cards), and the face-down object typed as on every lossless row.
    assert runs[3:] == [
        {
            "card_identity": "Mountain",
            "count": p2["library_template"]["count"] - p2["checkpoint_hand"]["template_count"],
        }
    ]
    assert objects["obj:facedown"]["face_down_type"] == "MANIFESTED"
    assert not any(o.get("face_down") and not o.get("face_down_type") for o in objects.values())


def test_batch6_hidden06_and_hidden12_add_native_invalidation_and_control_routes() -> None:
    contract = _json(V117_CONTRACT_PATH)
    predecessor = _json(V116_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    by_id = {patch["fixture_id"]: patch for patch in added}
    assert list(by_id) == BATCH6_HIDDEN_EVENT_ERRATA_IDS

    expected_digests = {
        "HIDDEN_06": "6e76fe052384d35fde93725ac46e74b0f999e20d8fdfe5a19732a3d1d5225b00",
        "HIDDEN_12": "f630608c9f3fa6f639c50ca6dafa371cc14a22e1a16125dc15536b1389161b89",
    }
    expected_steps = {
        "HIDDEN_06": [
            "cast-gonti",
            "gonti-target-opponent",
            "gonti-exile-face-down",
            "cast-exiled-card",
        ],
        "HIDDEN_12": ["activate-mindslaver", "mindslaver-target-p2"],
    }
    for fixture_id in ("HIDDEN_06", "HIDDEN_12"):
        patch = by_id[fixture_id]
        record = resolver.effective_record(fixture_id)
        old = base[fixture_id]
        assert old["decision_script"] == []
        assert patch["correction_class"] == "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04"
        assert patch["successor_requested_state_digest"] == expected_digests[fixture_id]
        assert record["requested_state_digest"] == expected_digests[fixture_id]
        assert record["obligation_digest"] == old["obligation_digest"]
        assert record["expected_events"] == old["expected_events"]
        assert record["terminal_postconditions"] == old["terminal_postconditions"]
        assert record["knowledge_state"]["viewer_states"] == old["knowledge_state"]["viewer_states"]
        assert "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04" in _lineage_classes(
            _current_patch(fixture_id)
        )
        assert [step["causal_step_id"] for step in _own_script(record)] == (
            expected_steps[fixture_id]
        )
        for step in record["decision_script"]:
            selection = step["selection"]
            assert selection["matches_only_provider_offered_legal_options"] is True
            assert selection["on_zero_match"] == selection["on_multiple_match"] == "FAIL_CLOSED"
        p2 = next(deck for deck in record["deck_state"] if deck["player_id"] == "P2")
        assert p2["checkpoint_library"]["completeness"] == "COMPLETE_TOP_TO_BOTTOM"

    h06 = resolver.effective_record("HIDDEN_06")
    h06_objects = {obj["semantic_id"]: obj for obj in h06["semantic_objects"]}
    assert h06_objects["obj:hidden-hand"]["card_identity"] == "Memnite"
    assert h06_objects["obj:hidden-hand"]["zone"] == "library"
    assert h06_objects["obj:hidden-hand"]["zone_position"] == 0
    assert h06_objects["obj:hidden06-gonti"]["card_identity"] == "Gonti, Lord of Luxury"
    assert h06["knowledge_state"]["viewer_states"][0]["invalidation_conditions"] == [
        "object changes zone or becomes a new object"
    ]

    h12 = resolver.effective_record("HIDDEN_12")
    h12_objects = {obj["semantic_id"]: obj for obj in h12["semantic_objects"]}
    assert h12_objects["obj:hidden12-mindslaver"]["card_identity"] == "Mindslaver"
    assert h12_objects["obj:hidden12-p3-hand"]["owner"] == "P3"
    assert h12_objects["obj:hidden12-p3-hand"]["zone"] == "hand"
    assert h12["temporal_state"] == {
        "active_player": "P1",
        "extra_turn_queue": [],
        "phase": "precombat_main",
        "priority_player": "P1",
        "step": "main",
        "turn_number": 1,
    }
    # The checkpoint state the engine restores at precombat main: P1's
    # manifested 2/2 tapped (no attack declaration on the way to P2's turn),
    # P1's eight cards and no maximum hand size (no cleanup discard), P3's
    # seven-card opening hand plus the requested Mind Stone.
    assert h12_objects["obj:facedown"]["tapped"] is True
    assert h12_objects["obj:facedown"]["face_down_type"] == "MANIFESTED"
    assert h12_objects["obj:hidden12-tower"]["card_identity"] == "Reliquary Tower"
    h12_hands = {
        deck["player_id"]: deck["checkpoint_hand"]["template_count"] for deck in h12["deck_state"]
    }
    assert (h12_hands["P1"], h12_hands["P3"]) == (8, 7)
    assert h12["knowledge_state"]["viewer_states"][0]["temporary_permissions"] == [
        {
            "controlled_player": "P2",
            "controller": "P1",
            "permission": "only information P1 is entitled to while making P2 decisions under rules",
        }
    ]
    details = next(
        step["details"]
        for step in reversed(h12["native_procedure"])
        if "measurement_progression" in (step.get("details") or {})
    )
    assert details["measurement_progression"] == (
        "ENGINE_OFFERED_PASS_PRIORITY_ONLY_UNTIL_FIRST_ACTING_FOR_FRAME_THEN_SUBMIT_ITS_EXACT_PASS"
    )


def test_batch5_hidden_event_errata_add_a_real_event_and_keep_the_obligation() -> None:
    """HIDDEN_05 (a persistent look at a face-down exiled card), HIDDEN_15 (source
    metadata) and HIDDEN_16 (ability metadata) name a hidden exile, source or
    ability, but no event ever makes one. The 1.0.16 successor adds the event on
    the lossless base; the obligation and the viewer state are unchanged."""
    contract = _json(V116_CONTRACT_PATH)
    predecessor = _json(V115_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    assert [patch["fixture_id"] for patch in added] == BATCH5_HIDDEN_EVENT_ERRATA_IDS
    for patch in added:
        fixture_id = patch["fixture_id"]
        assert patch["correction_class"] == "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04"
        record = resolver.effective_record(fixture_id)
        old = base[fixture_id]
        assert old["decision_script"] == []
        assert record["obligation_digest"] == old["obligation_digest"]
        assert record["expected_events"] == old["expected_events"]
        assert record["terminal_postconditions"] == old["terminal_postconditions"]
        assert record["knowledge_state"]["viewer_states"] == old["knowledge_state"]["viewer_states"]
        assert "HIDDEN_EVENT_SCENARIO_ERRATUM_SLOT04" in _lineage_classes(
            _current_patch(fixture_id)
        )
        erratum = patch["append_native_procedure"][-1]["details"]
        assert erratum["obligation_changed"] is False
        assert erratum["prose_derived_action_injection"] is False
        for step in record["decision_script"]:
            selection = step["selection"]
            assert selection["matches_only_provider_offered_legal_options"] is True
            assert selection["on_zero_match"] == selection["on_multiple_match"] == "FAIL_CLOSED"
        objects = {o["semantic_id"]: o for o in record["semantic_objects"]}
        # The lossless base: a typed face-down state, complete libraries and hands.
        assert objects["obj:facedown"]["face_down_type"] == "MANIFESTED"
        assert not any(o.get("face_down") and not o.get("face_down_type") for o in objects.values())
        p2 = next(d for d in record["deck_state"] if d["player_id"] == "P2")
        runs = p2["checkpoint_library"]["runs"]
        assert p2["checkpoint_library"]["completeness"] == "COMPLETE_TOP_TO_BOTTOM"
        assert sum(1 if "semantic_id" in run else run["count"] for run in runs) == (
            p2["library_template"]["count"]
            - p2["checkpoint_hand"]["template_count"]
            + sum(1 for run in runs if "semantic_id" in run)
        )
    # HIDDEN_05: the honey-bound card is P2's library top, obj:hidden-lib-0 is fifth,
    # so P1's look at the top four never shows it; Gonti grants the look and P2's
    # Bolt removes Gonti before the look is measured.
    h05 = resolver.effective_record("HIDDEN_05")
    objects = {o["semantic_id"]: o for o in h05["semantic_objects"]}
    assert objects["obj:hidden-hand"]["zone"] == "library"
    assert objects["obj:hidden-hand"]["zone_position"] == 0
    assert objects["obj:hidden-hand"]["face_down"] is False
    assert objects["obj:hidden-lib-0"]["zone_position"] == 4
    assert [step["selection"]["semantic_value"] for step in _own_script(h05)][2] == (
        "obj:hidden-hand"
    )
    assert objects["obj:hidden05-gonti"]["card_identity"] == "Gonti, Lord of Luxury"
    assert _own_script(h05)[-1]["selection"]["semantic_value"] == "obj:hidden05-gonti"
    state = h05["knowledge_state"]["viewer_states"][0]
    assert state["temporary_permissions"] == [
        {
            "object": "obj:hidden-hand",
            "permission": "look_at_face_down_exile",
            "persists_while_in_same_exile_object": True,
            "viewer": "P1",
        }
    ]
    # HIDDEN_15/16: Ransom Note cloaks P2's library top; only HIDDEN_16 declares
    # the hidden card's rules-text fragment for the ability-metadata scan.
    for fixture_id in ("HIDDEN_15", "HIDDEN_16"):
        record = resolver.effective_record(fixture_id)
        objects = {o["semantic_id"]: o for o in record["semantic_objects"]}
        tag = fixture_id.lower().replace("_", "")
        assert objects[f"obj:{tag}-note"]["card_identity"] == "Ransom Note"
        assert objects[f"obj:{tag}-note"]["controller"] == "P2"
        assert [step["decision_family"] for step in _own_script(record)] == [
            "priority",
            "choose_mode",
            "priority",
            "target",
            "choose_use",
        ]
        notes = objects["obj:hidden-lib-0"].get("construction_notes") or []
        texts = [note for note in notes if note.startswith("oracle_ability_text:")]
        assert texts == (
            ["oracle_ability_text:then shuffle and put that card on top"]
            if fixture_id == "HIDDEN_16"
            else []
        )


def test_card06_obligation_erratum_is_versioned_with_its_predecessor_preserved() -> None:
    """Harmonic Prodigy doubles only abilities of Shamans and other Wizards; Docent
    of Perfection is an Insect Horror, so the predecessor obligation is impossible.
    The 1.0.18 erratum names a Wizard instead, changes the obligation digest
    explicitly and keeps the predecessor obligation as provenance."""
    contract = _json(V118_CONTRACT_PATH)
    predecessor = _json(V117_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    assert [patch["fixture_id"] for patch in added] == [
        *CARD_OBLIGATION_ERRATA_IDS,
        *FINAL_CARD_SCRIPT_ERRATA_IDS,
        *CARD_SCENARIO_ERRATA_IDS,
        *CARD_VEHICLE_OBLIGATION_ERRATA_IDS,
        *CARD_CAUSAL_SCENARIO_ERRATA_IDS,
    ]
    patch = added[0]
    old = base["CARD_06"]
    assert patch["correction_class"] == "ACTUAL_CARD_OBLIGATION_ERRATUM"
    assert patch["predecessor_requested_state_digest"] == old["requested_state_digest"]
    assert patch["digest_migration"]["obligation_digest"] == "CHANGED_OBLIGATION_ERRATUM"
    details = patch["append_native_procedure"][0]["details"]
    assert details["obligation_changed"] is True
    assert details["predecessor_terminal_postconditions"] == old["terminal_postconditions"]
    assert details["predecessor_obligation_digest"] == old["obligation_digest"]
    # The Oracle basis: the doubler's own condition and both creatures' type lines.
    oracle = details["oracle_basis"]
    assert "another Wizard" in oracle["Harmonic Prodigy"]["relevant_text"]
    assert "Wizard" not in oracle["Docent of Perfection"]["type_line"]
    assert oracle["Talrand, Sky Summoner"]["type_line"].endswith("Wizard")
    # An external Oracle receipt is still owed; the erratum says so instead of
    # presenting provider copies as the official source.
    assert (
        details["oracle_receipt"]["status"]
        == "PROVIDER_CROSS_CHECKED_COPY_EXTERNAL_RECEIPT_PENDING"
    )

    record = next(
        r
        for r in resolver.load_effective_materialization()["records"]
        if r["fixture_id"] == "CARD_06"
    )
    assert record["card_authority_binding"] == old["card_authority_binding"]
    assert record["expected_events"] == old["expected_events"]
    assert record["terminal_postconditions"] == [
        "Exactly two Talrand, Sky Summoner trigger instances are created for the single "
        "instant cast."
    ]
    wizard = [o for o in record["semantic_objects"] if o["semantic_id"] == "obj:card06-wizard"]
    assert [o["card_identity"] for o in wizard] == ["Talrand, Sky Summoner"]
    # Every other object is the predecessor's, byte for byte.
    assert [o for o in record["semantic_objects"] if o["semantic_id"] != "obj:card06-wizard"] == [
        o for o in old["semantic_objects"] if o["semantic_id"] != "obj:card06-wizard"
    ]
    assert record["obligation_digest"] != old["obligation_digest"]
    assert record["obligation_digest"] == resolver.obligation_digest(record)
    assert record["historical_digests"]["obligation_digest"] == old["obligation_digest"]
    assert record["requested_state_digest"] == patch["successor_requested_state_digest"]
    # The script answers only what the engine asks: the cast, the Bolt's target
    # and the order of the simultaneous triggers.
    assert [step["decision_family"] for step in _own_script(record)] == [
        "priority",
        "target",
        "trigger_order",
    ]


def test_card03_script_erratum_answers_the_engine_decisions_and_keeps_the_obligation() -> None:
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    patch = next(p for p in contract["record_successors"] if p["fixture_id"] == "CARD_03")
    old = base["CARD_03"]
    assert patch["correction_class"] == "ACTUAL_CARD_DECISION_SCRIPT_ERRATUM"
    assert patch["append_native_procedure"][0]["details"]["obligation_changed"] is False
    assert patch["predecessor_invalidity"]["predecessor_decision_script"] == old["decision_script"]
    record = next(
        r
        for r in resolver.load_effective_materialization()["records"]
        if r["fixture_id"] == "CARD_03"
    )
    # The obligation keys are untouched, so the obligation digest is the predecessor's.
    assert record["obligation_digest"] == old["obligation_digest"]
    assert record["terminal_postconditions"] == old["terminal_postconditions"]
    assert record["semantic_objects"] == old["semantic_objects"]
    # The predecessor's folded targets become the engine's own decisions, with
    # the same targets: the divided damage and the two tap targets.
    folded = old["decision_script"][0]["selection"]["semantic_value"]
    steps = _own_script(record)
    assert [step["decision_family"] for step in steps] == ["priority", "target_amount", "target"]
    assert steps[0]["selection"]["semantic_value"] == {"action": "cast", "object": folded["object"]}
    assert sorted(steps[1]["selection"]["semantic_value"]) == sorted(folded["damage_targets"])
    assert steps[2]["selection"]["semantic_value"] == folded["tap_targets"]


def test_card10_scenario_erratum_changes_only_the_active_player_and_the_script() -> None:
    """P2's commander creature spell cannot be on the stack during P1's turn
    (CR 302.1, Rograkh has no flash): the erratum makes P2 active and keeps the
    requested stack, the objects and every obligation key."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    patch = next(p for p in contract["record_successors"] if p["fixture_id"] == "CARD_10")
    old = base["CARD_10"]
    assert patch["correction_class"] == "ACTUAL_CARD_SCENARIO_ERRATUM"
    assert sorted(patch["replace"]) == ["decision_script", "temporal_state"]
    details = patch["append_native_procedure"][0]["details"]
    assert details["obligation_changed"] is False
    assert "302.1" in details["rules_basis"]
    record = resolver.effective_record("CARD_10")
    assert record["obligation_digest"] == old["obligation_digest"]
    assert record["stack_state"] == old["stack_state"]
    assert record["semantic_objects"] == old["semantic_objects"]
    assert record["temporal_state"] == {**old["temporal_state"], "active_player": "P2"}
    assert [step["decision_family"] for step in _own_script(record)] == [
        "priority",
        "target",
    ]


def test_card07_scenario_erratum_substitutes_only_the_draw_spell() -> None:
    """Narset forbids a second draw each turn. On P2's own turn in a four-player
    game P2 has already drawn (CR 103.8c), so the frozen draw events are
    unreachable with a sorcery; the erratum substitutes an instant draw-two cast
    during P1's turn and keeps the stack frame and every obligation key."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    patch = next(p for p in contract["record_successors"] if p["fixture_id"] == "CARD_07")
    old = base["CARD_07"]
    assert patch["correction_class"] == "ACTUAL_CARD_SCENARIO_ERRATUM"
    assert sorted(patch["replace"]) == ["deck_state", "semantic_objects", "temporal_state"]
    details = patch["append_native_procedure"][0]["details"]
    assert details["substituted_objects"] == {
        "obj:card07-draw": {"from": "Divination", "to": "Quick Study"}
    }
    assert details["oracle_basis"]["Quick Study"]["type_line"] == "Instant"
    assert details["oracle_basis"]["Divination"]["type_line"] == "Sorcery"
    record = resolver.effective_record("CARD_07")
    assert record["obligation_digest"] == old["obligation_digest"]
    assert record["stack_state"] == old["stack_state"]
    # Exactly one object changes, and only its card identity.
    changed = [
        (new, before)
        for new, before in zip(record["semantic_objects"], old["semantic_objects"], strict=True)
        if new != before
    ]
    assert len(changed) == 1
    new, before = changed[0]
    assert {**new, "card_identity": before["card_identity"]} == before
    assert record["temporal_state"]["active_player"] == "P1"


def test_card16_obligation_erratum_restates_the_hand_size_at_the_natural_hand() -> None:
    """The predecessor measured the Crawler at a five-card hand, which needs P1's
    turn-1 hand to be exactly its three named Mountains: the vehicle plays the
    real start-of-game procedure, so P1 also holds the opening seven and the
    turn-1 draw, which the Crawler sees, and no Lab-side hand mutation is allowed
    (SLOT-04 L7). The erratum declares that natural hand, library and life,
    restates the postconditions at it (13 cards and 17 life after Divination's
    two draws), keeps the Rules content (P/T equal to the hand size, one life
    per draw per opponent, the CR 603.3b order) and preserves the predecessor
    obligation as provenance."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    patch = next(p for p in contract["record_successors"] if p["fixture_id"] == "CARD_16")
    old = base["CARD_16"]
    assert patch["correction_class"] == "ACTUAL_CARD_OBLIGATION_ERRATUM"
    assert patch["digest_migration"]["obligation_digest"] == "CHANGED_OBLIGATION_ERRATUM"
    assert sorted(patch["replace"]) == [
        "decision_script",
        "deck_state",
        "players",
        "scenario_notes",
        "terminal_postconditions",
    ]
    details = patch["append_native_procedure"][0]["details"]
    assert details["obligation_changed"] is True
    assert details["predecessor_obligation_digest"] == old["obligation_digest"]
    assert details["predecessor_terminal_postconditions"] == old["terminal_postconditions"]
    assert "603.3b" in details["rules_basis"] and "103.8c" in details["rules_basis"]
    record = resolver.effective_record("CARD_16")
    assert record["obligation_digest"] != old["obligation_digest"]
    assert record["historical_digests"]["obligation_digest"] == old["obligation_digest"]
    # The obligation is restated at the natural checkpoint: the hand size and the
    # opponents' life after the two draws; each draw still costs each opponent 1.
    assert record["terminal_postconditions"] == [
        "P1 hand size=13 and Crawler is 13/13 absent other modifiers.",
        "P2/P3/P4 are each at 17 life.",
    ]
    # The Crawler saw P1's turn-1 draw: each opponent is at 19 from a starting 20.
    before = {player["player_id"]: player for player in old["players"]}
    for player in record["players"]:
        expected = 19 if player["player_id"] != "P1" else before["P1"]["life"]
        assert player["life"] == expected
        assert player["starting_life"] == before[player["player_id"]]["starting_life"]
    assert all(
        int(after.split()[-2]) == player["life"] - 2
        for player in record["players"]
        if player["player_id"] != "P1"
        for after in record["terminal_postconditions"][1:]
    )
    assert record["expected_events"] == old["expected_events"]
    assert record["stack_state"] == old["stack_state"]
    assert record["semantic_objects"] == old["semantic_objects"]
    assert record["temporal_state"] == old["temporal_state"]
    (p1,) = [deck for deck in record["deck_state"] if deck["player_id"] == "P1"]
    # The natural turn-1 hand: the opening seven plus the turn-1 draw (CR 103.8c),
    # as CARD_07 declares, and the three named Mountains on top of it.
    assert p1["checkpoint_hand"] == {
        "completeness": "COMPLETE",
        "template_card_identity": "Mountain",
        "template_count": 8,
    }
    named_hand = [
        obj for obj in record["semantic_objects"] if obj["owner"] == "P1" and obj["zone"] == "hand"
    ]
    assert len(named_hand) + p1["checkpoint_hand"]["template_count"] + 2 == 13
    assert p1["checkpoint_library"]["runs"] == [
        {"semantic_id": "obj:card16-lib-0"},
        {"semantic_id": "obj:card16-lib-1"},
        {"card_identity": "Mountain", "count": 99 - 8},
    ]
    (order,) = _own_script(record)
    assert order["actor"] == "P1" and order["decision_family"] == "trigger_order"
    assert order["selection"]["semantic_value"] == [
        "trigger:Psychosis_Crawler",
        "trigger:Psychosis_Crawler",
    ]


def test_card25_scenario_erratum_causes_the_attachment_through_the_equip_ability() -> None:
    """The predecessor checkpoint has Basilisk Collar already attached to a 1/1
    Soldier token: a token is created by an effect and an attachment is history
    the Rules Core must cause, so neither can be placed. The erratum puts a
    vanilla 1/1 Human Soldier card in the token's place, starts the Collar
    unattached with two Plains for Equip {2}, moves the checkpoint to P1's
    precombat main of the same turn and scripts the equip activation before
    the unchanged attack and block; every obligation key is untouched."""
    contract = _json(V128_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    patch = next(p for p in contract["record_successors"] if p["fixture_id"] == "CARD_25")
    old = base["CARD_25"]
    assert patch["correction_class"] == "ACTUAL_CARD_SCENARIO_ERRATUM"
    assert patch["digest_migration"]["obligation_digest"] == "UNCHANGED_OBLIGATION_KEYS_UNTOUCHED"
    assert patch["predecessor_requested_state_digest"] == old["requested_state_digest"]
    details = patch["append_native_procedure"][0]["details"]
    assert details["obligation_changed"] is False
    assert "702.6a" in details["rules_basis"] and "111.1" in details["rules_basis"]
    record = resolver.effective_record("CARD_25")
    assert record["obligation_digest"] == old["obligation_digest"]
    assert record["expected_events"] == old["expected_events"]
    assert record["terminal_postconditions"] == old["terminal_postconditions"]
    assert record["players"] == old["players"]
    objects = {obj["semantic_id"]: obj for obj in record["semantic_objects"]}
    before = {obj["semantic_id"]: obj for obj in old["semantic_objects"]}
    # Nothing is attached and nothing is a token in the requested state.
    assert all(not obj.get("attached_to") for obj in record["semantic_objects"])
    assert all("Token" not in obj["card_identity"] for obj in record["semantic_objects"])
    assert objects["obj:card25-attacker"]["card_identity"] == "Eager Cadet"
    assert objects["obj:card25-blocker"] == before["obj:card25-blocker"]
    added = sorted(set(objects) - set(before))
    assert added == ["obj:card25-equip-mana-0", "obj:card25-equip-mana-1"]
    assert {objects[sid]["card_identity"] for sid in added} == {"Plains"}
    assert record["temporal_state"] == {
        **old["temporal_state"],
        "phase": "precombat_main",
        "step": "main",
    }
    families = [step["decision_family"] for step in _own_script(record)]
    assert families == ["priority", "target", "declare_attacker", "declare_blocker"]
    activate, target = _own_script(record)[:2]
    assert activate["selection"]["semantic_value"] == {
        "action": "activate",
        "source": "obj:card_25-subject",
    }
    assert target["selection"]["semantic_value"] == "obj:card25-attacker"
    assert _own_script(record)[2:] == old["decision_script"]
    (cost,) = record["action_cost_state"]
    assert cost["decision_index"] == 0 and cost["minimum_mana_or_equivalent"] == 2
    assert cost["explicit_payment_sources"] == added


def test_replay_library_errata_complete_the_zones_and_keep_the_obligation() -> None:
    """1.0.19: the five replay/RNG rows name seven of P1's library cards but
    declared no complete library, which SLOT-04 L7 refuses on every candidate.
    Each erratum declares complete checkpoint hands and P1's complete library;
    the obligation, the objects and the Rules RNG operation are untouched."""
    contract = _json(V119_CONTRACT_PATH)
    predecessor = _json(V118_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    denominator = set(
        _json(REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json")["fixture_ids"]
    )
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    assert [patch["fixture_id"] for patch in added] == REPLAY_LIBRARY_ERRATA_IDS
    effective = {
        record["fixture_id"]: record
        for record in _resolver().load_effective_materialization()["records"]
    }
    for patch in added:
        fixture_id = patch["fixture_id"]
        old = base[fixture_id]
        assert fixture_id in denominator
        assert old.get("deck_state") is None
        assert patch["correction_class"] == "LOSSLESS_LIBRARY_MATERIALIZATION_ERRATUM_SLOT04"
        assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
        assert patch["predecessor_requested_state_digest"] == old["requested_state_digest"]
        assert set(patch["replace"]) == {"deck_state"}
        details = patch["append_native_procedure"][0]["details"]
        assert details["obligation_changed"] is False
        assert details["provider_semantics_used"] is False
        decks = {deck["player_id"]: deck for deck in patch["replace"]["deck_state"]}
        assert decks["P1"]["checkpoint_hand"]["template_count"] == 8
        library = decks["P1"]["checkpoint_library"]
        assert library["completeness"] == "COMPLETE_TOP_TO_BOTTOM"
        assert library["runs"] == [
            *({"semantic_id": f"obj:replay-lib-{index}"} for index in range(7)),
            {"card_identity": "Mountain", "count": 91},
        ]
        for seat in ("P2", "P3", "P4"):
            assert decks[seat]["checkpoint_hand"]["template_count"] == 7
            assert "checkpoint_library" not in decks[seat]
        record = effective[fixture_id]
        # The obligation keys and every object are untouched (RNG_RULES_TAPE's
        # patch is superseded and extended by 1.0.21, which keeps this deck).
        assert record["obligation_digest"] == old["obligation_digest"]
        if fixture_id == "RNG_RULES_TAPE":
            assert record["deck_state"] == patch["replace"]["deck_state"]
            continue
        assert record["semantic_objects"] == old["semantic_objects"]
        assert record["requested_state_digest"] == patch["successor_requested_state_digest"]
        assert record["requested_state_digest"] == resolver.requested_state_digest(record)
        assert record["requested_state_digest"] != old["requested_state_digest"]


def test_residual_errata_correct_unreachable_requests_and_keep_the_obligation() -> None:
    """1.0.20 (#456): each residual erratum corrects one request no legal game
    reaches, or adds the scripted action the record's own procedure and
    required events name. Only MICRO_CONTINUOUS_EFFECTS changes an obligation
    (its measured value, at the reachable hand), explicitly and versioned."""
    contract = _json(V120_CONTRACT_PATH)
    predecessor = _json(V119_CONTRACT_PATH)
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    denominator = set(
        _json(REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json")["fixture_ids"]
    )
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    assert [patch["fixture_id"] for patch in added] == RESIDUAL_ERRATA_IDS
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V119_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    effective = {
        record["fixture_id"]: record
        for record in resolver.load_effective_materialization()["records"]
    }
    expected_keys = {
        "WS05-MP-TRIG-5": {"decision_script", "action_cost_state"},
        "WS05-MP-PRIO-3": {"decision_script", "action_cost_state"},
        "WS05-MP-PRIO-5": {"decision_script", "action_cost_state"},
        "MICRO_PRIORITY": {"semantic_objects"},
        "MICRO_STACK": {"semantic_objects"},
        "MICRO_PREVENTION": {"semantic_objects"},
        "PILOT_DECLARE_BLOCKER": {"semantic_objects"},
        "WS05-MP-BLOCK-4": {"semantic_objects", "decision_script"},
        "MICRO_REPLACEMENT": {"temporal_state", "semantic_objects"},
        "MICRO_COPY": {"decision_script"},
        "MICRO_RULES_RANDOMNESS": {"decision_script"},
        "MICRO_CONTROL": {"semantic_objects", "decision_script", "action_cost_state"},
        "WS05-CMD-DMG-CONTROL": {
            "semantic_objects",
            "temporal_state",
            "decision_script",
            "action_cost_state",
        },
        "WS05-CMD-PARTNER-TAX": {"semantic_objects", "decision_script", "action_cost_state"},
        "MICRO_CONTINUOUS_EFFECTS": {"players", "expected_events", "terminal_postconditions"},
    }
    for patch in added:
        fixture_id = patch["fixture_id"]
        old = base[fixture_id]
        record = effective[fixture_id]
        assert fixture_id in denominator
        assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
        assert patch["predecessor_requested_state_digest"] == old["requested_state_digest"]
        assert set(patch["replace"]) == expected_keys[fixture_id]
        assert record["requested_state_digest"] == patch["successor_requested_state_digest"]
        assert record["requested_state_digest"] == resolver.requested_state_digest(record)
        assert record["requested_state_digest"] != old["requested_state_digest"]
        for step in patch["append_native_procedure"]:
            assert step["operation"] == "FIXTURE_ERRATUM_RECORDED_BY_SUCCESSOR_CONTRACT"
            assert step["details"]["provider_semantics_used"] is False
        changed = fixture_id == "MICRO_CONTINUOUS_EFFECTS"
        assert (record["obligation_digest"] != old["obligation_digest"]) is changed
        assert all(
            step["details"]["obligation_changed"] is changed
            for step in patch["append_native_procedure"]
        )
    # The corrected values are the only reachable ones.
    for fixture_id, semantic, key, value in (
        ("MICRO_PRIORITY", "obj:micro-forest", "controlled_since_turn_began", False),
        ("MICRO_STACK", "obj:micro-forest", "controlled_since_turn_began", False),
        ("MICRO_PREVENTION", "obj:fog-forest-1", "controlled_since_turn_began", False),
        ("MICRO_PREVENTION", "obj:micro-attacker", "tapped", True),
        ("PILOT_DECLARE_BLOCKER", "obj:p1-bears", "tapped", True),
        ("WS05-MP-BLOCK-4", "obj:mp-a2", "tapped", True),
        ("WS05-MP-BLOCK-4", "obj:mp-a3", "tapped", True),
        ("MICRO_REPLACEMENT", "obj:micro-3power", "tapped", True),
    ):
        (obj,) = [
            o for o in effective[fixture_id]["semantic_objects"] if o["semantic_id"] == semantic
        ]
        assert obj[key] is value, (fixture_id, semantic, key)
    assert effective["MICRO_REPLACEMENT"]["temporal_state"]["step"] == "declare_blockers"
    assert [p["life"] for p in effective["MICRO_CONTINUOUS_EFFECTS"]["players"]] == [40, 39, 39, 39]
    assert effective["MICRO_CONTINUOUS_EFFECTS"]["expected_events"]["required_events"] == [
        "continuous_pt_evaluated:13/13"
    ]
    # Every added script step is an engine-offered selection that fails closed.
    for fixture_id in (
        "WS05-MP-TRIG-5",
        "WS05-MP-PRIO-3",
        "WS05-MP-PRIO-5",
        "WS05-MP-BLOCK-4",
        "MICRO_COPY",
        "MICRO_RULES_RANDOMNESS",
    ):
        for step in effective[fixture_id]["decision_script"]:
            selection = step["selection"]
            assert selection["matches_only_provider_offered_legal_options"] is True
            assert selection["on_multiple_match"] == selection["on_zero_match"] == "FAIL_CLOSED"
    assert [s["actor"] for s in effective["WS05-MP-BLOCK-4"]["decision_script"]] == [
        "P1",
        "P2",
        "P3",
        "P4",
        "ALL",
        "P2",
        "P3",
        # 1.0.30 appends the declared obligation pass-through (actor ALL).
        "ALL",
    ]


def test_the_coin_call_is_scripted_and_the_flip_stays_the_rules_rng() -> None:
    """MICRO_RULES_RANDOMNESS: the erratum scripts only P1's call of the flip;
    the predetermined result and the record's own seed are untouched, so the
    flip itself remains the Rules RNG's under that seed."""
    record = _resolver().effective_record("MICRO_RULES_RANDOMNESS")
    base = {
        r["fixture_id"]: r
        for r in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }["MICRO_RULES_RANDOMNESS"]
    assert record["rules_randomness"] == base["rules_randomness"]
    (step,) = _own_script(record)
    assert step["actor"] == "P1"
    assert step["selection"]["selector_kind"] == "boolean"
    assert step["selection"]["semantic_value"] is True


def test_claude_lane_errata_are_versioned_and_keep_every_obligation() -> None:
    """1.0.21 (#441, Owner-delegated contract authority, decided by CR text on
    #441 comment 5984201192): eight records get one erratum each and
    RNG_RULES_TAPE's 1.0.19 overlay is superseded in place and extended. No
    obligation key changes; every changed row requalifies. (1.0.22 supersedes
    the MULL-2/4 overlays again, adding only their Rules seed and channels, so
    their current digest is the 1.0.22 one.)"""
    contract = _json(V121_CONTRACT_PATH)
    predecessor = _json(V120_CONTRACT_PATH)
    current = {p["fixture_id"]: p for p in _json(SUCCESSOR_PATH)["record_successors"]}
    resolver = _resolver()
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    added = contract["record_successors"][len(predecessor["record_successors"]) :]
    assert [patch["fixture_id"] for patch in added] == CLAUDE_LANE_ERRATA_IDS
    (rng,) = [p for p in contract["record_successors"] if p["fixture_id"] == "RNG_RULES_TAPE"]
    effective = {
        record["fixture_id"]: record
        for record in resolver.load_effective_materialization()["records"]
    }
    for patch in [*added, rng]:
        fixture_id = patch["fixture_id"]
        old = base[fixture_id]
        record = effective[fixture_id]
        assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
        assert record["obligation_digest"] == old["obligation_digest"], fixture_id
        assert (
            record["requested_state_digest"]
            == current[fixture_id]["successor_requested_state_digest"]
        )
        assert record["requested_state_digest"] != old["requested_state_digest"]
        for step in patch["append_native_procedure"]:
            assert step["operation"] == "FIXTURE_ERRATUM_RECORDED_BY_SUCCESSOR_CONTRACT"
            assert step["details"]["provider_semantics_used"] is False
            assert step["details"]["obligation_changed"] is False
        for step in record["decision_script"]:
            selection = step["selection"]
            assert selection["matches_only_provider_offered_legal_options"] is True
            assert selection["on_multiple_match"] == selection["on_zero_match"] == "FAIL_CLOSED"

    def objects(fixture_id: str) -> dict[str, dict]:
        return {o["semantic_id"]: o for o in effective[fixture_id]["semantic_objects"]}

    # No requested state holds an unreachable zone any more.
    assert all(o["zone"] != "revealed" for o in objects("PILOT_PILE").values())
    assert objects("PILOT_PILE")["obj:fof"]["zone"] == "hand"
    assert effective["PILOT_PILE"]["stack_state"] == []
    for fixture_id in ("WS05-MP-TURN-3", "WS05-MP-TURN-5"):
        assert objects(fixture_id)["obj:mp-nexus"]["zone"] == "hand"
        assert effective[fixture_id]["extra_turn_creation"] == []
        combat = [
            s
            for s in effective[fixture_id]["decision_script"]
            if s["decision_family"] == "declare_attacker"
        ]
        assert [(s["actor"], s["selection"]["semantic_value"]) for s in combat] == [
            ("P1", {}),
            ("P3", {}),
        ]
        assert effective[fixture_id]["temporal_state"]["phase"] == "precombat_main"
        # The dealt hands (CR 103.8c) and the cleanup discards they cause (CR 514.1).
        hands = {
            d["player_id"]: d["checkpoint_hand"]["template_count"]
            for d in effective[fixture_id]["deck_state"]
        }
        assert hands.pop("P1") == 8 and set(hands.values()) == {7}
        assert [
            (s["actor"], s["decision_family"], s["selection"]["semantic_value"])
            for s in effective[fixture_id]["decision_script"]
            if s["selection"]["selector_kind"] == "card_identity_multiset"
        ] == [("P1", "choose_object", {"Mountain": 1}), ("P3", "choose_object", {"Mountain": 1})]
        # Nexus of Fate's shuffle is a declared Rules-RNG channel bound to the seed.
        randomness = effective[fixture_id]["rules_randomness"]
        assert randomness["channels"] == ["library_shuffle:P3"]
        assert randomness["rules_seed"] == base[fixture_id]["rules_randomness"]["rules_seed"]
        # The passes are declared by the erratum's native procedure, never left implicit.
        # (Later errata append their own steps after it, so find it by shape.)
        erratum = next(
            step["details"]
            for step in effective[fixture_id]["native_procedure"]
            if "priority_passes" in (step.get("details") or {})
        )
        assert "nexus_shuffle" in erratum
    # Every SLOT-04 library is complete: named objects on top, then 99 - hand templates.
    for fixture_id in ("PILOT_CHOOSE_USE", "NEGATIVE_DEFAULT_YES_NO", "PILOT_PILE"):
        decks = {d["player_id"]: d for d in effective[fixture_id]["deck_state"]}
        runs = decks["P1"]["checkpoint_library"]["runs"]
        assert runs[-1] == {
            "card_identity": "Mountain",
            "count": 99 - decks["P1"]["checkpoint_hand"]["template_count"],
        }
        assert all("semantic_id" in run for run in runs[:-1])
    # E2(b): a genuine optional trigger replaces Opt; the probe is unchanged.
    assert "obj:neg-opt" not in objects("NEGATIVE_DEFAULT_YES_NO")
    assert objects("NEGATIVE_DEFAULT_YES_NO")["obj:neg-packleader"]["card_identity"] == (
        "Garruk's Packleader"
    )
    assert (
        _own_script(effective["NEGATIVE_DEFAULT_YES_NO"])[-1]
        == (base["NEGATIVE_DEFAULT_YES_NO"]["decision_script"][0])
    )
    # MULL-2 owes one London bottom card; MULL-4's first mulligan is free.
    families = {
        fixture_id: [s["decision_family"] for s in effective[fixture_id]["decision_script"]]
        for fixture_id in ("WS05-CMD-MULL-2", "WS05-CMD-MULL-4")
    }
    # (1.0.22 scripts the starter ahead of the 1.0.21 pregame script.)
    assert families["WS05-CMD-MULL-2"] == ["starting_player"] + ["mulligan"] * 3 + ["london_bottom"]
    assert families["WS05-CMD-MULL-4"] == ["starting_player"] + ["mulligan"] * 5
    # RNG_RULES_TAPE: a card-caused shuffle, and the 1.0.19 deck is kept; the
    # superseded "no Rules cause" instruction is no longer active procedure.
    assert objects("RNG_RULES_TAPE")["obj:replay-warp"]["card_identity"] == "Chaos Warp"
    active = effective["RNG_RULES_TAPE"]["native_procedure"]
    assert not any(
        (step.get("details") or {}).get("native_procedure_step_not_executed") for step in active
    )
    # Every active complete-hand description names exactly the record's hand
    # objects and the deck's template count (RNG_RULES_TAPE now holds Chaos Warp).
    described = 0
    for fixture_id, record in effective.items():
        decks = {d["player_id"]: d for d in record.get("deck_state") or ()}
        for step in record.get("native_procedure") or ():
            details = step.get("details") or {}
            hands = details.get("complete_checkpoint_hands") or (
                details.get("lossless_construction") or {}
            ).get("complete_checkpoint_hands")
            for player, text in (hands or {}).items():
                named = sorted(re.findall(r"obj:[\w-]+", text))
                expected = sorted(
                    o["semantic_id"]
                    for o in record["semantic_objects"]
                    if o["owner"] == player and o["zone"] == "hand"
                )
                assert named == expected, (fixture_id, player, text)
                count = int(re.search(r"(\d+) template cards", text).group(1))
                assert count == decks[player]["checkpoint_hand"]["template_count"], (
                    fixture_id,
                    player,
                    text,
                )
                described += 1
    assert described >= 4
    hands = next(
        step["details"]["lossless_construction"]["complete_checkpoint_hands"]
        for step in active
        if "lossless_construction" in (step.get("details") or {})
    )
    assert "obj:replay-warp" in hands["P1"]
    # PILOT_PILE: P1 chooses the opponent who separates while Fact or Fiction
    # resolves (CR 608.2d), after the cast and the payment.
    pile = _own_script(effective["PILOT_PILE"])
    assert [(s["actor"], s["decision_family"]) for s in pile] == [
        ("P1", "priority"),
        ("P1", "mana_payment"),
        ("P1", "target"),
        ("P2", "pile"),
        ("P1", "pile"),
    ]
    assert pile[2]["selection"]["semantic_value"] == "P2"
    # NEGATIVE_DEFAULT_YES_NO: the probe metadata names the Packleader trigger.
    probe = effective["NEGATIVE_DEFAULT_YES_NO"]["negative_fallback_probe"]
    assert "Packleader" in probe["production_reachable_trigger"]
    assert "scry" not in probe["production_reachable_trigger"]
    assert rng["superseded_successor_patch"]["correction_class"] == (
        "LOSSLESS_LIBRARY_MATERIALIZATION_ERRATUM_SLOT04"
    )
    # MICRO_LAYERS: a creature with printed abilities and P/T discriminates the layers.
    assert objects("MICRO_LAYERS")["obj:p2-angel"]["card_identity"] == "Serra Angel"
    assert "obj:p2-bears" not in objects("MICRO_LAYERS")


START2_MULL_ERRATA_DIGESTS = {
    "WS05-CMD-START-2": "32ea4e9c6b8e9fa07561d076585dffdf3b92daf0f08f6fb85f87ab5709f36eac",
    "WS05-CMD-MULL-2": "87b61e4f3e8f2997fda292ed778eea1b6a23372653ea03cb42fdba7f2b4f2c0e",
    "WS05-CMD-MULL-4": "89d20bb6dbc4464fcc767752a681213db594cb8189f6ba09bbfd6883ffc784e3",
}


def _overlay(old: dict, patch: dict) -> dict:
    """The record a successor patch yields on its historical base record."""
    record = json.loads(json.dumps(old))
    for key, value in patch["replace"].items():
        record[key] = json.loads(json.dumps(value))
    record["knowledge_state"]["channel_policy"] = patch["knowledge_state_channel_policy"]
    record.setdefault("native_procedure", []).extend(patch["append_native_procedure"])
    return record


def test_start2_mull_errata_supersede_their_overlays_in_place() -> None:
    """1.0.22 (#441 comment 6007651998): START-2 becomes a natural-start record and
    MULL-2/4 state their Rules seed and per-seat shuffle channels. Each supersedes
    its 1.0.21 overlay in place and keeps it as lineage; every other overlay is
    carried byte for byte, no obligation key changes and every row requalifies."""
    contract = _json(V122_CONTRACT_PATH)
    predecessor = _json(V121_CONTRACT_PATH)
    resolver = _resolver()
    assert contract["contract_id"] == "commander-lab.full107/1.0.22-successor"
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_21.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V121_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    assert [p["fixture_id"] for p in contract["record_successors"]] == [
        p["fixture_id"] for p in predecessor["record_successors"]
    ]
    changed = set(START2_MULL_ERRATA_DIGESTS)
    for new, old in zip(
        contract["record_successors"], predecessor["record_successors"], strict=True
    ):
        if new["fixture_id"] not in changed:
            assert new == old, new["fixture_id"]
    base = {
        record["fixture_id"]: record
        for record in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }
    prior = {p["fixture_id"]: p for p in predecessor["record_successors"]}
    patches = {p["fixture_id"]: p for p in contract["record_successors"]}
    authority = _json(AUTHORITY_PATH)["full107"]
    effective = {
        record["fixture_id"]: record
        for record in resolver.load_effective_materialization()["records"]
    }
    for fixture_id, digest in START2_MULL_ERRATA_DIGESTS.items():
        patch, before = patches[fixture_id], prior[fixture_id]
        record = effective[fixture_id]
        previous = _overlay(base[fixture_id], before)
        assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
        assert authority["evidence_survival"][fixture_id] == (
            "REQUALIFICATION_REQUIRED_" + patch["correction_class"]
        )
        assert patch["successor_requested_state_digest"] == digest
        assert record["requested_state_digest"] == digest == resolver.requested_state_digest(record)
        assert digest != before["successor_requested_state_digest"]
        # The predecessor lineage is the historical base record, as for every overlay.
        assert (
            patch["predecessor_requested_state_digest"]
            == base[fixture_id]["requested_state_digest"]
        )
        # The superseded 1.0.21 overlay is kept as lineage, digest-bound.
        lineage = patch["superseded_successor_patch"]
        assert lineage["contract"] == "commander-lab.full107/1.0.21-successor"
        assert lineage["correction_class"] == before["correction_class"]
        assert lineage["append_native_procedure"] == before["append_native_procedure"]
        assert (
            lineage["successor_requested_state_digest"]
            == before["successor_requested_state_digest"]
        )
        assert (
            lineage["patch_sha256"]
            == hashlib.sha256(resolver.canonical_json(before).encode("utf-8")).hexdigest()
        )
        # Its replace is kept and extended; the obligation is the 1.0.21 one.
        assert set(before["replace"]) <= set(patch["replace"]), fixture_id
        assert record["obligation_digest"] == resolver.obligation_digest(previous)
        assert record["expected_events"] == previous["expected_events"]
        assert record["terminal_postconditions"] == previous["terminal_postconditions"]
        erratum = patch["append_native_procedure"][-1]
        assert erratum["operation"] == "FIXTURE_ERRATUM_RECORDED_BY_SUCCESSOR_CONTRACT"
        assert erratum["details"]["authority"].startswith("#441 comment 6007651998")
        assert erratum["details"]["obligation_changed"] is False
        assert erratum["details"]["provider_semantics_used"] is False

    # START-2: the natural-start record of the ruling.
    start2 = effective["WS05-CMD-START-2"]
    assert start2["execution_entry_mode"] == "NATURAL_GAME_START"
    assert start2["deck_state"] == [
        {
            "commander_ids": [f"cmd:{seat}-A"],
            "library_template": {"card_identity": "Mountain", "count": 99},
            "opening_hand_size": 7,
            "player_id": seat,
            "shuffle_channel": f"library_shuffle:{seat}",
        }
        for seat in ("P1", "P2")
    ]
    assert [(o["semantic_id"], o["zone"]) for o in start2["semantic_objects"]] == [
        ("obj:P1-commander", "command"),
        ("obj:P2-commander", "command"),
    ]
    assert all(o["card_identity"] != "Grizzly Bears" for o in start2["semantic_objects"])
    assert start2["rules_randomness"] == {
        "channels": ["library_shuffle:P1", "library_shuffle:P2"],
        "pilot_randomness_prohibited": True,
        "predetermined_semantic_draws": [],
        "rules_seed": 424242,
    }
    assert [step["operation"] for step in start2["native_procedure"]] == [
        "CREATE_COMMANDER_GAME",
        "NATIVE_SEEDED_INITIAL_SHUFFLE",
        "NATIVE_OPENING_HAND_DRAW",
        "NATIVE_MULLIGAN_PROMPT",
        "NATIVE_MULLIGAN_PROMPT",
        "NATIVE_ADVANCE_THROUGH_FIRST_BEGINNING_AND_VERIFY_DRAW_STEP_SKIPPED",
        "FIXTURE_ERRATUM_RECORDED_BY_SUCCESSOR_CONTRACT",
    ]
    # The Lab never chooses for a player: the starter and both keeps are scripted.
    assert [
        (step["actor"], step["decision_family"], step["selection"]["semantic_value"])
        for step in start2["decision_script"]
    ] == [
        ("P1", "starting_player", "P1"),
        ("P1", "mulligan", "keep_opening_hand"),
        ("P2", "mulligan", "keep_opening_hand"),
    ]
    # The shared declaration contract (#574, starting_player.py): a scripted
    # starting_player step declares its seat with selector_kind "seat"; a
    # "semantic_player" selector is no declaration and would leave the record
    # unstartable. The obligation keys and requested-state digest do not read
    # the decision script, so they are unchanged (#441 comment 6007651998).
    assert start2["decision_script"][0]["selection"]["selector_kind"] == "seat"
    assert start2["pregame_decision_plan"] == [
        {"decision": "KEEP", "player_id": seat, "round": 1} for seat in ("P1", "P2")
    ]
    # The 1.0.6 skip-proof step stays active, byte for byte.
    skip_proof = _json(V106_CONTRACT_PATH)["record_successors"][0]["append_native_procedure"][0]
    assert start2["native_procedure"][5] == skip_proof
    invalidity = patches["WS05-CMD-START-2"]["predecessor_invalidity"]
    assert "construct-then-advance" in invalidity["reason"]
    assert invalidity["predecessor_values"]["execution_entry_mode"] == "NATIVE_STATE_LOAD"

    # MULL-2/4: the PILOT_MULLIGAN rules-randomness shape, one channel per seat.
    mulligan = effective["PILOT_MULLIGAN"]["rules_randomness"]
    for fixture_id, seats in (("WS05-CMD-MULL-2", 2), ("WS05-CMD-MULL-4", 4)):
        record = effective[fixture_id]
        assert len(record["players"]) == seats
        assert record["rules_randomness"] == {
            **mulligan,
            "channels": [f"library_shuffle:P{i}" for i in range(1, seats + 1)],
        }
        assert "seed_binding" not in record["rules_randomness"]
        # The Rules randomness changed and the starter is scripted ahead of the
        # 1.0.21 script, which is kept entry for entry with the decks.
        before = prior[fixture_id]
        starter, *script = record["decision_script"]
        assert (starter["actor"], starter["decision_family"]) == ("P1", "starting_player")
        assert starter["selection"]["semantic_value"] == "P1"
        assert patches[fixture_id]["replace"] == {
            **before["replace"],
            "rules_randomness": record["rules_randomness"],
            "decision_script": [starter, *before["replace"]["decision_script"]],
        }
        assert script == before["replace"]["decision_script"]
        active = patches[fixture_id]["append_native_procedure"]
        assert active[: len(before["append_native_procedure"])] == before["append_native_procedure"]


# --------------------------------------------------------------------------- #
# Contract 1.0.23: the bounded-secondary PLAYER_COUNT_6P record (#441 erratum)
# --------------------------------------------------------------------------- #

GENERATOR_1_0_23 = (
    REPO_ROOT / "docs/sixp_starting_seat_erratum_1_0_23_20261007/generate_contract_1_0_23.py"
)
RUNNER_PATH = REPO_ROOT / "scripts/run_current_boundary_qualification.py"
LEDGER_PATH = (
    REPO_ROOT / "docs/final_prefreeze_evidence_closure_20261001/FIXTURE_ERRATA_LEDGER.json"
)


def test_contract_1_0_23_adds_only_the_bounded_secondary_6p_record() -> None:
    """1.0.23 (#441 Coordinator erratum, 2026-10-07): everything in 1.0.22 is
    carried byte for byte and the only additions are the bounded-secondary 6P
    record, the version fields, the predecessor binding and the schema note."""
    contract = _json(V123_CONTRACT_PATH)
    predecessor = _json(V122_CONTRACT_PATH)
    resolver = _resolver()

    assert contract["contract_id"] == "commander-lab.full107/1.0.23-successor"
    assert (
        contract["effective_materialization_version"]
        == "commander-lab.semantic-fixture-materialization/1.0.23-successor"
    )
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_22.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V122_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    assert contract["predecessor"]["record_count"] == len(predecessor["record_successors"])

    # Every record successor, the change accounting, the evidence policy and the
    # rules authority are carried byte for byte.
    assert contract["record_successors"] == predecessor["record_successors"]
    changed = {
        "contract_id",
        "effective_materialization_version",
        "materialization_schema_version_note",
        "predecessor",
    }
    assert set(contract) == set(predecessor) | {"bounded_secondary_records"}
    for key, value in predecessor.items():
        if key not in changed:
            assert contract[key] == value, key

    # Exactly one bounded-secondary record, non-denominator by declaration.
    section = contract["bounded_secondary_records"]
    assert section["denominator_effect"] == "NONE"
    assert section["af06_effect"] == "NONE"
    (record,) = section["records"]
    assert record["fixture_id"] == "PLAYER_COUNT_6P"

    # Modelled on PLAYER_COUNT_5P: the same deck shape per seat, one more seat.
    model = {
        item["fixture_id"]: item
        for item in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }["PLAYER_COUNT_5P"]
    assert record["rules_randomness"]["rules_seed"] == model["rules_randomness"]["rules_seed"]
    assert isinstance(record["rules_randomness"]["rules_seed"], int)
    assert record["rules_randomness"]["pilot_randomness_prohibited"] is True
    assert record["rules_randomness"]["channels"] == [f"library_shuffle:P{i}" for i in range(1, 7)]
    assert record["deck_state"] == [
        {
            "commander_ids": [f"cmd:P{seat}-A"],
            "library_template": {"card_identity": "Mountain", "count": 99},
            "opening_hand_size": 7,
            "player_id": f"P{seat}",
            "shuffle_channel": f"library_shuffle:P{seat}",
        }
        for seat in range(1, 7)
    ]
    assert [p["player_id"] for p in record["players"]] == [f"P{i}" for i in range(1, 7)]
    assert [p["seat"] for p in record["players"]] == list(range(1, 7))
    assert record["pregame_decision_plan"] == [
        {"decision": "KEEP", "player_id": f"P{i}", "round": 1} for i in range(1, 7)
    ]

    # The starting-seat declaration uses the 5P model's channel: the
    # pre-first-turn temporal_state.active_player (P1, turn 0), consumed by
    # starting_player.record_starting_seat. The 6P record adds no separate
    # scripted starting_player step, so its declaration source is exactly the
    # PLAYER_COUNT_5P record's source.
    from commander_lab.qualification.current_boundary import starting_player

    assert record["temporal_state"]["turn_number"] == 0
    assert record["temporal_state"]["active_player"] == "P1"
    assert [(step["actor"], step["decision_family"]) for step in record["decision_script"]] == [
        (f"P{i}", "mulligan") for i in range(1, 7)
    ]
    assert starting_player.record_starting_seat(model) == (
        "p1",
        starting_player.STARTER_DECLARATION_PRE_FIRST_TURN,
    )
    assert starting_player.record_starting_seat(record) == starting_player.record_starting_seat(
        model
    )

    # The record is digest-bound, and its digests are computed from its bytes.
    assert record["requested_state_digest"] == resolver.requested_state_digest(record)
    assert record["obligation_digest"] == resolver.obligation_digest(record)
    assert record["materialization_digest"] == resolver.materialization_digest(record)
    assert record["materialization_version"] == (
        "commander-lab.semantic-fixture-materialization/1.0.23-successor"
    )
    assert record["materialization_status"] == "BOUNDED_SECONDARY_NON_DENOMINATOR"
    assert record["frozen_contract_binding"]["manifest_fixture_id"] == "PLAYER_COUNT_6P"
    assert "supersedes_record_digest" not in record
    assert record["construction_validation"]["required"] is True


# The resolver/generator tests below read and write a disposable copy of the
# repository inputs. They must never mutate REPO_ROOT, and the generator must be
# proven byte-deterministic without writing into the checkout.
_TEMP_REPO_FILES: dict[str, Path] = {
    "scripts/resolve_pre_freeze_contract.py": REPO_ROOT / "scripts/resolve_pre_freeze_contract.py",
    "qualification/CURRENT_PRE_FREEZE_CONTRACT.json": AUTHORITY_PATH,
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_22.json": (
        V122_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_22_SUCCESSOR.json": (
        REPO_ROOT
        / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_22_SUCCESSOR.json"
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_23.json": (
        V123_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_23_SUCCESSOR.json": (
        REPO_ROOT
        / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_23_SUCCESSOR.json"
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_24.json": (
        V124_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_24_SUCCESSOR.json": (
        V124_MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_25.json": (
        V125_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_25_SUCCESSOR.json": (
        V125_MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_26.json": (
        V126_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_26_SUCCESSOR.json": (
        V126_MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_27.json": (
        V127_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_27_SUCCESSOR.json": (
        V127_MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_28.json": (
        V128_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_28_SUCCESSOR.json": (
        V128_MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_29.json": (
        V129_CONTRACT_PATH
    ),
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_29_SUCCESSOR.json": (
        V129_MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_31.json": SUCCESSOR_PATH,
    "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_31_SUCCESSOR.json": (
        MATERIALIZATION_SCHEMA_PATH
    ),
    "qualification/ws47/SEMANTIC_FIXTURE_MATERIALIZATION_v1_0_5.json": (
        REPO_ROOT / "qualification/ws47/SEMANTIC_FIXTURE_MATERIALIZATION_v1_0_5.json"
    ),
    "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json": (
        REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json"
    ),
    "docs/final_prefreeze_evidence_closure_20261001/FIXTURE_ERRATA_LEDGER.json": LEDGER_PATH,
}


def _temp_repo(tmp_path: Path) -> Path:
    """A disposable repo root holding copies of exactly the files the resolver
    and the 1.0.23 generator read or write, so tests can mutate contract bytes
    without touching REPO_ROOT."""
    root = tmp_path / "repo"
    for relative, source in _TEMP_REPO_FILES.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return root


def _resolver_at(root: Path):
    """Load the resolver copy at ``root`` (its REPO_ROOT is ``root``)."""
    path = root / "scripts/resolve_pre_freeze_contract.py"
    spec = importlib.util.spec_from_file_location(f"pre_freeze_resolver_{abs(hash(root))}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _successor_contract_path(root: Path) -> Path:
    return root / "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_31.json"


def test_contract_1_0_23_generator_regenerates_byte_identically(tmp_path: Path) -> None:
    """The 1.0.22 precedent: the contract, schema, pointer and ledger are always
    regenerated from the 1.0.22 bytes, so a second run is byte-identical. The
    regeneration runs against a disposable copy of the inputs (#602 review P3):
    it writes into the temp root and REPO_ROOT stays byte-identical. After 1.0.24
    the historical generator no longer reproduces the current pointer/ledger
    (they name 1.0.24), so run-to-run identity is asserted here; the committed
    contract and schema bytes are checked by the next test."""
    root = _temp_repo(tmp_path)
    targets = {
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_23.json": V123_CONTRACT_PATH,
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_23_SUCCESSOR.json": (
            REPO_ROOT
            / "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_23_SUCCESSOR.json"
        ),
        "qualification/CURRENT_PRE_FREEZE_CONTRACT.json": AUTHORITY_PATH,
        "docs/final_prefreeze_evidence_closure_20261001/FIXTURE_ERRATA_LEDGER.json": LEDGER_PATH,
    }
    committed_before = {relative: target.read_bytes() for relative, target in targets.items()}
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_23), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    first = {relative: (root / relative).read_bytes() for relative in targets}
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_23), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    checked = list(targets.items())
    assert checked, "nothing was checked: targets.items() is empty"
    for relative, target in checked:
        assert (root / relative).read_bytes() == first[relative]
        assert target.read_bytes() == committed_before[relative], (
            f"REPO_ROOT was mutated: {relative}"
        )


def test_contract_1_0_23_generator_reproduces_the_committed_bytes(tmp_path: Path) -> None:
    """The committed 1.0.23 bytes are exactly the generator's output: a fresh run
    against the 1.0.22 inputs reproduces them, so no manual edit can hide."""
    root = _temp_repo(tmp_path)
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_23), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    checked = list(_TEMP_REPO_FILES)
    assert checked, "nothing was checked: _TEMP_REPO_FILES is empty"
    for relative in checked:
        if "pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_23" in relative or (
            "SEMANTIC_FIXTURE_SCHEMA_v1_0_23" in relative
        ):
            assert (root / relative).read_bytes() == (REPO_ROOT / relative).read_bytes()


@pytest.mark.parametrize(
    "case",
    [
        "denominator_effect_not_none",
        "duplicate_fixture_id",
        "empty_fixture_id",
        "requested_state_digest_mismatch",
        "materialization_digest_mismatch",
    ],
)
def test_bounded_secondary_records_reject_malformed_sections(tmp_path: Path, case: str) -> None:
    """The resolver's bounded-secondary contract paths fail closed (#602 review
    P2): a section that is not denominator-neutral, a duplicate or empty
    fixture_id, or a bounded record whose own digest does not match its bytes
    is a ContractError, never a silent acceptance."""
    root = _temp_repo(tmp_path)
    path = _successor_contract_path(root)
    contract = _json(path)
    section = contract["bounded_secondary_records"]
    record = section["records"][0]
    resolver = _resolver_at(root)
    if case == "denominator_effect_not_none":
        section["denominator_effect"] = "NONZERO_BY_MUTATION"
    elif case == "duplicate_fixture_id":
        section["records"] = [record, copy.deepcopy(record)]
    elif case == "empty_fixture_id":
        # Keep the record otherwise digest-consistent, so only the malformed-id
        # check can reject it (a stale digest would fail for the wrong reason).
        record["fixture_id"] = ""
        record["requested_state_digest"] = resolver.requested_state_digest(record)
        record["obligation_digest"] = resolver.obligation_digest(record)
        record["materialization_digest"] = resolver.materialization_digest(record)
    elif case == "requested_state_digest_mismatch":
        # Corrupt only the requested-state projection and keep the whole-record
        # materialization digest consistent, so only this check can reject it.
        record["requested_state_digest"] = "0" * 64
        record["materialization_digest"] = resolver.materialization_digest(record)
    else:
        assert case == "materialization_digest_mismatch"
        record["materialization_digest"] = "0" * 64
    path.write_text(json.dumps(contract, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    with pytest.raises(resolver.ContractError):
        resolver.bounded_secondary_records()


def test_a_bounded_secondary_record_that_is_a_denominator_row_is_refused(tmp_path: Path) -> None:
    """The overlap guard in ``load_effective_materialization`` (#602 review P2):
    a bounded-secondary record named for a FULL107 denominator row is a
    fail-closed RuntimeError, never a silent denominator move. The injected
    record is fully digest-consistent, so only the overlap can reject it, and
    the pristine copy still loads."""
    from commander_lab.qualification.current_boundary.materialization import (
        load_effective_materialization,
    )

    root = _temp_repo(tmp_path)
    pristine = load_effective_materialization(root)
    assert [item["fixture_id"] for item in pristine.bounded_secondary_records()] == [
        "PLAYER_COUNT_6P"
    ]

    resolver = _resolver_at(root)
    path = _successor_contract_path(root)
    contract = _json(path)
    record = contract["bounded_secondary_records"]["records"][0]
    record["fixture_id"] = "PLAYER_COUNT_5P"
    record["requested_state_digest"] = resolver.requested_state_digest(record)
    record["obligation_digest"] = resolver.obligation_digest(record)
    record["materialization_digest"] = resolver.materialization_digest(record)
    path.write_text(json.dumps(contract, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="bounded-secondary record"):
        load_effective_materialization(root)


def test_the_bounded_secondary_6p_record_is_never_a_denominator_row() -> None:
    """The 107-row denominator is untouched and the bounded record produces no
    row. Red control: a wiring that appends a 6P row violates the eligibility
    guard the runner uses for every cardinality row."""
    from commander_lab.qualification.current_boundary import full107 as full107_mod
    from commander_lab.qualification.current_boundary.materialization import (
        load_effective_materialization,
    )

    materialization = load_effective_materialization(REPO_ROOT)
    denominator_ids = [record["fixture_id"] for record in materialization.denominator_records()]
    assert len(denominator_ids) == 107
    assert "PLAYER_COUNT_6P" not in denominator_ids
    record = materialization.bounded_secondary_record("PLAYER_COUNT_6P")
    assert record is not None and record["fixture_id"] == "PLAYER_COUNT_6P"
    assert materialization.bounded_secondary_records() == [record]
    assert materialization.receipt()["provider_denominator_count"] == 107
    assert materialization.bundle["record_count"] == 135

    # The runner's single row-eligibility guard.
    assert full107_mod.cardinality_row_eligible("PLAYER_COUNT_5P", denominator_ids)
    assert not full107_mod.cardinality_row_eligible("PLAYER_COUNT_6P", denominator_ids)
    wired = [
        fixture
        for fixture in ("PLAYER_COUNT_2P", "PLAYER_COUNT_6P")
        if full107_mod.cardinality_row_eligible(fixture, denominator_ids)
    ]
    assert wired == ["PLAYER_COUNT_2P"]
    wrong_wiring = [*wired, "PLAYER_COUNT_6P"]
    with pytest.raises(AssertionError):
        assert all(
            full107_mod.cardinality_row_eligible(fixture, denominator_ids)
            for fixture in wrong_wiring
        )

    # The authority pointer names the current contract; the bounded record's own
    # ledger entry keeps its 1.0.23 provenance.
    assert _json(AUTHORITY_PATH)["full107"]["successor_contract"].endswith(
        "FULL107_SUCCESSOR_CONTRACT_v1_0_31.json"
    )
    entry = next(
        item for item in _json(LEDGER_PATH)["records"] if item["fixture_id"] == "PLAYER_COUNT_6P"
    )
    assert entry["denominator_effect"] == "NONE"
    assert entry["successor_contract"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_23.json")
    assert entry["effective_requested_state_digest"] == record["requested_state_digest"]

    # The schema of the 1.0.23 materialization still accepts the effective
    # bundle (the bounded record is not part of it) and enumerates 1.0.23.
    effective = _resolver().load_effective_materialization()
    Draft202012Validator(_json(MATERIALIZATION_SCHEMA_PATH)).validate(effective)
    assert effective["contract_id"] == "commander-lab.full107/1.0.31-successor"


def test_the_runner_uses_the_bounded_record_only_as_the_6p_record_argument() -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    assert "record = materialization.bounded_secondary_record(fixture)" in source
    assert "record=by_id.get(fixture)," not in source
    assert "if cardinality_row_eligible(fixture, by_id):" in source


def test_run_cardinality_uses_the_6p_records_starting_seat_or_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#441: the 6P lifecycle receives the record's own seed, decks and starting
    seat through record_starting_seat; without the record it stays record-less
    and fails closed (no Lab default)."""
    from commander_lab.qualification.current_boundary import full107 as full107_mod
    from commander_lab.qualification.current_boundary import starting_player
    from commander_lab.qualification.current_boundary.materialization import (
        load_effective_materialization,
    )

    record = load_effective_materialization(REPO_ROOT).bounded_secondary_record("PLAYER_COUNT_6P")
    assert record is not None
    assert starting_player.record_starting_seat(record) == (
        "p1",
        starting_player.STARTER_DECLARATION_PRE_FIRST_TURN,
    )

    seen: dict = {}

    def fake_drive(proc, **kwargs):
        seen.clear()
        seen.update(kwargs)
        return object()

    monkeypatch.setattr(full107_mod, "drive_commander_game", fake_drive)
    full107_mod.run_cardinality(
        object(), candidate="xmage", player_count=6, runtime_identity={}, record=record
    )
    assert seen["scripted_starting_seat"] == "p1"
    assert seen["starting_seat_source"] == starting_player.STARTER_DECLARATION_PRE_FIRST_TURN
    assert seen["seed"] == record["rules_randomness"]["rules_seed"] == 424242
    assert seen["mulligan_plan"] == tuple((f"p{i}", True) for i in range(1, 7))
    assert seen["decks"] is not None and len(seen["decks"]) == 6

    # Red control: with the bounded record removed (its predecessor behaviour)
    # the lifecycle passes no seat, no plan and no record seed; the provider's
    # starting-player frame then fails closed with no Lab default (#572).
    full107_mod.run_cardinality(object(), candidate="xmage", player_count=6, runtime_identity={})
    assert seen["scripted_starting_seat"] is None
    assert seen["starting_seat_source"] is None
    assert seen["mulligan_plan"] is None
    assert seen["decks"] is None


# --------------------------------------------------------------------------- #
# Contract 1.0.24: the NEGATIVE_PARENT_CLASS_FALLBACK cast timing and cost
# consistency erratum (#441 Coordinator erratum, 2026-10-08)
# --------------------------------------------------------------------------- #

GENERATOR_1_0_24 = (
    REPO_ROOT
    / "docs/negative_parent_class_fallback_erratum_1_0_24_20261008/generate_contract_1_0_24.py"
)
NEGATIVE_PARENT_CLASS_FALLBACK = "NEGATIVE_PARENT_CLASS_FALLBACK"
CORRECTION_CLASS = "FIXTURE_DEFECT_CORRECTION_CAST_TIMING_AND_COST_CONSISTENCY"


def _base_record(fixture_id: str) -> dict:
    return {
        item["fixture_id"]: item
        for item in _json(
            REPO_ROOT / _json(AUTHORITY_PATH)["full107"]["historical_base_materialization"]
        )["records"]
    }[fixture_id]


def test_contract_1_0_24_corrects_only_the_negative_parent_class_fallback_record() -> None:
    """1.0.24: everything in 1.0.23 is carried byte for byte (including the
    bounded-secondary 6P section); the only corrected record is
    NEGATIVE_PARENT_CLASS_FALLBACK's cast-timing and cost-consistency
    declaration (temporal/stack, the paid cost's mana sources, the P3/P4 empty
    hands), and its obligation keys are the predecessor's byte for byte."""
    contract = _json(V124_CONTRACT_PATH)
    predecessor = _json(V123_CONTRACT_PATH)
    resolver = _resolver()

    assert contract["contract_id"] == "commander-lab.full107/1.0.24-successor"
    assert (
        contract["effective_materialization_version"]
        == "commander-lab.semantic-fixture-materialization/1.0.24-successor"
    )
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_23.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V123_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    assert contract["predecessor"]["record_count"] == len(predecessor["record_successors"])

    # Every predecessor overlay is carried byte for byte, in order, and the only
    # appended successor is the one corrected record.
    assert contract["record_successors"][:-1] == predecessor["record_successors"]
    patch = contract["record_successors"][-1]
    assert patch["fixture_id"] == NEGATIVE_PARENT_CLASS_FALLBACK
    assert patch["correction_class"] == CORRECTION_CLASS
    assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
    assert (
        patch["predecessor_requested_state_digest"]
        == _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)["requested_state_digest"]
    )

    # The bounded-secondary PLAYER_COUNT_6P section is carried byte for byte.
    assert contract["bounded_secondary_records"] == predecessor["bounded_secondary_records"]

    # Every other contract field is the predecessor's, except the version
    # fields, the predecessor binding and the one record's accounting.
    changed_keys = {
        "contract_id",
        "effective_materialization_version",
        "materialization_schema_version_note",
        "predecessor",
        "change_accounting",
        "record_successors",
    }
    assert set(contract) == set(predecessor)
    for key, value in predecessor.items():
        if key not in changed_keys:
            assert contract[key] == value, key
    expected_accounting = copy.deepcopy(predecessor["change_accounting"])
    expected_accounting["changed_fixture_ids"] = [
        *expected_accounting["changed_fixture_ids"],
        NEGATIVE_PARENT_CLASS_FALLBACK,
    ]
    expected_accounting["per_fixture_correction_class"][NEGATIVE_PARENT_CLASS_FALLBACK] = patch[
        "correction_class"
    ]
    expected_accounting["changed_fixture_count"] = len(expected_accounting["changed_fixture_ids"])
    # The fixture is a 107-row denominator row: one row moves from unchanged to
    # changed while the denominator itself stays exactly 107.
    expected_accounting["unchanged_provider_denominator_rows"] = (
        predecessor["change_accounting"]["unchanged_provider_denominator_rows"] - 1
    )
    assert contract["change_accounting"] == expected_accounting

    # The authority pointer, the fixture's current evidence_survival class and
    # the current effective record are checked by the 1.0.25 test; the 1.0.24
    # contract bytes above are immutable history.

    # Denominator unchanged (evidence c): exactly 107 and no 6P row.
    denominator = _json(REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json")[
        "fixture_ids"
    ]
    assert len(denominator) == 107
    assert NEGATIVE_PARENT_CLASS_FALLBACK in denominator
    assert "PLAYER_COUNT_6P" not in denominator
    from commander_lab.qualification.current_boundary.materialization import (
        load_effective_materialization,
    )

    materialization = load_effective_materialization(REPO_ROOT)
    assert materialization.receipt()["provider_denominator_count"] == 107
    assert NEGATIVE_PARENT_CLASS_FALLBACK in materialization.receipt()["changed_fixture_ids"]
    assert "PLAYER_COUNT_6P" not in [
        record["fixture_id"] for record in materialization.denominator_records()
    ]

    # The corrected 1.0.24 record, reconstructed on its own historical base:
    # the temporal/stack declaration is reachable, every obligation field is the
    # predecessor's and the obligation digest is equal.
    base = _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    record = _overlay(base, patch)
    assert record["temporal_state"] == {
        "active_player": "P2",
        "extra_turn_queue": [],
        "phase": "precombat_main",
        "priority_player": "P2",
        "step": "main",
        "turn_number": 2,
    }
    (stack_entry,) = record["stack_state"]
    assert stack_entry == {
        "cast_complete": True,
        "controller": "P2",
        "costs_paid": True,
        "from_zone": "hand",
        "modes": [],
        "source_semantic_id": "obj:negative-syphon",
        "targets": [],
    }
    # The expected decision actor stays reachable (it is asked after resolution).
    assert record["native_procedure"][1]["details"]["expected_decision_actor"] == "P1"
    assert record["negative_fallback_probe"] == base["negative_fallback_probe"]
    assert record["expected_events"] == base["expected_events"]
    assert record["terminal_postconditions"] == base["terminal_postconditions"]
    assert record["decision_script"] == base["decision_script"] == []
    assert resolver.obligation_digest(record) == base["obligation_digest"]
    assert resolver.requested_state_digest(record) == patch["successor_requested_state_digest"]
    assert patch["successor_requested_state_digest"] != base["requested_state_digest"]
    assert patch["append_native_procedure"][0]["details"]["provider_semantics_used"] is False

    # P2-C: four tapped Swamps controlled by P2 are the declared mana spent on
    # {3}{B}; P2's pre-existing injected Grizzly Bears is untouched.
    (p2_bears,) = [
        obj for obj in record["semantic_objects"] if obj.get("semantic_id") == "obj:p2-bears"
    ]
    assert (p2_bears["semantic_id"], p2_bears["controller"]) == ("obj:p2-bears", "P2")
    swamps = [obj for obj in record["semantic_objects"] if obj["card_identity"] == "Swamp"]
    assert [obj["semantic_id"] for obj in swamps] == [
        "obj:neg-swamp-1",
        "obj:neg-swamp-2",
        "obj:neg-swamp-3",
        "obj:neg-swamp-4",
    ]
    for swamp in swamps:
        assert swamp["controller"] == "P2"
        assert swamp["owner"] == "P2"
        assert swamp["zone"] == "battlefield"
        assert swamp["tapped"] is True
    # P2-A: P3 and P4 declare complete empty checkpoint hands (hand_count 0);
    # P1's two declared hand cards are kept.
    assert [
        (
            deck["player_id"],
            deck["checkpoint_hand"]["completeness"],
            deck["checkpoint_hand"]["template_count"],
        )
        for deck in record["deck_state"]
    ] == [("P3", "COMPLETE", 0), ("P4", "COMPLETE", 0)]
    assert [
        (obj["card_identity"], obj["controller"])
        for obj in record["semantic_objects"]
        if obj.get("zone") == "hand"
    ] == [("Mountain", "P1"), ("Island", "P1")]

    # P3: the caster's post-cast priority cites CR 117.3c, not 117.3b, in both
    # the record field changes and the errata ledger.
    priority_change = [
        change
        for change in record["native_procedure"][2]["details"]["field_changes"]
        if change["change"] == "temporal_state.priority_player P1 -> P2"
    ]
    assert len(priority_change) == 1
    assert priority_change[0]["comprehensive_rules"] == "117.3c"
    # The current errata-ledger entry (1.0.25) and its corrected #608 P3
    # citations are asserted by the 1.0.25 test below; the committed 1.0.24
    # contract above keeps its historical field-change citations byte for byte.


def _oracle_type_line(card_identity: str) -> str:
    catalog = _json(REPO_ROOT / "data/cards/official_precon_oracle_cards.json")
    for card in catalog["cards"]:
        if card["oracle_name"] == card_identity:
            return str(card["type_line"])
    raise AssertionError(f"no oracle entry for {card_identity}")


def _sorcery_speed_timing_violations(record: dict) -> list[str]:
    """CR 307.1 for every sorcery-speed spell the record declares.

    A sorcery can be cast only in its controller's own main phase while the
    stack is empty. The declared state must therefore have that controller as
    the active player and the priority holder in a main phase, with nothing
    below the spell on the stack. The Oracle type line decides which declared
    stack spells are sorcery-speed; at least one must be evaluated, so a record
    that declares no such spell cannot pass vacuously.
    """
    objects = {obj["semantic_id"]: obj for obj in record["semantic_objects"]}
    temporal = record["temporal_state"]
    violations: list[str] = []
    evaluated = 0
    for index, entry in enumerate(record.get("stack_state") or []):
        source = objects.get(entry.get("source_semantic_id"))
        assert source is not None, entry
        if not _oracle_type_line(source["card_identity"]).startswith("Sorcery"):
            continue
        evaluated += 1
        if entry.get("controller") != temporal["active_player"]:
            violations.append("sorcery_controller_is_not_the_active_player")
        if entry.get("controller") != temporal["priority_player"]:
            violations.append("sorcery_controller_does_not_hold_priority")
        if temporal["phase"] not in ("precombat_main", "postcombat_main") or (
            temporal["step"] != "main"
        ):
            violations.append("sorcery_is_not_in_a_main_phase")
        if entry.get("cast_complete") is not True or entry.get("costs_paid") is not True:
            violations.append("sorcery_is_not_fully_cast_and_paid")
        if index != 0:
            violations.append("stack_was_not_empty_below_the_sorcery")
        if entry.get("from_zone") != "hand":
            violations.append("cast_from_zone_is_not_declared_as_hand")
    assert evaluated > 0, "the record declares no sorcery-speed stack spell"
    return violations


def test_negative_parent_class_fallback_state_satisfies_cr_307_1_for_its_sorcery() -> None:
    """The corrected record must satisfy CR 307.1 timing for every
    sorcery-speed stack spell it declares. Red control: re-injecting the 1.0.23
    state must fail the same predicate."""
    resolver = _resolver()
    record = resolver.effective_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    assert _sorcery_speed_timing_violations(record) == []

    base = _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    predecessor_state = {
        **record,
        "temporal_state": base["temporal_state"],
        "stack_state": base["stack_state"],
    }
    violations = _sorcery_speed_timing_violations(predecessor_state)
    assert violations == [
        "sorcery_controller_is_not_the_active_player",
        "sorcery_controller_does_not_hold_priority",
        "cast_from_zone_is_not_declared_as_hand",
    ], violations


def _oracle_mana_cost(card_identity: str) -> str:
    catalog = _json(REPO_ROOT / "data/cards/official_precon_oracle_cards.json")
    for card in catalog["cards"]:
        if card["oracle_name"] == card_identity:
            return str(card.get("mana_cost") or "")
    raise AssertionError(f"no oracle entry for {card_identity}")


def _cost_requirement(cost: str) -> tuple[int, int]:
    """(total mana, black pips) for the simple generic + mono-colored costs the
    record's declared stack spells use."""
    total = 0
    black = 0
    for symbol in re.findall(r"\{([^}]+)\}", cost):
        if symbol.isdigit():
            total += int(symbol)
        elif symbol == "B":
            total += 1
            black += 1
        else:  # pragma: no cover - fail loudly on an unhandled symbol
            raise AssertionError(f"unsupported mana symbol in {cost!r}: {symbol}")
    return total, black


def _oracle_entry(card_identity: str) -> dict | None:
    catalog = _json(REPO_ROOT / "data/cards/official_precon_oracle_cards.json")
    for card in catalog["cards"]:
        if card["oracle_name"] == card_identity:
            return card
    return None


def _is_mana_source(card_identity: str) -> bool:
    """A declared permanent that can actually produce mana when tapped or
    activated: a land (its basic-land type carries the intrinsic mana ability)
    or a card whose Oracle text has a mana ability ("{T}: Add ..."). A tapped
    permanent with neither is not a mana source, and a card absent from the
    Oracle catalog cannot be asserted to be one (fail closed) (#608 P3)."""
    entry = _oracle_entry(card_identity)
    if entry is None:
        return False
    return "Land" in str(entry["type_line"]) or bool(
        re.search(r"\{T\}:\s*Add\b", str(entry.get("oracle_text") or ""))
    )


def _paid_cost_violations(record: dict) -> list[str]:
    """A declared ``costs_paid`` needs declared tapped mana sources controlled by
    the caster that can produce the spell's cost (CR 601.2g-h). Only lands and
    cards with a mana ability are mana sources; any other tapped permanent is
    not (#608 P3)."""
    objects = {obj["semantic_id"]: obj for obj in record["semantic_objects"]}
    paid = [entry for entry in record.get("stack_state") or [] if entry.get("costs_paid") is True]
    assert paid, "the record declares no paid stack spell to evaluate"
    violations: list[str] = []
    for entry in paid:
        source = objects[entry["source_semantic_id"]]
        total, black = _cost_requirement(_oracle_mana_cost(source["card_identity"]))
        tapped = [
            obj
            for obj in record["semantic_objects"]
            if obj.get("zone") == "battlefield"
            and obj.get("tapped") is True
            and obj["controller"] == entry["controller"]
        ]
        sources = [obj for obj in tapped if _is_mana_source(obj["card_identity"])]
        if len(sources) < total:
            violations.append(
                f"declared_paid_cost_has_no_mana_sources:{entry['source_semantic_id']}"
            )
            continue
        if black and not any("Swamp" in _oracle_type_line(obj["card_identity"]) for obj in sources):
            violations.append(
                f"declared_paid_cost_has_no_black_source:{entry['source_semantic_id']}"
            )
    return violations


def _declared_hand_counts(record: dict) -> dict[str, int]:
    """Requested hand sizes that are explicitly declared: complete checkpoint
    hands plus declared hand objects. A player missing here has no declared
    hand, which is not the same as a declared empty hand."""
    declared: dict[str, int] = {}
    for deck in record.get("deck_state") or ():
        hand = deck.get("checkpoint_hand") or {}
        if hand.get("completeness") == "COMPLETE":
            declared[deck["player_id"]] = int(hand.get("template_count", 0))
    for obj in record["semantic_objects"]:
        if obj.get("zone") == "hand":
            declared[obj["controller"]] = declared.get(obj["controller"], 0) + 1
    return declared


def _apnap_hand_violations(record: dict) -> list[str]:
    """CR 101.4 for an opponent-discard instruction: in APNAP order from the
    active player, every player ahead of the expected decision actor must have
    an explicitly declared empty hand (``hand_count: 0``); otherwise an earlier
    player would be asked first and the expected actor is unreachable."""
    order = [player["player_id"] for player in sorted(record["players"], key=lambda p: p["seat"])]
    active = record["temporal_state"]["active_player"]
    index = order.index(active)
    apnap = [*order[index + 1 :], *order[:index]]
    expected = record["native_procedure"][1]["details"]["expected_decision_actor"]
    declared = _declared_hand_counts(record)
    violations: list[str] = []
    for player in apnap:
        if player == expected:
            break
        if declared.get(player) != 0:
            violations.append(f"player_ahead_of_expected_actor_has_no_declared_empty_hand:{player}")
    if declared.get(expected, 0) < 1:
        violations.append("expected_actor_has_no_declared_card_to_discard")
    return violations


def test_negative_parent_class_fallback_declares_mana_sources_and_apnap_preconditions() -> None:
    """The corrected record declares the mana for its paid {3}{B} (four tapped
    P2 Swamps) and the APNAP precondition that lets P1 be the first actor
    (complete empty P3/P4 checkpoint hands). Red controls: re-injecting the
    unfixed record must fail each predicate for exactly its reason."""
    resolver = _resolver()
    record = resolver.effective_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    assert _paid_cost_violations(record) == []
    assert _apnap_hand_violations(record) == []

    base = _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    # Red control 1: without the declared tapped mana sources the paid cost has
    # nothing that could have paid it.
    no_mana = {**record, "semantic_objects": copy.deepcopy(base["semantic_objects"])}
    assert _paid_cost_violations(no_mana) == [
        "declared_paid_cost_has_no_mana_sources:obj:negative-syphon"
    ]
    # Red control 2 (#608 P3): tapped permanents that are neither lands nor mana
    # abilities are not mana sources, so the narrowed predicate still fails.
    (p2_bears,) = [
        obj for obj in record["semantic_objects"] if obj["semantic_id"] == "obj:p2-bears"
    ]
    tapped_bears = [
        {
            **copy.deepcopy(p2_bears),
            "semantic_id": f"obj:not-a-source-{index}",
            "card_lineage_id": f"line:obj:not-a-source-{index}",
            "tapped": True,
        }
        for index in range(1, 5)
    ]
    no_sources = {
        **record,
        "semantic_objects": [
            obj
            for obj in record["semantic_objects"]
            if not obj["semantic_id"].startswith("obj:neg-swamp-")
        ]
        + tapped_bears,
    }
    assert _paid_cost_violations(no_sources) == [
        "declared_paid_cost_has_no_mana_sources:obj:negative-syphon"
    ]
    # Positive control: a tapped nonland artifact with a mana ability is a mana
    # source ("{T}: Add {B}"), so it keeps the paid cost consistent.
    signet = {
        **copy.deepcopy(p2_bears),
        "card_identity": "Arcane Signet",
        "semantic_id": "obj:neg-signet",
        "card_lineage_id": "line:obj:neg-signet",
        "tapped": True,
    }
    with_signet = {
        **record,
        "semantic_objects": [
            obj for obj in record["semantic_objects"] if obj["semantic_id"] != "obj:neg-swamp-1"
        ]
        + [signet],
    }
    assert _paid_cost_violations(with_signet) == []
    # Red control 3: without the explicit P3/P4 empty-hand declaration the APNAP
    # precondition is unproven, so P1 is not known to be the first actor.
    no_hands = {**record, "deck_state": base.get("deck_state")}
    assert _apnap_hand_violations(no_hands) == [
        "player_ahead_of_expected_actor_has_no_declared_empty_hand:P3",
        "player_ahead_of_expected_actor_has_no_declared_empty_hand:P4",
    ]


def test_contract_1_0_24_generator_regenerates_byte_identically(tmp_path: Path) -> None:
    """The 1.0.24 generator is always regenerated from the 1.0.23 bytes. After
    1.0.25 the historical generator no longer reproduces the current
    pointer/ledger (they name 1.0.25), so those two are asserted only to be
    run-to-run identical and never to have mutated REPO_ROOT; the committed
    1.0.24 contract and schema bytes are exactly the generator's output."""
    root = _temp_repo(tmp_path)
    targets = {
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_24.json": (
            V124_CONTRACT_PATH
        ),
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_24_SUCCESSOR.json": (
            V124_MATERIALIZATION_SCHEMA_PATH
        ),
        "qualification/CURRENT_PRE_FREEZE_CONTRACT.json": AUTHORITY_PATH,
        "docs/final_prefreeze_evidence_closure_20261001/FIXTURE_ERRATA_LEDGER.json": LEDGER_PATH,
    }
    committed_before = {relative: target.read_bytes() for relative, target in targets.items()}
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_24), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    first = {relative: (root / relative).read_bytes() for relative in targets}
    # The committed 1.0.24 contract and schema are exactly the generator's output.
    for relative in (
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_24.json",
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_24_SUCCESSOR.json",
    ):
        assert first[relative] == committed_before[relative], relative
    checked = list(targets.items())
    assert checked, "nothing was checked: targets.items() is empty"
    for relative, target in checked:
        assert target.read_bytes() == committed_before[relative], (
            f"REPO_ROOT was mutated: {relative}"
        )
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_24), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    checked_2 = list(targets)
    assert checked_2, "nothing was checked: targets is empty"
    for relative in checked_2:
        assert (root / relative).read_bytes() == first[relative]


# --------------------------------------------------------------------------- #
# Contract 1.0.25: the NEGATIVE_PARENT_CLASS_FALLBACK turn-1 cleanup-discard
# reachability erratum (#441 Coordinator erratum, 2026-10-08)
# --------------------------------------------------------------------------- #

GENERATOR_1_0_25 = (
    REPO_ROOT / "docs/turn1_cleanup_discard_erratum_1_0_25_20261008/generate_contract_1_0_25.py"
)
CORRECTION_CLASS_1_0_25 = "FIXTURE_DEFECT_CORRECTION_TURN1_CLEANUP_DISCARD_REACHABILITY"


def _forced_cleanup_discards(record: dict) -> list[str]:
    """The players whose turn precedes the declared checkpoint, in turn order.

    Turn order starts at the lowest seat. The first turn of a multiplayer game
    draws a card (CR 103.8c) and every other turn draws normally, so each player
    whose turn is already history reached its own cleanup above the seven-card
    maximum and owed a forced discard (CR 514.1). The predicate models the
    declared first round only: a history beyond it fails loudly instead of
    passing vacuously.
    """
    order = [player["player_id"] for player in sorted(record["players"], key=lambda p: p["seat"])]
    turn = record["temporal_state"]["turn_number"]
    assert len(order) >= 3, "the first-turn draw follows CR 103.8c only in a multiplayer game"
    assert 1 < turn <= len(order) + 1, "the declared history is not a first round"
    prior_turns = [order[(turn_index - 1) % len(order)] for turn_index in range(1, turn)]
    assert prior_turns, "the record declares no history before its checkpoint"
    return prior_turns


def _cleanup_discard_violations(record: dict) -> list[str]:
    """CR 514.1: every forced cleanup discard in the declared history is a
    discretionary choice, so it must be scripted, and the selected cards must be
    exactly the cards the record declares in that player's graveyard. The Lab
    may never pick the discarded card."""
    violations: list[str] = []
    for player in _forced_cleanup_discards(record):
        steps = [
            step
            for step in record["decision_script"]
            if step["decision_family"] == "cleanup_discard" and step["actor"] == player
        ]
        if len(steps) != 1:
            violations.append(f"forced_cleanup_discard_is_not_scripted:{player}")
            continue
        selection = steps[0]["selection"]
        if selection.get("selector_kind") != "card_identity_multiset":
            violations.append(f"forced_cleanup_discard_is_not_a_card_multiset:{player}")
            continue
        selected = selection.get("semantic_value")
        if not isinstance(selected, dict) or sum(selected.values()) != 1:
            violations.append(f"forced_cleanup_discard_is_not_one_card:{player}")
            continue
        declared = Counter(
            obj["card_identity"]
            for obj in record["semantic_objects"]
            if obj.get("zone") == "graveyard" and obj["controller"] == player
        )
        if declared != Counter(selected):
            violations.append(f"forced_cleanup_discard_card_is_not_declared_in_graveyard:{player}")
    return violations


def test_contract_1_0_25_supersedes_only_the_negative_parent_class_fallback_patch() -> None:
    """1.0.25: everything in 1.0.24 is carried byte for byte (including the
    bounded-secondary 6P section and every other record successor); the only
    changed record is NEGATIVE_PARENT_CLASS_FALLBACK, whose 1.0.24 patch is
    superseded in place and extended with the scripted P1 turn-1 cleanup discard
    and its declared graveyard card. The obligation keys are untouched and the
    #608 P3 citation is corrected. After 1.0.26 the pointer, ledger and effective
    record name 1.0.26; this test reconstructs the 1.0.25 record from its own
    patch on the historical base."""
    contract = _json(V125_CONTRACT_PATH)
    predecessor = _json(V124_CONTRACT_PATH)
    resolver = _resolver()

    assert contract["contract_id"] == "commander-lab.full107/1.0.25-successor"
    assert (
        contract["effective_materialization_version"]
        == "commander-lab.semantic-fixture-materialization/1.0.25-successor"
    )
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_24.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V124_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    assert contract["predecessor"]["record_count"] == len(predecessor["record_successors"])

    # Every other overlay is carried byte for byte and in order; the superseding
    # patch takes its predecessor's place, so only the last entry changes.
    assert contract["record_successors"][:-1] == predecessor["record_successors"][:-1]
    assert [p["fixture_id"] for p in contract["record_successors"]] == [
        p["fixture_id"] for p in predecessor["record_successors"]
    ]
    patch = contract["record_successors"][-1]
    prior = predecessor["record_successors"][-1]
    assert patch["fixture_id"] == prior["fixture_id"] == NEGATIVE_PARENT_CLASS_FALLBACK
    assert patch["correction_class"] == CORRECTION_CLASS_1_0_25
    assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
    assert (
        patch["predecessor_requested_state_digest"]
        == _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)["requested_state_digest"]
    )
    assert patch["successor_requested_state_digest"] != prior["successor_requested_state_digest"]

    # The 1.0.24 patch is kept as digest-bound lineage under the successor patch.
    lineage = patch["superseded_successor_patch"]
    assert lineage["contract"] == "commander-lab.full107/1.0.24-successor"
    assert lineage["correction_class"] == prior["correction_class"]
    assert lineage["append_native_procedure"] == prior["append_native_procedure"]
    assert lineage["successor_requested_state_digest"] == prior["successor_requested_state_digest"]
    assert (
        lineage["patch_sha256"]
        == hashlib.sha256(resolver.canonical_json(prior).encode("utf-8")).hexdigest()
    )
    assert set(prior["replace"]) <= set(patch["replace"])

    # The bounded-secondary PLAYER_COUNT_6P section is carried byte for byte.
    assert contract["bounded_secondary_records"] == predecessor["bounded_secondary_records"]

    # Every other contract field is the predecessor's, except the version fields,
    # the predecessor binding, the one record's accounting and that record.
    changed_keys = {
        "contract_id",
        "effective_materialization_version",
        "materialization_schema_version_note",
        "predecessor",
        "change_accounting",
        "record_successors",
    }
    assert set(contract) == set(predecessor)
    for key, value in predecessor.items():
        if key not in changed_keys:
            assert contract[key] == value, key
    expected_accounting = copy.deepcopy(predecessor["change_accounting"])
    # The fixture was already a changed denominator row; superseding its patch in
    # place changes only its correction class and leaves the counts identical.
    expected_accounting["per_fixture_correction_class"][NEGATIVE_PARENT_CLASS_FALLBACK] = patch[
        "correction_class"
    ]
    assert contract["change_accounting"] == expected_accounting

    # The authority pointer, the fixture's current evidence_survival class and
    # the current effective record are checked by the 1.0.26 test; the 1.0.25
    # contract bytes above are immutable history.

    # Denominator unchanged: exactly 107 and no 6P row.
    denominator = _json(REPO_ROOT / "qualification/ws47/WS47_PROVIDER_DENOMINATOR_107.json")[
        "fixture_ids"
    ]
    assert len(denominator) == 107
    assert NEGATIVE_PARENT_CLASS_FALLBACK in denominator
    assert "PLAYER_COUNT_6P" not in denominator

    # The 1.0.25 record, reconstructed on its own historical base: the 1.0.24
    # corrections are kept, the new scripted discard and the declared graveyard
    # card are present, and the obligation is the predecessor's key for key.
    base = _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    record = _overlay(base, patch)
    assert record["decision_script"] == [
        {
            "actor": "P1",
            "causal_step_id": "start-P1",
            "decision_family": "starting_player",
            "forbidden_fallbacks": [
                "first_option",
                "random_option",
                "default_yes_no",
                "internal_ai",
                "gui_default",
                "silent_skip",
                "parent_class_fallback",
            ],
            "notes": (
                "CR 103.1: the starting player is a player's choice; P1 is the record's "
                "starting player, consistent with the turn-2 checkpoint (P2 active after "
                "the engine's own turn 1 in four-player seat order). The mid-game lane "
                "starts the engine from this declaration; the engine's own CR 103.2 "
                "choice is offered to P1 as a decision frame"
            ),
            "selection": {
                "matches_only_provider_offered_legal_options": True,
                "on_multiple_match": "FAIL_CLOSED",
                "on_zero_match": "FAIL_CLOSED",
                "selector_kind": "seat",
                "semantic_value": "P1",
            },
        },
        {
            "actor": "P1",
            "causal_step_id": "cleanup-r1-P1",
            "decision_family": "cleanup_discard",
            "forbidden_fallbacks": [
                "first_option",
                "random_option",
                "default_yes_no",
                "internal_ai",
                "gui_default",
                "silent_skip",
                "parent_class_fallback",
            ],
            "notes": (
                "CR 514.1: P1 draws on turn 1 in this four-player game (CR 103.8c), so it "
                "holds eight cards when its cleanup step begins and must discard one down "
                "to seven; which Mountain is discarded is P1's own choice, so it is "
                "scripted here and the Lab never picks"
            ),
            "selection": {
                "matches_only_provider_offered_legal_options": True,
                "on_multiple_match": "FAIL_CLOSED",
                "on_zero_match": "FAIL_CLOSED",
                "selector_kind": "card_identity_multiset",
                "semantic_value": {"Mountain": 1},
            },
        },
    ]
    graveyard = [obj for obj in record["semantic_objects"] if obj.get("zone") == "graveyard"]
    assert graveyard == [
        {
            "card_identity": "Mountain",
            "card_lineage_id": "line:obj:neg-graveyard-mountain",
            "controller": "P1",
            "counters": {},
            "face_down": False,
            "owner": "P1",
            "semantic_id": "obj:neg-graveyard-mountain",
            "tapped": False,
            "zone": "graveyard",
        }
    ]
    assert record["temporal_state"] == {
        "active_player": "P2",
        "extra_turn_queue": [],
        "phase": "precombat_main",
        "priority_player": "P2",
        "step": "main",
        "turn_number": 2,
    }
    assert record["negative_fallback_probe"] == base["negative_fallback_probe"]
    assert record["expected_events"] == base["expected_events"]
    assert record["terminal_postconditions"] == base["terminal_postconditions"]
    assert resolver.obligation_digest(record) == base["obligation_digest"]
    assert resolver.requested_state_digest(record) == patch["successor_requested_state_digest"]
    assert patch["successor_requested_state_digest"] != prior["successor_requested_state_digest"]
    assert patch["append_native_procedure"][0]["details"]["provider_semantics_used"] is False
    assert record["native_procedure"][:2] == base["native_procedure"]
    erratum = record["native_procedure"][-1]
    assert erratum["step_id"] == "erratum-turn1-cleanup-discard-negative_parent_class_fallback"
    assert (
        erratum["details"]["supersedes_erratum_step"]
        == (prior["append_native_procedure"][0]["step_id"])
    )
    assert erratum["details"]["obligation_changed"] is False

    # #608 P3: the four tapped Swamps are supported by CR 601.2g-h, never by CR
    # 305.2, and are declared injected / not natural-play reachable.
    swamps_change = [
        change
        for change in erratum["details"]["field_changes"]
        if change["change"] == "semantic_objects +4 tapped Swamps controlled by P2"
    ]
    assert len(swamps_change) == 1
    assert swamps_change[0]["comprehensive_rules"] == "601.2g-h"
    assert "injected" in swamps_change[0]["reason"]
    assert "not natural-play reachable (305.2)" in swamps_change[0]["reason"]
    assert all(
        "305.2" not in change["comprehensive_rules"]
        for change in erratum["details"]["field_changes"]
    )
    assert {change["change"] for change in erratum["details"]["field_changes"]} >= {
        "decision_script absent -> one scripted starting_player declaration for P1 (seat P1)",
        "decision_script absent -> one scripted cleanup_discard for P1 (one Mountain)",
        "semantic_objects +1 Mountain in P1's graveyard",
    }

    # The current errata-ledger entry names 1.0.26 and is asserted by the 1.0.26
    # test; the 1.0.25 contract bytes above are immutable history.


def test_negative_parent_class_fallback_forced_cleanup_discard_is_scripted_and_declared() -> None:
    """The corrected record's declared history reaches its turn-2 checkpoint
    through P1's turn 1, where the forced cleanup discard (CR 514.1) is a
    discretionary choice: it must be scripted, and the discarded card must be the
    declared graveyard card. Red control: the 1.0.24 record fails the predicate
    because it declares neither."""
    resolver = _resolver()
    record = resolver.effective_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    assert _cleanup_discard_violations(record) == []

    base = _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    prior = _json(V124_CONTRACT_PATH)["record_successors"][-1]
    predecessor_state = _overlay(base, prior)
    assert _cleanup_discard_violations(predecessor_state) == [
        "forced_cleanup_discard_is_not_scripted:P1"
    ]

    # Partial controls: scripting alone, or a graveyard declaration alone, is not
    # enough for either half of the predicate.
    unscripted = {**record, "decision_script": []}
    assert _cleanup_discard_violations(unscripted) == ["forced_cleanup_discard_is_not_scripted:P1"]
    undeclared = {
        **record,
        "semantic_objects": [
            obj for obj in record["semantic_objects"] if obj.get("zone") != "graveyard"
        ],
    }
    assert _cleanup_discard_violations(undeclared) == [
        "forced_cleanup_discard_card_is_not_declared_in_graveyard:P1"
    ]
    wrong_card = {
        **record,
        "semantic_objects": [
            {**obj, "card_identity": "Island"} if obj.get("zone") == "graveyard" else obj
            for obj in record["semantic_objects"]
        ],
    }
    assert _cleanup_discard_violations(wrong_card) == [
        "forced_cleanup_discard_card_is_not_declared_in_graveyard:P1"
    ]


def test_negative_parent_class_fallback_declares_its_starting_seat_p1() -> None:
    """Contract 1.0.25: the corrected record declares its starting seat P1 in
    the decision-script shape ``midgame_starting_seat`` consumes (CR 103.1),
    consistent with the turn-2 / P2-active checkpoint. The checkpoint's own
    active player is never turned into a starter, and declarations that
    disagree fail closed instead of being resolved by shape order."""
    from commander_lab.qualification.current_boundary import starting_player

    resolver = _resolver()
    record = resolver.effective_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    assert record["temporal_state"]["turn_number"] == 2
    assert record["temporal_state"]["active_player"] == "P2"
    assert starting_player.midgame_starting_seat(record) == (
        "p1",
        starting_player.STARTER_DECLARATION_SCRIPT,
    )

    # Red control: a top-level declaration that disagrees with the scripted
    # step is an ambiguity -- never resolved by shape precedence, and never
    # salvaged from the checkpoint's active player.
    disagreeing = {**record, "starting_player": "P2"}
    assert starting_player.midgame_starting_seat(disagreeing) == (None, None)

    # Red control: without the scripted declaration a later checkpoint's
    # active player is not a starter: the lane fails closed.
    undeclared = {
        **record,
        "decision_script": [
            step
            for step in record["decision_script"]
            if step["decision_family"] != "starting_player"
        ],
    }
    assert starting_player.midgame_starting_seat(undeclared) == (None, None)


def test_contract_1_0_25_generator_regenerates_byte_identically(tmp_path: Path) -> None:
    """Evidence (a): the 1.0.25 contract and schema are always regenerated from
    the 1.0.24 bytes. After 1.0.26 the historical generator no longer reproduces
    the current pointer/ledger (they name 1.0.26), so those two are asserted only
    to be run-to-run identical and never to have mutated REPO_ROOT; the committed
    1.0.25 contract and schema bytes are exactly the generator's output."""
    root = _temp_repo(tmp_path)
    targets = {
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_25.json": (
            V125_CONTRACT_PATH
        ),
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_25_SUCCESSOR.json": (
            V125_MATERIALIZATION_SCHEMA_PATH
        ),
        "qualification/CURRENT_PRE_FREEZE_CONTRACT.json": AUTHORITY_PATH,
        "docs/final_prefreeze_evidence_closure_20261001/FIXTURE_ERRATA_LEDGER.json": LEDGER_PATH,
    }
    before = {relative: target.read_bytes() for relative, target in targets.items()}
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_25), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    first = {relative: (root / relative).read_bytes() for relative in targets}
    for relative in (
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_25.json",
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_25_SUCCESSOR.json",
    ):
        assert first[relative] == before[relative], relative
    checked = list(targets.items())
    assert checked, "nothing was checked: targets.items() is empty"
    for relative, target in checked:
        assert target.read_bytes() == before[relative], f"REPO_ROOT was mutated: {relative}"
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_25), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    checked_2 = list(targets)
    assert checked_2, "nothing was checked: targets is empty"
    for relative in checked_2:
        assert (root / relative).read_bytes() == first[relative]


# --------------------------------------------------------------------------- #
# Contract 1.0.26: the NEGATIVE_PARENT_CLASS_FALLBACK pre-checkpoint history
# declarations erratum (#592 Coordinator ruling, 2026-10-08)
# --------------------------------------------------------------------------- #

GENERATOR_1_0_26 = (
    REPO_ROOT / "docs/turn1_history_erratum_1_0_26_20261008/generate_contract_1_0_26.py"
)
CORRECTION_CLASS_1_0_26 = "FIXTURE_DEFECT_CORRECTION_PRE_CHECKPOINT_HISTORY_DECLARATIONS"


def test_contract_1_0_26_declares_the_whole_pre_checkpoint_history() -> None:
    """1.0.26 (#592 Coordinator ruling): the record declares its whole
    pre-checkpoint history in ``decision_script`` and the Lab only transports it:
    four pregame keeps (CR 103.5), a priority pass-through scope from turn 1's
    beginning to the turn-2 checkpoint (CR 117.3d/305.1), P1's empty turn-1
    attack set (CR 508.1/508.8) and the turn-1 cleanup discard (CR 514.1) whose
    produced graveyard Mountain is marked with ``produced_by_step``. The shape of
    each transport step is exactly the one #620's arrival driver consumes; the
    obligation keys and the 107-row denominator are untouched."""
    contract = _json(V126_CONTRACT_PATH)
    predecessor = _json(V125_CONTRACT_PATH)
    resolver = _resolver()

    assert contract["contract_id"] == "commander-lab.full107/1.0.26-successor"
    assert (
        contract["effective_materialization_version"]
        == "commander-lab.semantic-fixture-materialization/1.0.26-successor"
    )
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_25.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V125_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    assert contract["predecessor"]["record_count"] == len(predecessor["record_successors"])

    # Every other overlay is carried byte for byte and in order; only the last
    # entry (the superseded fixture) changes.
    assert contract["record_successors"][:-1] == predecessor["record_successors"][:-1]
    patch = contract["record_successors"][-1]
    prior = predecessor["record_successors"][-1]
    assert patch["fixture_id"] == prior["fixture_id"] == NEGATIVE_PARENT_CLASS_FALLBACK
    assert patch["correction_class"] == CORRECTION_CLASS_1_0_26
    assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
    lineage = patch["superseded_successor_patch"]
    assert lineage["contract"] == "commander-lab.full107/1.0.25-successor"

    # The declared history: the 1.0.25 starting declaration plus the ruled steps.
    script = patch["replace"]["decision_script"]
    assert [step["decision_family"] for step in script] == [
        "starting_player",
        "mulligan",
        "mulligan",
        "mulligan",
        "mulligan",
        "priority_pass_through",
        "declare_attackers",
        "cleanup_discard",
    ]
    assert [step["actor"] for step in script[:5]] == ["P1", "P1", "P2", "P3", "P4"]
    keep = script[1]["selection"]
    assert keep["selector_kind"] == "semantic_action"
    assert keep["semantic_value"] == "keep_opening_hand"
    assert keep["on_zero_match"] == keep["on_multiple_match"] == "FAIL_CLOSED"
    pass_through = script[5]
    assert pass_through["actor"] == "ALL"
    assert pass_through["scope"] == {
        "from": {"turn": 1, "phase": "beginning"},
        "until": {"turn": 2, "phase": "precombat_main", "step": "main"},
    }
    assert pass_through["selection"]["selector_kind"] == "semantic_action"
    assert pass_through["selection"]["semantic_value"] == "pass_priority"
    attackers = script[6]
    assert attackers["actor"] == "P1" and attackers["turn"] == 1
    assert attackers["selection"]["selector_kind"] == "attacker_assignment"
    assert attackers["selection"]["semantic_value"] == {}
    cleanup = script[7]
    assert cleanup["phase"] == "CLEANUP" and cleanup["turn"] == 1
    assert cleanup["selection"]["selector_kind"] == "card_identity_multiset"
    assert cleanup["selection"]["semantic_value"] == {"Mountain": 1}
    assert cleanup["selection"]["on_multiple_match"] == "SAME_NAME_OUTCOME_EQUIVALENT_LEAST_ID"
    graveyard = [obj for obj in patch["replace"]["semantic_objects"] if obj["zone"] == "graveyard"]
    assert [obj["produced_by_step"] for obj in graveyard] == ["cleanup-r1-P1"]

    # The obligation keys are the base record's, key for key.
    base = _base_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    assert resolver.obligation_digest(_overlay(base, patch)) == base["obligation_digest"]

    # The authority pointer names the current (1.0.27) contract -- asserted by
    # the 1.0.27 test -- while the corrected NEGATIVE class and denominator are
    # still the 1.0.26 ones.
    authority = _json(AUTHORITY_PATH)["full107"]
    assert authority["changed_fixture_ids"].count(NEGATIVE_PARENT_CLASS_FALLBACK) == 1
    # 1.0.30 re-opens this record again for the declared obligation pass-through,
    # so the current evidence class is the 1.0.30 one; the 1.0.26 class is
    # preserved in the current patch lineage.
    assert authority["evidence_survival"][NEGATIVE_PARENT_CLASS_FALLBACK] == (
        "REQUALIFICATION_REQUIRED_FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
    )
    assert authority["denominator_count"] == 107

    effective = resolver.effective_record(NEGATIVE_PARENT_CLASS_FALLBACK)
    assert resolver.obligation_digest(effective) == base["obligation_digest"]
    # The 1.0.30 obligation pass-through is appended after the record's own
    # steps; the 1.0.26 history order is otherwise byte for byte preserved.
    effective_script = [
        step
        for step in effective["decision_script"]
        if not str(step.get("causal_step_id") or "").startswith("priority-pass-obligation-")
    ]
    assert [step["decision_family"] for step in effective_script] == [
        "starting_player",
        "mulligan",
        "mulligan",
        "mulligan",
        "mulligan",
        "priority_pass_through",
        "declare_attackers",
        "cleanup_discard",
    ]
    from commander_lab.qualification.current_boundary.materialization import (
        load_effective_materialization,
    )

    materialization = load_effective_materialization(REPO_ROOT)
    assert materialization.receipt()["provider_denominator_count"] == 107
    assert NEGATIVE_PARENT_CLASS_FALLBACK in materialization.receipt()["changed_fixture_ids"]

    # The current ledger entry names the 1.0.30 declaration erratum, which
    # supersedes the 1.0.26 entry; the 1.0.26 class and its produced-step
    # changes are preserved in the frozen 1.0.26 patch (asserted above).
    (ledger_entry,) = [
        entry
        for entry in _json(LEDGER_PATH)["records"]
        if entry["fixture_id"] == NEGATIVE_PARENT_CLASS_FALLBACK
    ]
    assert ledger_entry["correction_class"] == "FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
    assert ledger_entry["denominator_effect"] == "NONE"
    assert ledger_entry["successor_contract"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_30.json")
    assert {
        change["change"]
        for change in patch["append_native_procedure"][-1]["details"]["field_changes"]
    } >= {
        "decision_script +4 pregame mulligan keep steps (P1-P4)",
        "decision_script +1 priority_pass_through scope (actor ALL)",
        "decision_script +1 declare_attackers step for P1 on turn 1 (empty set)",
        "cleanup_discard step declares phase CLEANUP, turn 1; on_multiple_match "
        "SAME_NAME_OUTCOME_EQUIVALENT_LEAST_ID",
        "graveyard Mountain declares produced_by_step cleanup-r1-P1",
    }

    # The schema accepts the effective bundle, including the declared history.
    # (1.0.27 keeps NEGATIVE untouched; the current bundle contract id is
    # asserted by the 1.0.27 test.)
    effective_bundle = resolver.load_effective_materialization()
    Draft202012Validator(_json(MATERIALIZATION_SCHEMA_PATH)).validate(effective_bundle)


def test_contract_1_0_26_generator_regenerates_byte_identically(tmp_path: Path) -> None:
    """Evidence (a): the 1.0.26 contract and schema are always regenerated from
    the 1.0.25 bytes. After 1.0.27 the historical generator no longer reproduces
    the current pointer/ledger (they name 1.0.27), so those two are asserted only
    to be run-to-run identical and never to have mutated REPO_ROOT; the committed
    1.0.26 contract and schema bytes are exactly the generator's output."""
    root = _temp_repo(tmp_path)
    targets = {
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_26.json": (
            V126_CONTRACT_PATH
        ),
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_26_SUCCESSOR.json": (
            V126_MATERIALIZATION_SCHEMA_PATH
        ),
        "qualification/CURRENT_PRE_FREEZE_CONTRACT.json": AUTHORITY_PATH,
        "docs/final_prefreeze_evidence_closure_20261001/FIXTURE_ERRATA_LEDGER.json": LEDGER_PATH,
    }
    before = {relative: target.read_bytes() for relative, target in targets.items()}
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_26), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    first = {relative: (root / relative).read_bytes() for relative in targets}
    for relative in (
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_26.json",
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_26_SUCCESSOR.json",
    ):
        assert first[relative] == before[relative], relative
    checked = list(targets.items())
    assert checked, "nothing was checked: targets.items() is empty"
    for relative, target in checked:
        assert target.read_bytes() == before[relative], f"REPO_ROOT was mutated: {relative}"
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_26), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    checked_2 = list(targets)
    assert checked_2, "nothing was checked: targets is empty"
    for relative in checked_2:
        assert (root / relative).read_bytes() == first[relative]


# --------------------------------------------------------------------------- #
# Contract 1.0.27: the turn-1 arrival pre-checkpoint history declarations
# erratum for WS05-MP-TURN-5, WS05-MP-BLOCK-4 and MICRO_REPLACEMENT
# (#626 Coordinator ruling, 2026-10-08; refs #592)
# --------------------------------------------------------------------------- #

GENERATOR_1_0_27 = (
    REPO_ROOT / "docs/turn1_history_erratum_1_0_27_20261008/generate_contract_1_0_27.py"
)
CORRECTION_CLASS_1_0_27 = "FIXTURE_DEFECT_CORRECTION_TURN1_ARRIVAL_HISTORY_DECLARATIONS"
TURN1_ARRIVAL_ERRATA_IDS = ["WS05-MP-TURN-5", "WS05-MP-BLOCK-4", "MICRO_REPLACEMENT"]


def test_contract_1_0_27_declares_the_turn1_arrival_history() -> None:
    """1.0.27 (#626 Coordinator ruling): the three turn-1 arrival records declare
    their pre-checkpoint keep and priority history in ``decision_script`` and the
    Lab only transports it: four pregame keeps (CR 103.5) and a priority
    pass-through scope from turn 1's beginning to that row's own declared
    checkpoint (CR 117.3d/305.1). Where the checkpoint follows P1's attack
    declaration (WS05-MP-BLOCK-4, MICRO_REPLACEMENT), that CR 508.1 attack set is
    the record's own ``combat_state`` declaration, not a ``decision_script`` step
    (#632 re-review P2). The obligation keys, the requested state and the 107-row
    denominator are untouched; every other 1.0.26 successor is carried byte for
    byte."""
    # 1.0.27 is now historical: the current pointer names 1.0.28, asserted by
    # the 1.0.28 test; these are the historical 1.0.27 bytes.
    contract = _json(V127_CONTRACT_PATH)
    predecessor = _json(V126_CONTRACT_PATH)
    resolver = _resolver()
    authority = _json(AUTHORITY_PATH)["full107"]

    assert contract["contract_id"] == "commander-lab.full107/1.0.27-successor"
    assert (
        contract["effective_materialization_version"]
        == "commander-lab.semantic-fixture-materialization/1.0.27-successor"
    )
    assert contract["predecessor"]["path"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_26.json")
    assert (
        contract["predecessor"]["sha256"]
        == hashlib.sha256(V126_CONTRACT_PATH.read_bytes()).hexdigest()
    )
    assert contract["predecessor"]["record_count"] == len(predecessor["record_successors"])

    # Every overlay keeps its place and every other patch is carried byte for
    # byte; exactly the three ruled fixtures change.
    assert [p["fixture_id"] for p in contract["record_successors"]] == [
        p["fixture_id"] for p in predecessor["record_successors"]
    ]
    new = {p["fixture_id"]: p for p in contract["record_successors"]}
    old = {p["fixture_id"]: p for p in predecessor["record_successors"]}
    changed = set(TURN1_ARRIVAL_ERRATA_IDS)
    for fixture_id, patch in new.items():
        if fixture_id not in changed:
            assert patch == old[fixture_id], fixture_id
    assert contract["bounded_secondary_records"] == predecessor["bounded_secondary_records"]

    checkpoints = {
        "WS05-MP-TURN-5": {"turn": 1, "phase": "precombat_main", "step": "main"},
        "WS05-MP-BLOCK-4": {"turn": 1, "phase": "combat", "step": "declare_blockers"},
        "MICRO_REPLACEMENT": {"turn": 1, "phase": "combat", "step": "declare_blockers"},
    }
    for fixture_id in TURN1_ARRIVAL_ERRATA_IDS:
        patch = new[fixture_id]
        prior = old[fixture_id]
        base = _base_record(fixture_id)
        assert patch["correction_class"] == CORRECTION_CLASS_1_0_27
        assert patch["evidence_survival"] == "REQUALIFICATION_REQUIRED"
        assert patch["predecessor_requested_state_digest"] == base["requested_state_digest"]
        # The requested state is untouched: a decision-script-only erratum.
        assert (
            patch["successor_requested_state_digest"] == prior["successor_requested_state_digest"]
        )
        lineage = patch["superseded_successor_patch"]
        assert lineage["contract"] == "commander-lab.full107/1.0.26-successor"
        assert lineage["correction_class"] == prior["correction_class"]
        assert (
            lineage["patch_sha256"]
            == hashlib.sha256(resolver.canonical_json(prior).encode("utf-8")).hexdigest()
        )
        assert (
            lineage["successor_requested_state_digest"]
            == (prior["successor_requested_state_digest"])
        )
        assert set(prior["replace"]) <= set(patch["replace"])

        script = patch["replace"]["decision_script"]
        prior_script = prior["replace"].get("decision_script") or []
        assert [step["decision_family"] for step in script] == [
            *(["mulligan"] * 4),
            "priority_pass_through",
            *[step["decision_family"] for step in prior_script],
        ]
        assert [step["actor"] for step in script[:4]] == ["P1", "P2", "P3", "P4"]
        for keep in script[:4]:
            selection = keep["selection"]
            assert selection["selector_kind"] == "semantic_action"
            assert selection["semantic_value"] == "keep_opening_hand"
            assert selection["on_zero_match"] == selection["on_multiple_match"] == "FAIL_CLOSED"
        pass_through = script[4]
        assert pass_through["actor"] == "ALL"
        assert pass_through["scope"] == {
            "from": {"turn": 1, "phase": "beginning"},
            "until": checkpoints[fixture_id],
        }
        assert pass_through["selection"]["selector_kind"] == "semantic_action"
        assert pass_through["selection"]["semantic_value"] == "pass_priority"
        assert pass_through["selection"]["on_zero_match"] == "FAIL_CLOSED"
        assert pass_through["selection"]["on_multiple_match"] == "FAIL_CLOSED"
        # The record's own prior steps are carried byte for byte.
        assert script[5:] == prior_script

        # The obligation keys and the requested state are the prior record's.
        record = _overlay(base, patch)
        assert resolver.obligation_digest(record) == base["obligation_digest"]
        effective = resolver.effective_record(fixture_id)
        assert resolver.obligation_digest(effective) == base["obligation_digest"]
        assert (
            resolver.requested_state_digest(effective) == prior["successor_requested_state_digest"]
        )

        # 1.0.30 re-opens every one of these records again for the declared
        # obligation pass-through, so the current authority and ledger entries
        # name the 1.0.30 class; the 1.0.27 class and its own steps are
        # preserved in the frozen 1.0.27 patch (asserted above).
        assert authority["evidence_survival"][fixture_id] == (
            "REQUALIFICATION_REQUIRED_FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
        )
        (ledger_entry,) = [
            entry for entry in _json(LEDGER_PATH)["records"] if entry["fixture_id"] == fixture_id
        ]
        assert (
            ledger_entry["correction_class"] == "FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
        )
        assert ledger_entry["denominator_effect"] == "NONE"
        assert ledger_entry["successor_contract"].endswith(
            "FULL107_SUCCESSOR_CONTRACT_v1_0_30.json"
        )

        # #632 re-review P2: for the rows whose checkpoint follows P1's attack
        # declaration, the attack set is the record's own combat_state
        # declaration; no authority/reason/ledger text may claim the whole
        # pre-checkpoint history lives in decision_script.
        details = patch["append_native_procedure"][-1]["details"]
        if fixture_id in {"WS05-MP-BLOCK-4", "MICRO_REPLACEMENT"}:
            assert "already declared by the record's own combat_state" in details["authority"]
            assert "not by decision_script" in details["authority"]
            assert (
                "with P1's attack declaration before the checkpoint already declared "
                "by the record's own combat_state (CR 508.1)" in details["reason"]
            )
            # The historical wording lives in the frozen 1.0.27 patch now (the
            # current ledger entry names the 1.0.30 declaration erratum).
            frozen_changes = " ".join(
                change.get("reason", "") for change in details.get("field_changes", [])
            )
            assert "combat_state declaration" in frozen_changes
            assert "whole turn-1 pre-checkpoint history in decision_script" not in (
                details["authority"] + details["reason"] + ledger_entry["notes"]
            )
        else:
            assert "combat_state" not in details["authority"]
            assert "in decision_script" in details["reason"]

    # The current authority names the 1.0.30 contract and schema; NEGATIVE keeps
    # the denominator untouched and its current class is the 1.0.30 one (the
    # 1.0.26 class stays in the patch lineage).
    assert authority["successor_contract"].endswith("FULL107_SUCCESSOR_CONTRACT_v1_0_31.json")
    assert authority["effective_materialization_schema"].endswith(
        "SEMANTIC_FIXTURE_SCHEMA_v1_0_31_SUCCESSOR.json"
    )
    assert authority["changed_fixture_ids"].count("WS05-MP-TURN-5") == 1
    assert authority["evidence_survival"][NEGATIVE_PARENT_CLASS_FALLBACK] == (
        "REQUALIFICATION_REQUIRED_FIXTURE_DEFECT_CORRECTION_DECLARED_PASSES_AND_MANA"
    )
    assert authority["denominator_count"] == 107
    for fixture_id in TURN1_ARRIVAL_ERRATA_IDS:
        assert fixture_id in CHANGED_FIXTURE_IDS
    assert len(authority["changed_fixture_ids"]) == len(CHANGED_FIXTURE_IDS)
    assert authority["unchanged_fixture_count"] == 107 - len(DENOMINATOR_CHANGED_FIXTURE_IDS)

    effective_bundle = resolver.load_effective_materialization()
    Draft202012Validator(_json(MATERIALIZATION_SCHEMA_PATH)).validate(effective_bundle)
    assert effective_bundle["contract_id"] == "commander-lab.full107/1.0.31-successor"


def test_contract_1_0_27_generator_regenerates_byte_identically(tmp_path: Path) -> None:
    """Evidence (a): the 1.0.27 contract and schema are always regenerated from
    the 1.0.26 bytes; a fresh run against a disposable copy of the inputs
    reproduces the committed bytes and a second run is byte-identical. After
    1.0.28 the historical generator no longer reproduces the current pointer or
    ledger (they name 1.0.28), so only the contract and schema bytes are
    asserted; REPO_ROOT is never mutated."""
    root = _temp_repo(tmp_path)
    # The 1.0.27 generator reads the authority pointer through the resolver, so
    # the disposable copy must name the historical 1.0.27 contract and its own
    # changed set; the committed pointer now names 1.0.28.
    pointer_path = root / "qualification/CURRENT_PRE_FREEZE_CONTRACT.json"
    pointer = _json(pointer_path)
    v127 = _json(V127_CONTRACT_PATH)
    pointer["full107"]["successor_contract"] = (
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_27.json"
    )
    pointer["full107"]["effective_materialization_schema"] = (
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_27_SUCCESSOR.json"
    )
    pointer["full107"]["changed_fixture_ids"] = [
        patch["fixture_id"] for patch in v127["record_successors"]
    ]
    pointer_path.write_text(json.dumps(pointer, indent=1, ensure_ascii=False) + "\n")
    targets = {
        "qualification/pre-freeze-successor/FULL107_SUCCESSOR_CONTRACT_v1_0_27.json": (
            V127_CONTRACT_PATH
        ),
        "qualification/pre-freeze-successor/SEMANTIC_FIXTURE_SCHEMA_v1_0_27_SUCCESSOR.json": (
            V127_MATERIALIZATION_SCHEMA_PATH
        ),
    }
    before = {relative: target.read_bytes() for relative, target in targets.items()}
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_27), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    first = {relative: (root / relative).read_bytes() for relative in targets}
    checked = list(targets.items())
    assert checked, "nothing was checked: targets.items() is empty"
    for relative, target in checked:
        assert first[relative] == before[relative], relative
        assert target.read_bytes() == before[relative], f"REPO_ROOT was mutated: {relative}"
    subprocess.run(
        [sys.executable, str(GENERATOR_1_0_27), str(root)],
        check=True,
        capture_output=True,
        text=True,
    )
    checked_2 = list(targets)
    assert checked_2, "nothing was checked: targets is empty"
    for relative in checked_2:
        assert (root / relative).read_bytes() == first[relative]
