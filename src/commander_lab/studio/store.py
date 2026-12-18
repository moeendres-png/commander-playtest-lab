"""SQLite store of the Studio. It lives in the Owner data folder, never in the Git tree."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from commander_lab.owner_data import owner_data_root

STUDIO_DATA_ENV = "COMMANDER_LAB_STUDIO_DATA"
SCHEMA_VERSION = 22
DATABASE_NAME = "studio.sqlite3"
# The sections a source deck's cards are counted in, everywhere (universe spread, deck-builder
# frequencies, co-occurrence, role counts). The corpus importer stores the main deck as
# "mainboard", the decklist importer as "main"; sideboard, maybeboard and cuts are outside the
# deck that was played and never count.
COUNTED_SECTIONS = ("main", "mainboard", "commander", "companion")


class DataClass(StrEnum):
    """Where a value comes from. Every stored value carries one of these."""

    ORIGINAL_SOURCE = "ORIGINAL_SOURCE"
    NORMALIZED_SOURCE = "NORMALIZED_SOURCE"
    DERIVED_DESCRIPTIVE = "DERIVED_DESCRIPTIVE"
    HEURISTIC_MODEL = "HEURISTIC_MODEL"
    SIMULATED_RESULT = "SIMULATED_RESULT"
    # A game with a human seat played through the page (#1662): its own cohort, never part of a
    # simulation figure, an aggregate or a card evaluation.
    PLAYED_GAME = "PLAYED_GAME"
    UNKNOWN = "UNKNOWN"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source (
    source_id TEXT PRIMARY KEY,
    data_class TEXT NOT NULL,
    title TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    snapshot_date TEXT,
    url TEXT,
    imported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS card (
    card_id TEXT PRIMARY KEY,
    oracle_id TEXT,
    oracle_name TEXT NOT NULL,
    color_identity TEXT NOT NULL,
    mana_cost TEXT,
    mana_value REAL,
    type_line TEXT,
    oracle_text TEXT,
    is_basic_land INTEGER NOT NULL DEFAULT 0,
    commander_legal INTEGER,
    legality_verified_at TEXT,
    identity_evidence TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id)
);
CREATE INDEX IF NOT EXISTS card_name ON card(oracle_name);
CREATE TABLE IF NOT EXISTS inventory (
    card_id TEXT PRIMARY KEY REFERENCES card(card_id),
    observed INTEGER NOT NULL,
    owned_lower_bound INTEGER NOT NULL,
    reserved INTEGER NOT NULL,
    available_lower_bound INTEGER NOT NULL,
    quantity_exact INTEGER NOT NULL,
    lots INTEGER,
    last_verified_at TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id)
);
-- Where the copies of a card lie, as the inventory workbook's lot sheet states it (#1419):
-- summed lower-bound lot quantities per card and location (``exact`` 0 when any lot is only a
-- lower bound, ``unknown_lots`` lots without any quantity), the name from the location sheet.
-- Empty when the workbook carries no lot sheet; never guessed.
CREATE TABLE IF NOT EXISTS card_location (
    card_id TEXT NOT NULL REFERENCES card(card_id),
    location_id TEXT NOT NULL,
    location_name TEXT NOT NULL,
    location_type TEXT,
    quantity INTEGER NOT NULL,
    exact INTEGER NOT NULL,
    unknown_lots INTEGER NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (card_id, location_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS deck (
    deck_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deck_revision (
    revision_id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL REFERENCES deck(deck_id),
    parent_revision_id TEXT REFERENCES deck_revision(revision_id),
    deck_hash TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    source_id TEXT REFERENCES source(source_id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deck_revision_card (
    revision_id TEXT NOT NULL REFERENCES deck_revision(revision_id),
    card_id TEXT NOT NULL REFERENCES card(card_id),
    zone TEXT NOT NULL CHECK (zone IN ('commander', 'main')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (revision_id, card_id, zone)
);
CREATE TABLE IF NOT EXISTS deck_branch (
    deck_id TEXT NOT NULL REFERENCES deck(deck_id),
    branch TEXT NOT NULL,
    revision_id TEXT NOT NULL REFERENCES deck_revision(revision_id),
    PRIMARY KEY (deck_id, branch)
);
CREATE TABLE IF NOT EXISTS corpus_deck (
    deck_id TEXT PRIMARY KEY,
    cohort TEXT NOT NULL,
    url TEXT NOT NULL,
    platform TEXT NOT NULL,
    play_group TEXT NOT NULL,
    deck_date TEXT,
    tags TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    duplicate_of TEXT,
    legality_audit TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id)
);
CREATE TABLE IF NOT EXISTS corpus_deck_card (
    deck_id TEXT NOT NULL REFERENCES corpus_deck(deck_id),
    card_name TEXT NOT NULL,
    oracle_id TEXT,
    quantity INTEGER NOT NULL,
    section TEXT NOT NULL,
    normalization_status TEXT NOT NULL,
    PRIMARY KEY (deck_id, section, card_name)
) WITHOUT ROWID;
-- Covering index for per-card counts; per-deck counts use the WITHOUT ROWID primary key.
CREATE INDEX IF NOT EXISTS corpus_card_cover
    ON corpus_deck_card(card_name, section, quantity, deck_id);
CREATE TABLE IF NOT EXISTS observation (
    observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id TEXT REFERENCES card(card_id),
    card_name TEXT NOT NULL,
    metric TEXT NOT NULL,
    cohort TEXT NOT NULL,
    value REAL,
    numerator INTEGER,
    denominator INTEGER,
    data_class TEXT NOT NULL,
    url TEXT,
    snapshot TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    oracle_id TEXT,
    bracket_reported TEXT,
    role TEXT,
    condition TEXT
);
CREATE INDEX IF NOT EXISTS observation_card ON observation(card_name, metric);
-- Importers replace the rows of one source (DELETE by source_id) before they write them again.
CREATE INDEX IF NOT EXISTS observation_source ON observation(source_id);
CREATE TABLE IF NOT EXISTS scryfall_card (
    oracle_id TEXT PRIMARY KEY,
    scryfall_id TEXT NOT NULL,
    name TEXT NOT NULL,
    front_name TEXT NOT NULL,
    layout TEXT NOT NULL,
    mana_cost TEXT,
    mana_value REAL,
    type_line TEXT,
    oracle_text TEXT,
    color_identity TEXT NOT NULL,
    commander_legality TEXT NOT NULL,
    edhrec_rank INTEGER,
    keywords TEXT NOT NULL,
    produced_mana TEXT NOT NULL,
    power TEXT,
    toughness TEXT,
    game_changer INTEGER,
    released_at TEXT,
    image_front TEXT,
    image_back TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    printing_set TEXT,
    printing_number TEXT,
    printing_basis TEXT
);
CREATE INDEX IF NOT EXISTS scryfall_name ON scryfall_card(name);
CREATE INDEX IF NOT EXISTS scryfall_front_name ON scryfall_card(front_name);
CREATE TABLE IF NOT EXISTS scryfall_card_paper (
    oracle_id TEXT PRIMARY KEY REFERENCES scryfall_card(oracle_id) ON DELETE CASCADE,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    in_paper INTEGER NOT NULL CHECK (in_paper IN (0, 1))
);
-- Optional proof, new imports only. Never infer it from normalized legacy values.
CREATE TABLE IF NOT EXISTS scryfall_card_color_evidence (
    oracle_id TEXT PRIMARY KEY REFERENCES scryfall_card(oracle_id) ON DELETE CASCADE,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    color_identity TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS card_printing (
    card_id TEXT PRIMARY KEY REFERENCES card(card_id),
    set_code TEXT,
    collector_number TEXT,
    lang TEXT,
    finish TEXT,
    copies INTEGER NOT NULL DEFAULT 0,
    distinct_printings INTEGER NOT NULL DEFAULT 0,
    ref_status TEXT NOT NULL DEFAULT 'UNRESOLVED',
    scryfall_id TEXT,
    image_front TEXT,
    image_back TEXT,
    basis TEXT
);
CREATE TABLE IF NOT EXISTS card_mark (
    card_id TEXT PRIMARY KEY REFERENCES card(card_id),
    favorite INTEGER NOT NULL DEFAULT 0,
    excluded INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deck_draft (
    deck_id TEXT NOT NULL REFERENCES deck(deck_id),
    branch TEXT NOT NULL,
    cards TEXT NOT NULL,
    base_revision_id TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (deck_id, branch)
);
CREATE TABLE IF NOT EXISTS deck_module (
    module_id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL REFERENCES deck(deck_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('core', 'package')),
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS deck_module_deck ON deck_module(deck_id, sort_order, module_id);
CREATE TABLE IF NOT EXISTS deck_module_card (
    module_id TEXT NOT NULL REFERENCES deck_module(module_id) ON DELETE CASCADE,
    card_id TEXT NOT NULL REFERENCES card(card_id),
    qty INTEGER NOT NULL CHECK (qty > 0),
    is_commander INTEGER NOT NULL DEFAULT 0 CHECK (is_commander IN (0, 1)),
    PRIMARY KEY (module_id, card_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS deck_primer (
    deck_id TEXT PRIMARY KEY REFERENCES deck(deck_id) ON DELETE CASCADE,
    content TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scryfall_token (
    scryfall_id TEXT PRIMARY KEY,
    oracle_id TEXT,
    name TEXT NOT NULL,
    type_line TEXT NOT NULL DEFAULT '',
    power TEXT,
    toughness TEXT,
    colors TEXT NOT NULL DEFAULT '',
    oracle_text TEXT NOT NULL DEFAULT '',
    image_front TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id)
);
CREATE INDEX IF NOT EXISTS scryfall_token_name ON scryfall_token(name);
CREATE TABLE IF NOT EXISTS scryfall_card_token (
    oracle_id TEXT NOT NULL,
    token_scryfall_id TEXT NOT NULL,
    token_name TEXT NOT NULL,
    token_type_line TEXT NOT NULL DEFAULT '',
    token_uri TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (oracle_id, token_scryfall_id, token_name)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS scryfall_card_token_oracle ON scryfall_card_token(oracle_id);
CREATE TABLE IF NOT EXISTS corpus_cohort (
    cohort TEXT NOT NULL,
    deck_id TEXT NOT NULL REFERENCES corpus_deck(deck_id),
    PRIMARY KEY (cohort, deck_id)
) WITHOUT ROWID;
-- The primary key leads with cohort; the per-deck delete of an import needs deck_id alone.
CREATE INDEX IF NOT EXISTS corpus_cohort_deck ON corpus_cohort(deck_id);
CREATE TABLE IF NOT EXISTS universe_profile (
    profile_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    spec TEXT NOT NULL,
    created_at TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS corpus_deck_part (
    deck_id TEXT PRIMARY KEY REFERENCES corpus_deck(deck_id) DEFERRABLE INITIALLY DEFERRED,
    part_name TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id)
);
CREATE TABLE IF NOT EXISTS commander_binding (
    kind TEXT NOT NULL CHECK (kind IN
        ('corpus_deck', 'observation_cohort', 'simulation_run', 'neutral_source')),
    key TEXT NOT NULL,
    commander_name TEXT NOT NULL,
    basis TEXT NOT NULL,
    PRIMARY KEY (kind, key, commander_name)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS commander_binding_name ON commander_binding(commander_name, kind);
CREATE TABLE IF NOT EXISTS corpus_deck_stat (
    deck_id TEXT PRIMARY KEY REFERENCES corpus_deck(deck_id),
    cards INTEGER NOT NULL,
    resolved INTEGER NOT NULL,
    lands INTEGER NOT NULL,
    creatures INTEGER NOT NULL,
    nonland_mana_value REAL NOT NULL,
    nonland_cards INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS card_role (
    oracle_id TEXT NOT NULL,
    role TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (oracle_id, role)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS card_role_claim (
    oracle_id TEXT NOT NULL,
    role TEXT NOT NULL,
    role_origin TEXT NOT NULL,
    scope_key TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    original_tag TEXT,
    mapping_rule TEXT,
    PRIMARY KEY (oracle_id, role, role_origin, scope_key, source_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS card_role_claim_scope ON card_role_claim(role_origin, scope_key, role);
CREATE TABLE IF NOT EXISTS corpus_deck_role (
    deck_id TEXT NOT NULL REFERENCES corpus_deck(deck_id),
    role TEXT NOT NULL,
    cards INTEGER NOT NULL,
    PRIMARY KEY (deck_id, role)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS neutral_board_row (
    source_key TEXT NOT NULL,
    batch TEXT NOT NULL,
    section TEXT NOT NULL,
    card_name TEXT NOT NULL,
    oracle_id TEXT,
    quantity INTEGER NOT NULL,
    status TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (source_key, section, card_name)
);
CREATE INDEX IF NOT EXISTS neutral_board_oracle ON neutral_board_row(oracle_id);
CREATE INDEX IF NOT EXISTS neutral_board_name ON neutral_board_row(card_name);
CREATE TABLE IF NOT EXISTS simulation_run (
    run_id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL,
    pod TEXT NOT NULL,
    engine_pin TEXT NOT NULL,
    bridge_jar_sha256 TEXT,
    bridge_qualification_state TEXT,
    pilot_policy TEXT NOT NULL,
    seeds TEXT NOT NULL,
    games_planned INTEGER NOT NULL,
    games_completed INTEGER NOT NULL,
    games_failed INTEGER NOT NULL,
    wins_fractional REAL NOT NULL,
    win_rate REAL,
    mean_rounds REAL,
    hand_dwell_status TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    games_drawn INTEGER,
    games_decided INTEGER
);
CREATE TABLE IF NOT EXISTS simulation_card (
    run_id TEXT NOT NULL REFERENCES simulation_run(run_id),
    card_id TEXT REFERENCES card(card_id),
    card_name TEXT NOT NULL,
    games_completed INTEGER NOT NULL,
    games_offered INTEGER NOT NULL,
    games_cast_after_offer INTEGER NOT NULL,
    games_rotted INTEGER NOT NULL,
    offered_castable INTEGER NOT NULL,
    cast_count INTEGER NOT NULL,
    mean_first_cast_round REAL,
    PRIMARY KEY (run_id, card_name)
);
CREATE INDEX IF NOT EXISTS simulation_card_id ON simulation_card(card_id);
-- B2 (#1658): additive experiment index, no schema bump (the K-2 file split is Schema 23, Owner decision 2026-11-28).
-- Plan, result and decision files stay the source; ``experiments.rebuild_index`` rebuilds
-- both tables from them. A decision is kept in the row and in its file.
CREATE TABLE IF NOT EXISTS experiment (
    experiment_id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL,
    question TEXT NOT NULL,
    question_kind TEXT,
    purpose TEXT NOT NULL,
    base_revision_id TEXT NOT NULL,
    plan_sha TEXT,
    table_hash TEXT,
    first_seed INTEGER,
    last_seed INTEGER,
    series_id TEXT,
    engine_pin TEXT,
    bridge_jar_sha256 TEXT,
    bridge_state TEXT,
    pilot_fingerprint TEXT,
    decision TEXT NOT NULL DEFAULT 'open' CHECK (decision IN ('open', 'adopted', 'rejected')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'withdrawn')),
    decision_at TEXT,
    decision_note TEXT,
    decision_tested INTEGER,
    decision_previous_revision_id TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS experiment_deck ON experiment(deck_id);
CREATE TABLE IF NOT EXISTS experiment_arm (
    experiment_id TEXT NOT NULL REFERENCES experiment(experiment_id),
    role TEXT NOT NULL CHECK (role IN ('base', 'variant')),
    revision_id TEXT NOT NULL,
    deck_hash TEXT,
    PRIMARY KEY (experiment_id, role, revision_id)
);
CREATE INDEX IF NOT EXISTS experiment_arm_revision ON experiment_arm(revision_id);
CREATE TABLE IF NOT EXISTS source_capture_event (
    event_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    request_start_utc TEXT NOT NULL,
    response_complete_utc TEXT NOT NULL,
    raw_response_sha256 TEXT NOT NULL,
    http_status INTEGER NOT NULL,
    provenance_class TEXT NOT NULL,
    raw_size_bytes INTEGER NOT NULL,
    cardlists_count INTEGER NOT NULL,
    automatic_import INTEGER NOT NULL DEFAULT 0,
    source_id TEXT REFERENCES source(source_id)
);
CREATE TABLE IF NOT EXISTS playgroup_card_atlas (
    oracle_id TEXT NOT NULL,
    format_mode TEXT NOT NULL DEFAULT 'multiplayer',
    card_id TEXT REFERENCES card(card_id),
    card_name TEXT NOT NULL,
    slug TEXT NOT NULL,
    card_type TEXT,
    set_name TEXT,
    live_inclusion_pct REAL,
    deck_inclusion_pct REAL,
    times_brought INTEGER,
    decks_running INTEGER,
    unique_players INTEGER,
    median_cast_turn REAL,
    drawn_to_played_pct REAL,
    first_cast_n INTEGER,
    turn_1_pct REAL,
    turn_2_pct REAL,
    turn_3_pct REAL,
    turn_4_pct REAL,
    turn_5_pct REAL,
    turn_6_to_9_pct REAL,
    turn_10_plus_pct REAL,
    p25_cast_turn REAL,
    p75_cast_turn REAL,
    max_cast_turn REAL,
    on_curve_pct REAL,
    on_curve_count INTEGER,
    on_curve_denominator INTEGER,
    on_curve_turn TEXT,
    cast_same_turn_as_drawn_pct REAL,
    turns_in_hand REAL,
    funnel_brought_n INTEGER,
    funnel_players_n INTEGER,
    ever_drawn_n INTEGER,
    reached_battlefield_n INTEGER,
    still_on_board_at_end_n INTEGER,
    battlefield_survival_pct REAL,
    winrate_when_cast_pct REAL,
    winrate_when_cast_n INTEGER,
    winrate_when_in_library_pct REAL,
    winrate_when_in_library_n INTEGER,
    winrate_when_in_hand_pct REAL,
    winrate_when_in_hand_n INTEGER,
    observed_winrate_gap_pp REAL,
    ci_95_lower_pp REAL,
    ci_95_upper_pp REAL,
    conservative_ranking_indicator TEXT,
    final_zones_instances_n INTEGER,
    fetch_status TEXT NOT NULL DEFAULT 'OK',
    quality_warnings_json TEXT NOT NULL DEFAULT '[]',
    insufficient_sample INTEGER NOT NULL DEFAULT 0,
    retrieved_at_utc TEXT,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (oracle_id, format_mode)
);
CREATE INDEX IF NOT EXISTS idx_playgroup_card_atlas_card_id ON playgroup_card_atlas(card_id);
CREATE INDEX IF NOT EXISTS idx_playgroup_card_atlas_slug ON playgroup_card_atlas(slug);
CREATE INDEX IF NOT EXISTS idx_playgroup_card_atlas_status ON playgroup_card_atlas(fetch_status);
CREATE INDEX IF NOT EXISTS idx_playgroup_card_atlas_name ON playgroup_card_atlas(card_name);
CREATE TABLE IF NOT EXISTS playgroup_top_commander (
    oracle_id TEXT NOT NULL,
    format_mode TEXT NOT NULL DEFAULT 'multiplayer',
    rank INTEGER NOT NULL,
    commander_name TEXT NOT NULL,
    commander_slug TEXT NOT NULL,
    color_identity TEXT NOT NULL,
    decks_count INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (oracle_id, format_mode, rank)
);
CREATE TABLE IF NOT EXISTS playgroup_final_zone (
    oracle_id TEXT NOT NULL,
    format_mode TEXT NOT NULL DEFAULT 'multiplayer',
    zone_name TEXT NOT NULL,
    pct REAL NOT NULL,
    instances_n INTEGER,
    created_at TEXT NOT NULL,
    PRIMARY KEY (oracle_id, format_mode, zone_name)
);
CREATE TABLE IF NOT EXISTS card_signal (
    commander_name TEXT NOT NULL,
    signal TEXT NOT NULL,
    card_name TEXT NOT NULL,
    value REAL,
    numerator INTEGER,
    denominator INTEGER,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (commander_name, signal, card_name)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS strength_profile (
    name TEXT PRIMARY KEY,
    spec TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tier_snapshot (
    commander_name TEXT NOT NULL,
    spec_hash TEXT NOT NULL,
    profile_name TEXT NOT NULL,
    spec_version TEXT NOT NULL,
    data_epoch TEXT NOT NULL,
    created_at TEXT NOT NULL,
    tier_counts_json TEXT NOT NULL,
    component_denominators_json TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (commander_name, spec_hash)
);
CREATE TABLE IF NOT EXISTS card_label (
    card_id TEXT NOT NULL REFERENCES card(card_id),
    label TEXT NOT NULL COLLATE NOCASE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (card_id, label)
);
CREATE INDEX IF NOT EXISTS card_label_label ON card_label(label);
CREATE TABLE IF NOT EXISTS deck_label (
    deck_id TEXT NOT NULL REFERENCES deck(deck_id),
    label TEXT NOT NULL COLLATE NOCASE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (deck_id, label)
);
CREATE TABLE IF NOT EXISTS commander_combo (
    commander_name TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    cards TEXT NOT NULL,
    num_decks INTEGER NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (commander_name, ordinal)
);
CREATE TABLE IF NOT EXISTS card_ruling (
    oracle_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    published_at TEXT NOT NULL,
    ruling_source TEXT NOT NULL,
    comment TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (oracle_id, ordinal)
);
CREATE UNIQUE INDEX IF NOT EXISTS card_ruling_unique
    ON card_ruling(oracle_id, published_at, comment);
CREATE TABLE IF NOT EXISTS card_ruling_source (
    oracle_id TEXT NOT NULL,
    published_at TEXT NOT NULL,
    comment TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    PRIMARY KEY (oracle_id, published_at, comment, source_id)
);
-- TAM purchase guide values (#1637, register entry "Preise für TAM"): the field prices.eur of a
-- local Scryfall bulk file, one value per oracle_id, only in this local store (never committed,
-- never in scryfall_card). Read only by purchase_guide_values (TAM guide-value module).
-- Created on every open without a schema bump (the K-2 file split is Schema 23, Owner
-- decision 2026-11-28); a card without a usable value has no row ("unbekannt", never 0).
CREATE TABLE IF NOT EXISTS tam_price_snapshot (
    snapshot_id INTEGER PRIMARY KEY CHECK (snapshot_id = 1),
    file_name TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    bulk_date TEXT NOT NULL,
    date_basis TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    cards_with_value INTEGER NOT NULL,
    cards_without_value INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tam_price_eur (
    oracle_id TEXT PRIMARY KEY,
    eur_cents INTEGER NOT NULL CHECK (eur_cents > 0),
    scryfall_id TEXT,
    finish TEXT,
    set_code TEXT,
    collector_number TEXT
) WITHOUT ROWID;
-- TAM Cardmarket prices (#1637, WP-10b, register entry "Preise für TAM" and its Owner
-- exception of 2026-11-22), all only in this local store (never committed) and read only by the
-- TAM guide-value module; no row means "unbekannt", never 0.
-- tam_cardmarket_price: a price the Owner read on Cardmarket and entered (or a CSV of such
-- prices); filter_code names the Cardmarket filters it was read under.
CREATE TABLE IF NOT EXISTS tam_cardmarket_price (
    oracle_id TEXT PRIMARY KEY,
    eur_cents INTEGER NOT NULL CHECK (eur_cents > 0),
    price_date TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    filter_code TEXT NOT NULL,
    source_url TEXT
) WITHOUT ROWID;
-- tam_price_print: the Cardmarket product id (cardmarket_id) of each playable paper printing of
-- the local Scryfall bulk file, the key to the price guide.
CREATE TABLE IF NOT EXISTS tam_price_print (
    cardmarket_id INTEGER PRIMARY KEY,
    oracle_id TEXT NOT NULL,
    set_code TEXT,
    collector_number TEXT
);
-- Local-only crosswalk and the two independent Cardmarket trend fields.
CREATE TABLE IF NOT EXISTS tam_cardmarket_guide_print (
    product_id INTEGER PRIMARY KEY REFERENCES tam_price_print(cardmarket_id) ON DELETE CASCADE,
    scryfall_id TEXT NOT NULL,
    guide_sha256 TEXT,
    nonfoil_cents INTEGER CHECK (nonfoil_cents > 0),
    foil_cents INTEGER CHECK (foil_cents > 0)
);
-- tam_cardmarket_guide: per card the lowest 'low' / 'low-foil' and the lowest 'trend' /
-- 'trend-foil' of Cardmarket's published price guide over its playable printings (no filter on
-- seller country or condition), with finish and printing of the lowest 'low'.
CREATE TABLE IF NOT EXISTS tam_cardmarket_guide (
    oracle_id TEXT PRIMARY KEY,
    low_cents INTEGER CHECK (low_cents > 0),
    low_finish TEXT CHECK (low_finish IN ('nonfoil', 'foil')),
    low_set_code TEXT,
    low_collector_number TEXT,
    trend_cents INTEGER CHECK (trend_cents > 0),
    CHECK (low_cents IS NOT NULL OR trend_cents IS NOT NULL)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tam_cardmarket_guide_snapshot (
    snapshot_id INTEGER PRIMARY KEY CHECK (snapshot_id = 1),
    guide_date TEXT NOT NULL,
    date_basis TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    products_in_guide INTEGER NOT NULL,
    printings_known INTEGER NOT NULL,
    printings_matched INTEGER NOT NULL,
    name_mismatches INTEGER NOT NULL,
    name_check INTEGER NOT NULL CHECK (name_check IN (0, 1)),
    cards_with_value INTEGER NOT NULL
);
-- PLAY v1 postgame session summary and deck/card play notes (#1662 part 4): additive tables
-- without bumping SCHEMA_VERSION (the K-2 file split is Schema 23, Owner decision 2026-11-28).
CREATE TABLE IF NOT EXISTS play_session (
    game_id TEXT PRIMARY KEY,
    deck_id TEXT,
    revision_id TEXT,
    deck_hash TEXT,
    table_json TEXT,
    seed INTEGER,
    human_seat INTEGER,
    outcome TEXT,
    duration_seconds REAL,
    human_clicks INTEGER,
    bridge_jar_sha256 TEXT,
    bridge_qualification_state TEXT,
    data_class TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS play_note (
    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    deck_id TEXT,
    revision_id TEXT,
    card_name TEXT,
    note_text TEXT NOT NULL,
    action_hint TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS play_note_game ON play_note(game_id);
CREATE INDEX IF NOT EXISTS play_note_deck ON play_note(deck_id, revision_id);
CREATE VIEW IF NOT EXISTS card_fact AS
SELECT c.card_id,
       c.oracle_name,
       COALESCE(s.oracle_id, c.oracle_id) AS oracle_id,
       CASE WHEN s.oracle_id IS NULL THEN c.oracle_name
            WHEN s.layout = 'split' THEN s.name ELSE s.front_name END AS engine_name,
       COALESCE(s.color_identity, REPLACE(c.color_identity, 'C', '')) AS color_identity,
       COALESCE(s.mana_cost, c.mana_cost) AS mana_cost,
       COALESCE(s.mana_value, c.mana_value) AS mana_value,
       COALESCE(s.type_line, c.type_line) AS type_line,
       COALESCE(s.oracle_text, c.oracle_text) AS oracle_text,
       CASE WHEN COALESCE(s.type_line, c.type_line) LIKE 'Basic %Land%' THEN 1
            ELSE c.is_basic_land END AS is_basic_land,
       CASE WHEN s.oracle_id IS NULL THEN c.commander_legal
            WHEN s.commander_legality = 'legal' THEN 1 ELSE 0 END AS commander_legal,
       CASE WHEN s.oracle_id IS NULL THEN 'workbook' ELSE 'scryfall' END AS fact_source,
       s.layout, s.edhrec_rank, s.keywords, s.produced_mana, s.power, s.toughness,
       s.game_changer, s.image_front, s.image_back
FROM card c LEFT JOIN scryfall_card s ON s.oracle_id = c.oracle_id;
"""


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def studio_data_dir() -> Path:
    """The folder that holds the Studio store.

    ``COMMANDER_LAB_STUDIO_DATA`` names it directly; otherwise it is ``studio/`` below the
    Owner data folder. There is no default inside the repository: collection and deck data
    must not land in the Git tree.
    """
    explicit = os.environ.get(STUDIO_DATA_ENV, "").strip()
    if explicit:
        folder = Path(explicit).expanduser()
    else:
        owner = owner_data_root()
        if owner is None:
            raise RuntimeError(
                f"set {STUDIO_DATA_ENV} or COMMANDER_LAB_OWNER_DATA: the Studio store has no "
                "default location inside the repository"
            )
        folder = owner / "studio"
    resolved = folder.resolve()
    if resolved.is_relative_to(_repository_root()):
        raise RuntimeError(f"the Studio store must be outside the repository: {resolved}")
    return resolved


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def now_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def rebuild_corpus_deck_role(db: sqlite3.Connection) -> None:
    """Count roles per source deck again from ``card_role``.

    The table is derived: it holds the number of main-deck cards of each deck that carry a
    role, never more than ``corpus_deck_card`` and ``card_role`` say. Callers run it inside
    their own transaction, once, after they changed either input.
    """
    db.execute("DELETE FROM corpus_deck_role")
    marks = ", ".join("?" for _ in COUNTED_SECTIONS)
    db.execute(
        "INSERT INTO corpus_deck_role "
        "SELECT k.deck_id, r.role, SUM(k.quantity) FROM corpus_deck_card k "
        "JOIN card_role r ON r.oracle_id = k.oracle_id "
        f"WHERE k.section IN ({marks}) AND k.quantity > 0 GROUP BY k.deck_id, r.role",
        COUNTED_SECTIONS,
    )


