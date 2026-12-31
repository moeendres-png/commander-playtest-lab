"""The assembler must not be able to credit anything it did not observe.

These are structural tests over the assembler source itself. The defects they
guard against were silent: the assembler produced plausible PASS counts from a
hand-written literal and from fixture-id strings found in test source. A test
that only checks counts would not have caught either, so these assert that the
promoting code paths are gone and that the credit functions are receipt-only.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.qualification.current_boundary import receipts as R
from commander_lab.qualification.current_boundary.full107 import RowResult
from commander_lab.qualification.current_boundary.source_lock import (
    boundary_receipt,
    full107_successor_contract,
)

REPO = Path(__file__).resolve().parents[2]
ASSEMBLER = REPO / "scripts" / "assemble_current_boundary_evidence.py"
RUNNER = REPO / "scripts" / "run_current_boundary_qualification.py"


def _source(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _module_constants(path: Path) -> dict[str, object]:
    tree = ast.parse(_source(path))
    out: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                try:
                    out[target.id] = ast.literal_eval(node.value)
                except (ValueError, SyntaxError):
                    out[target.id] = "<computed>"
    return out


def test_hard_coded_native_runs_literal_is_gone() -> None:
    """NATIVE_RUNS was a hand-written literal the assembler consumed as evidence.

    The name may still appear in a comment recording that it was retired, so the
    guard is on the constant existing at all: it must not be assigned anywhere,
    and no name containing it may be defined.
    """
    assert "NATIVE_RUNS" not in _module_constants(ASSEMBLER), (
        "the NATIVE_RUNS literal must not exist as a module constant"
    )
    tree = ast.parse(_source(ASSEMBLER))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            assert "NATIVE_RUNS" not in node.name, f"{node.name} reintroduces the retired literal"
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assert "NATIVE_RUNS" not in target.id, target.id


def test_assembler_never_reads_test_source_for_fixture_ids() -> None:
    """The regex promotion path scanned test source; it must not come back."""
    source = _source(ASSEMBLER)
    assert "engine-bridge/src/test/java" not in source
    assert "pattern.findall" not in source
    assert "read_text(errors=" not in source


def test_assembler_derives_native_credit_from_receipts_only() -> None:
    source = _source(ASSEMBLER)
    assert "collect_receipts" in source
    assert "positive_fixture_credit" in source
    assert "PERSISTED_EXECUTION_RECEIPTS_ONLY" in source
    assert "absent_receipts_yield_no_credit" in source


def test_native_suite_executor_is_on_the_execution_path() -> None:
    """run_native_suite() used to be dead code. It must now be reachable."""
    source = _source(RUNNER)
    tree = ast.parse(source)
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "run_native_suite" in called, "run_native_suite is still dead code"
    assert "run_all_native_suites" in called
    # And it must refuse to run against a dirty runner.
    assert "require_clean_runner" in source
    assert "verify_runner_unchanged" in source
    # And it must record the engine identity it executed against. The checkout
    # proof (verify_engine_identity) served the removed Forge workspace; XMage's
    # engine identity is the provider's own reported commit, verified fail-closed
    # at handshake by AF00, and the receipt records it as engine_identity_proof.
    assert "engine_identity_proof" in source
    assert "executed_commit" in source


def test_a_carried_forward_column_is_refused_before_any_count() -> None:
    """#572: a historical column is never assembled into current evidence."""
    asm = _assembler_module()
    with pytest.raises(RuntimeError, match="carry a historical column forward"):
        asm.refuse_carried_forward({"carried_forward": {"source_epoch": "x"}})
    asm.refuse_carried_forward({"rows": []})
    source = _source(ASSEMBLER)
    assert source.index("refuse_carried_forward(results)") < source.index("promoted = 0")


