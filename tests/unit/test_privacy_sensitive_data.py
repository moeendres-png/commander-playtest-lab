"""Guard: no real e-mail addresses or raw author identities in research data."""

from __future__ import annotations

import json
import re
from pathlib import Path

_REAL_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@(gmail|hotmail|yahoo|outlook|icloud|gmx|web|anthropic)\.[A-Za-z]{2,}",
    re.IGNORECASE,
)
_PSEUDONYM_RE = re.compile(r"author-\d{3}")
_TAM_DIR = Path("data/research/tam_evidence_20261211")


def _walk(node: object) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"author", "creator"} and isinstance(value, str):
                assert _PSEUDONYM_RE.fullmatch(value), f"raw {key} identity"
            _walk(value)
    elif isinstance(node, list):
        for value in node:
            _walk(value)


def test_tam_evidence_authors_are_pseudonymized() -> None:
    for path in sorted(_TAM_DIR.glob("*.json")):
        _walk(json.loads(path.read_text(encoding="utf-8")))


def test_research_data_has_no_real_email_addresses() -> None:
    for path in sorted(Path("data/research").rglob("*")):
        if path.is_file() and path.suffix in {".json", ".jsonl", ".md", ".csv", ".txt"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert not _REAL_EMAIL_RE.search(text), f"real e-mail in {path}"
