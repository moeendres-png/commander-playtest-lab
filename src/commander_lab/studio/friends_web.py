"""The web side of a table with friends: what the host's page may do, and the guest server.

Two separate servers on purpose. The Studio (``web.create_app``) stays bound to this computer. The
guest server exists only while a table is open, listens in the home network, and offers nothing but
the table, the running game as the asking person may see it, the play decks and the pictures' public
card facts. No collection, ratings, series, recordings, export or deletion can be reached there.

A guest proves the seat with a random secret in a cookie. The connection is plain HTTP, as usual in
a home network: whoever can read the network traffic can read the game.
"""

from __future__ import annotations

import contextlib
import hashlib
import ipaddress
import os
import secrets
import socket
import threading
import time
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, cast

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import games, launch, play_decks, postgame
from .friends import DeckChoice, FriendsError, FriendsHost
from .images import public_card
from .play import DEFAULT_AI_DELAY_MS, InteractiveGameSession, InteractivePlayManager
from .play_decks_api import play_deck_router
from .qr import svg_data_url
from .store import StudioStore

if TYPE_CHECKING:
    import uvicorn

GUEST_PORT = 8766
_PORT_TRIES = 10
COOKIE = "table_seat"
DEVICE_COOKIE = "table_device"
_DEVICE_AGE = 400 * 24 * 3600
_COOKIE_AGE = 7 * 24 * 3600
MAX_BODY_BYTES = 256 * 1024
_STATIC = Path(__file__).parent / "static"
_GUEST_PAGES = frozenset({"freunde.html", "partie.html", "spieldeck.html"})
_GUEST_GAME_KEYS = (
    "game_id",
    "header",
    "running",
    "frames",
    "cohort",
    "played_seats",
    "table_size",
)
_GUEST_RESULT_KEYS = frozenset(
    {
        "kind",
        "game_id",
        "status",
        "winner_seats",
        "decision_count",
        "forced_decisions_skipped",
        "failure_class",
        "game_reached_engine_end",
        "shutdown_disposition",
        "uncredited_winner_seats",
        "ai_controlled_seats",
    }
)
_GUEST_SUFFIXES = frozenset({".js", ".css", ".woff2"})


# ---- bodies ------------------------------------------------------------------------------------


class OpenBody(BaseModel):
    name: str = Field(default="", max_length=60)
    seats: int = Field(default=4, ge=2, le=6)
    host_plays: bool = True


class JoinBody(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=60)


class DeckBody(BaseModel):
    ref: str = Field(min_length=1, max_length=200)


class ReadyBody(BaseModel):
    ready: bool


class ChatBody(BaseModel):
    text: str = Field(min_length=1, max_length=400)


class SeatBody(BaseModel):
    kind: Literal["open", "ai"]


class CountBody(BaseModel):
    seats: int = Field(ge=2, le=6)


class ControlBody(BaseModel):
    ai: bool


class StartBody(BaseModel):
    seed: int | None = Field(default=None, ge=0, le=2_000_000_000)
    ai_delay_ms: int = Field(default=DEFAULT_AI_DELAY_MS, ge=0, le=5_000)
    free_mulligans: int | None = Field(default=None, ge=0, le=7)
    range_of_influence: str | None = Field(default=None, max_length=20)


class AnswerBody(BaseModel):
    decision_id: str = Field(min_length=1, max_length=200)
    selected_option_ids: list[Annotated[str, Field(max_length=300)]] = Field(
        default_factory=list, max_length=200
    )
    ordering: list[Annotated[str, Field(max_length=300)]] = Field(
        default_factory=list, max_length=200
    )
    numeric_choice: int | None = None
    numeric_choices: list[int] | None = Field(default=None, max_length=200)
    start: int | None = Field(default=None, ge=0)


class CardNamesBody(BaseModel):
    names: list[Annotated[str, Field(max_length=200)]] = Field(max_length=500)


# ---- decks -------------------------------------------------------------------------------------


