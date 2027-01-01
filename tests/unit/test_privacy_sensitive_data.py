"""Guard: no real e-mail addresses in the committed data."""

from __future__ import annotations

import re
from pathlib import Path

_REAL_EMAIL_RE = re.compile(
    rb"[A-Za-z0-9._%+-]+@(gmail|hotmail|yahoo|outlook|icloud|gmx|web|anthropic)\.[A-Za-z]{2,}",
    re.IGNORECASE,
)


def _has_real_email(raw: bytes) -> bool:
    return b"@" in raw and _REAL_EMAIL_RE.search(raw) is not None


def test_committed_data_has_no_real_email_addresses() -> None:
    paths = [
        path
        for path in sorted(Path("data").rglob("*"))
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