LEGACY_COMMANDER = "Chulane, Teller of Tales"
BOUND_ELSEWHERE = "source data is already bound to another commander"
BINDING_KINDS: dict[str, str] = {
    "corpus_deck": "SELECT deck_id AS k FROM corpus_deck",
    "observation_cohort": "SELECT DISTINCT cohort AS k FROM observation",
    "simulation_run": "SELECT run_id AS k FROM simulation_run",
    "neutral_source": "SELECT DISTINCT source_key AS k FROM neutral_board_row",
}


def _bind_unbound(connection: sqlite3.Connection, commander_name: str, basis: str) -> int:
    """Bind every source row that has no commander yet to ``commander_name``.

    Rows already bound to any commander are left alone, so data of another commander is never
    re-labelled. Returns the number of new bindings."""
    added = 0
    for kind, keys in BINDING_KINDS.items():
        cursor = connection.execute(
            "INSERT INTO commander_binding(kind, key, commander_name, basis) "
            f"SELECT ?, src.k, ?, ? FROM ({keys}) AS src "
            "WHERE NOT EXISTS (SELECT 1 FROM commander_binding b "
            "WHERE b.kind = ? AND b.key = src.k)",
            (kind, commander_name, basis, kind),
        )
        added += cursor.rowcount
    return added


