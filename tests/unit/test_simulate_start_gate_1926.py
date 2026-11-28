"""#1926: a SIMULATE experiment starts only when pilot fingerprint, bridge JAR SHA-256 and the
deck hashes of every arm still match the registered plan; UNKNOWN blocks like a mismatch; an
override needs an explicit flag and the run then carries "Fingerabdruck-Abweichung: <field>".

Fake boundary as in ``test_studio_experiments`` (no engine, synthetic games); the bridge JAR
SHA is a controlled value here, a real JAR is NOT_RUN."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import experiments, start_gate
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


def test_the_readiness_rows_show_the_three_fingerprints(
    gate_lab: dict[str, object], jar: dict[str, str | None]
) -> None:
    plan = _plan(gate_lab["revs"])  # type: ignore[arg-type]
    res = _post(gate_lab, plan)
    assert res.status_code == 200, res.text
    started = res.json()
    _wait(Path(str(gate_lab["folder"])), started["series_id"])
    client = gate_lab["client"]
    assert isinstance(client, TestClient)

    def rows() -> dict[str, str]:
        detail = client.get(f"/api/experiments/{started['experiment_id']}").json()
        return {r["field"]: r["status"] for r in detail["start_gate"]["rows"]}

    assert rows() == {
        "pilot_fingerprint": "PASS",
        "bridge_jar_sha256": "PASS",
        "deck_hashes": "PASS",
    }
    jar["sha"] = OTHER
    assert rows()["bridge_jar_sha256"] == "FAIL"
    jar["sha"] = None
    assert rows()["bridge_jar_sha256"] == "UNKNOWN"
