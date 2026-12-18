"""Finder/Builder release eligibility: synthetic cases only, never actual qualification."""

from __future__ import annotations

import sqlite3
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from scripts.analysis.rating_batch_queue_2108 import _is_land_lane_row

from commander_lab.studio import StudioStore, catalog
from commander_lab.studio import finder_pool_filter as finder

_OID = "bd48302e-4ab9-4572-8d28-7af9f4abfd01"
_CONNECT = sqlite3.connect
_SYNTHETIC = Path("synthetic-studio-release-eligibility-no-files")
_NO_COLOR_COLUMN = object()
_MISSING_RAW_COLOR = object()


def _seed_catalog_from_raw(colors: object, *, evidence: str = "as_imported") -> sqlite3.Connection:
    # Construct a real testing database from the full importer. Only file I/O is
    # stubbed. In particular use real normalization, schema, and SQL writes.
    db = StudioStore._prepare(_CONNECT(":memory:"))
    store = StudioStore(db, None)
    card: dict[str, object] = {
        "id": _OID,
        "oracle_id": _OID,
        "name": "Synthetic case",
        "layout": "normal",
        "type_line": "Sorcery",
        "legalities": {"commander": "legal"},
        "games": ["paper"],
    }
    if colors is not _MISSING_RAW_COLOR:
        card["color_identity"] = colors
    with (
        patch.object(catalog, "_source_files", return_value=[_SYNTHETIC]),
        patch.object(catalog, "_source_digest", return_value="a" * 64),
        patch.object(catalog, "_objects", return_value=iter([card])),
    ):
        catalog.import_scryfall_oracle(store, _SYNTHETIC)
    if evidence == "legacy":
        db.execute("DROP TABLE scryfall_card_color_evidence")
        StudioStore._prepare(db)  # Simulate opening a legacy store, without backfilling proof.
    elif evidence == "wrong_normalized_value":
        db.execute("UPDATE scryfall_card_color_evidence SET color_identity='B'")
    elif evidence == "wrong_source":
        # A conflicting, separately registered provenance cannot bind this fact.
        other = store.register_source(
            data_class=catalog.DataClass.ORIGINAL_SOURCE, title="unrelated", sha256="b" * 64
        )
        db.execute("UPDATE scryfall_card_color_evidence SET source_id=?", (other,))
    db.commit()
    return db


def _seed(type_line: str, colors: object, layout: str) -> sqlite3.Connection:
    db = _CONNECT(":memory:")
    db.execute(
        "CREATE TABLE scryfall_card(oracle_id TEXT,name TEXT,type_line TEXT,"
        "mana_cost TEXT,keywords TEXT,image_front TEXT,image_back TEXT,"
        "layout TEXT,commander_legality TEXT,source_id TEXT)"
    )
    db.execute("CREATE TABLE scryfall_card_paper(oracle_id TEXT,in_paper INTEGER)")
    db.execute(
        "INSERT INTO scryfall_card VALUES (?, 'Synthetic case', ?, NULL, '[]',"
        "NULL, NULL, ?, 'legal', 'synthetic')",
        (_OID, type_line, layout),
    )
    db.execute("INSERT INTO scryfall_card_paper VALUES (?,1)", (_OID,))
    if colors is not _NO_COLOR_COLUMN:
        db.execute("ALTER TABLE scryfall_card ADD COLUMN color_identity TEXT")
        db.execute("UPDATE scryfall_card SET color_identity = ?", (colors,))
        db.execute(
            "CREATE TABLE scryfall_card_color_evidence(oracle_id TEXT, source_id TEXT, color_identity TEXT)"
        )
        db.execute(
            "INSERT INTO scryfall_card_color_evidence VALUES (?, 'synthetic', ?)", (_OID, colors)
        )
    db.commit()
    return db


def _render_both(
    *,
    deck: str,
    type_line: str,
    colors: object,
    imported_land: bool,
    land_enabled: bool,
    working_land: bool = False,
    layout: str = "normal",
    builder_type: str | None = None,
    overlay_type: str | None = None,
    db_factory: Callable[[], sqlite3.Connection] | None = None,
) -> tuple[dict[str, object] | None, dict[str, object]]:
    # Starting at the already-validated import boundary with synthetic row data.
    approved = {
        "release_status": "PASS" if land_enabled else "RELEASED_NONLAND_L3_LAND_HOLD",
        "live_sf_tiers_enabled": True,
        "nonland_sf_tiers_enabled": True,
        "land_sf_tiers_enabled": land_enabled,
    }
    working = {"name": "Synthetic case", "h_base": 70, "status": "single", "land": working_land}
    imported = {"name": "Synthetic case", "h_base": 85, "status": "reviewed", "land": imported_land}
    card: dict[str, object] = {
        "oracle_id": _OID,
        "name": "Synthetic case",
        "type_line": type_line if builder_type is None else builder_type,
        "group": "Spell",
    }
    overlay = {_OID: {"type_line": overlay_type}} if overlay_type else {}
    with (
        patch.object(finder.Path, "is_file", lambda p: p.name == finder.DATABASE_NAME),
        patch.object(
            finder.sqlite3,
            "connect",
            side_effect=lambda *_, **__: (
                db_factory() if db_factory else _seed(type_line, colors, layout)
            ),
        ),
        patch.object(finder, "load_local_pool_overlay", return_value=(overlay, None)),
        patch.object(finder, "_load_working_scores", return_value={_OID: working}),
        patch.object(finder.rating_release_gate, "evaluate_release_gate", return_value=approved),
        patch.object(
            finder.rating_release_gate, "load_qualified_ratings", return_value={_OID: imported}
        ),
    ):
        board = finder.finder_pool_board(deck, folder=_SYNTHETIC)
        finder.attach_pool_ratings({"cards": [card]}, [finder.COMMANDERS[deck]], folder=_SYNTHETIC)
    rows = board["rows"]
    if not isinstance(rows, list) or len(rows) > 1:
        raise RuntimeError("expected at most one synthetic Finder row")
    return (rows[0] if rows else None), card