_BINDING_COLUMNS: dict[str, tuple[str, str]] = {
    "corpus_deck": ("corpus_deck", "deck_id"),
    "observation_cohort": ("observation", "cohort"),
    "simulation_run": ("simulation_run", "run_id"),
    "neutral_source": ("neutral_board_row", "source_key"),
}


def _bind_legacy(connection: sqlite3.Connection) -> None:
    """One-time binding of a store written before commander bindings existed.

    Simulation runs follow the commander of the deck revision they played when that is
    stored. A source deck whose own commander section names other cards stays unbound.
    Everything else was imported for the one commander those stores were built for."""
    connection.execute(
        "INSERT OR IGNORE INTO commander_binding(kind, key, commander_name, basis) "
        "SELECT DISTINCT 'simulation_run', s.run_id, f.oracle_name, 'DECK_REVISION_COMMANDER' "
        "FROM simulation_run s JOIN deck_revision dr "
        "ON dr.revision_id = s.deck_id OR dr.deck_id = s.deck_id "
        "JOIN deck_revision_card rc ON rc.revision_id = dr.revision_id "
        "JOIN card_fact f ON f.card_id = rc.card_id WHERE rc.zone = 'commander'"
    )
    connection.execute(
        "CREATE TEMP TABLE legacy_other AS SELECT deck_id AS k FROM corpus_deck d "
        "WHERE EXISTS (SELECT 1 FROM corpus_deck_card c WHERE c.deck_id = d.deck_id "
        "AND c.section = 'commander') AND NOT EXISTS (SELECT 1 FROM corpus_deck_card c "
        "WHERE c.deck_id = d.deck_id AND c.section = 'commander' AND c.card_name = ?)",
        (LEGACY_COMMANDER,),
    )
    for kind, keys in BINDING_KINDS.items():
        skip = " AND src.k NOT IN (SELECT k FROM legacy_other)" if kind == "corpus_deck" else ""
        connection.execute(
            "INSERT INTO commander_binding(kind, key, commander_name, basis) "
            f"SELECT ?, src.k, ?, 'LEGACY_SINGLE_COMMANDER_STORE' FROM ({keys}) AS src "
            "WHERE NOT EXISTS (SELECT 1 FROM commander_binding b "
            f"WHERE b.kind = ? AND b.key = src.k){skip}",
            (kind, LEGACY_COMMANDER, kind),
        )
    connection.execute("DROP TABLE legacy_other")


