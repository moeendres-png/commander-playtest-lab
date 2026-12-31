"""Recorded games: what a spectator of a simulated game sees.

A game is played by the rules engine (XMage, the only rules authority) with the Lab's own
pilots on every seat. This module only writes down what happens: for every decision the
engine asks for, the board as the engine published it and the option the pilot chose.
Nothing here decides a rule, and nothing here is played back into the engine.

The log is a line-per-entry JSON file in ``games/`` of the Studio data folder (outside the
repository). A game log is a ``SIMULATED_RESULT``: one seed, one set of pilots. It says
what happened in this game, not how strong a deck is. A game with a human seat (``human_seats``
in the header) is a ``PLAYED_GAME`` (#1662): its own cohort, which no simulation figure, card
evaluation or aggregate counts (``game_cohort``).
"""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import html
import itertools
import json
import re
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from functools import lru_cache
from pathlib import Path
from typing import IO, Protocol, cast

from commander_lab.engine.rules.full_game_pilot.common import (
    FULL_GAME_SHUTDOWN_ALREADY_EXITED,
    FULL_GAME_SHUTDOWN_FORCED_KILL,
    FULL_GAME_SHUTDOWN_UNACKED_EXIT,
)

from .store import DataClass, now_utc

UNCLEAN_SHUTDOWN_DISPOSITIONS: frozenset[str] = frozenset(
    {
        FULL_GAME_SHUTDOWN_FORCED_KILL,
        FULL_GAME_SHUTDOWN_UNACKED_EXIT,
        FULL_GAME_SHUTDOWN_ALREADY_EXITED,
    }
)

LOG_SCHEMA = "studio-game-log-1"
GAMES_FOLDER = "games"
STALE_SECONDS = 600.0
_GAME_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,79}")
# Batch workers write stderr for a group of seeds, without an individual game log.
_BATCH_WORKER_ID = re.compile(r"batch-[0-9]+-[a-z0-9-]+-chunk-s-?[0-9]+")
_TAG = re.compile(r"<[^>]{0,400}>")
_SPACE = re.compile(r"\s+")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
_COLORS = ("white", "blue", "black", "red", "green", "colorless")


# The cohorts a game log can belong to (#1662). ``UNKNOWN``: the header's cohort fields cannot be
# read; such a log is counted in neither cohort (fail-closed) and is shown apart.
COHORT_SIMULATED = DataClass.SIMULATED_RESULT.value
COHORT_PLAYED = DataClass.PLAYED_GAME.value
COHORT_UNKNOWN = DataClass.UNKNOWN.value
HUMAN_PILOT_LABEL = "Mensch"


class DecisionPolicy(Protocol):
    def decide(self, decision: dict[str, object]) -> dict[str, object]: ...


def games_folder(data_folder: str | Path) -> Path:
    folder = Path(data_folder) / GAMES_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _checked_id(game_id: str) -> str:
    if not _GAME_ID.fullmatch(game_id):
        raise ValueError("a game id is lower-case letters, digits, '-' and '_'")
    return game_id


def free_game_id(data_folder: str | Path, wanted: str) -> str:
    """A game id made from ``wanted`` that no recorded game uses yet."""
    base = re.sub(r"[^a-z0-9]+", "-", wanted.casefold()).strip("-")[:70] or "partie"
    folder = games_folder(data_folder)
    taken = {path.name.split(".jsonl", 1)[0] for path in folder.iterdir()}
    game_id, number = base, 2
    while game_id in taken:
        game_id = f"{base}-{number}"
        number += 1
    return game_id


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


_PLAIN_CACHE: dict[str, str] = {}
_PLAIN_CACHE_LIMIT = 8192


def _plain_str(text: str) -> str:
    return _SPACE.sub(" ", html.unescape(_TAG.sub(" ", text))).strip()


def _plain(value: object) -> str:
    """Engine texts carry markup for XMage's own client; the log keeps the words only."""
    if not isinstance(value, str):
        return ""
    cached = _PLAIN_CACHE.get(value)
    if cached is not None:
        return cached
    cleaned = _plain_str(value)
    if len(_PLAIN_CACHE) >= _PLAIN_CACHE_LIMIT:
        _PLAIN_CACHE.clear()
    _PLAIN_CACHE[value] = cleaned
    return cleaned


def _whole(value: object) -> int | None:
    return value if type(value) is int else None


