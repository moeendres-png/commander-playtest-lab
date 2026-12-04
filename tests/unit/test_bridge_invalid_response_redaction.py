"""The legacy JSONL bridge client never puts a raw bridge line into an exception message."""

from __future__ import annotations

import sys

import pytest

from commander_lab.engine.rules.base import RulesEngineProtocolError
from commander_lab.engine.rules.bridge import JsonLineBridgeClient

SECRET = "HIDDEN_HAND_CARD_Sol_Ring_of_the_Opponent"
STUB = f"import sys\nsys.stdin.readline()\nprint('garbage {SECRET} not json')\nsys.stdout.flush()\n"


def test_invalid_bridge_line_is_redacted_in_the_exception() -> None:
    client = JsonLineBridgeClient((sys.executable, "-c", STUB), engine="xmage")
    try:
        with pytest.raises(RulesEngineProtocolError) as caught:
            client.request("probe")
    finally:
        client.close(request_shutdown=False)
    message = str(caught.value)
    assert "invalid JSONL bridge response" in message
    assert SECRET not in message
    assert "INVALID_RESPONSE" in message
    assert "sha256:" in message
