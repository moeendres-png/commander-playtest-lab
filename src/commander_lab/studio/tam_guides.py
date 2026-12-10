"""Bind the reviewed local TAM guide starter to exact Oracle identities."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import tam_finder_evidence as evidence
from ._tam_guide import JSON_TEXT
from .tam_discovery import GuideNote, GuideTip, GuideTipSource, Relationship, _https
from .tam_import import TAM_COMMANDER_NAME

_MAX_BYTES = 60_000
_MAX_CARDS = 40


def _record(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        return {}
    return {key: item for key, item in value.items() if isinstance(key, str)}


def _text(value: object) -> str:
    return value if isinstance(value, str) and len(value) <= 700 else ""


def _role(raw: object) -> str:
    tags = set(item for item in raw if isinstance(item, str)) if isinstance(raw, list) else set()
    if tags & {"graveyard_recovery", "refill"}:
        return "recovery"
    if tags & {"combat_protection", "wipe_response", "commander_protection", "blockers"}:
        return "protection"
    if any("fixing" in item or "mana" in item for item in tags):
        return "fixing"
    if tags & {"opponent_turns", "table_pressure", "table_interaction"}:
        return "multiplayer"
    if tags & {"loyalty_growth", "extra_loyalty_activation", "loyalty_cost"}:
        return "counters"
    return "support"


def _link(
    guides: dict[str, object], raw: object
) -> tuple[dict[str, object], Relationship, str] | None:
    if not isinstance(raw, list):
        return None
    best: tuple[dict[str, object], Relationship, str] | None = None
    # One short cited recommendation per card. Being in an example list is
    # weaker than being discussed, and does not drive the Guide Picks filter.
    for item in raw:
        item_row = _record(item)
        source = _record(guides.get(_text(item_row.get("source"))))
        if not source:
            continue
        locator = _text(item_row.get("locator"))
        if item_row.get("relationship") == "discussed":
            return source, "discussed", locator
        if item_row.get("relationship") == "listed_in_example" and best is None:
            best = (source, "listed_in_example", locator)
    return best


def _pack(path: Path | None) -> dict[str, object]:
    try:
        if path is None:
            data = JSON_TEXT.encode("utf-8")
        else:
            with path.open("rb") as stream:
                data = stream.read(_MAX_BYTES + 1)
        if len(data) > _MAX_BYTES:
            return {}
        root = _record(json.loads(data))
    except (OSError, ValueError, RecursionError):
        return {}
    if (
        root.get("schema") != "studio-tam-guide-starter-1"
        or root.get("commander_oracle_name") != TAM_COMMANDER_NAME
    ):
        return {}
    return root


def load_tips(*, path: Path | None = None) -> list[GuideTip]:
    """Curated transfer hypotheses only, attributed to the starter's fixed guide sources."""
    root = _pack(path)
    entries = root.get("strategy_cards")
    if not isinstance(entries, list) or len(entries) > 5:
        return []
    all_sources = _record(root.get("guide_sources"))
    tips: list[GuideTip] = []
    for item in entries:
        row = _record(item)
        refs = row.get("guide")
        if row.get("basis") != "transfer_hypothesis" or not isinstance(refs, list):
            continue
        sources: list[GuideTipSource] = []
        for ref in dict.fromkeys(_text(name) for name in refs[:4]):
            source = _record(all_sources.get(ref))
            label, url = _text(source.get("label")), _text(source.get("url"))
            if label and _https(url):
                sources.append({"title": label, "url": url})
        title, advice = _record(row.get("title")), _record(row.get("advice"))
        title_en, title_de = _text(title.get("en")), _text(title.get("de"))
        advice_en, advice_de = _text(advice.get("en")), _text(advice.get("de"))
        if sources and all((title_en, title_de, advice_en, advice_de)):
            tips.append(
                {
                    "title_en": title_en,
                    "title_de": title_de,
                    "advice_en": advice_en,
                    "advice_de": advice_de,
                    "sources": sources,
                }
            )
    return tips


def load_notes(
    db: sqlite3.Connection, *, path: Path | None = None, oracle_id: str | None = None
) -> tuple[GuideNote, ...]:
    """No catalog import: use only this packaged, authored file and the current read snapshot."""
    root = _pack(path)
    cards = root.get("cards")
    if not isinstance(cards, list) or len(cards) > _MAX_CARDS:
        return ()
    guides = _record(root.get("guide_sources"))
    mechanics_sources = _record(root.get("mechanics_sources"))
    target_name = evidence._exact_observation_name(db, oracle_id) if oracle_id else None
    if oracle_id is not None and target_name is None:
        return ()
    result: list[GuideNote] = []
    for raw in cards:
        card = _record(raw)
        name = _text(card.get("oracle_name"))
        if (target_name is not None and name != target_name) or (
            not name or (canonical_id := evidence._unique_canonical(db, name)) is None
        ):
            continue
        if (oracle_id is not None and canonical_id != oracle_id) or (
            evidence._exact_observation_name(db, canonical_id) != name
        ):
            continue
        link = _link(guides, card.get("guide"))
        mechanics = _record(card.get("mechanics"))
        if link is None:
            continue
        source, relationship, locator = link
        rule_text = _record(mechanics.get("text"))
        note_en, note_de = _text(rule_text.get("en")), _text(rule_text.get("de"))
        title, url = _text(source.get("label")), _text(source.get("url"))
        published = _text(source.get("published_on"))
        observed = _text(source.get("observed_on"))
        if not (note_en and note_de and title and url and (published or observed)):
            continue
        if relationship == "discussed":
            scope_en, scope_de = "Discussed by the guide author", "Vom Guide-Autor erläutert"
        else:
            scope_en, scope_de = (
                "In an example deck, not a rating",
                "In einer Beispielliste, keine Wertung",
            )
        if not published:
            scope_en += " · date checked, not publication date"
            scope_de += " · Prüfdatum, kein Veröffentlichungsdatum"
        if locator:
            scope_en += f" · {locator}"
            scope_de += f" · {locator}"
        proof = _record(mechanics_sources.get(_text(mechanics.get("source"))))
        transfer = _record(card.get("transfer"))
        inference = (
            _record(transfer.get("text")) if transfer.get("basis") == "transfer_hypothesis" else {}
        )
        result.append(
            GuideNote(
                oracle_id=canonical_id,
                name=name,
                role=_role(card.get("roles")),
                note_en=note_en,
                note_de=note_de,
                source_title=title,
                source_url=url,
                source_date=published or observed,
                scope_en=scope_en,
                scope_de=scope_de,
                relationship=relationship,
                mechanics_title=_text(proof.get("label")),
                mechanics_url=_text(proof.get("url")),
                transfer_en=_text(inference.get("en")),
                transfer_de=_text(inference.get("de")),
            )
        )
    return tuple(result)
