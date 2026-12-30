"""One Commander table for friends in the same home network.

The Studio itself answers this computer only. A table with friends opens a second, much smaller
server (``friends_web.guest_app``) for the devices in the home network. This module holds the table
itself: who sits where, with which deck, who is ready, and the game that was started. It decides
no rule of the game and never sees a hidden card; what each person may see of a running game is
decided by ``play.InteractiveGameSession`` (one view per person).

One table is open at a time. Everything here lives in memory: closing the Studio closes the table.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import random
import re
import secrets
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .games import games_folder
from .play import DEFAULT_AI_DELAY_MS, FriendsTable, InteractivePlayManager

MIN_SEATS = 2
MAX_SEATS = 6
CODE_LENGTH = 6
# no letters or digits that look alike when read aloud or typed on a phone
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MAX_NAME = 24
MAX_CHAT = 200
CHAT_KEPT = 60
# a device asks at least every 25 s (the held state request); longer silence means it is gone
ONLINE_SECONDS = 45.0
WRONG_CODES = 10
WRONG_CODE_WINDOW = 60.0
_DECK_REF = re.compile(r"(play|precon|revision):[A-Za-z0-9@_./-]{1,160}")


class FriendsError(Exception):
    """A refused action. ``code`` is stable for the page, the text is for people (German)."""

    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class Seat:
    kind: str = "open"  # open, person, ai
    name: str = ""
    deck_ref: str | None = None
    deck_name: str = ""
    commanders: list[str] = field(default_factory=list)
    ready: bool = False
    host: bool = False
    token_hash: str | None = None
    last_seen: float = 0.0


@dataclass(frozen=True)
class DeckChoice:
    """A deck that passed its check: the snapshot the engine gets and what the table shows."""

    ref: str
    name: str
    commanders: list[str]
    snapshot: dict[str, object]


def clean_name(raw: str) -> str:
    """A name as it is shown to everyone: printable, one line, at most ``MAX_NAME`` characters."""
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in raw).split())[:MAX_NAME]
    if not text:
        raise FriendsError("name", "Bitte einen Namen eingeben.", 422)
    return text.strip()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class FriendsHost:
    """The table of this Studio. Every method is safe to call from several requests at once."""

    def __init__(
        self,
        play_manager: InteractivePlayManager,
        data_folder: Callable[[], str | Path],
        load_deck: Callable[[str], DeckChoice],
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._play = play_manager
        self._data_folder = data_folder
        self._load_deck = load_deck
        self._clock = clock
        self._lock = threading.RLock()
        self._seats: list[Seat] = []
        self._decks: dict[int, DeckChoice] = {}
        self.code: str | None = None
        self.game_id: str | None = None
        self._starting = False
        # who sat where when the game of ``game_id`` began (the secret's hash; None: the host)
        self._players: dict[int, str | None] = {}
        self._revision = 0
        self._chat: list[dict[str, object]] = []
        self._chat_count = 0
        self._wrong: dict[str, list[float]] = {}

    # ---- opening and closing -------------------------------------------------------------------

    @property
    def is_open(self) -> bool:
        return self.code is not None

    def open(self, host_name: str, seats: int, *, host_plays: bool = True) -> None:
        if not MIN_SEATS <= seats <= MAX_SEATS:
            raise FriendsError("seats", f"Ein Tisch hat {MIN_SEATS} bis {MAX_SEATS} Plätze.", 422)
        name = clean_name(host_name) if host_plays else ""
        with self._lock:
            if self.is_open:
                raise FriendsError("open", "Es ist schon ein Tisch offen.")
            self._seats = [Seat() for _ in range(seats)]
            if host_plays:
                self._seats[0] = Seat("person", name, host=True)
            self._decks = {}
            self._chat = []
            self.game_id = None
            self.code = "".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))
            self._revision += 1

    def close(self) -> None:
        """Close the table. A running game goes on for the person at this computer only: the
        friends can no longer reach it, so the AI plays their seats on."""
        with self._lock:
            if self._starting:
                raise FriendsError("running", "Die Partie startet gerade. Bitte kurz warten.")
            session = self._play.get(self.game_id) if self.running() and self.game_id else None
            guests = [n for n, s in enumerate(self._seats) if s.kind == "person" and not s.host]
        if session is not None:
            for number in guests:
                # a seat that gave up, or a game that has just ended, needs nobody any more
                with contextlib.suppress(RuntimeError, TimeoutError, ValueError):
                    session.set_seat_control(number, ai=True)
        with self._lock:
            self._seats, self._decks, self._chat = [], {}, []
            self._players = {}
            self.code = self.game_id = None
            self._revision += 1

    # ---- people --------------------------------------------------------------------------------

    def join(self, code: str, name: str, client: str) -> tuple[int, str]:
        """Sit down at a free seat; returns the seat and the secret that proves it later."""
        shown = clean_name(name)
        with self._lock:
            now = self._clock()
            wrong = [t for t in self._wrong.get(client, []) if now - t < WRONG_CODE_WINDOW]
            if len(wrong) >= WRONG_CODES:
                raise FriendsError("wait", "Zu viele falsche Codes. Bitte eine Minute warten.", 429)
            given = re.sub(r"[^A-Z0-9]", "", code.upper())
            if self.code is None or not hmac.compare_digest(given, self.code):
                self._wrong[client] = [*wrong, now]
                raise FriendsError("code", "Dieser Tisch-Code stimmt nicht.", 403)
            self._wrong.pop(client, None)
            if self.running() or self._starting:
                raise FriendsError("running", "Die Partie läuft schon. Warte auf die nächste.")
            free = next((i for i, seat in enumerate(self._seats) if seat.kind == "open"), None)
            if free is None:
                raise FriendsError("full", "Der Tisch ist voll.")
            taken = {seat.name.casefold() for seat in self._seats}
            unique, at = shown, 2
            while unique.casefold() in taken:
                unique, at = f"{shown[: MAX_NAME - 3]} {at}", at + 1
            token = secrets.token_urlsafe(32)
            self._seats[free] = Seat("person", unique, token_hash=_hash(token), last_seen=now)
            self._revision += 1
            return free, token

    def seat_of(self, token: str | None) -> int | None:
        """The seat this secret belongs to, or None. Counts as a sign of life of the device."""
        if not token:
            return None
        wanted = _hash(token)
        with self._lock:
            for number, seat in enumerate(self._seats):
                if seat.token_hash and hmac.compare_digest(seat.token_hash, wanted):
                    seat.last_seen = self._clock()
                    return number
        return None

    def host_seat(self) -> int | None:
        return next((i for i, seat in enumerate(self._seats) if seat.host), None)

    def _seat(self, number: int) -> Seat:
        if not 0 <= number < len(self._seats):
            raise FriendsError("seat", "Diesen Platz gibt es nicht.", 404)
        return self._seats[number]

    def _in_lobby(self) -> None:
        if not self.is_open:
            raise FriendsError("closed", "Der Tisch ist geschlossen.", 404)
        if self._starting or self.running():
            raise FriendsError("running", "Das geht erst nach der laufenden Partie.")

    def leave(self, number: int) -> None:
        """Stand up. In a running game the AI plays the seat on."""
        with self._lock:
            seat = self._seat(number)
            if seat.host or seat.kind != "person":
                raise FriendsError("seat", "Dieser Platz kann nicht frei werden.")
            if self._starting:
                raise FriendsError("running", "Die Partie startet gerade. Bitte kurz warten.")
            game_id = self.game_id if self.running() else None
            if game_id is None:
                self._clear(number)
        if game_id is not None:
            self.control(number, ai=True)

    def _clear(self, number: int) -> None:
        self._seats[number] = Seat()
        self._decks.pop(number, None)
        self._revision += 1

    # ---- decks and readiness -------------------------------------------------------------------

    def choose_deck(self, number: int, ref: str) -> None:
        if not _DECK_REF.fullmatch(ref):
            raise FriendsError("deck", "Dieses Deck gibt es nicht.", 404)
        with self._lock:
            self._in_lobby()
            if self._seat(number).kind not in {"person", "ai"}:
                raise FriendsError("seat", "An diesem Platz sitzt niemand.")
        choice = self._load_deck(ref)  # may take a moment: not under the lock
        with self._lock:
            self._in_lobby()
            seat = self._seat(number)
            if seat.kind not in {"person", "ai"}:
                raise FriendsError("seat", "An diesem Platz sitzt niemand.")
            self._decks[number] = choice
            seat.deck_ref, seat.deck_name = choice.ref, choice.name
            seat.commanders = list(choice.commanders)
            seat.ready = seat.kind == "ai"
            self._revision += 1

    def set_ready(self, number: int, ready: bool) -> None:
        with self._lock:
            self._in_lobby()
            seat = self._seat(number)
            if ready and number not in self._decks:
                raise FriendsError("deck", "Wähle zuerst ein Deck.")
            seat.ready = ready
            self._revision += 1

    def set_seat_kind(self, number: int, kind: str) -> None:
        """The host frees a seat (also the seat of a person) or gives it to the AI."""
        with self._lock:
            self._in_lobby()
            if self._seat(number).host:
                raise FriendsError("seat", "Das ist dein eigener Platz.")
            if kind not in {"open", "ai"}:
                raise FriendsError("seat", "Unbekannte Platzart.", 422)
            self._clear(number)
            if kind == "ai":
                self._seats[number] = Seat("ai", "KI")

    def set_seat_count(self, seats: int) -> None:
        with self._lock:
            self._in_lobby()
            if not MIN_SEATS <= seats <= MAX_SEATS:
                raise FriendsError(
                    "seats", f"Ein Tisch hat {MIN_SEATS} bis {MAX_SEATS} Plätze.", 422
                )
            if any(seat.kind == "person" for seat in self._seats[seats:]):
                raise FriendsError("seat", "Auf den letzten Plätzen sitzt noch jemand.")
            for number in range(seats, len(self._seats)):
                self._decks.pop(number, None)
            self._seats = self._seats[:seats] + [Seat() for _ in range(seats - len(self._seats))]
            self._revision += 1

    # ---- the game ------------------------------------------------------------------------------

    def running(self) -> bool:
        session = self._play.get(self.game_id) if self.game_id else None
        return session is not None and session.is_running

    def start(
        self,
        *,
        seed: int | None = None,
        ai_delay_ms: int = DEFAULT_AI_DELAY_MS,
        free_mulligans: int | None = None,
        range_of_influence: str | None = None,
    ) -> str:
        with self._lock:
            self._in_lobby()
            people = [i for i, seat in enumerate(self._seats) if seat.kind == "person"]
            if not people:
                raise FriendsError("people", "Es sitzt noch niemand am Tisch.")
            if any(seat.kind == "open" for seat in self._seats):
                raise FriendsError(
                    "open_seats", "Es sind noch Plätze frei: KI hinsetzen oder Platz entfernen."
                )
            waiting = [seat.name for seat in self._seats if not seat.ready]
            if waiting:
                raise FriendsError("ready", "Noch nicht bereit: " + ", ".join(waiting))
            decks = [self._decks[number] for number in range(len(self._seats))]
            machines = [i for i, seat in enumerate(self._seats) if seat.kind == "ai"]
            names = {number: self._seats[number].name for number in people} | {
                number: "AI" if len(machines) == 1 else f"AI {count}"
                for count, number in enumerate(machines, start=1)
            }
            host_seat = self.host_seat()
            players = {number: self._seats[number].token_hash for number in people}
            self._starting = True
            self._revision += 1
        try:
            game_id = f"tisch-{len(decks)}p-{secrets.token_hex(5)}"
            paths = self._write_decks(game_id, decks)
            # a seed nobody at the table knows: with it every shuffle could be worked out
            chosen_seed = (
                random.SystemRandom().randrange(1, 2_000_000_000) if seed is None else seed
            )
            self._play.start_game(
                self._data_folder(),
                paths,
                seed=chosen_seed,
                human_seats=people,
                ai_delay_ms=ai_delay_ms,
                game_id=game_id,
                free_mulligans=free_mulligans,
                range_of_influence=range_of_influence,
                friends=FriendsTable(host_seat, names),
            )
        except BaseException as error:
            with self._lock:
                self._starting = False
                self._revision += 1
            if isinstance(error, (ValueError, RuntimeError, OSError)):
                raise FriendsError("start", f"Die Partie startet nicht: {error}") from error
            raise
        with self._lock:
            # in one step: nobody finds the table between "starting" and "running"
            self._starting = False
            self.game_id, self._players = game_id, players
            for number, seat in enumerate(self._seats):
                seat.ready = seat.kind == "ai" and number in self._decks
            self._revision += 1
        return game_id

    def played(self, number: int) -> bool:
        """Whether the person at this seat sat there in the game: who came later sees none of it."""
        with self._lock:
            if number not in self._players or not 0 <= number < len(self._seats):
                return False
            return self._seats[number].token_hash == self._players[number]

    def decks_of_others(self, number: int | None) -> frozenset[str]:
        """The decks the other seats have chosen; their lists are not for this person."""
        with self._lock:
            mine = self._decks.get(number) if number is not None else None
            chosen = {deck.ref for seat, deck in self._decks.items() if seat != number}
            return frozenset(chosen - ({mine.ref} if mine is not None else set()))

    def _write_decks(self, game_id: str, decks: list[DeckChoice]) -> list[Path]:
        """One deck file per seat. Two people may bring the same deck: the engine needs a name
        of its own for every seat, so a second copy is renamed (and its hash worked out anew)."""
        folder = games_folder(self._data_folder()) / "decks"
        folder.mkdir(parents=True, exist_ok=True)
        used: set[str] = set()
        paths = []
        for number, choice in enumerate(decks):
            snapshot = dict(choice.snapshot)
            deck_id = str(snapshot["deck_id"])
            if deck_id in used:
                deck_id = f"{deck_id}-platz-{number + 1}"
                snapshot.update(deck_id=deck_id)
                snapshot.pop("deck_hash", None)
                snapshot.pop("studio_revision_id", None)
            used.add(deck_id)
            path = folder / f"{game_id}-s{number + 1}.json"
            path.write_text(
                json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            paths.append(path)
        return paths

    def control(self, number: int, *, ai: bool) -> None:
        """The AI plays on for a person who is gone, or the person takes the seat back."""
        with self._lock:
            if self._seat(number).kind != "person":
                raise FriendsError("seat", "An diesem Platz sitzt kein Mensch.")
            session = self._play.get(self.game_id) if self.game_id else None
        if session is None or not session.is_running:
            raise FriendsError("running", "Es läuft keine Partie.")
        try:
            session.set_seat_control(number, ai=ai)
        except (RuntimeError, TimeoutError, ValueError) as error:
            raise FriendsError("control", str(error)) from error
        with self._lock:
            self._revision += 1

    # ---- what a page shows ---------------------------------------------------------------------

    def say(self, number: int | None, text: str) -> None:
        line = " ".join("".join(ch if ch.isprintable() else " " for ch in text).split())[:MAX_CHAT]
        if not line:
            return
        with self._lock:
            if not self.is_open:
                raise FriendsError("closed", "Der Tisch ist geschlossen.", 404)
            self._chat_count += 1
            name = self._seats[number].name if number is not None else "Gastgeber"
            self._chat.append({"n": self._chat_count, "seat": number, "name": name, "text": line})
            del self._chat[:-CHAT_KEPT]
            self._revision += 1

    def view(self, me: int | None, *, host: bool = False) -> dict[str, object]:
        """The table as one person sees it. Nothing in it is secret except the code (host only);
        a device that has not taken a seat learns only whether there is a table."""
        with self._lock:
            stranger = me is None and not host
            now = self._clock()
            running = self.running()
            session = self._play.get(self.game_id) if running and self.game_id else None
            seats: list[Mapping[str, object]] = [
                {
                    "seat": number,
                    "kind": seat.kind,
                    "name": seat.name,
                    "host": seat.host,
                    "you": number == me,
                    "deck_ref": seat.deck_ref
                    if number == me or (host and seat.kind == "ai")
                    else None,
                    "deck_name": seat.deck_name,
                    "commanders": list(seat.commanders),
                    "ready": seat.ready,
                    "online": seat.kind != "person"
                    or seat.host
                    or now - seat.last_seen < ONLINE_SECONDS,
                    "ai_plays_on": session is not None and session.ai_controls(number),
                }
                for number, seat in enumerate(self._seats)
                if not stranger
            ]
            return {
                "open": self.is_open,
                "role": "host" if host else "guest" if me is not None else "none",
                "you": me,
                "state": "running" if running else "starting" if self._starting else "lobby",
                "game_id": self.game_id if host or (me is not None and self.played(me)) else None,
                "revision": self._revision,
                "min_seats": MIN_SEATS,
                "max_seats": MAX_SEATS,
                "seats": seats,
                "chat": [] if stranger else [dict(line) for line in self._chat],
                **({"code": self.code} if host else {}),
            }
