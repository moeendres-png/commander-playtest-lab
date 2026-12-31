"""Successor guard for the 2026-12-31 repin (v25).

The live XMage pin is the merge commit of Mage PR #96 (moeendres-png/mage) and head of the candidate
line: the v24 pin (31e529117a, engine 1.4.63) plus Mage PR #94 (agent rules alignment), PR #95
(Word of Command leaving controller, Species 8472 LKI source controller,
CardUtil.takeControlUnderPlayerStart in-game guards, Spell.resolve reset, and tests) and PR #96
(agent documentation). No fork build file and no new card changes; the engine version stays 1.4.63.
The PR also bundles Dependabot PR #2653 (Lab engine-bridge/pom.xml maven-surefire-plugin
3.6.1 -> 3.7.0) and carries the E29.2 single-seal AF11 adjudication for dd51327e3c.

GitHub Actions are disabled on the fork: the native suites ran locally.
NOT_RUN, PENDING or LOCAL_OBSERVED never counts as PASS. The prior pins stay historical. The
Owner-signed Architecture Freeze stays bound to b479fe74; current_qualification does not move with
the pin: it moves only when PB-03 runs on the Lab main merge commit of this repin and the single
seal PR seals the new epoch.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CURRENT_PIN = "dd51327e3caba10e15933c2133d4272113073a39"
CURRENT_TREE = "e2a9bb3bc71b791affaf322a490310e3ed44c333"
PIN_PARENTS = [
    "46c9f3b0a8c91de897959378ebcefdd623ebc9aa",
    "696dabf138a480bfab2bad696530d0fa48234421",
]
PRIOR_PIN = "31e529117ac48124f62da7612f48dda6cea7db75"
PRIOR_TREE = "62f7bc95d484f286c4df89892d0e940d11d26579"
PRIOR_LOCK = "qualification/xmage-new-cards-repin-v24-20261230/SUCCESSOR_SOURCE_LOCK.json"
FREEZE_PIN = "b479fe74fd1eaf899ff16c6a9203e74a91c0f339"
FREEZE_ARTIFACT_SHA256 = "ebcb7006e4e90237e82a5e27eca5dd260dfc4e9f1cf7aa851de9356740c02f2d"
FREEZE_EPOCH = "qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4"
PRIOR_EPOCH = "qualification/current-boundary-epochs/041a7ae62a09-21fff020e904"
EPOCH_ROOT = "qualification/current-boundary-epochs"
ENGINE_VERSION = "1.4.63"
SUCCESSOR_LOCK = "qualification/xmage-repin-v25-20261231/SUCCESSOR_SOURCE_LOCK.json"
AF11_RECORD = (
    "qualification/af11-xmage-only-topology-20261231-v25/AF11_COORDINATOR_ADJUDICATION.json"
)
CORE_FILES = 4
ACTIVE_LITERAL_CONSUMERS = (
    "engine-bridge/src/main/java/org/commanderlab/xmage/XmageProvider.java",
    "engine-bridge/src/test/java/org/commanderlab/xmage/JsonlBridgeTest.java",
    "engine-bridge/src/test/java/org/commanderlab/xmage/XmageCandidateEngineFingerprintTest.java",
    "tests/unit/test_ws_a1r_pin_authority.py",
    "tests/unit/test_ws_arclose_d1_authority_drift.py",
    "tests/unit/test_ws_a1d_docker_pin_authority.py",
)


def _live_pin() -> str:
    manifest = json.loads((REPO_ROOT / "config/rules_engines.json").read_text())
    return manifest["primary_engine"]["commit"]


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
    assert set(lock["not_a"]) >= {"PRODUCTION_PROVIDER_SELECTION", "ARCHITECTURE_FREEZE"}


def test_prior_lock_stays_historical() -> None:
    prior = json.loads((REPO_ROOT / PRIOR_LOCK).read_text())
    assert prior["new_live_pin"]["commit"] == PRIOR_PIN
    assert prior["new_live_pin"]["tree"] == PRIOR_TREE


def test_owner_go_is_recorded_with_its_scope() -> None:
    go = _lock()["owner_go"]
    assert "E28" in go["decision"]
    assert "E29.2" in go["decision"]
    assert "PASS" in go["condition"]
    assert CURRENT_PIN[:10] in go["scope"]
    assert "no history rewrite" in go["scope"]


def test_engine_delta_names_its_commits_and_no_dependency_change() -> None:
    delta = _lock()["engine_delta"]
    commits = [item["commit"] for item in delta["commits"]]
    assert commits[-1] == CURRENT_PIN and PIN_PARENTS[0] in commits and PIN_PARENTS[1] in commits
    assert delta["commit_count"] == len(commits) == 8
    paths = {item["path"] for item in delta["post_pin_edits"]}
    assert len(paths) == delta["files_changed"] == 13
    assert sum(path.startswith("Mage/") for path in paths) == CORE_FILES
    assert all(len(item["blob"]) == 40 for item in delta["post_pin_edits"])
    assert delta["engine_classes_changed"] is True
    assert delta["dependency_change"] is False
    assert delta["build_files_changed"] == []
    assert delta["version_change"]["from"] == delta["version_change"]["to"] == ENGINE_VERSION


def test_native_run_is_honest_about_its_credit() -> None:
    native = _lock()["native_qualification"]
    full = native["full_mage_tests"]
    assert full["commit"] == CURRENT_PIN
    assert full["status"] in {"PENDING", "LOCAL_OBSERVED", "COMPLETE"}
    if full["status"] == "COMPLETE":
        assert full["run_id"] and full["job"] and full["job_id"]
    if full["status"] == "LOCAL_OBSERVED":
        assert not {"run_id", "job_id"} & set(full)
        assert full["failures"] == 0 and full["errors"] == 0


def test_lab_bridge_suite_status_is_honest() -> None:
    lock = _lock()
    lab = lock["lab_runtime_qualification"]
    suite = lab["bridge_suite"]
    assert suite["status"] in {"PENDING", "LOCAL_OBSERVED", "COMPLETE"}
    if suite["status"] != "COMPLETE":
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
def test_engine_version_does_not_move_with_this_pin() -> None:
    provider = (
        REPO_ROOT / "engine-bridge/src/main/java/org/commanderlab/xmage/XmageProvider.java"
    ).read_text()
    assert f'ENGINE_VERSION = "{ENGINE_VERSION}"' in provider
    pom = (REPO_ROOT / "engine-bridge/pom.xml").read_text()
    assert f"<xmage.version>{ENGINE_VERSION}</xmage.version>" in pom


@superseded_by_later_repin
def test_signed_freeze_and_current_qualification_do_not_move_with_the_pin() -> None:
    freeze = _manifest()["architecture_freeze"]
    assert freeze["status"] == "CLAIMED"
    assert freeze["engine_commit"] == FREEZE_PIN
    assert freeze["engine_artifact_sha256"] == FREEZE_ARTIFACT_SHA256
    assert freeze["evidence_epoch"] == FREEZE_EPOCH
    current = freeze["current_qualification"]
    assert current["engine_commit"] in (PRIOR_PIN, CURRENT_PIN)
    if current["engine_commit"] == CURRENT_PIN:
        epoch = REPO_ROOT / current["evidence_epoch"]
        runtime = json.loads((epoch / "PB03_RUNTIME_EXECUTION.json").read_text())
        assert runtime["candidate_commit"] == CURRENT_PIN
        assert (epoch / "CURRENT_BOUNDARY_SHA256SUMS").is_file()
    else:
        assert current["evidence_epoch"] == PRIOR_EPOCH


def test_current_boundary_requires_requalification_and_binds_e292_af11() -> None:
    lock = _lock()
    assert lock["current_boundary"]["status"] == "REQUALIFICATION_REQUIRED"
    assert lock["current_boundary"]["af11_adjudication"] == AF11_RECORD
    af11 = json.loads((REPO_ROOT / AF11_RECORD).read_text())
    assert af11["integration_topology"]["engine_commit"] == CURRENT_PIN
    assert af11["owner_selection"]["effective_epoch"] == FREEZE_EPOCH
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
