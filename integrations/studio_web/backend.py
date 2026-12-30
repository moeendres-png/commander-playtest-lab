"""The Studio application inside the browser (Pyodide): the server side of the web build.

The page asks ``handle`` instead of a local server. It runs the unchanged Studio application
(``commander_lab.studio.web.create_app``) in one thread, refuses the PLAY and SIMULATE routes
that need the engine, and tells the page after every request which table groups were written, so
the page knows which prepared answers are still true.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote

STORE = Path(os.environ.get("COMMANDER_LAB_STUDIO_DATA", "/store"))
SECTIONS = Path(os.environ.get("STUDIO_WEB_SECTIONS", "/app/web_sections.json"))
DATABASE = "studio.sqlite3"

# What needs the engine or a Java process: a clear refusal instead of a half-started run.
BLOCKED = re.compile(
    r"^(POST|PUT|DELETE) /api/(simulations|experiments|campaigns|games|play|play-decks|friends|engine-check)"
    r"(/|$)"
)
BLOCKED_TEXT = (
    "This version is for building decks only: playing, simulating and the engine check run in the "
    "Studio on the PC. / "
    "Diese Fassung ist nur zum Deckbau: Spielen, Simulieren und die Engine-Prüfung laufen im "
    "Studio auf dem PC."
)


def _single_thread() -> None:
    """The browser build of Python has no threads: worker calls run in place, and the background
    warm-ups (their results are computed on demand anyway) do not start."""
    import anyio.to_thread

    async def run_in_place(func: Callable[..., object], *args: object, **_: object) -> object:
        return func(*args)

    anyio.to_thread.run_sync = run_in_place  # type: ignore[assignment]
    threading.Thread.start = lambda self: None  # type: ignore[method-assign]


def database_counter() -> int:
    """SQLite's file change counter (header bytes 24 to 28); 0 without a file."""
    try:
        with (STORE / DATABASE).open("rb") as handle:
            return int.from_bytes(handle.read(28)[24:28], "big")
    except OSError:
        return 0


# The table of the sources belongs to the imports. It counts on its own here, because reading in a
# backup adds the sources of its decks and leaves every other import table alone.
SOURCES = "sources"


class Versions:
    """One number per table group (0: as packed), raised by every request that wrote the group.

    The proof comes from ``commander_lab.studio.cache``: a proven write window raises the
    generations of exactly the written groups. A changed file without such a proof counts as a
    write to every group (fail closed)."""

    def __init__(self, known: dict[str, int], counter: int | None) -> None:
        from commander_lab.studio import cache

        names = [*(group.value for group in cache.Group), SOURCES]
        self.values = {name: int(known.get(name, 0)) for name in names}
        self.counter = database_counter()
        if counter is not None and counter != self.counter:
            self.raise_groups(self.values)

    def raise_groups(self, groups: object) -> None:
        # At least the present second: a number never comes back after a move to a fresh store, so an
        # answer kept from before cannot match.
        now = int(time.time())
        for group in list(cast("dict[str, int]", groups)):
            self.values[group] = max(self.values[group] + 1, now)

    @staticmethod
    def _generations() -> tuple[dict[str, int], int | None]:
        from commander_lab.studio import cache

        state = cache._states.get(str(STORE / DATABASE))
        if state is None:
            return {}, None
        return (
            {group.value: number for group, number in state.gen.items()},
            None if state.anchor is None else state.anchor[1],
        )

    def before(self) -> dict[str, int]:
        return self._generations()[0]

    def after(self, before: dict[str, int]) -> None:
        counter = database_counter()
        if counter == self.counter:
            return
        self.counter = counter
        now, anchor = self._generations()
        if not before or anchor != counter:
            self.raise_groups(self.values)
            return
        written = {group: 1 for group, number in now.items() if before.get(group) != number}
        if "import" in written:
            written[SOURCES] = 1
        self.raise_groups(written)

    def report(self) -> dict[str, object]:
        return {"counter": self.counter, "values": dict(self.values)}


def anchor_cache() -> None:
    """Let the cache know the current state of the file, so that the first write of a session is
    a proven window and not an unexplained change."""
    from commander_lab.studio import cache
    from commander_lab.studio.store import StudioStore

    store = StudioStore.open(STORE)
    try:
        cache.cached(store, ("web_anchor",), lambda: b"")
    finally:
        store.close()


_versions: Versions | None = None
_app: Any = None
# The prepared sections were computed from the packed store and say nothing about another one.
_packed_store = False
_wrapped = False


def section_homes() -> dict[str, Any]:
    """The slow parts of the data report that do not depend on the day, and where they live.
    ``scripts/build_studio_web.py`` prepares exactly these."""
    from commander_lab.studio import corpus_audit, data_report, gc_band, signals

    return {
        "_roles": data_report,
        "_commanders": data_report,
        "_corpus": data_report,
        "_audit_counts": corpus_audit,
        "gc_band_crosstab": gc_band,
        "compute_store_signal_rate_alarms": signals,
    }


def _prepared_sections() -> None:
    """Use the prepared sections of the data report while the tables they read are unchanged.
    They walk every commander of the store and take a minute on a phone."""
    global _wrapped
    if _wrapped or not SECTIONS.is_file():
        return
    _wrapped = True
    prepared = json.loads(SECTIONS.read_text(encoding="utf-8"))
    if "bridge_qualification" in prepared:
        # Told from the Git history, which stays at home: the state of the packed commit.
        from commander_lab import bridge_qualification as qualification

        qualification.bridge_qualification = lambda *_, **__: dict(
            prepared["bridge_qualification"]["value"]
        )

    def wrap(name: str, original: Callable[..., object]) -> Callable[..., object]:
        entry = prepared[name]

        def section(*args: object, **kwargs: object) -> object:
            given = {key: value for key, value in kwargs.items() if value is not None}
            assert _versions is not None
            if (
                _packed_store
                and not given
                and all(_versions.values[group] == 0 for group in entry["reads"])
            ):
                return entry["value"]
            return original(*args, **kwargs)

        return section

    for name, home in section_homes().items():
        if name in prepared:
            setattr(home, name, wrap(name, getattr(home, name)))