def _migrate_schema_17(connection: sqlite3.Connection) -> None:
    """Convert composite-PK tables to ``WITHOUT ROWID`` and drop redundant indexes (#1382)."""
    connection.commit()
    connection.execute("PRAGMA foreign_keys=OFF")
    try:
        connection.execute("DROP INDEX IF EXISTS corpus_card_name")
        connection.execute("DROP INDEX IF EXISTS corpus_deck_cover")
        rebuilds: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
            (
                "corpus_deck_card",
                "CREATE TABLE corpus_deck_card_new ("
                "deck_id TEXT NOT NULL REFERENCES corpus_deck(deck_id), "
                "card_name TEXT NOT NULL, oracle_id TEXT, quantity INTEGER NOT NULL, "
                "section TEXT NOT NULL, normalization_status TEXT NOT NULL, "
                "PRIMARY KEY (deck_id, section, card_name)) WITHOUT ROWID",
                "deck_id, card_name, oracle_id, quantity, section, normalization_status",
                (
                    "CREATE INDEX IF NOT EXISTS corpus_card_cover "
                    "ON corpus_deck_card(card_name, section, quantity, deck_id)",
                ),
            ),
            (
                "corpus_deck_role",
                "CREATE TABLE corpus_deck_role_new ("
                "deck_id TEXT NOT NULL REFERENCES corpus_deck(deck_id), "
                "role TEXT NOT NULL, cards INTEGER NOT NULL, "
                "PRIMARY KEY (deck_id, role)) WITHOUT ROWID",
                "deck_id, role, cards",
                (),
            ),
            (
                "card_signal",
                "CREATE TABLE card_signal_new ("
                "commander_name TEXT NOT NULL, signal TEXT NOT NULL, card_name TEXT NOT NULL, "
                "value REAL, numerator INTEGER, denominator INTEGER, "
                "source_id TEXT NOT NULL REFERENCES source(source_id), "
                "PRIMARY KEY (commander_name, signal, card_name)) WITHOUT ROWID",
                "commander_name, signal, card_name, value, numerator, denominator, source_id",
                (),
            ),
            (
                "card_role_claim",
                "CREATE TABLE card_role_claim_new ("
                "oracle_id TEXT NOT NULL, role TEXT NOT NULL, role_origin TEXT NOT NULL, "
                "scope_key TEXT NOT NULL, source_id TEXT NOT NULL REFERENCES source(source_id), "
                "original_tag TEXT, mapping_rule TEXT, "
                "PRIMARY KEY (oracle_id, role, role_origin, scope_key, source_id)) WITHOUT ROWID",
                "oracle_id, role, role_origin, scope_key, source_id, original_tag, mapping_rule",
                (
                    "CREATE INDEX IF NOT EXISTS card_role_claim_scope "
                    "ON card_role_claim(role_origin, scope_key, role)",
                ),
            ),
            (
                "corpus_cohort",
                "CREATE TABLE corpus_cohort_new ("
                "cohort TEXT NOT NULL, deck_id TEXT NOT NULL REFERENCES corpus_deck(deck_id), "
                "PRIMARY KEY (cohort, deck_id)) WITHOUT ROWID",
                "cohort, deck_id",
                ("CREATE INDEX IF NOT EXISTS corpus_cohort_deck ON corpus_cohort(deck_id)",),
            ),
            (
                "card_role",
                "CREATE TABLE card_role_new ("
                "oracle_id TEXT NOT NULL, role TEXT NOT NULL, "
                "source_id TEXT NOT NULL REFERENCES source(source_id), "
                "PRIMARY KEY (oracle_id, role)) WITHOUT ROWID",
                "oracle_id, role, source_id",
                (),
            ),
            (
                "commander_binding",
                "CREATE TABLE commander_binding_new ("
                "kind TEXT NOT NULL CHECK (kind IN "
                "('corpus_deck', 'observation_cohort', 'simulation_run', 'neutral_source')), "
                "key TEXT NOT NULL, commander_name TEXT NOT NULL, basis TEXT NOT NULL, "
                "PRIMARY KEY (kind, key, commander_name)) WITHOUT ROWID",
                "kind, key, commander_name, basis",
                (
                    "CREATE INDEX IF NOT EXISTS commander_binding_name "
                    "ON commander_binding(commander_name, kind)",
                ),
            ),
        )
        for table, create_sql, cols, index_sqls in rebuilds:
            ddl_row = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
            ).fetchone()
            if ddl_row is None or "WITHOUT ROWID" in str(ddl_row[0]).upper():
                continue
            connection.execute(f"DROP TABLE IF EXISTS {table}_new")
            connection.execute(create_sql)
            connection.execute(
                f"INSERT OR REPLACE INTO {table}_new ({cols}) SELECT {cols} FROM {table}"
            )
            connection.execute(f"DROP TABLE {table}")
            connection.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
            for idx_sql in index_sqls:
                connection.execute(idx_sql)
        connection.commit()
    finally:
        connection.execute("PRAGMA foreign_keys=ON")