def deck_loader(
    open_store: Callable[[], StudioStore], data_folder: Callable[[], str | Path]
) -> Callable[[str], DeckChoice]:
    """Reads a deck of any source and checks it, so a game never starts with a broken one."""

    def load(ref: str) -> DeckChoice:
        source, _, key = ref.partition(":")
        try:
            if source == "play":
                snapshot = play_decks.load_snapshot(data_folder(), key)
            elif source == "precon":
                snapshot = launch.precon_snapshot(key)
            else:
                store = open_store()
                try:
                    snapshot = launch.validated_revision_snapshot(store, key)
                finally:
                    store.close()
        except KeyError as error:
            raise FriendsError("deck", "Dieses Deck gibt es nicht.", 404) from error
        except ValueError as error:
            raise FriendsError("deck", str(error), 422) from error
        unknown = launch.cards_unsupported_by_engine(snapshot) or launch.cards_unknown_to_pilots(
            snapshot
        )
        if unknown:
            raise FriendsError(
                "deck",
                "Diese Karten kann die Spiel-Engine noch nicht: " + ", ".join(unknown[:8]),
                422,
            )
        commander = snapshot.get("commander")
        names = commander.get("commanders") if isinstance(commander, dict) else None
        return DeckChoice(
            ref,
            str(snapshot.get("name") or snapshot["deck_id"]),
            [str(name) for name in names] if isinstance(names, list) else [],
            snapshot,
        )

    return load


# ---- routes both servers share -----------------------------------------------------------------


def refuse(error: FriendsError) -> JSONResponse:
    return JSONResponse({"detail": error.message, "code": error.code}, status_code=error.status)


def _table_router(
    table: FriendsHost,
    seat_of: Callable[[Request], int | None],
    *,
    host: bool,
    may_choose: Callable[[Request, str], bool] = lambda _request, _ref: True,
) -> APIRouter:
    """The table itself: look, choose a deck, get ready, chat."""
    router = APIRouter(prefix="/api/friends")

    def mine(request: Request) -> int:
        seat = seat_of(request)
        if seat is None:
            raise FriendsError("seat", "Du sitzt nicht an diesem Tisch.", 403)
        return seat

    @router.get("/table")
    def look(
        request: Request,
        since: int | None = Query(default=None, ge=0),
    ) -> dict[str, object]:
        view = table.view(seat_of(request), host=host)
        if since is not None and view["revision"] == since:
            # who is online changes without a new revision
            seats = cast(list[dict[str, object]], view["seats"])
            return {
                "unchanged": True,
                "revision": since,
                "state": view["state"],
                "online": [seat["online"] for seat in seats],
            }
        return view

    @router.get("/precons")
    def precons() -> dict[str, object]:
        return {"decks": launch.opponent_decks()}

    @router.post("/deck")
    def deck(body: DeckBody, request: Request) -> dict[str, object]:
        seat = mine(request)
        if not may_choose(request, body.ref):
            raise FriendsError("deck", "Dieses Deck gibt es nicht.", 404)
        table.choose_deck(seat, body.ref)
        return table.view(seat, host=host)

    @router.post("/ready")
    def ready(body: ReadyBody, request: Request) -> dict[str, object]:
        seat = mine(request)
        table.set_ready(seat, body.ready)
        return table.view(seat, host=host)

    @router.post("/chat")
    def chat(body: ChatBody, request: Request) -> dict[str, object]:
        seat = seat_of(request)
        if seat is None and not host:
            raise FriendsError("seat", "Du sitzt nicht an diesem Tisch.", 403)
        table.say(seat, body.text)
        return table.view(seat, host=host)

    return router


# ---- the host's page ---------------------------------------------------------------------------


def host_router(table: FriendsHost, server: GuestServer) -> APIRouter:
    router = APIRouter()
    router.include_router(_table_router(table, lambda _request: table.host_seat(), host=True))

    def answer() -> dict[str, object]:
        return {**table.view(table.host_seat(), host=True), **server.invitation(table.code)}

    @router.get("/api/friends/host")
    def look() -> dict[str, object]:
        return answer()

    @router.post("/api/friends/open")
    def open_table(body: OpenBody) -> dict[str, object]:
        table.open(body.name, body.seats, host_plays=body.host_plays)
        try:
            server.start()
        except OSError as error:
            table.close()
            raise FriendsError(
                "network", f"Der Tisch lässt sich im Netzwerk nicht öffnen: {error}", 503
            ) from error
        return answer()

    @router.post("/api/friends/close")
    def close_table() -> dict[str, object]:
        table.close()
        server.stop()
        return answer()

    @router.post("/api/friends/seats")
    def seat_count(body: CountBody) -> dict[str, object]:
        table.set_seat_count(body.seats)
        return answer()

    @router.post("/api/friends/seat/{number}")
    def seat_kind(number: int, body: SeatBody) -> dict[str, object]:
        table.set_seat_kind(number, body.kind)
        return answer()

    @router.post("/api/friends/seat/{number}/deck")
    def seat_deck(number: int, body: DeckBody) -> dict[str, object]:
        """The host chooses the deck of an AI seat (or helps a friend)."""
        table.choose_deck(number, body.ref)
        return answer()

    @router.post("/api/friends/seat/{number}/control")
    def seat_control(number: int, body: ControlBody) -> dict[str, object]:
        table.control(number, ai=body.ai)
        return answer()

    @router.post("/api/friends/start")
    def start(body: StartBody) -> dict[str, object]:
        table.start(**body.model_dump())
        return answer()

    return router


