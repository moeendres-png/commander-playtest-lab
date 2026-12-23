"""Guard: runtime ``assert`` statements vanish under ``python -O``; src/ must not use them."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "commander_lab"

# Paths relative to src/commander_lab that may still use assert (none today).
ALLOWLIST: set[str] = set()


def _assert_lines(text: str, filename: str) -> list[int]:
    if "assert" not in text:
        return []
    tree = ast.parse(text, filename=filename)
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]


def test_no_runtime_asserts_in_src() -> None:
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC).as_posix()
        if rel in ALLOWLIST:
            continue
        offenders.extend(
            f"{rel}:{lineno}"
            for lineno in _assert_lines(path.read_text(encoding="utf-8"), str(path))
        )
    assert not offenders, "runtime assert statements in src/ (use explicit raises): " + ", ".join(
        offenders
    )


def test_assert_scanner_catches_real_assert_and_ignores_strings_and_comments() -> None:
    assert _assert_lines("x = 1\nassert x == 1\n", "sample.py") == [2]
    assert _assert_lines('msg = "assert False"\n# assert True\n', "sample.py") == []
    assert _assert_lines("x = 1\nreturn x\n", "sample.py") == []
