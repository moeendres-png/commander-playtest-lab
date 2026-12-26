"""AF01 decision-time probes must discriminate (F-37).

The sealed AF01 artifacts credited ``fail_closed_illegal_action``,
``fail_closed_stale_or_unknown_decision`` and (for Forge)
``fail_closed_unsupported_decision`` as PASS, although every probe request was
malformed: no proposal object, no actor. Both candidates rejected them for that
unrelated reason. These tests drive ``run_af01`` against scripted providers and
pin that only a well-formed, single-defect probe that is rejected without
mutation earns PASS.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from commander_lab.qualification.current_boundary.af01 import run_af01
from commander_lab.qualification.current_boundary.bridge_launcher import (
    BridgeLaunchError,
    BridgeTimeout,
)

DECISION_TIME = (
    "fail_closed_illegal_action",
    "fail_closed_stale_or_unknown_decision",
    "fail_closed_unsupported_decision",
    "rules_core_sole_legality_authority",
)


class ScriptedProvider:
    """A Protocol-2 XMage-shaped provider with one parked priority decision."""

    def __init__(self, behaviour: str) -> None:
        self.behaviour = behaviour
        self.decision_id = "a" * 64
        self.transcript: list[dict[str, Any]] = []
        self.plan = SimpleNamespace(lane="scripted-generic-lane")

    def _ok(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"success": True, "status": "ok", "protocol_version": "2.0.0", "payload": payload}

    def _error(self, code: str) -> dict[str, Any]:
        return {
            "success": False,
            "status": "error",
            "protocol_version": "2.0.0",
            "errors": [{"code": code, "message": code, "retryable": False}],
        }

    def _frame(self) -> dict[str, Any]:
        return self._ok(
            {
                "decision_kind": "priority",
                "actor_id": "p1",
                "decision_id": self.decision_id,
                "decision_offset": 4,
                "complete": True,
                "actions": [{"action_id": "pass-1", "action_type": "pass_priority"}],
            }
        )

    def request(
        self,
        message_type: str,
        params: dict[str, Any] | None = None,
        *,
        game_id: str | None = None,
        protocol_version: str = "2.0.0",
        request_id: str | None = None,
        timeout_s: float = 0.0,
    ) -> dict[str, Any]:
        params = params or {}
        if protocol_version != "2.0.0":
            return self._error("protocol_mismatch")
        if message_type in {"start_engine", "get_provider_version", "get_capabilities"}:
            response = self._ok({"provider": "xmage", "engine_commit": "e" * 40})
            response["request_id"] = request_id
            return response
        if message_type == "get_legal_actions":
            if "decision_class" in params:
                if self.behaviour == "malformed":
                    return self._error("malformed_request")
                if self.behaviour == "lenient":
                    return self._frame()
                return self._error("unsupported_decision_class")
            return self._frame()
        if message_type == "submit_action":
            if self.behaviour == "malformed" or "proposal" not in params:
                return self._error("malformed_request")
            if params.get("decision_id") != self.decision_id:
                return self._error("stale_decision")
            if self.behaviour == "mutating":
                self.decision_id = "b" * 64
            return self._error("illegal_action")
        return self._error("unsupported_message")


def _verdicts(behaviour: str) -> dict[str, str]:
    report = run_af01(
        ScriptedProvider(behaviour),  # type: ignore[arg-type]
        candidate="xmage",
        expected_commit="e" * 40,
        runner_commit="b" * 40,
        runner_tree="c" * 40,
        game_id="af01-probe",
        seat_count=1,
    )
    return {result.name: result.verdict for result in report.invariants}


def test_a_strict_provider_passes_every_decision_time_probe() -> None:
    verdicts = _verdicts("strict")
    assert {name: verdicts[name] for name in DECISION_TIME} == dict.fromkeys(DECISION_TIME, "PASS")


def test_malformed_request_rejections_are_not_credited() -> None:
    verdicts = _verdicts("malformed")
    for name in DECISION_TIME:
        assert verdicts[name] == "UNKNOWN", (name, verdicts[name])


def test_serving_an_unsupported_decision_class_fails() -> None:
    verdicts = _verdicts("lenient")
    assert verdicts["fail_closed_unsupported_decision"] == "FAIL"
    assert verdicts["fail_closed_illegal_action"] == "PASS"


@pytest.mark.parametrize("name", ["fail_closed_illegal_action"])
def test_a_rejection_that_still_mutates_the_game_fails(name: str) -> None:
    assert _verdicts("mutating")[name] == "FAIL"


class FullGameScriptedProvider(ScriptedProvider):
    """The full-game lane: one decision-scoped frame, identity inside ``choices``."""

    def __init__(self, unsupported_refusal: str | None) -> None:
        super().__init__("strict")
        self.unsupported_refusal = unsupported_refusal
        self.plan = SimpleNamespace(lane="full-game")

    def _error_message(self, message: str) -> dict[str, Any]:
        return {
            "success": False,
            "status": "error",
            "protocol_version": "2.0.0",
            "errors": [
                {"code": "external_pilot_decision_rejected", "message": message, "retryable": False}
            ],
        }

    def _frame(self) -> dict[str, Any]:
        return self._ok(
            {
                "decision_class": "priority",
                "actor_id": "actor-1",
                "decision_id": self.decision_id,
                "decision_offset": 4,
                "complete": True,
                "actions": [{"action_id": f"{self.decision_id}:p", "action_type": "pass_priority"}],
            }
        )

    def request(
        self,
        message_type: str,
        params: dict[str, Any] | None = None,
        *,
        game_id: str | None = None,
        protocol_version: str = "2.0.0",
        request_id: str | None = None,
        timeout_s: float = 0.0,
    ) -> dict[str, Any]:
        params = params or {}
        if message_type == "get_legal_actions" and "decision_class" in params:
            if self.unsupported_refusal is None:
                return self._frame()
            return self._error_message(f"{self.unsupported_refusal}: decision_class mismatch")
        if message_type == "submit_action" and protocol_version == "2.0.0":
            choices = (params.get("proposal") or {}).get("choices") or {}
            if choices.get("decision_id") != self.decision_id:
                return self._error_message("STALE_DECISION: expected decision")
            return self._error_message("ILLEGAL_ACTION: option not offered by XMage")
        return super().request(
            message_type,
            params,
            game_id=game_id,
            protocol_version=protocol_version,
            request_id=request_id,
            timeout_s=timeout_s,
        )


@pytest.mark.parametrize(
    ("refusal", "expected"),
    [
        ("UNSUPPORTED_DECISION_CLASS", "PASS"),
        ("UNKNOWN_GAME", "UNKNOWN"),
        ("WRONG_ACTOR", "UNKNOWN"),
        (None, "FAIL"),
    ],
)
def test_full_game_unsupported_decision_credits_only_the_typed_refusal(
    refusal: str | None, expected: str
) -> None:
    """#662: on the full-game lane a refusal for another reason is UNKNOWN, not PASS."""
    report = run_af01(
        FullGameScriptedProvider(refusal),  # type: ignore[arg-type]
        candidate="xmage",
        expected_commit="e" * 40,
        runner_commit="c" * 40,
        runner_tree="d" * 40,
        game_id="g-full",
        lane="full-game",
    )
    verdicts = {item.name: item.verdict for item in report.invariants}
    assert verdicts["fail_closed_unsupported_decision"] == expected