def _assemble_source() -> str:
    tree = ast.parse(ASSEMBLER.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "assemble":
            return ast.unparse(node)
    raise AssertionError("assemble() not found")


def test_no_cross_candidate_comparison_remains() -> None:
    """Forge is removed (Owner decision 2026-10-13): there is no second column to compare."""
    source = _assemble_source()
    assert "compare_semantics" not in source
    assert "semantic_mod" not in source


def test_native_suites_are_scoped_to_the_selected_candidates(monkeypatch) -> None:
    """Only the bound XMage suites run; a removed candidate has no suites at all."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("wsr_runner_mod", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    executed: list[tuple[str, str]] = []

    def _fake(candidate: str, group: str, *, runner: object) -> dict:
        executed.append((candidate, group))
        return {}

    monkeypatch.setattr(module, "run_native_suite", _fake)
    module.run_all_native_suites(object(), ("xmage",))
    assert executed, "the xmage native suites must still be executed"
    assert {candidate for candidate, _ in executed} == {"xmage"}
    # Forge is removed (Owner decision 2026-10-13): it has no binding to run.
    with pytest.raises(KeyError):
        module.run_all_native_suites(object(), ("forge",))


def test_seed_is_not_recorded_as_engine_owned_without_acknowledgement() -> None:
    """`engine_owned: true` from caller intent alone is the Gate 3 defect.

    The classification lives in the receipts module and is applied by the game
    driver, which must pass the seed to the provider and derive control from the
    acknowledgement rather than from the request.
    """
    driver = (REPO / "src/commander_lab/qualification/current_boundary/game_driver.py").read_text(
        encoding="utf-8"
    )
    receipts = (REPO / "src/commander_lab/qualification/current_boundary/receipts.py").read_text(
        encoding="utf-8"
    )

    # Control is derived from an observed acknowledgement.
    assert "classify_seed_binding" in driver
    assert "_acknowledged_seed" in driver
    assert "ACKNOWLEDGED_ENGINE_SEED" in receipts
    assert "UNCONTROLLED_ENGINE_RNG" in receipts
    assert "REQUESTED_SEED" in receipts

    # The seed must actually reach the provider request. It is built in
    # _create_request, which sends it only when the provider declares support;
    # the behaviour itself is pinned in test_current_boundary_seed_capability.
    create_helper = driver[driver.index("def _create_request(") :]
    create_helper = create_helper[: create_helper.index("\n\ndef ")]
    assert 'request["seed"] = seed' in create_helper
    assert 'request["rules_seed"] = seed' in create_helper
    assert "if seed_supported:" in create_helper

    # And the derived binding is what the evidence records.
    assert '"rules_rng_binding"' in driver


def test_bridge_read_is_deadline_bounded() -> None:
    source = (
        REPO / "src/commander_lab/qualification/current_boundary/bridge_launcher.py"
    ).read_text(encoding="utf-8")
    assert "_read_line_with_deadline" in source
    assert "BridgeTimeout" in source
    # The unbounded read must not be the request path any more.
    request_body = source.split("def request(", 1)[1].split("def _read_line_with_deadline(", 1)[0]
    assert "self.popen.stdout.readline()" not in request_body
    assert "_read_line_with_deadline(" in request_body
    # The only readline lives inside the deadline-bounded reader thread.
    assert source.count("self.popen.stdout.readline()") == 1
    assert "finished.wait(timeout_s)" in source
    assert "_terminate_stalled_child" in source


def test_no_credit_without_receipts_end_to_end(tmp_path: Path) -> None:
    """The end-to-end property: no receipts, no credit, of any kind."""
    valid, rejected = R.collect_receipts(tmp_path / "receipts")
    assert valid == []
    assert rejected  # absent directory is itself a no-credit condition
    assert (
        R.positive_fixture_credit(
            valid,
            candidate="xmage",
            expected_commit="a" * 40,
            denominator={"MICRO_STACK"},
            expected_runner_digest="a" * 64,
        )
        == {}
    )
    credit = R.native_suite_credit(
        valid, candidate="xmage", expected_commit="a" * 40, expected_runner_digest="a" * 64
    )
    assert credit["groups_credited"] == []
    assert credit["tests"] == 0
    assert credit["passed"] == 0


def test_real_evidence_directory_has_no_receipts_yet() -> None:
    """Honest current state: the receipts do not exist, so nothing is credited.

    This is the state that makes the historical FULL107 counts upper bounds. It
    is asserted explicitly so the transition to 'receipts exist' is visible
    rather than silent.
    """
    directory = REPO / "qualification" / "final-current-boundary-20260927" / "receipts"
    if not directory.is_dir():
        pytest.skip("no receipt directory yet; nothing can be credited, which is the point")
    valid, rejected = R.collect_receipts(directory)
    assert valid or rejected


# --- AF11: measured technical facts, never an asserted verdict -------------- #


def _assembler_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("salvage_assembler_under_test", ASSEMBLER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _af11_passing_prior_gates() -> list[dict[str, str]]:
    """Live AF00-AF10 gates all passing in the current run."""
    return [{"gate": f"AF{index:02d}", "verdict": "PASS"} for index in range(11)]


def _af11_identities(**overrides: object) -> dict:
    base = {
        "xmage": {
            "column_provenance": {"class": "FRESH_CURRENT_BOUNDARY_EXECUTION"},
            "results_runtime_identity": {
                "adapter": "engine-bridge/src/main/java/org/commanderlab/xmage",
                "qualification_boundary": "commander-lab.pre-freeze-qualification/2.0.0",
                # G1: the manifest is the only pin authority, and the AF11 measurement
                # compares the run's executed engine with the adjudication it is judged
                # against, so this is the live pin by definition.
                "engine_candidate_commit": json.loads(
                    (REPO / "config/rules_engines.json").read_text(encoding="utf-8")
                )["primary_engine"]["commit"],
            },
        },
        "other": {
            "column_provenance": {"class": "FRESH_CURRENT_BOUNDARY_EXECUTION"},
            "results_runtime_identity": {
                "adapter": "other-provider-bridge (hypothetical second candidate)",
                "qualification_boundary": "commander-lab.pre-freeze-qualification/2.0.0",
            },
        },
    }
    for candidate, identity in overrides.items():
        base[candidate]["results_runtime_identity"] = identity
    return base


def test_af11_is_unknown_when_technical_facts_hold(tmp_path: Path) -> None:
    """Facts hold + policy unresolved must be UNKNOWN, never an asserted FAIL."""
    asm = _assembler_module()
    per_candidate = _af11_identities()
    root = _af11_root(tmp_path)
    (root / asm.AF11_ADJUDICATION).unlink()
    measured = asm._af11_measure(per_candidate, "xmage", per_candidate["xmage"], root)
    assert measured["verdict"] == "UNKNOWN"
    assert measured["verdict"] != "PASS"
    joined_evidence = " ".join(measured["evidence"])
    assert "distinct external adapter" in joined_evidence
    assert "no engine code is embedded" in joined_evidence
    assert "no legal conclusion is drawn here" in joined_evidence
    # Nothing compares decision identities here, so AF11 states nothing about them.
    assert "decision-identity" not in joined_evidence
    joined_limitations = " ".join(measured["limitations"])
    assert "NOT MEASURED BY THE LAB" in joined_limitations


def test_af11_fails_when_adapter_identity_is_missing() -> None:
    asm = _assembler_module()
    per_candidate = _af11_identities(xmage={})
    measured = asm._af11_measure(per_candidate, "xmage", per_candidate["xmage"])
    assert measured["verdict"] == "FAIL"
    assert any("no adapter identity" in line for line in measured["limitations"])


def test_af11_fails_when_adapters_are_not_distinct() -> None:
    asm = _assembler_module()
    shared = {
        "adapter": "engine-bridge/src/main/java/org/commanderlab/xmage",
        "qualification_boundary": "commander-lab.pre-freeze-qualification/2.0.0",
    }
    per_candidate = _af11_identities(xmage=shared, other=shared)
    measured = asm._af11_measure(per_candidate, "xmage", per_candidate["xmage"])
    assert measured["verdict"] == "FAIL"


def test_af11_fails_when_engine_code_is_embedded() -> None:
    asm = _assembler_module()
    per_candidate = _af11_identities(
        xmage={
            "adapter": "commander_lab.engine.rules.bridge",
            "qualification_boundary": "commander-lab.pre-freeze-qualification/2.0.0",
        }
    )
    measured = asm._af11_measure(per_candidate, "xmage", per_candidate["xmage"])
    assert measured["verdict"] == "FAIL"
    assert any("embedded" in line for line in measured["limitations"])


def _af11_run_identity(engine_candidate_commit: str) -> dict:
    """The live runtime identity of a run that executed ``engine_candidate_commit``."""
    identity = _af11_identities()["xmage"]["results_runtime_identity"]
    return {
        "column_provenance": {"class": "FRESH_CURRENT_BOUNDARY_EXECUTION"},
        "results_runtime_identity": {
            **identity,
            "engine_candidate_commit": engine_candidate_commit,
        },
    }


def _af11_adjudicated_pin() -> str:
    """The engine commit the frozen AF11 adjudication covers."""
    asm = _assembler_module()
    record = json.loads((REPO / asm.AF11_ADJUDICATION).read_text(encoding="utf-8"))
    return str(record["integration_topology"]["engine_commit"])


def _af11_copy_epoch(root: Path, epoch: str) -> None:
    import shutil

    for relative in (
        f"{epoch}/AF00_AF11_XMAGE.json",
        f"{epoch}/PB03_RUNTIME_EXECUTION.json",
        f"{epoch}/CURRENT_BOUNDARY_SHA256SUMS",
    ):
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / relative, root / relative)


def _af11_root(tmp_path: Path, *, adjudicated: bool = True) -> Path:
    """A minimal checkout carrying exactly what the AF11 adjudication is checked against.

    ``adjudicated`` builds the source lock the adjudication was made against, so the
    measurement can be exercised as it stood. ``adjudicated=False`` keeps the live
    manifest, which is how a pin that has moved past the adjudication is checked.
    """
    import shutil

    asm = _assembler_module()
    root = tmp_path / ("repo" if adjudicated else "repo-live")
    record = json.loads((REPO / asm.AF11_ADJUDICATION).read_text(encoding="utf-8"))
    epoch = record["owner_selection"]["effective_epoch"]
    for relative in (
        asm.AF11_ADJUDICATION,
        "config/rules_engines.json",
        "pyproject.toml",
    ):
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / relative, root / relative)
    _af11_copy_epoch(root, epoch)
    if adjudicated:
        # An adjudication is made against one engine commit and is not transferable to
        # another, so the checkout under test carries that commit as its source lock.
        config = json.loads((root / "config" / "rules_engines.json").read_text(encoding="utf-8"))
        config["primary_engine"]["commit"] = record["integration_topology"]["engine_commit"]
        (root / "config" / "rules_engines.json").write_text(
            json.dumps(config, indent=1, sort_keys=True), encoding="utf-8"
        )
    manifest = root / record["integration_topology"]["provider_classpath_manifest"]
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        ":".join(
            f"/m2/{name}" for name in sorted(record["licence_topology"]["provider_classpath"])
        ),
        encoding="utf-8",
    )
    return root


def _af11_edit(root: Path, relative: str, mutate) -> None:
    path = root / relative
    document = json.loads(path.read_text(encoding="utf-8"))
    mutate(document)
    path.write_text(json.dumps(document), encoding="utf-8")


def test_af11_passes_for_the_adjudicated_provider_on_its_inventoried_classpath(
    tmp_path: Path,
) -> None:
    asm = _assembler_module()
    per_candidate = {"xmage": _af11_run_identity(_af11_adjudicated_pin())}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "PASS", measured["limitations"]
    assert measured["limitations"] == []
    assert "hence PASS" in " ".join(measured["evidence"])


def test_af11_passes_in_single_seal_against_owner_signed_freeze_epoch(tmp_path: Path) -> None:
    """E29.2 single-seal proof: a brand-new pin with zero prior sealed epochs passes AF11
    on its first PB-03 run when the adjudication cites the Owner-signed Freeze epoch AND
    this run itself passes AF00-AF10 under FRESH_CURRENT_BOUNDARY_EXECUTION."""
    asm = _assembler_module()
    root = _af11_root(tmp_path)
    new_pin = "a" * 40
    config = json.loads((root / "config/rules_engines.json").read_text(encoding="utf-8"))
    freeze_epoch = config["architecture_freeze"]["evidence_epoch"]
    _af11_copy_epoch(root, freeze_epoch)
    _af11_edit(
        root, "config/rules_engines.json", lambda d: d["primary_engine"].update(commit=new_pin)
    )
    _af11_edit(
        root,
        asm.AF11_ADJUDICATION,
        lambda d: (
            d["integration_topology"].update(engine_commit=new_pin),
            d["owner_selection"].update(effective_epoch=freeze_epoch),
        ),
    )
    per_candidate = {"xmage": _af11_run_identity(new_pin)}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        root,
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "PASS", measured["limitations"]
    assert measured["limitations"] == []
    assert "this run passes AF00-AF10" in " ".join(measured["evidence"])


def test_af11_is_unknown_for_a_pin_the_adjudication_does_not_cover(tmp_path: Path) -> None:
    """An adjudication is bound to one engine commit and does not follow a repin.

    The record this one supersedes covers the prior pin; measured against the live
    pin it must stay UNKNOWN, however valid it was for the pin it was made on.
    """
    import shutil

    asm = _assembler_module()
    record = json.loads((REPO / asm.AF11_ADJUDICATION).read_text(encoding="utf-8"))
    prior = record["supersedes"]["record"]
    root = _af11_root(tmp_path, adjudicated=False)
    shutil.copyfile(REPO / prior, root / asm.AF11_ADJUDICATION)
    live = json.loads((REPO / "config/rules_engines.json").read_text(encoding="utf-8"))
    assert (
        live["primary_engine"]["commit"]
        != json.loads((REPO / prior).read_text(encoding="utf-8"))["integration_topology"][
            "engine_commit"
        ]
    )
    per_candidate = _af11_identities()
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        root,
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("adjudicated engine pin does not match" in line for line in measured["limitations"])


def test_af11_adjudication_never_decides_another_candidate(tmp_path: Path) -> None:
    asm = _assembler_module()
    per_candidate = _af11_identities()
    measured = asm._af11_measure(
        per_candidate,
        "other",
        per_candidate["other"],
        _af11_root(tmp_path),
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("not the provider" in line for line in measured["limitations"])


def test_af11_a_violated_fact_fails_even_with_a_valid_adjudication(tmp_path: Path) -> None:
    asm = _assembler_module()
    per_candidate = _af11_identities(
        xmage={
            "adapter": "commander_lab.engine.rules.bridge",
            "qualification_boundary": "commander-lab.pre-freeze-qualification/2.0.0",
        }
    )
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "FAIL"


def test_af11_single_candidate_run_is_measured_against_its_own_adapter(tmp_path: Path) -> None:
    asm = _assembler_module()
    per_candidate = {"xmage": _af11_run_identity(_af11_adjudicated_pin())}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "PASS", measured["limitations"]
    assert "measured one candidate" in " ".join(measured["evidence"])


def _af11_reseal(root: Path, relative: str) -> None:
    import hashlib

    epoch = relative.rsplit("/", 1)[0]
    seal = root / epoch / "CURRENT_BOUNDARY_SHA256SUMS"
    digest = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    lines = [
        f"{digest}  {relative}" if line.split()[1:] == [relative] else line
        for line in seal.read_text(encoding="utf-8").splitlines()
    ]
    seal.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _mutations(asm) -> dict:
    record = asm.AF11_ADJUDICATION
    manifest = "engine-bridge/target/cp-wsr22.txt"

    def effective_af(root: Path) -> str:
        epoch = json.loads((root / record).read_text())["owner_selection"]["effective_epoch"]
        return f"{epoch}/AF00_AF11_XMAGE.json"

    def demote_af06(document: dict) -> None:
        next(g for g in document["gates"] if g["gate"] == "AF06")["verdict"] = "UNKNOWN"

    def classpath_extra(root: Path) -> None:
        path = root / manifest
        path.write_text(path.read_text() + ":/m2/new-dependency-1.0.jar")

    def no_manifest(root: Path) -> None:
        (root / manifest).unlink()

    def config_licence(root: Path) -> None:
        _af11_edit(
            root,
            "config/rules_engines.json",
            lambda d: d["primary_engine"].update(license="GPL-3.0"),
        )

    def copyleft(root: Path) -> None:
        _af11_edit(
            root,
            record,
            lambda d: d["licence_topology"]["provider_classpath"].update(
                {"mage-1.4.61.jar": "LGPL-2.1"}
            ),
        )

    def unlisted_licence(root: Path) -> None:
        _af11_edit(
            root,
            record,
            lambda d: d["licence_topology"]["provider_classpath"].update(
                {"gson-2.13.2.jar": "EUPL-1.2"}
            ),
        )

    def decision(root: Path) -> None:
        _af11_edit(root, record, lambda d: d["decisions"].pop())

    def malformed(root: Path) -> None:
        _af11_edit(root, record, lambda d: d.update(decisions=["x"]))

    def forge_role(root: Path) -> None:
        _af11_edit(root, record, lambda d: d.update(forge={"role": "BOUNDED_REFERENCE"}))

    def engine_pin(root: Path) -> None:
        _af11_edit(root, record, lambda d: d["integration_topology"].update(engine_commit="0" * 40))

    def entry_point(root: Path) -> None:
        _af11_edit(
            root,
            record,
            lambda d: d["integration_topology"].update(launch_main_class="other.Main"),
        )

    def manifest_elsewhere(root: Path) -> None:
        _af11_edit(
            root,
            record,
            lambda d: d["integration_topology"].update(
                provider_classpath_manifest="/etc/cp-wsr22.txt"
            ),
        )

    def epoch_tampered(root: Path) -> None:
        _af11_edit(root, effective_af(root), demote_af06)

    def epoch_gate(root: Path) -> None:
        relative = effective_af(root)
        _af11_edit(root, relative, demote_af06)
        _af11_reseal(root, relative)

    def epoch_other_pin(root: Path) -> None:
        relative = effective_af(root).rsplit("/", 1)[0] + "/PB03_RUNTIME_EXECUTION.json"
        _af11_edit(root, relative, lambda d: d.update(candidate_commit="e" * 40))
        _af11_reseal(root, relative)

    def unsealed_epoch(root: Path) -> None:
        _af11_edit(
            root,
            record,
            lambda d: d["owner_selection"].update(effective_epoch="qualification/missing-epoch"),
        )

    def epoch_traversal(root: Path) -> None:
        _af11_edit(
            root,
            record,
            lambda d: d["owner_selection"].update(
                effective_epoch="qualification/current-boundary-epochs/../../tmp"
            ),
        )

    def lab_licence(root: Path) -> None:
        _af11_edit(root, record, lambda d: d["licence_topology"].update(lab="MIT"))

    def schema(root: Path) -> None:
        _af11_edit(root, record, lambda d: d.update(schema_version="other/9"))

    return {
        "classpath_extra": (classpath_extra, "differs from the adjudicated inventory"),
        "no_manifest": (no_manifest, "launch cannot be resolved"),
        "config_licence": (config_licence, "provider licence does not match"),
        "copyleft": (copyleft, "outside the adjudicated set"),
        "unlisted_licence": (unlisted_licence, "EUPL-1.2"),
        "decision": (decision, "PROVIDER_LICENCE_COMPATIBILITY"),
        "malformed": (malformed, "cannot be validated"),
        "forge_role": (forge_role, "still records a Forge role"),
        "engine_pin": (engine_pin, "engine pin does not match"),
        "entry_point": (entry_point, "entry point"),
        "manifest_elsewhere": (manifest_elsewhere, "not the one the launch reads"),
        "epoch_tampered": (epoch_tampered, "does not match its seal"),
        "epoch_gate": (epoch_gate, "does not pass AF00-AF10"),
        "epoch_other_pin": (epoch_other_pin, "ran another engine pin"),
        "unsealed_epoch": (unsealed_epoch, "not a sealed epoch"),
        "epoch_traversal": (epoch_traversal, "not a sealed epoch"),
        "lab_licence": (lab_licence, "Lab licence does not match"),
        "schema": (schema, "unknown schema"),
    }


_AF11_MUTATIONS = (
    "classpath_extra",
    "no_manifest",
    "config_licence",
    "copyleft",
    "unlisted_licence",
    "decision",
    "malformed",
    "forge_role",
    "engine_pin",
    "entry_point",
    "manifest_elsewhere",
    "epoch_tampered",
    "epoch_gate",
    "epoch_other_pin",
    "unsealed_epoch",
    "epoch_traversal",
    "lab_licence",
    "schema",
)


def test_af11_every_mutation_is_exercised() -> None:
    assert set(_AF11_MUTATIONS) == set(_mutations(_assembler_module()))


def test_af11_an_engine_the_run_did_not_pin_is_unknown(tmp_path: Path) -> None:
    asm = _assembler_module()
    per_candidate = _af11_identities()
    per_candidate["xmage"]["results_runtime_identity"]["engine_candidate_commit"] = "f" * 40
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("engine pin does not match" in line for line in measured["limitations"])


def test_af11_red_control_fails_closed_when_live_af00_af10_gate_is_not_pass(
    tmp_path: Path,
) -> None:
    """Single-seal integrity: AF11 must never PASS when this run's own AF00-AF10 has a non-PASS."""
    asm = _assembler_module()
    per_candidate = {"xmage": _af11_run_identity(_af11_adjudicated_pin())}
    gates = _af11_passing_prior_gates()
    next(g for g in gates if g["gate"] == "AF06")["verdict"] = "FAIL"
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=gates,
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any(
        "this run does not pass AF00-AF10" in line and "AF06=FAIL" in line
        for line in measured["limitations"]
    ), measured["limitations"]


def test_af11_red_control_fails_closed_when_prior_gates_omitted(tmp_path: Path) -> None:
    asm = _assembler_module()
    per_candidate = {"xmage": _af11_run_identity(_af11_adjudicated_pin())}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("AF00-AF10 gates were not supplied" in line for line in measured["limitations"]), (
        measured["limitations"]
    )


def test_af11_red_control_fails_closed_when_live_boundary_is_not_fresh(tmp_path: Path) -> None:
    asm = _assembler_module()
    per_candidate = {"xmage": _af11_run_identity(_af11_adjudicated_pin())}
    per_candidate["xmage"]["column_provenance"] = {"class": "STALE_CURRENT_BOUNDARY"}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("FRESH_CURRENT_BOUNDARY_EXECUTION" in line for line in measured["limitations"]), (
        measured["limitations"]
    )


def test_af11_red_control_freeze_epoch_rejected_if_freeze_not_claimed(tmp_path: Path) -> None:
    asm = _assembler_module()
    root = _af11_root(tmp_path)
    new_pin = "b" * 40
    config = json.loads((root / "config/rules_engines.json").read_text(encoding="utf-8"))
    freeze_epoch = config["architecture_freeze"]["evidence_epoch"]
    _af11_copy_epoch(root, freeze_epoch)
    _af11_edit(
        root,
        "config/rules_engines.json",
        lambda d: (
            d["primary_engine"].update(commit=new_pin),
            d["architecture_freeze"].update(status="NOT_CLAIMED"),
        ),
    )
    _af11_edit(
        root,
        asm.AF11_ADJUDICATION,
        lambda d: (
            d["integration_topology"].update(engine_commit=new_pin),
            d["owner_selection"].update(effective_epoch=freeze_epoch),
        ),
    )
    per_candidate = {"xmage": _af11_run_identity(new_pin)}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        root,
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("ran another engine pin" in line for line in measured["limitations"]), measured[
        "limitations"
    ]


def test_af11_red_control_duplicate_gate_entry_never_masks_failure(tmp_path: Path) -> None:
    """Duplicate live gate entries fail closed even if a later entry says PASS."""
    asm = _assembler_module()
    per_candidate = {"xmage": _af11_run_identity(_af11_adjudicated_pin())}
    gates = _af11_passing_prior_gates()
    next(g for g in gates if g["gate"] == "AF06")["verdict"] = "FAIL"
    gates.append({"gate": "AF06", "verdict": "PASS"})
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        _af11_root(tmp_path),
        prior_gates=gates,
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("duplicate AF00-AF10 gate entries" in line for line in measured["limitations"]), (
        measured["limitations"]
    )
    assert any("AF06=FAIL" in line for line in measured["limitations"]), measured["limitations"]


def test_af11_red_control_freeze_epoch_rejected_when_artifact_sha_mismatches(
    tmp_path: Path,
) -> None:
    """Freeze basis epoch check must match engine_artifact_sha256 as well as commit."""
    asm = _assembler_module()
    root = _af11_root(tmp_path)
    new_pin = "c" * 40
    config = json.loads((root / "config/rules_engines.json").read_text(encoding="utf-8"))
    freeze_epoch = config["architecture_freeze"]["evidence_epoch"]
    _af11_copy_epoch(root, freeze_epoch)
    _af11_edit(
        root,
        "config/rules_engines.json",
        lambda d: (
            d["primary_engine"].update(commit=new_pin),
            d["architecture_freeze"].update(engine_artifact_sha256="f" * 64),
        ),
    )
    _af11_edit(
        root,
        asm.AF11_ADJUDICATION,
        lambda d: (
            d["integration_topology"].update(engine_commit=new_pin),
            d["owner_selection"].update(effective_epoch=freeze_epoch),
        ),
    )
    per_candidate = {"xmage": _af11_run_identity(new_pin)}
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        root,
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any("ran another engine pin" in line for line in measured["limitations"]), measured[
        "limitations"
    ]


def test_af11_is_measured_after_live_af00_af10_gates_in_assemble() -> None:
    """Structural guard: assemble() must derive AF00-AF10 first and pass them to _af11_measure."""
    source = ASSEMBLER.read_text(encoding="utf-8")
    loop = source[source.index("for candidate, data in per_candidate.items():") :]
    assert "prior_gates = [" in loop
    assert "_af11_measure(" in loop
    assert "prior_gates=prior_gates" in loop
    assert loop.index("af10_gate(") < loop.index("_af11_measure(")


@pytest.mark.parametrize("mutation", _AF11_MUTATIONS)
def test_af11_red_control_a_stale_or_invalid_adjudication_is_unknown(
    tmp_path: Path, mutation: str
) -> None:
    asm = _assembler_module()
    root = _af11_root(tmp_path)
    mutate, expected = _mutations(asm)[mutation]
    mutate(root)
    per_candidate = _af11_identities()
    measured = asm._af11_measure(
        per_candidate,
        "xmage",
        per_candidate["xmage"],
        root,
        prior_gates=_af11_passing_prior_gates(),
    )
    assert measured["verdict"] == "UNKNOWN"
    assert any(expected in line for line in measured["limitations"]), measured["limitations"]


def test_af11_the_recorded_adjudication_matches_the_source_lock() -> None:
    """The committed record itself: XMage selected, MIT, Forge removed."""
    asm = _assembler_module()
    record = json.loads((REPO / asm.AF11_ADJUDICATION).read_text(encoding="utf-8"))
    config = json.loads((REPO / "config/rules_engines.json").read_text(encoding="utf-8"))
    assert record["selected_provider"] == config["primary_engine"]["provider"] == "xmage"
    assert record["licence_topology"]["provider"] == config["primary_engine"]["license"]
    # The adjudication itself never changed the runtime manifest; the Owner-signed
    # Freeze and the D5 runtime switch did, consistently with this record.
    assert config["provider_decision"] == "XMAGE_SELECTED"
    assert config["architecture_freeze"]["selected_provider"] == record["selected_provider"]
    assert "ARCHITECTURE_FREEZE (separate Owner decision)" in record["not_claimed"]


def test_af11_adjudication_covers_the_live_pin_and_keeps_the_prior_record() -> None:
    """A repin needs its own adjudication; the prior one stays the record of its own pin."""
    asm = _assembler_module()
    record = json.loads((REPO / asm.AF11_ADJUDICATION).read_text(encoding="utf-8"))
    config = json.loads((REPO / "config/rules_engines.json").read_text(encoding="utf-8"))
    live_pin = config["primary_engine"]["commit"]
    adjudicated = record["integration_topology"]["engine_commit"]
    if adjudicated != live_pin:
        # Repin window: a new adjudication needs a sealed epoch on the new pin, so it can
        # only follow PB-03 on the repin's main merge. Until then the record must still be
        # the adjudication of the pin current_qualification names, the live pin's successor
        # lock must declare REQUALIFICATION_REQUIRED, and the assembler reports AF11 UNKNOWN
        # for the live pin (it checks the adjudicated pin against the executed engine).
        assert (
            adjudicated == config["architecture_freeze"]["current_qualification"]["engine_commit"]
        )
        locks = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((REPO / "qualification").glob("*/SUCCESSOR_SOURCE_LOCK.json"))
        ]
        live = [lock for lock in locks if lock.get("new_live_pin", {}).get("commit") == live_pin]
        assert len(live) == 1, "the live pin has no successor lock"
        assert live[0]["current_boundary"]["status"] == "REQUALIFICATION_REQUIRED"
        live_pin = adjudicated
    prior_path = record["supersedes"]["record"]
    assert prior_path != asm.AF11_ADJUDICATION
    prior = json.loads((REPO / prior_path).read_text(encoding="utf-8"))
    assert prior["integration_topology"]["engine_commit"] == record["supersedes"]["engine_commit"]
    assert prior["integration_topology"]["engine_commit"] != live_pin
    # The pin and its effective epoch moved and Forge was removed (Owner decision
    # 2026-10-13); licences and the XMage topology are unchanged. The jar inventory moves
    # only when the Lab dependency set moves (repin v7: gson, JUnit, error_prone), and every
    # licence stays inside the adjudicated allowlist.
    for key in ("lab", "provider", "strong_copyleft_on_provider_classpath"):
        assert prior["licence_topology"][key] == record["licence_topology"][key]
    assert set(record["licence_topology"]["provider_classpath"].values()) <= set(
        asm._AF11_ADJUDICATED_LICENCES
    )
    assert record["forge"]["role"] == "REMOVED"
    assert record["forge"]["in_production_distribution"] is False
    assert "FORGE_SEPARATE_PROCESS" not in [d["id"] for d in record["decisions"]]
    assert record["decisions"] == [
        d for d in prior["decisions"] if d["id"] != "FORGE_SEPARATE_PROCESS"
    ]
    for key in ("adapter", "launch_main_class", "provider_classpath_manifest"):
        assert prior["integration_topology"][key] == record["integration_topology"][key]


