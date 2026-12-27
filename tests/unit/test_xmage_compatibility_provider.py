from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from commander_lab.qualification.current_boundary.bridge_launcher import canonical_xmage_engine_pin

XMAGE_REPOSITORY = "https://github.com/moeendres-png/mage.git"
XMAGE_ACTIONS_REPOSITORY = "moeendres-png/mage"
# G1: the live pin is read from config/rules_engines.json, never restated here.
XMAGE_COMMIT = canonical_xmage_engine_pin()


def _derived_missing(repo_root: Path) -> tuple[list[str], list[str]]:
    """The engine and launched-runtime missing lists the signed Freeze epoch derives (#662).

    The derivation is bound to a sealed epoch and the engine commit that epoch is
    about, not to the moving live pin. After a repin that has no PB-03 epoch yet the
    live pin has no sealed epoch at all and ``derive()`` must refuse rather than
    borrow the previous pin's evidence, so the manifest's derived lists are checked
    against the epoch the Owner actually signed them against.
    """
    path = repo_root / "scripts" / "derive_rules_engines_capabilities.py"
    spec = importlib.util.spec_from_file_location("derive_rules_engines_capabilities", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = json.loads((repo_root / "config" / "rules_engines.json").read_text(encoding="utf-8"))
    freeze = config["architecture_freeze"]
    _, engine, runtime = module.derive(
        repo_root / freeze["evidence_epoch"], freeze["engine_commit"]
    )
    return list(engine), list(runtime)


def test_current_xmage_runtime_truth_is_pinned_and_derived(repo_root: Path) -> None:
    config = json.loads((repo_root / "config/rules_engines.json").read_text(encoding="utf-8"))
    primary = config["primary_engine"]
    runtime = config["current_runtime"]

    assert primary["repository"] == XMAGE_REPOSITORY
    assert primary["commit"] == XMAGE_COMMIT
    assert primary["real_execution"] is True
    assert primary["status"] == "FULL_GAME_LANE_PRODUCTION_PROVIDER"
    # The B4-D surfaces stay validated history; the production runtime is the full-game lane.
    assert {
        "game_state_observation",
        "priority_visible",
        "stack_visible",
        "monotonic_state_observation_offset",
        "bounded_current_priority_legal_action_enumeration",
        "bounded_priority_pass_submission",
        "bounded_targetless_nonmodal_action_submission",
        "stale_decision_action_rejection",
        "real_rograkh_commander_cast_to_stack",
        "event_log_supported",
        "monotonic_event_offset",
        "action_decision_event_linkage",
        "pre_post_state_hashes",
        "game_shutdown_supported",
        "repeated_game_lifecycle_cleanup",
    }.issubset(primary["validated_capabilities"])

    assert config["provider_decision"] == "XMAGE_SELECTED"
    assert config["production_bridge"] == "xmage_full_game_lane_bridge"
    assert runtime["provider_selected"] is True
    assert runtime["production_provider"] == "xmage"
    assert runtime["xmage_status"] == "FULL_GAME_LANE_PRODUCTION_RUNTIME"
    # #662: derived from the newest sealed epoch by the freeze-record assembler,
    # never pinned by hand (tests/unit/test_rules_engines_capability_derivation.py).
    # Since D5 the launched runtime is the production lane, so both lists are that
    # lane's truth. production_ready holds only while both derive empty.
    engine_missing, runtime_missing = _derived_missing(repo_root)
    assert primary["missing_required_capabilities"] == engine_missing == []
    assert runtime["required_missing_capabilities"] == runtime_missing == []
    assert primary["production_ready"] is True


def test_current_bootstraps_use_compatibility_candidate(repo_root: Path) -> None:
    windows = (repo_root / "scripts/bootstrap_engine_windows.ps1").read_text(encoding="utf-8")
    linux = (repo_root / "scripts/bootstrap_engine_linux.sh").read_text(encoding="utf-8")

    # G1: both bootstraps resolve the XMage pin from the manifest; neither may
    # restate it (an explicit COMMANDER_LAB_XMAGE_* override stays possible).
    for text in (windows, linux):
        assert "docker_resolve_engine_pin.py" in text
        assert "--provider xmage" in text
        assert "COMMANDER_LAB_XMAGE_COMMIT" in text
        assert XMAGE_COMMIT not in text
        assert XMAGE_REPOSITORY not in text


def test_current_external_workflow_uses_compatibility_candidate(repo_root: Path) -> None:
    workflow = (repo_root / ".github/workflows/external-engine-integration.yml").read_text(
        encoding="utf-8"
    )

    assert f"repository: {XMAGE_ACTIONS_REPOSITORY}" in workflow
    assert "scripts/docker_resolve_engine_pin.py --provider xmage" in workflow
    assert XMAGE_COMMIT not in workflow
    assert "git describe --tags --always" in workflow
    assert "engine-bridge/pom.xml" in workflow
    assert "scripts/run_external_b3_regression.py" in workflow
    assert "scripts/run_external_b4a_regression.py" in workflow
    assert "scripts/run_external_b4b_regression.py" in workflow
    assert "scripts/run_external_b4c_regression.py" in workflow
    assert "scripts/run_external_b4d_regression.py" in workflow


def test_b4d_bridge_is_present_and_runtime_selection_is_derived(repo_root: Path) -> None:
    bridge_root = repo_root / "engine-bridge"

    assert (bridge_root / "pom.xml").is_file()
    assert (bridge_root / "src/main/java/org/commanderlab/xmage/Main.java").is_file()
    assert (bridge_root / "src/main/java/org/commanderlab/xmage/JsonlBridge.java").is_file()
    assert (bridge_root / "src/main/java/org/commanderlab/xmage/XmageProvider.java").is_file()
    assert (bridge_root / "src/main/java/org/commanderlab/xmage/XmageGameManager.java").is_file()
    assert (bridge_root / "src/main/java/org/commanderlab/xmage/XmageAuditEventLog.java").is_file()
    assert (bridge_root / "src/main/java/org/commanderlab/xmage/XmageBridgePlayer.java").is_file()

    workflow = (repo_root / ".github/workflows/external-engine-integration.yml").read_text(
        encoding="utf-8"
    )
    engine_action = (repo_root / ".github/actions/pinned-xmage-engine/action.yml").read_text(
        encoding="utf-8"
    )
    conformance = (repo_root / ".github/workflows/xmage-full-game-conformance.yml").read_text(
        encoding="utf-8"
    )

    # The pinned engine is built from source (cached by the exact checked-out commit),
    # the bridge is compiled and packaged here, and the bridge test suite runs in the
    # conformance workflow, which also triggers on every bridge or pin change.
    assert "uses: ./.github/actions/pinned-xmage-engine" in workflow
    assert "-DskipTests install" in engine_action
    assert 'full="$(git rev-parse HEAD)"' in engine_action
    assert "xmage-engine-${{ steps.resolve.outputs.commit }}" in engine_action
    assert "working-directory: engine-bridge" in workflow
    assert "-DskipTests test-compile package" in workflow
    assert "uses: ./.github/actions/pinned-xmage-engine" in conformance
    assert "mvn -B -ntp verify" in conformance
    assert '"engine-bridge/**"' in conformance
    assert '"config/rules_engines.json"' in conformance

    windows = (repo_root / "scripts/bootstrap_engine_windows.ps1").read_text(encoding="utf-8")
    linux = (repo_root / "scripts/bootstrap_engine_linux.sh").read_text(encoding="utf-8")

    assert "-DskipTests install" in windows
    assert "-DskipTests install" in linux

    config = json.loads((repo_root / "config/rules_engines.json").read_text(encoding="utf-8"))

    assert config["provider_decision"] == "XMAGE_SELECTED"
    assert config["production_bridge"] == "xmage_full_game_lane_bridge"
    assert config["primary_engine"]["production_ready"] is True
    assert config["primary_engine"]["real_execution"] is True
    assert config["current_runtime"]["provider_selected"] is True
    assert config["current_runtime"]["production_provider"] == "xmage"
    engine_missing, runtime_missing = _derived_missing(repo_root)
    assert config["primary_engine"]["missing_required_capabilities"] == engine_missing
    # engine-verify launches the full-game lane: H4 requires it healthy exactly when
    # the derived runtime list is empty, and degraded otherwise.
    assert config["current_runtime"]["required_missing_capabilities"] == runtime_missing
    assert runtime_missing == []
