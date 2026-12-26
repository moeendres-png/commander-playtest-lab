"""Each part of a row's terminal postcondition is observed, or named as unobserved (R8b-02)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from commander_lab.qualification.current_boundary import midgame_rows as mr
from commander_lab.qualification.current_boundary.materialization import (
    load_effective_materialization,
)

ROOT = Path(__file__).resolve().parents[2]
RECORDS = {r["fixture_id"]: r for r in load_effective_materialization(ROOT).denominator_records()}

# The rows whose postcondition prose is bound part by part. Every other row's
# receipt says that its prose is not bound individually.
BOUND = {
    "MICRO_STATE_BASED_ACTIONS",
    "WS05-CMD-ELIM-4",
    "WS05-MP-TURN-3",
    "WS05-MP-TURN-5",
    "MICRO_CONTROL",
    "WS05-MP-ELIM-5",
}


def _checks(fixture_id: str, kind: str) -> list[mr.TerminalCheck]:
    return [c for c in mr.ROWS[fixture_id].terminal_checks if c.kind == kind]


def _verified(fixture_id: str) -> mr.RowExecution:
    spec = mr.ROWS[fixture_id]
    required = RECORDS[fixture_id]["expected_events"]["required_events"]
    return mr.RowExecution(
        fixture_id,
        True,
        "EXACT",
        "obligation observed",
        token_evidence={token: {"events": [1]} for token in required},
        terminal_facts={check.describe(): True for check in spec.terminal_checks},
    )


def _receipt(execution: mr.RowExecution, record: dict[str, Any]) -> dict[str, Any]:
    return mr.positive_receipt(execution, record, candidate_commit="c", runner_digest="r")


def _priority(sequence: int) -> mr.Frame:
    return mr.Frame("priority", "P1", [], tape_sequence=sequence)


def _move(sequence: int, obj: str, origin: str, to: str) -> dict[str, Any]:
    return {
        "sequence": sequence,
        "type": "ZONE_CHANGE",
        "target_object": obj,
        "from": origin,
        "to": to,
    }


_WINDOWS = {
    "MICRO_STATE_BASED_ACTIONS": [
        _move(3, "obj:micro-zero", "STACK", "BATTLEFIELD"),
        _move(7, "obj:micro-zero", "BATTLEFIELD", "GRAVEYARD"),
    ],
    "WS05-CMD-ELIM-4": [
        {
            "sequence": 3,
            "type": "DAMAGED_PLAYER",
            "source_object": "obj:elim-isamaru",
            "target_player": "P2",
            "amount": 2,
            "combat": True,
        },
        _move(7, "obj:p2-owned", "BATTLEFIELD", "OUTSIDE"),
    ],
}


@pytest.mark.parametrize("fixture_id", sorted(_WINDOWS))
def test_no_player_receives_priority_before_the_death_or_loss(fixture_id: str) -> None:
    (check,) = _checks(fixture_id, "no_priority_between")
    tape = _WINDOWS[fixture_id]
    around = [_priority(2), _priority(7), _priority(9)]
    assert mr.check_terminal(check, {}, tape, around)
    # Two priority frames between the two events: players received priority.
    assert not mr.check_terminal(check, {}, tape, [_priority(2), _priority(4), _priority(5)])
    # Asked right after the opening event is already between them.
    assert not mr.check_terminal(check, {}, tape, [*around, _priority(3)])
    # No priority frame at all, or a missing event, observes nothing.
    assert not mr.check_terminal(check, {}, tape, [])
    assert not mr.check_terminal(check, {}, tape[:1], around)
    assert not mr.check_terminal(check, {}, tape[1:], around)


@pytest.mark.parametrize("fixture_id", ["WS05-MP-TURN-3", "WS05-MP-TURN-5"])
def test_normal_turn_order_resumes_after_the_extra_turns(fixture_id: str) -> None:
    (check,) = _checks(fixture_id, "event_order")

    def turns(*players: str) -> list[dict[str, Any]]:
        return [
            {"sequence": i, "type": "BEGIN_TURN", "player_player": p} for i, p in enumerate(players)
        ]

    # P1 created the extras, so the turn after them is P2's normal turn.
    assert mr.check_terminal(check, {}, turns("P3", "P2", "P2"), [])
    assert not mr.check_terminal(check, {}, turns("P3", "P2"), [])
    assert not mr.check_terminal(check, {}, turns("P3", "P2", "P3"), [])
    assert not mr.check_terminal(check, {}, turns("P3", "P2", "P1"), [])
    # P2 declares no attackers and discards in its extra turn, declared by the
    # Lab so the row can reach the normal turn.
    continuation = mr.ROWS[fixture_id].continuation
    assert [(s["actor"], s["decision_family"]) for s in continuation] == [
        ("P2", "declare_attacker"),
        ("P2", "choose_object"),
    ]
    receipt = _receipt(_verified(fixture_id), RECORDS[fixture_id])
    assert receipt["obligation_exercised"]["lab_declared_continuation"] == list(continuation)


def test_the_controlled_bears_are_still_owned_by_p2_and_controlled_by_p1() -> None:
    (check,) = _checks("MICRO_CONTROL", "controllers")
    assert mr.needs_observation(check)

    def seats(owner: str, *controllers: str | None) -> dict[str, Any]:
        bears = [{"card_identity": "Grizzly Bears", "controller": c} for c in controllers]
        return {"seats": [{"player_id": owner, "battlefield": bears}]}

    # P2 owns its own Bears and the controlled one.
    assert mr.check_terminal(check, seats("P2", "P2", "P1"), [], [])
    assert not mr.check_terminal(check, seats("P2", "P2", "P2"), [], [])
    assert not mr.check_terminal(check, seats("P2", "P2", None), [], [])
    # Ownership moved with control: P2 no longer owns the second one.
    assert not mr.check_terminal(check, seats("P2", "P2"), [], [])
    assert not mr.check_terminal(check, seats("P1", "P2", "P1"), [], [])
    assert not mr.check_terminal(check, {}, [], [])


@pytest.mark.parametrize("fixture_id", sorted(mr.ROWS))
def test_every_row_binds_its_whole_prose_or_says_it_does_not(fixture_id: str) -> None:
    spec, record = mr.ROWS[fixture_id], RECORDS[fixture_id]
    prose = record["terminal_postconditions"]
    assert prose
    assert bool(spec.postconditions) == (fixture_id in BOUND)
    assert not mr.stale_postconditions(spec, record)
    obligation = _receipt(_verified(fixture_id), record)["obligation_exercised"]
    if not spec.postconditions:
        assert obligation["postcondition_binding"] == "NOT_BOUND_INDIVIDUALLY"
        assert obligation["terminal_postconditions"] == prose
        return
    # The parts are the record's prose, cut: nothing left out, nothing added.
    assert "".join(part for part, _ in spec.postconditions) == " ".join(prose)
    required = record["expected_events"]["required_events"]
    for part, proofs in spec.postconditions:
        if isinstance(proofs, str):
            assert proofs.strip()
            continue
        assert proofs, part
        for proof in proofs:
            assert proof in (required if isinstance(proof, str) else spec.terminal_checks), part
    assert obligation["postcondition_binding"] == "BOUND_PER_PART"
    held = obligation["terminal_postconditions"]
    unobserved = [entry["part"] for entry in obligation["unobserved_postconditions"]]
    assert held == [p.strip() for p, proofs in spec.postconditions if not isinstance(proofs, str)]
    assert unobserved == [p.strip() for p, proofs in spec.postconditions if isinstance(proofs, str)]


@pytest.mark.parametrize("fixture_id", sorted(BOUND))
def test_changed_prose_makes_the_binding_stale(fixture_id: str) -> None:
    record = RECORDS[fixture_id]
    (prose,) = record["terminal_postconditions"]
    for changed in (prose + " And more.", prose[:-1] + ", or not."):
        other = {**record, "terminal_postconditions": [changed]}
        assert mr.stale_postconditions(mr.ROWS[fixture_id], other)
        with pytest.raises(ValueError, match="prose"):
            _receipt(_verified(fixture_id), other)


def test_the_receipt_does_not_claim_what_no_one_observed() -> None:
    for fixture_id, hidden in (
        ("MICRO_CONTROL", "if Control Magic leaves"),
        ("WS05-MP-ELIM-5", "opponent and APNAP sets"),
        ("WS05-MP-ELIM-5", "turn,"),
    ):
        obligation = _receipt(_verified(fixture_id), RECORDS[fixture_id])["obligation_exercised"]
        assert not any(hidden in part for part in obligation["terminal_postconditions"])
        assert any(hidden in e["part"] for e in obligation["unobserved_postconditions"])
    # A bound part whose check was not observed earns no receipt.
    execution = _verified("MICRO_CONTROL")
    execution.terminal_facts = {}
    with pytest.raises(ValueError, match="not observed"):
        _receipt(execution, RECORDS["MICRO_CONTROL"])