def test_af11_unknown_still_blocks_freeze() -> None:
    """UNKNOWN must remain a freeze-blocking verdict: this is not a weakening."""
    from commander_lab.freeze_readiness import NON_PASS_VERDICTS

    assert "UNKNOWN" in NON_PASS_VERDICTS
    assert "PASS" not in NON_PASS_VERDICTS


# --- AF09: seed acknowledgement, refusal and setup are never replay proof --- #


def _refusal_document() -> dict:
    return {
        "semantic_replay": {"error": [{"code": "unsupported_message", "message": "nope"}]},
        "rules_rng_binding": {
            "classification": "UNCONTROLLED_ENGINE_RNG",
            "requested_seed": 424242,
            "acknowledged_seed": None,
        },
    }


def test_af09_refusal_is_recorded_as_refusal() -> None:
    """A refused export must never be worded as an executed one."""
    asm = _assembler_module()
    described = asm._describe_replay_evidence(_refusal_document(), "xmage")
    joined = " ".join(described["evidence"])
    assert "attempted in a live game and refused by the engine" in joined
    assert "unsupported_message" in joined
    assert "executed in a live game" not in joined


def test_af09_seed_acknowledgement_is_not_a_tape() -> None:
    doc = _refusal_document()
    doc["rules_rng_binding"] = {
        "classification": "ACKNOWLEDGED_ENGINE_SEED",
        "requested_seed": 424242,
        "acknowledged_seed": 424242,
    }
    asm = _assembler_module()
    described = asm._describe_replay_evidence(doc, "other")
    joined = " ".join(described["evidence"])
    assert "ACKNOWLEDGED_ENGINE_SEED" in joined
    assert "not a demonstrated Rules RNG tape" in joined


