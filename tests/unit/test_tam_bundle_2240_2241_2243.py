"""One real HTTP/SQLite transaction chain: discovery -> selection -> shortlist."""

from __future__ import annotations

import re
import shutil
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, catalog, tam_discovery
from commander_lab.studio import tam_evidence_projection as projection
from commander_lab.studio import tam_finder_evidence as finder_evidence
from commander_lab.studio import tam_walker_fit as fit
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
    assert _get(TestClient(create_app(missing)), DISCOVERY, group="lands").status_code == 503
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
    assert [item["name"] for item in response.json()["rows"]] == [
        "Evolving Wilds",
        "Command Tower",
        "Synthetic Basic",
    ]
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


def test_reviewed_walker_fit_records_are_complete():
    entries = fit._BY_ID
    assert len(entries) == len(fit._RECORDS) == 13
    for oid, entry in entries.items():
        assert finder_evidence._ORACLE_ID.fullmatch(oid)
        assert re.fullmatch(r"[0-9a-f]{64}", entry.oracle_sha256)
        assert entry.fit["source_kind"] in ("positive", "conditional", "contextual", "reuse")
        checked = entry.fit["source_checked_on"]
        assert finder_evidence._date(checked) == checked
        assert finder_evidence._https(entry.fit["source_url"])
        assert finder_evidence._https(entry.fit["mechanics_url"])
        assert entry.name and all(
            value for key, value in entry.fit.items() if key != "first_compare"
        )
    assert len(fit.priority_ids()) == 6
    assert sum(entry.fit["source_kind"] == "positive" for entry in entries.values()) == 4
    torch = next(
        entry.fit for entry in entries.values() if entry.name == "Chandra, Torch of Defiance"
    )
    assert "immediately during resolution" in torch["benefit_en"]
    assert "sofort bei Verrechnung" in torch["benefit_de"]
    assert "costs and explicit restrictions" in torch["limit_en"]
    assert "ausdrückliche Einschränkungen" in torch["limit_de"]
    assert torch["mechanics_url"].endswith("kaladesh-release-notes-2016-09-16")
    legacy = next(
        entry.fit for entry in entries.values() if entry.name == "Chandra, Legacy of Fire"
    )
    assert "end of this turn at normal timing" in legacy["benefit_en"]
    assert "bis Zugende zu den üblichen Zeiten" in legacy["benefit_de"]
    assert legacy["mechanics_url"].endswith("commander-masters-release-notes")
    grist = next(entry.fit for entry in entries.values() if entry.name == "Grist, the Hunger Tide")
    assert "each opponent lose life" in grist["benefit_en"]
    assert "jeden Gegner Leben verlieren" in grist["benefit_de"]
    hero = next(
        entry.fit for entry in entries.values() if entry.name == "Teferi, Hero of Dominaria"
    )
    assert hero["mechanics_url"] == "https://scryfall.com/card/dom/207/teferi-hero-of-dominaria"


