"""Remembered answers of expensive read routes (#1563).

Several read routes (``/api/evidence``, ``/api/pool``, ``/api/roles/audit`` and others)
recomputed the same answer on every call although nothing had changed. Here an answer is kept
as the JSON bytes the route would send, keyed by

- the store state (``cache.cached``: the generations of the table groups the route's kind
  ``answer:<route>`` reads, so every committed write, import or mark change those groups see
  makes the next request recompute; an open transaction or an in-memory store is never
  remembered),
- the route name and all of its parameters, and
- the identity (path, size, SHA-256 of the content) of every data file the answer reads per call
  (``files``), so a changed repository file is seen at once, also when it was rewritten with the
  same size inside the same clock tick (size and modification time alone miss that, #1615).

The bytes are produced exactly as FastAPI produces them for the route's declared return type
(``TypeAdapter.validate_python`` then ``dump_json``, the framework's own fast path), so a
remembered answer is byte-identical to a computed one. Bytes cannot be changed by a caller:
the remembered value is safe by construction, whatever a reader does with what it gets.

Size: the answers share the size limit of ``cache`` and have a limit of their own there (all
``answer:<route>`` kinds together: at most ``cache.KIND_LIMITS['answer']`` entries and bytes), so many distinct
parameters (a search typed letter by letter) push out older answers, never the warm figures
behind them.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Hashable, Iterable
from pathlib import Path
from typing import Literal

from fastapi import Response
from pydantic import TypeAdapter

from . import cache
from .store import StudioStore

OBJECT = TypeAdapter(dict[str, object])
OBJECT_LIST = TypeAdapter(list[dict[str, object]])


type ContentStamp = tuple[str, int, str] | tuple[str, None, None]

_HASH_CHUNK_BYTES = 1 << 20
type Shape = Literal["object", "list"]


def content_stamp(path: str | Path) -> ContentStamp:
    """Path, size and SHA-256 of the content of a data file (``None`` twice when it is absent
    or cannot be read). The content is read on every call, so a rewrite that keeps size and
    modification time still changes the stamp."""
    digest = hashlib.sha256()
    size = 0
    try:
        with open(path, "rb") as handle:
            while chunk := handle.read(_HASH_CHUNK_BYTES):
                digest.update(chunk)
                size += len(chunk)
    except OSError:
        return (str(path), None, None)
    return (str(path), size, digest.hexdigest())


def dump(value: object, shape: Shape = "object") -> bytes:
    """The JSON bytes FastAPI sends for ``value`` from a route declared to return
    ``dict[str, object]`` (``shape`` ``object``) or ``list[dict[str, object]]`` (``list``)."""
    if shape == "list":
        return OBJECT_LIST.dump_json(
            OBJECT_LIST.validate_python(value, from_attributes=True), by_alias=True
        )
    return OBJECT.dump_json(OBJECT.validate_python(value, from_attributes=True), by_alias=True)


def _response(body: bytes) -> Response:
    return Response(content=body, media_type="application/json")


def json_answer(
    store: StudioStore,
    name: str,
    params: tuple[Hashable, ...],
    compute: Callable[[], object],
    *,
    files: Iterable[str | Path] = (),
    shape: Shape = "object",
) -> Response:
    """The answer of route ``name`` for ``params``, remembered per store state and data files.
    ``compute`` may raise (the error reaches the route as before and nothing is kept)."""
    key = ("answer", name, params, tuple(content_stamp(path) for path in files))
    return _response(cache.cached(store, key, lambda: dump(compute(), shape)))


__all__ = [
    "OBJECT",
    "OBJECT_LIST",
    "content_stamp",
    "dump",
    "json_answer",
]