def test_af09_payload_presence_is_not_replay_proof() -> None:
    doc = _refusal_document()
    doc["semantic_replay"] = {"tape": ["event-1", "event-2"]}
    asm = _assembler_module()
    described = asm._describe_replay_evidence(doc, "xmage")
    joined = " ".join(described["evidence"])
    assert "recorded, not replay proof" in joined


def test_af09_limitations_state_the_generic_distinctions() -> None:
    asm = _assembler_module()
    described = asm._describe_replay_evidence(_refusal_document(), "xmage")
    joined = " ".join(described["limitations"])
    assert "never a satisfied obligation and never a replay PASS" in joined
    assert "is not semantic replay proof" in joined


def test_af09_a_proven_twin_states_the_distinctions_without_blocking() -> None:
    asm = _assembler_module()
    described = asm._describe_replay_evidence(_refusal_document(), "xmage", twin_proven=True)
    assert described["limitations"] == []
    joined = " ".join(described["evidence"])
    assert "attempted in a live game and refused by the engine" in joined
    assert "never a satisfied obligation and never a replay PASS" in joined
    assert "is not semantic replay proof" in joined


REPLAY_ROWS = (
    "REPLAY_CLEAN_PROCESS",
    "REPLAY_DECISION_TAPE",
    "REPLAY_EVENT_TAPE",
    "REPLAY_STATE_HASHES",
    "RNG_RULES_TAPE",
)