class AliasProvider(ScriptedProvider):
    """A strict provider that answers the legacy alias as told."""

    def __init__(self, answer: dict[str, Any] | Exception) -> None:
        super().__init__("strict")
        self.answer = answer

    def request(
        self, message_type: str, params: dict[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        if message_type == "engine_hello":
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        return super().request(message_type, params, **kwargs)


def _alias_verdict(answer: dict[str, Any] | Exception) -> str:
    report = run_af01(
        AliasProvider(answer),  # type: ignore[arg-type]
        candidate="xmage",
        expected_commit="e" * 40,
        runner_commit="b" * 40,
        runner_tree="c" * 40,
        game_id="af01-probe",
        seat_count=1,
    )
    verdicts = {item.name: item.verdict for item in report.invariants}
    return verdicts["legacy_alias_handshake_not_accepted"]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (ScriptedProvider("strict")._error("unsupported_message"), "PASS"),
        (ScriptedProvider("strict")._ok({"engine": "xmage"}), "FAIL"),
        (ScriptedProvider("strict")._error("internal_error"), "UNKNOWN"),
        (BridgeLaunchError("bridge closed stdout"), "UNKNOWN"),
        (BridgeTimeout("no answer"), "UNKNOWN"),
    ],
)
def test_the_legacy_alias_verdict_follows_the_alias_response(
    answer: dict[str, Any] | Exception, expected: str
) -> None:
    assert _alias_verdict(answer) == expected


class LeakingProvider(ScriptedProvider):
    """Refuses the illegal submission but hands back legal options with the refusal."""

    def request(
        self, message_type: str, params: dict[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        response = super().request(message_type, params, **kwargs)
        if message_type == "submit_action":
            response["payload"] = {"legal_options": [{"action_id": "made-up"}]}
        return response


@pytest.mark.parametrize("runner_root", [Path(__file__).resolve().parents[2], None])
@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        (LeakingProvider("strict"), "FAIL"),
        (ScriptedProvider("malformed"), "UNKNOWN"),
        (ScriptedProvider("strict"), "PASS"),
    ],
)
def test_the_live_probe_counts_in_the_fabricated_options_verdict(
    provider: ScriptedProvider, expected: str, runner_root: Path | None
) -> None:
    report = run_af01(
        provider,  # type: ignore[arg-type]
        candidate="xmage",
        expected_commit="e" * 40,
        runner_commit="b" * 40,
        runner_tree="c" * 40,
        game_id="af01-probe",
        seat_count=1,
        runner_root=runner_root,
    )
    verdicts = {item.name: item.verdict for item in report.invariants}
    # Without a bound source scan the invariant can fail but never pass.
    if runner_root is None and expected == "PASS":
        expected = "UNKNOWN"
    assert verdicts["no_fabricated_legal_options"] == expected