def _migrate_schema_18(connection: sqlite3.Connection) -> None:
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(simulation_run)")}
    for column in ("bridge_jar_sha256", "bridge_qualification_state"):
        if column not in columns:
            connection.execute(f"ALTER TABLE simulation_run ADD COLUMN {column} TEXT")
    connection.commit()


def _migrate_schema_22(connection: sqlite3.Connection) -> None:
    """Schema 22a (#1703, #1856; Owner decision 2026-11-28): the draw classes of a run.

    ``games_drawn`` (finished without a winner) and ``games_decided`` (the base of ``win_rate``)
    are nullable. Rows written before stay NULL, which reads "unknown" and never 0; nothing is
    backfilled. Idempotent: only a missing column is added.
    """
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(simulation_run)")}
    for column in SIMULATION_RUN_DRAW_COLUMNS:
        if column not in columns:
            try:
                connection.execute(f"ALTER TABLE simulation_run ADD COLUMN {column} INTEGER")
            except sqlite3.OperationalError as error:
                # another process opening the same store added it between PRAGMA and ALTER
                if "duplicate column" not in str(error).lower():
                    raise
    connection.commit()


# Order matters: it is the order the report of ``migrate --dry-run`` lists them in.
SIMULATION_RUN_DRAW_COLUMNS = ("games_drawn", "games_decided")


# The deck state a simulation series played (#1657): nullable, added on every open without a
# schema bump (the K-2 file split is Schema 23, Owner decision 2026-11-28). Rows written before stay NULL,
# which reads as "Stand unbekannt"; nothing is backfilled.
SIMULATION_RUN_STATE_COLUMNS = ("revision_id", "deck_hash")
# The table a series played against (#1688), added the same way: ``opponent_ids`` (JSON list in
# seat order, the candidate in seat 0), ``opponent_set_hash`` (the key the evidence groups by)
# and ``table_size`` (seats including the candidate). Rows written before stay NULL, which reads
# as "Gegnersatz unbekannt"; nothing is backfilled (series before #1658 may have played a
# stand-in table, which no stored field proves).
SIMULATION_RUN_TABLE_COLUMNS = (
    ("opponent_ids", "TEXT"),
    ("opponent_set_hash", "TEXT"),
    ("table_size", "INTEGER"),
    ("pilot_fingerprint", "TEXT"),
)