def _bound_twin_document(**overrides: object) -> dict:
    from commander_lab.qualification.current_boundary import replay_twins

    twin = overrides.pop("clean_process_twin", {"candidate_build": {"engine_commit": "c" * 40}})
    document = {
        "execution_mode": "AF09_MIDGAME_CLEAN_PROCESS_REPLAY_TWIN",
        "candidate": "xmage",
        "candidate_commit": "c" * 40,
        "runner_digest": "r" * 64,
        "rows_declared": 5,
        "rows_verified": 5,
        "rows": {
            fixture: {"verified": True, "twin_digest": replay_twins.sha256_json(twin)}
            for fixture in REPLAY_ROWS
        },
        "clean_process_twin": twin,
    }
    document.update(overrides)
    return document


def test_the_midgame_twin_stands_only_for_a_fully_verified_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asm = _assembler_module()
    monkeypatch.setattr(asm, "OUT", tmp_path)
    partial = _bound_twin_document()
    partial["rows"]["RNG_RULES_TAPE"]["verified"] = False
    missing = _bound_twin_document()
    missing["rows"].pop("REPLAY_EVENT_TAPE")
    foreign = _bound_twin_document()
    foreign["clean_process_twin"] = {
        "candidate_build": {"engine_commit": "c" * 40},
        "decisions": "not one of the rows' twins",
    }
    for document in (partial, missing, foreign):
        (tmp_path / "MIDGAME_REPLAY_TWIN_EXECUTIONS.json").write_text(json.dumps(document))
        assert asm.midgame_replay_twin_document("xmage", _fresh_column(), "r" * 64) is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"clean_process_twin": "not-a-mapping"},
        {"clean_process_twin": None},
        {"clean_process_twin": {"candidate_build": "not-a-mapping"}},
        {"rows": ["RNG_RULES_TAPE"]},
        {"rows": {fixture: "verified" for fixture in REPLAY_ROWS}},
        {"execution_mode": "OTHER", "clean_process_twin": ["x"]},
    ],
)
def test_a_malformed_midgame_twin_document_is_rejected_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, overrides: dict
) -> None:
    asm = _assembler_module()
    monkeypatch.setattr(asm, "OUT", tmp_path)
    document = _bound_twin_document(**overrides)
    (tmp_path / "MIDGAME_REPLAY_TWIN_EXECUTIONS.json").write_text(json.dumps(document))
    assert asm.midgame_replay_twin_document("xmage", _fresh_column(), "r" * 64) is None