def _items(value: object) -> list[dict[str, object]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _is_face_down(card: Mapping[str, object]) -> bool:
    """True unless ``face_down`` is absent or explicitly ``False`` (fail closed)."""
    return "face_down" in card and card["face_down"] is not False


def _card_name(card: Mapping[str, object]) -> str:
    if _is_face_down(card):
        return "(verdeckt)"
    return _plain(card.get("name")) or "?"


def _permanent(card: Mapping[str, object], ids: bool) -> dict[str, object]:
    face_down = _is_face_down(card)
    row: dict[str, object] = {
        "name": "(verdeckt)" if face_down else (_plain(card.get("name")) or "?"),
        "tapped": card.get("tapped") is True,
    }
    controller_seat = card.get("controller_seat")
    if ids and type(controller_seat) is int:
        row["controller_seat"] = controller_seat
    # no id for a face-down permanent: it would link it to the card seen face up before
    object_id = _text(card.get("object_id"))
    if ids and object_id and not face_down:
        row["object_id"] = object_id
    power = card.get("power")
    if type(power) is int:
        row["power"] = power
    toughness = card.get("toughness")
    if type(toughness) is int:
        row["toughness"] = toughness
    damage = card.get("damage")
    if type(damage) is int:
        row["damage"] = damage
    raw_counters = card.get("counters")
    if isinstance(raw_counters, list) and raw_counters:
        counters: dict[str, object] = {}
        for entry in raw_counters:
            if isinstance(entry, dict):
                count = entry.get("count")
                if type(count) is int and count:
                    counters[str(entry.get("type"))] = count
        if counters:
            row["counters"] = counters
    if card.get("is_token") is True:
        row["is_token"] = True
    return row


def _player(player: Mapping[str, object], ids: bool = False) -> dict[str, object]:
    raw_exile = player.get("exile")
    exile_cards = (
        [_card_name(card) for card in raw_exile if isinstance(card, dict)]
        if isinstance(raw_exile, list)
        else []
    )
    raw_battlefield = player.get("battlefield")
    raw_graveyard = player.get("graveyard")
    raw_command = player.get("command")
    poison = player.get("poison_counters")
    exile_count = player.get("exile_count")
    row: dict[str, object] = {
        "seat": _whole(player.get("seat")),
        "life": _whole(player.get("life")),
        "poison": (poison if type(poison) is int else None) or 0,
        "hand_count": _whole(player.get("hand_count")),
        "library_count": _whole(player.get("library_count")),
        "lost": player.get("has_lost") is True,
        "won": player.get("has_won") is True,
        "battlefield": (
            [_permanent(card, ids) for card in raw_battlefield if isinstance(card, dict)]
            if isinstance(raw_battlefield, list)
            else []
        ),
        "graveyard": (
            [_card_name(card) for card in raw_graveyard if isinstance(card, dict)]
            if isinstance(raw_graveyard, list)
            else []
        ),
        "command": (
            [_card_name(card) for card in raw_command if isinstance(card, dict)]
            if isinstance(raw_command, list)
            else []
        ),
        "exile_count": (exile_count if type(exile_count) is int else None) or len(exile_cards),
        "exile": exile_cards,
    }
    in_range = player.get("in_range")
    if isinstance(in_range, bool):
        row["in_range"] = in_range
    if "hand" in player:
        raw_hand = player.get("hand")
        row["hand"] = (
            [_card_name(card) for card in raw_hand if isinstance(card, dict)]
            if isinstance(raw_hand, list)
            else []
        )
    pool = player.get("mana_pool")
    if isinstance(pool, dict):
        mana = {color: val for color in _COLORS if type(val := pool.get(color)) is int and val}
        if mana:
            row["mana_pool"] = mana
    return row


def _active_seat(state: Mapping[str, object]) -> int | None:
    active = state.get("active_player_id")
    for player in _items(state.get("players")):
        if active is not None and player.get("player_id") == active:
            return _whole(player.get("seat"))
    return None


def _picked_ids(
    decision: Mapping[str, object], response: Mapping[str, object]
) -> list[dict[str, str]]:
    """Per chosen option, the ids of face-up permanents its metadata names (public objects)."""
    raw_state = decision.get("pilot_state")
    state: Mapping[str, object] = raw_state if isinstance(raw_state, Mapping) else {}
    face_up = {
        str(card.get("object_id"))
        for player in _items(state.get("players"))
        for card in _items(player.get("battlefield"))
        if card.get("object_id") and card.get("face_down") is not True
    }
    by_id = {
        str(option.get("option_id")): option for option in _items(decision.get("legal_options"))
    }
    picked: list[dict[str, str]] = []
    for key in ("selected_option_ids", "ordering"):
        raw = response.get(key)
        for option_id in raw if isinstance(raw, list) else []:
            metadata = by_id.get(str(option_id), {}).get("metadata")
            facts = metadata if isinstance(metadata, Mapping) else {}
            picked.append(
                {
                    name: str(facts[name])
                    for name in ("object_id", "blocker_id", "attacker_id")
                    if str(facts.get(name)) in face_up
                }
            )
    return picked


def _combat_ids(
    decision: Mapping[str, object], response: Mapping[str, object], chosen: list[str], ids: bool
) -> list[dict[str, str]]:
    """``_picked_ids`` for a game that logs ids (a human seat), else none per chosen option."""
    return _picked_ids(decision, response) if ids else [{} for _ in chosen]


def _parse_combat_declaration(
    decision_class: str, chosen: list[str], picked: Sequence[Mapping[str, str]]
) -> dict[str, list[dict[str, str]]]:
    attacks: list[dict[str, str]] = []
    blocks: list[dict[str, str]] = []
    for text, ids in zip(chosen, picked, strict=True):
        if decision_class == "declare_attacker" and " attacks " in text:
            parts = text.split(" attacks ", 1)
            attacker = parts[0].split(" — ")[-1].strip()
            target = parts[1].strip()
            own = {"attacker_id": ids["object_id"]} if "object_id" in ids else {}
            attacks.append({"attacker": attacker, "target": target, **own})
        elif decision_class == "declare_blocker" and " blocks " in text:
            parts = text.split(" blocks ", 1)
            blocker = parts[0].split(" — ")[-1].strip()
            attacker = parts[1].strip()
            blocks.append({"blocker": blocker, "attacker": attacker, **ids})
    result: dict[str, list[dict[str, str]]] = {}
    if attacks:
        result["attacks"] = attacks
    if blocks:
        result["blocks"] = blocks
    return result


_COMBAT_CLASSES = frozenset({"declare_attacker", "declare_blocker"})
_PUBLIC_ZONES = frozenset({"battlefield", "graveyard", "stack", "command"})
# actions that put a card face down, which names it to nobody (CR 708, 702.143)
_FACE_DOWN_ACTION = re.compile(
    r"(?<![a-z0-9])(?:morph|megamorph|disguise|foretell|cloak|manifest|face[\s_-]*down)(?![a-z0-9])",
    re.IGNORECASE,
)
_FACE_DOWN_META_FLAGS = ("face_down", "cast_face_down", "face_down_cast", "hidden_cast")
_FACE_DOWN_META_FIELDS = (
    "casting_method",
    "special_action",
    "ability_type",
    "cast_mode",
    "action_kind",
)


def _is_face_down_option(option: Mapping[str, object] | None) -> bool:
    """True when an engine option carries face-down or hidden-cast metadata/type."""
    if not isinstance(option, Mapping):
        return False
    opt_type = _text(option.get("option_type"))
    if opt_type and _FACE_DOWN_ACTION.search(opt_type):
        return True
    metadata = option.get("metadata")
    if not isinstance(metadata, Mapping):
        return False
    if any(metadata.get(flag) is True for flag in _FACE_DOWN_META_FLAGS):
        return True
    for field in _FACE_DOWN_META_FIELDS:
        val = _text(metadata.get(field))
        if val and _FACE_DOWN_ACTION.search(val):
            return True
    return False


def _public_exile_ids(decision: Mapping[str, object]) -> set[str]:
    """Object ids shown face-up in any seat's ``pilot_state.players[].exile``."""
    raw_state = decision.get("pilot_state")
    if not isinstance(raw_state, Mapping):
        return set()
    ids: set[str] = set()
    for player in _items(raw_state.get("players")):
        for item in _items(player.get("exile")):
            if "face_down" in item and item["face_down"] is not False:
                continue
            oid = _text(item.get("object_id"))
            if oid:
                ids.add(oid)
    return ids


def _public_stack_ids(decision: Mapping[str, object]) -> set[str]:
    """Object ids shown face-up with a public name in ``pilot_state.stack``."""
    raw_state = decision.get("pilot_state")
    if not isinstance(raw_state, Mapping):
        return set()
    ids: set[str] = set()
    for item in _items(raw_state.get("stack")):
        if "face_down" in item and item["face_down"] is not False:
            continue
        if _card_name(item) in {"?", "(verdeckt)"}:
            continue
        oid = _text(item.get("object_id"))
        if oid:
            ids.add(oid)
    return ids


def _public_object_ids(decision: Mapping[str, object]) -> set[str]:
    """Object ids published face-up in public zones of ``pilot_state``."""
    raw_state = decision.get("pilot_state")
    if not isinstance(raw_state, Mapping):
        return set()
    ids: set[str] = set()
    for item in _items(raw_state.get("stack")):
        if "face_down" in item and item["face_down"] is not False:
            continue
        oid = _text(item.get("object_id"))
        if oid:
            ids.add(oid)
    for player in _items(raw_state.get("players")):
        for zone in ("battlefield", "graveyard", "command", "exile"):
            for item in _items(player.get(zone)):
                if "face_down" in item and item["face_down"] is not False:
                    continue
                oid = _text(item.get("object_id"))
                if oid:
                    ids.add(oid)
    return ids


def _is_private_selection(decision: Mapping[str, object], response: Mapping[str, object]) -> bool:
    """True when the answer picked cards out of a hidden zone or cast/acted face down.

    The engine facts decide it, no rule: the bridge's own marker of a London-mulligan bottom pick
    (``context.bottom_of_library_selection``), an option whose metadata/type marks a face-down or
    hidden cast, or a ``choose_object``/``target`` answer whose chosen options the engine places
    outside a published public zone (``metadata.zone``). Because the bridge omits
    ``metadata.face_down`` on option objects, an ``exiled`` or ``stack`` option counts as private
    unless its ``object_id`` appears face-up in ``pilot_state``. A zone the engine did not name
    counts as hidden (conservative).
    """
    context = decision.get("context")
    if isinstance(context, Mapping) and context.get("bottom_of_library_selection") is True:
        return True
    picked: set[str] = set()
    for key in ("selected_option_ids", "ordering"):
        raw = response.get(key)
        if isinstance(raw, list):
            picked.update(str(item) for item in raw)
    by_id = {
        str(option.get("option_id")): option for option in _items(decision.get("legal_options"))
    }
    for option_id in picked:
        if _is_face_down_option(by_id.get(option_id)):
            return True
    if decision.get("decision_class") not in {"choose_object", "target"}:
        return False
    public_exile: set[str] | None = None
    public_stack: set[str] | None = None
    for option_id in picked:
        metadata = by_id.get(option_id, {}).get("metadata")
        zone = metadata.get("zone") if isinstance(metadata, Mapping) else None
        if zone == "exiled":
            if public_exile is None:
                public_exile = _public_exile_ids(decision)
            oid = _text(metadata.get("object_id")) if isinstance(metadata, Mapping) else None
            if not (oid and oid in public_exile):
                return True
        elif zone == "stack":
            if public_stack is None:
                public_stack = _public_stack_ids(decision)
            oid = _text(metadata.get("object_id")) if isinstance(metadata, Mapping) else None
            if not (oid and oid in public_stack):
                return True
        elif not (isinstance(zone, str) and zone in _PUBLIC_ZONES):
            return True
    return False


SERIES_BUFFER_BYTES = 65_536
SERIES_GZIP_COMPRESSLEVEL = 1
DEFAULT_GZIP_COMPRESSLEVEL = 9


def _published_object_labels(decision: Mapping[str, object]) -> dict[str, str]:
    """Display labels for published ``pilot_state`` objects indexed by engine ``object_id``.

    Reads only public card characteristics (``face_down`` and ``name`` via :func:`_card_name`),
    never ``private_identity``.
    """
    raw_state = decision.get("pilot_state")
    if not isinstance(raw_state, Mapping):
        return {}
    labels: dict[str, str] = {}
    for item in _items(raw_state.get("stack")):
        oid = _text(item.get("object_id"))
        if oid:
            labels.setdefault(oid, _card_name(item))
    for player in _items(raw_state.get("players")):
        for zone in ("battlefield", "graveyard", "command", "exile", "hand"):
            for item in _items(player.get(zone)):
                oid = _text(item.get("object_id"))
                if oid:
                    labels.setdefault(oid, _card_name(item))
    return labels


def _fallback_option_label(
    oid: str,
    raw_label: str,
    option: Mapping[str, object] | None,
    published: Mapping[str, str],
) -> str:
    """Resolve a readable label when an engine option carries an empty string or raw UUID (#1651)."""
    if option is not None:
        metadata = option.get("metadata")
        if isinstance(metadata, Mapping):
            if metadata.get("face_down") is True:
                return "(verdeckt)"
            meta_name = _plain(metadata.get("name"))
            if meta_name and not _UUID.fullmatch(meta_name):
                return meta_name
            meta_oid = _text(metadata.get("object_id"))
            if meta_oid and meta_oid in published:
                return published[meta_oid]
    if oid in published:
        return published[oid]
    if _UUID.fullmatch(raw_label):
        return published.get(raw_label, "?")
    if _UUID.fullmatch(oid):
        return "?"
    return oid


def _resolve_options(
    decision: Mapping[str, object], response: Mapping[str, object]
) -> tuple[int, list[str]]:
    by_id = {
        str(option.get("option_id")): option for option in _items(decision.get("legal_options"))
    }
    published: dict[str, str] | None = None
    chosen: list[str] = []
    for key in ("selected_option_ids", "ordering"):
        picked = response.get(key)
        for option_id in picked if isinstance(picked, list) else []:
            oid = str(option_id)
            option = by_id.get(oid)
            label = _plain(option.get("label")) if option is not None else ""
            if not label or _UUID.fullmatch(label):
                if published is None:
                    published = _published_object_labels(decision)
                label = _fallback_option_label(oid, label, option, published)
            chosen.append(label or ("?" if _UUID.fullmatch(oid) else oid))
    return len(by_id), chosen


def _declined(decision: Mapping[str, object], response: Mapping[str, object]) -> bool:
    """The engine's own "no" of a yes/no question, whatever its label says ("To hand")."""
    picked = response.get("selected_option_ids")
    for option in _items(decision.get("legal_options")):
        if isinstance(picked, list) and option.get("option_id") in picked:
            metadata = option.get("metadata")
            return isinstance(metadata, dict) and metadata.get("value") is False
    return False


def _build_frame(
    number: int,
    decision: Mapping[str, object],
    response: Mapping[str, object],
    *,
    option_count: int,
    chosen: list[str],
    combat: Mapping[str, object] | None = None,
    ids: bool,
) -> dict[str, object]:
    raw_state = decision.get("pilot_state")
    state: Mapping[str, object] = raw_state if isinstance(raw_state, dict) else {}
    raw_players = state.get("players")
    raw_stack = state.get("stack")
    dc = _text(decision.get("decision_class")) or "?"
    frame: dict[str, object] = {
        "kind": "frame",
        "n": number,
        "turn": _whole(state.get("turn_number")),
        "phase": _text(state.get("phase")),
        "step": _text(state.get("step")),
        "active_seat": _active_seat(state),
        "seat": _whole(decision.get("seat")),
        "decision_class": dc,
        "prompt": _plain(decision.get("prompt")),
        "options": option_count,
        "chosen": chosen,
        "players": (
            [_player(player, ids) for player in raw_players if isinstance(player, dict)]
            if isinstance(raw_players, list)
            else []
        ),
        "stack": (
            [_card_name(item) for item in raw_stack if isinstance(item, dict)]
            if isinstance(raw_stack, list)
            else []
        ),
    }
    for key in ("numeric_choice", "numeric_choices"):
        if response.get(key) is not None:
            frame[key] = response.get(key)
    if _is_private_selection(decision, response):
        # A pick of the deciding seat's own hand cards stays hidden from the other seats while
        # the game runs (see redact_frame_for_human_seats).
        frame["private_selection"] = True
    if ids and dc == "choose_use" and _declined(decision, response):
        frame["declined"] = True
    source = decision.get("source_object")
    if isinstance(source, dict):
        source_plain = _plain(source.get("source_name")) or _plain(source.get("name"))
        if source_plain:
            if source.get("face_down") is True:
                frame["source"] = "(verdeckt)"
            else:
                frame["source"] = source_plain
                source_id = _text(source.get("source_object_id")) or _text(source.get("object_id"))
                if not source_id or source_id not in _public_object_ids(decision):
                    frame["source_private"] = True
    if dc in {"target", "choose_object"} and chosen:
        frame["targets"] = list(chosen)
        picked = _combat_ids(decision, response, chosen, ids)
        target_ids = [row["object_id"] for row in picked if "object_id" in row]
        if target_ids:
            frame["target_ids"] = target_ids
    if combat is not None:
        frame["combat"] = dict(combat)
    elif dc in _COMBAT_CLASSES:
        picked = _combat_ids(decision, response, chosen, ids)
        immediate = _parse_combat_declaration(dc, chosen, picked)
        if immediate:
            frame["combat"] = immediate
    return frame


def frame_of(
    number: int,
    decision: Mapping[str, object],
    response: Mapping[str, object],
    *,
    combat: Mapping[str, object] | None = None,
    ids: bool = False,
) -> dict[str, object]:
    """One log entry: the published board at a decision and what the pilot answered.

    ``ids`` adds what only the play page needs: the public board ids it marks combat and targets
    with, and whether an offer was declined. Only a game with a human seat logs them (they would grow every simulation log).
    """
    option_count, chosen = _resolve_options(decision, response)
    return _build_frame(
        number,
        decision,
        response,
        option_count=option_count,
        chosen=chosen,
        combat=combat,
        ids=ids,
    )


def game_cohort(header: object) -> str:
    """The cohort of a game log from its header: ``SIMULATED_RESULT``, ``PLAYED_GAME`` or ``UNKNOWN``.

    A game is ``PLAYED_GAME`` when its header says so (``data_class``), names a human seat
    (``human_seats`` a non-empty list of seat numbers) or seats a human pilot (a seat row with
    ``pilot`` "Mensch"). The last two also recognise logs written before #1662, whose header
    still says ``SIMULATED_RESULT``: no backfill is needed. ``human_seats: []`` (written for a
    non-default timeout without a human) is no human seat. A header whose cohort fields cannot
    be read (no mapping, ``human_seats`` not a list of seat numbers, a seat list that is no list
    or holds a row that is no mapping, a ``data_class`` that is neither cohort) is ``UNKNOWN`` and never read as a simulation. A
    header without ``data_class`` and without a human seat stays a simulation (older logs).
    """
    if not isinstance(header, Mapping):
        return COHORT_UNKNOWN
    data_class = header.get("data_class")
    if data_class == COHORT_PLAYED:
        return COHORT_PLAYED
    unknown = data_class is not None and data_class != COHORT_SIMULATED
    raw_humans = header.get("human_seats")
    if raw_humans is not None:
        if not isinstance(raw_humans, list) or any(type(s) is not int for s in raw_humans):
            unknown = True
        elif raw_humans:
            return COHORT_PLAYED
    raw_seats = header.get("seats")
    if raw_seats is not None and not isinstance(raw_seats, list):
        unknown = True
    for row in raw_seats if isinstance(raw_seats, list) else []:
        if not isinstance(row, Mapping):
            unknown = True  # a seat row that is no mapping cannot say whether a human sat there
        elif row.get("pilot") == HUMAN_PILOT_LABEL:
            return COHORT_PLAYED
    return COHORT_UNKNOWN if unknown else COHORT_SIMULATED


def played_seats(header: object) -> list[int]:
    """The seat numbers (0-based) a human sits on, from the header's own fields, sorted.

    The union of ``human_seats`` (a list of seat numbers) and every seat row whose ``pilot`` is
    "Mensch". Anything unreadable adds nothing; the page then names no seat rather than a guess.
    """
    if not isinstance(header, Mapping):
        return []
    seats: set[int] = set()
    raw_humans = header.get("human_seats")
    if isinstance(raw_humans, list):
        seats.update(s for s in raw_humans if type(s) is int)
    raw_rows = header.get("seats")
    for row in raw_rows if isinstance(raw_rows, list) else []:
        if (
            isinstance(row, Mapping)
            and row.get("pilot") == HUMAN_PILOT_LABEL
            and type(row.get("seat")) is int
        ):
            seats.add(row["seat"])
    return sorted(seats)


def header_table_size(header: object) -> int | None:
    """The table size a header names (#1661): the number of its seat rows, or None.

    The rule of the card evaluation (``card_outcomes._table_size``, #1683; a test holds both
    equal): only a complete seat list counts, a non-empty list of mappings that each carry an
    integer seat, numbered 0 .. n-1 without gaps or repeats. Anything else is unknown: the size
    is never guessed from the seats that happen to be readable.
    """
    rows = header.get("seats") if isinstance(header, Mapping) else None
    if not isinstance(rows, list) or not rows:
        return None
    seats: list[int] = []
    for row in rows:
        seat = row.get("seat") if isinstance(row, Mapping) else None
        if type(seat) is not int:
            return None
        seats.append(seat)
    return len(seats) if sorted(seats) == list(range(len(seats))) else None


def cohort_fields(header: object) -> dict[str, object]:
    """The read fields the pages show instead of guessing (#1662): ``cohort`` (see
    ``game_cohort``), for a ``PLAYED_GAME`` ``played_seats`` (empty otherwise) and the
    ``table_size`` of the header (``header_table_size``, None when unknown, #1661): a 4-, 5- and
    6-seat game are three cohorts of the evaluation, so the page names the size."""
    cohort = game_cohort(header)
    return {
        "cohort": cohort,
        "played_seats": played_seats(header) if cohort == COHORT_PLAYED else [],
        "table_size": header_table_size(header),
    }


class GameRecorder:
    """Writes one game log.

    Interactive games keep ``flush_each_frame=True`` so a running game can be watched live;
    non-interactive series pass ``flush_each_frame=False`` and ``gzip_compresslevel=1`` for
    buffered writes and faster closing compression with byte-identical decompressed logs.
    """

    def __init__(
        self,
        data_folder: str | Path,
        game_id: str,
        header: Mapping[str, object],
        *,
        flush_each_frame: bool = True,
        gzip_compresslevel: int = DEFAULT_GZIP_COMPRESSLEVEL,
    ) -> None:
        if (
            isinstance(gzip_compresslevel, bool)
            or not isinstance(gzip_compresslevel, int)
            or not 1 <= gzip_compresslevel <= 9
        ):
            raise ValueError("gzip_compresslevel must be an integer between 1 and 9")
        self.game_id = _checked_id(game_id)
        self.path = games_folder(data_folder) / f"{self.game_id}.jsonl"
        self.frames = 0
        self.header: dict[str, object] = dict(header)
        self._ids = bool(_human_seat_set(self.header.get("human_seats")))
        self.flush_each_frame = bool(flush_each_frame)
        self.gzip_compresslevel = gzip_compresslevel
        self._current_turn: int | None = None
        self._combat_attacks: list[dict[str, str]] = []
        self._combat_blocks: list[dict[str, str]] = []
        self._events: list[dict[str, object]] = []
        buffering = -1 if self.flush_each_frame else SERIES_BUFFER_BYTES
        self._handle: IO[str] | None = self.path.open("w", encoding="utf-8", buffering=buffering)
        entry: dict[str, object] = {
            "kind": "header",
            "schema": LOG_SCHEMA,
            "game_id": self.game_id,
            "data_class": COHORT_SIMULATED,
            "rules_authority": "xmage",
            "started_at": now_utc(),
            **header,
        }
        # A game with a human seat is its own cohort (#1662), never a simulation; the class is
        # set after the caller's header so no header field can turn it back. A header whose
        # cohort fields cannot be read is written UNKNOWN, never stamped as a simulation.
        entry["data_class"] = game_cohort(entry)
        self._write(entry)

    def _write(self, entry: Mapping[str, object]) -> None:
        if self._handle is None:
            raise RuntimeError("the game log is closed")
        self._handle.write(json.dumps(entry, separators=(",", ":"), ensure_ascii=False) + "\n")
        if self.flush_each_frame:
            self._handle.flush()

    def record(
        self, decision: Mapping[str, object], response: Mapping[str, object]
    ) -> dict[str, object]:
        raw_state = decision.get("pilot_state")
        state: Mapping[str, object] = raw_state if isinstance(raw_state, dict) else {}
        turn = _whole(state.get("turn_number"))
        phase = _text(state.get("phase"))
        if phase != "combat" or turn != self._current_turn:
            self._combat_attacks = []
            self._combat_blocks = []
            self._current_turn = turn

        option_count, chosen = _resolve_options(decision, response)
        dc = str(decision.get("decision_class"))
        if dc in _COMBAT_CLASSES:
            picked = _combat_ids(decision, response, chosen, self._ids)
            parsed = _parse_combat_declaration(dc, chosen, picked)
            if "attacks" in parsed:
                self._combat_attacks.extend(parsed["attacks"])
            if "blocks" in parsed:
                self._combat_blocks.extend(parsed["blocks"])

        combat_data: dict[str, list[dict[str, str]]] | None = None
        if phase == "combat" and (self._combat_attacks or self._combat_blocks):
            combat_data = {}
            if self._combat_attacks:
                combat_data["attacks"] = list(self._combat_attacks)
            if self._combat_blocks:
                combat_data["blocks"] = list(self._combat_blocks)

        self.frames += 1
        frame = _build_frame(
            self.frames,
            decision,
            response,
            option_count=option_count,
            chosen=chosen,
            combat=combat_data,
            ids=self._ids,
        )
        self._write(frame)
        return frame

    def discard(self) -> None:
        """Stop writing without closing the log: the game is played again from its start."""
        handle, self._handle = self._handle, None
        if handle is not None:
            handle.close()

    def save_event_log(self, events: object) -> None:
        if isinstance(events, list):
            self._events = canonicalize_event_log(
                [item for item in events if isinstance(item, Mapping)]
            )

    def close(self, result: Mapping[str, object]) -> Path:
        """Write the closing entry and pack the log. Returns the packed file."""
        closing: dict[str, object] = {
            "kind": "result",
            "ended_at": now_utc(),
            "frames": self.frames,
            **result,
        }
        if self._events and "event_log" not in closing:
            closing["event_log"] = self._events
        self._write(closing)
        handle, self._handle = self._handle, None
        if handle is not None:
            handle.close()
        packed = self.path.with_suffix(".jsonl.gz")
        with (
            self.path.open("rb") as source,
            gzip.open(packed, "wb", compresslevel=self.gzip_compresslevel) as target,
        ):
            for chunk in iter(lambda: source.read(1 << 20), b""):
                target.write(chunk)
        self.path.unlink()
        return packed


def _event_step_group(event: Mapping[str, object]) -> tuple[object, object]:
    return (event.get("turn"), event.get("step"))


def _event_content_key(event: Mapping[str, object]) -> str:
    payload = {key: value for key, value in event.items() if key != "sequence"}
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonicalize_event_log(events: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Return a copy of ``events`` with simultaneous events in each ``(turn, step)`` stably ordered.

    Contiguous runs sharing ``(turn, step)`` are sorted by their canonical JSON content (ignoring
    ``sequence``) so non-deterministic iteration order of simultaneous engine events (such as
    combat damage to multiple permanents) yields an identical sequence and digest across runs,
    while preserving chronological step and turn boundaries.
    """
    canonical: list[dict[str, object]] = []
    seq = 0
    for _group_key, group in itertools.groupby(events, key=_event_step_group):
        ordered = sorted(group, key=_event_content_key)
        for item in ordered:
            seq += 1
            entry = dict(item)
            if "sequence" in entry:
                entry["sequence"] = seq
            canonical.append(entry)
    return canonical


def event_log_sha256(events: Sequence[Mapping[str, object]]) -> str:
    """Deterministic SHA-256 hex digest of ``events`` after canonicalizing simultaneous entries."""
    canonical = canonicalize_event_log(events)
    stripped = [
        {key: value for key, value in entry.items() if key != "sequence"} for entry in canonical
    ]
    encoded = json.dumps(
        stripped, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class RecordingPolicy:
    """Passes every decision to the real pilot policy and writes down question and answer."""

    def __init__(self, inner: DecisionPolicy, recorder: GameRecorder) -> None:
        self._inner = inner
        self._recorder = recorder

    def decide(self, decision: dict[str, object]) -> dict[str, object]:
        response = self._inner.decide(decision)
        self._recorder.record(decision, response)
        return response


def _log_path(data_folder: str | Path, game_id: str) -> Path:
    folder = games_folder(data_folder)
    for suffix in (".jsonl.gz", ".jsonl"):
        path = folder / f"{_checked_id(game_id)}{suffix}"
        if path.is_file():
            return path
    raise KeyError(game_id)


def _lines(path: Path) -> Iterator[dict[str, object]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if not line.endswith("\n"):
                return  # a running game: the last entry is still being written
            entry = json.loads(line)
            if isinstance(entry, dict):
                yield entry


@lru_cache(maxsize=4)
def _packed_entries(path: Path, _size: int, _changed: int) -> tuple[dict[str, object], ...]:
    return tuple(_lines(path))


def _entries(path: Path) -> Iterator[dict[str, object]]:
    if path.suffix != ".gz":
        return _lines(path)  # a running game grows: always read it fresh
    stat = path.stat()
    return iter(_packed_entries(path, stat.st_size, stat.st_mtime_ns))


def _outline(path: Path) -> tuple[list[dict[str, object]], int]:
    """The entries of a log that are not frames, and how many frames it holds.

    A frame is counted by the start of its line (``GameRecorder`` writes ``kind`` first) and not
    parsed: the frames are nearly the whole log, and a list of games needs none of them.
    """
    entries: list[dict[str, object]] = []
    frames = 0
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if not line.endswith("\n"):
                break  # a running game: the last entry is still being written
            if line.startswith('{"kind":"frame",') and line.endswith("}\n"):
                frames += 1
                continue
            entry = json.loads(line)
            if not isinstance(entry, dict):
                continue
            if entry.get("kind") == "frame":
                frames += 1
            else:
                entries.append(entry)
    return entries, frames


def _read_orphaned_out(data_folder: str | Path, game_id: str) -> dict[str, object]:
    if _BATCH_WORKER_ID.fullmatch(game_id):
        raise KeyError(game_id)
    out_path = games_folder(data_folder) / f"{_checked_id(game_id)}.out"
    if not out_path.is_file():
        raise KeyError(game_id)
    text = out_path.read_text(encoding="utf-8", errors="replace").strip()
    mtime = time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(out_path.stat().st_mtime))
    header = {
        "kind": "header",
        "schema": LOG_SCHEMA,
        "game_id": game_id,
        # made up by this reader: whether a human sat at the table is not known
        "data_class": COHORT_UNKNOWN,
        "rules_authority": "xmage",
        "started_at": mtime,
        "seats": [],
    }
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    has_traceback = any(
        line.startswith("Traceback (most recent call last):") or line.startswith('File "')
        for line in lines
    )
    summary_line = ""
    if not has_traceback and lines:
        summary_line = lines[-1][:200]
    elif has_traceback and lines:
        last_line = lines[-1]
        if not last_line.startswith('File "') and "/" not in last_line and "\\" not in last_line:
            summary_line = last_line[:200]
    failure_msg = (
        f"Start fehlgeschlagen: {summary_line}"
        if summary_line
        else "Der Engine-Prozess konnte vor Spielbeginn nicht gestartet werden."
    )
    result = {
        "kind": "result",
        "status": "failed",
        "failure_class": "start_failed",
        "failure_message": failure_msg,
        "stdout": text,
        "ended_at": mtime,
        "frames": 0,
    }
    return {
        "header": header,
        "frames": [],
        "start": 0,
        "total": 0,
        "running": False,
        # The header above is made up by this reader (the game never wrote a log), so it cannot
        # say whether a human sat at the table: the cohort is unknown, never a simulation.
        "cohort": COHORT_UNKNOWN,
        "played_seats": [],
        "result": result,
    }


def _human_seat_set(raw: object) -> frozenset[int]:
    if not isinstance(raw, list):
        return frozenset()
    return frozenset(item for item in raw if type(item) is int)


def viewer_seats(header: object, viewer_seat: int | None = None) -> frozenset[int]:
    """The seats whose hidden cards one reader of a running game may see.

    A game on one screen shows every human seat (all people look at the same page). A game with
    friends (``private_seats`` in the header) shows each person the own seat only: the seat named by
    ``viewer_seat``, else the host's own seat, else no seat at all.
    """
    humans = _human_seat_set(header.get("human_seats")) if isinstance(header, Mapping) else None
    if not humans or not isinstance(header, Mapping):
        return frozenset()
    if header.get("private_seats") is not True:
        return humans
    seat = viewer_seat if viewer_seat is not None else _whole(header.get("host_seat"))
    return frozenset({seat}) & humans if seat is not None else frozenset()


def seats_shown_after_end(
    human_seats: AbstractSet[int], viewer: AbstractSet[int], frame: Mapping[str, object]
) -> frozenset[int]:
    """Once a game with friends has ended the hands of the AI seats are open (Owner decision
    2026-11-17); the cards the other people held stay with them."""
    players = frame.get("players")
    seats = (
        {_whole(p.get("seat")) for p in players if isinstance(p, Mapping)}
        if isinstance(players, list)
        else set()
    )
    seats.add(_whole(frame.get("seat")))
    return frozenset(s for s in seats if s is not None and (s not in human_seats or s in viewer))


def is_hidden_ai_pass(frame: Mapping[str, object], human_seats: frozenset[int] | set[int]) -> bool:
    """A pass or a declined offer of an AI seat, left out of everything a running human game shows.

    The engine answers a pass with no alternative itself (#1591), so such a frame exists only when
    the seat had something else to do: its existence says what its option count would say. A "No"
    to an optional effect likewise proves the card that offered it (a Leyline in the opening hand,
    a miracle draw, a land put into the hand). ``declined`` is the engine's own value; the label
    "No" decides for logs without it.
    """
    if _whole(frame.get("seat")) in human_seats:
        return False
    if frame.get("declined") is True:
        return True
    answer = {"priority": "Pass priority", "choose_use": "No"}.get(str(frame.get("decision_class")))
    return answer is not None and frame.get("chosen") == [answer]


# While a human game runs, the engine's own words may name a hidden card of an AI seat ("Pay 4
# life for <card>?"). Only provably public text is shown (#2566); everything else is replaced.
_NEUTRAL_PROMPTS = {
    "priority": "Choose priority action",
    "mulligan": "Keep or mulligan",
    "choose_use": "Optional effect",
    "choice": "Make a choice",
    "target": "Choose target",
    "choose_object": "Choose cards",
    "target_amount": "Divide an amount",
    "amount": "Choose an amount",
    "multi_amount": "Assign amounts",
    "declare_attacker": "Declare attackers",
    "declare_blocker": "Declare blockers",
    "mana_payment": "Choose mana",
    "pile": "Choose a pile",
    "mode": "Choose a mode",
    "replacement_effect": "Choose replacement effect",
    "trigger_order": "Choose next triggered ability",
}
_FIXED_PROMPT = re.compile(
    r"Choose priority action|Keep or mulligan|Choose replacement effect"
    r"|Choose next triggered ability|Choose option|(?:Pay )?(?:\{[^{}]*\})+"
)
_NAMING_PROMPT = re.compile(
    r"(?:Choose attack for|Choose creatures blocked by|Choose how to cast"
    r"|Choose land or spell ability for) (.+)"
)
_FIXED_CHOICES = frozenset(
    {"Yes", "No", "Pass priority", "Keep opening hand", "Take mulligan"}
    | {"White", "Blue", "Black", "Red", "Green", "Colorless"}
)
# announced by the rules themselves: casting, activating, choosing modes, paying, dividing among
# targets, combat and the mulligan
_ANNOUNCED_CLASSES = frozenset(
    {"priority", "mode", "mana_payment", "target_amount"}
    | {"declare_attacker", "declare_blocker", "mulligan"}
)
# picks of these classes out of a hidden zone are marked ``private_selection`` when recorded
_ZONE_CHECKED_CLASSES = frozenset({"target", "choose_object"})


def _public_names(frame: Mapping[str, object]) -> set[str]:
    """The card names this frame itself shows in a public zone."""
    zones = [frame.get("stack")]
    for player in _items(frame.get("players")):
        zones += [player.get(z) for z in ("battlefield", "graveyard", "command", "exile")]
    names: set[str] = set()
    for zone in zones:
        for card in zone if isinstance(zone, list) else []:
            name = card.get("name") if isinstance(card, Mapping) else card
            if isinstance(name, str):
                names.add(name)
    return names - {"?"}


def _redact_hidden_words(frame: dict[str, object], *, source_private: bool = False) -> None:
    """Keep prompt, source and answer of an AI seat only where they are provably public."""
    names = _public_names(frame)
    decision_class = str(frame.get("decision_class"))
    chosen = frame.get("chosen")
    texts = [str(text) for text in chosen] if isinstance(chosen, list) else []
    # checked first for every class: a public copy of the name says nothing about this one
    private_sel = frame.get("private_selection") is True
    face_down = any(_FACE_DOWN_ACTION.search(text) for text in texts) or (
        decision_class not in _ZONE_CHECKED_CLASSES and private_sel
    )
    source = frame.get("source")
    public_source = (not source_private) and (source in names or source == "(verdeckt)")
    if face_down or not public_source:
        frame.pop("source", None)
    prompt = str(frame.get("prompt") or "")
    named = _NAMING_PROMPT.fullmatch(prompt)
    if (
        face_down
        or source_private
        or private_sel
        or not (_FIXED_PROMPT.fullmatch(prompt) or (named and named[1] in names))
    ):
        frame["prompt"] = _NEUTRAL_PROMPTS.get(decision_class, "Decision")
    if face_down:
        public = False
    elif decision_class in _ANNOUNCED_CLASSES:
        public = True
    elif decision_class in _ZONE_CHECKED_CLASSES:
        public = not private_sel
    else:
        # never by name: a public copy of a card says nothing about the one that was picked
        public = all(text in _FIXED_CHOICES for text in texts)
    if texts and (not public or private_sel):
        frame["chosen"] = []
        frame["private_selection"] = True  # the page says "chooses in secret"
        frame.pop("targets", None)
        frame.pop("target_ids", None)
        frame.pop("combat", None)
    had_numeric = False
    for key in ("numeric_choice", "numeric_choices"):
        if frame.pop(key, None) is not None:
            had_numeric = True
    if had_numeric and not frame.get("chosen"):
        frame["private_selection"] = True


def redact_frame_for_human_seats(
    frame: Mapping[str, object],
    human_seats: frozenset[int] | set[int],
) -> dict[str, object]:
    """Return a copy of ``frame`` omitting ``hand`` for every seat not in ``human_seats``.

    Used only while a game runs. Owner decision 2026-11-17: once the game has ended its closing
    result exists and the hands of the AI seats are shown (``read_game``, ``play``); a running
    game never shows them. A hidden pick of an AI seat (``private_selection``: cards it put on
    the bottom of its library) loses its card names as well, and so does every prompt, source and
    answer of an AI seat that is not provably public (#2566). The number of options of an AI
    seat's decision counts what it could do, cards of its hidden hand included: unknown (None).
    Callers also leave out ``is_hidden_ai_pass`` frames and number the shown frames anew.
    """
    copy_frame = dict(frame)
    source_private = copy_frame.pop("source_private", False) is True
    if _whole(frame.get("seat")) not in human_seats:
        copy_frame["options"] = None
        _redact_hidden_words(copy_frame, source_private=source_private)
    raw_players = frame.get("players")
    if isinstance(raw_players, list):
        redacted_players: list[dict[str, object]] = []
        for player in raw_players:
            if not isinstance(player, Mapping):
                continue
            p_copy = dict(player)
            seat = _whole(p_copy.get("seat"))
            if seat not in human_seats:
                p_copy.pop("hand", None)
                p_copy.pop("hand_cards", None)
            redacted_players.append(p_copy)
        copy_frame["players"] = redacted_players
    return copy_frame


_TABLE_ZONES = ("battlefield", "graveyard", "exile", "command", "stack")


def hand_cards(pilot_state: Mapping[str, object], seat: int) -> list[dict[str, object]] | None:
    """The hand of ``seat`` as its own observation shows it, or None where it is not shown."""
    for player in _items(pilot_state.get("players")):
        if _whole(player.get("seat")) == seat and isinstance(player.get("hand"), list):
            return _items(player.get("hand"))
    return None


def remembered_hand(
    known: Sequence[Mapping[str, object]], pilot_state: Mapping[str, object], seat: int
) -> tuple[list[str], bool]:
    """What a person holds while somebody else decides: the hand last shown to that person,
    without the cards that lie open on the table by now. The second value says that the public
    number of cards no longer fits, so the list is only the last known one.

    Another seat's observation never carries this hand, and nothing is read out of it here except
    public zones and the public count.
    """
    zones: list[object] = [pilot_state.get("stack")]
    count: int | None = None
    for player in _items(pilot_state.get("players")):
        zones.extend(player.get(zone) for zone in _TABLE_ZONES)
        if _whole(player.get("seat")) == seat:
            count = _whole(player.get("hand_count"))
    on_table = {
        str(card[key])
        for zone in zones
        for card in _items(zone)
        for key in ("object_id", "source_object_id", "card_id")
        if card.get(key)
    }
    held = [card for card in known if str(card.get("object_id")) not in on_table]
    return [_card_name(card) for card in held], count is not None and count != len(held)


def table_view_of(decision: Mapping[str, object], seats: AbstractSet[int]) -> dict[str, object]:
    """The table at a decision that is still open, for the people who wait for it.

    Board, stack and turn are the public part of the frame the log will get; the question, its
    source and its options stay with the person who decides.
    """
    frame = redact_frame_for_human_seats(_build_open_frame(decision), frozenset(seats))
    return {
        **{
            key: frame.get(key)
            for key in ("kind", "n", "turn", "phase", "step", "active_seat", "seat", "players")
        },
        "stack": frame.get("stack"),
        "decision_class": "priority",
        "prompt": "",
        "options": None,
        "chosen": [],
    }


def _build_open_frame(decision: Mapping[str, object]) -> dict[str, object]:
    return _build_frame(0, decision, {}, option_count=0, chosen=[], ids=True)


def running_header(header: Mapping[str, object]) -> dict[str, object]:
    """The header of a running game with friends: without the seed (it fixes every shuffle) and
    without what was read out of the other people's decks."""
    shown = {key: value for key, value in header.items() if key != "seed"}
    rows = header.get("seats")
    if isinstance(rows, list):
        shown["seats"] = [
            {k: v for k, v in row.items() if k != "deck_plan"} if isinstance(row, Mapping) else row
            for row in rows
        ]
    return shown


def redact_pilot_state_for_human_seats(
    pilot_state: Mapping[str, object],
    human_seats: frozenset[int] | set[int],
) -> dict[str, object]:
    """Return a copy of ``pilot_state`` omitting ``hand`` for every seat not in ``human_seats``."""
    copy_state = dict(pilot_state)
    raw_players = pilot_state.get("players")
    if isinstance(raw_players, list):
        redacted_players: list[dict[str, object]] = []
        for player in raw_players:
            if not isinstance(player, Mapping):
                continue
            p_copy = dict(player)
            seat = _whole(p_copy.get("seat"))
            if seat not in human_seats:
                p_copy.pop("hand", None)
                p_copy.pop("hand_cards", None)
            redacted_players.append(p_copy)
        copy_state["players"] = redacted_players
    return copy_state


def read_game(
    data_folder: str | Path,
    game_id: str,
    *,
    start: int = 0,
    count: int | None = 200,
    live_game_ids: AbstractSet[str] | None = None,
    viewer_seat: int | None = None,
) -> dict[str, object]:
    """Header, the frames ``start .. start+count`` (or all if ``count is None``) and result.

    ``viewer_seat``: who reads a game with friends (see ``viewer_seats``); default: the host."""
    try:
        path = _log_path(data_folder, game_id)
    except KeyError:
        return _read_orphaned_out(data_folder, game_id)
    header: dict[str, object] = {}
    result: dict[str, object] | None = None
    frames: list[dict[str, object]] = []
    total = 0
    # the same page as a running human game shows it: its own count and numbering
    shown: list[dict[str, object]] = []
    shown_total = 0
    human_seats: frozenset[int] = frozenset()
    viewer: frozenset[int] = frozenset()
    entries: Iterable[dict[str, object]]
    if count is None or count > 0:
        entries = _entries(path)
    else:
        entries, total = _outline(path)
    for entry in entries:
        kind = entry.get("kind")
        if kind == "header":
            header = entry
            human_seats = _human_seat_set(header.get("human_seats"))
            viewer = viewer_seats(header, viewer_seat)
        elif kind == "result":
            result = entry
        elif kind == "frame":
            if count is None:
                if total >= start:
                    frames.append(entry)
            elif start <= total < start + count:
                frames.append(entry)
            total += 1
            if human_seats and not is_hidden_ai_pass(entry, viewer):
                in_slice = (
                    shown_total >= start if count is None else start <= shown_total < start + count
                )
                if in_slice:
                    redacted = redact_frame_for_human_seats(entry, viewer)
                    shown.append({**redacted, "n": shown_total + 1})
                shown_total += 1
    if header.get("schema") != LOG_SCHEMA:
        raise ValueError(f"{game_id}: not a game log of this version")
    # Owner decision 2026-11-17: the hands of the AI seats are hidden while the game runs and
    # shown after it ended (the closing entry exists). Never revealed before that.
    hands_hidden = result is None and bool(human_seats)
    if hands_hidden:
        if (
            count is not None and count <= 0
        ):  # the outline counts every frame: read them to count the shown ones
            shown_total = sum(
                entry.get("kind") == "frame" and not is_hidden_ai_pass(entry, viewer)
                for entry in _entries(path)
            )
        frames, total = shown, shown_total
        if viewer != human_seats:
            header = running_header(header)
    elif viewer != human_seats:
        frames = [
            redact_frame_for_human_seats(f, seats_shown_after_end(human_seats, viewer, f))
            for f in frames
        ]
    out_path = path.parent / f"{_checked_id(game_id)}.out"
    out_content: str | None = None
    if out_path.is_file():
        with contextlib.suppress(OSError):
            out_content = out_path.read_text(encoding="utf-8", errors="replace").strip()

    stale_after = STALE_SECONDS
    raw_timeout = header.get("decision_timeout_seconds")
    if type(raw_timeout) is int and raw_timeout > 0:
        stale_after = max(STALE_SECONDS, float(raw_timeout) + 120.0)
    is_live = live_game_ids is not None and game_id in live_game_ids
    abandoned_human = bool(human_seats) and live_game_ids is not None and not is_live
    timed_out = not is_live and time.time() - path.stat().st_mtime > stale_after
    if result is None and (abandoned_human or timed_out):
        # no closing entry and either an abandoned human session or no new entry for a long time
        failure_msg = "abgebrochen"
        if out_content:
            tail = "\n".join(out_content.splitlines()[-10:])
            failure_msg = f"abgebrochen: {tail}"
        result = {
            "kind": "result",
            "status": "failed",
            "failure_class": "abgebrochen",
            "failure_message": failure_msg,
        }
    if result is not None:
        raw_events = result.get("event_log")
        needs_stdout = bool(out_content and "stdout" not in result)
        if isinstance(raw_events, list) or needs_stdout:
            result = dict(result)
            if isinstance(raw_events, list):
                result["event_log"] = canonicalize_event_log(
                    [item for item in raw_events if isinstance(item, Mapping)]
                )
            if needs_stdout and out_content is not None:
                result["stdout"] = out_content
    return {
        "header": header,
        "frames": frames,
        "start": start,
        "total": total,
        "running": result is None,
        "hands_revealed": bool(human_seats) and not hands_hidden,
        **cohort_fields(header),
        "result": result,
    }


def delete_game(data_folder: str | Path, game_id: str) -> bool:
    """Delete all files of a game (logs, stdout). Returns True if deleted."""
    checked = _checked_id(game_id)
    folder = games_folder(data_folder)
    deleted = False
    suffixes = (
        (".jsonl.gz", ".jsonl")
        if _BATCH_WORKER_ID.fullmatch(checked)
        else (".jsonl.gz", ".jsonl", ".out")
    )
    for suffix in suffixes:
        target = folder / f"{checked}{suffix}"
        if target.is_file():
            target.unlink()
            deleted = True
    if not deleted:
        raise KeyError(game_id)
    return True


def _unclean_shutdown_summary(result: object) -> tuple[bool, str | None]:
    """Return ``(game_reached_engine_end, shutdown_disposition)`` from a closing result entry."""
    if not isinstance(result, Mapping):
        return False, None
    raw_disposition = result.get("shutdown_disposition")
    disposition = (
        raw_disposition
        if isinstance(raw_disposition, str) and raw_disposition in UNCLEAN_SHUTDOWN_DISPOSITIONS
        else None
    )
    reached = result.get("game_reached_engine_end") is True and disposition is not None
    return reached, disposition


#: Closed games of ``list_games`` by log file, with the file state they were read at. A closed log
#: does not change any more; a changed size or time reads it again.
_LISTED: dict[str, tuple[tuple[int, int, int], dict[str, object]]] = {}
_LISTED_MAX = 4096


def _file_state(path: Path) -> tuple[int, int, int]:
    stat = path.stat()
    out = path.parent / f"{path.name.split('.jsonl', 1)[0]}.out"
    return stat.st_size, stat.st_mtime_ns, out.stat().st_mtime_ns if out.is_file() else 0


def _for_the_list(game: Mapping[str, object]) -> tuple[dict[str, object], object]:
    """Header and result without their two bulky parts, which only the opened game shows."""
    header = dict(cast(Mapping[str, object], game["header"]))
    seats = header.get("seats")
    if isinstance(seats, list):
        header["seats"] = [
            {key: value for key, value in seat.items() if key != "deck_plan"}
            if isinstance(seat, dict)
            else seat
            for seat in seats
        ]
    result = game["result"]
    if isinstance(result, dict):
        result = {key: value for key, value in result.items() if key != "event_log"}
    return header, result


def list_games(
    data_folder: str | Path,
    *,
    live_game_ids: AbstractSet[str] | None = None,
) -> list[dict[str, object]]:
    """Every recorded game, newest first, with its header and (when over) its result.

    Without the deck plans and the event log: those are in ``read_game``.
    """
    games: list[dict[str, object]] = []
    folder = games_folder(data_folder)
    seen: set[str] = set()
    for path in folder.iterdir():
        if not path.name.endswith((".jsonl", ".jsonl.gz")):
            continue
        game_id = path.name.split(".jsonl", 1)[0]
        if game_id in seen:
            continue
        seen.add(game_id)
        try:
            log = _log_path(data_folder, game_id)
            file_state = _file_state(log)
            known = _LISTED.get(str(log))
            if known is not None and known[0] == file_state:
                games.append(dict(known[1]))
                continue
            game = read_game(data_folder, game_id, count=0, live_game_ids=live_game_ids)
        except (ValueError, KeyError, OSError, json.JSONDecodeError, EOFError):
            continue
        reached_end, shutdown_disposition = _unclean_shutdown_summary(game["result"])
        header, result = _for_the_list(game)
        listed: dict[str, object] = {
            "game_id": game_id,
            "header": header,
            "frames": game["total"],
            "running": game["running"],
            "cohort": game["cohort"],
            "played_seats": game["played_seats"],
            "result": result,
            "game_reached_engine_end": reached_end,
            "shutdown_disposition": shutdown_disposition,
        }
        games.append(listed)
        # only the closing entry of the log itself carries an end time; "abgebrochen" is this
        # reader's guess from the clock and may still turn out wrong
        if isinstance(result, dict) and "ended_at" in result:
            if len(_LISTED) >= _LISTED_MAX:
                _LISTED.clear()
            _LISTED[str(log)] = (file_state, dict(listed))
    for path in folder.iterdir():
        if not path.name.endswith(".out"):
            continue
        game_id = path.name[:-4]
        if game_id in seen:
            continue
        try:
            game = read_game(data_folder, game_id, count=0)
            seen.add(game_id)
            reached_end, shutdown_disposition = _unclean_shutdown_summary(game["result"])
            games.append(
                {
                    "game_id": game_id,
                    "header": game["header"],
                    "frames": 0,
                    "running": False,
                    "cohort": game["cohort"],
                    "played_seats": game["played_seats"],
                    "result": game["result"],
                    "game_reached_engine_end": reached_end,
                    "shutdown_disposition": shutdown_disposition,
                }
            )
        except (ValueError, KeyError, OSError):
            continue
    games.sort(key=_started_at, reverse=True)
    return games


def _started_at(game: Mapping[str, object]) -> str:
    header = game.get("header")
    return str(header.get("started_at") or "") if isinstance(header, dict) else ""