# Censored time-to-event columns on simulation_card (#1527): nullable, added on every open
# without bumping SCHEMA_VERSION (21 then). Rows written before stay NULL ("unbekannt", never 0).
SIMULATION_CARD_CENSORED_COLUMNS = (
    ("first_cast_round_games_reached", "INTEGER"),
    ("first_cast_round_games_not_reached", "INTEGER"),
    ("first_cast_round_q1", "INTEGER"),
    ("first_cast_round_median", "INTEGER"),
    ("first_cast_round_q3", "INTEGER"),
    ("first_cast_round_basis", "TEXT"),
)


# Columns of tam_price_eur added after the table first shipped (#1637, WP-10b: the finish and
# the printing of the lowest value); a store created before gets them on open, no schema bump.
TAM_PRICE_EUR_COLUMNS = ("finish", "set_code", "collector_number")


def _ensure_tam_price_columns(connection: sqlite3.Connection) -> None:
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(tam_price_eur)")}
    for column in TAM_PRICE_EUR_COLUMNS:
        if column not in columns:
            try:
                connection.execute(f"ALTER TABLE tam_price_eur ADD COLUMN {column} TEXT")
            except sqlite3.OperationalError as error:
                if "duplicate column" not in str(error).lower():
                    raise


# Evidence context columns on observation (#2248): the resolved Oracle
# identity (also for cards not owned), the source-reported bracket and the
# guide role. Nullable, added on every open without a schema bump; rows
# written before stay NULL ("unknown", never 0 or a guessed identity).
OBSERVATION_EVIDENCE_COLUMNS = (
    ("oracle_id", "TEXT"),
    ("bracket_reported", "TEXT"),
    ("role", "TEXT"),
    ("condition", "TEXT"),
)


def _ensure_observation_evidence_columns(connection: sqlite3.Connection) -> None:
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(observation)")}
    for column, sql_type in OBSERVATION_EVIDENCE_COLUMNS:
        if column not in columns:
            try:
                connection.execute(f"ALTER TABLE observation ADD COLUMN {column} {sql_type}")
            except sqlite3.OperationalError as error:
                if "duplicate column" not in str(error).lower():
                    raise


def _ensure_experiment_status_column(connection: sqlite3.Connection) -> None:
    """Additive ``status`` column on ``experiment`` for Owner 5a plan withdrawal (#1658);
    no schema bump (the K-2 file split is Schema 23, Owner decision 2026-11-28)."""
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(experiment)")}
    if "status" not in columns:
        try:
            connection.execute(
                "ALTER TABLE experiment ADD COLUMN status TEXT NOT NULL DEFAULT 'active' "
                "CHECK (status IN ('active', 'withdrawn'))"
            )
        except sqlite3.OperationalError as error:
            if "duplicate column" not in str(error).lower():
                raise


def _ensure_simulation_run_state_columns(connection: sqlite3.Connection) -> None:
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(simulation_run)")}
    wanted = [(column, "TEXT") for column in SIMULATION_RUN_STATE_COLUMNS]
    for column, sql_type in [*wanted, *SIMULATION_RUN_TABLE_COLUMNS]:
        if column not in columns:
            try:
                connection.execute(f"ALTER TABLE simulation_run ADD COLUMN {column} {sql_type}")
            except sqlite3.OperationalError as error:
                # another process opening the same store added it between PRAGMA and ALTER
                if "duplicate column" not in str(error).lower():
                    raise


def _ensure_simulation_card_censored_columns(connection: sqlite3.Connection) -> None:
    columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(simulation_card)")}
    for column, sql_type in SIMULATION_CARD_CENSORED_COLUMNS:
        if column not in columns:
            try:
                connection.execute(f"ALTER TABLE simulation_card ADD COLUMN {column} {sql_type}")
            except sqlite3.OperationalError as error:
                if "duplicate column" not in str(error).lower():
                    raise


# True inside the corpus_deck binding trigger when the new deck already has a commander
# section that does not name the commander of the running import.
_NAMES_OTHER_COMMANDER = (
    "EXISTS (SELECT 1 FROM corpus_deck_card c WHERE c.deck_id = NEW.deck_id "
    "AND c.section = 'commander') AND NOT EXISTS (SELECT 1 FROM corpus_deck_card c "
    "WHERE c.deck_id = NEW.deck_id AND c.section = 'commander' "
    "AND c.card_name = (SELECT name FROM import_commander))"
)


# Seconds a connection waits for a lock held by another connection; the probe and the open use
# the same value (a module constant so that a test can shorten it).
STORE_TIMEOUT_SECONDS = 30.0

# Set by ``commander_lab.studio.__init__`` (the package import runs before any store can be
# opened): ``backup`` imports this module, so the backup is injected instead of imported.
_MigrationBackup = Callable[[Path, int], None]
_migration_backup: _MigrationBackup | None = None


def register_migration_backup(backup: _MigrationBackup | None) -> None:
    """Install the function that saves a file store before a schema migration (#1703)."""
    global _migration_backup
    _migration_backup = backup


def _read_schema_version(path: Path, *, read_only: bool) -> int | None:
    target = f"{path.as_uri()}?mode=ro" if read_only else str(path)
    connection = sqlite3.connect(target, uri=read_only, timeout=STORE_TIMEOUT_SECONDS)
    try:
        row = connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    except sqlite3.OperationalError as error:
        if "no such table: meta" in str(error).lower():  # a file that was never prepared
            return None
        raise
    finally:
        connection.close()
    return int(row[0]) if row is not None else None


def stored_schema_version(path: Path, *, recover: bool = False) -> int | None:
    """The ``meta.schema_version`` of a store file.

    ``None`` only when there is no file, the file has no ``meta`` table (never prepared) or no
    version row (a new store). The first read is read-only. When it fails for another reason
    (typically a hot rollback journal left by a crashed writer, which a read-only connection
    cannot replay), ``recover=True`` reads again through a normal connection: that is SQLite's
    own crash recovery, which only rolls back the unfinished transaction, exactly as the open
    of the store would. A lock still held by another connection, a damaged file or a failed
    recovery propagates: an unreadable version is never "nothing to migrate" and never skips
    the mandatory backup (fail closed). With ``recover=False`` (the dry run) nothing is ever
    written and the read-only error propagates.
    """
    if not path.is_file():
        return None
    try:
        return _read_schema_version(path, read_only=True)
    except sqlite3.OperationalError:
        if not recover:
            raise
    return _read_schema_version(path, read_only=False)


def _backup_before_migration(directory: Path, path: Path) -> None:
    """Mandatory backup of a file store before a schema migration (#1703, Owner 2026-11-28).

    A store whose version is below ``SCHEMA_VERSION`` is saved by the registered backup function
    (``backup.backup_before_migration``) next to the data folder. If the version cannot be read,
    no backup function is registered or the backup fails, the error propagates and the store is
    not touched (fail closed). New stores and stores at the current version need none.
    """
    version = stored_schema_version(path, recover=True)
    if version is None or version >= SCHEMA_VERSION:
        return
    if _migration_backup is None:
        raise RuntimeError(
            "Studio store needs a schema migration but no backup function is registered: "
            f"refusing to migrate {path} (import commander_lab.studio first)"
        )
    print(
        f"[studio] Schema-Migration v{version} -> v{SCHEMA_VERSION}: erstelle Sicherung vor Migration …",
        file=sys.stderr,
        flush=True,
    )
    _migration_backup(directory, SCHEMA_VERSION)
    print(
        f"[studio] Sicherung abgeschlossen, aktualisiere Schema auf v{SCHEMA_VERSION} …",
        file=sys.stderr,
        flush=True,
    )


# Local user markers, additive at schema v22 like other new independent tables.
# Run only after the normal version gate; do not extend the user-state export.
_TAM_SHORTLIST_DDL = """
CREATE TABLE IF NOT EXISTS tam_shortlist_marker_event (
        deck_id TEXT NOT NULL,
        branch TEXT NOT NULL,
        oracle_id TEXT NOT NULL,
        marker TEXT NOT NULL CHECK(marker IN ('interesting', 'test', 'consider_buying')),
        generation INTEGER NOT NULL CHECK(typeof(generation) = 'integer' AND generation > 0),
        enabled INTEGER NOT NULL CHECK(typeof(enabled) = 'integer' AND enabled IN (0, 1)),
        PRIMARY KEY(deck_id, branch, oracle_id, marker, generation),
        FOREIGN KEY(deck_id, branch) REFERENCES deck_branch(deck_id, branch) ON DELETE CASCADE
    ) WITHOUT ROWID
"""


