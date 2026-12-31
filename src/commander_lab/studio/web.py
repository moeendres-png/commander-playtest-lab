"""Local web application of the Studio deck builder.

It listens on this machine only. The browser gets card data, deck lists and counts from
the Studio store; card images are loaded directly from ``https://cards.scryfall.io`` with
``referrerpolicy="no-referrer"`` (legacy ``/img/...`` routes redirect there with 302).
Nothing here decides rules: the data check reads stored facts, the Rules Core stays the
binding check for play.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
import sys
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable, Iterable, Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from . import (
    allocation,
    answer_cache,
    build_list,
    builder,
    cache,
    card_duel,
    card_outcomes,
    card_trend,
    card_understanding,
    castability,
    chulane_diagnostics,
    combos,
    corpus_audit,
    curated_snapshot,
    cut_lab,
    data_report,
    deck_diff,
    deck_evidence,
    deck_facts,
    deck_modules,
    deck_series,
    deck_spread,
    engine_check,
    experiments,
    friends,
    friends_web,
    games,
    gc_band,
    import_all,
    labels,
    land_advisor,
    launch,
    maturity,
    number_contract,
    packages,
    paired_comparison,
    paired_series,
    play,
    playstyle_data,
    playstyles,
    postgame,
    queries,
    rating_board,
    ratings,
    roles,
    run_modes,
    signals,
    similar_decks,
    simulate_export,
    strength_view,
    swap,
    tam_abilities,
    tam_discovery,
    tam_draft_roles,
    tam_finder_evidence,
    tam_guides,
    tam_prices,
    tam_protection,
    tam_reference_admission,
    tam_shortlist_store,
    tokens,
    understanding_field,
    understanding_field_v4,
    universe,
    universe_choice,
    universe_view,
)
from . import evidence as evidence_model
from .decklist_import import COMMANDER_NAME
from .decks import (
    EXPORT_TEXT_FORMATS,
    MAX_PRIMER_CHARS,
    UNCHECKED,
    RevisionCard,
    StaleDraft,
    StaleParent,
    baseline_decks_for_commander,
    color_set,
    create_revision,
    create_revision_with_draft,
    export_deck_dossier,
    export_text,
    format_primer_comments,
    get_deck_primer,
    lab_snapshot,
    list_rows,
    parse_decklist_text,
    resolve_repo_baseline_cards,
    revision_rows,
    set_deck_primer,
    validate_rows,
)
from .images import image_cache_status, public_card, web_image_url, web_image_url_by_name
from .launch import MAX_GAMES_PER_JVM, MAX_WORKERS, MIN_GAMES_PER_JVM, MIN_WORKERS
from .play_decks_api import play_deck_router
from .source_layers import freshness as source_freshness
from .source_layers import recent_dated_sources, source_layers
from .sources import source_inventory_payload
from .store import StudioStore, studio_data_dir
from .strength import StrengthSettings
from .tam_import import TAM_COMMANDER_NAME
from .tam_shortlist import Marker, ShortlistRefused, VariantView
from .universe import UnknownUniverseCards

# What the write routes declare to the cache (``cache.write``). The cache also watches what each
# write really changes; a write outside its declaration drops every remembered figure.
_MARKS = frozenset({cache.Group.MARKS})
_DECKS = frozenset({cache.Group.DECKS})
_PROFILES = frozenset({cache.Group.PROFILES})
_CATALOG = frozenset({cache.Group.IMPORT})
# The experiment index (B2, #1658); adopting a variant also moves the deck's ``main`` branch.
_EXPERIMENTS = frozenset({cache.Group.SIMULATION})
_EXPERIMENT_DECISION = frozenset({cache.Group.SIMULATION, cache.Group.DECKS})


def _with_catalog(
    groups: frozenset[cache.Group], card_ids: Iterable[str]
) -> frozenset[cache.Group]:
    """``groups``, plus IMPORT when a ``scryfall:`` card is among ``card_ids``: saving a mark,
    label or revision of such a card first adds its catalog entry to ``card``
    (``store.ensure_scryfall_cards``, Zukauf-Modus)."""
    if any(card_id.startswith("scryfall:") for card_id in card_ids):
        return groups | _CATALOG
    return groups


STATIC = Path(__file__).resolve().parent / "static"
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "testserver"})
_LOCAL_PRICE_CLIENTS = frozenset({"127.0.0.1", "::1"})
_SLUG = re.compile(r"[^a-z0-9]+")
STORE_BUSY_MESSAGE = "Speicher belegt, bitte erneut versuchen."
DRAFT_KEPT_MESSAGE = (
    "Stand gespeichert; ein neuerer oder nicht beobachteter Entwurf wurde behalten "
    "und nicht verworfen. Lade den aktuellen Stand, um ihn zu sehen."
)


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


class DeckEvidenceBody(ListBody):
    cards: list[CardEntry] = Field(max_length=300)
    cohort: str = Field(default="all", min_length=1, max_length=120)


class BuildListBody(ListBody):
    cards: list[CardEntry] = Field(max_length=300)
    deck_id: str | None = Field(default=None, max_length=200)


class LandAdvisorBody(ListBody):
    cohort: str = Field(default="all", min_length=1, max_length=120)
    min_share: float = Field(default=0.20, ge=0.0, le=1.0)


class PlanPackagesBody(BaseModel):
    commander: str | list[str] | None = None
    cards: list[CardEntry]
    cohort: str = Field(default="all", min_length=1, max_length=120)


class DeckDoctorBody(PlanPackagesBody):
    limit: int = Field(default=5, ge=1, le=20)


class ChulaneDiagnosticsScopeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["revision", "draft"]
    deck_id: str = Field(min_length=1, max_length=200)
    branch: str = Field(min_length=1, max_length=120)
    revision_id: str | None = Field(default=None, min_length=1, max_length=200)
    draft_stamp: str | None = Field(default=None, min_length=1, max_length=32)
    expected_hash: str | None = Field(default=None, min_length=64, max_length=64)

    @model_validator(mode="after")
    def _scope_shape(self) -> ChulaneDiagnosticsScopeBody:
        if self.kind == "revision" and self.revision_id is None:
            raise ValueError("revision scope requires revision_id")
        if self.kind == "draft" and self.draft_stamp is None:
            raise ValueError("draft scope requires draft_stamp")
        return self

    def request(self) -> chulane_diagnostics.ScopeRequest:
        return chulane_diagnostics.ScopeRequest(
            kind=self.kind,
            deck_id=self.deck_id,
            branch=self.branch,
            revision_id=self.revision_id,
            draft_stamp=self.draft_stamp,
            expected_hash=self.expected_hash,
        )


class ChulaneDiagnosticsBody(ChulaneDiagnosticsScopeBody):
    compare: ChulaneDiagnosticsScopeBody | None = None


class TamShortlistCardBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deck_id: str = Field(min_length=1, max_length=200)
    branch: str = Field(min_length=1, max_length=120)
    revision_id: str = Field(min_length=1, max_length=200)
    draft_stamp: str = Field(max_length=32)
    oracle_id: str = Field(min_length=36, max_length=36)


class TamShortlistBody(TamShortlistCardBody):
    marker: Marker
    enabled: StrictBool
    expected_generation: StrictInt = Field(ge=0, le=tam_shortlist_store.MAX_GENERATION)


def _shortlist_error(error: ShortlistRefused) -> HTTPException:
    status = {
        "variant_unavailable": 403,
        "card_unavailable": 404,
        "stale_variant": 409,
        "stale_marker": 409,
        "card_not_shortlisted": 409,
        "already_in_draft": 409,
        "draft_card_not_collected": 409,
        "draft_card_identity_unconfirmed": 409,
        "draft_card_identity_conflict": 409,
        "draft_collection_unconfirmed": 409,
        "store_unavailable": 503,
        "transaction_unavailable": 503,
    }.get(error.code, 422)
    return HTTPException(status, error.code)


class TamPurchaseBody(BaseModel):
    """The purchase list of a stored TAM deck (#1637): the server reads the deck's commander;
    ``commander`` is only a cross-check, never the authority."""

    model_config = ConfigDict(extra="forbid")
    deck_id: str = Field(min_length=1, max_length=200)
    branch: str = Field(default="main", min_length=1, max_length=120)
    commander: str | None = Field(default=None, max_length=200)
    card_ids: list[str] = Field(default_factory=list, max_length=tam_prices.MAX_CARD_IDS)


class TamCardmarketEntryBody(BaseModel):
    """One Cardmarket price the Owner read and entered for a card of a stored TAM deck (#1637);
    an empty, zero or unreadable price removes the entry ("unbekannt")."""

    model_config = ConfigDict(extra="forbid")
    deck_id: str = Field(min_length=1, max_length=200)
    branch: str = Field(default="main", min_length=1, max_length=120)
    commander: str | None = Field(default=None, max_length=200)
    card_id: str = Field(min_length=1, max_length=200)
    eur_text: str = Field(default="", max_length=24)
    entered_on: str | None = Field(default=None, max_length=10)
    filter_code: str = Field(default="DE/EX/EN+DE", max_length=16)


class SwapBody(BaseModel):
    commander: str | list[str]
    deck_card_ids: list[str] = Field(default_factory=list, max_length=300)
    card_id: str = Field(min_length=1, max_length=200)
    mode: Literal["replace", "cut"] = "replace"
    cohort: str = Field(default="all", min_length=1, max_length=120)
    universe: str | None = Field(default=None, max_length=120)
    exclude_marked: bool = True
    sort_by: Literal["hits", "lift"] = "hits"
    deck_id: str | None = Field(default=None, max_length=200)
    branch: str = Field(default="main", min_length=1, max_length=120)
    include_unowned: bool = False


class DuelBody(BaseModel):
    commander: str | list[str]
    deck_card_ids: list[str] = Field(default_factory=list, max_length=300)
    card_a: str = Field(min_length=1, max_length=200)
    card_b: str = Field(min_length=1, max_length=200)
    cohort: str = Field(default="all", min_length=1, max_length=120)


class DecklistParseBody(BaseModel):
    commander: str | list[str]
    text: str = Field(max_length=100_000)
    include_unowned: bool = False


class SimilarDecksBody(BaseModel):
    commander: str | list[str]
    deck_card_ids: list[str] = Field(default_factory=list, max_length=300)
    revision: str | None = Field(default=None, max_length=120)
    deck_id: str | None = Field(default=None, max_length=120)
    branch: str = Field(default="main", min_length=1, max_length=80)
    cohort: str = Field(default="all", min_length=1, max_length=120)
    n: int = Field(default=20, ge=1, le=100)
    include_unowned: bool = False


class BrowserDeckCopyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: str = Field(min_length=1, max_length=240)
    name: str | None = Field(default=None, max_length=120)


class LabelsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    labels: list[str] = Field(max_length=100)


class DraftBody(BaseModel):
    cards: list[CardEntry]
    base_revision_id: str | None = None
    expected_updated_at: str | None = None
    expected_base_revision_id: str | None = None
    check_conflict: bool = False


class FavoriteBody(BaseModel):
    favorite: bool


class DraftCardBody(BaseModel):
    card_id: str = Field(min_length=1, max_length=200)
    delta: Literal[1, -1] = 1


class RevisionBody(BaseModel):
    cards: list[CardEntry]
    branch: str = Field(default="main", min_length=1, max_length=60)
    note: str = Field(default="", max_length=500)
    parent_revision_id: str | None = None
    # #1727: the head of ``branch`` the client last saw; ``null`` = the client creates a new
    # branch. Left out (old clients), the branch moves unchecked.
    expected_parent: str | None = Field(default=None, min_length=1, max_length=200)
    # #2312: the stamp of the draft on ``branch`` the client last saw; ``null`` = the client
    # held no draft. Left out (old clients), no draft is deleted and a kept draft is
    # reported. A new variant sends no stamp for the target branch.
    expected_draft_updated_at: str | None = Field(default=None, min_length=1, max_length=200)


class DeckBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    commander_card_ids: list[str] = Field(min_length=1, max_length=2)


class ModuleSaveBody(BaseModel):
    module_id: str | None = Field(default=None, max_length=200)
    name: str = Field(min_length=1, max_length=80)
    role: Literal["core", "package"] = "package"
    sort_order: int = Field(default=0, ge=-1000, le=1000)
    cards: list[CardEntry] = Field(default_factory=list, max_length=300)


class ModuleSeedBody(BaseModel):
    cards: list[CardEntry] = Field(default_factory=list, max_length=300)
    core_card_ids: list[str] | None = None
    core_name: str = Field(default="Kern", min_length=1, max_length=80)
    package_name: str = Field(default="Paket A", min_length=1, max_length=80)


class ModuleCompileBody(BaseModel):
    module_ids: list[str] = Field(default_factory=list, max_length=50)
    owned_only: bool = True
    save: bool = False
    branch: str | None = Field(default=None, max_length=60)
    note: str = Field(default="", max_length=500)
    expected_parent: str | None = Field(default=None, min_length=1, max_length=200)


class PrimerBody(BaseModel):
    content: str = Field(default="", max_length=MAX_PRIMER_CHARS)


class MarkBody(BaseModel):
    favorite: bool = False
    excluded: bool = False
    note: str = Field(default="", max_length=2000)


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
    commander: str | list[str]
    cards: list[CardEntry] | None = None
    tiers: list[str] = Field(default_factory=lambda: ["S", "A"], max_length=5)


class NamesBody(BaseModel):
    names: list[str] = Field(max_length=2000)


class CutBody(BaseModel):
    cards: list[CardEntry]
    locked: list[str] = Field(default_factory=list, max_length=200)
    rejected: list[str] = Field(default_factory=list, max_length=400)
    deferred: list[str] = Field(default_factory=list, max_length=400)
    role_minimums: dict[str, int] = Field(default_factory=dict)
    cohort: str = Field(default="all", min_length=1, max_length=120)


class RecommendationsBody(CutBody):
    """The deck of the editor plus the cut lab settings whose order is taken over (#2630)."""

    commander: str = Field(min_length=1, max_length=200)
    players: int = Field(default=ratings.ANCHOR_PLAYERS, ge=4, le=8)


class SampleHandBody(BaseModel):
    cards: list[CardEntry]
    seed: int = Field(default=1, ge=0, le=2_000_000_000)
    mulligans: int = Field(default=0, ge=0, le=7)
    draw_steps: int = Field(default=0, ge=0, le=10)
    bottom_indices: list[int] = Field(default_factory=list, max_length=7)


class CutWhatIfBody(BaseModel):
    cards: list[CardEntry]
    cut: str
    add: str
    cohort: str = Field(default="all", min_length=1, max_length=120)


class CutFinishBody(BaseModel):
    start: list[CardEntry]
    cards: list[CardEntry]


class DiffBody(BaseModel):
    base_revision_id: str
    cards: list[CardEntry]
    cohort: str = Field(default="all", min_length=1, max_length=120)


class AlternativesBody(BaseModel):
    commander: list[str] = Field(min_length=1, max_length=2)
    in_deck: list[str] = Field(default_factory=list, max_length=300)
    skip: list[str] = Field(default_factory=list, max_length=5000)


class UniverseBody(BaseModel):
    """A universe spec as sent by the browser; absent fields mean "no filter"."""

    model_config = ConfigDict(extra="forbid")
    platforms: list[str] | None = Field(default=None, max_length=50)
    cohorts: list[str] | None = Field(default=None, max_length=100)
    gc_band: list[str] | None = Field(default=None, max_length=3)
    commanders: list[str] | None = Field(default=None, max_length=10)
    date_from: str | None = Field(default=None, max_length=10)
    date_to: str | None = Field(default=None, max_length=10)
    min_main_cards: StrictInt | None = None
    min_universe: StrictInt | None = Field(default=None, ge=1)
    must_contain: list[str] | None = Field(default=None, max_length=20)


class StrengthBody(BaseModel):
    """Compute the strength index of one commander's pool; at most one settings source.

    ``detail="summary"`` returns only the lightweight builder list fields per card without
    component breakdowns or top-level diagnostics. ``card_id`` (only with ``detail="full"``)
    projects the cached answer down to that single card (empty ``cards`` list if absent).
    """

    model_config = ConfigDict(extra="forbid")
    commander: str = Field(min_length=1, max_length=200)
    preset: str | None = Field(default=None, max_length=80)
    profile: str | None = Field(default=None, max_length=80)
    settings: dict[str, object] | None = None
    detail: Literal["full", "summary"] = "full"
    card_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _validate_projection(self) -> StrengthBody:
        if self.card_id is not None:
            if not self.card_id.strip():
                raise ValueError("card_id must not be empty or whitespace-only")
            if self.detail == "summary":
                raise ValueError("detail='summary' cannot be combined with card_id")
        return self


class StrengthProfileBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    settings: dict[str, object]


def _german(error: ValueError) -> str:
    """The German sentence for the validation errors the page can cause; other messages
    pass through unchanged. Unknown cards arrive as a structured error (a list of names)."""
    if isinstance(error, UnknownUniverseCards):
        return (
            f"Diese Karte kennt das Studio nicht: {', '.join(error.names)}. "
            "Wähle eine Karte aus der Vorschlagsliste."
        )
    return str(error)


def _inventory_summary() -> dict[str, object]:
    """Compact form of the qualified evidence-source inventory for /api/status:
    how many source layers exist and how they split over the review states."""
    inventory = source_inventory_payload()
    verified_prohibited = sum(
        1
        for source in inventory["sources"]
        if source["status"] == "VERIFIED" and source["access_status"] == "prohibited"
    )
    return {
        "schema_version": inventory["schema_version"],
        "total_sources": inventory["total_sources"],
        "status_counts": inventory["status_counts"],
        "access_status_counts": inventory["access_status_counts"],
        # Data-quality VERIFIED sources whose automated retrieval is prohibited (stock only,
        # usable by Owner decision #1557): shown apart from the plainly verified ones.
        "verified_access_prohibited": verified_prohibited,
    }


def _cards(entries: list[CardEntry]) -> list[RevisionCard]:
    return [RevisionCard(entry.card_id, entry.quantity, entry.zone) for entry in entries]


_warmed = threading.Event()


def _warm_up_once() -> None:
    """Start the one-time card-data load in the background, once per process."""
    if _warmed.is_set():
        return
    _warmed.set()
    threading.Thread(target=builder.warm_up, name="studio-warm-up", daemon=True).start()


def data_report_cached(store: StudioStore) -> dict[str, object]:
    """The data report. Its figures come from the store and the date, so they are remembered per
    store state and UTC day (the report takes tens of seconds over a full corpus). The one part
    that is read from the repository, ``bridge_qualification``, is set fresh on every call, and
    the caller gets its own copy: changing it never changes what is remembered."""
    from commander_lab.bridge_qualification import bridge_qualification

    day = datetime.now(UTC).date()

    def compute() -> dict[str, object]:
        # The sweep over every commander of the store must not push warm entries out.
        with cache.read_only():
            return data_report.data_report(store, today=day)

    report = copy.deepcopy(cache.cached(store, ("data_report", day.isoformat()), compute))
    report["bridge_qualification"] = bridge_qualification()
    return report


_STRENGTH_SUMMARY_CARD_KEYS: tuple[str, ...] = (
    "card_id",
    "name",
    "tier",
    "index",
    "present",
    "is_land",
)


def _project_strength_summary(
    answer: Mapping[str, object],
    *,
    preset: str | None,
    profile: str | None,
) -> dict[str, object]:
    """Slim projection of a cached strength answer for the Builder list (#1565).

    Every included card figure is copied verbatim from the full answer; no components,
    chulane_textfit, role_ranks or heavy top-level blocks are emitted.
    """
    raw_cards = answer.get("cards")
    cards = [
        {key: card[key] for key in _STRENGTH_SUMMARY_CARD_KEYS if key in card}
        for card in (raw_cards if isinstance(raw_cards, list) else [])
        if isinstance(card, Mapping)
    ]
    return {
        "schema": answer.get("schema"),
        "data_class": answer.get("data_class"),
        "commander": answer.get("commander"),
        "preset": preset,
        "profile": profile,
        "detail": "summary",
        "card_count": len(cards),
        "cards": cards,
    }


def _project_strength_card(
    answer: Mapping[str, object],
    *,
    card_id: str,
    preset: str | None,
    profile: str | None,
) -> dict[str, object]:
    """Single-card full projection of a cached strength answer (#1565).

    Returns only the requested card (complete with components, coverage, confidence,
    borderline and role_ranks) or an empty ``cards`` list when ``card_id`` is absent.
    """
    raw_cards = answer.get("cards")
    matched = [
        card
        for card in (raw_cards if isinstance(raw_cards, list) else [])
        if isinstance(card, Mapping) and card.get("card_id") == card_id
    ]
    return {
        "schema": answer.get("schema"),
        "data_class": answer.get("data_class"),
        "commander": answer.get("commander"),
        "preset": preset,
        "profile": profile,
        "detail": "full",
        "card_id": card_id,
        "card_count": len(matched),
        "cards": matched,
    }


def _strength_key(body: StrengthBody, settings: StrengthSettings) -> tuple[str, str | None, str]:
    """The caller's key of a ``strength`` entry after its kind: commander, profile and the
    resolved settings."""
    return (
        body.commander,
        body.profile,
        json.dumps(asdict(settings), sort_keys=True, default=str),
    )


def _held_strength_keys(store: StudioStore) -> frozenset[tuple[Hashable, ...]]:
    """The ``strength`` entries remembered for ``store``'s file (their keys after the kind)."""
    return frozenset(key[1:] for key in cache.keys(store, "strength"))


def _rewarm_body(store: StudioStore, key: tuple[Hashable, ...]) -> StrengthBody | None:
    """The default-detail request that fills the ``strength`` entry ``key`` again, or ``None``
    when no request rebuilt from it resolves to the same key (it is then left alone)."""
    if len(key) != 3:
        return None
    commander, profile, settings_json = key
    if not isinstance(commander, str) or not isinstance(settings_json, str):
        return None
    if profile is not None and not isinstance(profile, str):
        return None
    body = StrengthBody(commander=commander, profile=profile)
    if profile is None:
        default = json.dumps(asdict(StrengthSettings()), sort_keys=True, default=str)
        if settings_json != default:
            loaded = json.loads(settings_json)
            if not isinstance(loaded, dict):
                return None
            body = StrengthBody(commander=commander, settings=loaded)
    settings = strength_view.resolve_settings(
        store, preset=body.preset, profile=body.profile, settings=body.settings
    )
    return body if _strength_key(body, settings) == key else None


def _rewarm_strength(
    app: FastAPI,
    open_store: Callable[[], StudioStore],
    store: StudioStore,
    held: frozenset[tuple[Hashable, ...]],
) -> None:
    """P3 of D-1 (#1612): a mark window that also wrote the catalog (the first mark of an
    unowned ``scryfall:`` card adds its ``card`` row, an import table) drops the remembered
    strength answers. Fill the dropped ones again in the background, on a connection of their
    own, so the page's next ``/api/strength`` finds them (or waits for the running computation
    instead of starting its own). The route's answer does not wait for it; an error is printed,
    never raised."""
    dropped = held - _held_strength_keys(store)
    if not dropped:
        return

    def run() -> None:
        try:
            warm = open_store()
        except Exception as error:  # a re-warm must never fail a request
            print(f"strength re-warm: {type(error).__name__}", file=sys.stderr)
            return
        try:
            for key in sorted(dropped, key=repr):
                try:
                    body = _rewarm_body(warm, key)
                    if body is not None:
                        strength_answer(warm, body)
                except Exception as error:  # one failed entry keeps the others
                    print(f"strength re-warm: {type(error).__name__}", file=sys.stderr)
        finally:
            warm.close()

    thread = threading.Thread(target=run, name="studio-strength-rewarm", daemon=True)
    try:
        thread.start()
    except RuntimeError as error:  # no thread available: the write stands, the re-warm is skipped
        print(f"strength re-warm: {type(error).__name__}", file=sys.stderr)
        return
    app.state.strength_rewarm = thread


def strength_answer(store: StudioStore, body: StrengthBody) -> dict[str, object]:
    """The strength index answer of ``/api/strength``, remembered per store state and request
    (the resolved settings are part of the key; errors are not kept). Also what the start-up
    warm-up of ``serve`` fills, under the same key."""
    settings = strength_view.resolve_settings(
        store, preset=body.preset, profile=body.profile, settings=body.settings
    )

    def compute() -> dict[str, object]:
        if body.profile is not None:
            return dict(
                strength_view.compute(
                    store,
                    body.commander,
                    settings,
                    # a saved profile may point to a universe deleted since: fall back
                    # visibly instead of failing; explicit settings must name a real one
                    dangling_universe_ok=True,
                    notices=strength_view.profile_notices(store, body.profile),
                    saved_weights=strength_view.profile_saved_weights(store, body.profile),
                )
            )
        return dict(strength_view.compute(store, body.commander, settings))

    key = _strength_key(body, settings)
    answer = cache.cached(store, ("strength", *key), compute)
    if body.detail == "summary":
        return _project_strength_summary(answer, preset=body.preset, profile=body.profile)
    if body.card_id is not None:
        return _project_strength_card(
            answer, card_id=body.card_id, preset=body.preset, profile=body.profile
        )
    # Additive: the rubric v2 field "Kartenverständnis (Modellurteil)" (Q1-b3, #1678, E5), only
    # for Chulane. Added after the remembered answer, so it does not change
    # (``with_understanding`` copies the answer); the stamps of the data, audit and pooled
    # files are part of the key.
    return cache.cached(
        store,
        (
            "strength_understanding",
            *key,
            card_understanding.stamp(),
            card_understanding.audit_stamp(),
            card_understanding.pooled_stamp(),
        ),
        lambda: understanding_field.with_understanding(store, answer),
    )


def layer_overview_cached(store: StudioStore, commander: str) -> dict[str, object]:
    """``import_all.layer_overview``, remembered per store state and commander. Several pages ask
    at once and every answer counts the whole pool: one shared computation (the pool figures it
    needs are cached as well). Also what the start-up warm-up of ``serve`` fills."""
    return cache.cached(
        store,
        ("layer_overview", commander),
        lambda: import_all.layer_overview(store, commander),
    )


def _status_store_part(store: StudioStore) -> dict[str, object]:
    """The figures of ``/api/status`` that come from the store alone, remembered per store state
    (#1563). The caller gets its own deep copy: changing it never changes what is remembered."""

    def compute() -> dict[str, object]:
        return {
            "cards": store.count("card"),
            "public_cards": store.count("scryfall_card"),
            "source_decks": store.count("corpus_deck"),
            "neutral_board_rows": store.count("neutral_board_row"),
            "simulation_runs": store.count("simulation_run"),
            # The three counts above are store totals over all commanders; this
            # says how many of them are bound to a commander at all.
            "source_data_binding": store.binding_counts(),
            "decks": store.count("deck"),
            "universe_profiles": store.count("universe_profile"),
            # The qualified evidence-source layers and their review states
            # (register in `sources.py`), so the data state is visible here;
            # the counted detail of every layer is under /api/data-report.
            "source_inventory": _inventory_summary(),
            "freshness": source_freshness(store.connection),
            "source_layers": source_layers(store.connection),
            # Only the newest dated rows travel with the page load (the full list was 1.7 MB);
            # the per-layer table in ``source_layers`` carries the counts of all of them.
            "sources": recent_dated_sources(store.connection, 25),
        }

    return copy.deepcopy(cache.cached(store, ("status_store_part",), compute))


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


_RATINGS_NON_STORE_MUTATION_PREFIXES = (
    "/api/play/",
    "/api/friends/",
    "/api/simulations/",
    "/api/strength",
    "/api/recommendations",
)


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
    mutation_lock = threading.Lock()
    mutation_epoch = 0

    def current_mutation_epoch() -> int:
        with mutation_lock:
            return mutation_epoch

    def bump_mutation_epoch() -> None:
        nonlocal mutation_epoch
        with mutation_lock:
            mutation_epoch += 1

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
        mutates_store = (
            alone is None
            and request.method not in {"GET", "HEAD"}
            and request.url.path.startswith("/api/")
            and not request.url.path.startswith(_RATINGS_NON_STORE_MUTATION_PREFIXES)
        )
        try:
            response = alone if alone is not None else await call_next(request)
        finally:
            if mutates_store:
                bump_mutation_epoch()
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
            # The store part is remembered per store state (#1563); the bridge state and the
            # image folder are read fresh on every call, and the caller gets its own copy.
            part = _status_store_part(store)
            return {
                "bridge_qualification": bridge_qualification(),
                "cards": part["cards"],
                "public_cards": part["public_cards"],
                "source_decks": part["source_decks"],
                "neutral_board_rows": part["neutral_board_rows"],
                "simulation_runs": part["simulation_runs"],
                "source_data_binding": part["source_data_binding"],
                "decks": part["decks"],
                "universe_profiles": part["universe_profiles"],
                "source_inventory": part["source_inventory"],
                "freshness": part["freshness"],
                "source_layers": part["source_layers"],
                "image_cache": image_cache_status(store),
                "sources": part["sources"],
            }
        finally:
            store.close()

    @app.get("/api/data-report")
    def data_report_route() -> dict[str, object]:
        """The counts-only data report (same payload as the CLI command), so the
        state of every data layer — collection, corpus, universes — is readable
        in the tool itself. No card name, deck address or note text leaves here."""
        store = open_store()
        try:
            return data_report_cached(store)
        finally:
            store.close()

    @app.get(
        "/api/corpus-audit",
    )
    def corpus_audit_route(
        commander: str = Query(default=COMMANDER_NAME, min_length=1, max_length=200),
    ) -> Response:
        """The counts-only formal audit of the counted corpus decks (#1549), the same section
        as ``corpus_audit`` in the data report, without the rest of the report. Read only,
        remembered per store state, UTC day and the commander it is bound to (the cache lives
        in this process only, so no answer of an earlier version is served)."""
        store = open_store()
        try:
            day = datetime.now(UTC).date()
            return answer_cache.json_answer(
                store,
                "corpus_audit",
                (commander, day.isoformat()),
                lambda: corpus_audit.corpus_audit(store.connection, today=day, commander=commander),
            )
        finally:
            store.close()

    @app.get("/api/layers")
    def layers(commander: str = Query(min_length=1, max_length=200)) -> dict[str, object]:
        """Per data layer of one commander: rows, pool cards covered, status and the exact
        import call, for the empty-state box of the pages."""
        store = open_store()
        try:
            return layer_overview_cached(store, commander)
        finally:
            store.close()

    @app.get(
        "/api/pool",
    )
    def pool(
        commander: list[str] = Query(min_length=1, max_length=2),
        profile: str | None = Query(default=None, max_length=80),
        gc_band_key: str | None = Query(default=None, alias="gc_band", max_length=20),
        strength_universe: str | None = Query(default=None, max_length=120),
        strength_bracket: str | None = Query(default=None, max_length=20),
        include_unowned: bool = Query(default=False),
        relevant_pool: bool = Query(default=False),
        include_hidden_over_budget: bool = Query(default=False),
        players: StrictInt = Query(default=6, ge=4, le=8),
    ) -> Response:
        """The pool. ``strength_universe`` and ``strength_bracket`` are the universe source and
        bracket of the tier list's settings: the builder then shows the same counted universe
        the tier list takes (the recommended settings when they are not given). ``include_unowned``
        adds relevant Commander-legal Scryfall cards outside the collection (no prices).
        ``players`` (4..8) applies commander-scoped 4-8P player scaling to attached ratings.
        Remembered per store state and parameters (#1563)."""
        store = open_store()

        def compute() -> dict[str, object]:
            overrides: dict[str, object] = {}
            if strength_universe:
                overrides["universe_source"] = strength_universe
            if strength_bracket:
                overrides["bracket"] = strength_bracket
            settings = None
            if overrides:
                try:
                    settings = strength_view.resolve_settings(
                        store, preset=None, profile=None, settings=overrides
                    )
                except ValueError:
                    settings = None  # a stale remembered value must not block the builder
            return builder.pool_cards(
                store,
                commander,
                profile=profile,
                gc_band=gc_band_key,
                strength=settings,
                include_unowned=include_unowned,
                relevant_pool=relevant_pool,
                include_hidden_over_budget=include_hidden_over_budget,
            )

        try:
            cache_key: tuple[object, ...] = (
                tuple(commander),
                profile,
                gc_band_key,
                strength_universe,
                strength_bracket,
                include_unowned,
            )
            if relevant_pool or include_hidden_over_budget or players != 6:
                cache_key = (*cache_key, relevant_pool, include_hidden_over_budget, players)
            rated = len(commander) == 1 and commander[0] in ratings.DECKS.values()
            if relevant_pool:
                # The relevant catalog depends on the owner-local budget overlay, not just
                # SQLite generations. Keep this path fresh as well as the rating projection.
                payload = compute()
            else:
                cached = answer_cache.json_answer(store, "pool", cache_key, compute)
                if not rated:
                    return cached
                payload = json.loads(bytes(cached.body))
            # The ratings live in the repository, not in SQLite: never part of the answer cache.
            if rated:
                try:
                    rating_board.attach_pool_ratings(payload, commander, players=players)
                except (OSError, ValueError):
                    # Missing or broken ratings must not break the deck builder: say so instead.
                    payload["rating_unavailable"] = True
            return JSONResponse(payload, headers={"Cache-Control": "no-store"})
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except KeyError as error:
            if profile is not None and str(error).strip("'") == profile:
                raise HTTPException(404, f"unknown universe profile: {error}") from error
            raise HTTPException(404, f"commander not in the collection: {error}") from error
        finally:
            store.close()

    @app.get("/api/marks")
    def marks() -> dict[str, dict[str, object]]:
        """The Owner's marks per card id (favourite, excluded, note), without any pool,
        count or figure: the light read for pages that only need to know what is marked."""
        store = open_store()
        try:
            return builder.read_marks(store)
        finally:
            store.close()

    @app.get("/api/commanders")
    def commanders(collection: bool = False) -> list[dict[str, object]]:
        store = open_store()
        try:
            return builder.list_commanders(store, include_collection=collection)
        finally:
            store.close()

    @app.get("/api/cohorts")
    def cohorts(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> list[dict[str, object]]:
        store = open_store()
        try:
            return builder.cohort_shapes(store, commander)
        finally:
            store.close()

    @app.get("/api/cards/{card_id}")
    def card(
        card_id: str,
        commander: list[str] = Query(min_length=1, max_length=2),
        cohort: str = builder.ALL_DECKS,
    ) -> dict[str, object]:
        store = open_store()
        try:
            return builder.card_detail(store, card_id, commander, cohort=cohort)
        except KeyError as error:
            raise HTTPException(404, "unknown card") from error
        finally:
            store.close()

    @app.get(
        "/api/evidence",
    )
    def evidence(
        view: str = evidence_model.VIEW_COMMANDER,
        commander: list[str] = Query(default=[], max_length=2),
    ) -> Response:
        """Evidence per pool card for the tier list view. Marks are not part of it. Remembered
        per store state, parameters and the combo file (#1563)."""
        if view not in evidence_model.VIEWS:
            raise HTTPException(422, "view must be 'commander' or 'global'")
        if view == evidence_model.VIEW_COMMANDER and not commander:
            raise HTTPException(422, "the commander view needs a commander")
        store = open_store()
        try:
            return answer_cache.json_answer(
                store,
                "evidence",
                (view, tuple(commander)),
                lambda: evidence_model.pool_evidence(store, commander, view=view),
                files=evidence_model.ANSWER_FILES,
            )
        except KeyError as error:
            raise HTTPException(404, f"commander not in the collection: {error}") from error
        finally:
            store.close()

    @app.get("/api/cards/{card_id}/evidence")
    def card_evidence(
        card_id: str,
        view: str = evidence_model.VIEW_COMMANDER,
        commander: list[str] = Query(default=[], max_length=2),
    ) -> dict[str, object]:
        if view not in evidence_model.VIEWS:
            raise HTTPException(422, "view must be 'commander' or 'global'")
        if view == evidence_model.VIEW_COMMANDER and not commander:
            raise HTTPException(422, "the commander view needs a commander")
        store = open_store()
        try:
            return evidence_model.card_evidence(store, card_id, commander, view=view)
        except KeyError as error:
            raise HTTPException(404, "unknown card or card outside this view") from error
        finally:
            store.close()

    @app.get("/api/cards/{card_id}/understanding")
    def card_understanding_detail(
        card_id: str, commander: str = Query(min_length=1)
    ) -> dict[str, object]:
        """One card's single ratings of "Kartenverständnis (Modellurteil)" (WP-6, T2): all seven
        criteria, reason, notes, rules claims, the audit doubt and the coverage n of N per
        criterion. Only for the data set's commander; for any other ``anzeigen`` is False."""
        store = open_store()
        try:
            return understanding_field.card_detail(store, card_id, commander)
        except KeyError as error:
            raise HTTPException(404, "unknown card") from error
        finally:
            store.close()

    @app.get("/api/cards/{card_id}/understanding/v4")
    def card_understanding_v4_detail(
        card_id: str, commander: str = Query(min_length=1)
    ) -> dict[str, object]:
        """One card's Chulane Rating v4.1 judgement (4-layer architecture, #2108): primary H_hol
        (5-point step, URTEIL), separate N_risk, transparent G_ref/G_nodbl, K1-K5 medians with
        R1-R3 values, sub-package context tag, M2 arbitration review, and optional Stage-2
        context add-on / role-internal BWS fits. Only for Chulane (anzeigen: false otherwise)."""
        store = open_store()
        try:
            return understanding_field_v4.card_detail_v4(store, card_id, commander)
        except KeyError as error:
            raise HTTPException(404, "unknown card") from error
        finally:
            store.close()

    @app.get("/api/understanding/v4")
    def pool_understanding_v4(
        commander: str = Query(min_length=1),
        bracket: str = Query(default=understanding_field_v4.RATER_BRACKET),
    ) -> dict[str, object]:
        """Pool-level Chulane Rating v4.1 URTEIL figures (additive endpoint; archived v2.1 stays
        on POST /api/strength). Absent / anzeigen: false for every commander other than Chulane."""
        if commander.strip().casefold() != understanding_field_v4.DATASET_COMMANDER.casefold():
            return {
                "verfuegbar": False,
                "anzeigen": False,
                "grund": f"Kartenverständnis v4.1 gibt es nur für Chulane, nicht für {commander}",
                "name": understanding_field_v4.NAME,
                "version": "v4.1",
            }
        store = open_store()
        try:
            try:
                from .decks import color_set as _color_set

                identity, _ = builder.commander_identity(store, [commander])
                card_ids = [
                    str(row["card_id"])
                    for row in store.connection.execute(
                        "SELECT c.card_id, c.color_identity "
                        "FROM card_fact c JOIN inventory i USING (card_id) "
                        "WHERE c.commander_legal = 1 ORDER BY c.card_id"
                    )
                    if _color_set(row["color_identity"]) <= identity
                ]
            except (KeyError, ValueError):
                card_ids = []
            field = understanding_field_v4.pool_understanding_v4(
                store, card_ids, commander, bracket=bracket
            )
            if field is None:
                return {
                    "verfuegbar": False,
                    "anzeigen": False,
                    "grund": f"Kartenverständnis v4.1 gibt es nur für Chulane, nicht für {commander}",
                    "name": understanding_field_v4.NAME,
                    "version": "v4.1",
                }
            return {"anzeigen": True, **field}
        finally:
            store.close()

    @app.get("/api/understanding/v4/stage2")
    def stage2_understanding_v4(
        commander: str = Query(min_length=1),
    ) -> dict[str, object]:
        """Full Stage-2 Chulane Rating v4.1 overview: 12 role-internal PRePair BWS Bradley-Terry
        slot rankings (178 cards) and the 23-card Clue/Artifact-Token sub-package context add-on.
        Returns ``anzeigen: false`` for every commander other than Chulane."""
        store = open_store()
        try:
            return understanding_field_v4.stage2_overview_v4(store, commander)
        finally:
            store.close()

    @app.get("/api/strength/presets")
    def strength_presets() -> dict[str, object]:
        return strength_view.presets()

    @app.post("/api/strength")
    def strength_index(body: StrengthBody) -> dict[str, object]:
        """Strength index per pool card of one commander: an estimate from usage signals,
        not a measured win rate. Marks are not part of it. Needs the X-Studio header
        like every non-GET route, although it changes nothing."""
        store = open_store()
        try:
            return strength_answer(store, body)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except KeyError as error:
            raise HTTPException(
                404, f"unknown commander, preset, profile or universe profile: {error}"
            ) from error
        finally:
            store.close()

    @app.get(
        "/api/roles/audit",
    )
    def role_audit_route(
        commander: str | None = Query(default=None, min_length=1, max_length=200),
    ) -> Response:
        """Compare Scryfall tagger claims vs. deterministic Oracle text claims (#1413),
        optionally scoped to one commander's legal collection pool with n/N coverage.
        Remembered per store state and parameters (#1563)."""
        store = open_store()
        try:
            return answer_cache.json_answer(
                store,
                "role_audit",
                (commander,),
                lambda: roles.role_origin_audit(store, commander=commander),
            )
        except KeyError as error:
            raise HTTPException(404, f"commander not in the collection: {error}") from error
        finally:
            store.close()

    @app.get("/api/strength/profiles")
    def strength_profiles() -> list[dict[str, object]]:
        store = open_store()
        try:
            return [dict(item) for item in strength_view.list_profiles(store)]
        finally:
            store.close()

    @app.get("/api/strength/profiles/{name:path}")
    def get_strength_profile(
        name: str = PathParam(min_length=1, max_length=80),
    ) -> dict[str, object]:
        store = open_store()
        try:
            return dict(strength_view.get_profile(store, name))
        except KeyError as error:
            raise HTTPException(404, "unknown strength profile") from error
        finally:
            store.close()

    @app.put("/api/strength/profiles/{name:path}")
    def save_strength_profile(
        body: StrengthProfileBody, name: str = PathParam(min_length=1, max_length=80)
    ) -> dict[str, object]:
        store = open_store()
        try:
            settings = strength_view.resolve_settings(
                store, preset=None, profile=None, settings=body.settings
            )
            with cache.write(store, _PROFILES):
                saved = strength_view.save_profile(store, name, settings)
            return dict(saved)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.delete("/api/strength/profiles/{name:path}")
    def delete_strength_profile(
        name: str = PathParam(min_length=1, max_length=80),
    ) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _PROFILES):
                strength_view.delete_profile(store, name)
            return {"deleted": name}
        except KeyError as error:
            raise HTTPException(404, "unknown strength profile") from error
        finally:
            store.close()

    @app.get("/api/universe/options")
    def universe_options(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> dict[str, object]:
        """The spec values the store holds, with deck counts — the only values a
        profile form should offer. The commander is required: the counts cover the decks
        bound to exactly this commander (or pair), never a figure mixed over commanders."""
        store = open_store()
        try:
            return dict(universe.options(store, commander_names=commander))
        finally:
            store.close()

    @app.get("/api/universe/gc-bands")
    def universe_gc_bands(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> dict[str, object]:
        """Rule-derived Game-Changer-Band counts, provenance, disclaimer and declared bracket
        origins for this commander (or pair), alongside — never mixed with — declared brackets."""
        store = open_store()
        try:
            return dict(gc_band.gc_band_crosstab(store, commander=commander))
        finally:
            store.close()

    @app.get(
        "/api/universe/counted",
    )
    def universe_counted(
        commander: str = Query(min_length=1, max_length=200),
    ) -> Response:
        """The counted deck-list universes stored for this commander (source, bracket, decks,
        snapshot, label) with the stored rows whose name matches no card of the store
        (``unmatched_rows``, up to ten ``unmatched_examples``, a German ``notice``). Never
        another commander's. Remembered per store state and commander (#1563)."""
        store = open_store()

        def compute() -> list[dict[str, object]]:
            known = signals.known_card_names(store)
            listed: list[dict[str, object]] = []
            for item in universe_choice.counted_universes(store, commander):
                missing = signals.unmatched_universe_names(store, commander, item["signal"], known)
                examples = missing[: signals.UNMATCHED_EXAMPLES]
                listed.append(
                    {
                        **item,
                        "unmatched_rows": len(missing),
                        "unmatched_examples": examples,
                        "notice": signals.unmatched_notice(len(missing), examples),
                    }
                )
            return listed

        try:
            return answer_cache.json_answer(
                store, "universe_counted", (commander,), compute, shape="list"
            )
        finally:
            store.close()

    @app.get("/api/universe/profiles")
    def universe_profiles() -> list[dict[str, object]]:
        store = open_store()
        try:
            return universe.list_profiles(store)
        finally:
            store.close()

    @app.get("/api/universe/profiles/{name:path}/summary")
    def universe_profile_summary(
        name: str = PathParam(min_length=1, max_length=80),
        commander: str = Query(min_length=1, max_length=200),
    ) -> dict[str, object]:
        store = open_store()
        try:
            return dict(universe_view.profile_summary(store, name, commander_names=[commander]))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, "unknown universe profile") from error
        finally:
            store.close()

    @app.put("/api/universe/profiles/{name:path}")
    def save_universe_profile(
        body: UniverseBody,
        name: str = PathParam(min_length=1, max_length=80),
        commander: str = Query(min_length=1, max_length=200),
    ) -> dict[str, object]:
        store = open_store()
        try:
            if body.commanders and commander not in body.commanders:
                raise HTTPException(
                    422,
                    f"the universe is defined for {sorted(body.commanders)}, not for {commander}",
                )
            with cache.write(store, _PROFILES):
                universe.save_profile(store, name, body.model_dump(exclude_none=True))
            return dict(universe_view.profile_summary(store, name, commander_names=[commander]))
        except ValueError as error:
            raise HTTPException(422, _german(error)) from error
        finally:
            store.close()

    @app.delete("/api/universe/profiles/{name:path}")
    def delete_universe_profile(
        name: str = PathParam(min_length=1, max_length=80),
    ) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _PROFILES):
                universe.delete_profile(store, name)
            return {"deleted": name}
        except KeyError as error:
            raise HTTPException(404, "unknown universe profile") from error
        finally:
            store.close()

    @app.get("/api/universe/spread")
    def universe_spread(
        profile: str = Query(min_length=1, max_length=80),
        commander: str = Query(min_length=1, max_length=200),
    ) -> dict[str, object]:
        """Counted spread of every Studio card in one universe. Marks are not part of it."""
        store = open_store()
        try:
            return dict(universe_view.pool_spread(store, profile, commander_names=[commander]))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, "unknown universe profile") from error
        finally:
            store.close()

    @app.get("/api/card-trend")
    def card_trend_view(
        commander: list[str] = Query(min_length=1, max_length=2),
        recent_days: int = Query(default=card_trend.DEFAULT_RECENT_DAYS, ge=1, le=3650),
        min_decks_per_window: int = Query(
            default=card_trend.DEFAULT_MIN_DECKS_PER_WINDOW, ge=1, le=10000
        ),
        bracket: str | None = Query(default=None, max_length=32),
        source: str | None = Query(default=None, max_length=32),
    ) -> dict[str, object]:
        """Per-card corpus trend (recent vs. older deduplicated decks) of ONE source (default
        ``edhrec``, never mixed with the other). An unknown bracket or source is a 422. No
        weight in strength."""
        store = open_store()
        try:
            return dict(
                card_trend.card_trend(
                    store,
                    commander,
                    recent_days=recent_days,
                    min_decks_per_window=min_decks_per_window,
                    bracket=bracket,
                    source=source,
                )
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/cards/{card_id}/universe")
    def card_universe(
        card_id: str,
        profile: str = Query(min_length=1, max_length=80),
        commander: str = Query(min_length=1, max_length=200),
    ) -> dict[str, object]:
        store = open_store()
        try:
            return dict(
                universe_view.pool_spread(store, profile, [card_id], commander_names=[commander])
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, "unknown universe profile or card") from error
        finally:
            store.close()

    @app.get("/api/cards/{card_id}/cooccurrence")
    def card_cooccurrence(
        card_id: str,
        profile: str | None = Query(default=None, min_length=1, max_length=80),
        limit: int = Query(default=25, ge=1, le=500),
        commander: str = Query(min_length=1, max_length=200),
        must_contain: list[str] = Query(default=[], max_length=20),
    ) -> dict[str, object]:
        """Cards played with one card: over a stored universe (``profile``) or, without one,
        over the commander's decks that contain every card of ``must_contain``."""
        if profile is None and not must_contain:
            raise HTTPException(422, "Gib ein Universum oder Filterkarten an.")
        store = open_store()
        try:
            spec = (
                universe_view.filtered_spec(
                    store, must_contain, commander_names=[commander], profile=profile
                )
                if must_contain
                else None
            )
            return dict(
                universe_view.card_cooccurrence(
                    store,
                    None if spec is not None else profile,
                    card_id,
                    limit,
                    commander_names=[commander],
                    spec=spec,
                )
            )
        except ValueError as error:
            raise HTTPException(422, _german(error)) from error
        except KeyError as error:
            raise HTTPException(404, "unknown universe profile or card") from error
        finally:
            store.close()

    @app.get("/api/deck-filter")
    def deck_filter(
        commander: str = Query(min_length=1, max_length=200),
        card: list[str] = Query(default=[], max_length=20),
        profile: str | None = Query(default=None, min_length=1, max_length=80),
    ) -> dict[str, object]:
        """Source-deck figures over only the commander's decks that contain ALL chosen
        cards ("Teilmenge: N von M Decks"). Only cards of the commander's pool can be chosen."""
        store = open_store()
        try:
            try:
                pool = queries.legal_pool(store, [commander])
            except KeyError as error:
                raise HTTPException(404, f"commander not in the collection: {error}") from error
            if any(not name.strip() for name in card):
                raise HTTPException(
                    422, "Leerer Kartenname. Wähle eine Karte aus der Vorschlagsliste."
                )
            if any(name.casefold() == commander.casefold() for name in card):
                raise HTTPException(
                    422,
                    f"{commander} ist der Commander und steckt in jedem Deck. "
                    "Wähle eine andere Karte als Filter.",
                )
            pool_names = {str(row["oracle_name"]) for row in pool}
            outside = sorted({name for name in card if name not in pool_names})
            if outside:
                raise HTTPException(
                    422,
                    f"Diese Karte gehört nicht zum Kartenpool von {commander}: "
                    f"{', '.join(outside)}. Wähle eine Karte aus der Vorschlagsliste.",
                )
            return dict(
                universe_view.deck_filter(
                    store,
                    card,
                    commander_names=[commander],
                    profile=profile,
                    card_ids=[str(row["card_id"]) for row in pool],
                )
            )
        except ValueError as error:
            raise HTTPException(422, _german(error)) from error
        except KeyError as error:
            raise HTTPException(404, "unknown universe profile") from error
        finally:
            store.close()

    @app.post("/api/cards/{card_id}/alternatives")
    def alternatives(card_id: str, body: AlternativesBody) -> dict[str, object]:
        """Free cards with a shared role: a comparison of function, never a claimed upgrade."""
        store = open_store()
        try:
            return evidence_model.role_alternatives(
                store, card_id, body.commander, in_deck=body.in_deck, skip=body.skip
            )
        except KeyError as error:
            raise HTTPException(404, "unknown card or commander") from error
        finally:
            store.close()

    @app.get("/api/simulations")
    def simulations(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> list[dict[str, object]]:
        store = open_store()
        try:
            return builder.list_simulations(store, commander)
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
        """C-3 audit: check XMage card facts and pilot knowledge for deck + free Tier-S/A pool."""
        commanders = (
            [body.commander.strip()]
            if isinstance(body.commander, str)
            else [str(c).strip() for c in body.commander if str(c).strip()]
        )
        commanders = [c for c in commanders if c]
        if not commanders:
            raise HTTPException(422, "commander is required")
        store = open_store()
        try:
            return paired_series.simulator_readiness_audit(
                store,
                commanders,
                cards=_cards(body.cards) if body.cards is not None else None,
                tiers=body.tiers or ["S", "A"],
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown commander or card: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    def _resolve_base_cards(store: StudioStore, base_revision_id: str) -> list[RevisionCard]:
        if base_revision_id.startswith("repo:"):
            return resolve_repo_baseline_cards(store, base_revision_id)
        base_rows = revision_rows(store, base_revision_id)
        return [
            RevisionCard(str(r["card_id"]), int(r["quantity"]), str(r["zone"])) for r in base_rows
        ]

    @app.get("/api/diff-baselines")
    def diff_baselines(
        commander: list[str] = Query(min_length=1, max_length=2),
    ) -> dict[str, object]:
        """Read-only repo baseline decks available as comparison targets (#1404 / B-4)."""
        return {"baselines": baseline_decks_for_commander(commander)}

    @app.post("/api/diff")
    def diff(body: DiffBody) -> dict[str, object]:
        store = open_store()
        try:
            base_cards = _resolve_base_cards(store, body.base_revision_id)
            result = deck_diff.diff_impact(
                store, base_cards, _cards(body.cards), cohort=body.cohort
            )
            result["zahlen"] = number_contract.diff_zahlen(result)
            return result
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.post("/api/cut-lab")
    def cut_lab_route(body: CutBody) -> dict[str, object]:
        """Ordered cut suggestions from measured figures only, with the deck figure deltas of
        each cut (#1418). Locked, rejected cards, the commander and basics never appear."""
        store = open_store()
        try:
            return cut_lab.cut_suggestions(
                store,
                _cards(body.cards),
                locked=body.locked,
                rejected=body.rejected,
                deferred=body.deferred,
                role_minimums=body.role_minimums,
                cohort=body.cohort,
            )
        finally:
            store.close()

    @app.post("/api/cut-lab/what-if")
    def cut_lab_what_if_route(body: CutWhatIfBody) -> dict[str, object]:
        """What if card ``add`` went in instead of ``cut``: the counted deltas of that swap
        (``deck_diff.diff_impact``), nothing is changed (#1418)."""
        store = open_store()
        try:
            base = _cards(body.cards)
            commander_rows = [r for r in list_rows(store, base) if r["zone"] == "commander"]
            identity = frozenset().union(*(color_set(r["color_identity"]) for r in commander_rows))
            found = list_rows(store, [RevisionCard(body.add, 1, "main")])
            if not found:
                raise HTTPException(422, "die neue Karte ist unbekannt")
            add_row = found[0]
            if body.add in {card.card_id for card in base}:
                raise HTTPException(422, "die neue Karte steht schon im Deck")
            if (
                not add_row["commander_legal"]
                or not color_set(add_row["color_identity"]) <= identity
            ):
                raise HTTPException(
                    422, "die neue Karte ist nicht legal oder außerhalb der Farbidentität"
                )
            if not add_row["available_lower_bound"]:
                raise HTTPException(422, "von der neuen Karte ist kein Exemplar frei")
            target: list[RevisionCard] = []
            removed = False
            for card in base:
                if not removed and card.card_id == body.cut and card.zone == "main":
                    removed = True
                    if card.quantity > 1:
                        target.append(RevisionCard(card.card_id, card.quantity - 1, card.zone))
                    continue
                target.append(card)
            if not removed:
                raise HTTPException(422, "die zu kürzende Karte steht nicht im Deck")
            target.append(RevisionCard(body.add, 1, "main"))
            result = deck_diff.diff_impact(store, base, target, cohort=body.cohort)
            result["zahlen"] = number_contract.diff_zahlen(result)
            return result
        finally:
            store.close()

    @app.post("/api/cut-lab/finish")
    def cut_lab_finish_route(body: CutFinishBody) -> dict[str, object]:
        """The final list and the ADD/CUT patch from the starting list (#1418)."""
        store = open_store()
        try:
            return cut_lab.finish(store, _cards(body.start), _cards(body.cards))
        finally:
            store.close()

    @app.put("/api/cards/{card_id}/favorite")
    def favorite(card_id: str, body: FavoriteBody) -> dict[str, object]:
        """Only the favorite mark; the exclusion and the note of the card stay as stored."""
        store = open_store()
        try:
            groups = _with_catalog(_MARKS, [card_id])
            held = _held_strength_keys(store) if cache.Group.IMPORT in groups else frozenset()
            with cache.write(store, groups):
                found = builder.set_favorite(store, card_id, body.favorite)
            _rewarm_strength(app, open_store, store, held)
            return found
        except KeyError as error:
            raise HTTPException(404, "unknown card") from error
        finally:
            store.close()

    @app.put("/api/cards/{card_id}/mark")
    def mark(card_id: str, body: MarkBody) -> dict[str, object]:
        store = open_store()
        try:
            groups = _with_catalog(_MARKS, [card_id])
            held = _held_strength_keys(store) if cache.Group.IMPORT in groups else frozenset()
            with cache.write(store, groups):
                builder.set_mark(
                    store, card_id, favorite=body.favorite, excluded=body.excluded, note=body.note
                )
            _rewarm_strength(app, open_store, store, held)
            return {"card_id": card_id, **body.model_dump()}
        except KeyError as error:
            raise HTTPException(404, "unknown card") from error
        finally:
            store.close()

    @app.get("/api/labels")
    def known_labels() -> dict[str, object]:
        store = open_store()
        try:
            return {"known": labels.known_labels(store)}
        finally:
            store.close()

    @app.put("/api/cards/{card_id}/labels")
    def card_labels(card_id: str, body: LabelsBody) -> dict[str, object]:
        """The Owner's archetype labels of a card. Never an input of a tier or the index."""
        store = open_store()
        try:
            with cache.write(store, _with_catalog(_MARKS, [card_id])):
                found = labels.set_card_labels(store, card_id, body.labels)
            return {"card_id": card_id, "labels": found}
        except KeyError as error:
            raise HTTPException(404, "unknown card") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.put("/api/decks/{deck_id}/labels")
    def deck_labels(deck_id: str, body: LabelsBody) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                found = labels.set_deck_labels(store, deck_id, body.labels)
            return {"deck_id": deck_id, "labels": found}
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/allocation")
    def allocation_route() -> dict[str, object]:
        """Per card: copies bound by saved decks, overbooking and storage locations (#1419).
        Display only; nothing is locked."""
        store = open_store()
        try:
            return allocation.allocation(store)
        finally:
            store.close()

    @app.get("/api/decks")
    def decks() -> list[dict[str, object]]:
        store = open_store()
        try:
            return builder.list_decks(store)
        finally:
            store.close()

    @app.post("/api/decks")
    def new_deck(body: DeckBody) -> dict[str, object]:
        store = open_store()
        try:
            base = _SLUG.sub("-", body.name.casefold()).strip("-") or "deck"
            deck_id = base
            number = 2
            while store.connection.execute(
                "SELECT 1 FROM deck WHERE deck_id = ?", (deck_id,)
            ).fetchone():
                deck_id = f"{base}-{number}"
                number += 1
            cards = [RevisionCard(card_id, 1, "commander") for card_id in body.commander_card_ids]
            with cache.write(store, _with_catalog(_DECKS, body.commander_card_ids)):
                # the free id was read above; a parallel request may have taken it since
                revision_id = create_revision(
                    store, deck_id=deck_id, name=body.name, cards=cards, expected_parent=None
                )
            return {"deck_id": deck_id, "revision_id": revision_id}
        except StaleParent as error:
            raise HTTPException(
                409, "Das Deck wurde gleichzeitig angelegt; bitte erneut anlegen."
            ) from error
        except sqlite3.OperationalError as error:
            if _store_busy(error):
                raise HTTPException(503, STORE_BUSY_MESSAGE) from error
            raise
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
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
            return builder.history(store, deck_id)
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

    @app.post("/api/decks/{deck_id}/branches/{branch:path}/draft/card")
    def change_draft_card(
        deck_id: str,
        body: DraftCardBody,
        branch: str = PathParam(min_length=1, max_length=60),
    ) -> dict[str, object]:
        """One copy of a card into the working list of a variant, or out of it (the tier
        list's "ins Deck"). Writes a draft, never a saved state."""
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                return builder.change_draft_card(store, deck_id, branch, body.card_id, body.delta)
        except KeyError as error:
            raise HTTPException(404, "unknown deck, variant or card") from error
        except builder.DraftChangeRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/branches/{branch:path}/spread")
    def deck_spread_route(
        deck_id: str, branch: str = PathParam(min_length=1, max_length=60)
    ) -> dict[str, object]:
        """The working list of a variant with pictures and facts, for the table page."""
        store = open_store()
        try:
            return deck_spread.deck_spread(store, deck_id, branch)
        except KeyError as error:
            raise HTTPException(404, "unknown deck or variant") from error
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/branches/{branch:path}/spread/candidates")
    def deck_spread_candidates_route(
        deck_id: str,
        branch: str = PathParam(min_length=1, max_length=60),
        q: str = Query(default="", max_length=120),
        group: str | None = Query(default=None, max_length=20),
        mana_value: int | None = Query(default=None, ge=0, le=deck_spread.CURVE_TOP),
        limit: int = Query(default=60, ge=1, le=deck_spread.MAX_CANDIDATES),
    ) -> dict[str, object]:
        """Free collection cards the variant may take, in name order (no recommendation)."""
        store = open_store()
        try:
            return deck_spread.spread_candidates(
                store, deck_id, branch, query=q, group=group, mana_value=mana_value, limit=limit
            )
        except KeyError as error:
            raise HTTPException(404, "unknown deck or variant") from error
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/branches/{branch:path}/draft")
    def get_draft(
        deck_id: str, branch: str = PathParam(min_length=1, max_length=60)
    ) -> dict[str, object]:
        store = open_store()
        try:
            return {"draft": builder.read_draft(store, deck_id, branch)}
        finally:
            store.close()

    @app.put("/api/decks/{deck_id}/branches/{branch:path}/draft")
    def put_draft(
        deck_id: str,
        body: DraftBody,
        branch: str = PathParam(min_length=1, max_length=60),
    ) -> dict[str, object]:
        store = open_store()
        try:
            if not store.connection.execute(
                "SELECT 1 FROM deck WHERE deck_id = ?", (deck_id,)
            ).fetchone():
                raise HTTPException(404, "unknown deck")
            with cache.write(store, _DECKS):
                updated_at = builder.write_draft(
                    store,
                    deck_id,
                    branch,
                    _cards(body.cards),
                    body.base_revision_id,
                    expected_updated_at=body.expected_updated_at,
                    expected_base_revision_id=body.expected_base_revision_id,
                    check_conflict=body.check_conflict,
                )
            return {"saved": True, "updated_at": updated_at}
        except builder.DraftConflict as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.delete("/api/decks/{deck_id}/branches/{branch:path}/draft")
    def delete_draft(
        deck_id: str,
        branch: str = PathParam(min_length=1, max_length=60),
        expected_updated_at: str | None = None,
    ) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                builder.drop_draft(
                    store,
                    deck_id,
                    branch,
                    expected_updated_at=expected_updated_at,
                )
            return {"dropped": True}
        except builder.DraftConflict as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/decks/{deck_id}/revisions")
    def save_revision(deck_id: str, body: RevisionBody) -> dict[str, object]:
        store = open_store()
        try:
            deck = store.connection.execute(
                "SELECT name FROM deck WHERE deck_id = ?", (deck_id,)
            ).fetchone()
            if deck is None:
                raise HTTPException(404, "unknown deck")
            with cache.write(store, _with_catalog(_DECKS, [card.card_id for card in body.cards])):
                # head check, draft-stamp check and draft deletion share the save's write
                # transaction (#2312): no draft is dropped after the commit any more
                revision_id, draft_status = create_revision_with_draft(
                    store,
                    deck_id=deck_id,
                    name=str(deck["name"]),
                    cards=_cards(body.cards),
                    parent_revision_id=body.parent_revision_id,
                    note=body.note,
                    branch=body.branch,
                    expected_parent=(
                        body.expected_parent
                        if "expected_parent" in body.model_fields_set
                        else UNCHECKED
                    ),
                    expected_draft_updated_at=(
                        body.expected_draft_updated_at
                        if "expected_draft_updated_at" in body.model_fields_set
                        else UNCHECKED
                    ),
                )
            answer: dict[str, object] = {
                "revision_id": revision_id,
                "draft_status": draft_status,
            }
            if draft_status == "preserved":
                answer["draft_dropped"] = False
                answer["hinweis"] = DRAFT_KEPT_MESSAGE
            if "expected_parent" not in body.model_fields_set:
                # old client: saved unchecked as before; the answer says so (#1727)
                answer["expected_parent_missing"] = True
            if "expected_draft_updated_at" not in body.model_fields_set and not (
                "expected_parent" in body.model_fields_set and body.expected_parent is None
            ):
                # old client: no draft was deleted for it; the answer says so (#2312). A new
                # variant (explicit ``expected_parent: null``) names no target-branch draft.
                answer["expected_draft_updated_at_missing"] = True
            return answer
        except (StaleParent, StaleDraft) as error:
            raise HTTPException(409, str(error)) from error
        except sqlite3.OperationalError as error:
            if _store_busy(error):
                raise HTTPException(503, STORE_BUSY_MESSAGE) from error
            raise
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/modules")
    def get_deck_modules(deck_id: str) -> dict[str, object]:
        store = open_store()
        try:
            return {
                "schema": deck_modules.DECK_MODULES_SCHEMA,
                "deck_id": deck_id,
                "modules": deck_modules.list_modules(store, deck_id),
            }
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        finally:
            store.close()

    @app.post("/api/decks/{deck_id}/modules")
    def save_deck_module(deck_id: str, body: ModuleSaveBody) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                saved = deck_modules.save_module(
                    store,
                    deck_id=deck_id,
                    name=body.name,
                    role=body.role,
                    cards=_cards(body.cards),
                    module_id=body.module_id,
                    sort_order=body.sort_order,
                )
            return {"module": saved}
        except KeyError as error:
            raise HTTPException(404, "unknown deck or module") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.delete("/api/decks/{deck_id}/modules/{module_id}")
    def remove_deck_module(deck_id: str, module_id: str) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                deck_modules.delete_module(store, deck_id, module_id)
            return {"deleted": True, "module_id": module_id}
        except KeyError as error:
            raise HTTPException(404, "unknown deck or module") from error
        finally:
            store.close()

    @app.post("/api/decks/{deck_id}/modules/seed")
    def seed_deck_modules(deck_id: str, body: ModuleSeedBody) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                created = deck_modules.seed_modules_from_cards(
                    store,
                    deck_id=deck_id,
                    cards=_cards(body.cards),
                    core_card_ids=body.core_card_ids,
                    core_name=body.core_name,
                    package_name=body.package_name,
                )
            return {"modules": created}
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/decks/{deck_id}/modules/compile")
    def compile_deck_modules(deck_id: str, body: ModuleCompileBody) -> dict[str, object]:
        store = open_store()
        try:
            # the module cards are read inside: a ``scryfall:`` card among them may add its
            # catalog entry (IMPORT); declared always, only what is seen written is raised
            with cache.write(store, _DECKS | _CATALOG):
                return deck_modules.compile_modules(
                    store,
                    deck_id,
                    body.module_ids,
                    owned_only=body.owned_only,
                    save=body.save,
                    branch=body.branch,
                    note=body.note,
                    expected_parent=(
                        body.expected_parent
                        if "expected_parent" in body.model_fields_set
                        else UNCHECKED
                    ),
                )
        except StaleParent as error:
            raise HTTPException(409, str(error)) from error
        except sqlite3.OperationalError as error:
            if _store_busy(error):
                raise HTTPException(503, STORE_BUSY_MESSAGE) from error
            raise
        except KeyError as error:
            raise HTTPException(404, "unknown deck or module") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/decks/{deck_id}/primer")
    def read_primer(deck_id: str) -> dict[str, object]:
        store = open_store()
        try:
            return get_deck_primer(store, deck_id)
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        finally:
            store.close()

    @app.put("/api/decks/{deck_id}/primer")
    def write_primer(deck_id: str, body: PrimerBody) -> dict[str, object]:
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                return set_deck_primer(store, deck_id, body.content)
        except KeyError as error:
            raise HTTPException(404, "unknown deck") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/revisions/{revision_id}")
    def revision(revision_id: str, owned_only: bool = True) -> dict[str, object]:
        store = open_store()
        try:
            rows = revision_rows(store, revision_id)
            note = store.connection.execute(
                "SELECT note FROM deck_revision WHERE revision_id = ?", (revision_id,)
            ).fetchone()
            return {
                "revision_id": revision_id,
                "note": "" if note is None else str(note["note"] or ""),
                "cards": [
                    {"card_id": r["card_id"], "quantity": r["quantity"], "zone": r["zone"]}
                    for r in rows
                ],
                "issues": [asdict(i) for i in validate_rows(rows, owned_only=owned_only)],
                "shape": builder.deck_shape(rows),
                "roles": builder.deck_roles(
                    store, [RevisionCard(r["card_id"], r["quantity"], r["zone"]) for r in rows]
                ),
                "combos": combos.deck_combos(store, rows),
            }
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.get("/api/revisions/{revision_id}/export")
    def export(revision_id: str, format: str = "txt", include_primer: bool = False) -> Response:
        if format not in {"txt", "json", *EXPORT_TEXT_FORMATS}:
            raise HTTPException(422, "unknown export format")
        store = open_store()
        try:
            if format == "json":
                return JSONResponse(lab_snapshot(store, revision_id))
            rows = revision_rows(store, revision_id)
            primer_text = ""
            if include_primer:
                rev_row = store.connection.execute(
                    "SELECT deck_id FROM deck_revision WHERE revision_id = ?",
                    (revision_id,),
                ).fetchone()
                if rev_row is not None:
                    primer_text = str(get_deck_primer(store, str(rev_row["deck_id"]))["content"])
            if format in EXPORT_TEXT_FORMATS:
                return PlainTextResponse(export_text(rows, format, primer=primer_text))
            header = format_primer_comments(primer_text)
            lines = [*header, *(f"{row['quantity']} {row['engine_name']}" for row in rows)]
            return PlainTextResponse("\n".join(lines) + "\n")
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.get("/api/revisions/{revision_id}/dossier")
    def export_dossier(
        revision_id: str,
        base_revision_id: str | None = Query(default=None, max_length=200),
    ) -> Response:
        """Printable Markdown deck dossier with shape, role counts, card list, and revision changelog (#1404)."""
        store = open_store()
        try:
            md = export_deck_dossier(store, revision_id, base_revision_id=base_revision_id)
            return PlainTextResponse(md, media_type="text/markdown;charset=utf-8")
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.post("/api/check")
    def check(body: ListBody) -> dict[str, object]:
        store = open_store()
        try:
            rows = list_rows(store, _cards(body.cards))
            return {
                "issues": [asdict(i) for i in validate_rows(rows, owned_only=body.owned_only)],
                "shape": builder.deck_shape(rows),
                "roles": builder.deck_roles(store, _cards(body.cards)),
                "combos": combos.deck_combos(store, rows),
            }
        finally:
            store.close()

    @app.post("/api/deck-facts")
    def deck_facts_route(body: ListBody) -> dict[str, object]:
        """Bracket check and data gaps of a deck list: counts with names and origin, no
        verdict (#1404 options 1 and 10)."""
        store = open_store()
        try:
            return deck_facts.deck_facts(store, list_rows(store, _cards(body.cards)))
        finally:
            store.close()

    @app.post("/api/tokens")
    def tokens_route(body: ListBody) -> dict[str, object]:
        """Local Scryfall-derived token overview for a deck list (#1450): created tokens with
        creating cards, explicit denominators, and UNKNOWN list for unresolved creators."""
        store = open_store()
        try:
            return tokens.deck_tokens(store, _cards(body.cards))
        finally:
            store.close()

    @app.get("/api/revisions/{revision_id}/tokens")
    def revision_tokens_route(revision_id: str) -> dict[str, object]:
        """Local Scryfall-derived token overview for a stored deck revision (#1450)."""
        store = open_store()
        try:
            return tokens.revision_tokens(store, revision_id)
        except KeyError as error:
            raise HTTPException(404, "unknown revision") from error
        finally:
            store.close()

    @app.post("/api/build-list")
    def build_list_route(body: BuildListBody) -> dict[str, object]:
        """The deck's cards grouped by storage location, with the copies no known location
        covers as "Standort unbekannt" (#1404). Facts only; marks are not read."""
        store = open_store()
        try:
            cards = _cards(body.cards)
            rows = list_rows(store, cards)
            known = {str(row["card_id"]) for row in rows}
            missing = sorted({card.card_id for card in cards} - known)
            if missing:
                raise HTTPException(404, f"unknown card: {missing[0]}")
            return build_list.build_list(
                store,
                rows,
                expected_total=sum(card.quantity for card in cards),
                deck_id=body.deck_id,
            )
        except build_list.BuildListError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/deck-evidence")
    def deck_evidence_route(body: DeckEvidenceBody) -> dict[str, object]:
        """Evidence per deck card (#1404): counted values per source with n/N and the group
        named, unknown never 0, no sum, no score. Marks are not read."""
        store = open_store()
        try:
            cards = _cards(body.cards)
            rows = list_rows(store, cards)
            known = {str(row["card_id"]) for row in rows}
            missing = sorted({card.card_id for card in cards} - known)
            if missing:
                raise HTTPException(404, f"unknown card: {missing[0]}")
            return deck_evidence.deck_evidence(store, rows, cohort=body.cohort)
        except deck_evidence.DeckEvidenceError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/castability")
    def castability_route(body: ListBody) -> dict[str, object]:
        """Colour castability conditioned on land drops (Karsten) and the opening hand
        figure of a deck list (#1415, #1404 option 2), plus the starting-hand chance per role
        (``hand_roles``). A description, no land count advice."""
        store = open_store()
        try:
            rows = [dict(row) for row in list_rows(store, _cards(body.cards))]
            ids = [str(row["card_id"]) for row in rows]
            role_map = builder.card_roles_by_id(store.connection, ids)
            result = {
                **castability.deck_castability(rows),
                "hand_roles": castability.hand_roles(rows, role_map),
            }
            result["zahlen"] = number_contract.castability_zahlen(result)
            return result
        finally:
            store.close()

    @app.post("/api/sample-hand")
    def sample_hand_route(body: SampleHandBody) -> dict[str, object]:
        """Deterministic seeded 7-card sample opening hand and London Mulligan simulator (#1404)."""
        store = open_store()
        try:
            rows = [dict(row) for row in list_rows(store, _cards(body.cards))]
            return castability.draw_sample_hand(
                rows,
                seed=body.seed,
                mulligans=body.mulligans,
                draw_steps=body.draw_steps,
                bottom_indices=body.bottom_indices,
            )
        finally:
            store.close()

    @app.post("/api/land-advisor")
    def land_advisor_route(body: LandAdvisorBody) -> dict[str, object]:
        """Land count and coloured sources against the coloured symbols, with the figures of
        the commander's source-deck groups and free pool land candidates. An observation, no
        recommendation."""
        store = open_store()
        try:
            cards = _cards(body.cards)
            rows = list_rows(store, cards)
            commanders = [str(row["oracle_name"]) for row in rows if row["zone"] == "commander"]
            return {
                "deck": land_advisor.deck_profile(rows),
                "groups": land_advisor.source_deck_groups(store, commanders),
                "small_group": land_advisor.SMALL_GROUP,
                "land_candidates": land_advisor.land_candidates(
                    store,
                    commanders,
                    cards,
                    cohort=body.cohort,
                    min_share=body.min_share,
                    include_unowned=bool(body.include_unowned or not body.owned_only),
                ),
                "land_cycles": land_advisor.land_cycles_summary(store, rows),
            }
        finally:
            store.close()

    @app.post("/api/swap")
    def swap_route(body: SwapBody) -> dict[str, object]:
        """Role-matched swap candidates (`mode="replace"` or `mode="cut"`) in the builder."""
        store = open_store()
        try:
            return swap.swap_candidates(
                store,
                commander=body.commander,
                deck_card_ids=body.deck_card_ids,
                card_id=body.card_id,
                mode=body.mode,
                cohort=body.cohort,
                universe=body.universe,
                exclude_marked=body.exclude_marked,
                sort_by=body.sort_by,
                deck_id=body.deck_id,
                branch=body.branch,
                include_unowned=body.include_unowned,
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown card or commander: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    def _require_studio(request: Request) -> None:
        if request.headers.get("x-studio") != "1":
            raise HTTPException(403, "missing request marker")

    @app.get("/api/tam/discovery", response_model=None)
    def tam_discovery_route(
        request: Request,
        deck_id: str = Query(min_length=1, max_length=200),
        branch: str = Query(min_length=1, max_length=120),
        revision_id: str = Query(min_length=1, max_length=200),
        draft_stamp: str = Query(max_length=32),
        group: tam_discovery.Group = "planeswalkers",
        facet: tam_discovery.Facet = "all",
        query: str = Query(default="", max_length=tam_discovery.MAX_QUERY),
        owned: bool = False,
        offset: int = Query(default=0, ge=0),
        sort: tam_discovery.Sort = "name_asc",
        oracle_id: str | None = Query(default=None, min_length=36, max_length=36),
    ) -> tam_discovery.Listing | tam_discovery.Detail:
        """Local Discovery over the same current saved and draft-confirmed Tam variant."""
        _require_studio(request)
        scope = {"deck_id", "branch", "revision_id", "draft_stamp"}
        keys = set(request.query_params)
        accepted = (
            scope | {"oracle_id"}
            if oracle_id is not None
            else scope | {"group", "facet", "query", "owned", "offset", "sort"}
        )
        if len(keys) != len(request.query_params.multi_items()) or not keys <= accepted:
            raise HTTPException(422, "invalid_discovery_query")
        try:
            return tam_discovery.read(
                data_folder,
                VariantView(deck_id, branch, revision_id, draft_stamp),
                authorize=tam_shortlist_store.discovery_authority,
                group=group,
                facet=facet,
                query=query,
                owned=owned,
                offset=offset,
                sort=sort,
                oracle_id=oracle_id,
                guide_loader=tam_guides.load_notes,
                tip_loader=tam_guides.load_tips,
            )
        except tam_finder_evidence.ScopeError as error:
            raise HTTPException(403, "TAM Discovery is not available for this variant") from error
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error
        except ValueError as error:
            raise HTTPException(422, "invalid_discovery_query") from error

    @app.get("/api/tam/planeswalker-abilities")
    def tam_ability_route(
        commander: list[str] = Query(min_length=1, max_length=2),
        q: str = Query(default="", max_length=120),
        prefix: tam_abilities.Prefix = "",
        offset: int = Query(default=0, ge=0, le=tam_abilities.MAX_OFFSET),
    ) -> tam_abilities.Answer:
        """Page of printed abilities, inspecting only the local public Oracle catalog."""
        if commander != [TAM_COMMANDER_NAME]:
            raise HTTPException(403, "this finder is for Tam, the Possibility only")
        return tam_abilities.search(data_folder, q, prefix, offset)

    @app.get("/api/tam/planeswalker-evidence")
    def tam_ability_evidence_route(
        request: Request,
        deck_id: str = Query(min_length=1, max_length=200),
        branch: str = Query(min_length=1, max_length=120),
        revision_id: str = Query(min_length=1, max_length=200),
        oracle_id: str = Query(min_length=1, max_length=128),
        draft_stamp: str = Query(default="", max_length=100),
    ) -> tam_finder_evidence.Evidence:
        """Local evidence for a Finder card and the same confirmed saved TAM variant."""
        if request.headers.get("x-studio") != "1":
            raise HTTPException(403, "missing request marker")
        try:
            return tam_finder_evidence.read(
                data_folder,
                VariantView(deck_id, branch, revision_id, draft_stamp),
                oracle_id,
                authorize=tam_shortlist_store.discovery_authority,
                project=tam_discovery.project_evidence,
            )
        except tam_finder_evidence.ScopeError as error:
            raise HTTPException(
                403, "TAM Finder evidence is not available for this variant"
            ) from error
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error

    @app.get("/api/tam/shortlist", response_model=None)
    def tam_shortlist_view_route(
        request: Request,
        deck_id: str = Query(min_length=1, max_length=200),
        branch: str = Query(min_length=1, max_length=120),
        revision_id: str = Query(min_length=1, max_length=200),
        draft_stamp: str = Query(max_length=32),
        oracle_id: str | None = Query(default=None, min_length=36, max_length=36),
        after: str = Query(default="", max_length=36),
        selection: Literal["detail", "budget"] | None = Query(default=None),
    ) -> tam_shortlist_store.ShortlistMarks | tam_shortlist_store.ShortlistPage | dict[str, object]:
        """Local current-variant read; only an explicit local purchase check may read prices."""
        if request.headers.get("x-studio") != "1":
            raise HTTPException(403, "missing request marker")
        if oracle_id is not None and after:
            raise HTTPException(422, "invalid_card")
        scope = VariantView(deck_id, branch, revision_id, draft_stamp)
        if selection in ("detail", "budget"):
            fields = {"deck_id", "branch", "revision_id", "draft_stamp", "oracle_id", "selection"}
            if (
                oracle_id is None
                or len(request.query_params.multi_items()) != len(fields)
                or set(request.query_params) != fields
            ):
                raise HTTPException(422, "invalid_selection")
            try:
                with tam_shortlist_store.read_selected_marks(
                    data_folder, expected=scope, oracle_id=oracle_id
                ) as (db, marks):
                    identity = marks.card.oracle_id
                    local = (
                        request.client is not None and request.client.host in _LOCAL_PRICE_CLIENTS
                    )
                    ownership = tam_finder_evidence._ownership(db, identity) if local else "unknown"
                    eligible = (
                        ownership == "not_owned"
                        and tam_shortlist_store.permits_selected_purchase(db, identity)
                    )
                    peer_id = tam_prices.budget_peer_id(identity) if eligible else None
                    peer = None
                    if peer_id is not None:
                        try:
                            peer = tam_shortlist_store._confirmed_card(
                                db, peer_id, include_catalog=False
                            )
                        except ShortlistRefused as error:
                            if error.code != "card_unavailable":
                                raise
                    if selection == "budget":
                        if peer is None:
                            return {"oracle_id": identity, "alternative": None}
                        alternative = tam_prices.selected_finder_alternative(
                            db,
                            oracle_id,
                            authorized_oracle_id=identity,
                            scope=scope,
                            ownership=ownership,
                            confirmed_peer_id=peer.oracle_id,
                            peer_ownership=tam_finder_evidence._ownership(db, peer.oracle_id),
                            directory=data_folder,
                        )
                        return {
                            "oracle_id": identity,
                            "alternative": (
                                {**alternative, "name": peer.name}
                                if alternative is not None
                                else None
                            ),
                        }
                    collection_guide = (
                        tam_prices.selected_collection_trend(db, identity)
                        if local and ownership == "owned"
                        else None
                    )
                    return {
                        "card": marks.card,
                        "states": marks.states,
                        "purchase_eligible": eligible,
                        "budget_available": peer is not None,
                        **({"collection_guide": collection_guide} if collection_guide else {}),
                        "guide": (
                            tam_prices.selected_finder_price(
                                db,
                                oracle_id,
                                authorized_oracle_id=identity,
                                ownership=ownership,
                                directory=data_folder,
                            )
                            if eligible
                            else None
                        ),
                    }
            except ShortlistRefused as error:
                raise _shortlist_error(error) from error
        store = open_store()
        try:
            if oracle_id is not None:
                return tam_shortlist_store.get_marks(store, expected=scope, oracle_id=oracle_id)
            return tam_shortlist_store.list_marks(store, expected=scope, after=after)
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error
        finally:
            store.close()

    @app.get("/api/tam/draft-roles", response_model=None)
    def tam_draft_roles_route(
        request: Request,
        deck_id: str = Query(min_length=1, max_length=200),
        branch: str = Query(min_length=1, max_length=120),
        revision_id: str = Query(min_length=1, max_length=200),
        draft_stamp: str = Query(max_length=32),
    ) -> dict[str, object]:
        """Aggregate verified TAM roles from one existing, read-only local snapshot."""
        if request.headers.get("x-studio") != "1":
            raise HTTPException(403, "missing request marker")
        fields = {"deck_id", "branch", "revision_id", "draft_stamp"}
        if set(request.query_params) != fields or len(request.query_params.multi_items()) != len(
            fields
        ):
            raise HTTPException(422, "invalid_scope")
        scope = VariantView(deck_id, branch, revision_id, draft_stamp)
        try:
            result = tam_draft_roles.read_local(data_folder, scope)
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error
        return {
            "scope": scope,
            "basis": "working_draft" if draft_stamp else "saved_revision",
            "main_copies": result.main_copies,
            "role_overlap_copies": result.role_overlap_copies,
            "roles": [
                {
                    "role": row.role,
                    "direct": row.direct,
                    "conditional": row.conditional,
                    "assessed_absent": row.assessed_absent,
                    "unassessed": row.unassessed,
                }
                for row in result.roles
            ],
            "walker_subtypes": {
                "fixed": result.fixed_walker_subtypes,
                "face_dependent": result.face_dependent_walker_subtypes,
            },
        }

    @app.get("/api/tam/reference", response_model=None)
    def tam_reference_route(
        request: Request,
        deck_id: str = Query(min_length=1, max_length=200),
        branch: str = Query(min_length=1, max_length=120),
        revision_id: str = Query(min_length=1, max_length=200),
        draft_stamp: str = Query(max_length=32),
    ) -> tam_reference_admission.ReferenceView:
        """One attested reference against the current read-only TAM list."""
        _require_studio(request)
        fields = {"deck_id", "branch", "revision_id", "draft_stamp"}
        if set(request.query_params) != fields or len(request.query_params.multi_items()) != len(
            fields
        ):
            raise HTTPException(422, "invalid_scope")
        try:
            return tam_reference_admission.read_local(
                data_folder, VariantView(deck_id, branch, revision_id, draft_stamp)
            )
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error
        except tam_reference_admission.ReferenceRefused as error:
            raise HTTPException(503, error.args[0]) from error

    @app.post("/api/chulane-diagnostics")
    def chulane_diagnostics_route(body: ChulaneDiagnosticsBody) -> dict[str, object]:
        """Whole-deck Chulane diagnostics of one exact revision or stamped draft
        (Refs #2310): read-only, coverage first, unknown is null. The scope is
        echoed in full; stale scopes are refused, never silently re-read."""
        try:
            return chulane_diagnostics.diagnose(
                data_folder,
                body.request(),
                body.compare.request() if body.compare is not None else None,
            )
        except chulane_diagnostics.DiagnosticsRefused as error:
            status = {
                "unknown_scope": 404,
                "stale_scope": 409,
                "store_unavailable": 503,
                "commander_mismatch": 422,
            }[error.code]
            raise HTTPException(status, error.code) from error
        except ValueError as error:
            raise HTTPException(422, "invalid_scope") from error

    @app.get("/api/tam/protection", response_model=None)
    def tam_protection_route(
        request: Request,
        deck_id: str = Query(min_length=1, max_length=200),
        branch: str = Query(min_length=1, max_length=120),
        revision_id: str = Query(min_length=1, max_length=200),
        draft_stamp: str = Query(max_length=32),
    ) -> tam_protection.Answer:
        """Documented protection/recovery mechanisms in the scoped TAM draft (read-only)."""
        if request.headers.get("x-studio") != "1":
            raise HTTPException(403, "missing request marker")
        fields = {"deck_id", "branch", "revision_id", "draft_stamp"}
        if set(request.query_params) != fields or len(request.query_params.multi_items()) != len(
            fields
        ):
            raise HTTPException(422, "invalid_scope")
        scope = VariantView(deck_id, branch, revision_id, draft_stamp)
        try:
            return tam_protection.read_local(data_folder, scope)
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error

    @app.put("/api/tam/shortlist")
    def tam_shortlist_write_route(body: TamShortlistBody) -> tam_shortlist_store.MarkerState:
        """One explicit private marker assignment, never an update to a deck or draft."""
        scope = VariantView(body.deck_id, body.branch, body.revision_id, body.draft_stamp)
        store = open_store()
        try:
            return tam_shortlist_store.set_marker(
                store,
                expected=scope,
                oracle_id=body.oracle_id,
                marker=body.marker,
                enabled=body.enabled,
                expected_generation=body.expected_generation,
            )
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error
        finally:
            store.close()

    @app.post("/api/tam/shortlist/draft")
    def add_tam_shortlist_to_draft(body: TamShortlistCardBody) -> dict[str, object]:
        """One selected Oracle card, without touching shortlist markers or revisions."""
        scope = VariantView(body.deck_id, body.branch, body.revision_id, body.draft_stamp)
        store = open_store()
        try:
            with cache.write(store, _DECKS):
                return builder.add_shortlisted_card(store, scope, body.oracle_id)
        except ShortlistRefused as error:
            raise _shortlist_error(error) from error
        except builder.DraftChangeRefused as error:
            raise HTTPException(409, str(error)) from error
        finally:
            store.close()

    @app.post("/api/tam/zukauf-richtwerte")
    def tam_purchase_route(body: TamPurchaseBody) -> dict[str, object]:
        """Guide values (Richtwerte) of the TAM purchase list (#1637, register entry "Preise für
        TAM"): only for the commander TAM and only for cards not owned, from the local Scryfall
        bulk snapshot, the Cardmarket price guide and the Owner's entered Cardmarket prices, each
        with source and date; a card without a value is unknown. The commander is
        the one stored for the deck: the saved revision of the variant and, when there is one, its
        draft must both have TAM as their one commander, else 403 (404 without a saved revision);
        only cards of that deck are answered. No other route uses this purchase-list projection."""
        store = open_store()
        try:
            return tam_prices.purchase_guide_values(
                store, body.deck_id, body.branch, body.card_ids, commander=body.commander
            )
        except tam_prices.NotTamError as error:
            raise HTTPException(403, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, f"unknown deck or variant: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/tam/cardmarket-eintrag")
    def tam_cardmarket_entry_route(body: TamCardmarketEntryBody) -> dict[str, object]:
        """Store the Cardmarket price the Owner read (with his filters) and entered for one card
        of the TAM purchase list (#1637, register entry "Preise für TAM"): same gate as the
        guide-value route (stored commander TAM, card of the working list, not owned), else
        403/404/422. Nothing is requested from Cardmarket."""
        store = open_store()
        try:
            return tam_prices.save_cardmarket_price(
                store, body.deck_id, body.branch, body.card_id, body.eur_text,
                price_date=body.entered_on, filters=body.filter_code, commander=body.commander,
            )  # fmt: skip
        except tam_prices.NotTamError as error:
            raise HTTPException(403, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, f"unknown deck or variant: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/chulane/zukauf-richtwerte")
    def chulane_purchase_route(body: TamPurchaseBody) -> dict[str, object]:
        """Budget-capped guide values for the Chulane purchase list: creatures <= 5.00 EUR,
        all other card types <= 2.00 EUR. Same stored-commander gate as the TAM route (both
        saved revision and draft must have strictly Chulane as their sole commander, else 403;
        404 without a saved revision). Owned cards return status='owned' with no price; stale
        or missing prices stay unknown and never count as free."""
        store = open_store()
        try:
            return tam_prices.chulane_purchase_guide_values(
                store, body.deck_id, body.branch, body.card_ids, commander=body.commander
            )
        except tam_prices.NotChulaneError as error:
            raise HTTPException(403, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, f"unknown deck or variant: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/packages")
    def packages_route(body: PlanPackagesBody) -> dict[str, object]:
        """Synergistic corpus lift packages and Spellbook shell packages touched by the deck (#1404 op. 7)."""
        store = open_store()
        try:
            commanders = packages._parse_commander_arg(body.commander)
            return packages.deck_packages(store, commanders, _cards(body.cards), cohort=body.cohort)
        except KeyError as error:
            raise HTTPException(404, f"unknown card or commander: {error}") from error
        finally:
            store.close()

    @app.post("/api/build-plan")
    def build_plan_route(body: PlanPackagesBody) -> dict[str, object]:
        """Guided 6-step deck-building plan against cohort reference spans + role coverage (#1404 op. 5, #1413)."""
        store = open_store()
        try:
            commanders = packages._parse_commander_arg(body.commander)
            return packages.build_plan(store, commanders, _cards(body.cards), cohort=body.cohort)
        except KeyError as error:
            raise HTTPException(404, f"unknown card or commander: {error}") from error
        finally:
            store.close()

    @app.post("/api/upgrade-path")
    def upgrade_path_route(body: PlanPackagesBody) -> dict[str, object]:
        """Descriptive role-matched upgrade path against source-deck inclusion shares (B-2)."""
        store = open_store()
        try:
            commanders = packages._parse_commander_arg(body.commander)
            return packages.upgrade_path(store, commanders, _cards(body.cards), cohort=body.cohort)
        except KeyError as error:
            raise HTTPException(404, f"unknown card or commander: {error}") from error
        finally:
            store.close()

    @app.post("/api/recommendations")
    def recommendations_route(body: RecommendationsBody) -> dict[str, object]:
        """Researched cards per playstyle against the deck list (#2630): proposals from stored
        guides and deck data, in file order. No score, no ranking, no price, no game result."""
        store = open_store()
        try:
            return playstyles.recommendations(
                store,
                body.commander,
                _cards(body.cards),
                order={
                    "locked": body.locked,
                    "rejected": body.rejected,
                    "deferred": body.deferred,
                    "role_minimums": body.role_minimums,
                    "cohort": body.cohort,
                },
                players=body.players,
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown card or commander: {error}") from error
        except playstyle_data.PlaystyleError as error:
            raise HTTPException(500, f"stored research is not usable: {error}") from error
        finally:
            store.close()

    @app.post("/api/deck-doctor")
    def deck_doctor_route(body: DeckDoctorBody) -> dict[str, object]:
        """Descriptive p25/p75 cohort deviation check with free pool remedies (#1404)."""
        store = open_store()
        try:
            commanders = packages._parse_commander_arg(body.commander)
            return packages.deck_doctor_remedies(
                store,
                commanders,
                _cards(body.cards),
                cohort=body.cohort,
                limit=body.limit,
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown card or commander: {error}") from error
        finally:
            store.close()

    @app.post("/api/card-duel")
    def card_duel_route(body: DuelBody) -> dict[str, object]:
        """Two cards side by side: roles, mana value, frequency n/N and observed fit with the
        rest of the deck against the group's baseline (#1404 option 3). Never "better"."""
        store = open_store()
        try:
            commanders = (
                [body.commander] if isinstance(body.commander, str) else list(body.commander)
            )
            return card_duel.card_duel(
                store,
                commanders,
                deck_card_ids=body.deck_card_ids,
                card_a=body.card_a,
                card_b=body.card_b,
                cohort=body.cohort,
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown card: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/decklist-parse")
    def decklist_parse_route(body: DecklistParseBody) -> dict[str, object]:
        """Parse plain decklist text against the commander's legal collection pool (or legal
        public pool when ``include_unowned`` is set)."""
        store = open_store()
        try:
            commanders = (
                [body.commander] if isinstance(body.commander, str) else list(body.commander)
            )
            return parse_decklist_text(
                store, commanders, body.text, include_unowned=body.include_unowned
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown commander: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/similar-decks")
    def similar_decks_get(
        commander: list[str] = Query(min_length=1, max_length=2),
        revision: str | None = Query(default=None, max_length=120),
        deck_id: str | None = Query(default=None, max_length=120),
        branch: str = Query(default="main", min_length=1, max_length=80),
        card_id: list[str] = Query(default=[]),
        cohort: str = Query(default="all", min_length=1, max_length=120),
        n: int = Query(default=20, ge=1, le=100),
        include_unowned: bool = Query(default=False),
    ) -> dict[str, object]:
        """Nearest non-duplicate source decks by Jaccard similarity without basic lands."""
        store = open_store()
        try:
            resolved_ids = similar_decks.resolve_user_deck_cards(
                store,
                revision_id=revision,
                deck_id=deck_id,
                branch=branch,
                card_ids=card_id if card_id else None,
            )
            return similar_decks.find_similar_decks(
                store,
                commander,
                deck_card_ids=resolved_ids,
                cohort=cohort,
                n=n,
                include_unowned=include_unowned,
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown commander: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.post("/api/similar-decks")
    def similar_decks_post(body: SimilarDecksBody) -> dict[str, object]:
        """Nearest non-duplicate source decks by Jaccard similarity for a live draft list."""
        store = open_store()
        try:
            commanders = (
                [body.commander] if isinstance(body.commander, str) else list(body.commander)
            )
            resolved_ids = similar_decks.resolve_user_deck_cards(
                store,
                revision_id=body.revision,
                deck_id=body.deck_id,
                branch=body.branch,
                card_ids=body.deck_card_ids if body.deck_card_ids else None,
            )
            return similar_decks.find_similar_decks(
                store,
                commanders,
                deck_card_ids=resolved_ids,
                cohort=body.cohort,
                n=body.n,
                include_unowned=body.include_unowned,
            )
        except KeyError as error:
            raise HTTPException(404, f"unknown commander: {error}") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get(
        "/api/deck-browser",
    )
    def deck_browser_route(
        commander: str = Query(default="", max_length=200),
        q: str = Query(default="", max_length=200),
        origin: str = Query(default="all", max_length=40),
        cohort: str = Query(default="all", max_length=120),
        label: str = Query(default="", max_length=120),
        must_contain: list[str] = Query(default=[]),
        must_not_contain: list[str] = Query(default=[]),
        include_unowned: bool = Query(default=False),
        limit_decks: int = Query(default=100, ge=1, le=500),
        limit_cards: int = Query(default=60, ge=1, le=300),
    ) -> Response:
        """Read-only Deck-Browser (#1323): filter saved and source decks + card co-occurrence.
        Remembered per store state and parameters (#1563)."""
        store = open_store()
        try:
            return answer_cache.json_answer(
                store,
                "deck_browser",
                (
                    commander,
                    q,
                    origin,
                    cohort,
                    label,
                    tuple(must_contain),
                    tuple(must_not_contain),
                    include_unowned,
                    limit_decks,
                    limit_cards,
                ),
                lambda: similar_decks.browse_decks(
                    store,
                    commander=commander,
                    q=q,
                    origin=origin,
                    cohort=cohort,
                    label=label,
                    must_contain=must_contain,
                    must_not_contain=must_not_contain,
                    include_unowned=include_unowned,
                    limit_decks=limit_decks,
                    limit_cards=limit_cards,
                ),
            )
        finally:
            store.close()

    @app.post("/api/deck-browser/copy")
    def deck_browser_copy_route(body: BrowserDeckCopyBody) -> dict[str, object]:
        """Create a new editable Studio deck copy from a saved or source deck in the browser."""
        store = open_store()
        try:
            with cache.write(store, _DECKS | _CATALOG):
                return similar_decks.copy_browser_deck(store, body.item_id, name=body.name)
        except KeyError as error:
            raise HTTPException(404, f"unknown deck: {error}") from error
        except StaleParent as error:
            raise HTTPException(
                409, "Das Deck wurde gleichzeitig angelegt; bitte erneut kopieren."
            ) from error
        except sqlite3.OperationalError as error:
            if _store_busy(error):
                raise HTTPException(503, STORE_BUSY_MESSAGE) from error
            raise
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            store.close()

    @app.get("/api/deck-browser/{item_id:path}")
    def deck_browser_detail_route(item_id: str) -> dict[str, object]:
        """Read-only card list for a single saved or source deck in the Deck-Browser."""
        store = open_store()
        try:
            return similar_decks.get_browser_deck_detail(store, item_id)
        except KeyError as error:
            raise HTTPException(404, f"unknown deck: {error}") from error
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
                "decks": builder.list_decks(store),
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

    @app.get("/api/ratings/{deck}")
    def rating_board_route(
        request: Request,
        deck: Literal["tam", "chulane"],
        players: int = Query(default=6, ge=4, le=8),
    ) -> Response:
        """The tier list of one commander at one table size, straight from ``data/ratings``."""
        try:
            raw, gz = rating_board.board_json_bytes(
                deck, players, data_folder, mutation_epoch=current_mutation_epoch()
            )
        except (OSError, ValueError, sqlite3.Error) as exc:
            raise HTTPException(503, "Card ratings unavailable.") from exc
        if _accepts_gzip(request.headers.get("accept-encoding", "")):
            return Response(
                content=gz,
                media_type="application/json",
                headers={
                    "Content-Encoding": "gzip",
                    "Vary": "Accept-Encoding",
                    "Cache-Control": "no-store",
                },
            )
        return Response(
            content=raw,
            media_type="application/json",
            headers={"Vary": "Accept-Encoding", "Cache-Control": "no-store"},
        )

    @app.get("/api/ratings/{deck}/owned/{oracle_id}")
    def rating_owned_route(deck: Literal["tam", "chulane"], oracle_id: str) -> Response:
        try:
            item = rating_board.owned_card(deck, oracle_id, data_folder)
        except KeyError as exc:
            raise HTTPException(404, "Card not in the eligible collection.") from exc
        except (OSError, ValueError, sqlite3.Error) as exc:
            raise HTTPException(503, "Local card context unavailable.") from exc
        return JSONResponse(item, headers={"Cache-Control": "no-store"})

    # Decks for playing with friends; the guests' app mounts the same routes without deletion.
    app.include_router(play_deck_router(open_store, games_home, may_delete=True))

    @app.get("/curated_view/index.html", include_in_schema=False)
    @app.get("/curated_view/", include_in_schema=False)
    def comparison() -> Response:
        return Response(
            content=curated_snapshot.comparison_page(),
            media_type="text/html",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/", include_in_schema=False)
    def start_page(request: Request) -> Response:
        """The Studio opens on the table; the address keeps its parameters (``?commander=``)."""
        query = request.url.query
        return RedirectResponse(f"tisch.html?{query}" if query else "tisch.html", status_code=302)

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
