"""Local web application of the Studio: PLAY and SIMULATE.

It listens on this machine only. The browser gets card data, deck lists and counts from
the Studio store; card images are loaded directly from ``https://cards.scryfall.io`` with
``referrerpolicy="no-referrer"`` (legacy ``/img/...`` routes redirect there with 302).
Nothing here decides rules: the data check reads stored facts, the Rules Core stays the
binding check for play.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, cast

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from . import (
    cache,
    card_outcomes,
    deck_book,
    deck_entry,
    deck_series,
    engine_check,
    experiments,
    friends,
    friends_web,
    games,
    launch,
    maturity,
    number_contract,
    paired_comparison,
    paired_series,
    play,
    play_decks,
    postgame,
    run_modes,
    simulate_export,
)
from .decks import (
    EXPORT_TEXT_FORMATS,
    RevisionCard,
    StaleParent,
    baseline_decks_for_commander,
    export_text,
    lab_snapshot,
    list_rows,
    revision_rows,
)
from .images import image_cache_status, public_card, web_image_url, web_image_url_by_name
from .launch import MAX_GAMES_PER_JVM, MAX_WORKERS, MIN_GAMES_PER_JVM, MIN_WORKERS
from .play_decks_api import play_deck_router
from .store import StudioStore, studio_data_dir

# What the write routes declare to the cache (``cache.write``). The cache also watches what each
# write really changes; a write outside its declaration drops every remembered figure.
# A stored list may also add the catalog entry of its cards (``ensure_scryfall_cards``).
_DECKS_AND_CATALOG = frozenset({cache.Group.DECKS, cache.Group.IMPORT})
# The experiment index (B2, #1658); adopting a variant also moves the deck's ``main`` branch.
_EXPERIMENTS = frozenset({cache.Group.SIMULATION})
_EXPERIMENT_DECISION = frozenset({cache.Group.SIMULATION, cache.Group.DECKS})


STATIC = Path(__file__).resolve().parent / "static"
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "testserver"})
STORE_BUSY_MESSAGE = "Speicher belegt, bitte erneut versuchen."


def _store_busy(error: sqlite3.OperationalError) -> bool:
    """The write lock was not free in time (another process writes): worth a retry, not a 500."""
    text = str(error).casefold()
    return "locked" in text or "busy" in text


_CSP = (
    "default-src 'self'; img-src 'self' data: https://cards.scryfall.io; style-src 'self'; "
    "script-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class CardEntry(BaseModel):
    card_id: str
    quantity: int = Field(default=1, ge=1, le=99)
    zone: str = Field(default="main", pattern="^(commander|main)$")


class ListBody(BaseModel):
    cards: list[CardEntry]
    owned_only: bool = True
    include_unowned: bool = False


class TextDeckBody(BaseModel):
    text: str = Field(min_length=1, max_length=play_decks.MAX_TEXT_CHARS)
    name: str | None = Field(default=None, max_length=play_decks.MAX_NAME_CHARS)
    # given: the list becomes the next revision of this deck
    deck_id: str | None = Field(default=None, min_length=1, max_length=200)
    note: str = Field(default="", max_length=500)


class GameBody(BaseModel):
    revision_id: str = Field(min_length=1, max_length=200)
    # the Partie page: at most six seats (launch.MAX_PARTIE_SEATS, #1672)
    opponent_ids: list[str] = Field(min_length=1, max_length=launch.MAX_PARTIE_SEATS - 1)
    seed: int = Field(ge=0, le=2_000_000_000)
    style: float | None = Field(default=None, ge=0.0, le=1.0)
    seat_styles: list[float] | None = None
    human_seats: list[int] | None = None
    decision_timeout_seconds: int = Field(default=0, ge=0, le=86_400)
    ai_delay_ms: int = Field(default=play.DEFAULT_AI_DELAY_MS, ge=0, le=5_000)
    free_mulligans: StrictInt | None = Field(default=None, ge=0, le=7)
    range_of_influence: Literal["ALL", "ONE", "TWO"] | None = None


class PlayDecisionBody(BaseModel):
    decision_id: str = Field(min_length=1, max_length=200)
    selected_option_ids: list[str] = Field(default_factory=list, max_length=200)
    ordering: list[str] = Field(default_factory=list, max_length=200)
    numeric_choice: int | None = None
    numeric_choices: list[int] | None = None
    # The number of frames the page already holds (#1578). Given, the answer also carries the
    # state of the game from that frame on, built exactly like ``GET /api/play`` builds it.
    start: int | None = Field(default=None, ge=0)


class PlayConcedeBody(BaseModel):
    seat: int | None = Field(default=None, ge=0, le=5)


class PlaySpeedBody(BaseModel):
    ai_delay_ms: int = Field(ge=0, le=5_000)


class PlayNoteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note_text: str = Field(max_length=4_000)
    card_name: str | None = Field(default=None, max_length=200)
    action_hint: str | None = Field(default=None, max_length=64)
    deck_id: str | None = Field(default=None, max_length=200)
    revision_id: str | None = Field(default=None, max_length=200)


class BatchSimulationBody(BaseModel):
    # Unknown fields are refused: ``seed_step`` is gone (B2, #1658), consecutive seeds only,
    # because the engine starts at seat ``seed % players`` and a step can pin the start seat.
    model_config = ConfigDict(extra="forbid")

    revision_id: str = Field(min_length=1, max_length=200)
    pod: str = Field(default="precon", max_length=50)
    opponent_ids: list[str] | None = None
    table_size: int | None = Field(default=None, ge=launch.MIN_SEATS, le=launch.MAX_SEATS)
    games_count: int = Field(default=10, ge=1, le=100)
    base_seed: int = Field(default=1000, ge=0, le=2_000_000_000)
    style: float | None = Field(default=None, ge=0.0, le=1.0)
    workers: int | None = Field(default=None, ge=MIN_WORKERS, le=MAX_WORKERS)
    games_per_jvm: int | None = Field(default=None, ge=MIN_GAMES_PER_JVM, le=MAX_GAMES_PER_JVM)
    record_pilot_audit: bool = False


class PairedSeriesBody(BaseModel):
    run_mode: run_modes.RunMode | None = None
    base_revision_id: str = Field(min_length=1, max_length=200)
    variant_revision_id: str = Field(min_length=1, max_length=200)
    pod: str = Field(default="precon", max_length=50)
    opponent_ids: list[str] | None = None
    #: Seats at the table (2 to 8 for SIMULATE; the seat lock still decides what starts, #1702).
    table_size: int | None = Field(default=None, ge=launch.MIN_SEATS, le=launch.MAX_SEATS)
    budget_pairs: int = Field(
        default=20,
        ge=paired_comparison.MIN_BUDGET_PAIRS,
        le=paired_comparison.MAX_BUDGET_PAIRS,
    )
    look_every_pairs: int = Field(default=4, ge=1, le=paired_comparison.MAX_BUDGET_PAIRS)
    base_seed: int = Field(default=1000, ge=0, le=2_000_000_000)
    rotate_seats: bool = True
    threshold_pp: float = Field(default=paired_comparison.DEFAULT_THRESHOLD_PP, ge=-50.0, le=50.0)
    significance_level: float = Field(
        default=paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL, gt=0.0, lt=0.5
    )
    workers: int | None = Field(default=None, ge=MIN_WORKERS, le=MAX_WORKERS)
    games_per_jvm: int | None = Field(default=None, ge=MIN_GAMES_PER_JVM, le=MAX_GAMES_PER_JVM)
    record_pilot_audit: bool = False
    reuse_baseline: bool = False


#: What the card evaluation says when games without a pilot fingerprint name two pilot versions
#: at one deck state (#1658); a change of the fingerprint gives separate strata since #1687.
MIXED_PILOT_TEXT = (
    "Partien ohne Pilot-Fingerabdruck (aus der Zeit vor dem Fingerabdruck) nennen an einem "
    "Deck-Stand verschiedene Pilot-Versionen. Ohne Fingerabdruck lassen sie sich nicht in "
    "Schichten je Pilot trennen, und Partien verschiedener Piloten werden nie zusammengezählt. "
    "Deshalb zeigt die Auswertung für dieses Deck gar keine Zahlen, auch nicht für die Schichten "
    "mit Fingerabdruck (unbekannt, nicht 0). Ausweg: die älteren Protokolle ohne Fingerabdruck "
    "aus dem Spiele-Ordner verschieben oder mit dem aktuellen Piloten neu spielen; danach zeigt "
    "die Auswertung jeden Fingerabdruck als eigene Schicht."
)


class ExperimentBody(BaseModel):
    """The plan file's content as ``plan``; execution settings never enter the plan SHA."""

    model_config = ConfigDict(extra="forbid")

    plan: experiments.ExperimentPlan
    #: Values registered earlier (``experiments.registered_fingerprints``): the start gate
    #: compares them with the ones recomputed now (#1926).
    expected: dict[str, str | None] | None = None
    #: Explicit confirmation to start despite a fingerprint deviation or an unknown value.
    confirm_fingerprint_deviation: bool = False
    workers: int | None = Field(default=None, ge=MIN_WORKERS, le=MAX_WORKERS)
    games_per_jvm: int | None = Field(default=None, ge=MIN_GAMES_PER_JVM, le=MAX_GAMES_PER_JVM)


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["adopted", "rejected"]
    note: str = Field(default="", max_length=1000)


class WithdrawBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(default="", max_length=1000)


class CampaignStartMainBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_bridge_change: bool = False


class ReadinessAuditBody(BaseModel):
    # a stored revision, or a checked-in list (``repo:<stem>``)
    revision_id: str = Field(min_length=1, max_length=200)


class NamesBody(BaseModel):
    names: list[str] = Field(max_length=2000)


def _cards(entries: list[CardEntry]) -> list[RevisionCard]:
    return [RevisionCard(entry.card_id, entry.quantity, entry.zone) for entry in entries]


_warmed = threading.Event()


def _warm_up_once() -> None:
    """Start the one-time card-data load in the background, once per process."""
    if _warmed.is_set():
        return
    _warmed.set()
    threading.Thread(target=deck_book.warm_up, name="studio-warm-up", daemon=True).start()


# The table on its own (``serve --play-only``), for a deck builder that lives elsewhere.
_PLAY_ONLY_PAGES = frozenset({"/freunde.html", "/partie.html", "/spieldeck.html"})
_PLAY_ONLY_ROUTES = re.compile(
    r"/api/(?:friends|play|play-decks|games|public-cards|status)(?:/|$)|/img(?:-name|/by-name)?(?:/|$)"
)
_PLAY_ONLY_FILES = re.compile(r"/[A-Za-z0-9_.-]+\.(?:js|css|woff2|ico)")


def _play_only_answer(method: str, path: str, query: str) -> Response | None:
    """What the table on its own does with a request; None: the usual route answers."""
    missing = JSONResponse({"detail": "not part of the table"}, status_code=404)
    # games start in the lobby; this route also starts games without people (simulations)
    if ".." in path or (method == "POST" and path.rstrip("/") == "/api/games"):
        return missing
    if path in {"/", "/index.html", "/tisch.html", "/spielen.html"}:
        return RedirectResponse("/freunde.html" + (f"?{query}" if query else ""), status_code=302)
    if path in _PLAY_ONLY_PAGES:
        text = (STATIC / path[1:]).read_text(encoding="utf-8")
        return HTMLResponse(text.replace("<html ", '<html data-play-only="1" ', 1))
    if _PLAY_ONLY_ROUTES.match(path) or _PLAY_ONLY_FILES.fullmatch(path):
        return None
    return missing


def _accepts_gzip(header: str) -> bool:
    """Return True when Accept-Encoding permits gzip with a positive quality value."""
    wildcard: float | None = None
    for item in header.split(","):
        parts = [part.strip() for part in item.split(";")]
        coding = parts[0].lower()
        if not coding:
            continue
        quality = 1.0
        for param in parts[1:]:
            if "=" not in param:
                continue
            key, value = param.split("=", 1)
            if key.strip().lower() == "q":
                try:
                    quality = float(value.strip())
                except ValueError:
                    quality = 0.0
                break
        if coding in {"gzip", "x-gzip"}:
            return quality > 0.0
        if coding == "*":
            wildcard = quality
    return wildcard is not None and wildcard > 0.0


class _NegotiatedGZipMiddleware(GZipMiddleware):
    """Honor Accept-Encoding quality values (e.g. gzip;q=0) before delegating to GZipMiddleware."""

    async def __call__(self, scope: object, receive: object, send: object) -> None:
        if isinstance(scope, dict) and scope.get("type") == "http":
            raw_headers = scope.get("headers") or ()
            accept = next(
                (v.decode("latin-1") for k, v in raw_headers if k.lower() == b"accept-encoding"),
                "",
            )
            if not _accepts_gzip(accept):
                await self.app(scope, receive, send)  # type: ignore[arg-type]
                return
        await super().__call__(scope, receive, send)  # type: ignore[arg-type]


