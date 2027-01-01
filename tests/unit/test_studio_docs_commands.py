"""Every command line of the Studio page guide parses with the real parser."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from commander_lab.studio.__main__ import _parser

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "STUDIO_PAGES.md"
PREFIX = "python -m commander_lab.studio "


def _commands() -> list[list[str]]:
    found = [
        line.removeprefix(PREFIX)
        for line in DOC.read_text(encoding="utf-8").splitlines()
        if line.startswith(PREFIX)
    ]
    return [shlex.split(re.sub(r"<[^>]*>", "X", line)) for line in found]


def test_the_doc_documents_commands() -> None:
    commands = _commands()
    assert len(commands) >= 4
    assert all(tokens[0] == "--data" for tokens in commands)  # --data before the subcommand


@pytest.mark.parametrize("tokens", _commands(), ids=lambda tokens: " ".join(tokens)[:60])
def test_documented_command_parses(tokens: list[str]) -> None:
    assert _parser().parse_args(tokens).command in tokens


def test_data_after_the_subcommand_is_not_accepted() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["import-scryfall", "cards.json", "--data", "d"])


def test_the_page_table_names_every_page() -> None:
    text = DOC.read_text(encoding="utf-8")
    pages = list((ROOT / "src/commander_lab/studio/static").glob("*.html"))
    assert len(pages) >= 6
    for page in pages:
        assert f"`{page.name}`" in text, page.name