def test_reviewed_walker_fit_exact_route_is_display_only(bundle, monkeypatch):
    folder, path, *_ = bundle
    primary = "0efb0d7e-dea0-4817-a243-15066e9ef333"
    role = "51eae7ff-fed9-4afe-8053-7690379449dd"
    good, other = fit._BY_ID[primary], fit._BY_ID[role]
    # Exercise the real local route using an exact synthetic Oracle revision.
    # The static seal and the production fingerprints are checked separately.
    printed = "+1: Create a token."
    mocked = {
        key: replace(record, oracle_sha256=fit._fingerprint(printed))
        for key, record in ((primary, good), (role, other))
    }
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        ids = (
            (primary, good.name, printed),
            (role, other.name, printed),
            (None, "Unreviewed Walker", printed),
        )
        for n, (oracle_id, name, text) in enumerate(ids, start=200):
            seeded = _card(db, n, name, "Legendary Planeswalker — Example", text, source=source)
            if oracle_id is not None:
                db.execute(
                    "UPDATE scryfall_card SET oracle_id=? WHERE oracle_id=?", (oracle_id, seeded)
                )
    before = path.read_bytes()
    monkeypatch.setattr(fit, "_BY_ID", mocked)
    with TestClient(create_app(folder)) as client:
        catalog = _get(client, DISCOVERY, group="planeswalkers", facet="all").json()
        assert catalog["fit_shortlist"] == [{"oracle_id": primary, "name": good.name}]
        assert {row["name"] for row in catalog["rows"]} >= {
            good.name,
            other.name,
            "Unreviewed Walker",
        }
        assert all("walker_fit" not in row for row in catalog["rows"])
        for scope_filter in (
            {"owned": True},
            {"query": "Grist"},
            {"facet": "guide"},
            {"offset": 20},
            {"group": "lands"},
        ):
            assert "fit_shortlist" not in _get(client, DISCOVERY, **scope_filter).json()
        visible = _get(client, DISCOVERY, oracle_id=primary)
        assert visible.status_code == 200
        detail = visible.json()
        assert detail["walker_fit"] == good.fit
        assert detail["walker_fit"]["source_checked_on"] == "2026-12-12"
        assert not detail["guide_notes"]
        assert _get(client, DISCOVERY, oracle_id=role).json()["walker_fit"] == other.fit
        assert not other.fit["first_compare"]
        assert _get(client, DISCOVERY, oracle_id=primary, branch="wrong").status_code == 403
        assert "fit_shortlist" not in _get(client, DISCOVERY, revision_id="stale").json()
        unknown = next(
            row["oracle_id"] for row in catalog["rows"] if row["name"] == "Unreviewed Walker"
        )
        assert "walker_fit" not in _get(client, DISCOVERY, oracle_id=unknown).json()
        monkeypatch.setattr(fit, "_BY_ID", {})
        unchanged = _get(client, DISCOVERY, group="planeswalkers", facet="all").json()
        assert unchanged == {key: value for key, value in catalog.items() if key != "fit_shortlist"}
    assert path.read_bytes() == before

    # Exact Oracle ID alone is not a match for a renamed or revised local card.
    monkeypatch.setattr(fit, "_BY_ID", mocked)
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        db.execute(
            "UPDATE scryfall_card SET oracle_text=? WHERE oracle_id=?", ("New rules.", primary)
        )
        db.execute("UPDATE scryfall_card SET name=? WHERE oracle_id=?", ("New name", role))
    changed = path.read_bytes()
    with TestClient(create_app(folder)) as client:
        assert "walker_fit" not in _get(client, DISCOVERY, oracle_id=primary).json()
        assert "walker_fit" not in _get(client, DISCOVERY, oracle_id=role).json()
        assert "fit_shortlist" not in _get(client, DISCOVERY).json()
    assert path.read_bytes() == changed


@pytest.mark.parametrize("locale", ("en", "de"))
def test_reviewed_walker_fit_entering_and_leaving_catalog_never_fetches_sources(locale):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    static = (
        Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static/tam_discovery.js"
    )
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const [path, locale] = process.argv.slice(1);
const copy = (en, de) => locale === "de" ? de : en;
const currentScope = {deck_id:"tam",branch:"A",revision_id:"R",draft_stamp:"stamp",epoch:9};
const document = {activeElement:null};
const noNetwork = () => {throw new Error("Unexpected non-Studio request");};
const engine = vm.runInNewContext(fs.readFileSync(path,"utf8") + String.fromCharCode(10) + "StudioTamDiscovery",
  {document, URLSearchParams, fetch:noNetwork, XMLHttpRequest:noNetwork, StudioLocale:{text:copy}});
