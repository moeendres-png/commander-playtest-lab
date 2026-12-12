"""One real HTTP/SQLite transaction chain: discovery -> selection -> shortlist."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore
from commander_lab.studio import tam_evidence_projection as projection
from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME
from commander_lab.studio.web import create_app
from tests.unit.test_studio_tam_discovery import _card
from tests.unit.test_studio_tam_finder_evidence import DFC, LOOKALIKE, MAIN, TAM, _facts
from tests.unit.test_tam_evidence_order_2254 import FOILTILT, seed_order_source

VIEW = {**MAIN, "draft_stamp": ""}
HEADERS = {"X-Studio": "1"}
DISCOVERY = "/api/tam/discovery"
SHORTLIST = "/api/tam/shortlist"


@pytest.fixture
def bundle(tmp_path):
    folder = tmp_path / "combined"
    path = _facts(folder)
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        land = _card(
            db, 100, "Command Tower", "Land", "{T}: Add one mana of any color.", source=source
        )
        support = _card(
            db, 101, "Oath of Teferi", "Legendary Enchantment", "Exile a permanent.", source=source
        )
        unknown = _card(db, 102, "Fictional Rehearsal", "Sorcery", "Proliferate.", source=source)
        wrong = _card(
            db,
            103,
            "Fictional Reluctance",
            "Sorcery",
            "Proliferate.",
            legal="banned",
            source=source,
        )
        for identity in (land, support, unknown, wrong):
            db.execute(
                "UPDATE scryfall_card SET source_id = ? WHERE oracle_id = ?", (source, identity)
            )
        db.execute(
            "UPDATE scryfall_card SET image_front=?, image_back=? WHERE oracle_id=?",
            (
                "https://cards.scryfall.io/normal/test/front.png",
                "https://evil.invalid/back.png",
                land,
            ),
        )
        db.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "VALUES ('bundle-land', ?, 'Command Tower', '', ?)",
            (land, source),
        )
        db.execute(
            "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, available_lower_bound, "
            "quantity_exact, source_id) VALUES ('bundle-land',0,0,0,0,1,?)",
            (source,),
        )
        today = datetime.now(UTC).date().isoformat()
        db.execute(
            "INSERT INTO tam_cardmarket_guide_snapshot VALUES (1, ?, 'createdAt', ?, 'synthetic', "
            "5, 5, 5, 0, 1, 5)",
            (today, "a" * 64),
        )
        db.executemany(
            "INSERT INTO tam_cardmarket_guide VALUES (?, ?, 'foil', 'syn', '1', 234)",
            [(land, 351), (support, 542), (unknown, 739), (wrong, 987), (LOOKALIKE, 1052)],
        )
        db.execute("INSERT INTO deck_branch VALUES ('tam','other','tam-r1')")
    return folder, path, land, support, unknown, wrong


def _get(client, route, **fields):
    return client.get(route, params={**VIEW, **fields}, headers=HEADERS)


def _db_protected(path):
    with closing(sqlite3.connect(path)) as db:
        return {
            name: db.execute(f"SELECT * FROM {name} ORDER BY 1").fetchall()
            for name in (
                "deck",
                "deck_branch",
                "deck_revision",
                "deck_revision_card",
                "deck_draft",
                "inventory",
                "tam_cardmarket_guide",
                "tam_cardmarket_guide_snapshot",
            )
        }


def test_listing_detail_and_real_mark_reuse_exact_land_and_guide_only_support(bundle):
    folder, path, land, support, unknown, _wrong = bundle
    before = _db_protected(path)
    client = TestClient(create_app(folder), client=("127.0.0.1", 50000))
    lands = _get(client, DISCOVERY, group="lands", facet="guide").json()
    # Command Tower is discussed, not explicitly recommended by that author.
    assert lands["rows"] == []
    assert (
        _get(client, DISCOVERY, group="lands", facet="fixing").json()["rows"][0]["oracle_id"]
        == land
    )
    assert len(lands["tips"]) == 5
    assert all(k not in str(lands) for k in ("eur_cents", "image_front", "bundle-land"))
    supports = _get(client, DISCOVERY, group="support").json()
    assert {row["oracle_id"] for row in supports["rows"]} == {support, unknown}
    for identity, ownership, guide_cents in ((land, "not_owned", 234), (support, "unknown", None)):
        discovery = _get(client, DISCOVERY, oracle_id=identity).json()
        assert discovery["oracle_id"] == identity and discovery["ownership"] == ownership
        assert discovery["guide_notes"] and "eur_cents" not in str(discovery)
        opened = _get(client, SHORTLIST, oracle_id=identity, selection="detail").json()
        assert opened["card"]["oracle_id"] == identity
        assert not any(state["enabled"] for state in opened["states"])
        if guide_cents is None:
            assert opened["guide"] is None
        else:
            assert opened["guide"]["eur_cents"] == guide_cents
            assert opened["card"]["image_front"].startswith("https://cards.scryfall.io/")
            assert opened["card"]["image_back"] is None
        result = client.put(
            SHORTLIST,
            headers=HEADERS,
            json={
                **VIEW,
                "oracle_id": identity,
                "marker": "test",
                "enabled": True,
                "expected_generation": 0,
            },
        )
        assert result.status_code == 200 and result.json()["generation"] == 1
    marks = _get(client, SHORTLIST).json()["cards"]
    assert {row["card"]["oracle_id"] for row in marks} == {land, support}
    assert "eur_cents" not in str(marks)
    assert _get(client, SHORTLIST, branch="other").json()["cards"] == []
    # The original DFC ability path remains eligible and uses the same canonical parent.
    assert (
        _get(client, SHORTLIST, oracle_id=DFC, selection="detail").json()["card"]["oracle_id"]
        == DFC
    )
    assert _db_protected(path) == before


def test_discovery_refuses_foreign_stale_and_noneligible_across_all_routes(bundle):
    folder, path, land, _support, _unknown, wrong = bundle
    before = path.read_bytes()
    client = TestClient(create_app(folder), client=("127.0.0.1", 50000))
    assert client.get(DISCOVERY, params=VIEW).status_code == 403
    assert (
        client.get(
            DISCOVERY, params=VIEW, headers={**HEADERS, "Host": "invalid.example"}
        ).status_code
        == 403
    )
    assert _get(client, DISCOVERY, oracle_id=land, group="lands").status_code == 422
    assert (
        client.get(
            DISCOVERY,
            params=[*VIEW.items(), ("group", "lands"), ("group", "support")],
            headers=HEADERS,
        ).status_code
        == 422
    )
    assert _get(client, DISCOVERY, revision_id="foreign", group="lands").status_code == 403
    assert (
        _get(client, DISCOVERY, deck_id="other", revision_id="other-r", group="lands").status_code
        == 403
    )
    assert _get(client, DISCOVERY, draft_stamp="old", group="lands").status_code == 403
    for identity in (wrong, LOOKALIKE, TAM):
        assert _get(client, DISCOVERY, oracle_id=identity).status_code == 403
        assert _get(client, SHORTLIST, oracle_id=identity, selection="detail").status_code in (
            403,
            404,
        )
        assert client.put(
            SHORTLIST,
            headers=HEADERS,
            json={
                **VIEW,
                "oracle_id": identity,
                "marker": "test",
                "enabled": True,
                "expected_generation": 0,
            },
        ).status_code in (403, 404)
    assert path.read_bytes() == before


def test_discovery_does_not_prepare_missing_store(tmp_path):
    missing = tmp_path / "not-present"
    assert _get(TestClient(create_app(missing)), DISCOVERY, group="lands").status_code == 403
    assert not missing.exists()


@pytest.mark.parametrize(
    ("payload", "stamp"),
    [
        (
            '[{"card_id":"tam-c","quantity":1,"zone":"commander"},'
            '{"card_id":"other-c","quantity":-1,"zone":"main"}]',
            "2026-12-10T00:00:00Z",
        ),
        (
            '[{"card_id":"other-c","card_id":"tam-c","quantity":1,"zone":"commander"}]',
            "2026-12-10T00:00:00Z",
        ),
        ('[{"card_id":"tam-c","quantity":1,"zone":"commander"}]', "not-a-valid-stamp"),
    ],
    ids=("malformed-main-row", "duplicate-commander-key", "malformed-persisted-stamp"),
)
def test_discovery_uses_strict_current_draft_scope_before_reading_any_candidate(
    bundle, monkeypatch, payload, stamp
):
    from contextlib import contextmanager

    from commander_lab.studio import tam_finder_evidence, tam_guides, tam_prices

    folder, path, land, _support, _unknown, _wrong = bundle
    client = TestClient(create_app(folder), client=("127.0.0.1", 50000))
    assert _get(client, DISCOVERY, group="lands").status_code == 200
    assert _get(client, DISCOVERY, oracle_id=land).status_code == 200
    healthy = "2026-12-10T00:00:00Z"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO deck_draft VALUES ('tam','main',?,'tam-r1',?)",
            ('[{"card_id":"tam-c","quantity":1,"zone":"commander"}]', healthy),
        )
    assert _get(client, DISCOVERY, group="lands", draft_stamp=healthy).status_code == 200
    assert _get(client, DISCOVERY, oracle_id=land, draft_stamp=healthy).status_code == 200
    assert (
        _get(client, SHORTLIST, oracle_id=land, selection="detail", draft_stamp=healthy).status_code
        == 200
    )

    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "UPDATE deck_draft SET cards=?, updated_at=? WHERE deck_id='tam'", (payload, stamp)
        )
    before = path.read_bytes()
    statements: list[str] = []
    calls: list[str] = []
    snapshot = tam_finder_evidence.read_snapshot

    @contextmanager
    def trace(*args):
        with snapshot(*args) as db:
            assert db.execute("PRAGMA query_only").fetchone() == (1,)
            assert db.in_transaction and db.total_changes == 0
            db.set_trace_callback(statements.append)
            yield db
            assert db.total_changes == 0

    def unexpected(name, handler):
        def observe(*args, **kwargs):
            calls.append(name)
            return handler(*args, **kwargs)

        return observe

    monkeypatch.setattr(tam_finder_evidence, "read_snapshot", trace)
    monkeypatch.setattr(tam_guides, "load_notes", unexpected("guides", tam_guides.load_notes))
    monkeypatch.setattr(tam_guides, "load_tips", unexpected("tips", tam_guides.load_tips))
    monkeypatch.setattr(
        tam_prices, "selected_finder_price", unexpected("price", tam_prices.selected_finder_price)
    )
    discovery_list = _get(client, DISCOVERY, group="lands", facet="guide", draft_stamp=stamp)
    discovery_card = _get(client, DISCOVERY, oracle_id=land, draft_stamp=stamp)
    selected_card = _get(client, SHORTLIST, oracle_id=land, selection="detail", draft_stamp=stamp)

    assert (discovery_list.status_code, discovery_card.status_code, selected_card.status_code) == (
        403,
        403,
        403 if stamp == healthy else 422,
    )
    assert calls == []
    assert all(
        statement.startswith(
            (
                "SELECT oracle_id FROM scryfall_card WHERE name =",
                "SELECT r.revision_id, r.deck_id",
                "SELECT card_id, quantity FROM deck_revision_card",
                "SELECT oracle_id FROM card",
                "SELECT CASE WHEN length(CAST(cards AS BLOB))",
                "ROLLBACK",
            )
        )
        for statement in statements
    )
    assert path.read_bytes() == before


def test_read_only_role_and_guide_facets_reach_the_native_builder(bundle):
    folder, path, land, *_ = bundle
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        wilds = _card(
            db,
            180,
            "Evolving Wilds",
            "Land",
            "{T}, Sacrifice this land: Find a basic land and put it onto the battlefield tapped.",
            source=source,
        )
        orchard = _card(
            db,
            181,
            "Exotic Orchard",
            "Land",
            "{T}: Add one mana of any color.",
            source=source,
        )
        db.commit()

    before = path.read_bytes()
    client = TestClient(create_app(folder), client=("127.0.0.1", 50000))
    answer = _get(client, DISCOVERY, group="lands", facet="guide")
    assert answer.status_code == 200
    (pick,) = answer.json()["rows"]
    assert pick["oracle_id"] == wilds
    (note,) = pick["guide_notes"]
    assert note["recommendation"]["roles"] == ["conditional_fixing"]
    assert note["source_url"].startswith("https://gametyrant.com/")
    assert _get(client, DISCOVERY, oracle_id=wilds).json()["guide_notes"] == [note]
    assert _get(client, DISCOVERY, group="lands", facet="guide", owned=True).json()["rows"] == []

    conditional = _get(client, DISCOVERY, group="lands", facet="conditional_fixing").json()
    assert [row["oracle_id"] for row in conditional["rows"]] == [wilds, orchard]
    assert conditional["rows"][1]["guide_notes"][0]["relationship"] == "listed_in_example"
    assert conditional["rows"][1]["guide_notes"][0]["recommendation"] is None
    fixing = _get(client, DISCOVERY, group="lands", facet="fixing").json()["rows"]
    assert [row["oracle_id"] for row in fixing] == [land]
    assert _get(client, DISCOVERY, group="lands", facet="unsafe_unknown").status_code == 422
    assert path.read_bytes() == before


def test_attributed_guide_preference_reaches_real_scoped_read_only_route(bundle):
    folder, path, land, *_ = bundle
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        pick = _card(db, 180, "Evolving Wilds", "Land", "Printed effect.", source=source)
    before = path.read_bytes()
    client = TestClient(create_app(folder), client=("127.0.0.1", 50000))
    assert _get(client, DISCOVERY, group="lands").json()["rows"][0]["oracle_id"] == land
    response = _get(client, DISCOVERY, group="lands", sort="guide_first")
    assert response.status_code == 200
    assert response.json()["evidence_order"] == "attributed_guide_only"
    assert [item["oracle_id"] for item in response.json()["rows"]] == [pick, land]
    assert _get(client, DISCOVERY, group="lands", sort="bracket_5").status_code == 422
    assert _get(client, DISCOVERY, oracle_id=pick, sort="guide_first").status_code == 422
    assert _get(client, DISCOVERY, branch="wrong", sort="guide_first").status_code == 403
    assert path.read_bytes() == before


def test_evidence_first_listing_and_attributed_detail_via_http(bundle):
    folder, path, land, _support, _unknown, _wrong = bundle
    cohort = "tam:guide:foiltilt"
    spec = projection._GUIDE_PACKS[2]
    day = spec.day
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        source_id = seed_order_source(db, spec)
        db.execute(
            "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'synthetic')",
            (cohort, TAM_COMMANDER_NAME),
        )
        db.execute(
            "INSERT INTO observation(card_name, metric, cohort, data_class, url, snapshot, "
            "source_id, oracle_id) "
            "VALUES ('Command Tower', 'guide_recommended_cut', ?, ?, 'https://[', ?, ?, ?)",
            (cohort, OBSERVED_THEME_DATA_CLASS, day, source_id, land),
        )
        db.execute(
            "INSERT INTO observation(card_name, metric, cohort, data_class, url, snapshot, "
            "source_id, oracle_id, role, condition) "
            "VALUES ('Command Tower', 'guide_recommendation', ?, ?, ?, ?, ?, ?, 'fixing', ?)",
            (
                cohort,
                OBSERVED_THEME_DATA_CLASS,
                FOILTILT,
                day,
                source_id,
                land,
                "If five colours are needed",
            ),
        )
    before = path.read_bytes()
    client = TestClient(create_app(folder))
    listing = _get(client, DISCOVERY, group="lands", sort="evidence_first")
    assert listing.status_code == 200 and listing.json()["evidence_order"] == "evidence_first"
    row = next(item for item in listing.json()["rows"] if item["oracle_id"] == land)
    assert row["evidence"]["guide_recommended"]
    detail = _get(client, DISCOVERY, oracle_id=land)
    assert detail.status_code == 200 and detail.json()["oracle_id"] == land
    view = detail.json()["evidence"]
    assert view == row["evidence"]
    (guide,) = view["guides"]
    assert guide["condition"] == "If five colours are needed" and guide["retrieved_at"] == day
    assert guide["snapshot_ref"] and guide["source"] == "foiltilt"
    assert "key" not in view and "guide_component" not in view and source_id not in repr(view)
    assert path.read_bytes() == before


def test_frozen_public_b4_import_reaches_real_scoped_read_only_route(bundle, tmp_path):
    import json
    from pathlib import Path

    from commander_lab.studio.tam_evidence_import import import_tam_evidence_datasets

    folder, path, land, *_ = bundle
    spec = projection._EDHREC_SOURCES[4]
    fixture = (
        Path(__file__).resolve().parents[2] / "data/research/tam_evidence_20261211" / spec.title
    )
    raw = fixture.read_bytes()
    source_dir = tmp_path / "public-evidence"
    source_dir.mkdir()
    (source_dir / spec.title).write_bytes(raw)
    (tower,) = [row for row in json.loads(raw)["rows"] if row["card"] == "Command Tower"]
    with closing(StudioStore.open(folder)) as store:
        import_tam_evidence_datasets(store, source_dir)
    before = path.read_bytes()
    client = TestClient(create_app(folder))
    listing = _get(client, DISCOVERY, group="lands", sort="evidence_first")
    assert listing.status_code == 200 and listing.json()["evidence_order"] == "evidence_first"
    row = next(item for item in listing.json()["rows"] if item["oracle_id"] == land)
    detail = _get(client, DISCOVERY, oracle_id=land)
    assert detail.status_code == 200 and detail.json()["evidence"] == row["evidence"]
    view = row["evidence"]
    assert view["winning_bracket"] == 4 and view["winning_source"] == "edhrec"
    (b4,) = view["cohorts"]
    assert (b4["n"], b4["total"]) == (tower["num_decks"], tower["potential_decks"])
    assert b4["snapshot_date"] == spec.day and b4["snapshot_ref"]
    assert spec.digest not in repr(view) and path.read_bytes() == before
