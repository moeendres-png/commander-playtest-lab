"""Untrusted diagnostics are not a public error-code or exception-message authority."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

import pytest

from commander_lab.engine.rules.failure_privacy import (
    diagnostics_digest,
    machine_codes,
    public_full_game_message,
    redacted_exception_message,
    redacted_summary,
)
from commander_lab.engine.rules.full_game import (
    FullGameConformanceError,
    FullGameProtocolError,
    _RawFullGameClient,
    audit_actor_scoped_frame,
    public_full_game_errors,
)
from commander_lab.engine.rules.full_game_batch import XmageFullGameBatchRunner
from tests.unit.test_full_game_batch_resume_identity import _case
from tests.unit.test_full_game_failure_privacy import _fake_bridge, _LeakyRunner


class _SpoofedPublicCode(str):
    def __hash__(self) -> int:
        return hash("ENGINE_FAILURE")

    def __eq__(self, other: object) -> bool:
        return True


@pytest.mark.parametrize("renderer", [redacted_summary, public_full_game_message])
def test_string_subclasses_cannot_spoof_public_code_membership(renderer: object) -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"
    code = _SpoofedPublicCode(private)
    if renderer is redacted_summary:
        message = redacted_summary(code, ())
    else:
        message = public_full_game_message("engine failed", code=code)
    assert private not in message
    assert "ENGINE_FAILURE" in message


def test_mutated_exact_public_error_cannot_publish_a_spoofed_code() -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"
    error = FullGameProtocolError("engine failed")
    error.code = _SpoofedPublicCode(private)

    @public_full_game_errors
    def operation() -> None:
        raise error

    with pytest.raises(FullGameProtocolError) as caught:
        operation()
    assert caught.value.code == "ENGINE_FAILURE"
    assert type(caught.value.code) is str
    assert private not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("hook", ["get", "items", "key_equality"])
def test_exact_public_error_metadata_cannot_execute_lookup_hooks(hook: str) -> None:
    private = "PRIVATE_HAND_CANARY_METADATA"

    class Metadata(dict):
        def get(self, *_args: object, **_kwargs: object) -> object:
            raise ValueError(private)

        def items(self) -> object:
            raise ValueError(private)

    class Key:
        def __hash__(self) -> int:
            return hash("code")

        def __eq__(self, other: object) -> bool:
            raise ValueError(private)

    error = FullGameProtocolError("engine failed", code="BRIDGE_TIMEOUT")
    diagnostics = (private,)
    if hook == "key_equality":
        error.__dict__ = {Key(): private, "diagnostics": diagnostics}
    else:
        error.__dict__ = Metadata(code="BRIDGE_TIMEOUT", diagnostics=diagnostics)

    @public_full_game_errors
    def operation() -> None:
        raise error

    caught_error: BaseException | None = None
    try:
        operation()
    except BaseException as caught:
        caught_error = caught
    assert type(caught_error) is FullGameProtocolError
    assert private not in "".join(traceback.format_exception(caught_error))
    assert caught_error.diagnostics == diagnostics
    assert caught_error.code == (None if hook == "key_equality" else "BRIDGE_TIMEOUT")


@pytest.mark.parametrize("formatter_error", [KeyboardInterrupt, SystemExit, BaseException])
def test_formatter_base_exceptions_cannot_escape_redaction(
    formatter_error: type[BaseException],
) -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"

    class Error(RuntimeError):
        def __str__(self) -> str:
            raise formatter_error(private)

    @public_full_game_errors
    def operation() -> None:
        raise Error()

    with pytest.raises(BaseException) as caught:
        operation()
    assert type(caught.value) is RuntimeError
    assert private not in "".join(traceback.format_exception(caught.value))
    assert redacted_exception_message(Error()).startswith("RuntimeError")


def test_formatter_string_subclass_cannot_execute_custom_encoding() -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"

    class Text(str):
        def encode(self, *_args: object, **_kwargs: object) -> bytes:
            raise ValueError(private)

    class Error(RuntimeError):
        def __str__(self) -> str:
            return Text(private)

    @public_full_game_errors
    def operation() -> None:
        raise Error()

    with pytest.raises(RuntimeError) as caught:
        operation()
    assert private not in "".join(traceback.format_exception(caught.value))
    assert "sha256:" in str(caught.value)
    assert private not in redacted_summary("ENGINE_FAILURE", (Text(private),))


def test_untrusted_actor_audit_prefix_cannot_publish_numeric_diagnostics() -> None:
    message = public_full_game_message(
        "hidden information not actor-scoped at decision 8765432101: private"
    )
    assert "8765432101" not in message
    assert "hidden information not actor-scoped" in message


@pytest.mark.parametrize("error_type", [FullGameProtocolError, FullGameConformanceError])
def test_public_error_subclasses_keep_their_failure_family(error_type: type[Exception]) -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"

    class Error(error_type):
        pass

    @public_full_game_errors
    def operation() -> None:
        error = Error(private)
        error.add_note(private)
        raise error

    with pytest.raises(error_type) as caught:
        operation()
    assert type(caught.value) is error_type
    assert private not in "".join(traceback.format_exception(caught.value))


def test_real_interrupt_is_not_reclassified_as_an_ordinary_failure() -> None:
    @public_full_game_errors
    def operation() -> None:
        raise KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        operation()


def test_exception_class_property_is_not_a_classification_authority() -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"

    class Error(RuntimeError):
        @property
        def __class__(self) -> type:  # type: ignore[override]
            raise ValueError(private)

    @public_full_game_errors
    def operation() -> None:
        raise Error(private)

    caught_error: BaseException | None = None
    try:
        operation()
    except BaseException as error:
        caught_error = error
    # Inspect the actual type before asking any formatter to touch the error.
    assert type(caught_error) is RuntimeError
    assert private not in "".join(traceback.format_exception(caught_error))
    assert redacted_exception_message(Error(private)).startswith("RuntimeError")


@pytest.mark.parametrize("error_type", [FullGameProtocolError, FullGameConformanceError])
def test_exact_public_error_notes_cannot_cross_the_runner_boundary(
    error_type: type[Exception],
) -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"
    original = error_type("outside authoritative domain")
    original.add_note(private)
    if isinstance(original, FullGameProtocolError):
        original.code = "ILLEGAL_ACTION"
        original.diagnostics = (private,)

    @public_full_game_errors
    def operation() -> None:
        raise original

    with pytest.raises(error_type) as caught:
        operation()
    assert caught.value is not original
    assert "outside authoritative domain" in str(caught.value)
    assert private not in "".join(traceback.format_exception(caught.value))
    assert not getattr(caught.value, "__notes__", ())
    if isinstance(caught.value, FullGameProtocolError):
        assert caught.value.code == "ILLEGAL_ACTION"
        assert caught.value.diagnostics == (private,)  # process-local diagnostic channel


@pytest.mark.parametrize(
    "private",
    [
        "PRIVATE_HAND_CANARY_7E4B",
        "prefix_PRIVATE_HAND_CANARY_7E4B_suffix",
        "PRIVATE_HAND_CANARY_7E4B: PLAYER_LEFT_GAME_UNSUPPORTED_DECISION",
        '{"hidden": "PRIVATE_HAND_CANARY_7E4B"}',
        "PRIVATE_HAND_CANARY_7E4B\nBRIDGE_TIMEOUT",
    ],
)
def test_raw_tokens_are_not_an_authority_for_public_machine_codes(private: str) -> None:
    message = redacted_summary("BRIDGE_ERROR", (private,))
    assert "PRIVATE_HAND" not in message
    assert message.startswith("BRIDGE_ERROR")
    assert "diagnostics sha256:" in message
    assert all("PRIVATE_HAND" not in code for code in machine_codes((private,)))


def test_untrusted_summary_prefix_is_redacted_too() -> None:
    assert "PRIVATE_HAND" not in redacted_summary("PRIVATE_HAND_CANARY_7E4B", ())


@pytest.mark.parametrize("error_type", [FullGameProtocolError, FullGameConformanceError])
@pytest.mark.parametrize("private", ["PRIVATE_HAND_CANARY_7E4B", "Private hidden card 7f3a"])
def test_direct_public_full_game_error_is_redacted(
    error_type: type[Exception], private: str
) -> None:
    exc = error_type(private)
    assert private not in str(exc)
    assert "diagnostics sha256:" in str(exc)


def test_actor_scope_audit_does_not_interpolate_unvalidated_seats() -> None:
    private = "Private hidden card 7f3a"
    frame = {
        "actor_id": "P1",
        "pilot_state": {
            "players": [
                {"is_actor": True, "player_id": "P1"},
                {"seat": private, "hand": [private]},
            ]
        },
    }
    rows, visible, violations = audit_actor_scoped_frame(frame)
    assert (rows, visible) == (1, 0)
    assert violations == ["seat invalid exposes hand to another principal"]


def test_validation_traceback_cannot_publish_raw_protocol_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private = "Private hidden card 7f3a"
    client = _RawFullGameClient(("unused", "full-game"), request_timeout_seconds=1)

    class Process:
        class Input:
            def write(self, _text: str) -> None:
                pass

            def flush(self) -> None:
                pass

        stdin = Input()

        def poll(self) -> None:
            return None

    monkeypatch.setattr(client, "start", lambda: None)
    monkeypatch.setattr(client, "_process", Process())
    client._stdout_queue.put(json.dumps({"success": True, "status": private}))
    with pytest.raises(FullGameProtocolError) as caught:
        client.request("get_provider_version")
    assert caught.value.code == "INVALID_RESPONSE"
    assert private not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("kind", ["attribute", "property", "type_name", "protocol"])
def test_exception_metadata_cannot_assert_that_it_is_public(kind: str) -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"
    if kind == "attribute":
        exc = RuntimeError(private)
        exc.public_message = private  # type: ignore[attr-defined]
    elif kind == "property":

        class Error(RuntimeError):
            @property
            def public_message(self) -> str:
                raise AssertionError("untrusted properties must not execute")

        exc = Error(private)
    elif kind == "type_name":
        exc = type(private, (RuntimeError,), {})(private)
    else:
        exc = FullGameProtocolError(private, code=private, diagnostics=(private,))
    message = redacted_exception_message(exc)
    assert "PRIVATE_HAND" not in message
    assert "diagnostics sha256:" in message


def test_stable_known_codes_and_digest_remain_correlatable() -> None:
    raw = "XMAGE_FULL_GAME_FAILED: PLAYER_LEFT_GAME_UNSUPPORTED_DECISION"
    first = redacted_summary("BRIDGE_ERROR", (raw,))
    assert machine_codes((raw, raw)) == (
        "XMAGE_FULL_GAME_FAILED",
        "PLAYER_LEFT_GAME_UNSUPPORTED_DECISION",
    )
    assert first == redacted_summary("BRIDGE_ERROR", (raw,))
    assert first != redacted_summary("BRIDGE_ERROR", (raw + " private detail",))
    assert redacted_exception_message(ValueError("private detail")).startswith("ValueError")


def test_public_diagnostic_token_cannot_be_matched_to_an_offline_card_dictionary() -> None:
    def diagnostic(card: str, suffix: int) -> str:
        return json.dumps(
            {
                "type": "IllegalStateException",
                "message": "NO_LEGAL_ACTION: XMage supplied no castable spell ability for "
                + f"{card} [{suffix:03x}]",
            },
            sort_keys=True,
        )

    raw = diagnostic("Sol Ring", 7)
    public_token = diagnostics_digest((raw,))
    guesses = {
        hashlib.sha256((diagnostic(card, suffix) + "\0").encode()).hexdigest()[:16]
        for card in ("Sol Ring", "Lightning Bolt")
        for suffix in range(4096)
    }
    assert public_token not in guesses
    assert public_token in redacted_summary("ENGINE_FAILURE", (raw,))
    assert diagnostics_digest((raw,)) == public_token


def test_diagnostic_correlation_is_stable_locally_and_isolated_between_processes() -> None:
    script = (
        "import json; "
        "from commander_lab.engine.rules.failure_privacy import diagnostics_digest; "
        "raw = ('NO_LEGAL_ACTION: private card [007]',); "
        "print(json.dumps([diagnostics_digest(raw), diagnostics_digest(raw)]))"
    )
    outputs = [
        json.loads(subprocess.check_output([sys.executable, "-c", script], text=True))
        for _ in range(2)
    ]
    assert outputs[0][0] == outputs[0][1]
    assert outputs[1][0] == outputs[1][1]
    assert outputs[0][0] != outputs[1][0]


@pytest.mark.skipif(not hasattr(os, "fork"), reason="POSIX fork isolation")
def test_forked_process_does_not_inherit_diagnostic_correlation_key() -> None:
    script = """
