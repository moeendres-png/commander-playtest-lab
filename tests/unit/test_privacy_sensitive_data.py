"""Guard: no real e-mail addresses or raw author identities in research data."""

from __future__ import annotations

import json
import re
from pathlib import Path

_REAL_EMAIL_RE = re.compile(
    rb"[A-Za-z0-9._%+-]+@(gmail|hotmail|yahoo|outlook|icloud|gmx|web|anthropic)\.[A-Za-z]{2,}",
    re.IGNORECASE,
)
_PSEUDONYM_RE = re.compile(r"author-\d{3}")
_TAM_DIR = Path("data/research/tam_evidence_20261211")


def _has_real_email(raw: bytes) -> bool:
    return b"@" in raw and _REAL_EMAIL_RE.search(raw) is not None


def _collect(node: object, found: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"author", "creator", "player"} and isinstance(value, str):
                found.append(value)
            _collect(value, found)
    elif isinstance(node, list):
        for value in node:
            _collect(value, found)


def test_tam_evidence_authors_are_pseudonymized() -> None:
    paths = sorted(_TAM_DIR.glob("*.json"))
    assert len(paths) == 22
    found: list[str] = []
    for path in paths:
        _collect(json.loads(path.read_text(encoding="utf-8")), found)
    assert len(found) == 484
    assert len(set(found)) >= 200
    assert all(_PSEUDONYM_RE.fullmatch(value) for value in found)


def test_research_data_has_no_real_email_addresses() -> None:
    paths = [
        path
        for path in sorted(Path("data/research").rglob("*"))
        if path.is_file() and path.suffix in {".json", ".jsonl", ".md", ".csv", ".txt"}
    ]
    assert len(paths) > 100
    hits = [str(path) for path in paths if _has_real_email(path.read_bytes())]
    assert hits == []


def test_email_scanner_catches_real_email_next_to_utf8() -> None:
    assert _has_real_email("Müller: Person.One+tag@Gmail.com!".encode())
    assert _has_real_email(b"\xff\xfeuser@outlook.de\x80")
    assert not _has_real_email(b"no at sign here gmail.com")
    assert not _has_real_email(b"user@example.com and @mention")