class TestReleaseEligibility(unittest.TestCase):
    def _assert_views(
        self,
        pair: tuple[dict[str, object] | None, dict[str, object]],
        *,
        h: int,
        tier: str | None,
        eligibility: str,
    ) -> None:
        row, card = pair
        if row is None:
            self.fail("expected the historical working row to be visible")
        self.assertEqual((row["h"], row["tier"], row["eligibility_status"]), (h, tier, eligibility))
        self.assertEqual(
            (card["rating_h"], card["rating_tier"], card["rating_eligibility_status"]),
            (h, tier, eligibility),
        )

    def test_raw_catalog_color_provenance_reaches_both_views(self) -> None:
        for deck in finder.COMMANDERS:
            for label, colors, evidence, confirmed in (
                ("explicitly colorless", [], "as_imported", True),
                ("valid green", ["G"], "as_imported", True),
                ("missing", _MISSING_RAW_COLOR, "as_imported", False),
                ("null", None, "as_imported", False),
                ("malformed", ["G", "invalid"], "as_imported", False),
                ("legacy colorless", [], "legacy", False),
                ("wrong value", [], "wrong_normalized_value", False),
                ("wrong source", [], "wrong_source", False),
            ):
                with self.subTest(deck=deck, source=label):
                    pair = _render_both(
                        deck=deck,
                        type_line="Sorcery",
                        colors=colors,
                        imported_land=False,
                        land_enabled=True,
                        db_factory=lambda colors=colors, evidence=evidence: _seed_catalog_from_raw(
                            colors, evidence=evidence
                        ),
                    )
                    self._assert_views(
                        pair,
                        h=85 if confirmed else 70,
                        tier="A" if confirmed else None,
                        eligibility="verified" if confirmed else "unknown",
                    )

    def test_modal_lane_matches_main_queue_in_both_views(self) -> None:
        common = {
            "deck": "tam",
            "type_line": "Sorcery // Land",
            "colors": "G",
            "layout": "modal_dfc",
        }
        self.assertTrue(_is_land_lane_row({"type_line": "Sorcery // Land"}))
        for builder_type in ("Sorcery // Land", "Sorcery"):
            with self.subTest(builder_type=builder_type):
                pair = _render_both(
                    **common,
                    imported_land=True,
                    land_enabled=True,
                    builder_type=builder_type,
                    overlay_type="Sorcery",
                )
                row, _ = pair
                if row is None:
                    self.fail("the qualified modal row must be visible")
                self.assertIs(row["land"], True)
                self._assert_views(pair, h=85, tier="A", eligibility="verified")
        for imported_land in (True, False):
            with self.subTest(imported_land=imported_land):
                self._assert_views(
                    _render_both(**common, imported_land=imported_land, land_enabled=False),
                    h=70,
                    tier=None,
                    eligibility="verified",
                )

    def test_complete_conflict_is_not_treated_as_a_truncated_front(self) -> None:
        self._assert_views(
            _render_both(
                deck="tam",
                type_line="Sorcery // Land",
                colors="G",
                layout="modal_dfc",
                imported_land=True,
                land_enabled=True,
                overlay_type="Sorcery // Enchantment",
            ),
            h=70,
            tier=None,
            eligibility="conflict",
        )

    def test_known_multiface_without_back_is_not_certified_nonland(self) -> None:
        self._assert_views(
            _render_both(
                deck="tam",
                type_line="Sorcery",
                colors="G",
                layout="modal_dfc",
                imported_land=False,
                land_enabled=False,
            ),
            h=70,
            tier=None,
            eligibility="unknown",
        )

    def test_unknown_color_is_not_verified_colorless(self) -> None:
        for deck in ("chulane", "tam"):
            for colors, eligibility, h, tier in (
                (_NO_COLOR_COLUMN, "unknown", 70, None),
                (None, "unknown", 70, None),
                ("?", "unknown", 70, None),
                ("", "verified", 85, "A"),
                ("C", "verified", 85, "A"),
                ("G", "verified", 85, "A"),
            ):
                with self.subTest(deck=deck, colors=colors):
                    self._assert_views(
                        _render_both(
                            deck=deck,
                            type_line="Creature",
                            colors=colors,
                            imported_land=False,
                            land_enabled=False,
                        ),
                        h=h,
                        tier=tier,
                        eligibility=eligibility,
                    )
        row, card = _render_both(
            deck="chulane",
            type_line="Creature",
            colors="B",
            imported_land=False,
            land_enabled=False,
        )
        self.assertIsNone(row)
        self.assertEqual(
            (card["rating_h"], card["rating_tier"], card["rating_eligibility_status"]),
            (70, None, "ineligible"),
        )