function h(tag, attrs, ...children) {
  return {tag, attrs, children, isConnected:true, events:{},
    value:attrs.value ?? (tag === "select" ? children[0].attrs.value : ""), checked:false,
    get textContent() {return this.children.filter(Boolean).map(x =>
      typeof x === "string" ? x : x.textContent).join(" ");},
    set textContent(value) {this.replaceChildren(value);},
    replaceChildren(...parts) {
      if (this.attrs.class === "tam-selection") {
        assert.ok(parts.every(part => part !== null), "Native replaceChildren would render a null text node");
      }
      this.children=parts;
    },
    append(...parts) {this.children.push(...parts);},
    contains(child) {return this === child || this.children.some(x => x?.contains?.(child));},
    setAttribute(key,value) {this.attrs[key]=value;},
    removeAttribute(key) {delete this.attrs[key];},
    focus() {document.activeElement=this;},
    addEventListener(key,listener) {this.events[key]=listener;}};
}
const find = (node, pred) => !node?.tag ? null : pred(node) ? node
  : node.children.map(child => find(child,pred)).find(Boolean);
const tick = () => new Promise(resolve => setImmediate(resolve));
const calls = [];
let reviewed = true;
const card = {oracle_id:"reviewed", name:"Reviewed Walker", type_line:"Planeswalker", groups:["planeswalkers"],
  guide_notes:[], facts:[], inclusion:[], ownership:"unknown", oracle_text:"Some rules."};
