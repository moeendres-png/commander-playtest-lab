"""PB-03 packets list every executed input as ``"<path>": "<sha256>"``. A file name that ends in a
word like "KeysTest" makes the broad secret scan read that line as a secret, so the packet cannot
be sealed (run 52134545877). The check here names the file before a PB-03 run is spent on it."""

from __future__ import annotations

import re
from pathlib import Path

from commander_lab.qualification.current_boundary.receipts import _EXECUTED_INPUT_GLOBS

ROOT = Path(__file__).resolve().parents[2]
# The words and the distance of the scanner's rule ``generic-api-key``. Slightly stricter: the
# scanner lets some words pass ("KeywordTest"), here they fail loudly.
SECRET_WORD = re.compile(
    r"(?:access|auth|api|credential|creds|key|passw(?:or)?d|secret|token)[\w.\-]{0,20}$",
    re.IGNORECASE,
)


def test_no_executed_input_name_looks_like_a_secret_assignment() -> None:
    sources = sorted({path for glob in _EXECUTED_INPUT_GLOBS for path in ROOT.glob(glob)})
    assert len(sources) > 100
    assert SECRET_WORD.search("XmageFullGameReplayKeysTest.java")
    assert [path.name for path in sources if SECRET_WORD.search(path.name)] == []