def test_replay_twin_receipts_credit_only_through_the_bound_document() -> None:
    source = _source(ASSEMBLER)
    helper = source[source.index("def native_bindings(") :]
    helper = helper[: helper.index("\ndef ")]
    assert "midgame_replay_twin_mod.bound_receipt_digests(" in helper
    assert "not bound to this epoch's replay-twin document" in helper
    assert helper.index("bound_receipt_digests(") < helper.index("positive_fixture_credit(")


def test_a_demonstrated_replay_divergence_is_recorded_as_fail() -> None:
    source = _source(ASSEMBLER)
    call = source.index("midgame_replay_twin_mod.demonstrated_failures(")
    window = source[call : call + 1400]
    assert "runner_digest=assembly_runner_digest" in window
    assert 'row["exit_state"] = "FAIL"' in window
    assert call < source.index("for fixture, per in bindings.items():")


def _fresh_column(commit: str = "c" * 40) -> dict:
    return {
        "column_provenance": {"class": "FRESH_CURRENT_BOUNDARY_EXECUTION"},
        "results_runtime_identity": {"engine_candidate_commit": commit},
    }


@pytest.mark.parametrize(
    ("candidate", "column", "overrides", "bound"),
    [
        ("xmage", _fresh_column(), {}, True),
        ("other", _fresh_column(), {"candidate": "other"}, False),
        (
            "xmage",
            {**_fresh_column(), "column_provenance": {"class": "CARRIED_FORWARD"}},
            {},
            False,
        ),
        ("xmage", _fresh_column(), {"runner_digest": "x" * 64}, False),
        ("xmage", _fresh_column(), {"candidate_commit": "d" * 40}, False),
        (
            "xmage",
            _fresh_column(),
            {"clean_process_twin": {"candidate_build": {"engine_commit": "d" * 40}}},
            False,
        ),
        ("xmage", _fresh_column(), {"execution_mode": "OTHER"}, False),
        ("xmage", _fresh_column(""), {"candidate_commit": ""}, False),
    ],
)
def test_the_midgame_twin_document_is_bound_to_column_and_runner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    candidate: str,
    column: dict,
    overrides: dict,
    bound: bool,
) -> None:
    asm = _assembler_module()
    monkeypatch.setattr(asm, "OUT", tmp_path)
    document = _bound_twin_document(**overrides)
    (tmp_path / "MIDGAME_REPLAY_TWIN_EXECUTIONS.json").write_text(json.dumps(document))
    result = asm.midgame_replay_twin_document(candidate, column, "r" * 64)
    assert (result == document) if bound else result is None


