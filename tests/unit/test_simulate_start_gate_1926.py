"""#1926: a SIMULATE experiment starts only when pilot fingerprint, bridge JAR SHA-256 and the
deck hashes of every arm still match the registered plan; UNKNOWN blocks like a mismatch; an
override needs an explicit flag and the run then carries "Fingerabdruck-Abweichung: <field>".

Fake boundary as in ``test_studio_experiments`` (no engine, synthetic games); the bridge JAR
SHA is a controlled value here, a real JAR is NOT_RUN."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import deck_series, experiments, start_gate
from commander_lab.studio.__main__ import main as cli_main
from commander_lab.studio.store import StudioStore
from tests.unit.test_studio_experiments import (  # noqa: F401  (fixture re-use)
    HEADERS,
    _plan,
    _wait,
    lab,
)

JAR = "a" * 64
OTHER = "b" * 64


@pytest.fixture
def gate_lab(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.getfixturevalue("lab")  # type: ignore[no-any-return]


@pytest.fixture
def jar(monkeypatch: pytest.MonkeyPatch) -> dict[str, str | None]:
    state: dict[str, str | None] = {"sha": JAR}
    monkeypatch.setattr(experiments, "current_bridge_sha", lambda _data: state["sha"])
    return state


def _registered(gate_lab: dict[str, object], plan: dict[str, object]) -> dict[str, str | None]:
    store = StudioStore.open(Path(str(gate_lab["folder"])))
    try:
        return experiments.registered_fingerprints(
            store, Path(str(gate_lab["folder"])), experiments.ExperimentPlan.model_validate(plan)
        )
    finally:
        store.close()


def _post(gate_lab: dict[str, object], plan: dict[str, object], **extra: object):  # type: ignore[no-untyped-def]
    client = gate_lab["client"]
    assert isinstance(client, TestClient)
    return client.post("/api/experiments", headers=HEADERS, json={"plan": plan, **extra})


def _set_deck_hash(gate_lab: dict[str, object], revision_id: str, value: str) -> None:
    store = StudioStore.open(Path(str(gate_lab["folder"])))
    try:
        with store.connection:
            store.connection.execute(
                "UPDATE deck_revision SET deck_hash = ? WHERE revision_id = ?",
                (value, revision_id),
            )
    finally:
        store.close()


def _experiment_dirs(gate_lab: dict[str, object]) -> list[str]:
    root = Path(str(gate_lab["folder"])) / "games" / "experiments"
    return sorted(p.name for p in root.iterdir()) if root.is_dir() else []


def test_the_pure_gate_names_pass_fail_and_unknown() -> None:
    record = {
        "resolved": {
            "arms": [
                {"role": "base", "revision_id": "r1", "deck_hash": "h1"},
                {"role": "variant", "revision_id": "r2", "deck_hash": "h2"},
            ],
            "table": {"pilot_fingerprint": "p", "opponent_hashes": []},
        },
        "provenance": {"bridge_jar_sha256": "j"},
    }
    current = {
        "pilot_fingerprint": "p",
        "bridge_jar_sha256": None,
        "deck_hash:base": "h1",
        "deck_hash:variant": "changed",
    }
    gate = start_gate.start_gate(record, current)
    status = {f["field"]: f["status"] for f in gate["fields"]}
    assert status == {
        "pilot_fingerprint": "PASS",
        "bridge_jar_sha256": "UNKNOWN",
        "deck_hash:base": "PASS",
        "deck_hash:variant": "FAIL",
    }
    assert gate["ok"] is False
    assert start_gate.deviation_notes(gate) == [
        "Fingerabdruck-Abweichung: bridge_jar_sha256",
        "Fingerabdruck-Abweichung: deck_hash:variant",
    ]


def test_an_unchanged_plan_passes_the_gate_and_starts(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    res = _post(gate_lab, plan, expected=_registered(gate_lab, plan))
    assert res.status_code == 200, res.text
    _wait(Path(str(gate_lab["folder"])), res.json()["series_id"])


def test_a_deck_changed_after_registration_refuses_and_names_the_arm(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    revs = gate_lab["revs"]
    assert isinstance(revs, dict)
    plan = _plan(revs)
    expected = _registered(gate_lab, plan)
    _set_deck_hash(gate_lab, revs["variant"], "9" * 64)
    res = _post(gate_lab, plan, expected=expected)
    assert res.status_code == 409
    assert "deck_hash:variant" in res.json()["detail"]
    assert "deck_hash:base" not in res.json()["detail"]
    assert _experiment_dirs(gate_lab) == []  # nothing registered, nothing started


def test_a_changed_pilot_fingerprint_refuses(
    gate_lab: dict[str, object], jar: dict[str, str | None], monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    expected = _registered(gate_lab, plan)
    monkeypatch.setattr(experiments, "pilot_fingerprint", lambda **_k: "c" * 64)
    res = _post(gate_lab, plan, expected=expected)
    assert res.status_code == 409 and "pilot_fingerprint" in res.json()["detail"]
    assert _experiment_dirs(gate_lab) == []


def test_a_changed_bridge_jar_refuses(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    expected = _registered(gate_lab, plan)
    jar["sha"] = OTHER
    res = _post(gate_lab, plan, expected=expected)
    assert res.status_code == 409 and "bridge_jar_sha256" in res.json()["detail"]
    assert _experiment_dirs(gate_lab) == []


def test_an_undeterminable_jar_is_unknown_and_refuses(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    jar["sha"] = None  # no JAR found, neither at registration nor now
    res = _post(gate_lab, plan)
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert "bridge_jar_sha256" in detail and "UNKNOWN" in detail
    assert _experiment_dirs(gate_lab) == []


def test_an_override_starts_and_the_result_and_detail_carry_the_note(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    expected = _registered(gate_lab, plan)
    jar["sha"] = OTHER
    note = ["Fingerabdruck-Abweichung: bridge_jar_sha256"]
    res = _post(gate_lab, plan, expected=expected, confirm_fingerprint_deviation=True)
    assert res.status_code == 200, res.text
    started = res.json()
    assert started["fingerprint_deviation"] == note
    result = _wait(Path(str(gate_lab["folder"])), started["series_id"])
    assert result["experiment"]["fingerprint_deviation"] == note
    client = gate_lab["client"]
    assert isinstance(client, TestClient)
    detail = client.get(f"/api/experiments/{started['experiment_id']}").json()
    assert detail["fingerprint_deviation"] == note
    assert detail["experiment"]["fingerprint_deviation"] == note


def _rows(gate_lab: dict[str, object], experiment_id: str) -> dict[str, str]:
    client = gate_lab["client"]
    assert isinstance(client, TestClient)
    detail = client.get(f"/api/experiments/{experiment_id}").json()
    return {r["field"]: r["status"] for r in detail["start_gate"]["rows"]}


def _stored_gate(gate_lab: dict[str, object], experiment_id: str) -> dict[str, object]:
    path = Path(str(gate_lab["folder"])) / "games" / "experiments" / experiment_id / "plan.json"
    return json.loads(path.read_text(encoding="utf-8"))["provenance"]["start_gate"]


def test_the_readiness_rows_show_the_three_fingerprints(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    res = _post(gate_lab, plan, expected=_registered(gate_lab, plan))
    assert res.status_code == 200, res.text
    started = res.json()
    _wait(Path(str(gate_lab["folder"])), started["series_id"])
    exp_id = started["experiment_id"]
    assert _rows(gate_lab, exp_id) == {
        "pilot_fingerprint": "PASS",
        "bridge_jar_sha256": "PASS",
        "deck_hashes": "PASS",
    }
    jar["sha"] = OTHER
    assert _rows(gate_lab, exp_id)["bridge_jar_sha256"] == "FAIL"
    jar["sha"] = None
    assert _rows(gate_lab, exp_id)["bridge_jar_sha256"] == "UNKNOWN"


def test_a_start_that_compared_nothing_says_not_compared_never_pass(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    res = _post(gate_lab, plan)  # no explicit, no pinned expected
    assert res.status_code == 200, res.text
    started = res.json()
    _wait(Path(str(gate_lab["folder"])), started["series_id"])
    gate = _stored_gate(gate_lab, started["experiment_id"])
    assert gate["expected_source"] == "this_registration"
    assert {f["status"] for f in gate["fields"]} == {"NOT_COMPARED"}  # type: ignore[union-attr]
    assert set(_rows(gate_lab, started["experiment_id"]).values()) == {"NOT_COMPARED"}
    assert "fingerprint_deviation" not in started  # NOT_COMPARED is no deviation
    # a real comparison still shows up in the live rows
    jar["sha"] = OTHER
    assert _rows(gate_lab, started["experiment_id"])["bridge_jar_sha256"] == "FAIL"


def test_the_expected_source_is_stored_for_explicit_and_pinned_expectations(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    explicit = _post(gate_lab, plan, expected=_registered(gate_lab, plan)).json()
    assert _stored_gate(gate_lab, explicit["experiment_id"])["expected_source"] == "explicit"
    client = gate_lab["client"]
    assert isinstance(client, TestClient)
    view = client.get(f"/api/experiments/{explicit['experiment_id']}").json()["start_gate"]
    assert view["expected_source"] == "explicit"  # the readiness view names it as well
    _wait(Path(str(gate_lab["folder"])), explicit["series_id"])
    pinned_plan = {**_plan(gate_lab["revs"], first_seed=300)}  # type: ignore[arg-type]
    pinned_plan["expected_fingerprints"] = _registered(gate_lab, pinned_plan)
    pinned = _post(gate_lab, pinned_plan).json()
    gate = _stored_gate(gate_lab, pinned["experiment_id"])
    assert gate["expected_source"] == "pinned"
    assert {f["status"] for f in gate["fields"]} == {"PASS"}  # type: ignore[union-attr]
    _wait(Path(str(gate_lab["folder"])), pinned["series_id"])


def test_after_an_override_the_deviated_field_never_reads_pass(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    expected = _registered(gate_lab, plan)
    jar["sha"] = OTHER
    res = _post(gate_lab, plan, expected=expected, confirm_fingerprint_deviation=True)
    assert res.status_code == 200, res.text
    started = res.json()
    _wait(Path(str(gate_lab["folder"])), started["series_id"])
    exp_id = started["experiment_id"]
    assert _rows(gate_lab, exp_id)["bridge_jar_sha256"] == "FAIL"
    jar["sha"] = JAR  # the JAR is back to the registered one: the deviation stays on record
    rows = _rows(gate_lab, exp_id)
    assert rows["bridge_jar_sha256"] != "PASS"
    assert rows["pilot_fingerprint"] == "PASS" and rows["deck_hashes"] == "PASS"


def test_not_compared_does_not_block_but_unknown_still_does() -> None:
    record = {
        "resolved": {"arms": [], "table": {"pilot_fingerprint": "p"}},
        "provenance": {"bridge_jar_sha256": None},
    }
    current = {"pilot_fingerprint": "p", "bridge_jar_sha256": None}
    gate = start_gate.start_gate(
        record, current, expected=current, expected_source="this_registration"
    )
    status = {f["field"]: f["status"] for f in gate["fields"]}
    assert status == {"pilot_fingerprint": "NOT_COMPARED", "bridge_jar_sha256": "UNKNOWN"}
    assert gate["ok"] is False and gate["expected_source"] == "this_registration"
    assert start_gate.deviation_notes(gate) == ["Fingerabdruck-Abweichung: bridge_jar_sha256"]
    ok = start_gate.start_gate(
        record,
        {"pilot_fingerprint": "p"},
        expected={"pilot_fingerprint": "p"},
        expected_source="this_registration",
    )
    assert ok["ok"] is True and start_gate.deviation_notes(ok) == []


def _tree(folder_of: dict[str, object]) -> dict[str, tuple[int, int]]:
    root = Path(str(folder_of["folder"]))
    return {
        p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(root.rglob("*"))
        if p.is_file() and not p.name.endswith(("-wal", "-shm"))
    }


def test_the_preview_returns_the_values_and_writes_nothing(
    gate_lab: dict[str, object], jar: dict[str, str | None], capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    client = gate_lab["client"]
    assert isinstance(client, TestClient)
    before = _tree(gate_lab)
    res = client.post("/api/experiments/fingerprints", headers=HEADERS, json=plan)
    assert res.status_code == 200, res.text
    values = res.json()["fingerprints"]
    assert values == _registered(gate_lab, plan)
    assert values["bridge_jar_sha256"] == JAR and set(values) >= {
        "pilot_fingerprint",
        "deck_hash:base",
        "deck_hash:variant",
    }
    plan_file = Path(str(gate_lab["folder"])) / "preview_plan.json"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    before = _tree(gate_lab)
    capsys.readouterr()
    code = cli_main(
        ["--data", str(gate_lab["folder"]), "experiment", "fingerprints", "--plan", str(plan_file)]
    )
    assert code == 0
    assert json.loads(capsys.readouterr().out)["fingerprints"] == values
    assert _tree(gate_lab) == before
    assert _experiment_dirs(gate_lab) == []


def test_pinned_expected_fingerprints_do_not_change_the_plan_sha(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    revs = gate_lab["revs"]
    assert isinstance(revs, dict)
    plan = _plan(revs)
    pinned = {**plan, "expected_fingerprints": _registered(gate_lab, plan)}
    plain_model = experiments.ExperimentPlan.model_validate(plan)
    pinned_model = experiments.ExperimentPlan.model_validate(pinned)
    dumped = plain_model.model_dump(by_alias=True, mode="json")
    assert "expected_fingerprints" not in dumped  # an existing plan hashes as before
    assert pinned_model.model_dump(by_alias=True, mode="json") == dumped
    res = _post(gate_lab, pinned)
    assert res.status_code == 200, res.text
    started = res.json()
    _wait(Path(str(gate_lab["folder"])), started["series_id"])
    store = StudioStore.open(Path(str(gate_lab["folder"])))
    try:
        resolved = experiments.resolve_plan(store, plain_model)
    finally:
        store.close()
    assert started["plan_sha"] == deck_series.plan_sha(dumped, resolved)


def test_a_pinned_plan_with_a_changed_deck_is_refused_without_extra_arguments(
    gate_lab: dict[str, object], jar: dict[str, str | None], capsys: pytest.CaptureFixture[str]
) -> None:
    revs = gate_lab["revs"]
    assert isinstance(revs, dict)
    plan = _plan(revs)
    pinned = {**plan, "expected_fingerprints": _registered(gate_lab, plan)}
    _set_deck_hash(gate_lab, revs["variant"], "9" * 64)
    res = _post(gate_lab, pinned)  # API: no `expected`, no flag
    assert res.status_code == 409 and "deck_hash:variant" in res.json()["detail"]
    plan_file = Path(str(gate_lab["folder"])) / "pinned_plan.json"
    plan_file.write_text(json.dumps(pinned), encoding="utf-8")
    capsys.readouterr()
    assert (
        cli_main(["--data", str(gate_lab["folder"]), "experiment", "--plan", str(plan_file)]) == 2
    )
    assert "deck_hash:variant" in capsys.readouterr().err
    assert _experiment_dirs(gate_lab) == []
    # the explicit override still starts, and carries the note
    res = _post(gate_lab, pinned, confirm_fingerprint_deviation=True)
    assert res.status_code == 200, res.text
    assert res.json()["fingerprint_deviation"] == ["Fingerabdruck-Abweichung: deck_hash:variant"]
    _wait(Path(str(gate_lab["folder"])), res.json()["series_id"])
