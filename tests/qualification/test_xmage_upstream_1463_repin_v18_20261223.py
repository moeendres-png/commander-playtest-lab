"""Successor guard for the 2026-12-23 repin to engine 1.4.63 (v18).

The live XMage pin is the head of the fork branch ``claude/project-thread-ufc1x3``
(moeendres-png/mage, Mage PR #84) and of the candidate line: the v17 pin (a1440b8082, engine 1.4.62)
and the other commits of that line, merged with magefree/mage master 1c23f486b8 (1.4.63), plus
twelve Commander cards, the London mulligan order of CR 103.5 and the mana options fix.

GitHub Actions are disabled on the fork, so the native run is local only. NOT_RUN, PENDING or
LOCAL_OBSERVED never counts as PASS. The prior pins stay historical. The Owner-signed Architecture
Freeze stays bound to b479fe74; current_qualification does not move with the pin: it moves only
when PB-03 runs on the Lab main merge commit of this repin, AF11 is re-adjudicated for the new pin
and the epoch is sealed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CURRENT_PIN = "3010ad6d28bd0449e2c07eac9e53bec8a77dbf9f"
CURRENT_TREE = "e4bfc6247e07a53d7fa0869dfacb7270dfd8688d"
PIN_PARENTS = ["eab23ab15252894e23bf4100f23cf0c9f7c9e02b"]
PRIOR_PIN = "a1440b80827a9b14de743eba9e5537693a0ece15"
PRIOR_TREE = "d156cb41ab5006ae27164a865ecc4bfcbb69549b"
PRIOR_LOCK = "qualification/xmage-jace-support-cards-repin-v17-20261222/SUCCESSOR_SOURCE_LOCK.json"
CANDIDATE_LINE_HEAD = "fd304cdfb658ea843f27bbf59832aa33a67f211c"
UPSTREAM_MASTER = "1c23f486b8edb0e3be53dee487a7272298dd2767"
MERGE_COMMIT = "a90c0de694a4fe6ce17d1c091b27f3cbd2999e4d"
FREEZE_PIN = "b479fe74fd1eaf899ff16c6a9203e74a91c0f339"
FREEZE_ARTIFACT_SHA256 = "ebcb7006e4e90237e82a5e27eca5dd260dfc4e9f1cf7aa851de9356740c02f2d"
FREEZE_EPOCH = "qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4"
PRIOR_EPOCH = "qualification/current-boundary-epochs/45231445e357-230cd20b8757"
EPOCH_ROOT = "qualification/current-boundary-epochs"
PRIOR_ENGINE_VERSION = "1.4.62"
ENGINE_VERSION = "1.4.63"
SUCCESSOR_LOCK = "qualification/xmage-upstream-1463-repin-v18-20261223/SUCCESSOR_SOURCE_LOCK.json"

# Consumers that cannot read the manifest (workflow YAML env, Java constants)
# or are the deliberate pin-authority guards. A repin edits only these.
ACTIVE_LITERAL_CONSUMERS = (
    "engine-bridge/src/main/java/org/commanderlab/xmage/XmageProvider.java",
    "engine-bridge/src/test/java/org/commanderlab/xmage/JsonlBridgeTest.java",
    "engine-bridge/src/test/java/org/commanderlab/xmage/XmageCandidateEngineFingerprintTest.java",
    "tests/unit/test_ws_a1r_pin_authority.py",
    "tests/unit/test_ws_arclose_d1_authority_drift.py",
    "tests/unit/test_ws_a1d_docker_pin_authority.py",
    ".github/workflows/external-engine-integration.yml",
    ".github/workflows/meta-qualification.yml",
    ".github/workflows/xmage-full-game-conformance.yml",
    ".github/workflows/xmage-real-4p-smoke.yml",
)


def _live_pin() -> str:
    manifest = json.loads((REPO_ROOT / "config/rules_engines.json").read_text())
    return manifest["primary_engine"]["commit"]


# This file proves the 2026-12-23 repin EVENT. Its current-pin assertions hold only while this
# repin's pin is live; after a later forward repin they are superseded by that repin's successor
# guard and are skipped, never rewritten. Its historical assertions stay active.
superseded_by_later_repin = pytest.mark.skipif(
    _live_pin() != CURRENT_PIN,
    reason="superseded: live XMage pin moved forward (see the next repin's successor guard)",
)


def _manifest() -> dict:
    return json.loads((REPO_ROOT / "config/rules_engines.json").read_text())


def _lock() -> dict:
    return json.loads((REPO_ROOT / SUCCESSOR_LOCK).read_text())


@superseded_by_later_repin
def test_live_pin_is_the_successor_candidate() -> None:
    primary = _manifest()["primary_engine"]
    assert primary["commit"] == CURRENT_PIN
    assert primary["source_archive"].endswith(f"/{CURRENT_PIN}.tar.gz")
    assert primary["provider"] == "xmage"


def test_selection_truth_unchanged() -> None:
    cfg = _manifest()
    assert cfg["provider_decision"] == "XMAGE_SELECTED"
    assert cfg["current_runtime"]["provider_selected"] is True
    assert cfg["current_runtime"]["production_provider"] == "xmage"


@superseded_by_later_repin
def test_successor_lock_binds_the_candidate_and_the_prior_pin() -> None:
    lock = _lock()
    pin = lock["new_live_pin"]
    assert pin["commit"] == CURRENT_PIN
    assert pin["tree"] == CURRENT_TREE
    assert pin["parents"] == PIN_PARENTS
    assert pin["source_archive"] == _manifest()["primary_engine"]["source_archive"]
    assert lock["prior_live_pin"]["commit"] == PRIOR_PIN
    assert lock["prior_live_pin"]["tree"] == PRIOR_TREE
    assert lock["prior_live_pin"]["successor_locks"] == [PRIOR_LOCK]
    lineage = lock["lineage"]
    assert lineage["prior_pin"] == {"commit": PRIOR_PIN, "tree": PRIOR_TREE}
    assert lineage["final_integrated_candidate"]["commit"] == CURRENT_PIN
    assert lineage["final_integrated_candidate"]["tree"] == CURRENT_TREE
    assert lineage["candidate_line_head"]["commit"] == CANDIDATE_LINE_HEAD
    assert lineage["upstream_master"]["commit"] == UPSTREAM_MASTER
    assert lineage["upstream_master"]["version"] == ENGINE_VERSION
    assert lineage["merge_commit"]["commit"] == MERGE_COMMIT
    assert lineage["merge_commit"]["parents"] == [CANDIDATE_LINE_HEAD, UPSTREAM_MASTER]
    assert set(lock["not_a"]) >= {"PRODUCTION_PROVIDER_SELECTION", "ARCHITECTURE_FREEZE"}


def test_prior_lock_stays_historical() -> None:
    prior = json.loads((REPO_ROOT / PRIOR_LOCK).read_text())
    assert prior["new_live_pin"]["commit"] == PRIOR_PIN
    assert prior["new_live_pin"]["tree"] == PRIOR_TREE


def test_owner_go_is_recorded_with_its_scope() -> None:
    go = _lock()["owner_go"]
    assert "2026-12-23" in go["decision"]
    assert "Pushen und Pin umstellen" in go["decision"]
    assert CURRENT_PIN[:10] in go["scope"]
    assert "no history rewrite" in go["scope"]


def test_engine_delta_declares_the_merge_edits_and_the_dependency_change() -> None:
    delta = _lock()["engine_delta"]
    assert delta["commits_after_the_merge"][-1]["commit"] == CURRENT_PIN
    for item in delta["merge_edits"] + delta["post_merge_edits"]:
        if item["blob"] is None:
            assert item["state"] == "deleted", item["path"]
        else:
            assert len(item["blob"]) == 40, item["path"]
    edited = {item["path"] for item in delta["post_merge_edits"]}
    assert "Mage/src/main/java/mage/Mana.java" in edited
    assert "Mage/src/main/java/mage/game/mulligan/LondonMulligan.java" in edited
    assert delta["engine_classes_changed"] is True
    assert delta["dependency_change"] is True
    # No dependency of the provider classpath changes, so AF11's licence inventory only
    # renames the mage jars.
    on_classpath = [change["on_provider_classpath"] for change in delta["dependency_changes"]]
    assert on_classpath and not any(on_classpath)
    assert delta["version_change"]["from"] == PRIOR_ENGINE_VERSION
    assert delta["version_change"]["to"] == ENGINE_VERSION


def test_native_run_is_honest_about_its_credit() -> None:
    native = _lock()["native_qualification"]
    full = native["full_mage_tests"]
    assert full["commit"] == CURRENT_PIN
    assert full["status"] in {"PENDING", "LOCAL_OBSERVED", "COMPLETE"}
    if full["status"] == "COMPLETE":
        # CI credit needs an Actions run with its job on the exact commit.
        assert full["run_id"] and full["job"] and full["job_id"]
    if full["status"] == "LOCAL_OBSERVED":
        assert not {"run_id", "job_id"} & set(full)
        assert full["failures"] == 0 and full["errors"] == 0


def test_local_observations_carry_no_ci_credit() -> None:
    local = _lock()["local_observed"]
    assert local["status"].startswith("LOCAL_OBSERVED")
    assert "no CI-level credit" in local["status"]


def test_lab_bridge_suite_status_is_honest() -> None:
    lock = _lock()
    lab = lock["lab_runtime_qualification"]
    suite = lab["bridge_suite"]
    assert suite["status"] in {"PENDING", "LOCAL_OBSERVED", "COMPLETE"}
    if suite["status"] != "COMPLETE":
        # No Actions run, no CI-level credit: the lock stays PIN_MOVED_LAB_EVIDENCE_PENDING.
        assert lock["status"] == "PIN_MOVED_LAB_EVIDENCE_PENDING"
        assert lab["installed_artifacts_commit"] is None and not lab["installed_artifacts"]
        assert not {"actions_run", "job", "artifact"} & set(suite)
        return
    assert lock["status"] == "EVIDENCE_BOUND"
    assert suite["actions_run"] and suite["job"]
    assert len(suite["artifact"]["zip_sha256"]) == 64
    assert lab["installed_artifacts_commit"] == CURRENT_PIN
    assert suite["failures"] == 0 and suite["errors"] == 0
    assert f"XMAGE_COMMIT={CURRENT_PIN[:8]}" in suite["command"]


@superseded_by_later_repin
def test_engine_version_moves_with_the_pin_everywhere_it_is_declared() -> None:
    declared = {
        "engine-bridge/src/main/java/org/commanderlab/xmage/XmageProvider.java": (
            f'ENGINE_VERSION = "{ENGINE_VERSION}"'
        ),
        "engine-bridge/pom.xml": f"<xmage.version>{ENGINE_VERSION}</xmage.version>",
        "src/commander_lab/qualification/current_boundary/bridge_launcher.py": (
            f'"maven_coordinates": "org.mage:mage:{ENGINE_VERSION}"'
        ),
        "scripts/run_replay_twin_campaign.py": (
            f'XMAGE_MAGE_JAR_NAME = "mage-{ENGINE_VERSION}.jar"'
        ),
    }
    assert len(declared) == 4
    for rel, text in declared.items():
        assert text in (REPO_ROOT / rel).read_text(), rel


@superseded_by_later_repin
def test_signed_freeze_and_current_qualification_do_not_move_with_the_pin() -> None:
    freeze = _manifest()["architecture_freeze"]
    assert freeze["status"] == "CLAIMED"
    assert freeze["engine_commit"] == FREEZE_PIN
    assert freeze["engine_artifact_sha256"] == FREEZE_ARTIFACT_SHA256
    assert freeze["evidence_epoch"] == FREEZE_EPOCH
    # current_qualification lags the live pin until PB-03 on the Lab main merge
    # commit of this repin is sealed and the freeze record is re-assembled.
    current = freeze["current_qualification"]
    assert current["engine_commit"] in (PRIOR_PIN, CURRENT_PIN)
    if current["engine_commit"] == CURRENT_PIN:
        # Moving current_qualification onto the new pin needs a sealed epoch for it.
        epoch = REPO_ROOT / current["evidence_epoch"]
        runtime = json.loads((epoch / "PB03_RUNTIME_EXECUTION.json").read_text())
        assert runtime["candidate_commit"] == CURRENT_PIN
        assert (epoch / "CURRENT_BOUNDARY_SHA256SUMS").is_file()
    else:
        assert current["evidence_epoch"] == PRIOR_EPOCH


def test_current_boundary_requires_requalification() -> None:
    lock = _lock()
    assert lock["current_boundary"]["status"] == "REQUALIFICATION_REQUIRED"
    root = REPO_ROOT / EPOCH_ROOT
    for path in sorted(root.glob("*/PB03_RUNTIME_EXECUTION.json")):
        runtime = json.loads(path.read_text())
        if runtime.get("candidate_commit") != CURRENT_PIN:
            continue
        assert (path.parent / "CURRENT_BOUNDARY_SHA256SUMS").is_file(), path.parent.name
        assert path.parent.name.startswith(runtime["runner_commit"][:12]), path.parent.name


@superseded_by_later_repin
def test_all_active_literal_pin_consumers_migrated() -> None:
    for rel in ACTIVE_LITERAL_CONSUMERS:
        text = (REPO_ROOT / rel).read_text()
        assert CURRENT_PIN in text, rel
        assert PRIOR_PIN not in text, rel


@superseded_by_later_repin
def test_prior_pin_is_named_historical_in_the_authority_note() -> None:
    note = _manifest()["authority_note"]["known_stale_pointers"]
    assert f"Prior canonical xmage pin {PRIOR_PIN}" in note
    assert f"Canonical xmage pin is now {CURRENT_PIN}" in note
    assert SUCCESSOR_LOCK in note