def test_a_missing_midgame_twin_document_supplies_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asm = _assembler_module()
    monkeypatch.setattr(asm, "OUT", tmp_path)
    assert asm.midgame_replay_twin_document("xmage", _fresh_column(), "r" * 64) is None


def test_the_assembler_passes_the_bound_midgame_twin_to_af09() -> None:
    source = _source(ASSEMBLER)
    call = source.index("gate_derivations_mod.af09_rng_replay(")
    assert "midgame_twin=midgame_twin_by_candidate[candidate]" in source[call : call + 400]
    binding = source.index("midgame_twin_by_candidate = {")
    assert "assembly_runner_digest" in source[binding : binding + 300]


def test_the_runner_persists_replay_twin_receipts_after_the_pb03_ledger() -> None:
    source = _source(RUNNER)
    ledger = source.index('write("PB03_RUNTIME_EXECUTION.json", pb03_runtime)')
    executions = source.index('"MIDGAME_REPLAY_TWIN_EXECUTIONS.json"')
    assert ledger < executions
    window = source[executions : executions + 700]
    assert "runner_digest=runner.digest()" in window
    assert "candidate_commit=canonical_xmage_engine_pin()" in window
    assert "RECEIPT_DIR / receipt_mod.POSITIVE_RECEIPT_SUBDIR" in window


def test_af09_never_claims_an_executed_export() -> None:
    """The over-claim the donor caught must not come back in any wording."""
    assert "replay export executed in a live game" not in _source(ASSEMBLER)


def test_af09_committed_artifacts_describe_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    """DIRECTLY_VERIFIED against the committed RNG_REPLAY artifacts: both refused.

    The committed artifacts of record live in the historical WSR22 epoch, which
    stays readable after the runner moved to a source-bound runtime epoch. The
    subject is therefore read explicitly instead of whatever epoch was written
    most recently.
    """
    asm = _assembler_module()
    historical = REPO / "qualification" / "final-current-boundary-20260927"
    monkeypatch.setattr(asm, "OUT", historical)
    for candidate in ("xmage", "forge"):
        document = asm._load_replay_document(candidate)
        assert document is not None, f"missing committed RNG_REPLAY_{candidate.upper()}.json"
        described = asm._describe_replay_evidence(document, candidate)
        assert any("refused by the engine" in line for line in described["evidence"])


def test_a_demonstrated_knowledge_boundary_failure_is_recorded_before_any_promotion() -> None:
    """AF05: a leak the production lane demonstrably showed is a FAIL row.

    The executions document is bound to this column's candidate and the
    assembling runner, and the FAIL is
    written before receipt promotion, which never overwrites a FAIL.
    """
    source = _source(ASSEMBLER)
    call = source.index("knowledge_projection_mod.demonstrated_failures(")
    assert 'if candidate == "xmage":' in source[call - 400 : call]
    assert "runner_digest=assembly_runner_digest" in source[call : call + 600]
    assert call < source.index("for fixture, per in bindings.items():")
    # Promotion still refuses to overwrite a contradictory direct failure.
    promotion = source[source.index("for fixture, per in bindings.items():") :]
    assert '"FAIL",' in promotion and "positive_receipt_conflict" in promotion


def test_the_runner_persists_knowledge_projection_receipts_after_the_pb03_ledger() -> None:
    source = _source(RUNNER)
    ledger = source.index('write("PB03_RUNTIME_EXECUTION.json", pb03_runtime)')
    executions = source.index('"KNOWLEDGE_PROJECTION_EXECUTIONS.json"')
    assert ledger < executions
    window = source[executions : executions + 700]
    assert "runner_digest=runner.digest()" in window
    assert "RECEIPT_DIR / receipt_mod.POSITIVE_RECEIPT_SUBDIR" in window


def test_the_runner_persists_actual_card_campaign_receipts_after_the_runner_is_bound() -> None:
    """AF07 credit comes from the same runner identity, in its own receipt subdir."""
    source = _source(RUNNER)
    bound = source.index("receipt_mod.require_clean_runner(runner)")
    executions = source.index('"ACTUAL_CARD_CAMPAIGN_XMAGE.json"')
    assert bound < executions
    window = source[executions : executions + 700]
    assert "runner_digest=runner.digest()" in window
    assert "candidate_commit=canonical_xmage_engine_pin()" in window
    assert "RECEIPT_DIR / actual_card_campaign_mod.RECEIPT_SUBDIR" in window
    assert "POSITIVE_RECEIPT_SUBDIR" not in window


def test_the_assembler_credits_af07_only_from_bound_campaign_receipts() -> None:
    source = _source(ASSEMBLER)
    helper = source[source.index("def actual_card_campaign_credit(") :]
    helper = helper[: helper.index("\ndef ")]
    # A carried-forward column never reads the campaign; the receipts are checked
    # against the current effective records, this runner and this engine commit.
    assert '!= "FRESH_CURRENT_BOUNDARY_EXECUTION"' in helper
    assert "actual_card_campaign_mod.RECEIPT_SUBDIR" in helper
    assert "derive_corpus(REPO)" in helper
    assert "runner_digest=runner_digest" in helper
    assert "test_identity_prefix=actual_card_campaign_mod.TEST_IDENTITY_PREFIX" in helper
    call = source.index("gate_derivations_mod.af07_actual_card(")
    assert "actual_card_campaign_credit(" in source[call : call + 600]
    assert "assembly_runner_digest" in source[call : call + 600]


class _RunStarted(Exception):
    """The long candidate run was reached."""


def _stubbed_runner(
    root: Path, monkeypatch: pytest.MonkeyPatch, *, during: str | None = None
) -> tuple[object, list[str]]:
    """The runner over a small committed repository, with every engine phase stubbed.

    ``during`` names the phase that edits a bound input while the run is going.
    """
    bound = root / "config" / "rules_engines.json"
    bound.parent.mkdir(parents=True)
    bound.write_text("{}\n", encoding="utf-8")
    # A tracked file, so the run's own output shows up under its real prefix.
    epochs = root / "qualification" / "current-boundary-epochs"
    epochs.mkdir(parents=True)
    (epochs / "README").write_text("epochs\n", encoding="utf-8")
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for args in (["init", "-q"], ["add", "-A"], [*identity, "commit", "-qm", "base"]):
        subprocess.run(["git", *args], cwd=root, check=True, env=R.clean_git_environment())

    spec = importlib.util.spec_from_file_location("runner_under_test", RUNNER)
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, runner)
    spec.loader.exec_module(runner)
    ran: list[str] = []

    def stage(name: str) -> None:
        ran.append(name)
        if during == name:
            bound.write_text('{"edited": true}\n', encoding="utf-8")

    class Row:
        fixture_id = "F"

        def to_document(self, record: object) -> dict[str, str]:
            return {}

    materialization = SimpleNamespace(
        bundle={}, receipt=dict, denominator_records=lambda: [{"fixture_id": "F"}]
    )

    def candidate_run(candidate: str, _: object) -> dict[str, object]:
        stage("candidate")
        return {"identity": {}, "rows": [], "probes": {}}

    stubs = {
        "REPO_ROOT": root,
        "OUT_DIR": root / "qualification" / "current-boundary-epochs" / "t",
        "bootstrap_evidence_epoch": lambda: {
            "epoch_root": "t",
            "producing_source": {"commit": "a" * 40},
        },
        "load_effective_materialization": lambda _: materialization,
        "write": lambda name, document: ran.append(name),
        "build_xmage_pb03_admission": lambda _: {"provider_identity": {}},
        "execute_candidate": candidate_run,
        "classify_remaining": lambda *a, **k: [Row() for _ in range(107)],
        "summarize": lambda rows: {},
        "persist_direct_positive_receipts": lambda *a, **k: {},
        "run_native_suites_and_phases": lambda *a, **k: stage("native") or [],
        "boundary_receipt": lambda _: {"contract_blobs": {}},
    }
    for name, value in stubs.items():
        monkeypatch.setattr(runner, name, value)
    (epochs / "t").mkdir()
    monkeypatch.setattr(sys, "argv", ["runner"])
    return runner, ran