# ---- the guest server --------------------------------------------------------------------------


def _home_address(text: str) -> bool:
    try:
        address = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    if mapped is not None:
        address = mapped
    return address.is_private or address.is_loopback or address.is_link_local


def _known_host(header: str) -> bool:
    """The address a guest typed: an address of the home network or this computer's own name.

    Any other name would be a web page elsewhere that points its name at this computer."""
    host = header.rsplit(":", 1)[0] if not header.endswith("]") else header
    host = host.strip("[]").casefold()
    own = socket.gethostname().casefold()
    names = {"localhost", "testserver", own, f"{own}.local", f"{own}.fritz.box", f"{own}.home"}
    return host in names or _home_address(host)


def guest_app(
    table: FriendsHost,
    play_manager: InteractivePlayManager,
    open_store: Callable[[], StudioStore],
    data_folder: Callable[[], Path],
    csp: str,
) -> FastAPI:
    app = FastAPI(title="Commander", docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(FriendsError)
    async def refused(_request: Request, error: Exception) -> Response:
        return refuse(cast(FriendsError, error))

    @app.middleware("http")
    async def home_network_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        client = request.client.host if request.client else ""
        if not (_home_address(client) or client == "testclient"):
            return JSONResponse({"detail": "home network only"}, status_code=403)
        if not _known_host(request.headers.get("host", "")):
            return JSONResponse({"detail": "unknown address"}, status_code=403)
        if request.method not in {"GET", "HEAD"}:
            if request.headers.get("x-studio") != "1":
                return JSONResponse({"detail": "missing request marker"}, status_code=403)
            length = request.headers.get("content-length", "")
            # a body sent in pieces would not have to keep to the length it names
            if (
                "transfer-encoding" in request.headers
                or not length.isdigit()
                or int(length) > MAX_BODY_BYTES
            ):
                return JSONResponse({"detail": "request too large"}, status_code=413)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = csp
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = (
            "no-store" if request.url.path.startswith("/api/") else "no-cache"
        )
        return response

    def seat_of(request: Request) -> int | None:
        return table.seat_of(request.cookies.get(COOKIE))

    def my_seat(request: Request) -> int:
        seat = seat_of(request)
        if seat is None:
            raise FriendsError("seat", "Du sitzt nicht an diesem Tisch.", 403)
        return seat

    def my_place(seat: int = Depends(my_seat)) -> int:
        """The own seat in the game: who sat down later has none and sees nothing of it."""
        if not table.played(seat):
            raise HTTPException(404, "unknown game")
        return seat

    def my_game(game_id: str) -> str:
        if table.game_id is None or game_id != table.game_id:
            raise HTTPException(404, "unknown game")
        return game_id

    def for_guest(shown: dict[str, object]) -> dict[str, object]:
        """Without what belongs to the host's computer (file paths, engine output) and, also
        after the game, without the seed and what was read out of the others' decks."""
        header, result = shown.get("header"), shown.get("result")
        cut = dict(shown)
        if isinstance(header, Mapping):
            cut["header"] = games.running_header(header)
        if isinstance(result, Mapping):
            cut["result"] = {k: v for k, v in result.items() if k in _GUEST_RESULT_KEYS}
        return cut

    def my_session(game_id: str) -> InteractiveGameSession:
        session = play_manager.get(my_game(game_id))
        if session is None:
            raise HTTPException(404, "no active interactive game")
        return session

    def device_of(request: Request) -> str:
        """Which device saved a deck; kept over the evening, so next week it is still theirs."""
        known = request.cookies.get(DEVICE_COOKIE)
        if not known:
            raise HTTPException(403, "take a seat first")
        return hashlib.sha256(known.encode()).hexdigest()[:32]

    def chosen_by_others(request: Request) -> frozenset[str]:
        return table.decks_of_others(seat_of(request))

    def may_choose(request: Request, ref: str) -> bool:
        """Ready-made decks, and the play decks this guest may also read."""
        source, _, key = ref.partition(":")
        if source != "play":
            return source == "precon"
        owner = play_decks.deck_owner(data_folder(), key)
        if owner == "":
            return ref not in chosen_by_others(request)
        return owner == device_of(request)

    app.include_router(_table_router(table, seat_of, host=False, may_choose=may_choose))
    app.include_router(
        play_deck_router(
            open_store,
            data_folder,
            may_delete=False,
            guest_of=device_of,
            hidden_from=chosen_by_others,
        ),
        dependencies=[Depends(my_seat)],
    )

    @app.post("/api/friends/join")
    def join(body: JoinBody, request: Request, response: Response) -> dict[str, object]:
        seat = seat_of(request)
        if not request.cookies.get(DEVICE_COOKIE):
            response.set_cookie(
                DEVICE_COOKIE,
                secrets.token_urlsafe(24),
                max_age=_DEVICE_AGE,
                httponly=True,
                samesite="strict",
                path="/",
            )
        if seat is None:
            client = request.client.host if request.client else ""
            seat, token = table.join(body.code, body.name, client)
            response.set_cookie(
                COOKIE, token, max_age=_COOKIE_AGE, httponly=True, samesite="strict", path="/"
            )
        return table.view(seat)

    @app.post("/api/friends/leave")
    def leave(response: Response, seat: int = Depends(my_seat)) -> dict[str, object]:
        running = table.running()
        table.leave(seat)
        if not running:
            response.delete_cookie(COOKIE, path="/")
            return table.view(None)
        return table.view(seat)

    @app.post("/api/friends/back")
    def back(seat: int = Depends(my_seat)) -> dict[str, object]:
        """The person takes the own seat back from the AI."""
        table.control(seat, ai=False)
        return table.view(seat)

    @app.get("/api/games")
    def my_games(seat: int = Depends(my_seat)) -> list[dict[str, object]]:
        """The game of this table and nothing else the Studio has recorded."""
        wanted = table.game_id if table.played(seat) else None
        entries = games.list_games(data_folder(), live_game_ids=play_manager.live_ids())
        return [
            for_guest({key: entry[key] for key in _GUEST_GAME_KEYS if key in entry})
            for entry in entries
            if wanted is not None and entry.get("game_id") == wanted
        ]

    @app.get("/api/play/{game_id}")
    def state(
        game_id: str,
        seat: int = Depends(my_place),
        start: int = Query(default=0, ge=0),
        count: int = Query(default=200, ge=0, le=1000),
        since: int | None = Query(default=None, ge=0),
        wait_ms: int = Query(default=0, ge=0, le=60_000),
    ) -> dict[str, object]:
        try:
            return for_guest(
                play_manager.snapshot(
                    data_folder(),
                    my_game(game_id),
                    start=start,
                    count=count,
                    since=since,
                    wait_seconds=wait_ms / 1000.0,
                    seat=seat,
                )
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error

    @app.get("/api/games/{game_id}/postgame")
    def after_the_game(game_id: str, seat: int = Depends(my_place)) -> dict[str, object]:
        """The report of the own seat; nothing is stored and the host's notes stay with the host."""
        try:
            summary = postgame.summarize_game_for_postgame(
                data_folder(),
                my_game(game_id),
                seat=seat,
                live_game_ids=play_manager.live_ids(),
                viewer_seat=seat,
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error
        return {**summary, "seed": None, "notes": []}

    @app.post("/api/play/{game_id}/decision")
    def decide(game_id: str, body: AnswerBody, seat: int = Depends(my_place)) -> dict[str, object]:
        session = my_session(game_id)
        try:
            accepted = session.submit_decision(body.model_dump(exclude={"start"}), seat=seat)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except TimeoutError as error:
            raise HTTPException(504, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        if body.start is None:
            return accepted
        try:
            shown = play_manager.snapshot(
                data_folder(), game_id, start=body.start, count=1000, seat=seat
            )
        except (KeyError, ValueError):
            return accepted
        return {**accepted, "state": for_guest(shown)}

    @app.post("/api/play/{game_id}/concede")
    def concede(game_id: str, seat: int = Depends(my_place)) -> dict[str, object]:
        """A person concedes the own seat, whatever seat the request names."""
        try:
            return my_session(game_id).concede(seat)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except TimeoutError as error:
            raise HTTPException(504, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/play/{game_id}/speed")
    def speed(game_id: str, _seat: int = Depends(my_place)) -> dict[str, object]:
        """The pace belongs to the host; the page of a guest is told the pace as it is."""
        return {"ai_delay_ms": my_session(game_id).ai_delay_ms}

    @app.post("/api/public-cards", dependencies=[Depends(my_seat)])
    def public_cards(body: CardNamesBody) -> dict[str, object]:
        store = open_store()
        try:
            found: dict[str, object] = {}
            for name in body.names:
                card = public_card(store, name)
                if card is not None:
                    card.pop("image_front", None)
                    found[name] = card
            return found
        finally:
            store.close()

    @app.get("/img/by-name", dependencies=[Depends(my_seat)])
    @app.get("/img-name", dependencies=[Depends(my_seat)])
    def picture(
        name: str = Query(min_length=1, max_length=200), optional: bool = False, art: bool = False
    ) -> Response:
        from .images import web_image_url_by_name

        store = open_store()
        try:
            address = web_image_url_by_name(store, name, art=art)
        finally:
            store.close()
        if address is None and optional:
            return Response(status_code=204)
        if address is None:
            raise HTTPException(404, "no picture")
        return RedirectResponse(address, status_code=302)

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    @app.get("/")
    def entrance(c: str = Query(default="", max_length=20)) -> Response:
        code = "".join(ch for ch in c if ch.isalnum())
        return RedirectResponse(
            f"/freunde.html?c={code}" if code else "/freunde.html", status_code=302
        )

    @app.get("/{name}")
    def page(name: str) -> Response:
        path = _STATIC / name
        allowed = name in _GUEST_PAGES or (Path(name).suffix in _GUEST_SUFFIXES)
        if not allowed or path.parent != _STATIC or not path.is_file():
            raise HTTPException(404, "not found")
        if path.suffix == ".html":
            # the pages hide what only the host's Studio has (menu, recordings, deletion)
            text = path.read_text(encoding="utf-8").replace("<html ", '<html data-guest="1" ', 1)
            return HTMLResponse(text)
        return FileResponse(path)

    return app


def home_addresses() -> list[str]:
    """This computer's own addresses in the home network, the most likely one first."""
    found: list[str] = []
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe,
        contextlib.suppress(OSError),
    ):
        # chooses the network card of the default route; nothing is sent
        probe.connect(("192.0.2.1", 9))
        found.append(probe.getsockname()[0])
    with contextlib.suppress(OSError):
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    kept: list[str] = []
    for text in found:
        address = ipaddress.ip_address(text)
        if address.is_private and not address.is_loopback and text not in kept:
            kept.append(text)
    return kept


class GuestServer:
    """Runs the guest app in the home network while a table is open."""

    def __init__(self, make_app: Callable[[], FastAPI], *, port: int = GUEST_PORT) -> None:
        self._make_app = make_app
        self._wanted_port = port
        self._lock = threading.Lock()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.port: int | None = None

    def start(self) -> None:
        with self._lock:
            if self._server is not None:
                return
            listener = self._listen()
            self.port = int(listener.getsockname()[1])
            # Only here: the web version (integrations/studio_web) has no server package.
            import uvicorn

            server = uvicorn.Server(
                uvicorn.Config(self._make_app(), log_level="warning", lifespan="off")
            )
            thread = threading.Thread(
                target=server.run,
                kwargs={"sockets": [listener]},
                name="friends-guest-server",
                daemon=True,
            )
            thread.start()
            deadline = time.monotonic() + 10.0
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            if not server.started:
                server.should_exit = True
                listener.close()
                self.port = None
                raise OSError("der Server für Gäste startet nicht")
            self._server, self._thread = server, thread

    def _listen(self) -> socket.socket:
        last: OSError | None = None
        for port in range(self._wanted_port, self._wanted_port + _PORT_TRIES):
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":  # there it would let two programs share one port
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("0.0.0.0", port))
                listener.listen(64)
                return listener
            except OSError as error:
                listener.close()
                last = error
        raise last if last is not None else OSError("kein freier Anschluss")

    def stop(self) -> None:
        with self._lock:
            server, thread = self._server, self._thread
            self._server = self._thread = None
            self.port = None
        if server is not None:
            server.should_exit = True
            server.force_exit = True
        if thread is not None:
            thread.join(timeout=5.0)

    def invitation(self, code: str | None) -> dict[str, object]:
        """The links a friend can open, and the first of them as a QR code."""
        if self.port is None or code is None:
            return {"links": [], "qr": None}
        links = [f"http://{address}:{self.port}/?c={code}" for address in home_addresses()]
        return {"links": links, "qr": svg_data_url(links[0]) if links else None}
