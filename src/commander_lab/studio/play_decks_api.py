"""HTTP routes of the play decks, one router for the Studio and for the guests' app."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import play_decks
from .store import StudioStore

_DECK_ID = r"^pd-[0-9a-f]{12}$"


class ListBody(BaseModel):
    text: str = Field(max_length=play_decks.MAX_TEXT_CHARS)
    name: str | None = Field(default=None, max_length=200)


class SaveBody(BaseModel):
    name: str = Field(max_length=200)
    text: str = Field(max_length=play_decks.MAX_TEXT_CHARS)
    id: str | None = Field(default=None, pattern=_DECK_ID)
    updated: str | None = Field(default=None, max_length=64)


def _marked(x_studio: Annotated[str | None, Header()] = None) -> None:
    """A form or script of another website cannot send this header."""
    if x_studio != "1":
        raise HTTPException(403, "missing request marker")


def _refusal(status: int, error: play_decks.PlayDeckError) -> HTTPException:
    return HTTPException(status, {"message": error.message, "message_en": error.message_en})


def play_deck_router(
    open_store: Callable[[], StudioStore],
    data_folder: Callable[[], Path],
    *,
    may_delete: bool,
    guest_of: Callable[[Request], str] | None = None,
    hidden_from: Callable[[Request], frozenset[str]] | None = None,
) -> APIRouter:
    """The routes under ``/api/play-decks``. ``may_delete`` is false for guests; ``guest_of``
    names the device a guest saves from (the host has none), ``hidden_from`` the decks
    (``play:<id>``) the other people at the table have chosen."""
    router = APIRouter(prefix="/api/play-decks")

    def index() -> play_decks.CardIndex:
        store = open_store()
        try:
            return play_decks.card_index(store)
        finally:
            store.close()

    def shown_to(request: Request) -> Callable[[str, str], bool]:
        """A guest sees the own decks and those of the host that no other seat plays."""
        if guest_of is None:
            return lambda _deck_id, _owner: True
        device = guest_of(request)
        hidden = hidden_from(request) if hidden_from is not None else frozenset()
        return lambda deck_id, owner: (
            owner == device or (owner == "" and f"play:{deck_id}" not in hidden)
        )

    @router.get("/cards")
    def cards(
        q: Annotated[str, Query(max_length=120)] = "",
        identity: Annotated[str, Query(pattern=r"^([WUBRGwubrg]{0,5}|[Cc])$")] = "",
        type: Annotated[str, Query(max_length=60)] = "",
        mv_min: Annotated[float | None, Query(ge=0, le=1000000)] = None,
        mv_max: Annotated[float | None, Query(ge=0, le=1000000)] = None,
        commanders: bool = False,
        partner_of: Annotated[str, Query(max_length=200)] = "",
        sort: Literal["name", "mv", "rank"] = "name",
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        limit: Annotated[int, Query(ge=1, le=play_decks.MAX_PAGE)] = 60,
    ) -> dict[str, object]:
        return play_decks.search_cards(
            index(),
            q=q,
            identity=identity or None,
            type_words=type,
            mv_min=mv_min,
            mv_max=mv_max,
            commanders=commanders,
            partner_of=partner_of,
            sort=sort,
            offset=offset,
            limit=limit,
        )

    @router.post("/check", dependencies=[Depends(_marked)])
    def check(body: ListBody) -> dict[str, object]:
        try:
            return play_decks.check_text(index(), body.text, body.name)
        except play_decks.PlayDeckError as error:
            raise _refusal(422, error) from error

    @router.get("")
    def decks(request: Request) -> dict[str, object]:
        found = play_decks.list_decks(index(), data_folder(), shown=shown_to(request))
        return {"decks": found, "may_delete": may_delete}

    @router.post("", dependencies=[Depends(_marked)])
    def save(body: SaveBody, request: Request) -> dict[str, object]:
        try:
            return play_decks.save_deck(
                index(),
                data_folder(),
                name=body.name,
                text=body.text,
                deck_id=body.id,
                updated=body.updated,
                guest=guest_of(request) if guest_of is not None else None,
            )
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except play_decks.StaleDeckError as error:
            raise _refusal(409, error) from error
        except play_decks.PlayDeckError as error:
            raise _refusal(422, error) from error

    @router.get("/{deck_id}")
    def deck(deck_id: str, request: Request) -> dict[str, object]:
        try:
            return play_decks.read_deck(index(), data_folder(), deck_id, shown=shown_to(request))
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except play_decks.PlayDeckError as error:
            raise _refusal(422, error) from error

    @router.delete("/{deck_id}", dependencies=[Depends(_marked)])
    def delete(deck_id: str) -> dict[str, object]:
        if not may_delete:
            raise HTTPException(403, "only the host deletes decks")
        try:
            play_decks.delete_deck(data_folder(), deck_id)
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        return {"deleted": deck_id}

    return router