def create_app(data_folder: str | Path | None = None, *, play_only: bool = False) -> FastAPI:
    """The Studio application. ``data_folder`` is the Studio data folder (default: from the
    environment). ``play_only``: only the table with its decks, without collection, deck
    builder and simulations."""
    play_manager = play.InteractivePlayManager()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        from .simulations import simulation_manager

        yield
        guest_server.stop()
        play_manager.shutdown_all()
        simulation_manager.shutdown_all()

    app = FastAPI(
        title="Commander Studio",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.play_manager = play_manager
    _warm_up_once()

    def open_store() -> StudioStore:
        return StudioStore.open(data_folder)

    # A table with friends: the guest server listens in the home network only while it is open.
    friends_table = friends.FriendsHost(
        play_manager,
        lambda: games_home(),
        friends_web.deck_loader(open_store, lambda: games_home()),
    )
    guest_server = friends_web.GuestServer(
        lambda: friends_web.guest_app(
            friends_table, play_manager, open_store, lambda: Path(games_home()), _CSP
        )
    )
    app.state.friends_table = friends_table
    app.state.guest_server = guest_server

    @app.exception_handler(friends.FriendsError)
    async def friends_refused(_request: Request, error: Exception) -> Response:
        return friends_web.refuse(cast(friends.FriendsError, error))

    app.include_router(friends_web.host_router(friends_table, guest_server))

    app.add_middleware(_NegotiatedGZipMiddleware, minimum_size=1024, compresslevel=6)

    @app.middleware("http")
    async def local_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        host = request.headers.get("host", "").rsplit(":", 1)[0]
        if host not in _LOCAL_HOSTS:
            return JSONResponse({"detail": "local use only"}, status_code=403)
        if request.method not in {"GET", "HEAD"} and request.headers.get("x-studio") != "1":
            return JSONResponse({"detail": "missing request marker"}, status_code=403)
        alone = (
            _play_only_answer(request.method, request.url.path, request.url.query)
            if play_only
            else None
        )
        response = alone if alone is not None else await call_next(request)
        response.headers["Content-Security-Policy"] = _CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/api/status")
    def status() -> dict[str, object]:
        from commander_lab.bridge_qualification import bridge_qualification

        store = open_store()
        try:
            return {
                "bridge_qualification": bridge_qualification(),
                "public_cards": store.count("scryfall_card"),
                "decks": store.count("deck"),
                "simulation_runs": store.count("simulation_run"),
                "image_cache": image_cache_status(store),
            }
        finally:
            store.close()

    @app.get("/api/commanders")
    def commanders(collection: bool = False) -> list[dict[str, object]]:
        store = open_store()
        try:
            return deck_book.list_commanders(store, include_collection=collection)
        finally:
            store.close()

    @app.get("/api/simulations")
    def simulations(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> list[dict[str, object]]:
        store = open_store()
        try:
            return deck_book.list_simulations(store, commander)
        finally:
            store.close()

    @app.post("/api/simulations/batch")
    def run_simulation_batch(body: BatchSimulationBody) -> dict[str, object]:
        store = open_store()
        try:
            from .simulations import simulation_manager

            batch = simulation_manager.start_batch(
                store,
                games_home(),
                revision_id=body.revision_id,
                pod=body.pod,
                opponent_ids=body.opponent_ids,
                table_size=body.table_size,
                games_count=body.games_count,
                base_seed=body.base_seed,
                style=body.style,
                workers=body.workers,
                games_per_jvm=body.games_per_jvm,
                record_pilot_audit=body.record_pilot_audit,
            )
            return {
                "batch_id": batch.batch_id,
                "status": batch.status,
                "table_size": batch._resolved_table_size(),
                "execution": batch.execution(),
            }
        except KeyError as error:
            raise HTTPException(404, "unknown deck revision") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.get("/api/simulations/batch/{batch_id}")
    def get_simulation_batch(batch_id: str) -> dict[str, object]:
        from .games import games_folder
        from .simulations import is_safe_batch_id, simulation_manager

        batch = simulation_manager.get_batch(batch_id)
        if batch is not None:
            return batch.to_dict()
        if not is_safe_batch_id(batch_id):
            raise HTTPException(404, "unknown batch")
        series_file = games_folder(games_home()) / f"{batch_id}.series.json"
        if not series_file.is_symlink() and series_file.is_file():
            try:
                payload = json.loads(series_file.read_text(encoding="utf-8"))
            except ValueError:
                raise HTTPException(422, "corrupt series record") from None
            if isinstance(payload, dict):
                from .simulations import (
                    build_validity_block,
                    compute_seat_curve,
                    normalize_disk_batch,
                )

                result_payload = normalize_disk_batch(
                    cast(dict[str, object], payload), written_epoch=series_file.stat().st_mtime
                )
                raw_summary = result_payload.get("summary")
                summary_dict = raw_summary if isinstance(raw_summary, dict) else None
                raw_vb = (
                    summary_dict.get("validity_block")
                    if summary_dict is not None
                    and isinstance(summary_dict.get("validity_block"), dict)
                    else result_payload.get("validity_block")
                )
                if isinstance(raw_vb, dict):
                    vb: dict[str, object] = dict(raw_vb)
                else:
                    raw_opp_ids = result_payload.get("opponent_ids")
                    table_size = (
                        1 + len(raw_opp_ids)
                        if isinstance(raw_opp_ids, list) and raw_opp_ids
                        else None
                    )
                    raw_games = result_payload.get("games")
                    finished_games = (
                        [
                            g
                            for g in raw_games
                            if isinstance(g, dict)
                            and g.get("status") == "finished"
                            and g.get("winner_seats")
                        ]
                        if isinstance(raw_games, list)
                        else []
                    )
                    raw_fp = result_payload.get("pilot_fingerprint")
                    fp = raw_fp if isinstance(raw_fp, str) and raw_fp.strip() else None
                    raw_pod = result_payload.get("pod")
                    pod = raw_pod if isinstance(raw_pod, str) and raw_pod.strip() else None
                    vb = build_validity_block(
                        seat_curve=compute_seat_curve(finished_games, table_size=table_size),
                        pilot_fingerprint=fp,
                        pods=pod,
                        engine_version=None,
                        pilot_omissions=None,
                    )
                result_payload["validity_block"] = vb
                if summary_dict is not None and not isinstance(
                    summary_dict.get("validity_block"), dict
                ):
                    result_payload["summary"] = {**summary_dict, "validity_block": vb}
                return result_payload
        raise HTTPException(404, "unknown batch")

    @app.post("/api/simulations/batch/{batch_id}/resume")
    def resume_simulation_batch(batch_id: str) -> dict[str, object]:
        store = open_store()
        try:
            from .simulations import simulation_manager

            batch = simulation_manager.resume_batch(
                store,
                games_home(),
                batch_id=batch_id,
            )
            return {
                "batch_id": batch.batch_id,
                "status": batch.status,
                "execution": batch.execution(),
            }
        except KeyError as error:
            raise HTTPException(404, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/simulations/batch/{batch_id}/cancel")
    def cancel_simulation_batch(batch_id: str) -> dict[str, object]:
        from .simulations import simulation_manager

        cancelled = simulation_manager.cancel_batch(batch_id)
        if not cancelled:
            raise HTTPException(404, "unknown batch")
        batch = simulation_manager.get_batch(batch_id)
        return batch.to_dict() if batch else {"cancelled": True}

    @app.get("/api/simulations/batches")
    def list_simulation_batches() -> list[dict[str, object]]:
        from .simulations import simulation_manager

        return simulation_manager.list_batches(games_home())

    @app.post("/api/simulations/paired")
    def start_paired_series(body: PairedSeriesBody) -> dict[str, object]:
        """Start a paired overnight A-vs-B comparison series (same seeds, seats, pod)."""
        store = open_store()
        try:
            job = paired_series.paired_series_manager.start_series(
                store,
                games_home(),
                base_revision_id=body.base_revision_id,
                variant_revision_id=body.variant_revision_id,
                pod=body.pod,
                opponent_ids=body.opponent_ids,
                table_size=body.table_size,
                budget_pairs=body.budget_pairs,
                look_every_pairs=body.look_every_pairs,
                run_mode=body.run_mode,
                base_seed=body.base_seed,
                rotate_seats=body.rotate_seats,
                threshold_pp=body.threshold_pp,
                significance_level=body.significance_level,
                workers=body.workers,
                games_per_jvm=body.games_per_jvm,
                record_pilot_audit=body.record_pilot_audit,
                reuse_baseline=body.reuse_baseline,
            )
            return job.to_dict()
        except KeyError as error:
            raise HTTPException(404, f"unknown deck revision: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/experiments")
    def start_experiment(body: ExperimentBody) -> dict[str, object]:
        """Write the plan file, index it and start its paired series (B2, #1658)."""
        store = open_store()
        try:
            home = games_home()

            def start(settings: dict[str, object]) -> paired_series.PairedSeriesJob:
                return paired_series.paired_series_manager.start_series(
                    store,
                    home,
                    **settings,  # type: ignore[arg-type]
                    workers=body.workers,
                    games_per_jvm=body.games_per_jvm,
                )

            with cache.write(store, _EXPERIMENTS):
                return experiments.start_experiment(
                    store,
                    home,
                    body.plan,
                    start_series=start,
                    expected=body.expected,
                    confirm_fingerprint_deviation=body.confirm_fingerprint_deviation,
                )
        except KeyError as error:
            raise HTTPException(404, f"unknown deck revision: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/experiments/fingerprints")
    def experiment_fingerprints(plan: experiments.ExperimentPlan) -> dict[str, object]:
        """Read-only preview (#1926): the pilot fingerprint, bridge JAR SHA-256 and deck
        hashes a registration of this plan records now. Pin them in the plan file as
        ``expected_fingerprints`` and the start gate holds the start to them. No write."""
        store = open_store()
        try:
            return {
                "schema": "studio-experiment-fingerprints-1",
                "fingerprints": experiments.registered_fingerprints(store, games_home(), plan),
            }
        except KeyError as error:
            raise HTTPException(404, f"unknown deck revision: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/experiments/rebuild-index")
    def rebuild_experiment_index() -> dict[str, object]:
        """Rebuild the experiment index from plan, run, decision and old series files."""
        store = open_store()
        try:
            with cache.write(store, _EXPERIMENTS):
                return dict(experiments.rebuild_index(store, games_home()))
        except experiments.RebuildRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/experiments/{experiment_id}/decision")
    def decide_experiment(experiment_id: str, body: DecisionBody) -> dict[str, object]:
        """Adopt (``main`` becomes the variant) or reject; the decision is kept in the index
        and in ``decision.json``. Adopting counts as the Owner's decision (E15 Q2)."""
        store = open_store()
        try:
            with cache.write(store, _EXPERIMENT_DECISION):
                return experiments.decide(
                    store, games_home(), experiment_id, body.decision, body.note
                )
        except KeyError as error:
            raise HTTPException(404, "unknown experiment") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except experiments.DecisionRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/experiments/{experiment_id}/undo")
    def undo_experiment_decision(experiment_id: str) -> dict[str, object]:
        """Take a decision back; after an adoption ``main`` returns to the stored previous
        state, only while ``main`` still is the adopted variant."""
        store = open_store()
        try:
            with cache.write(store, _EXPERIMENT_DECISION):
                return experiments.undo_decision(store, games_home(), experiment_id)
        except KeyError as error:
            raise HTTPException(404, "unknown experiment") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except experiments.DecisionRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/experiments/{experiment_id}/withdraw")
    def withdraw_experiment(
        experiment_id: str, body: WithdrawBody | None = None
    ) -> dict[str, object]:
        """Withdraw an unplayed experiment plan (Owner 5a, #1658): releases seeds and
        excludes it from Holm families while keeping the plan visible in the history."""
        store = open_store()
        try:
            note = "" if body is None else body.note
            with cache.write(store, _EXPERIMENTS):
                return experiments.withdraw_experiment(store, games_home(), experiment_id, note)
        except KeyError as error:
            raise HTTPException(404, "unknown experiment") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except experiments.WithdrawRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/campaigns")
    def create_campaign_route(body: dict[str, object]) -> dict[str, object]:
        """Register a control-arm campaign and its PASS/FAIL_CLOSED gate (#1927)."""
        from pydantic import ValidationError

        from . import control_campaign

        store = open_store()
        try:
            plan = control_campaign.CampaignPlan.model_validate(body)
            with cache.write(store, _EXPERIMENTS):
                return control_campaign.register_campaign(store, games_home(), plan)
        except ValidationError as error:
            raise HTTPException(422, str(error)) from error
        except (ValueError, experiments.SeedOverlap) as error:
            raise HTTPException(422, str(error)) from error
        except control_campaign.CampaignRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.get("/api/campaigns/{campaign_id}")
    def get_campaign_route(campaign_id: str) -> dict[str, object]:
        """Return campaign gate view, registered blocks, detection limits, and audit trail (#1927)."""
        from . import control_campaign

        store = open_store()
        try:
            return control_campaign.campaign_status(store, games_home(), campaign_id)
        except (KeyError, ValueError, control_campaign.CampaignRefused) as error:
            raise HTTPException(404, "unknown campaign") from error
        finally:
            store.close()

    @app.post("/api/campaigns/{campaign_id}/start-control")
    def start_campaign_control_route(campaign_id: str) -> dict[str, object]:
        """Start the next pending engine control block in a campaign (#1927)."""
        from . import control_campaign

        store = open_store()
        try:
            with cache.write(store, _EXPERIMENTS):
                block_id = control_campaign.start_next_control(store, games_home(), campaign_id)
            return {"campaign_id": campaign_id, "started_block_id": block_id}
        except KeyError as error:
            raise HTTPException(404, "unknown campaign") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except (control_campaign.CampaignRefused, control_campaign.GateRefused) as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/campaigns/{campaign_id}/start-main")
    def start_campaign_main_route(
        campaign_id: str, body: CampaignStartMainBody | None = None
    ) -> dict[str, object]:
        """Release and start main arms once all campaign controls PASS (#1927)."""
        from . import control_campaign

        store = open_store()
        try:
            confirm = False if body is None else body.confirm_bridge_change
            with cache.write(store, _EXPERIMENTS):
                started = control_campaign.start_main(
                    store, games_home(), campaign_id, confirm_jar_deviation=confirm
                )
            return {"campaign_id": campaign_id, "started_main": started}
        except KeyError as error:
            raise HTTPException(404, "unknown campaign") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except (control_campaign.CampaignRefused, control_campaign.GateRefused) as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.get("/api/simulations/paired-plan")
    def paired_series_plan(
        budget_pairs: int = Query(
            ge=paired_comparison.MIN_BUDGET_PAIRS, le=paired_comparison.MAX_BUDGET_PAIRS
        ),
        seats_per_seed: int = Query(default=4, ge=1, le=launch.MAX_SEATS),
        table_size: int | None = Query(default=None, ge=launch.MIN_SEATS, le=launch.MAX_SEATS),
        rotate_seats: bool = True,
        pod: str | None = None,
        target_pp: float = Query(
            default=paired_series.PLANNING_REFERENCE_EFFECT_PP, ge=1.0, le=100.0
        ),
    ) -> dict[str, object]:
        """Pre-run plan of a paired series: detectable difference and its assumptions.

        With ``table_size`` the plan is the one of that table (rotation, effort, whether the
        seat lock lets it start), also for the locked sizes (#1702); it starts nothing.
        With ``pod`` it also names the opponents of that table (``table.opponent_ids``); a pod
        with too few decks for the table is a 422 with the reason, nothing is filled up."""
        if pod is not None and table_size is None:
            raise HTTPException(422, "pod gehört zu einer Tischgröße: table_size fehlt")
        if table_size is not None:
            try:
                local_folder: Path | None = games_home()
            except RuntimeError:
                local_folder = None
            plan = paired_series.table_plan(
                table_size,
                budget_pairs,
                rotate_seats=rotate_seats,
                target_pp=target_pp,
                data_folder=local_folder,
            )
            if pod is not None:
                try:
                    opponents = launch.pod_opponent_ids(pod, table_size - 1)
                except ValueError as error:
                    raise HTTPException(422, str(error)) from error
                cast(dict[str, object], plan["table"])["opponent_ids"] = list(opponents)
            return plan
        return paired_series.planned_detectable_difference_pp(budget_pairs, seats_per_seed)

    @app.get("/api/simulations/paired")
    def list_paired_series() -> list[dict[str, object]]:
        """List recent paired A-vs-B comparison series."""
        return paired_series.paired_series_manager.list_series(games_home())

    @app.get("/api/simulations/paired/{series_id}")
    def get_paired_series(series_id: str) -> dict[str, object]:
        """Status and sequential statistics of one paired comparison series."""
        try:
            found = paired_series.paired_series_manager.get_series(games_home(), series_id)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if found is None:
            raise HTTPException(404, "unknown paired series")
        return found

    @app.post("/api/simulations/paired/{series_id}/cancel")
    def cancel_paired_series(series_id: str) -> dict[str, object]:
        """Request cancellation of a running paired comparison series."""
        try:
            cancelled = paired_series.paired_series_manager.cancel_series(series_id)
            if not cancelled:
                raise HTTPException(404, "unknown paired series")
            found = paired_series.paired_series_manager.get_series(games_home(), series_id)
            return found if found is not None else {"cancelled": True}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/api/simulations/paired/{series_id}/resume")
    def resume_paired_series(series_id: str) -> dict[str, object]:
        """Resume an interrupted, cancelled, or failed paired comparison series."""
        try:
            job = paired_series.paired_series_manager.resume_series(games_home(), series_id)
            return job.to_dict()
        except FileNotFoundError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/simulations/readiness-audit")
    def readiness_audit_route(body: ReadinessAuditBody) -> dict[str, object]:
        """C-3 audit: check XMage card facts and pilot knowledge of a deck."""
        store = open_store()
        try:
            return paired_series.simulator_readiness_audit(store, body.revision_id)
        except KeyError as error:
            raise HTTPException(404, f"unknown deck revision: {error}") from error
        finally:
            store.close()

    @app.get("/api/diff-baselines")
    def diff_baselines(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> dict[str, object]:
        """Read-only repo baseline decks available as comparison targets (#1404 / B-4)."""
        return {"baselines": baseline_decks_for_commander(commander)}

    def own_decks(store: StudioStore) -> list[dict[str, object]]:
        """The stored decks, first taking over what the deck builder saved since."""
        try:
            with cache.write(store, _DECKS_AND_CATALOG):
                deck_entry.sync_play_decks(store, games_home())
        except (StaleParent, sqlite3.OperationalError) as error:
            # Another process writes: the decks stored so far are still true, the rest follows.
            if isinstance(error, sqlite3.OperationalError) and not _store_busy(error):
                raise
        return [
            deck
            for deck in deck_book.list_decks(store)
            if not deck_entry.deleted_play_deck(games_home(), str(deck["deck_id"]))
        ]

    @app.get("/api/decks")
    def decks() -> list[dict[str, object]]:
        store = open_store()
        try:
            return own_decks(store)
        finally:
            store.close()

    @app.post("/api/decks/from-list")
    def deck_from_list(body: TextDeckBody) -> dict[str, object]:
        """Store an exported text list as a deck, or as the next revision of ``deck_id``."""
        store = open_store()
        try:
            with cache.write(store, _DECKS_AND_CATALOG):
                return deck_entry.store_text_deck(
                    store, body.text, name=body.name, deck_id=body.deck_id, note=body.note
                )
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except deck_entry.ListRefused as error:
            raise HTTPException(
                422, {"message": str(error), "problems": error.check["problems"]}
            ) from error
        except play_decks.PlayDeckError as error:
            raise HTTPException(
                422, {"message": error.message, "message_en": error.message_en}
            ) from error
        except StaleParent as error:
            raise HTTPException(409, str(error)) from error
        except sqlite3.OperationalError as error:
            if _store_busy(error):
                raise HTTPException(503, STORE_BUSY_MESSAGE) from error
            raise
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/series")
    def deck_paired_series(deck_id: str) -> dict[str, object]:
        """Stored paired series in which a revision of this deck was base (A) or variant (B).
        Read-only; counts and the stored intervals, and under ``reifegrad`` the maturity R0-R3
        with the four-step verdict per series (#1666); never part of the tier list."""
        store = open_store()
        try:
            revision_ids = deck_series.deck_revision_ids(store, deck_id)
            if revision_ids is None:
                raise HTTPException(404, "unknown deck")
            result, hashes = _series_with_maturity(store, deck_id, revision_ids)
        finally:
            store.close()
        result["zahlen"] = number_contract.series_zahlen(result, hashes)
        return result

    def _series_with_maturity(
        store: StudioStore, deck_id: str, revision_ids: list[str]
    ) -> tuple[dict[str, object], dict[str, str]]:
        result = deck_series.deck_series(games_home(), revision_ids, store=store, deck_id=deck_id)
        refs = {
            str(item[key])
            for item in cast(list[dict[str, object]], result["series"])
            for key in ("base_ref", "variant_ref")
        }
        hashes = deck_series.revision_hashes(store, sorted({*revision_ids, *refs}))
        # Q1-c (#1666): maturity R0-R3 and the four-step verdict per series; reads only
        # (no store write, so no cache group), never part of the tier list.
        result["reifegrad"] = maturity.deck_maturity(
            store,
            games_home(),
            deck_id,
            result,
            hashes,
            bridge_jar_sha256=launch.bridge_jar_sha256(games_home()),
        )
        return result, hashes

    @app.get("/api/experiments/{experiment_id}")
    def experiment_detail(
        experiment_id: str = PathParam(min_length=1, max_length=120),
    ) -> dict[str, object]:
        """One experiment (or legacy series) of the index: plan, arms, seeds, purpose,
        provenance, decision, its result with n/N and its maturity (B2b, #1658). Read-only:
        no store write, no file write, so no cache group. The result entry and the maturity
        are taken from the same computation as ``/api/decks/{id}/series``, never recomputed
        on their own; ``SIMULATED_RESULT``, never part of the tier list."""
        if not deck_series.valid_index_id(experiment_id):
            raise HTTPException(422, "ungültige Experiment-ID")
        store = open_store()
        try:
            detail = deck_series.experiment_detail(store, games_home(), experiment_id)
            if detail is None:
                raise HTTPException(404, "unknown experiment")
            deck_id = detail["deck_id"]
            revision_ids = (
                deck_series.deck_revision_ids(store, deck_id) if isinstance(deck_id, str) else None
            )
            series_id = str(cast(dict[str, object], detail["result"])["series_id"])
            record = (
                deck_series.plan_record(games_home(), str(detail["experiment_id"]))
                if not detail["legacy"] and detail["plan_state"] == "intact"
                else None
            )
            detail["start_gate"] = (
                experiments.start_gate_view(store, games_home(), record)
                if record is not None
                else None
            )
            detail["reifegrad"] = None
            detail["reifegrad_hinweis"] = "Deck unbekannt: kein Reifegrad (unbekannt)"
            if revision_ids is not None:
                payload, _hashes = _series_with_maturity(store, str(deck_id), revision_ids)
                own = None if detail["legacy"] else detail["experiment_id"]
                same = [
                    item
                    for item in cast(list[dict[str, object]], payload["series"])
                    if item["series_id"] == series_id
                ]
                # only this row's own entry (a legacy series has no experiment); a series that
                # two rows name is never credited to either of them
                mine = [
                    item
                    for item in same
                    if (cast(dict[str, object], item["experiment"]) or {}).get("experiment_id")
                    == own
                ]
                if len(mine) == 1:
                    detail["result"] = mine[0]
                findings = cast(dict[str, object], payload["reifegrad"]).get("befunde")
                found = (
                    findings.get(series_id)
                    if isinstance(findings, dict) and len(same) == 1 and len(mine) == 1
                    else None
                )
                detail["reifegrad"] = found
                if len(same) > 1:
                    detail["reifegrad_hinweis"] = (
                        f"Serie {series_id} ist im Deck-Verlauf mehrfach verknüpft: "
                        "kein Reifegrad (unbekannt)"
                    )
                else:
                    detail["reifegrad_hinweis"] = (
                        None if found is not None else "kein Befund im Deck-Verlauf (unbekannt)"
                    )
        finally:
            store.close()
        return detail

    @app.get("/api/experiments/{experiment_id}/export")
    def export_experiment_report(
        experiment_id: str = PathParam(min_length=1, max_length=120),
        format: str = "html",
    ) -> Response:
        """One-click result report of a stored SIMULATE run (#1929): a single
        self-contained HTML file, or the JSON with the same numbers, rendered
        from the stored run only (plan record, series file, series manifest).
        A local download — no hosting, no upload; ``SIMULATED_RESULT``
        throughout, and what the run does not store is shown as missing.
        Read-only: no store write, no file write."""
        if format not in {"html", "json"}:
            raise HTTPException(422, "unknown export format")
        if not deck_series.valid_index_id(experiment_id):
            raise HTTPException(422, "ungültige Experiment-ID")
        store = open_store()
        try:
            report = simulate_export.build_run_report(store, games_home(), experiment_id)
        except KeyError as error:
            raise HTTPException(404, "unknown experiment") from error
        finally:
            store.close()
        if format == "json":
            return PlainTextResponse(
                simulate_export.render_report_json(report),
                media_type="application/json;charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{experiment_id}.report.json"'
                },
            )
        return PlainTextResponse(
            simulate_export.render_report_html(report),
            media_type="text/html;charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.report.html"'},
        )

    @app.get("/api/decks/{deck_id}/history")
    def deck_history(deck_id: str) -> list[dict[str, object]]:
        store = open_store()
        try:
            return deck_book.history(store, deck_id)
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/play-notes")
    def deck_play_notes(
        deck_id: str,
        revision_id: str | None = Query(default=None, min_length=1, max_length=200),
    ) -> dict[str, object]:
        store = open_store()
        try:
            notes = postgame.list_play_notes(store, deck_id=deck_id, revision_id=revision_id)
            return {"deck_id": deck_id, "revision_id": revision_id, "notes": notes}
        finally:
            store.close()

    @app.get("/api/revisions/{revision_id}/export")
    def export(revision_id: str, format: str = "txt") -> Response:
        if format not in {"txt", "json", *EXPORT_TEXT_FORMATS}:
            raise HTTPException(422, "unknown export format")
        store = open_store()
        try:
            if format == "json":
                return JSONResponse(lab_snapshot(store, revision_id))
            rows = revision_rows(store, revision_id)
            if format in EXPORT_TEXT_FORMATS:
                return PlainTextResponse(export_text(rows, format))
            lines = [f"{row['quantity']} {row['engine_name']}" for row in rows]
            return PlainTextResponse("\n".join(lines) + "\n")
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.post("/api/engine-check")
    def engine_check_route(body: ListBody) -> dict[str, object]:
        """The runner's deck validation and the engine's card list for a list, no game."""
        store = open_store()
        try:
            rows = list_rows(store, _cards(body.cards))
            return engine_check.check_rows(rows, games_home())
        finally:
            store.close()

    @app.get("/img/by-name")
    @app.get("/img-name")
    def image_by_name(
        name: str = Query(min_length=1, max_length=200), optional: bool = False, art: bool = False
    ) -> Response:
        """``optional``: decoration such as the commander portrait; no picture is no error."""
        store = open_store()
        try:
            url = web_image_url_by_name(store, name, art=art)
        finally:
            store.close()
        if url is None and optional:
            return Response(status_code=204)
        if url is None:
            raise HTTPException(404, "no image")
        return RedirectResponse(
            url=url,
            status_code=302,
            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "max-age=604800"},
        )

    @app.get("/img/{card_id}")
    def image(card_id: str, face: str = "front") -> Response:
        if face not in {"front", "back"}:
            raise HTTPException(422, "face is front or back")
        store = open_store()
        try:
            url = web_image_url(store, card_id, face)
        finally:
            store.close()
        if url is None:
            raise HTTPException(404, "no image")
        return RedirectResponse(
            url=url,
            status_code=302,
            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "max-age=604800"},
        )

    def games_home() -> Path:
        return Path(data_folder).resolve() if data_folder is not None else studio_data_dir()

    @app.get("/api/games")
    def game_list() -> list[dict[str, object]]:
        return games.list_games(games_home(), live_game_ids=play_manager.live_ids())

    @app.get("/api/outcomes")
    def outcomes(
        deck_id: str = Query(min_length=1, max_length=200),
        min_exposed: int = Query(default=card_outcomes.DEFAULT_MIN_EXPOSED, ge=1, le=100_000),
    ) -> dict[str, object]:
        """Per-card win rate with the card in the first dealt hand versus not (simulated)."""
        try:
            table = card_outcomes.outcomes_for_folder(
                games.games_folder(games_home()), deck_id=deck_id, min_exposed=min_exposed
            )
        except card_outcomes.MixedPilotError as error:
            raise HTTPException(409, MIXED_PILOT_TEXT) from error
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        result: dict[str, object] = dict(table)
        result["zahlen"] = number_contract.outcomes_zahlen(result)
        return result

    @app.get("/api/outcomes/decks")
    def outcome_decks() -> dict[str, object]:
        """Every deck that sits in the game logs, at any seat, with its game counts.

        The outcomes of a game are data for every deck at the table, not only the
        Owner's: this lists each deck id the logs name — opponents and precons
        included — so ``/api/outcomes`` can be asked for any of them (#1267).
        A deck seated twice in one game counts once for that game.

        ``games`` counts finished logs of the deck over all its deck states; it is a log
        count, not an evaluation. ``stands`` is the number of known deck states and
        ``games_unknown_stand`` the logs without one (#1657), which ``/api/outcomes`` shows
        apart and never adds to a known state. ``played_games`` counts the games (by game id, any
        status; ``played_games_finished`` the ended ones) with a human seat
        (``PLAYED_GAME``) and ``games_cohort_unknown`` those of unreadable cohort (#1662): their
        own numbers, never part of ``games`` or ``games_skipped``.
        """
        report = card_outcomes.load_exposures(games.games_folder(games_home()))
        finished: dict[str, int] = {}
        unknown: dict[str, int] = {}
        stands: dict[str, set[str]] = {}
        for game in report["exposures"]:
            for deck_id in {seat["deck_id"] for seat in game["seats"]}:
                finished[deck_id] = finished.get(deck_id, 0) + 1
                own = card_outcomes.own_seat(game, deck_id)
                stand = card_outcomes.stand_of(own) if own is not None else None
                if stand is None:
                    unknown[deck_id] = unknown.get(deck_id, 0) + 1
                else:
                    stands.setdefault(deck_id, set()).add(stand)
        return {
            "decks": [
                {
                    "deck_id": deck_id,
                    "games": finished.get(deck_id, 0),
                    "games_skipped": report["skipped_with_deck"].get(deck_id, 0),
                    "stands": len(stands.get(deck_id, ())),
                    "games_unknown_stand": unknown.get(deck_id, 0),
                    "played_games": report["played_with_deck"].get(deck_id, 0),
                    "played_games_finished": report["played_finished_with_deck"].get(deck_id, 0),
                    "games_cohort_unknown": report["cohort_unknown_with_deck"].get(deck_id, 0),
                }
                for deck_id in card_outcomes.deck_ids_in(report)
            ]
        }

    @app.get("/api/table")
    def table() -> dict[str, object]:
        """What a new game can be made of: the engine, the own decks, the other seats."""
        store = open_store()
        try:
            return {
                "engine": launch.engine_state(games_home()),
                "decks": own_decks(store),
                "opponents": launch.opponent_decks(),
                "pods": {
                    k: list(launch.pod_opponent_ids(k, launch.MAX_SEATS - 1))
                    for k in launch.POD_PRESETS
                },
            }
        finally:
            store.close()

    @app.get("/api/engine/missing-cards")
    def engine_missing_cards(revision_id: str | None = None) -> dict[str, object]:
        """Check for cards missing pilot knowledge or unsupported by XMage."""
        store = open_store()
        try:
            if revision_id:
                snapshot = lab_snapshot(store, revision_id)
                return {
                    "revision_id": revision_id,
                    "unknown_to_pilots": launch.cards_unknown_to_pilots(snapshot),
                    "unsupported_by_engine": launch.cards_unsupported_by_engine(snapshot),
                }
            return {
                "collection_unknown_to_pilots": launch.collection_cards_unknown_to_pilots(store),
                "collection_unsupported_by_engine": launch.collection_cards_unsupported_by_engine(
                    store
                ),
            }
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.post("/api/games")
    def new_game(body: GameBody) -> dict[str, object]:
        store = open_store()
        try:
            if body.human_seats:
                total_seats = 1 + len(body.opponent_ids)
                for seat in body.human_seats:
                    if seat < 0 or seat >= total_seats:
                        raise ValueError(f"human seat {seat} out of range 0..{total_seats - 1}")
                game_id, deck_paths = launch.prepare_table_deck_paths(
                    store,
                    games_home(),
                    revision_id=body.revision_id,
                    opponent_ids=body.opponent_ids,
                    seed=body.seed,
                    play=True,  # a human seat: the PLAY lock (an AI-only game takes the SIMULATE lock)
                )
                seat_styles_map = (
                    {idx: float(val) for idx, val in enumerate(body.seat_styles, start=1)}
                    if body.seat_styles
                    else None
                )
                return play_manager.start_game(
                    games_home(),
                    deck_paths,
                    seed=body.seed,
                    human_seats=body.human_seats,
                    decision_timeout_seconds=body.decision_timeout_seconds,
                    ai_delay_ms=body.ai_delay_ms,
                    game_id=game_id,
                    style=body.style,
                    seat_styles=seat_styles_map,
                    free_mulligans=body.free_mulligans,
                    range_of_influence=body.range_of_influence,
                )
            game_id = launch.start_game(
                store,
                games_home(),
                revision_id=body.revision_id,
                opponent_ids=body.opponent_ids,
                seed=body.seed,
                style=body.style,
                seat_styles=body.seat_styles,
                free_mulligans=body.free_mulligans,
                range_of_influence=body.range_of_influence,
            )
            return {"game_id": game_id}
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.get("/api/games/{game_id}")
    def game(
        game_id: str,
        start: int = Query(default=0, ge=0),
        count: int = Query(default=200, ge=0, le=1000),
    ) -> dict[str, object]:
        try:
            return games.read_game(
                games_home(),
                game_id,
                start=start,
                count=count,
                live_game_ids=play_manager.live_ids(),
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error

    @app.get("/api/games/{game_id}/export")
    def export_game(game_id: str) -> JSONResponse:
        try:
            safe_id = games._checked_id(game_id)
            payload = games.read_game(
                games_home(),
                safe_id,
                start=0,
                count=None,
                live_game_ids=play_manager.live_ids(),
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error
        return JSONResponse(
            content=payload,
            headers={"Content-Disposition": f'attachment; filename="{safe_id}.json"'},
        )

    @app.get("/api/games/{game_id}/postgame")
    def game_postgame(
        game_id: str,
        seat: int | None = Query(default=None, ge=0, le=7),
    ) -> dict[str, object]:
        try:
            summary = postgame.summarize_game_for_postgame(
                games_home(),
                game_id,
                seat=seat,
                live_game_ids=play_manager.live_ids(),
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error
        if seat is not None:
            raw_table = summary.get("table_seats")
            table_seat_numbers = (
                {
                    row.get("seat")
                    for row in raw_table
                    if isinstance(row, Mapping) and type(row.get("seat")) is int
                }
                if isinstance(raw_table, list)
                else set()
            )
            if table_seat_numbers and seat not in table_seat_numbers:
                raise HTTPException(404, "unknown seat")
        store = open_store()
        try:
            # Only the session's own seat may persist (#1662 AUD-P01): viewing a
            # foreign seat is read-only and must never replace the stored human
            # session with that seat's deck/outcome. The default view focuses
            # the human seat (seat 0 without one), so the legitimate save on
            # opening the postgame sheet is unchanged.
            human_seat = summary.get("human_seat")
            session_seat = human_seat if type(human_seat) is int else 0
            if summary.get("finished") and summary.get("focus_seat") == session_seat:
                postgame.record_play_session(store, summary)
            notes = postgame.list_play_notes(store, game_id=game_id)
            return {**summary, "notes": notes}
        finally:
            store.close()

    @app.post("/api/games/{game_id}/notes")
    def create_game_note(game_id: str, body: PlayNoteBody) -> dict[str, object]:
        if not body.note_text.strip():
            raise HTTPException(422, "note_text must not be empty")
        try:
            summary = postgame.summarize_game_for_postgame(
                games_home(),
                game_id,
                live_game_ids=play_manager.live_ids(),
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error
        raw_deck = summary.get("deck_id")
        raw_rev = summary.get("revision_id")
        resolved_deck_id = (
            body.deck_id.strip()
            if isinstance(body.deck_id, str) and body.deck_id.strip()
            else (raw_deck if isinstance(raw_deck, str) else None)
        )
        resolved_revision_id = (
            body.revision_id.strip()
            if isinstance(body.revision_id, str) and body.revision_id.strip()
            else (raw_rev if isinstance(raw_rev, str) else None)
        )
        store = open_store()
        try:
            return postgame.add_play_note(
                store,
                game_id=game_id,
                note_text=body.note_text,
                deck_id=resolved_deck_id,
                revision_id=resolved_revision_id,
                card_name=body.card_name,
                action_hint=body.action_hint,
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/play/{game_id}")
    def interactive_game_state(
        game_id: str,
        start: int = Query(default=0, ge=0),
        count: int = Query(default=200, ge=0, le=1000),
        since: int | None = Query(default=None, ge=0),
        wait_ms: int = Query(default=0, ge=0, le=60_000),
    ) -> dict[str, object]:
        # With ``since`` (the ``revision`` of the last state the page holds) and ``wait_ms`` the
        # request is held until the live game changed, at most MAX_LONG_POLL_SECONDS (#1593).
        try:
            return play_manager.snapshot(
                games_home(),
                game_id,
                start=start,
                count=count,
                since=since,
                wait_seconds=wait_ms / 1000.0,
            )
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error

    @app.post("/api/play/{game_id}/decision")
    def submit_interactive_decision(game_id: str, body: PlayDecisionBody) -> dict[str, object]:
        session = play_manager.get(game_id)
        if session is None:
            raise HTTPException(404, "no active interactive game")
        try:
            accepted = session.submit_decision(
                {
                    "decision_id": body.decision_id,
                    "selected_option_ids": body.selected_option_ids,
                    "ordering": body.ordering,
                    "numeric_choice": body.numeric_choice,
                    "numeric_choices": body.numeric_choices,
                }
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except TimeoutError as error:
            raise HTTPException(504, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        if body.start is None:
            return accepted
        # One request instead of two (#1578): the state the page would fetch next, from the same
        # call as ``GET /api/play`` (redacted while the game runs, never held), so nothing reaches
        # the page here that the GET would not show it.
        try:
            state = play_manager.snapshot(games_home(), game_id, start=body.start, count=1000)
        except (KeyError, ValueError):
            return accepted
        return {**accepted, "state": state}

    @app.post("/api/play/{game_id}/concede")
    def concede_interactive_game(
        game_id: str, body: PlayConcedeBody | None = None
    ) -> dict[str, object]:
        session = play_manager.get(game_id)
        if session is None:
            raise HTTPException(404, "no active interactive game")
        try:
            # in a game with friends everybody gives up only for the own seat
            seat = None if body is None or session.private_seats else body.seat
            return session.concede(seat)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except TimeoutError as error:
            raise HTTPException(504, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/play/{game_id}/speed")
    def set_interactive_speed(game_id: str, body: PlaySpeedBody) -> dict[str, object]:
        session = play_manager.get(game_id)
        if session is None:
            raise HTTPException(404, "no active interactive game")
        return {"ai_delay_ms": session.set_speed(body.ai_delay_ms)}

    @app.delete("/api/games/{game_id}")
    def delete_game(game_id: str) -> dict[str, object]:
        play_manager.shutdown_game(game_id, discard=True)
        try:
            deleted = games.delete_game(games_home(), game_id)
            return {"deleted": deleted, "game_id": game_id}
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "unknown game") from error

    @app.post("/api/public-cards")
    def public_cards(body: NamesBody) -> dict[str, object]:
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

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    # Decks for playing with friends; the guests' app mounts the same routes without deletion.
    app.include_router(play_deck_router(open_store, games_home, may_delete=True))

    @app.get("/", include_in_schema=False)
    def start_page(request: Request) -> Response:
        """The Studio opens on the table; the address keeps its parameters."""
        query = request.url.query
        return RedirectResponse(
            f"spielen.html?{query}" if query else "spielen.html", status_code=302
        )

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