const app = engine.mount({h, scope:()=>currentScope, live:()=>true, api:async url => {
  const parsed = new URL(url,"http://localhost");
  assert.equal(parsed.pathname,"/api/tam/discovery");
  const q = Object.fromEntries(parsed.searchParams);
  calls.push(q);
  if (q.oracle_id && !reviewed) return card;
  if (q.oracle_id) return {...card, walker_fit:{first_compare:true, benefit_en:"EN benefit",
    benefit_de:"DE Nutzen", limit_en:"EN limitation", limit_de:"DE Grenze",
    source_kind:"positive", source_url:"https://guide.example/exact", source_title:"Original guide",
    mechanics_url:"https://rules.example/exact", reviewed_on:"2026-12-12"}};
  const answer={rows:[card],next_offset:null,limited:false};
  return q.group==="planeswalkers" && q.facet==="all" && !q.query && q.owned==="false"
    ? {...answer,fit_shortlist:[card]} : answer;
}});
const locate = (pred) => find(app.panel,pred);
const press = async n => {n.focus(); n.attrs.onclick({currentTarget:n}); await tick();};
(async () => {
  app.open(); await tick();
  assert.equal(calls.length,1);
  const strip = locate(n => n.attrs.class?.includes("tam-fit-shortlist"));
  assert.ok(!strip.hidden && !strip.open);
  assert.match(strip.children[0].textContent, copy(/Reviewed TAM fit/, /Geprüfter TAM-Fit/));
  const shortcut = find(strip, n => n.tag==="button");
  await press(shortcut);
  assert.equal(calls.length,2);
  assert.deepEqual(calls[1],{deck_id:"tam",branch:"A",revision_id:"R",draft_stamp:"stamp",oracle_id:"reviewed"});
  const note = locate(n => n.attrs.class?.includes("tam-walker-fit"));
  assert.match(note.textContent, copy(/EN benefit.*EN limitation/, /DE Nutzen.*DE Grenze/));
  assert.match(note.textContent, copy(/not measured large-table performance/, /keine Messung für große Runden/));
  const link = find(note,n => n.tag==="a");
  assert.equal(link.attrs.href,"https://guide.example/exact");
  assert.equal(link.attrs.referrerpolicy,"no-referrer");
  assert.equal(link.attrs.onclick,undefined);
  assert.ok(!find(note,n => ["script","img","iframe","link"].includes(n.tag)));
  const detail = locate(n => n.attrs.class === "tam-selection");
  const unreviewedCopy = copy("Specific Tam job not reviewed.","Spezifische Tam-Aufgabe noch nicht geprüft.");
  assert.ok(!detail.textContent.includes(unreviewedCopy));
  assert.doesNotMatch(detail.textContent, /\bnull\b/);
  await press(locate(n => n.tag==="button" && n.textContent===copy("My collection","Meine Sammlung")));
  assert.ok(strip.hidden && !strip.children.length);
  await press(shortcut); // capture held by an outdated render: cannot send a request
  assert.equal(calls.length,3);
  await press(locate(n => n.tag==="button" && n.textContent===copy("My collection","Meine Sammlung")));
  assert.ok(!strip.hidden);
  reviewed = false;
  await press(locate(n => n.attrs.class === "tam-result-card"));
  const unreviewedShown = detail.textContent.includes(unreviewedCopy);
  assert.ok(unreviewedShown);
  assert.equal(locate(n => n.attrs.class?.includes("tam-walker-fit")), undefined);
  assert.doesNotMatch(detail.textContent, /\bnull\b/);
  currentScope.revision_id="changed"; app.recheck();
  assert.ok(strip.hidden && !strip.children.length);
  const detailCleared = detail.textContent.includes(copy("Inspect a card", "Karte ansehen"))
    && !detail.textContent.includes(card.name) && !detail.textContent.includes(unreviewedCopy);
  assert.ok(detailCleared);
  assert.doesNotMatch(detail.textContent, /\bnull\b/);
  assert.equal(calls.length,5);
  console.log("locale=" + locale + " studio_requests=" + calls.length
    + " unreviewed=" + unreviewedShown + " shortlist_hidden=" + strip.hidden
    + " shortlist_children=" + strip.children.length + " detail_cleared=" + detailCleared);
})().catch(err => { console.error(err); process.exitCode=1; });
"""
    result = subprocess.run(
        [node, "-e", script, str(static), locale],
        check=True,
        timeout=15,
        capture_output=True,
        text=True,
    )
    assert result.stdout == (
        f"locale={locale} studio_requests=5 unreviewed=true "
        "shortlist_hidden=true shortlist_children=0 detail_cleared=true\n"
    )


def test_opt_in_legal_catalog_and_selected_detail_share_exact_membership(bundle):
    folder, path, *_ = bundle
    with closing(sqlite3.connect(path)) as db, db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        vanilla = _card(db, 701, "Ordinary Witness", "Creature — Bear", "", source=source)
        record = {
            "oracle_id": vanilla,
            "id": vanilla,
            "name": "Ordinary Witness",
            "layout": "normal",
            "type_line": "Creature — Bear",
        }
        assert catalog._row({**record, "oracle_text": ""}, source)[8] == ""
        assert catalog._row(record, source)[8] is None
        assert catalog._row({**record, "card_faces": [{"oracle_text": ""}, {}]}, source)[8] is None
        banned = _card(
            db, 702, "Ordinary Witness Banned", "Creature", "", legal="banned", source=source
        )
        token = _card(db, 703, "Ordinary Witness Token", "Creature", "", source=source)
        db.execute("UPDATE scryfall_card SET layout='token' WHERE oracle_id=?", (token,))
        meld = _card(db, 704, "Ordinary Witness Meld", "Creature", "", source=source)
        db.execute("UPDATE scryfall_card SET layout='meld' WHERE oracle_id=?", (meld,))
        incomplete = _card(db, 705, "Ordinary Witness Missing Text", "Creature", "", source=source)
        db.execute("UPDATE scryfall_card SET oracle_text=NULL WHERE oracle_id=?", (incomplete,))
        _card(db, 706, "Name-only control", "Creature", "Ordinary Witness", source=source)
    before = path.read_bytes()
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        blank = _get(client, DISCOVERY, group="catalog", query=" ").json()
        assert vanilla in [row["oracle_id"] for row in blank["rows"]]
        short = _get(client, DISCOVERY, group="catalog", query="O").json()
        assert vanilla in [row["oracle_id"] for row in short["rows"]]
        assert blank["limited"] is False and short["limited"] is False
        assert not _get(client, DISCOVERY, group="support", query="Ordinary Witness").json()["rows"]
        result = _get(client, DISCOVERY, group="catalog", query="ordinary witness")
        assert result.status_code == 200
        assert [(r["oracle_id"], r["groups"], r["ownership"]) for r in result.json()["rows"]] == [
            (vanilla, [], "unknown")
        ]
        assert "evidence_order" not in result.json() and "tips" not in result.json()
        assert not _get(
            client, DISCOVERY, group="catalog", query="ordinary witness", owned=True
        ).json()["rows"]
        detail = _get(client, DISCOVERY, oracle_id=vanilla)
        assert detail.status_code == 200
        assert detail.json()["oracle_text"] == "" and detail.json()["groups"] == []
        selected = _get(client, SHORTLIST, oracle_id=vanilla, selection="detail")
        assert selected.status_code == 200 and selected.json()["card"]["oracle_id"] == vanilla
        assert not selected.json()["purchase_eligible"] and selected.json()["guide"] is None
        for invalid in (TAM, banned, token, meld, incomplete, LOOKALIKE):
            assert _get(client, DISCOVERY, oracle_id=invalid).status_code == 403
            assert _get(client, SHORTLIST, oracle_id=invalid, selection="detail").status_code in (
                403,
                404,
            )
        for clause in ({"sort": "evidence_first"}, {"facet": "multiplayer"}):
            assert (
                _get(
                    client, DISCOVERY, group="catalog", query="Ordinary Witness", **clause
                ).status_code
                == 422
            )
        assert (
            _get(
                client, DISCOVERY, group="catalog", query="Ordinary Witness", revision_id="stale"
            ).status_code
            == 403
        )
    assert path.read_bytes() == before


def test_catalog_pages_past_scan_limit_and_exact_name_reaches_later_card(bundle, monkeypatch):
    folder, path, *_ = bundle
    with closing(sqlite3.connect(path)) as db, db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        values = [
            _card(db, 712 + i, f"Common Filler {i:02}", "Creature", "", source=source)
            for i in range(25)
        ]
        last = _card(db, 737, "Common Unusual Match", "Creature", "", source=source)
    monkeypatch.setattr(tam_discovery, "SCAN_LIMIT", 3)
    before = path.read_bytes()
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        first = _get(client, DISCOVERY, group="catalog", query="common").json()
        assert first["limited"] is False and first["next_offset"] == 20
        assert [row["oracle_id"] for row in first["rows"]] == values[:20]
        second = _get(client, DISCOVERY, group="catalog", query="common", offset=20).json()
        assert second["limited"] is False and second["next_offset"] is None
        assert [row["oracle_id"] for row in second["rows"]] == [*values[20:], last]
        assert _get(client, DISCOVERY, group="catalog", query="common").json() == first
        exact = _get(client, DISCOVERY, group="catalog", query="Common Unusual Match").json()
        assert exact["limited"] is False and [row["oracle_id"] for row in exact["rows"]] == [last]
        assert _get(client, DISCOVERY, oracle_id=last).json()["oracle_id"] == last
    assert path.read_bytes() == before


def test_catalog_meld_fronts_and_results_without_price_or_ownership_guesses(bundle):
    folder, path, *_ = bundle
    fronts = {
        "Argoth, Sanctum of Nature": "{T}: Add {G}.",
        "Hanweir Battlements": "{T}: Add {C}.",
    }
    results = (
        "Brisela, Voice of Nightmares",
        "Chittering Host",
        "Hanweir, the Writhing Township",
        "Mishra, Lost to Phyrexia",
        "Titania, Gaea Incarnate",
        "Urza, Planeswalker",
    )
    with closing(sqlite3.connect(path)) as db, db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        front_ids = {
            name: _card(db, 749 + i, name, "Land", text, source=source)
            for i, (name, text) in enumerate(fronts.items())
        }
        result_ids = {
            name: _card(db, 760 + i, name, "Creature", "Fixture combined result.", source=source)
            for i, name in enumerate(results)
        }
        unproven = _card(db, 770, "Unproven Meld", "Planeswalker", "+1: Fixture.", source=source)
        result_ids["Unproven Meld"] = unproven
        db.executemany(
            "UPDATE scryfall_card SET layout='meld', mana_cost=NULL WHERE oracle_id=?",
            [(v,) for v in [*front_ids.values(), *result_ids.values()]],
        )
        db.execute(
            "UPDATE scryfall_card SET mana_cost='{4}' WHERE oracle_id=?",
            (result_ids["Chittering Host"],),
        )
    before = path.read_bytes()
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        for name, oracle in front_ids.items():
            rows = _get(client, DISCOVERY, group="catalog", query=name).json()["rows"]
            assert [row["oracle_id"] for row in rows] == [oracle]
            assert _get(client, DISCOVERY, oracle_id=oracle).json()["groups"] == ["lands"]
            selected = _get(client, SHORTLIST, oracle_id=oracle, selection="detail").json()
            assert selected["card"]["oracle_id"] == oracle and not selected["purchase_eligible"]
        for name, oracle in result_ids.items():
            assert not _get(client, DISCOVERY, group="catalog", query=name).json()["rows"]
            assert _get(client, DISCOVERY, oracle_id=oracle).status_code == 403
            assert _get(client, SHORTLIST, oracle_id=oracle, selection="detail").status_code == 404
    assert path.read_bytes() == before


def test_catalog_known_nonowned_does_not_gain_legacy_price_or_budget_access(bundle, monkeypatch):
    from commander_lab.studio import tam_prices

    folder, path, *_ = bundle
    name = "Synthetic Greengrove Journey"  # Not an authored guide admission.
    with closing(sqlite3.connect(path)) as db, db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        id_type = _card(db, 771, name, "Sorcery", "Fixture searches a land.", source=source)
        db.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "VALUES ('test-unreviewed', ?, ?, '', ?)",
            (id_type, name, source),
        )
        db.execute(
            "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, available_lower_bound, "
            "quantity_exact, source_id) VALUES ('test-unreviewed',0,0,0,0,1,?)",
            (source,),
        )

    def unexpected_price(*args, **kwargs):
        pytest.fail("catalog-only identity reached a gated price reader")

    monkeypatch.setattr(tam_prices, "budget_peer_id", unexpected_price)
    monkeypatch.setattr(tam_prices, "selected_finder_price", unexpected_price)
    monkeypatch.setattr(tam_prices, "selected_finder_alternative", unexpected_price)
    before = path.read_bytes()
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        (row,) = _get(client, DISCOVERY, group="catalog", query=name).json()["rows"]
        assert row["oracle_id"] == id_type and row["ownership"] == "not_owned"
        assert row["guide_notes"] == [] and row["groups"] == []
        selected = _get(client, SHORTLIST, selection="detail", oracle_id=id_type).json()
        assert selected["card"]["oracle_id"] == id_type and selected["guide"] is None
        assert selected["purchase_eligible"] is selected["budget_available"] is False
        assert _get(client, SHORTLIST, selection="budget", oracle_id=id_type).json() == {
            "oracle_id": id_type,
            "alternative": None,
        }
    assert path.read_bytes() == before


def test_catalog_identity_conflict_is_not_excused_by_a_classified_walker(bundle):
    folder, path, *_ = bundle
    with closing(sqlite3.connect(path)) as db, db:
        source = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (TAM,)
        ).fetchone()[0]
        walker = _card(
            db, 772, "Conflicted Walker", "Planeswalker", "+1: Draw a card.", source=source
        )
        foreign = _card(db, 773, "Otherwise Exact Walker", "Planeswalker", "0: Tap.", source=source)
        db.executemany(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "VALUES (?, ?, ?, '', ?)",
            [
                ("test-contradict-id", walker, "Conflicting local name", source),
                ("test-contradict-name", TAM, "Otherwise Exact Walker", source),
            ],
        )
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        for oracle, name in ((walker, "Conflicted Walker"), (foreign, "Otherwise Exact Walker")):
            assert not _get(client, DISCOVERY, group="catalog", query=name).json()["rows"]
            assert not _get(client, DISCOVERY, group="planeswalkers", query=name).json()["rows"]
            assert _get(client, DISCOVERY, oracle_id=oracle).status_code == 403
            assert _get(client, SHORTLIST, oracle_id=oracle, selection="detail").status_code == 404
