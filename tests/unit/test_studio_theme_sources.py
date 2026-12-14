"""Only attributed examples link out. No unverified purchase or gameplay data."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


class _ThemeMarkup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.sources: list[tuple[str, str, str]] = []
        self.comparisons: list[tuple[str, str]] = []
        self.section = ""
        self.date = ""
        self.scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = {k: v or "" for k, v in attrs}
        if tag == "section":
            self.section = fields["id"]
        if tag == "article":
            self.date = ""
        if tag == "time":
            self.date = fields["datetime"]
        if tag == "script":
            self.scripts.append(fields["src"])
        if tag == "a" and not fields["href"].startswith("#"):
            assert fields["target"] == "_blank"
            assert {"noopener", "noreferrer"} <= set(fields["rel"].split())
            if fields["href"].startswith("curated_view/index.html#"):
                self.comparisons.append((self.section, fields["href"]))
            else:
                self.sources.append((self.section, self.date, fields["href"]))
        assert tag not in {"form", "iframe", "img", "object", "embed"}


def test_archived_theme_sources_are_dated_and_read_only() -> None:
    page = (STATIC / "theme_sources.html").read_text(encoding="utf-8")
    reader = _ThemeMarkup()
    reader.feed(page)
    assert reader.scripts == ["workspace_locale.js"]
    assert reader.comparisons == [
        ("chulane", "curated_view/index.html#idea-chulane"),
        ("tam", "curated_view/index.html#idea-tam"),
    ]
    assert "B3 mit sechs Spielern" in page and "weder ein Budgetpreis" in page
    assert reader.sources == [
        ("chulane", "2026-04-26", "https://archidekt.com/decks/4359945"),
        (
            "tam",
            "2026-10-08",
            "https://www.nerdleagues.com/blog/tam-the-possibility-edh-deck-guide",
        ),
        ("tam", "2026-11-19", "https://decks.foiltilt.com/treaty-violation/"),
    ]
    assert "EDHREC B4 variant" in page and "kein bestätigtes Autoren-Bracket" in page
    assert "B5 remains unresolved" in page and "B5 bleibt hier ungeklärt" in page
    assert "Author intent is unverified" in page and "nicht verifiziert" in page


def test_finder_and_tam_dialog_offer_a_separate_source_view() -> None:
    for name, anchor in (
        ("index.html", 'href="theme_sources.html"'),
        ("tam_abilities.js", '#tam"'),
    ):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert text.count("theme_sources.html") == 1
        assert anchor in text and "curated_view/index.html" in text
        assert "Deckideen · Quellen" in text and "Deck ideas · sources" in text