def start(known_json: str, packed_store: bool) -> str:
    """Open the store and build the application. ``known_json``: what the page remembered
    (``values`` and ``counter``), or ``{}`` for a fresh store. ``packed_store``: the store comes
    from this build, so the prepared sections belong to it."""
    global _app, _versions, _packed_store
    from commander_lab.studio.web import create_app

    _packed_store = packed_store
    known = json.loads(known_json)
    # Opening may itself write (a schema step of a newer Studio): compare with the state before.
    _versions = Versions(known.get("values", {}), known.get("counter"))
    anchor_cache()
    _versions.after({})
    _prepared_sections()
    _app = create_app(STORE)
    return json.dumps(_versions.report())


async def _ask(
    method: str, target: str, headers: list[tuple[bytes, bytes]], body: bytes
) -> tuple[int, dict[str, str], bytes]:
    path, _, query = target.partition("?")
    status = 500
    answer_headers: dict[str, str] = {}
    parts: list[bytes] = []
    asked = False

    async def receive() -> dict[str, object]:
        nonlocal asked
        if asked:
            await asyncio.Event().wait()
        asked = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = int(message["status"])
            for key, value in message.get("headers", []):
                answer_headers[key.decode("latin-1").lower()] = value.decode("latin-1")
        elif message["type"] == "http.response.body":
            parts.append(bytes(message.get("body", b"")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": unquote(path),
        "raw_path": path.encode("latin-1"),
        "query_string": query.encode("latin-1"),
        "root_path": "",
        "headers": [(b"host", b"127.0.0.1"), *headers],
        "client": ("127.0.0.1", 0),
        "server": ("127.0.0.1", 80),
    }
    await cast("Callable[..., Awaitable[None]]", _app)(scope, receive, send)
    return status, answer_headers, b"".join(parts)


async def handle(
    method: str, target: str, headers_json: str, body: bytes
) -> tuple[int, str, bytes, str]:
    """One request of the page: status, headers (JSON), body and the write counters (JSON)."""
    assert _versions is not None
    path = unquote(target.partition("?")[0])
    if BLOCKED.match(f"{method} {path}"):
        answer = json.dumps({"detail": BLOCKED_TEXT}).encode("utf-8")
        return 403, '{"content-type":"application/json"}', answer, json.dumps(_versions.report())
    headers = [
        (key.lower().encode("latin-1"), str(value).encode("latin-1"))
        for key, value in json.loads(headers_json).items()
    ]
    before = _versions.before()
    try:
        status, answer_headers, answer = await _ask(method, target, headers, body)
    except Exception as error:
        print(f"studio-web {method} {path}: {type(error).__name__}: {error}", file=sys.stderr)
        status, answer_headers = 500, {"content-type": "application/json"}
        answer = b'{"detail":"Interner Fehler im Studio."}'
    _versions.after(before)
    return status, json.dumps(answer_headers), answer, json.dumps(_versions.report())


# -- the user's own data (decks, drafts, marks, notes, profiles) ------------------------------


def export_user_state(target: str) -> str:
    from commander_lab.studio import state_export
    from commander_lab.studio.store import StudioStore

    store = StudioStore.open(STORE)
    try:
        result = state_export.export_state(store, Path(target))
    finally:
        store.close()
    return json.dumps(result, default=str)


def replace_user_state(source: str) -> str:
    """Put the user data of ``source`` (a file of ``export-state``) in place of the present one, in
    one transaction: a bad file or a closed tab leaves the present data as they are."""
    from commander_lab.studio import state_export
    from commander_lab.studio.store import StudioStore, ensure_scryfall_cards

    assert _versions is not None
    given = Path(source)
    content = state_export.read_state(given).content
    named = state_export._plan_cards(cast("dict[str, object]", content["tables"]))
    untouched: set[str] = set()
    store = StudioStore.open(STORE)
    try:

        def imported() -> tuple[int, int]:
            prices = store.connection.execute("SELECT COUNT(*) FROM tam_cardmarket_price")
            return store.count("card"), int(prices.fetchone()[0])

        sources, before = store.count("source"), imported()
        # Cards not owned get their facts from the catalogue; what it does not know becomes a stub.
        known = {
            f"scryfall:{row[0]}": str(row[1])
            for row in store.connection.execute("SELECT oracle_id, name FROM scryfall_card")
        }
        ensure_scryfall_cards(
            store, [card for card, (_, name) in named.items() if known.get(card) == name]
        )
        result = state_export.import_state(store, given, replace=True)
        # Beside the user tables an import writes sources, stub rows for unknown cards and a note
        # in ``meta`` that only the export reads. Entered prices belong to the group ``import``.
        untouched.add("meta")
        if imported() == before and not before[1]:
            untouched.add("import")
        if store.count("source") == sources:
            untouched.add(SOURCES)
    finally:
        store.close()
        _versions.counter = database_counter()
        _versions.raise_groups({name: 1 for name in _versions.values if name not in untouched})
        anchor_cache()
    return json.dumps(
        {"rows": result["rows"], "card_stubs": result["card_stubs"], "state": _versions.report()},
        default=str,
    )


_single_thread()