class StudioStore:
    """One open Studio database."""

    def __init__(self, connection: sqlite3.Connection, path: Path | None) -> None:
        self.connection = connection
        self.path = path
        self._epoch_cache: tuple[tuple[int, int], tuple[object, ...]] | None = None

    @classmethod
    def open(cls, folder: str | Path | None = None) -> StudioStore:
        directory = Path(folder).resolve() if folder is not None else studio_data_dir()
        if directory.is_relative_to(_repository_root()):
            raise RuntimeError(f"the Studio store must be outside the repository: {directory}")
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / DATABASE_NAME
        _backup_before_migration(directory, path)
        return cls(cls._prepare(sqlite3.connect(path, timeout=STORE_TIMEOUT_SECONDS)), path)

    @classmethod
    def in_memory(cls) -> StudioStore:
        return cls(cls._prepare(sqlite3.connect(":memory:")), None)

    @staticmethod
    def _prepare(connection: sqlite3.Connection) -> sqlite3.Connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(_SCHEMA)
        row = connection.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        migrated_from: int | None = None
        if row is None:
            connection.execute(
                "INSERT INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),)
            )
        elif int(row["value"]) > SCHEMA_VERSION:
            raise RuntimeError(
                f"Studio store has schema {row['value']}, this code needs {SCHEMA_VERSION}"
            )
        elif int(row["value"]) < SCHEMA_VERSION:
            current = int(row["value"])
            migrated_from = current
            if current < 16:
                columns = {
                    str(r["name"]) for r in connection.execute("PRAGMA table_info(scryfall_card)")
                }
                for column in ("printing_set", "printing_number", "printing_basis"):
                    if column not in columns:
                        connection.execute(f"ALTER TABLE scryfall_card ADD COLUMN {column} TEXT")
            if current < 12:
                columns = {
                    str(r["name"])
                    for r in connection.execute("PRAGMA table_info(universe_profile)")
                }
                if "version" not in columns:
                    connection.execute(
                        "ALTER TABLE universe_profile ADD COLUMN version INTEGER NOT NULL DEFAULT 1"
                    )
                if "updated_at" not in columns:
                    connection.execute("ALTER TABLE universe_profile ADD COLUMN updated_at TEXT")
            if current < 10:
                _bind_legacy(connection)
            if current < 17:
                _migrate_schema_17(connection)
            if current < 18:
                _migrate_schema_18(connection)
            if current < 22:
                _migrate_schema_22(connection)
            connection.execute(
                "UPDATE meta SET value = ? WHERE key = 'schema_version'", (str(SCHEMA_VERSION),)
            )
        _ensure_simulation_run_state_columns(connection)
        _ensure_simulation_card_censored_columns(connection)
        _ensure_tam_price_columns(connection)
        _ensure_experiment_status_column(connection)
        _ensure_observation_evidence_columns(connection)
        connection.execute(_TAM_SHORTLIST_DDL)
        connection.commit()
        if migrated_from is not None:
            print(
                f"[studio] Schema-Migration v{migrated_from} -> v{SCHEMA_VERSION} abgeschlossen.",
                file=sys.stderr,
                flush=True,
            )
        return connection

    def compact(self) -> None:
        """Reclaim unused pages via ``VACUUM`` after bulk imports or schema migrations."""
        self.connection.commit()
        self.connection.execute("VACUUM")
        self._epoch_cache = None

    def close(self) -> None:
        self.connection.close()

    def register_source(
        self,
        *,
        data_class: DataClass,
        title: str,
        sha256: str,
        snapshot_date: str | None = None,
        url: str | None = None,
    ) -> str:
        """Record a source file once; the id is bound to its content hash."""
        source_id = f"src:{sha256[:16]}"
        self.connection.execute(
            "INSERT OR IGNORE INTO source(source_id, data_class, title, sha256, snapshot_date, "
            "url, imported_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (source_id, data_class.value, title, sha256, snapshot_date, url, now_utc()),
        )
        if snapshot_date:
            self.connection.execute(
                "UPDATE source SET snapshot_date = COALESCE(snapshot_date, ?) WHERE source_id = ?",
                (snapshot_date, source_id),
            )
        return source_id

    @contextmanager
    def importing_for(self, commander_name: str) -> Iterator[None]:
        """Bind every source row written inside the block to ``commander_name``.

        Only the keys the import writes are bound; a key the import does not touch keeps
        its state. Writing into a deck, cohort, run or neutral source that is bound to
        another commander aborts the running transaction, so one key never holds two
        commanders. An importer that commits file by file keeps the files it finished
        before the refused one."""
        name = commander_name.strip()
        if not name:
            raise ValueError("a commander name is required")
        db = self.connection
        db.execute("CREATE TEMP TABLE IF NOT EXISTS import_commander (name TEXT NOT NULL)")
        db.execute("DELETE FROM import_commander")
        db.execute("INSERT INTO import_commander(name) VALUES (?)", (name,))
        for kind, (table, column) in _BINDING_COLUMNS.items():
            db.execute(
                f"CREATE TEMP TRIGGER bind_guard_{kind} BEFORE INSERT ON main.{table} BEGIN "
                f"SELECT RAISE(ABORT, '{BOUND_ELSEWHERE}') WHERE EXISTS ("
                f"SELECT 1 FROM commander_binding b WHERE b.kind = '{kind}' "
                f"AND b.key = NEW.{column} "
                "AND b.commander_name != (SELECT name FROM import_commander)); END"
            )
            db.execute(
                f"CREATE TEMP TRIGGER bind_write_{kind} AFTER INSERT ON main.{table} BEGIN "
                # WHERE NOT EXISTS, not OR IGNORE: a conflict clause here would follow the
                # importer's own INSERT OR REPLACE and overwrite the basis of a binding.
                "INSERT INTO commander_binding(kind, key, commander_name, basis) "
                f"SELECT '{kind}', NEW.{column}, name, 'IMPORT_DECLARED' FROM import_commander "
                "WHERE NOT EXISTS (SELECT 1 FROM commander_binding b "
                f"WHERE b.kind = '{kind}' AND b.key = NEW.{column} "
                "AND b.commander_name = import_commander.name)"
                + (f" AND NOT ({_NAMES_OTHER_COMMANDER})" if kind == "corpus_deck" else "")
                + "; END"
            )
        db.commit()
        try:
            yield
            self.release_contradicted_bindings()
        finally:
            db.rollback()
            for kind in _BINDING_COLUMNS:
                db.execute(f"DROP TRIGGER IF EXISTS bind_guard_{kind}")
                db.execute(f"DROP TRIGGER IF EXISTS bind_write_{kind}")
            db.execute("DROP TABLE IF EXISTS import_commander")
            db.commit()

    def release_contradicted_bindings(self) -> int:
        """Unbind source decks whose own commander section names other cards than the
        commander an import or the migration declared for them. An Owner binding stays."""
        with self.connection as db:
            cursor = db.execute(
                "DELETE FROM commander_binding WHERE kind = 'corpus_deck' "
                "AND basis IN ('IMPORT_DECLARED', 'LEGACY_SINGLE_COMMANDER_STORE') "
                "AND EXISTS (SELECT 1 FROM corpus_deck_card c WHERE c.deck_id = key "
                "AND c.section = 'commander') AND NOT EXISTS (SELECT 1 FROM corpus_deck_card c "
                "WHERE c.deck_id = key AND c.section = 'commander' "
                "AND c.card_name = commander_name)"
            )
            return cursor.rowcount

    def other_commanders(self, commander_name: str) -> list[str]:
        """Commanders other than ``commander_name`` that source decks or neutral rows belong to."""
        return [
            str(row[0])
            for row in self.connection.execute(
                "SELECT DISTINCT commander_name FROM commander_binding "
                "WHERE kind IN ('corpus_deck', 'neutral_source') AND commander_name != ? "
                "ORDER BY commander_name",
                (commander_name.strip(),),
            )
        ]

    def binding_counts(self) -> dict[str, dict[str, int]]:
        """Per kind of source data: keys in the store, bound to a commander, unbound."""
        counts: dict[str, dict[str, int]] = {}
        for kind, keys in BINDING_KINDS.items():
            total = int(self.connection.execute(f"SELECT COUNT(*) FROM ({keys})").fetchone()[0])
            bound = int(
                self.connection.execute(
                    f"SELECT COUNT(*) FROM ({keys}) AS src WHERE EXISTS (SELECT 1 FROM "
                    "commander_binding b WHERE b.kind = ? AND b.key = src.k)",
                    (kind,),
                ).fetchone()[0]
            )
            counts[kind] = {"total": total, "bound": bound, "unbound": total - bound}
        return counts

    def bind_unbound(self, commander_name: str, *, basis: str = "IMPORT_DECLARED") -> int:
        """Bind all source rows without a commander to ``commander_name`` (see ``_bind_unbound``)."""
        if not commander_name.strip():
            raise ValueError("a commander name is required")
        with self.connection as db:
            return _bind_unbound(db, commander_name.strip(), basis)

    def card_id_by_name(self, oracle_name: str) -> str | None:
        rows = self.connection.execute(
            "SELECT card_id FROM card WHERE oracle_name = ?", (oracle_name,)
        ).fetchall()
        return str(rows[0]["card_id"]) if len(rows) == 1 else None

    def card_id_by_oracle_or_name(
        self, oracle_id: str | None, card_name: str | None = None
    ) -> str | None:
        """Resolve a collection card by its oracle_id first, then by exact or front face name."""
        if oracle_id:
            rows = self.connection.execute(
                "SELECT card_id FROM card WHERE oracle_id = ?", (oracle_id,)
            ).fetchall()
            if len(rows) == 1:
                return str(rows[0]["card_id"])
        if card_name:
            by_name = self.card_id_by_name(card_name)
            if by_name is not None:
                return by_name
            front = card_name.split(" // ")[0].strip()
            rows = self.connection.execute(
                "SELECT card_id FROM card_fact WHERE engine_name = ? OR oracle_name = ?",
                (front, front),
            ).fetchall()
            if len(rows) == 1:
                return str(rows[0]["card_id"])
        return None

    # Tables a derived figure (corpus counts, universes, signals) is computed from. Marks,
    # notes, drafts and saved decks are deliberately not part of the epoch.
    _EPOCH_QUERIES = (
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0), COALESCE(MAX(imported_at), '') FROM source",
        "SELECT COUNT(*), COUNT(oracle_id), COALESCE(SUM(quantity), 0) FROM corpus_deck_card",
        "SELECT COUNT(*), COUNT(duplicate_of), COUNT(DISTINCT fingerprint) FROM corpus_deck",
        "SELECT COUNT(*), COUNT(DISTINCT cohort), COALESCE(MAX(deck_id), '') FROM corpus_cohort",
        "SELECT COUNT(*), COUNT(DISTINCT commander_name), COALESCE(MAX(key), '') "
        "FROM commander_binding",
        "SELECT COUNT(*), COALESCE(SUM(version), 0), COALESCE(MAX(updated_at), '') "
        "FROM universe_profile",
        "SELECT COUNT(*), COUNT(value), COALESCE(ROUND(SUM(value), 6), 0), "
        "COALESCE(SUM(numerator), 0), COALESCE(SUM(denominator), 0), "
        "COALESCE(MAX(source_id), '') FROM card_signal",
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0), COUNT(DISTINCT oracle_id) FROM card",
        "SELECT COUNT(*), COUNT(DISTINCT role), COALESCE(MAX(oracle_id), ''), "
        "COALESCE(MAX(source_id), '') FROM card_role",
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0), "
        "COALESCE(ROUND(SUM(COALESCE(value, 0)), 6), 0), "
        "COALESCE(SUM(numerator), 0), COALESCE(SUM(denominator), 0) FROM observation",
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0), COUNT(DISTINCT scryfall_id), "
        "COALESCE(MAX(source_id), '') FROM scryfall_card",
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0), "
        "COALESCE(SUM(owned_lower_bound), 0), COALESCE(SUM(reserved), 0), "
        "COALESCE(SUM(quantity_exact), 0), COALESCE(MAX(source_id), '') FROM inventory",
        "SELECT COUNT(*), COALESCE(MAX(updated_at), ''), COUNT(card_id), "
        "COALESCE(ROUND(SUM(COALESCE(on_curve_pct, 0) + COALESCE(drawn_to_played_pct, 0) "
        "+ COALESCE(battlefield_survival_pct, 0)), 6), 0), "
        "COALESCE(MAX(source_id), '') FROM playgroup_card_atlas",
    )

    def data_epoch(self) -> tuple[object, ...]:
        """A cheap fingerprint of the imported data; it changes when an import,
        a relink or a profile edit changes what a derived figure is counted over."""
        # Recomputed only when this connection (total_changes) or another one (data_version)
        # wrote since the last call: one request asks for it many times.
        token = (
            self.connection.execute("PRAGMA data_version").fetchone()[0],
            self.connection.total_changes,
        )
        cached = self._epoch_cache
        if cached is not None and cached[0] == token:
            return cached[1]
        epoch = tuple(tuple(self.connection.execute(q).fetchone()) for q in self._EPOCH_QUERIES)
        self._epoch_cache = (token, epoch)
        return epoch

    def count(self, table: str) -> int:
        if table not in {
            "source", "card", "inventory", "deck", "deck_revision", "deck_revision_card",
            "deck_branch", "corpus_deck", "corpus_deck_card", "observation", "scryfall_card",
            "card_mark", "deck_draft", "corpus_cohort", "corpus_deck_stat", "corpus_deck_part", "card_role",
            "card_role_claim", "corpus_deck_role", "neutral_board_row", "simulation_run", "simulation_card",
            "source_capture_event", "playgroup_card_atlas", "playgroup_top_commander", "playgroup_final_zone",
            "universe_profile", "commander_binding", "card_signal", "strength_profile", "tier_snapshot",
            "card_ruling", "card_ruling_source", "card_label", "deck_label", "card_printing",
            "experiment", "experiment_arm", "play_session", "play_note",
        }:  # fmt: skip
            raise ValueError(table)
        return int(self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def ensure_scryfall_cards(store: StudioStore, card_ids: Iterable[str]) -> int:
    """Materialize ``scryfall:<oracle_id>`` catalog entries into ``card`` without touching
    ``inventory``.

    Used when saving a revision or user mark/label that references an unowned Scryfall card
    (Zukauf-Modus, #1636). Unknown ``oracle_id`` values are never inserted so callers still
    fail closed on bogus IDs.
    """
    prefix = "scryfall:"
    oracle_ids = sorted(
        {
            cid[len(prefix) :]
            for cid in card_ids
            if cid.startswith(prefix) and len(cid) > len(prefix)
        }
    )
    if not oracle_ids:
        return 0
    db = store.connection
    placeholders = ",".join("?" for _ in oracle_ids)
    rows = db.execute(
        "SELECT s.oracle_id, s.name, s.color_identity, s.mana_cost, s.mana_value, "
        "s.type_line, s.oracle_text, s.commander_legality, s.source_id "
        "FROM scryfall_card s "
        f"WHERE s.oracle_id IN ({placeholders}) "
        "AND NOT EXISTS (SELECT 1 FROM card c WHERE c.card_id = ? || s.oracle_id)",
        [*oracle_ids, prefix],
    ).fetchall()
    if not rows:
        return 0
    to_insert: list[tuple[object, ...]] = []
    for row in rows:
        type_line = str(row["type_line"] or "")
        is_basic = 1 if type_line.startswith("Basic ") and "Land" in type_line else 0
        legality = row["commander_legality"]
        legal_flag = None if legality is None else (1 if str(legality) == "legal" else 0)
        to_insert.append(
            (
                f"{prefix}{row['oracle_id']}",
                row["oracle_id"],
                row["name"],
                row["color_identity"],
                row["mana_cost"],
                row["mana_value"],
                row["type_line"],
                row["oracle_text"],
                is_basic,
                legal_flag,
                None,
                "scryfall_catalog",
                row["source_id"],
            )
        )
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO card("
            "card_id, oracle_id, oracle_name, color_identity, mana_cost, mana_value, "
            "type_line, oracle_text, is_basic_land, commander_legal, legality_verified_at, "
            "identity_evidence, source_id"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            to_insert,
        )
    return len(to_insert)