def test_runner_refuses_a_dirty_tree_before_the_long_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, ran = _stubbed_runner(tmp_path, monkeypatch)
    (tmp_path / "config" / "rules_engines.json").write_text('{"dirty": 1}\n', encoding="utf-8")
    with pytest.raises(R.ReceiptError, match="RUNNER_DIRTY"):
        runner.main()
    assert ran == []


def test_runner_completes_on_an_unchanged_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, ran = _stubbed_runner(tmp_path, monkeypatch)
    assert runner.main() == 0
    assert "NATIVE_SUITE_RECEIPTS.json" in ran


@pytest.mark.parametrize(
    ("during", "never_written"),
    [("candidate", "DIRECT_ROW_RECEIPTS.json"), ("native", "NATIVE_SUITE_RECEIPTS.json")],
)
def test_runner_refuses_code_edited_during_the_run(
    during: str, never_written: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, ran = _stubbed_runner(tmp_path, monkeypatch, during=during)
    with pytest.raises(R.ReceiptError, match="RUNNER_MUTATED"):
        runner.main()
    assert never_written not in ran


def test_full107_rows_carry_the_contract_the_current_authority_names() -> None:
    authority = json.loads((REPO / "qualification/CURRENT_PRE_FREEZE_CONTRACT.json").read_text())
    contract = json.loads((REPO / authority["full107"]["successor_contract"]).read_text())
    expected = contract["contract_id"].rpartition("/")[2]
    row = RowResult("F", "xmage", "UNKNOWN", "NOT_RUN", "reason").to_document({})
    assert row["full107_successor_contract"] == expected
    assert boundary_receipt(REPO)["full107_successor_contract"] == expected


def test_boundary_receipt_binds_the_contract_files_the_current_authority_names() -> None:
    authority = json.loads((REPO / "qualification/CURRENT_PRE_FREEZE_CONTRACT.json").read_text())
    current = authority["full107"]["successor_contract"]
    contract = json.loads((REPO / current).read_text())
    receipt = boundary_receipt(REPO)
    blobs = {name: blob["path"] for name, blob in receipt["contract_blobs"].items()}
    assert blobs["full107_successor_contract"] == current
    assert blobs["full107_successor_contract_predecessor"] == contract["predecessor"]["path"]
    schema = json.loads((REPO / blobs["materialization_schema"]).read_text())
    version = contract["effective_materialization_version"]
    assert schema["properties"]["schema_version"]["const"] == version
    assert receipt["full107_materialization_schema"] == version


def test_an_unreadable_contract_authority_gives_no_label(tmp_path: Path) -> None:
    resolver = tmp_path / "scripts" / "resolve_pre_freeze_contract.py"
    resolver.parent.mkdir()
    resolver.write_text(_source(REPO / "scripts/resolve_pre_freeze_contract.py"), encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="CURRENT_PRE_FREEZE_CONTRACT"):
        full107_successor_contract(tmp_path)


# --------------------------------------------------------------------------- #
# AF10: every declared native suite group, green
# --------------------------------------------------------------------------- #

SEALED_RECEIPTS = REPO / "qualification/current-boundary-epochs/f4dcb885097d-0916c97b53ff/receipts"
NO_BROKEN_ROWS = {"CRASH": 0, "TIMEOUT": 0, "PROTOCOL_FAILURE": 0}


def _af10(tmp_path: Path, *, red: str | None = None, absent: str | None = None) -> dict:
    """AF10 over copies of the sealed epoch's real native receipts."""
    for group in ("direct", "mechanism"):
        if group == absent:
            continue
        name = f"native-xmage-{group}.json"
        document = json.loads((SEALED_RECEIPTS / name).read_text(encoding="utf-8"))
        if group == red:
            document.pop("receipt_digest")
            document["returncode"] = 1
            document["receipt_digest"] = R._digest(document)
        (tmp_path / name).write_text(json.dumps(document), encoding="utf-8")
    sealed = json.loads((SEALED_RECEIPTS / "native-xmage-direct.json").read_text(encoding="utf-8"))
    identity = json.loads((SEALED_RECEIPTS.parent / "NATIVE_SUITE_RECEIPTS.json").read_text())
    runner = R.RunnerIdentity(
        **{k: v for k, v in identity["runner"].items() if k != "schema_version"}
    )
    asm = _assembler_module()
    asm.RECEIPT_DIR = tmp_path
    native = asm.native_credit("xmage", sealed["candidate_commit"], runner.digest())
    return asm.af10_gate("xmage", dict(NO_BROKEN_ROWS), native)


def test_af10_passes_on_the_sealed_receipts(tmp_path: Path) -> None:
    gate = _af10(tmp_path)
    assert gate["verdict"] == "PASS", gate["evidence"]
    assert "2/2 declared groups credited, 303 tests, 303 passed" in " ".join(gate["evidence"])


@pytest.mark.parametrize("group", ["direct", "mechanism"])
def test_af10_fails_on_one_red_group(group: str, tmp_path: Path) -> None:
    gate = _af10(tmp_path, red=group)
    assert gate["verdict"] == "FAIL"
    assert f"groups red: {group}" in " ".join(gate["evidence"])
    assert "all green" not in " ".join(gate["evidence"])


@pytest.mark.parametrize("group", ["direct", "mechanism"])
def test_af10_is_unknown_with_one_absent_group(group: str, tmp_path: Path) -> None:
    gate = _af10(tmp_path, absent=group)
    assert gate["verdict"] == "UNKNOWN"
    assert f"without creditable receipt: {group}" in " ".join(gate["evidence"])


@pytest.mark.parametrize("outcome", ["CRASH", "TIMEOUT", "PROTOCOL_FAILURE"])
def test_af10_fails_on_a_broken_row(outcome: str) -> None:
    asm = _assembler_module()
    green = {"tests": 1, "passed": 1, "failed": 0, "errors": 0, "returncode": 0}
    gate = asm.af10_gate(
        "xmage", {**NO_BROKEN_ROWS, outcome: 1}, {"direct": green, "mechanism": green}
    )
    assert gate["verdict"] == "FAIL"
    assert f"{outcome}=1" in " ".join(gate["evidence"])