import json, os
from commander_lab.engine.rules.failure_privacy import diagnostics_digest
raw = ('NO_LEGAL_ACTION: private card [007]',)
parent = diagnostics_digest(raw)
read_fd, write_fd = os.pipe()
pid = os.fork()
if pid == 0:
    os.close(read_fd)
    with os.fdopen(write_fd, 'w') as pipe:
        json.dump([diagnostics_digest(raw), diagnostics_digest(raw)], pipe)
    os._exit(0)
os.close(write_fd)
with os.fdopen(read_fd) as pipe:
    child = json.load(pipe)
_, status = os.waitpid(pid, 0)
assert status == 0
print(json.dumps([parent, diagnostics_digest(raw), child]))
"""
    parent, repeated_parent, child = json.loads(
        subprocess.check_output([sys.executable, "-c", script], text=True)
    )
    assert parent == repeated_parent
    assert child[0] == child[1]
    assert parent != child[0]


def test_failed_key_rotation_cannot_fall_back_to_an_unkeyed_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from commander_lab.engine.rules import failure_privacy

    def entropy_unavailable(_length: int) -> bytes:
        raise OSError("entropy unavailable")

    # Restore the parent key after deliberately exercising a failed child reset.
    monkeypatch.setattr(failure_privacy, "_DIAGNOSTIC_KEY", failure_privacy._DIAGNOSTIC_KEY)
    monkeypatch.setattr(failure_privacy.secrets, "token_bytes", entropy_unavailable)
    with pytest.raises(OSError, match="entropy unavailable"):
        failure_privacy._reset_diagnostic_key()
    with pytest.raises(RuntimeError, match="diagnostic correlation unavailable"):
        diagnostics_digest(("NO_LEGAL_ACTION: private card [007]",))


def test_unknown_tokens_cannot_exhaust_the_public_code_budget() -> None:
    private = " ".join(f"PRIVATE_HAND_CANARY_{index}" for index in range(20))
    assert machine_codes((private + " BRIDGE_TIMEOUT",)) == ("BRIDGE_TIMEOUT",)


@pytest.mark.parametrize("error_type", [FullGameProtocolError, FullGameConformanceError])
def test_implicit_exception_context_is_not_public(error_type: type[Exception]) -> None:
    private = "Private hidden card 7f3a"
    try:
        try:
            raise ValueError(private)
        except ValueError:
            raise error_type("Lab check failed")  # noqa: B904 — exercise implicit context deliberately
    except error_type as exc:
        assert private not in "".join(traceback.format_exception(exc))


@pytest.mark.parametrize("kind", ["attribute", "type_name", "protocol", "formatting"])
def test_real_smoke_failure_record_and_rethrow_stay_private(
    repo_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    from tests.unit.test_real_4p_full_game_smoke import _load_smoke_module

    private = "PRIVATE_HAND_CANARY_7E4B"
    if kind == "attribute":
        exc = RuntimeError(private)
        exc.public_message = private  # type: ignore[attr-defined]
    elif kind == "type_name":
        exc = type(private, (RuntimeError,), {})(private)
    elif kind == "protocol":
        exc = FullGameProtocolError(private, code=private)
        assert exc.code == "ENGINE_FAILURE"
    else:

        class Error(RuntimeError):
            def __str__(self) -> str:
                raise ValueError(private)

        exc = Error()

    class Runner:
        def run_smoke(self, **_kwargs: object) -> None:
            raise exc

    module = _load_smoke_module(repo_root)
    monkeypatch.setattr(module, "XmageFullGameRunner", lambda **_kwargs: Runner())
    artifact = tmp_path / "smoke.json"
    monkeypatch.setattr(module, "_artifact_path", lambda *_args: artifact)
    with pytest.raises(FullGameConformanceError) as caught:
        module.run_live_smoke(repo_root)
    assert private not in "".join(traceback.format_exception(caught.value))
    report = json.loads(artifact.read_text())
    assert report["status"] == "FAIL"
    assert report["failure_class"] == "RuntimeError"
    assert private not in artifact.read_text()


@pytest.mark.parametrize("kind", ["attribute", "type_name", "protocol", "formatting"])
def test_batch_failure_json_never_persists_untrusted_metadata(tmp_path: Path, kind: str) -> None:
    private = "PRIVATE_HAND_CANARY_7E4B"
    if kind == "attribute":
        exc = RuntimeError(private)
        exc.public_message = private  # type: ignore[attr-defined]
    elif kind == "type_name":
        exc = type(private, (RuntimeError,), {})(private)
    elif kind == "protocol":
        exc = FullGameProtocolError(private, code=private)
    else:

        class Error(RuntimeError):
            def __str__(self) -> str:
                raise ValueError(private)

        exc = Error()
    runner = XmageFullGameBatchRunner(_LeakyRunner(exc), tmp_path)  # type: ignore[arg-type]
    report = runner.run((_case(),))
    assert report.records[0].status == "failed"
    assert "PRIVATE_HAND" not in json.dumps(report.model_dump(mode="json"))
    paths = list(tmp_path.glob("*.json"))
    assert paths
    for path in paths:
        assert "PRIVATE_HAND" not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("field", ["seat", "minimum_selections", "decision_offset"])
def test_runner_redacts_raw_engine_numeric_conversion_failures(
    monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    from tests.unit.test_full_game_hidden_audit import _frame, _run

    private = "PRIVATE_HAND_CANARY_7E4B"
    frame = _frame()
    if field == "seat":
        frame["pilot_state"][field] = private
    else:
        frame[field] = private
    with pytest.raises(ValueError) as caught:
        _run(monkeypatch, [frame])
    assert private not in str(caught.value)
    assert private not in "".join(traceback.format_exception(caught.value))


def test_runner_redacts_malformed_winner_seat(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit import test_full_game_hidden_audit as fixture

    private = "PRIVATE_HAND_CANARY_7E4B"
    original = fixture._result_payload

    def result(count: int, seed: int) -> dict[str, object]:
        payload = original(count, seed)
        payload["outcomes"][0]["seat"] = private
        return payload

    monkeypatch.setattr(fixture, "_result_payload", result)
    with pytest.raises(ValueError) as caught:
        fixture._run(monkeypatch, [fixture._frame()])
    assert private not in str(caught.value)
    assert private not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("mode", ["error", "garbage", "exit"])
def test_transport_redacts_uppercase_private_bridge_output(tmp_path: Path, mode: str) -> None:
    command = _fake_bridge(tmp_path, mode)
    script = Path(command[1])
    script.write_text(
        script.read_text().replace(
            "Honeycard Sentinel of Hidden Hands 7f3a", "PRIVATE_HAND_CANARY_7E4B"
        )
    )
    client = _RawFullGameClient(command, request_timeout_seconds=20, shutdown_grace_seconds=0.1)
    try:
        with pytest.raises(FullGameProtocolError) as caught:
            client.request("get_provider_version")
    finally:
        client.close()
    assert "PRIVATE_HAND" not in str(caught.value)
    assert caught.value.code in {"BRIDGE_ERROR", "INVALID_RESPONSE", "BRIDGE_CLOSED"}
