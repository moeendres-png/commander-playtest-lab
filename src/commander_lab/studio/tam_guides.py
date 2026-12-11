"""Bind the reviewed local TAM guide starter to exact Oracle identities."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from . import tam_finder_evidence as evidence
from ._tam_guide import JSON_TEXT
from .tam_discovery import (
    JOBS,
    GuideNote,
    GuideTip,
    GuideTipSource,
    Job,
    Relationship,
    Role,
    _GuideOrderObservation,
    _GuideOrderRelationship,
    _https,
)
from .tam_import import TAM_COMMANDER_NAME

_MAX_BYTES = 60_000
_MAX_CARDS = 40


def _record(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        return {}
    return {key: item for key, item in value.items() if isinstance(key, str)}


def _text(value: object) -> str:
    return value if isinstance(value, str) and len(value) <= 700 else ""


# Closed authored tags. In particular, "makes mana" is not colour fixing;
# a restricted coloured mode and a colourless mode can coexist on one card.
_TAG_ROLES: dict[str, Role] = {
    "unrestricted_fixing": "fixing",
    "green_blue_fixing": "fixing",
    "opponent_dependent_fixing": "conditional_fixing",
    "conditional_unrestricted_fixing": "conditional_fixing",
    "permanent_color_fixing": "conditional_fixing",
    "land_search_fixing": "conditional_fixing",
    "legendary_spell_fixing": "restricted_fixing",
    "planeswalker_only_fixing": "restricted_fixing",
    "red_mana": "red_mana",
    "colorless_mana": "colorless_mana",
    "combat_protection": "protection",
    "wipe_response": "protection",
    "commander_protection": "protection",
    "blockers": "protection",
    "graveyard_recovery": "recovery",
    "refill": "card_advantage",
    "card_draw": "card_advantage",
    "card_selection": "card_selection",
    "creature_board_control": "board_control",
    "combat_interaction": "interaction",
    "table_interaction": "interaction",
    "loyalty_growth": "counters",
    "extra_loyalty_activation": "counters",
    "loyalty_cost": "counters",
    "table_pressure": "finisher",
}


def _tags(raw: object) -> tuple[str, ...]:
    return tuple(tag for tag in raw if isinstance(tag, str)) if isinstance(raw, list) else ()


def _roles(tags: tuple[str, ...]) -> tuple[Role, ...]:
    return tuple(dict.fromkeys(_TAG_ROLES[tag] for tag in tags if tag in _TAG_ROLES))


def _link(
    guides: dict[str, object], raw: object, tags: tuple[str, ...]
) -> tuple[dict[str, object], Relationship, str, tuple[Role, ...], str, str] | None:
    if not isinstance(raw, list):
        return None
    best: tuple[dict[str, object], Relationship, str, tuple[Role, ...], str, str] | None = None
    for item in raw:
        item_row = _record(item)
        source = _record(guides.get(_text(item_row.get("source"))))
        title, url = _text(source.get("label")), _text(source.get("url"))
        day = _text(source.get("published_on")) or _text(source.get("observed_on"))
        try:
            dated = date.fromisoformat(day).isoformat() == day
        except ValueError:
            continue
        if not title or not _https(url) or not dated:
            continue
        locator = _text(item_row.get("locator"))
        relationship = item_row.get("relationship")
        if relationship == "recommended_for_role":
            recommendation = _record(item_row.get("recommendation"))
            raw_tags = recommendation.get("tags")
            wanted = _tags(raw_tags)
            why = _record(recommendation.get("why"))
            why_en, why_de = _text(why.get("en")), _text(why.get("de"))
            if (
                isinstance(raw_tags, list)
                and len(raw_tags) == len(wanted)
                and wanted
                and all(tag in tags and tag in _TAG_ROLES for tag in wanted)
                and locator.strip()
                and _text(source.get("context")).strip()
                and why_en.strip()
                and why_de.strip()
            ):
                return source, "recommended_for_role", locator, _roles(wanted), why_en, why_de
        elif relationship == "discussed":
            if best is None or best[1] == "listed_in_example":
                best = (source, "discussed", locator, (), "", "")
        elif relationship == "listed_in_example" and best is None:
            best = (source, "listed_in_example", locator, (), "", "")
    return best


def _citation_identity(url: str) -> str | None:
    """Canonical HTTPS authority only; retain the exact rest of the citation."""
    if not _https(url):
        return None
    parsed = urlsplit(url)
    hostname, authority = parsed.hostname, parsed.netloc
    if not hostname or "\\" in authority:
        return None
    if authority.startswith("["):
        bracketed_host, separator, port = authority.partition("]")
        raw_host, host = bracketed_host + separator, f"[{hostname}]"
    else:
        raw_host, separator, raw_port = authority.partition(":")
        host, port = hostname, separator + raw_port
    if raw_host.lower() != host.lower() or (
        port not in ("", ":") and (not port.startswith(":") or parsed.port != 443)
    ):
        return None
    _scheme, separator, after_scheme = url.partition("://")
    if not separator or not after_scheme.startswith(authority):
        return None
    # urlunsplit would also drop empty query/fragment delimiters. Preserve
    # every byte past the original authority, even an empty '?' or '#'.
    return f"https://{host}{after_scheme[len(authority) :]}"


def _order_observations(
    guides: dict[str, object],
    raw: object,
    tags: tuple[str, ...],
    oracle_id: str,
    displayed_url: str,
    displayed_locator: str,
) -> tuple[_GuideOrderObservation, ...]:
    """Use only the displayed recommendation but keep contradictory labels on that citation."""
    citation = _citation_identity(displayed_url)
    if citation is None or not isinstance(raw, list):
        return ()
    result: list[_GuideOrderObservation] = []
    for item in raw:
        row = _record(item)
        relationship = row.get("relationship")
        source = _record(guides.get(_text(row.get("source"))))
        url, label = _text(source.get("url")), _text(source.get("label"))
        locator = _text(row.get("locator"))
        if _citation_identity(url) != citation or locator.strip() != displayed_locator.strip():
            continue
        observed = _text(source.get("observed_on"))
        try:
            checked_on = date.fromisoformat(observed)
        except ValueError:
            continue
        if observed != checked_on.isoformat():
            continue
        if relationship == "recommended_for_role" and _link(guides, [item], tags):
            classified: _GuideOrderRelationship = "recommended"
        elif relationship == "conditional":
            classified = "conditional"
        elif relationship == "discussed":
            classified = "discussed"
        elif relationship == "mention":
            classified = "mention"
        elif relationship == "listed_in_example":
            classified = "listed_in_example"
        else:
            continue
        result.append(
            _GuideOrderObservation(oracle_id, citation, label, locator, checked_on, classified)
        )
    return tuple(result)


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
    guide_card_names = Counter(_text(_record(row).get("oracle_name")) for row in cards)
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
        # Legacy entries bind by unique canonical name; newer records carry a pinned ID too.
        if "oracle_id" in card and card["oracle_id"] != canonical_id:
            continue
        tags = _tags(card.get("roles"))
        roles = _roles(tags)
        link = _link(guides, card.get("guide"), tags)
        mechanics = _record(card.get("mechanics"))
        if link is None:
            continue
        source, relationship, locator, pick_roles, why_en, why_de = link
        rule_text = _record(mechanics.get("text"))
        note_en, note_de = _text(rule_text.get("en")), _text(rule_text.get("de"))
        title, url = _text(source.get("label")), _text(source.get("url"))
        published = _text(source.get("published_on"))
        observed = _text(source.get("observed_on"))
        if not (note_en.strip() and note_de.strip() and title and url and (published or observed)):
            continue
        if relationship == "recommended_for_role":
            scope_en, scope_de = (
                "Recommended for this role in the author's build; no verified 6\u20138-seat results",
                "Für diese Rolle im Deck des Autors empfohlen; keine belegten Partien mit 6\u20138 Sitzen",
            )
        elif relationship == "discussed":
            scope_en, scope_de = "Discussed by the guide author", "Vom Guide-Autor erläutert"
        else:
            scope_en, scope_de = (
                "In an example deck, not a rating",
                "In einer Beispielliste, keine Wertung",
            )
        brackets = source.get("brackets")
        if (
            relationship == "recommended_for_role"
            and isinstance(brackets, list)
            and all(type(bracket) is int and 1 <= bracket <= 5 for bracket in brackets)
            and brackets
        ):
            label = "/".join(str(bracket) for bracket in brackets)
            scope_en += f" · Guide bracket: {label}"
            scope_de += f" · Bracket im Guide: {label}"
        if not published:
            scope_en += " · date checked, not publication date"
            scope_de += " · Prüfdatum, kein Veröffentlichungsdatum"
        if locator:
            scope_en += f" · {locator}"
            scope_de += f" · {locator}"
        proof = _record(mechanics_sources.get(_text(mechanics.get("source"))))
        profile = _record(card.get("job_profile"))
        raw_jobs = profile.get("jobs")
        # A reviewed job is a mechanical classification, not the author's recommendation.
        jobs: tuple[Job, ...] = ()
        if (
            guide_card_names[name] == 1
            and profile.get("oracle_id") == canonical_id
            and _text(proof.get("label")).strip()
            and _https(_text(proof.get("url")))
            and isinstance(raw_jobs, list)
            and all(isinstance(job, str) and job in JOBS for job in raw_jobs)
        ):
            jobs = tuple(job for job in JOBS if job in raw_jobs)
        transfer = _record(card.get("transfer"))
        inference = (
            _record(transfer.get("text")) if transfer.get("basis") == "transfer_hypothesis" else {}
        )
        result.append(
            GuideNote(
                oracle_id=canonical_id,
                name=name,
                role=next(iter(roles), "support"),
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
                roles=roles,
                jobs=jobs,
                pick_roles=pick_roles,
                why_en=why_en,
                why_de=why_de,
                order_observations=_order_observations(
                    guides, card.get("guide"), tags, canonical_id, url, locator
                )
                if relationship == "recommended_for_role" and guide_card_names[name] == 1
                else (),
            )
        )
    return tuple(result)
