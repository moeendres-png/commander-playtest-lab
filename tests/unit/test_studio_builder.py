"""Studio deck builder: public card data, read models, drafts and the local web application.

All data here is synthetic.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import (
    RevisionCard,
    StudioStore,
    builder,
    catalog,
    create_revision,
    importers,
    roles,
    universe,
    universe_view,
)
from commander_lab.studio.decks import (
    export_text,
    lab_snapshot,
    list_rows,
    parse_decklist_text,
    revision_rows,
    validate_rows,
)
from commander_lab.studio.gc_band import GC_BAND_0
from commander_lab.studio.images import cached_image, image_address
from commander_lab.studio.store import SCHEMA_VERSION
from commander_lab.studio.web import create_app
from tests.unit.test_studio_store import (
    _card_row,
    _register_row,
    _synthetic_cards,
    _workbook,
    _write_csv,
)

IMAGE = "https://cards.scryfall.io/normal/front/a/b/{}.jpg"


def _public(name: str, colors: list[str], type_line: str, **extra: object) -> dict[str, object]:
    slug = name.casefold().replace(" ", "-").replace("/", "")
    card: dict[str, object] = {
        "id": f"print-{slug}",
        "oracle_id": f"oracle-{slug}",
        "name": name,
        "layout": "normal",
        "mana_cost": "{1}{G}",
        "cmc": 2.0,
        "type_line": type_line,
        "oracle_text": "",
        "color_identity": colors,
        "legalities": {"commander": "legal"},
        "keywords": [],
        "image_uris": {"normal": IMAGE.format(slug)},
    }
    card.update(extra)
    return card


def _public_file(path: Path) -> Path:
    cards = [
        _public("Test Commander", ["G", "U", "W"], "Legendary Creature — Human Druid"),
        _public("Forest", ["G"], "Basic Land — Forest", mana_cost="", cmc=0.0, produced_mana=["G"]),
        _public("Red Outsider", ["R"], "Creature — Goblin"),
        _public("Banned Relic", [], "Artifact", legalities={"commander": "banned"}),
        _public("Unverified Charm", ["U"], "Instant"),
        # the workbook says G; the public data says GW
        _public("Reserved Bear", ["G", "W"], "Creature — Bear"),
        _public("Swarm Rat", ["W"], "Creature — Rat",
                oracle_text="A deck can have any number of cards named Swarm Rat."),
        _public("Token Thing", ["G"], "Token Creature", layout="token"),
        {
            "id": "print-two-face",
            "oracle_id": "oracle-two-face",
            "name": "Filler 00 // Hidden Back",
            "layout": "transform",
            "cmc": 3.0,
            "type_line": "Creature — Wolf // Land",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "card_faces": [
                {"name": "Filler 00", "mana_cost": "{2}{G}", "oracle_text": "Front.",
                 "image_uris": {"normal": IMAGE.format("two-face-front")}},
                {"name": "Hidden Back", "mana_cost": "", "oracle_text": "Back.",
                 "image_uris": {"normal": IMAGE.format("two-face-back")}},
            ],
        },
    ]  # fmt: skip
    cards += [_public(f"Filler {i:02d}", ["GWU"[i % 3]], "Creature") for i in range(1, 70)]
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("[\n" + ",\n".join(json.dumps(card) for card in cards) + "\n]\n")
    return path


def _fill(store: StudioStore, folder: Path) -> dict[str, object]:
    importers.import_inventory_workbook(store, _workbook(folder / "cards.xlsx", _synthetic_cards()))
    register = _write_csv(
        folder / "register.csv",
        [
            _register_row("d1", "community"),
            _register_row("d2", "community"),
            _register_row("d3", "turnier_cedh"),
            _register_row("d4", "community", duplicate_of="d1"),
        ],
    )
    rows = [
        {**_card_row("d1", "Forest", 30), "oracle_id": "oracle-forest"},
        {**_card_row("d1", "Swarm Rat"), "oracle_id": "oracle-swarm-rat"},
        {**_card_row("d2", "Forest", 36), "oracle_id": "oracle-forest"},
        {**_card_row("d3", "Swarm Rat"), "oracle_id": "oracle-swarm-rat"},
        {**_card_row("d3", "Unknown Card"), "oracle_id": ""},
        {**_card_row("d4", "Swarm Rat"), "oracle_id": "oracle-swarm-rat"},
    ]
    importers.import_corpus_register(store, register)
    importers.import_corpus_cards(store, _write_csv(folder / "cards.csv", rows))
    report = catalog.import_scryfall_oracle(store, _public_file(folder / "oracle.jsonl.gz"))
    cohort = _write_csv(folder / "cohort.csv", [{"deck_id": "d1"}, {"deck_id": "nope"}])
    assert catalog.import_cohort(store, cohort, cohort="picked") == {
        "cohort": "picked",
        "decks": 1,
        "unknown_decks": 1,
    }
    store.bind_unbound("Test Commander")
    return report


@pytest.fixture
def studio(tmp_path: Path) -> StudioStore:
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    return store


def _deck() -> list[RevisionCard]:
    cards = [RevisionCard("card:project:0001", 1, "commander")]
    cards += [RevisionCard(f"card:project:{100 + i:04d}") for i in range(70)]
    cards.append(RevisionCard("card:project:0002", 29))
    return cards


def test_public_card_data_links_the_collection_and_reports_differences(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    report = _fill(store, tmp_path)
    assert report["oracle_cards"] == 77  # the token is left out
    assert report["linked"] == 77
    assert report["unlinked"] == []
    assert report["fact_differences"] == [
        {"oracle_name": "Reserved Bear", "field": "color_identity", "workbook": "G",
         "public": "WG"},
    ]  # fmt: skip
    fact = store.connection.execute(
        "SELECT * FROM card_fact WHERE oracle_name = 'Filler 00'"
    ).fetchone()
    assert fact["engine_name"] == "Filler 00"
    assert fact["fact_source"] == "scryfall"
    assert fact["mana_cost"] == "{2}{G}"
    assert fact["image_back"] == IMAGE.format("two-face-back")
    # the public legality wins over an unknown workbook value
    charm = store.connection.execute(
        "SELECT commander_legal FROM card_fact WHERE oracle_name = 'Unverified Charm'"
    ).fetchone()
    assert charm["commander_legal"] == 1


def test_an_older_store_is_upgraded_in_place(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    store.connection.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")
    store.connection.commit()
    store.close()
    again = StudioStore.open(tmp_path)
    row = again.connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    assert row["value"] == str(SCHEMA_VERSION)
    assert again.count("scryfall_card") == 0


def test_pool_carries_counts_with_denominators(studio: StudioStore) -> None:
    pool = builder.pool_cards(studio, ["Test Commander"])
    assert pool["identity"] == "WUG"
    assert pool["cohorts"] == {"all": 3, "community": 2, "turnier_cedh": 1, "picked": 1}
    cards = {card["name"]: card for card in pool["cards"]}  # type: ignore[union-attr]
    assert "Banned Relic" not in cards
    assert "Red Outsider" not in cards
    assert cards["Swarm Rat"]["decks"] == {"all": 2, "community": 1, "turnier_cedh": 1, "picked": 1}
    assert cards["Forest"]["basic"] is True
    assert cards["Forest"]["group"] == "Land"
    assert cards["Filler 00"]["has_back"] is True
    assert cards["Filler 01"]["decks"] == {}
    assert cards["Filler 01"]["edhrec"] is None
    with pytest.raises(KeyError):
        builder.pool_cards(studio, ["Nobody"])


def test_source_deck_shapes_leave_out_unresolved_decks(studio: StudioStore) -> None:
    shapes = {shape["cohort"]: shape for shape in builder.cohort_shapes(studio, ["Test Commander"])}
    assert shapes["all"]["decks"] == 3
    assert shapes["all"]["decks_counted"] == 2
    assert shapes["community"]["lands"] == {"median": 33.0, "p25": 31.5, "p75": 34.5}
    assert shapes["turnier_cedh"]["decks_counted"] == 0
    assert "lands" not in shapes["turnier_cedh"]
    assert shapes["picked"]["decks"] == 1


def test_deck_shape_and_check_work_on_an_unsaved_list(studio: StudioStore) -> None:
    rows = list_rows(studio, _deck())
    assert validate_rows(rows) == []
    shape = builder.deck_shape(rows)
    assert shape["cards"] == 100
    assert shape["lands"] == 29
    assert shape["nonland"] == 70
    assert shape["mana_sources"] == {"G": 29}
    assert shape["curve"]["2"] == 69  # type: ignore[index]
    assert shape["curve"]["3"] == 1  # type: ignore[index]
    assert shape["pips"] == {"G": 70}
    too_many = [*_deck(), RevisionCard("card:project:0003")]
    codes = {issue.code for issue in validate_rows(list_rows(studio, too_many))}
    assert codes == {"deck_size", "color_identity"}


def test_snapshot_uses_the_engine_name(studio: StudioStore) -> None:
    revision = create_revision(studio, deck_id="test", name="Test", cards=_deck())
    names = {card["oracle_name"] for card in lab_snapshot(studio, revision)["cards"]}  # type: ignore[union-attr]
    assert "Filler 00" in names


def test_drafts_marks_and_listing(studio: StudioStore) -> None:
    revision = create_revision(studio, deck_id="test", name="Test", cards=_deck())
    assert builder.read_draft(studio, "test", "main") is None
    builder.write_draft(studio, "test", "main", _deck()[:5], revision)
    draft = builder.read_draft(studio, "test", "main")
    assert draft is not None
    assert len(draft["cards"]) == 5  # type: ignore[arg-type]
    listed = builder.list_decks(studio)
    assert listed[0]["branches"][0]["has_draft"] == 1  # type: ignore[index]
    builder.drop_draft(studio, "test", "main")
    assert builder.read_draft(studio, "test", "main") is None
    builder.set_mark(studio, "card:project:0007", favorite=True, excluded=False, note="try it")
    pool = builder.pool_cards(studio, ["Test Commander"])
    rat = next(card for card in pool["cards"] if card["name"] == "Swarm Rat")  # type: ignore[union-attr]
    assert (rat["favorite"], rat["note"]) == (True, "try it")
    with pytest.raises(KeyError):
        builder.set_mark(studio, "card:project:9999", favorite=True, excluded=False, note="")
    assert builder.history(studio, "test")[0]["cards"] == 100


def test_images_come_from_the_cache_and_only_from_the_image_host(
    studio: StudioStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("no network in tests")

    monkeypatch.setattr("urllib.request.urlopen", no_network)
    assert image_address(studio, "card:project:0002") == (
        "oracle-forest",
        IMAGE.format("forest"),
    )
    assert image_address(studio, "card:project:0002", "back") is None
    assert cached_image(studio, "card:project:0002", fetch=False) is None
    assert studio.path is not None
    assert not (studio.path.parent / "images").exists()
    studio.connection.execute(
        "UPDATE scryfall_card SET image_front = 'https://example.invalid/x.jpg' "
        "WHERE oracle_id = 'oracle-swarm-rat'"
    )
    assert image_address(studio, "card:project:0007") is None  # foreign host is rejected
    assert cached_image(studio, "card:project:0007") is None


def test_web_application_round_trip(studio: StudioStore) -> None:
    assert studio.path is not None
    folder = studio.path.parent
    studio.close()
    marker = {"X-Studio": "1"}
    with TestClient(create_app(folder)) as client:
        assert client.get("/index.html").status_code == 200
        # the start page is the table; the address keeps its query
        start = client.get("/?commander=Test%20Commander", follow_redirects=False)
        assert (start.status_code, start.headers["location"]) == (
            302,
            "tisch.html?commander=Test%20Commander",
        )
        csp = client.get("/").headers["content-security-policy"]
        assert "script-src 'self'" in csp
        assert "img-src 'self' data: https://cards.scryfall.io" in csp
        status_json = client.get("/api/status").json()
        assert status_json["cards"] == 77
        assert status_json["image_cache"]["cache_enabled"] is False
        pool = client.get("/api/pool", params={"commander": "Test Commander"}).json()
        assert len(pool["commander_ids"]) == 1
        forest_card = next(c for c in pool["cards"] if c["card_id"] == "card:project:0002")
        assert forest_card["image_url_front"] == IMAGE.format("forest")
        assert client.get("/api/pool", params={"commander": "Nobody"}).status_code == 404
        # writes need the request marker, and the host must be local
        body = {"name": "Mein Deck", "commander_card_ids": pool["commander_ids"]}
        assert client.post("/api/decks", json=body).status_code == 403
        assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 403
        created = client.post("/api/decks", json=body, headers=marker).json()
        assert created["deck_id"] == "mein-deck"
        second = client.post("/api/decks", json=body, headers=marker).json()
        assert second["deck_id"] == "mein-deck-2"
        cards = [{"card_id": c.card_id, "quantity": c.quantity, "zone": c.zone} for c in _deck()]
        checked = client.post("/api/check", json={"cards": cards[:10]}, headers=marker).json()
        assert [issue["code"] for issue in checked["issues"]] == ["deck_size"]
        draft_url = "/api/decks/mein-deck/branches/main/draft"
        put = client.put(
            draft_url,
            json={"cards": cards[:10], "base_revision_id": created["revision_id"]},
            headers=marker,
        )
        assert put.status_code == 200, put.text
        assert len(client.get(draft_url).json()["draft"]["cards"]) == 10
        saved = client.post(
            "/api/decks/mein-deck/revisions",
            json={
                "cards": cards,
                "branch": "main",
                "note": "erste Fassung",
                "expected_parent": created["revision_id"],
                "expected_draft_updated_at": put.json()["updated_at"],
            },
            headers=marker,
        ).json()
        assert saved["draft_status"] == "dropped"
        assert client.get(draft_url).json()["draft"] is None
        revision = client.get(f"/api/revisions/{saved['revision_id']}").json()
        assert revision["issues"] == []
        assert revision["shape"]["cards"] == 100
        text = client.get(f"/api/revisions/{saved['revision_id']}/export").text
        assert "1 Test Commander" in text
        assert "29 Forest" in text
        snapshot = client.get(
            f"/api/revisions/{saved['revision_id']}/export", params={"format": "json"}
        ).json()
        assert snapshot["commander"]["commanders"] == ["Test Commander"]
        export_url = f"/api/revisions/{saved['revision_id']}/export"
        block = client.get(export_url, params={"format": "moxfield"}).text
        assert block.startswith("Commander\n1 Test Commander\n\nDeck\n")
        assert "29 Forest\n" in block
        plain = client.get(export_url, params={"format": "plain"}).text
        assert plain.splitlines()[0] == "1 Test Commander"
        assert "Commander" not in plain.splitlines()  # no zone heading in the plain format
        assert client.get(export_url, params={"format": "pdf"}).status_code == 422
        assert (
            client.get("/api/revisions/nope/export", params={"format": "moxfield"}).status_code
            == 404
        )
        assert len(client.get("/api/decks/mein-deck/history").json()) == 2
        unknown = [{"card_id": "card:project:9999"}]
        assert (
            client.post(
                "/api/decks/mein-deck/revisions", json={"cards": unknown}, headers=marker
            ).status_code
            == 422
        )
        mark = {"favorite": True, "excluded": False, "note": "gut"}
        assert (
            client.put("/api/cards/card:project:0007/mark", json=mark, headers=marker).status_code
            == 200
        )
        named = {"commander": "Test Commander"}
        card_url = "/api/cards/card:project:0007"
        assert client.get(card_url, params=named).json()["observations"] == []
        assert client.get("/api/cards/card:project:9999", params=named).status_code == 404
        assert client.get("/api/cohorts", params=named).json()[0]["cohort"] == "all"
        # deck figures are never served without a commander
        assert client.get(card_url).status_code == 422
        assert client.get("/api/cohorts").status_code == 422
        assert client.get("/api/simulations").status_code == 422
        known = {item["name"]: item for item in client.get("/api/commanders").json()}
        assert known["Test Commander"]["source_decks"] == 3
        assert known["Test Commander"]["in_collection"] is True
        diff_resp = client.post(
            "/api/diff",
            json={"base_revision_id": saved["revision_id"], "cards": cards},
            headers=marker,
        ).json()
        assert diff_resp["added_slots"] == 0
        # Q1-b1 (#1676): the heuristic prefilter route left the Studio
        pf_resp = client.post(
            "/api/prefilter",
            json={"base_revision_id": saved["revision_id"], "cards": cards, "trials": 100},
            headers=marker,
        )
        # no POST route there any more: the page fallback answers 405
        assert pf_resp.status_code == 405
        assert client.get("/img/card:project:0002", params={"face": "side"}).status_code == 422
        redir = client.get("/img/card:project:0002", follow_redirects=False)
        assert redir.status_code == 302
        assert redir.headers["location"] == IMAGE.format("forest")
        assert redir.headers["referrer-policy"] == "no-referrer"
        assert not (folder / "images").exists()
        assert client.get("/api/revisions/nope").status_code == 404


def _role_payload(role_ids: dict[str, list[str]]) -> dict[str, object]:
    """A complete role file in the current format (full snapshot of one color identity)."""
    return {
        "schema": roles.ROLES_SCHEMA,
        "role_origin": roles.ORIGIN_TAGGER,
        "fetched_at": "2026-11-10T00:00:00Z",
        "scope": {"mode": roles.FULL_SNAPSHOT, "key": "WUG", "completeness": "COMPLETE_FOR_SCOPE"},
        "tags": {role: roles.ROLES[role] for role in role_ids},
        "roles": role_ids,
    }


def test_export_text_formats_read_back_through_the_list_import(studio: StudioStore) -> None:
    db = studio.connection
    # a double-faced card is held under its full name, the engine under the front face
    db.execute(
        "UPDATE card SET oracle_name = 'Filler 00 // Hidden Back' WHERE oracle_name = 'Filler 00'"
    )
    ids = {str(r["oracle_name"]): str(r["card_id"]) for r in db.execute("SELECT * FROM card_fact")}
    two_face = ids["Filler 00 // Hidden Back"]
    cards = [
        RevisionCard(ids["Test Commander"], 1, "commander"),
        RevisionCard(two_face, 1),
        RevisionCard(ids["Forest"], 8),
        *[RevisionCard(ids[f"Filler {i:02d}"]) for i in range(1, 6)],
    ]
    revision = create_revision(studio, deck_id="d", name="D", cards=cards)
    rows = revision_rows(studio, revision)
    block = export_text(rows, "moxfield")
    lines = block.splitlines()
    assert lines[:4] == ["Commander", "1 Test Commander", "", "Deck"]
    assert "1 Filler 00 // Hidden Back" in lines  # the full name as the store holds it
    assert "8 Forest" in lines
    deck = lines[4:]
    assert len(deck) == 7
    assert deck == sorted(deck, key=lambda line: line.split(" ", 1)[1])  # name order
    assert export_text(rows, "plain").splitlines()[:2] == [
        "1 Test Commander",
        "1 Filler 00 // Hidden Back",
    ]
    wanted = {(c.card_id, c.quantity, c.zone) for c in cards}
    assert wanted
    for text_format in ("moxfield", "plain"):
        parsed = parse_decklist_text(studio, ["Test Commander"], export_text(rows, text_format))
        assert parsed["unrecognized_lines"] == []
        assert {(c["card_id"], c["quantity"], c["zone"]) for c in parsed["cards"]} == wanted
    with pytest.raises(ValueError):
        export_text(rows, "mtgo")
    # two commanders (partners): both stay in the commander zone through the round trip
    pair = [
        RevisionCard(ids["Test Commander"], 1, "commander"),
        RevisionCard(ids["Filler 01"], 1, "commander"),
        RevisionCard(ids["Forest"], 8),
    ]
    pair_rows = revision_rows(studio, create_revision(studio, deck_id="p", name="P", cards=pair))
    assert export_text(pair_rows, "moxfield").splitlines()[:5] == [
        "Commander",
        "1 Filler 01",
        "1 Test Commander",
        "",
        "Deck",
    ]
    names = ["Test Commander", "Filler 01"]
    wanted_pair = {(c.card_id, c.quantity, c.zone) for c in pair}
    for text_format in ("moxfield", "plain"):
        parsed = parse_decklist_text(studio, names, export_text(pair_rows, text_format))
        assert parsed["unrecognized_lines"] == []
        assert {(c["card_id"], c["quantity"], c["zone"]) for c in parsed["cards"]} == wanted_pair


def test_roles_are_read_from_a_role_file_and_counted(studio: StudioStore, tmp_path: Path) -> None:
    role_file = tmp_path / "roles.json"
    role_file.write_text(
        json.dumps(
            _role_payload(
                {
                    "ramp": ["oracle-forest", "oracle-filler-01"],
                    "removal": ["oracle-swarm-rat", "oracle-not-in-collection"],
                }
            )
        ),
        encoding="utf-8",
    )
    report = roles.import_roles(studio, role_file)
    assert {key: report[key] for key in ("roles", "role_rows", "collection_cards_with_role")} == {
        "roles": 2,
        "role_rows": 4,
        "collection_cards_with_role": 3,
    }
    pool = builder.pool_cards(studio, ["Test Commander"])
    assert pool["roles"] == ["ramp", "removal"]
    cards = {card["name"]: card for card in pool["cards"]}  # type: ignore[union-attr]
    assert cards["Swarm Rat"]["roles"] == ["removal"]
    assert cards["Filler 02"]["roles"] == []
    assert builder.deck_roles(studio, _deck()) == {"ramp": 30}
    shapes = {shape["cohort"]: shape for shape in builder.cohort_shapes(studio, ["Test Commander"])}
    assert shapes["community"]["roles"] == {
        "ramp": {"median": 33.0, "p25": 31.5, "p75": 34.5},
        "removal": {"median": 0.5, "p25": 0.25, "p75": 0.75},
    }
    role_file.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="no roles"):
        roles.import_roles(studio, role_file)


def test_role_fetch_asks_only_the_card_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def page(address: str) -> dict[str, object]:
        asked.append(address)
        if "page=2" in address:
            return {"data": [{"oracle_id": "b"}], "has_more": False}
        return {
            "data": [{"oracle_id": "a"}, {"name": "no id"}],
            "has_more": True,
            "next_page": roles.SEARCH + "?page=2",
        }

    monkeypatch.setattr(roles, "_page", page)
    written = roles.fetch_role_file("WUG", tmp_path / "roles.json", pause=0)
    payload = json.loads(written.read_text(encoding="utf-8"))
    assert payload["identity"] == "WUG"
    assert set(payload["roles"]) == set(roles.ROLES)
    assert payload["roles"]["ramp"] == ["a", "b"]
    assert len(asked) == 2 * len(roles.ROLES)
    assert all(address.startswith(roles.SEARCH) for address in asked)
    assert "id%3C%3Dwug" in asked[0]

    def elsewhere(address: str) -> dict[str, object]:
        return {"data": [], "has_more": True, "next_page": "https://example.invalid/next"}

    monkeypatch.setattr(roles, "_page", elsewhere)
    with pytest.raises(ValueError, match="unexpected address"):
        roles.fetch_role_file("WUG", tmp_path / "other.json", pause=0)


def test_cooccurrence_neutral_boards_diff_and_draw_probabilities(
    studio: StudioStore, tmp_path: Path
) -> None:
    co = builder.card_cooccurrence(studio, "card:project:0007", ["Test Commander"])
    assert co["card_decks"] == 2
    assert co["data_class"] == "DERIVED_DESCRIPTIVE"
    assert co["cards"] == [
        {
            "card_id": "card:project:0002",
            "name": "Forest",
            "both_hits": 1,
            "card_decks": 2,
            "partner_decks": 2,
            "cohort_decks": 3,
            "share": 0.5,
            "lift": 0.75,
            "combo_partner": False,
        }
    ]
    role_file = tmp_path / "diff_roles.json"
    role_file.write_text(
        json.dumps(_role_payload({"ramp": ["oracle-forest"], "removal": ["oracle-swarm-rat"]})),
        encoding="utf-8",
    )
    roles.import_roles(studio, role_file)
    base_cards = _deck()
    target_cards = [
        *base_cards[:-1],
        RevisionCard("card:project:0002", 28),
        RevisionCard("card:project:0007", 1),
    ]
    diff = builder.diff_lists(studio, base_cards, target_cards)
    assert diff["data_class"] == "DERIVED_DESCRIPTIVE"
    assert diff["added"] == [
        {"card_id": "card:project:0007", "name": "Swarm Rat", "group": "Creature", "quantity": 1}
    ]
    assert diff["removed"] == []
    assert diff["changed"] == [
        {
            "card_id": "card:project:0002",
            "name": "Forest",
            "group": "Land",
            "base_quantity": 29,
            "target_quantity": 28,
            "delta": -1,
        }
    ]
    assert diff["role_deltas"] == {
        "ramp": {"base": 29, "target": 28, "delta": -1},
        "removal": {"base": 0, "target": 1, "delta": 1},
    }
    dp = builder.draw_probabilities(99, 29)
    assert dp is not None
    assert dp["data_class"] == "DERIVED_DESCRIPTIVE"
    assert dp["main_cards"] == 99
    assert dp["lands"] == 29
    opening = dp["opening_7"]
    assert isinstance(opening, dict)
    assert 0.0 < float(opening["at_least_3_lands"]) < 1.0
    # sim_status is populated on pool and card_detail
    pool = builder.pool_cards(studio, ["Test Commander"])
    cards_by_name = {card["name"]: card for card in pool["cards"]}  # type: ignore[union-attr]
    assert cards_by_name["Forest"]["sim_status"] == "OK"
    assert cards_by_name["Swarm Rat"]["sim_status"] == "NO_CARD_FACTS"
    detail = builder.card_detail(studio, "card:project:0002", ["Test Commander"])
    assert detail["sim_status"] == "OK"
    assert not hasattr(builder, "prefilter_lists")  # Q1-b1 (#1676)


def test_multipart_scryfall_folder_and_disambiguation(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    importers.import_inventory_workbook(
        store, _workbook(tmp_path / "cards.xlsx", _synthetic_cards()[:2])
    )
    scry_dir = tmp_path / "scry"
    scry_dir.mkdir()
    part1 = scry_dir / "default-cards-20261109_part_001.jsonl"
    part2 = scry_dir / "default-cards-20261109_part_002.jsonl"
    part1.write_text(
        json.dumps(_public("Test Commander", ["G", "U", "W"], "Legendary Creature — Human Druid"))
        + "\n",
        encoding="utf-8",
    )
    part2.write_text(
        "\n".join(
            [
                json.dumps(
                    _public(
                        "Forest",
                        ["G"],
                        "Basic Land — Forest",
                        oracle_id="oracle-forest-paper",
                        games=["paper"],
                    )
                ),
                json.dumps(
                    _public(
                        "Forest // Forest",
                        ["G"],
                        "Basic Land — Forest",
                        oracle_id="oracle-forest-rev",
                        layout="reversible_card",
                    )
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    dis = _write_csv(
        tmp_path / "11_ORACLE_DISAMBIGUATION.csv",
        [
            {
                "name": "Forest",
                "num_possible_oracle_ids": "2",
                "selected_oracle_id": "oracle-forest-paper",
                "selection_rule": "PAPER_LEGAL",
                "candidate_ids": "oracle-forest-paper;oracle-forest-rev",
            }
        ],
    )
    res = catalog.import_scryfall_oracle(store, scry_dir, disambiguation_path=dis)
    assert res["files"] == 2
    assert res["linked"] == 2
    forest = store.connection.execute(
        "SELECT oracle_id FROM card WHERE oracle_name = 'Forest'"
    ).fetchone()
    assert forest["oracle_id"] == "oracle-forest-paper"


def test_cooccurrence_runs_a_constant_number_of_statements_without_card_fact_join(
    studio: StudioStore,
) -> None:
    """Regression: the card window took minutes on the full store because every card fact was
    joined to every deck row on an OR condition (no index). The count is now one grouped pass;
    the test pins the shape of the work (statements, no card-fact join over deck rows)."""
    statements: list[str] = []
    studio.connection.set_trace_callback(statements.append)
    try:
        builder.card_cooccurrence(studio, "card:project:0007", ["Test Commander"])
    finally:
        studio.connection.set_trace_callback(None)
    deck_row_statements = [s for s in statements if "corpus_deck_card" in s]
    assert len(statements) <= 8
    assert not [s for s in deck_row_statements if "card_fact" in s]


def test_cooccurrence_counts_a_deck_once_when_lists_name_a_card_by_id_and_by_name(
    studio: StudioStore,
) -> None:
    """Some lists carry a card by oracle id, others by name only, and one deck can hold both
    spellings in two sections: the deck count is the union, never the sum."""
    with studio.connection:
        studio.connection.executemany(
            "INSERT INTO corpus_deck_card(deck_id, card_name, oracle_id, quantity, section, "
            "normalization_status) VALUES (?, 'Forest', NULL, 1, ?, 'exact')",
            [("d3", "mainboard"), ("d1", "commander")],
        )
    co = builder.card_cooccurrence(studio, "card:project:0007", ["Test Commander"])
    assert co["card_decks"] == 2
    forest = next(card for card in co["cards"] if card["name"] == "Forest")
    assert (forest["both_hits"], forest["share"]) == (2, 1.0)


def test_history_resolves_branch_from_heads_and_parent_chain(studio: StudioStore) -> None:
    cards1 = _deck()
    cards2 = [*cards1[:-1], RevisionCard("card:project:0002", 28)]
    cards3 = [*cards1[:-1], RevisionCard("card:project:0002", 27)]
    cards_orphan = [*cards1[:-1], RevisionCard("card:project:0002", 26)]
    rev1 = create_revision(
        studio, deck_id="hist-deck", branch="main", name="History Deck", cards=cards1, note="r1"
    )
    rev2 = create_revision(
        studio,
        deck_id="hist-deck",
        branch="main",
        name="History Deck",
        cards=cards2,
        parent_revision_id=rev1,
        note="r2",
    )
    rev3 = create_revision(
        studio,
        deck_id="hist-deck",
        branch="variant-a",
        name="History Deck",
        cards=cards3,
        parent_revision_id=rev1,
        note="r3",
    )
    rev_orphan = create_revision(
        studio,
        deck_id="hist-deck",
        branch="temp-branch",
        name="History Deck",
        cards=cards_orphan,
        note="orphan",
    )
    with studio.connection:
        studio.connection.execute(
            "DELETE FROM deck_branch WHERE deck_id = 'hist-deck' AND branch = 'temp-branch'"
        )
    rows = {str(r["revision_id"]): r for r in builder.history(studio, "hist-deck")}
    assert rows[rev2]["branch"] == "main"
    assert rows[rev1]["branch"] == "main"  # shared ancestor prefers main over variant-a
    assert rows[rev3]["branch"] == "variant-a"
    assert rows[rev_orphan]["branch"] is None


def test_favicon_returns_204_no_content(studio: StudioStore) -> None:
    client = TestClient(create_app(studio.path))
    res = client.get("/favicon.ico")
    assert res.status_code == 204


def test_ui_js_number_helpers_use_typographic_minus_and_no_negative_zero() -> None:
    import shutil
    import subprocess

    node = shutil.which("node") or "/usr/local/bin/node"
    ui_js = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "commander_lab"
        / "studio"
        / "static"
        / "ui.js"
    )
    script = f"""
const fs = require("fs");
global.window = {{ matchMedia: () => ({{ matches: false }}) }};
global.document = {{
  documentElement: {{ dataset: {{}} }},
  addEventListener: () => {{}},
  getElementById: () => null,
  querySelectorAll: () => [],
  createElement: () => ({{ setAttribute: () => {{}}, addEventListener: () => {{}}, append: () => {{}}, classList: {{ add: () => {{}}, remove: () => {{}} }} }}),
  createTextNode: (t) => t,
  body: {{ append: () => {{}} }},
}};
global.localStorage = {{ getItem: () => null, setItem: () => {{}} }};
global.location = {{ pathname: "/index.html" }};
eval(fs.readFileSync({json.dumps(str(ui_js))}, "utf8") + "\\nglobal.S = StudioUI;");
const out = {{
  negInt: global.S.num(-1, 0),
  negZero: global.S.num(-0.0001, 2),
  negFlex: global.S.numFlex(-1.5, 2),
  negSig: global.S.numSig(-0.045, 2),
  negPct: global.S.pct(-0.123, 1),
  thousands: global.S.num(10348, 0),
}};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run([node, "-e", script], check=True, capture_output=True, text=True)
    data = json.loads(proc.stdout.strip())
    assert data["negInt"] == "\u22121"
    assert data["negZero"] == "0,00"
    assert data["negFlex"] == "\u22121,5"
    assert data["negSig"] == "\u22120,045"
    assert data["negPct"] == "\u221212,3 %"
    assert data["thousands"] == "10.348"


def _insert_scryfall(
    store: StudioStore,
    *,
    oracle_id: str,
    name: str,
    colors: str,
    type_line: str,
    oracle_text: str = "",
    legality: str = "legal",
) -> None:
    db = store.connection
    source_id = str(db.execute("SELECT source_id FROM scryfall_card LIMIT 1").fetchone()[0])
    db.execute(
        "INSERT OR REPLACE INTO scryfall_card("
        "oracle_id, scryfall_id, name, front_name, layout, mana_cost, mana_value, type_line, "
        "oracle_text, color_identity, commander_legality, edhrec_rank, keywords, produced_mana, "
        "power, toughness, game_changer, released_at, image_front, image_back, source_id) "
        "VALUES (?, ?, ?, ?, 'normal', '{3}', 3.0, ?, ?, ?, ?, NULL, '', '', NULL, NULL, 0, "
        "'2026-01-01', NULL, NULL, ?)",
        (
            oracle_id,
            f"scry-{oracle_id}",
            name,
            name,
            type_line,
            oracle_text,
            colors,
            legality,
            source_id,
        ),
    )


def test_pool_include_unowned_tam_superfriends_and_color_identity(studio: StudioStore) -> None:
    db = studio.connection
    source_id = str(db.execute("SELECT source_id FROM card LIMIT 1").fetchone()[0])
    # Add Tam, the Possibility (WUBRG) to collection
    _insert_scryfall(
        studio,
        oracle_id="oracle-tam",
        name="Tam, the Possibility",
        colors="WUBRG",
        type_line="Legendary Creature — Avatar",
    )
    db.execute(
        "INSERT INTO card(card_id, oracle_name, oracle_id, color_identity, mana_cost, mana_value, "
        "type_line, oracle_text, is_basic_land, commander_legal, source_id) "
        "VALUES ('card:project:tam', 'Tam, the Possibility', 'oracle-tam', 'WUBRG', "
        "'{W}{U}{B}{R}{G}', 5.0, 'Legendary Creature — Avatar', '', 0, 1, ?)",
        (source_id,),
    )
    db.execute(
        "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
        "available_lower_bound, quantity_exact, source_id) "
        "VALUES ('card:project:tam', 1, 1, 0, 1, 1, ?)",
        (source_id,),
    )
    # Add unowned cards to scryfall_card only (NOT in inventory)
    _insert_scryfall(
        studio,
        oracle_id="oracle-bolas",
        name="Nicol Bolas, Dragon-God",
        colors="UBR",
        type_line="Legendary Planeswalker — Bolas",
    )
    _insert_scryfall(
        studio,
        oracle_id="oracle-teferi",
        name="Teferi, Hero of Dominaria",
        colors="WU",
        type_line="Legendary Planeswalker — Teferi",
    )
    _insert_scryfall(
        studio,
        oracle_id="oracle-flux",
        name="Flux Channeler",
        colors="U",
        type_line="Creature — Human Wizard",
        oracle_text="Whenever you cast a noncreature spell, proliferate.",
    )
    _insert_scryfall(
        studio,
        oracle_id="oracle-corpus-staple",
        name="Corpus Staple",
        colors="G",
        type_line="Instant",
        oracle_text="Draw a card.",
    )
    _insert_scryfall(
        studio,
        oracle_id="oracle-vanilla",
        name="Irrelevant Vanilla",
        colors="G",
        type_line="Creature — Elk",
    )
    _insert_scryfall(
        studio,
        oracle_id="oracle-banned-pw",
        name="Banned Walker",
        colors="W",
        type_line="Legendary Planeswalker — Test",
        legality="banned",
    )
    db.execute(
        "INSERT INTO corpus_deck_card(deck_id, card_name, oracle_id, quantity, section, "
        "normalization_status) VALUES ('d1', 'Corpus Staple', 'oracle-corpus-staple', 1, "
        "'mainboard', 'exact')"
    )
    db.commit()

    # Default include_unowned=False: strictly inventory cards only
    default_pool = builder.pool_cards(studio, ["Test Commander"])
    default_cards = {str(c["name"]): c for c in default_pool["cards"]}  # type: ignore[union-attr]
    # The Zukauf fields exist only on request (#1648): the default answer keeps its old form.
    for key in ("include_unowned", "unowned_selection", "sim_readiness_unowned"):
        assert key not in default_pool
    assert all(
        "in_collection" not in c and "wishlist_candidate" not in c and "selected_by" not in c
        for c in default_cards.values()
    )
    assert "Teferi, Hero of Dominaria" not in default_cards
    assert "Flux Channeler" not in default_cards
    assert "Corpus Staple" not in default_cards

    # include_unowned=True for Tam, the Possibility (WUBRG)
    tam_pool = builder.pool_cards(studio, ["Tam, the Possibility"], include_unowned=True)
    tam_cards = {str(c["name"]): c for c in tam_pool["cards"]}  # type: ignore[union-attr]
    assert tam_pool["include_unowned"] is True
    for expected_name in ("Nicol Bolas, Dragon-God", "Teferi, Hero of Dominaria", "Flux Channeler"):
        card = tam_cards[expected_name]
        assert card["in_collection"] is False
        assert card["wishlist_candidate"] is True
        assert card["owned"] == 0
        assert card["available"] == 0
        assert card["reserved"] == 0
    assert "Irrelevant Vanilla" not in tam_cards
    assert "Banned Walker" not in tam_cards
    assert "Corpus Staple" not in tam_cards  # corpus deck belongs to Test Commander, not Tam

    # include_unowned=True for Test Commander (WUG) enforces color_identity
    wug_pool = builder.pool_cards(studio, ["Test Commander"], include_unowned=True)
    wug_cards = {str(c["name"]): c for c in wug_pool["cards"]}  # type: ignore[union-attr]
    assert "Teferi, Hero of Dominaria" in wug_cards
    assert "Flux Channeler" in wug_cards
    assert "Corpus Staple" in wug_cards
    assert "Nicol Bolas, Dragon-God" not in wug_cards  # UBR violates WUG identity
    assert "Irrelevant Vanilla" not in wug_cards
    assert "Banned Walker" not in wug_cards


def test_build_wishlist_counts_owned_and_missing_without_prices() -> None:
    pool_by_id: dict[str, dict[str, object]] = {
        "c1": {"card_id": "c1", "name": "Sol Ring", "owned": 2, "in_collection": True},
        "c2": {"card_id": "c2", "name": "Forest", "owned": 2, "in_collection": True},
        "s1": {
            "card_id": "s1",
            "name": "Teferi, Hero of Dominaria",
            "owned": 0,
            "in_collection": False,
        },
        "s2": {"card_id": "s2", "name": "Doubling Season", "owned": 0, "in_collection": False},
    }
    deck = [
        RevisionCard("c1", 1, "main"),
        RevisionCard("c2", 5, "main"),
        RevisionCard("s1", 1, "main"),
        RevisionCard("s2", 1, "main"),
    ]
    res = builder.build_wishlist(deck, pool_by_id)
    assert res["total_count"] == 8
    assert res["owned_count"] == 3
    assert res["missing_count"] == 5
    missing = res["missing_cards"]
    assert isinstance(missing, list)
    assert [m["name"] for m in missing] == [
        "Doubling Season",
        "Forest",
        "Teferi, Hero of Dominaria",
    ]
    assert [m["missing"] for m in missing] == [1, 3, 1]
    text = str(res["text"])
    assert text == "1 Doubling Season\n3 Forest\n1 Teferi, Hero of Dominaria"
    for forbidden in ("€", "$", "eur", "usd", "price", "preis"):
        assert forbidden not in text.casefold()


def test_wishlist_unknown_ownership_is_not_a_purchase() -> None:
    pool: dict[str, dict[str, object]] = {
        "a": {"owned": None},
        "b": {"owned": False},
        "c": {"owned": 1, "in_collection": False},
        "d": {"owned": 0, "name": "Confirmed"},
    }
    result = builder.build_wishlist([RevisionCard(key) for key in "abcde"], pool)
    assert result["total_count"] == 5
    assert result["unknown_count"] == 4
    assert result["missing_count"] == 1
    assert result["text"] == "1 Confirmed"


def test_wishlist_skips_internal_keys_and_invalid_names() -> None:
    pool: dict[str, dict[str, object]] = {
        "a": {"owned": 0, "name": "a"},
        "b": {"owned": 0, "name": " \n"},
        "c": {"owned": 0, "name": "Injected\n2 Extra"},
        "d": {"owned": 0, "name": " ", "oracle_name": " Confirmed "},
        "e": {"owned": 1},
        "f": {"owned": 0, "name": "card:project:0002"},
        "g": {"owned": 0, "name": "c0de4555-55d2-48bd-ae6b-7901fd9db245"},
        "h": {"owned": 0, "name": "CARD:other", "oracle_name": "Circle of Protection: Red"},
    }
    result = builder.build_wishlist([RevisionCard(key, 2) for key in "abcdefgh"], pool)
    assert result["total_count"] == 16
    assert result["owned_count"] == 1
    assert result["unknown_count"] == 0
    assert result["missing_count"] == 15
    assert result["unnamed_count"] == 11
    assert result["text"] == "2 Circle of Protection: Red\n2 Confirmed"


def test_api_pool_caches_include_unowned_separately(studio: StudioStore) -> None:
    _insert_scryfall(
        studio,
        oracle_id="oracle-teferi-cache",
        name="Teferi, Time Raveler",
        colors="WU",
        type_line="Legendary Planeswalker — Teferi",
    )
    studio.connection.commit()
    assert studio.path is not None
    folder = studio.path.parent
    studio.close()

    with TestClient(create_app(folder)) as client:
        r_false_1 = client.get("/api/pool", params={"commander": "Test Commander"})
        assert r_false_1.status_code == 200
        names_false_1 = {c["name"] for c in r_false_1.json()["cards"]}
        assert "Teferi, Time Raveler" not in names_false_1

        r_true = client.get(
            "/api/pool", params={"commander": "Test Commander", "include_unowned": "true"}
        )
        assert r_true.status_code == 200
        cards_true = {c["name"]: c for c in r_true.json()["cards"]}
        assert "Teferi, Time Raveler" in cards_true
        assert cards_true["Teferi, Time Raveler"]["in_collection"] is False
        assert cards_true["Teferi, Time Raveler"]["wishlist_candidate"] is True

        # Re-requesting include_unowned=false must still return the unowned-free cached answer
        r_false_2 = client.get(
            "/api/pool", params={"commander": "Test Commander", "include_unowned": "false"}
        )
        assert r_false_2.status_code == 200
        names_false_2 = {c["name"] for c in r_false_2.json()["cards"]}
        assert "Teferi, Time Raveler" not in names_false_2


def test_unowned_scryfall_card_check_revision_and_marks(studio: StudioStore) -> None:
    """Unowned scryfall:<oracle_id> cards must work in /api/check, revision saves, marks and labels
    without leaking into the owned-only pool, while bogus scryfall IDs still fail closed (422)."""
    _insert_scryfall(
        studio,
        oracle_id="oracle-teferi-save",
        name="Teferi, Hero of Dominaria",
        colors="WU",
        type_line="Legendary Planeswalker — Teferi",
        oracle_text="+1: Draw a card.",
    )
    source_id = str(
        studio.connection.execute("SELECT source_id FROM scryfall_card LIMIT 1").fetchone()[0]
    )
    studio.connection.execute(
        "INSERT OR IGNORE INTO card_role(oracle_id, role, source_id) VALUES (?, ?, ?)",
        ("oracle-teferi-save", "card-draw", source_id),
    )
    studio.connection.commit()
    cmd_row = studio.connection.execute(
        "SELECT card_id FROM card WHERE oracle_name = 'Test Commander'"
    ).fetchone()
    assert cmd_row is not None
    cmd_id = str(cmd_row["card_id"])
    unowned_id = "scryfall:oracle-teferi-save"
    assert studio.path is not None
    folder = studio.path.parent
    studio.close()

    marker = {"X-Studio": "1"}
    with TestClient(create_app(folder)) as client:
        # 1. /api/check resolves scryfall:<oracle_id> read-only (shape, roles, owned_only toggle)
        check_cards = [
            {"card_id": cmd_id, "zone": "commander", "quantity": 1},
            {"card_id": unowned_id, "zone": "main", "quantity": 1},
        ]
        r_check_owned = client.post(
            "/api/check", json={"cards": check_cards, "owned_only": True}, headers=marker
        )
        assert r_check_owned.status_code == 200
        body_owned = r_check_owned.json()
        assert body_owned["shape"]["cards"] == 2
        assert body_owned["shape"]["types"].get("Planeswalker") == 1
        assert body_owned["roles"].get("card-draw") == 1
        assert any(
            i["code"] == "not_owned" and i["card_id"] == unowned_id for i in body_owned["issues"]
        )

        r_check_wishlist = client.post(
            "/api/check", json={"cards": check_cards, "owned_only": False}, headers=marker
        )
        assert r_check_wishlist.status_code == 200
        assert not any(i["code"] == "not_owned" for i in r_check_wishlist.json()["issues"])

        # 2. Saving a revision with a known scryfall:<oracle_id> succeeds and preserves card
        r_deck = client.post(
            "/api/decks",
            json={"name": "Wishlist Test Deck", "commander_card_ids": [cmd_id]},
            headers=marker,
        )
        assert r_deck.status_code == 200
        deck_id = r_deck.json()["deck_id"]

        r_rev = client.post(
            f"/api/decks/{deck_id}/revisions",
            json={"cards": check_cards, "branch": "main", "note": "with wishlist card"},
            headers=marker,
        )
        assert r_rev.status_code == 200
        rev_id = r_rev.json()["revision_id"]

        r_get_rev = client.get(f"/api/revisions/{rev_id}")
        assert r_get_rev.status_code == 200
        rev_card_ids = {c["card_id"] for c in r_get_rev.json()["cards"]}
        assert unowned_id in rev_card_ids

        # 3. Bogus scryfall:<unknown> still fails closed with HTTP 422
        r_bad = client.post(
            f"/api/decks/{deck_id}/revisions",
            json={
                "cards": [
                    {"card_id": cmd_id, "zone": "commander", "quantity": 1},
                    {"card_id": "scryfall:does-not-exist", "zone": "main", "quantity": 1},
                ],
                "branch": "main",
            },
            headers=marker,
        )
        assert r_bad.status_code == 422

        # 4. Marks and labels work for scryfall:<oracle_id> and show up in include_unowned=true
        r_mark = client.put(
            f"/api/cards/{unowned_id}/mark",
            json={"favorite": True, "excluded": False, "note": "Zukauf Prio 1"},
            headers=marker,
        )
        assert r_mark.status_code == 200
        r_lbl = client.put(
            f"/api/cards/{unowned_id}/labels",
            json={"labels": ["Superfriends"]},
            headers=marker,
        )
        assert r_lbl.status_code == 200

        # 5. Materialized unowned card must NOT leak into default include_unowned=false pool
        r_pool_owned = client.get("/api/pool", params={"commander": "Test Commander"})
        assert r_pool_owned.status_code == 200
        assert all(c["card_id"] != unowned_id for c in r_pool_owned.json()["cards"])

        r_pool_unowned = client.get(
            "/api/pool", params={"commander": "Test Commander", "include_unowned": "true"}
        )
        assert r_pool_unowned.status_code == 200
        teferi = next(c for c in r_pool_unowned.json()["cards"] if c["card_id"] == unowned_id)
        assert teferi["in_collection"] is False
        assert teferi["favorite"] is True
        assert teferi["note"] == "Zukauf Prio 1"
        assert teferi["labels"] == ["Superfriends"]


def test_unowned_commander_resolution_and_scryfall_card_detail(studio: StudioStore) -> None:
    """A commander present in scryfall_card (e.g. Tam, the Possibility) but absent from
    card/inventory resolves cleanly in list_commanders, commander_identity, /api/pool, and
    /api/cards/scryfall:<oid>, while truly unknown commanders still fail closed."""
    _insert_scryfall(
        studio,
        oracle_id="oracle-tam-unowned",
        name="Tam, the Possibility",
        colors="WUBRG",
        type_line="Legendary Planeswalker — Tam",
        oracle_text="Tam, the Possibility can be your commander.",
    )
    studio.connection.execute(
        "INSERT OR IGNORE INTO commander_binding(kind, key, commander_name, basis) "
        "VALUES ('observation_cohort', 'tam:edhrec_view:planeswalkers', 'Tam, the Possibility', 'IMPORT_DECLARED')"
    )
    studio.connection.commit()

    commanders = {c["name"]: c for c in builder.list_commanders(studio)}
    assert "Tam, the Possibility" in commanders
    tam = commanders["Tam, the Possibility"]
    assert tam["in_collection"] is False
    assert tam["card_id"] == "scryfall:oracle-tam-unowned"
    assert tam["identity"] == "WUBRG"

    ident, ids = builder.commander_identity(studio, ["Tam, the Possibility"])
    assert ident == frozenset("WUBRG")
    assert ids == ["scryfall:oracle-tam-unowned"]
    with pytest.raises(KeyError):
        builder.commander_identity(studio, ["Nonexistent Commander"])

    assert studio.path is not None
    folder = studio.path.parent
    studio.close()

    with TestClient(create_app(folder)) as client:
        r_pool = client.get(
            "/api/pool",
            params={"commander": "Tam, the Possibility", "include_unowned": "true"},
        )
        assert r_pool.status_code == 200
        assert r_pool.json()["commander_ids"] == ["scryfall:oracle-tam-unowned"]

        r_detail = client.get(
            "/api/cards/scryfall:oracle-tam-unowned",
            params={"commander": "Tam, the Possibility"},
        )
        assert r_detail.status_code == 200
        assert r_detail.json()["card_id"] == "scryfall:oracle-tam-unowned"

        r_unknown = client.get("/api/pool", params={"commander": "Nonexistent Commander"})
        assert r_unknown.status_code == 404


# ---------- Zukauf pool selection (#1648, Co-Lead decision 2026-11-20) ----------

COMMANDER = "Test Commander"


def _corpus_card(store: StudioStore, deck_id: str, name: str, oracle_id: str) -> None:
    store.connection.execute(
        "INSERT INTO corpus_deck_card(deck_id, card_name, oracle_id, quantity, section, "
        "normalization_status) VALUES (?, ?, ?, 1, 'mainboard', 'exact')",
        (deck_id, name, oracle_id),
    )


def _source_id(store: StudioStore) -> str:
    return str(store.connection.execute("SELECT source_id FROM card LIMIT 1").fetchone()[0])


def _bind_observation(store: StudioStore, cohort: str) -> None:
    store.connection.execute(
        "INSERT OR IGNORE INTO commander_binding(kind, key, commander_name, basis) "
        "VALUES ('observation_cohort', ?, ?, 'IMPORT_DECLARED')",
        (cohort, COMMANDER),
    )


def _observation(store: StudioStore, name: str, cohort: str, numerator: int, denominator: int):
    store.connection.execute(
        "INSERT INTO observation(card_id, card_name, metric, cohort, value, numerator, "
        "denominator, data_class, source_id) VALUES (NULL, ?, 'inclusion_pct', ?, ?, ?, ?, "
        "'OBSERVED_EXTERNAL', ?)",
        (name, cohort, 100 * numerator / denominator, numerator, denominator, _source_id(store)),
    )


def _signal(
    store: StudioStore, name: str, signal: str, value: float, num: int | None, den: int | None
):
    store.connection.execute(
        "INSERT INTO card_signal(commander_name, signal, card_name, value, numerator, "
        "denominator, source_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (COMMANDER, signal, name, value, num, den, _source_id(store)),
    )


def _unowned(pool: dict[str, object]) -> dict[str, dict[str, object]]:
    return {
        str(c["name"]): c
        for c in pool["cards"]  # type: ignore[union-attr]
        if c.get("in_collection") is False
    }


def test_unowned_corpus_threshold_counts_decks_over_the_bound_corpus(
    studio: StudioStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert builder.UNOWNED_MIN_CORPUS_PCT == 2  # Co-Lead decision 2026-11-20
    assert builder.UNOWNED_MIN_EDHREC_DENOMINATOR == 30
    _insert_scryfall(
        studio, oracle_id="o-one", name="One Deck Card", colors="G", type_line="Instant"
    )
    _corpus_card(studio, "d1", "One Deck Card", "o-one")
    # A deck bound to no commander counts neither in n nor in N (N is the bound corpus).
    studio.connection.execute(
        "INSERT INTO corpus_deck(deck_id, cohort, url, platform, play_group, deck_date, tags, "
        "fingerprint, duplicate_of, legality_audit, source_id) VALUES ('loose', 'all', "
        "'https://example.invalid/loose', 'test', 'community', NULL, '', 'fp-loose', NULL, "
        "'{}', ?)",
        (_source_id(studio),),
    )
    _corpus_card(studio, "loose", "One Deck Card", "o-one")
    studio.connection.commit()
    total = builder.cohort_sizes(studio, [COMMANDER])[builder.ALL_DECKS]
    assert builder.corpus_binding(studio, [COMMANDER])["unbound_decks"] >= 1
    assert total >= 2
    # One deck of N: in exactly when 1 * 100 >= pct * N (integers, no rounding).
    monkeypatch.setattr(builder, "UNOWNED_MIN_CORPUS_PCT", 100 // total)
    pool = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    card = _unowned(pool)["One Deck Card"]
    assert card["selected_by"] == ["corpus"]
    assert card["decks"][builder.ALL_DECKS] == 1  # type: ignore[index]
    selection = pool["unowned_selection"]
    assert selection["corpus_denominator"] == total  # type: ignore[index]
    assert selection["min_corpus_pct"] == 100 // total  # type: ignore[index]
    assert selection["counts"]["corpus"] >= 1  # type: ignore[index]
    monkeypatch.setattr(builder, "UNOWNED_MIN_CORPUS_PCT", 100 // total + 1)
    assert "One Deck Card" not in _unowned(
        builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    )
    # Exactly at the limit counts: a card in every bound deck meets 100 %.
    _insert_scryfall(
        studio, oracle_id="o-all", name="Every Deck Card", colors="U", type_line="Instant"
    )
    for deck_id in builder._corpus_deck_ids(studio, [COMMANDER]):
        _corpus_card(studio, deck_id, "Every Deck Card", "o-all")
    studio.connection.commit()
    monkeypatch.setattr(builder, "UNOWNED_MIN_CORPUS_PCT", 100)
    every = _unowned(builder.pool_cards(studio, [COMMANDER], include_unowned=True))
    assert every["Every Deck Card"]["decks"][builder.ALL_DECKS] == total  # type: ignore[index]
    assert "One Deck Card" not in every


def test_unowned_edhrec_needs_a_denominator_of_thirty(studio: StudioStore) -> None:
    cohort = "edhrec:test-commander"
    _bind_observation(studio, cohort)
    for oracle_id, name in (
        ("o-obs29", "Obs Twentynine"),
        ("o-obs30", "Obs Thirty"),
        ("o-sig29", "Sig Twentynine"),
        ("o-sig30", "Sig Thirty"),
        ("o-syn", "Synergy Only"),
    ):
        _insert_scryfall(studio, oracle_id=oracle_id, name=name, colors="U", type_line="Sorcery")
    _observation(studio, "Obs Twentynine", cohort, 10, 29)
    _observation(studio, "Obs Thirty", cohort, 10, 30)
    # an observation of another commander's cohort selects nothing here
    _insert_scryfall(
        studio, oracle_id="o-foreign", name="Foreign Obs", colors="U", type_line="Sorcery"
    )
    studio.connection.execute(
        "INSERT INTO commander_binding(kind, key, commander_name, basis) "
        "VALUES ('observation_cohort', 'edhrec:other', 'Other Commander', 'IMPORT_DECLARED')"
    )
    _observation(studio, "Foreign Obs", "edhrec:other", 20, 400)
    _signal(studio, "Sig Twentynine", "edhrec_commander_inclusion", 0.5, 14, 29)
    _signal(studio, "Sig Thirty", "edhrec_commander_inclusion", 0.5, 15, 30)
    _signal(studio, "Sig Thirty", "edhrec_commander_synergy", 0.25, None, None)
    _signal(studio, "Synergy Only", "edhrec_commander_synergy", 0.9, None, None)
    studio.connection.commit()
    unowned = _unowned(builder.pool_cards(studio, [COMMANDER], include_unowned=True))
    assert "Obs Twentynine" not in unowned
    assert "Sig Twentynine" not in unowned
    assert "Synergy Only" not in unowned  # only an inclusion figure selects a card
    assert "Foreign Obs" not in unowned  # bound to another commander
    assert unowned["Obs Thirty"]["selected_by"] == ["edhrec"]
    assert unowned["Obs Thirty"]["edhrec"]["denominator"] == 30  # type: ignore[index]
    sig = unowned["Sig Thirty"]
    assert sig["selected_by"] == ["edhrec"]
    # Chosen through card_signal: the card carries the signal figures, with n/N.
    assert sig["signals"]["inclusion"] == {"value": 0.5, "numerator": 15, "denominator": 30}  # type: ignore[index]
    assert sig["signals"]["synergy"]["value"] == 0.25  # type: ignore[index]
    assert sig["edhrec"]["origin"] == "signal"  # type: ignore[index]
    assert sig["edhrec"]["denominator"] == 30  # type: ignore[index]


def test_unowned_pool_splits_sim_readiness_and_keeps_saved_deck_cards(studio: StudioStore) -> None:
    _insert_scryfall(
        studio, oracle_id="o-kept", name="Kept Choice", colors="W", type_line="Instant"
    )
    _insert_scryfall(
        studio, oracle_id="o-walker", name="Test Walker", colors="W",
        type_line="Legendary Planeswalker — Test",
    )  # fmt: skip
    studio.connection.commit()
    default = builder.pool_cards(studio, [COMMANDER])
    assert "Kept Choice" not in _unowned(
        builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    )
    revision = create_revision(studio, deck_id="keep", name="Keep", cards=_deck())
    builder.write_draft(
        studio, "keep", "main", [*_deck(), RevisionCard("scryfall:o-kept", 1, "main")], revision
    )
    pool = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    unowned = _unowned(pool)
    assert unowned["Kept Choice"]["selected_by"] == ["in_saved_deck"]
    assert unowned["Test Walker"]["selected_by"] == ["planeswalker"]
    # the collection figure is the same as without the Zukauf cards; those are counted apart
    assert pool["sim_readiness"] == default["sim_readiness"]
    extra = pool["sim_readiness_unowned"]
    assert extra["total"] == len(unowned)  # type: ignore[index]
    assert pool["unowned_selection"]["total"] == len(unowned)  # type: ignore[index]
    assert pool["unowned_selection"]["counts"]["in_saved_deck"] == 1  # type: ignore[index]


def test_unowned_card_is_listed_once_when_catalog_cards_share_an_oracle_id(
    studio: StudioStore,
) -> None:
    db = studio.connection
    _insert_scryfall(
        studio, oracle_id="o-twice", name="Twice Walker", colors="U",
        type_line="Legendary Planeswalker — Twice",
    )  # fmt: skip
    for card_id in ("card:catalog:b", "card:catalog:a"):
        db.execute(
            "INSERT INTO card(card_id, oracle_name, oracle_id, color_identity, type_line, "
            "is_basic_land, commander_legal, source_id) VALUES (?, 'Twice Walker', 'o-twice', "
            "'U', 'Legendary Planeswalker — Twice', 0, 1, ?)",
            (card_id, _source_id(studio)),
        )
    db.commit()
    pool = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    rows = [c for c in pool["cards"] if c["name"] == "Twice Walker"]  # type: ignore[union-attr]
    assert len(rows) == 1
    assert rows[0]["card_id"] == "card:catalog:a"


def test_unowned_card_in_a_counted_scope_is_unknown_over_the_scope_denominator(
    studio: StudioStore,
) -> None:
    """When a gc_band scope has MARKING_MISSING (denominator 0), an unowned card stays
    unknown (hits=None, share=None, never 0) with the scope's own denominator (#1738)."""
    _insert_scryfall(
        studio, oracle_id="o-scope", name="Scope Walker", colors="G",
        type_line="Legendary Planeswalker — Scope",
    )  # fmt: skip
    studio.connection.commit()
    band = builder.pool_cards(studio, [COMMANDER], gc_band=GC_BAND_0, include_unowned=True)
    card = _unowned(band)["Scope Walker"]
    u = card["universe"]
    assert u["matched"] is False  # type: ignore[index]
    assert u["hits"] is None  # type: ignore[index]
    assert u["share"] is None  # type: ignore[index]
    assert "level" not in u  # type: ignore[operator]  # no level letter since Q1-b5 (#1680)
    assert u["denominator"] == band["universe"]["denominator"] == 0  # type: ignore[index]
    assert u["reason"] == universe_view.UNIVERSE_EMPTY  # type: ignore[index]
    assert u["filter_card"] is False  # type: ignore[index]
    # collection cards keep their counted rows; the default pool never carries unowned markers
    plain = builder.pool_cards(studio, [COMMANDER], gc_band=GC_BAND_0)
    assert all(
        c.get("universe", {}).get("reason") != builder.UNOWNED_NOT_COUNTED  # type: ignore[union-attr]
        for c in plain["cards"]  # type: ignore[union-attr]
    )


def test_unowned_cards_receive_real_universe_counts_in_profile_and_gc_band(
    studio: StudioStore,
) -> None:
    """Unowned scryfall: cards are counted over the exact same filtered universe decks as
    collection cards, with casefolding, front-face resolution and ambiguity protection (#1738)."""
    _insert_scryfall(
        studio, oracle_id="o-scope-hit", name="Scope Walker", colors="G",
        type_line="Legendary Planeswalker — Scope",
    )  # fmt: skip
    _insert_scryfall(
        studio, oracle_id="o-dfc", name="Unique Front // Hidden Back", colors="U",
        type_line="Legendary Planeswalker — DFC",
    )  # fmt: skip
    _insert_scryfall(
        studio, oracle_id="o-ambig", name="Forest // Ambivalent Back", colors="G",
        type_line="Legendary Planeswalker — Ambiguous",
    )  # fmt: skip
    _insert_scryfall(
        studio, oracle_id="o-absent", name="Absent Walker", colors="W",
        type_line="Legendary Planeswalker — Absent",
    )  # fmt: skip
    # Put Scope Walker in d1 with different case, Unique Front in d2 by its front face only.
    _corpus_card(studio, "d1", "scope walker", "")
    _corpus_card(studio, "d2", "Unique Front", "")
    # Mark all Scryfall cards with a known game_changer value (0, except one unused card = 1)
    # and set the DFC front_name so d1 and d2 resolve cleanly into gc_band:0
    # (d3 has "Unknown Card", so d3 stays gc_band:unknown -> gc_band:0 denominator == 2).
    studio.connection.execute(
        "UPDATE scryfall_card SET front_name = 'Unique Front' WHERE oracle_id = 'o-dfc'"
    )
    studio.connection.execute("UPDATE scryfall_card SET game_changer = 0")
    studio.connection.execute(
        "UPDATE scryfall_card SET game_changer = 1 WHERE name = 'Red Outsider'"
    )
    studio.connection.commit()

    # 1. Profile universe over all 3 bound decks (d1, d2, d3)
    universe.save_profile(studio, "all_bound", {"commanders": [COMMANDER], "min_universe": 1})
    prof = builder.pool_cards(studio, [COMMANDER], profile="all_bound", include_unowned=True)
    assert prof["universe"]["denominator"] == 3  # type: ignore[index]
    unowned_prof = _unowned(prof)
    walker = unowned_prof["Scope Walker"]["universe"]
    assert walker["matched"] is True  # type: ignore[index]
    assert walker["hits"] == 1  # type: ignore[index]
    assert walker["denominator"] == 3  # type: ignore[index]
    assert walker["share"] == pytest.approx(1 / 3)  # type: ignore[index]
    assert walker["filter_card"] is False  # type: ignore[index]
    assert walker["reason"] != builder.UNOWNED_NOT_COUNTED  # type: ignore[index]
    dfc = unowned_prof["Unique Front // Hidden Back"]["universe"]
    assert dfc["matched"] is True  # type: ignore[index]
    assert dfc["hits"] == 1  # type: ignore[index]
    assert dfc["denominator"] == 3  # type: ignore[index]
    assert dfc["share"] == pytest.approx(1 / 3)  # type: ignore[index]
    # Ambiguous front face ("Forest" is an exact collection card in d1 & d2): never steals
    # Forest's decks and never reports 0.
    ambig = unowned_prof["Forest // Ambivalent Back"]["universe"]
    assert ambig["matched"] is False  # type: ignore[index]
    assert ambig["hits"] is None  # type: ignore[index]
    assert ambig["share"] is None  # type: ignore[index]
    # Card absent from all universe decks stays unknown (hits=None, never 0).
    absent = unowned_prof["Absent Walker"]["universe"]
    assert absent["matched"] is False  # type: ignore[index]
    assert absent["hits"] is None  # type: ignore[index]
    assert absent["share"] is None  # type: ignore[index]
    assert absent["reason"] == universe_view.NAME_NOT_FOUND  # type: ignore[index]

    # 2. Game-Changer-Band universe (gc_band:0 has d1 & d2 -> denominator 2)
    band = builder.pool_cards(studio, [COMMANDER], gc_band=GC_BAND_0, include_unowned=True)
    assert band["universe"]["denominator"] == 2  # type: ignore[index]
    band_walker = _unowned(band)["Scope Walker"]["universe"]
    assert band_walker["matched"] is True  # type: ignore[index]
    assert band_walker["hits"] == 1  # type: ignore[index]
    assert band_walker["denominator"] == 2  # type: ignore[index]
    assert band_walker["share"] == pytest.approx(0.5)  # type: ignore[index]
    assert band_walker["filter_card"] is False  # type: ignore[index]

    # 3. Direct universe_view.pool_spread(..., extra_cards=...) keeps ambiguous_front_face flag
    direct = universe_view.pool_spread(
        studio,
        "all_bound",
        commander_names=[COMMANDER],
        extra_cards=[("scryfall:o-ambig", "Forest // Ambivalent Back")],
    )
    direct_by_id = {c["card_id"]: c for c in direct["cards"]}
    assert direct_by_id["scryfall:o-ambig"]["matched"] is False
    assert direct_by_id["scryfall:o-ambig"]["hits"] is None
    assert direct_by_id["scryfall:o-ambig"].get("ambiguous_front_face") is True


def test_unowned_corpus_case_variants_union_decks_without_loss_or_double_count(
    studio: StudioStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Case variants of an unowned card across corpus decks merge by deck-id union:
    deck d1 with both 'Case Card' and 'case card' plus deck d2 with 'case card' counts
    as exactly 2 decks — never 1 (setdefault/exact shadow) and never 3 (naive sum) (#1738)."""
    _insert_scryfall(studio, oracle_id="o-case", name="Case Card", colors="U", type_line="Instant")
    _corpus_card(studio, "d1", "Case Card", "")
    _corpus_card(studio, "d1", "case card", "")
    _corpus_card(studio, "d2", "case card", "")
    studio.connection.commit()
    total = builder.cohort_sizes(studio, [COMMANDER])[builder.ALL_DECKS]
    assert total == 3
    # 50 % of 3 decks needs >= 2 decks (1*100 < 50*3, 2*100 >= 50*3): proves the threshold
    # itself sees the merged count 2 rather than 1.
    monkeypatch.setattr(builder, "UNOWNED_MIN_CORPUS_PCT", 50)
    pool = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    card = _unowned(pool)["Case Card"]
    assert card["selected_by"] == ["corpus"]
    assert card["decks"][builder.ALL_DECKS] == 2  # type: ignore[index]


def test_saved_deck_criterion_is_bound_to_the_commander_and_ignores_history(
    studio: StudioStore,
) -> None:
    for oracle_id, name in (("o-foreign-pick", "Foreign Pick"), ("o-old-pick", "Old Pick")):
        _insert_scryfall(studio, oracle_id=oracle_id, name=name, colors="G", type_line="Instant")
    studio.connection.commit()
    before = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    # A deck under another commander (another commander-zone card) with a green pick.
    other = [RevisionCard("card:project:0101", 1, "commander")]
    other += [RevisionCard(f"card:project:{110 + i:04d}") for i in range(10)]
    revision = create_revision(studio, deck_id="other", name="Other", cards=other)
    builder.write_draft(
        studio, "other", "main", [*other, RevisionCard("scryfall:o-foreign-pick", 1)], revision
    )
    # A deck of this commander whose OLD revision held a pick that the head dropped.
    first = create_revision(
        studio,
        deck_id="mine",
        name="Mine",
        cards=[*_deck(), RevisionCard("scryfall:o-old-pick", 1)],
    )
    create_revision(studio, deck_id="mine", name="Mine", cards=_deck(), parent_revision_id=first)
    after = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    assert "Foreign Pick" not in _unowned(after)
    assert "Old Pick" not in _unowned(after)
    assert after["unowned_selection"] == before["unowned_selection"]
    assert len(_unowned(after)) == len(_unowned(before))


def test_saved_deck_card_ids_draft_inheritance_partners_and_oracle_equivalence(
    studio: StudioStore,
) -> None:
    """Closes #1669 test gaps (#1738):
    (a) a deck_draft with an empty commander zone inherits its branch head's commander;
    (b) empty commander_ids and strict partner subsets (commanders < wanted / wanted < commanders)
        are excluded;
    (c) scryfall:<oracle_id> equivalence works in both commander directions AND when a second
        materialized catalog id of the same oracle_id sits in the maindeck."""
    db = studio.connection
    cmd_row = db.execute(
        "SELECT card_id, oracle_id FROM card WHERE oracle_name = ?", (COMMANDER,)
    ).fetchone()
    cmd_id, cmd_oid = str(cmd_row["card_id"]), str(cmd_row["oracle_id"])
    partner_id = "card:project:0101"

    for oid, name in (
        ("o-draft-inherit", "Draft Inherit Pick"),
        ("o-partner-pick", "Partner Only Pick"),
        ("o-cmd-scry", "Scryfall Cmd Pick"),
        ("o-mat-pick", "Materialized Pick"),
    ):
        _insert_scryfall(studio, oracle_id=oid, name=name, colors="G", type_line="Instant")
    # Two catalog rows for the same oracle_id (no inventory): MIN(card_id) picks card:mat:a,
    # while the saved deck references card:mat:b.
    for cid in ("card:mat:a", "card:mat:b"):
        db.execute(
            "INSERT INTO card(card_id, oracle_name, oracle_id, color_identity, type_line, "
            "is_basic_land, commander_legal, source_id) VALUES (?, 'Materialized Pick', "
            "'o-mat-pick', 'G', 'Instant', 0, 1, ?)",
            (cid, _source_id(studio)),
        )
    db.commit()

    # (a) Draft with empty commander zone inherits branch head commander
    head = create_revision(studio, deck_id="draft-inh", name="Draft Inh", cards=_deck())
    builder.write_draft(
        studio,
        "draft-inh",
        "main",
        [RevisionCard("scryfall:o-draft-inherit", 1, "main")],
        head,
    )
    saved_single = builder._saved_deck_card_ids(db, [cmd_id])
    assert "scryfall:o-draft-inherit" in saved_single

    # (b) Empty commander_ids returns empty set; partner subsets excluded
    assert builder._saved_deck_card_ids(db, []) == set()
    partner_cards = [
        RevisionCard(cmd_id, 1, "commander"),
        RevisionCard(partner_id, 1, "commander"),
        RevisionCard("scryfall:o-partner-pick", 1, "main"),
    ]
    create_revision(studio, deck_id="partner-deck", name="Partner", cards=partner_cards)
    # wanted < commanders: single-commander query must NOT include partner deck's pick
    assert "scryfall:o-partner-pick" not in builder._saved_deck_card_ids(db, [cmd_id])
    # commanders < wanted: partner query must NOT include single-commander deck's pick
    saved_partner = builder._saved_deck_card_ids(db, [cmd_id, partner_id])
    assert "scryfall:o-partner-pick" in saved_partner
    assert "scryfall:o-draft-inherit" not in saved_partner

    # (c1) Commander equivalence: catalog id in deck vs scryfall:<oid> in query
    assert "scryfall:o-draft-inherit" in builder._saved_deck_card_ids(db, [f"scryfall:{cmd_oid}"])

    # (c2) Commander equivalence: scryfall:<oid> in deck vs catalog id in query
    create_revision(
        studio,
        deck_id="scry-cmd",
        name="Scry Cmd",
        cards=[
            RevisionCard(f"scryfall:{cmd_oid}", 1, "commander"),
            RevisionCard("scryfall:o-cmd-scry", 1, "main"),
        ],
    )
    assert "scryfall:o-cmd-scry" in builder._saved_deck_card_ids(db, [cmd_id])

    # (c3) Second materialized catalog id of the same oracle_id in maindeck -> still selected
    create_revision(
        studio,
        deck_id="mat-deck",
        name="Mat Deck",
        cards=[*_deck(), RevisionCard("card:mat:b", 1, "main")],
    )
    pool = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    unowned = _unowned(pool)
    assert unowned["Draft Inherit Pick"]["selected_by"] == ["in_saved_deck"]
    assert unowned["Scryfall Cmd Pick"]["selected_by"] == ["in_saved_deck"]
    assert "Partner Only Pick" not in unowned
    assert unowned["Materialized Pick"]["card_id"] == "card:mat:a"
    assert unowned["Materialized Pick"]["selected_by"] == ["in_saved_deck"]


def test_deck_filter_api_with_unowned_card_is_honest(studio: StudioStore) -> None:
    """/api/deck-filter ('Teilmenge') fails closed with HTTP 422 when filtering by an unowned
    card outside the collection pool, and returns honest subset counts for collection cards
    even when unowned cards are present in the store and corpus (#1738, #1669)."""
    _insert_scryfall(
        studio, oracle_id="o-df-unowned", name="Unowned Filter Card", colors="G",
        type_line="Legendary Planeswalker — Filter",
    )  # fmt: skip
    _corpus_card(studio, "d1", "Unowned Filter Card", "o-df-unowned")
    studio.connection.commit()

    assert studio.path is not None
    folder = studio.path.parent
    studio.close()

    with TestClient(create_app(folder)) as client:
        r_unowned = client.get(
            "/api/deck-filter",
            params={"commander": COMMANDER, "card": "Unowned Filter Card"},
        )
        assert r_unowned.status_code == 422
        assert "Unowned Filter Card" in r_unowned.json()["detail"]

        r_owned = client.get(
            "/api/deck-filter",
            params={"commander": COMMANDER, "card": "Forest"},
        )
        assert r_owned.status_code == 200
        body = r_owned.json()
        assert body["decks"] == 2
        assert body["of"] == 3
        assert all(not str(c["card_id"]).startswith("scryfall:") for c in body["cards"])


def test_unowned_cards_do_not_break_the_counted_universe_of_the_collection(
    studio: StudioStore,
) -> None:
    """In a counted deck-list universe (``decklist_universe:...``), collection cards get their
    count (or counted zero), while unowned ``scryfall:`` cards get their real ``counted`` entry
    when present in ``card_signal`` and stay absent (unknown, never 0) when absent or
    front-face-ambiguous (#1648, #1738)."""
    _insert_scryfall(
        studio, oracle_id="o-cu", name="Counted Walker", colors="G",
        type_line="Legendary Planeswalker — Counted",
    )  # fmt: skip
    _insert_scryfall(
        studio, oracle_id="o-cu-hit", name="Counted Unowned Walker", colors="U",
        type_line="Legendary Planeswalker — CountedHit",
    )  # fmt: skip
    owned = str(
        studio.connection.execute(
            "SELECT oracle_name FROM card WHERE oracle_name <> ? ORDER BY card_id LIMIT 1",
            (COMMANDER,),
        ).fetchone()[0]
    )
    _insert_scryfall(
        studio, oracle_id="o-cu-ambig", name=f"{owned} // Back Face", colors="G",
        type_line="Legendary Planeswalker — Ambiguous",
    )  # fmt: skip
    studio.connection.execute(
        "INSERT INTO card_signal(commander_name, signal, card_name, value, numerator, "
        "denominator, source_id) VALUES (?, 'decklist_universe:edhrec:3', ?, 0.4, 40, 100, ?)",
        (COMMANDER, owned, _source_id(studio)),
    )
    # The counted importer requires the commander to appear in every source deck.
    studio.connection.execute(
        "INSERT INTO card_signal(commander_name, signal, card_name, value, numerator, "
        "denominator, source_id) VALUES (?, 'decklist_universe:edhrec:3', ?, 1.0, 100, 100, ?)",
        (COMMANDER, COMMANDER, _source_id(studio)),
    )
    # Different case in card_signal still matches the unowned scryfall: card cleanly.
    studio.connection.execute(
        "INSERT INTO card_signal(commander_name, signal, card_name, value, numerator, "
        "denominator, source_id) VALUES (?, 'decklist_universe:edhrec:3', ?, 0.25, 25, 100, ?)",
        (COMMANDER, "counted unowned walker", _source_id(studio)),
    )
    studio.connection.commit()
    pool = builder.pool_cards(studio, [COMMANDER], include_unowned=True)
    assert pool["counted_universe"]["counted"] == "counted:edhrec:3"  # type: ignore[index]
    by_name = {str(c["name"]): c for c in pool["cards"]}  # type: ignore[union-attr]
    assert by_name[owned]["counted"] == {"hits": 40, "denominator": 100, "share": 0.4}
    # Zukauf card WITH a stored card_signal row receives its real count
    assert by_name["Counted Unowned Walker"]["in_collection"] is False
    assert by_name["Counted Unowned Walker"]["counted"] == {
        "hits": 25,
        "denominator": 100,
        "share": 0.25,
    }
    # Zukauf card WITHOUT a stored card_signal row stays unknown (no entry), never 0
    assert "counted" not in by_name["Counted Walker"]
    assert by_name["Counted Walker"]["in_collection"] is False
    # Zukauf card whose front face collides with an exact collection card stays unknown
    assert "counted" not in by_name[f"{owned} // Back Face"]


def test_combo_caches_detect_same_size_same_mtime_rewrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``load_spellbook_combo_cards`` and ``_cached_combo_partners`` stamp the combo file by
    content (SHA-256 + size), so rewriting it with the exact same byte length and identical
    ``mtime_ns`` is observed immediately (#1615)."""
    import os

    from commander_lab.studio import sources

    combos_path = tmp_path / "spellbook_combos.json"
    first = json.dumps({"combos": [{"commander": "Chulane", "cards": ["Card A", "Card B"]}]})
    second = json.dumps({"combos": [{"commander": "Chulane", "cards": ["Card X", "Card Y"]}]})
    assert len(first.encode("utf-8")) == len(second.encode("utf-8"))

    combos_path.write_text(first, encoding="utf-8")
    mtime_ns = combos_path.stat().st_mtime_ns
    monkeypatch.setattr(builder, "_COMBO_PARTNERS_PATH", combos_path)

    assert sources.load_spellbook_combo_cards(combos_path, commander="Chulane") == {
        "Card A",
        "Card B",
    }
    assert "card a||card b" in builder._cached_combo_partners(["Chulane, Teller of Tales"])

    # Overwrite with identical byte size AND restore the exact original mtime_ns.
    combos_path.write_text(second, encoding="utf-8")
    os.utime(combos_path, ns=(mtime_ns, mtime_ns))
    assert combos_path.stat().st_mtime_ns == mtime_ns
    assert combos_path.stat().st_size == len(first.encode("utf-8"))

    assert sources.load_spellbook_combo_cards(combos_path, commander="Chulane") == {
        "Card X",
        "Card Y",
    }
    partners_after = builder._cached_combo_partners(["Chulane, Teller of Tales"])
    assert "card x||card y" in partners_after
    assert "card a||card b" not in partners_after


def test_draw_probabilities_multiplayer_windows_keep_legacy_two_player_start() -> None:
    # #2310 Block A: FFA sees 7 + T cards (turn 3 -> 10, turn 4 -> 11); the
    # legacy 9/10-card windows keep their exact values and are labelled as
    # the two-player starting player's window (6 + T), never reinterpreted.
    dp = builder.draw_probabilities(99, 38)
    assert dp is not None
    turn_3 = dp["turn_3_draw_10"]
    turn_4 = dp["turn_4_draw_11"]
    legacy_3 = dp["turn_3_draw_9"]
    legacy_4 = dp["turn_4_draw_10"]
    assert isinstance(turn_3, dict) and isinstance(turn_4, dict)
    assert isinstance(legacy_3, dict) and isinstance(legacy_4, dict)
    assert turn_3["turn"] == 3 and turn_3["draws"] == 10
    assert turn_3["window"] == "multiplayer_free_for_all"
    assert turn_3["at_least_3_lands"] == 0.819
    assert turn_4["turn"] == 4 and turn_4["draws"] == 11
    assert turn_4["window"] == "multiplayer_free_for_all"
    assert turn_4["at_least_4_lands"] == 0.6757
    assert legacy_3["turn"] == 3 and legacy_3["draws"] == 9
    assert legacy_3["window"] == "two_player_starting_player"
    assert legacy_3["at_least_3_lands"] == 0.7482
    assert legacy_4["turn"] == 4 and legacy_4["draws"] == 10
    assert legacy_4["window"] == "two_player_starting_player"
    assert legacy_4["at_least_4_lands"] == 0.5828


def test_deck_shape_unknown_mana_value_is_separate_not_zero() -> None:
    # #2310 unknown semantics: a known nonland without a mana value is not a
    # 0-mana-value spell. The curve and the known mean cover known values
    # only, the unknown count is explicit, and the full-list mean is null.
    def row(**overrides: object) -> dict[str, object]:
        base: dict[str, object] = {
            "zone": "main",
            "quantity": 1,
            "type_line": "Creature",
            "color_identity": "",
            "produced_mana": "",
            "mana_value": 2.0,
            "mana_cost": "",
        }
        base.update(overrides)
        return base

    shape = builder.deck_shape(  # type: ignore[arg-type]
        [
            row(zone="commander", type_line="Legendary Creature", color_identity="G"),
            row(type_line="Basic Land — Forest", quantity=2, mana_value=0.0, produced_mana="G"),
            row(quantity=2, mana_value=2.0),
            row(quantity=1, mana_value=4.0),
            row(quantity=3, mana_value=None, mana_cost="{G}"),
        ]
    )
    assert shape["lands"] == 2
    assert shape["nonland"] == 6
    curve = shape["curve"]
    assert isinstance(curve, dict)
    assert curve["0"] == 0 and curve["2"] == 2 and curve["4"] == 1
    assert sum(curve.values()) == 3
    assert shape["mana_value"] is None
    assert shape["mana_value_unknown"] == 3
    assert shape["mana_value_known_count"] == 3
    assert shape["mana_value_known"] == round((2 * 2.0 + 4.0) / 3, 2)
    # Pips are read from the cost, which is known even without a mana value.
    assert shape["pips"] == {"G": 3}
    known_only = builder.deck_shape(  # type: ignore[arg-type]
        [row(quantity=2, mana_value=2.0), row(quantity=1, mana_value=4.0)]
    )
    assert known_only["mana_value"] == round((2 * 2.0 + 4.0) / 3, 2)
    assert known_only["mana_value_unknown"] == 0
    assert known_only["mana_value_known_count"] == 3
    empty_value = builder.deck_shape([row(mana_value="")])  # type: ignore[arg-type]
    assert empty_value["mana_value"] is None
    assert empty_value["mana_value_unknown"] == 1


def test_draw_probabilities_opening_window_metadata_and_small_deck() -> None:
    assert builder.draw_probabilities(9, 3) is None
    dp = builder.draw_probabilities(99, 38)
    assert dp is not None
    opening = dp["opening_7"]
    assert isinstance(opening, dict)
    assert opening["turn"] == 0 and opening["draws"] == 7
    assert opening["window"] == "opening_hand"


def test_usage_identity_observations_keep_source_context_and_reject_wrong_ids(
    studio: StudioStore,
) -> None:
    db = studio.connection
    db.execute(
        "INSERT INTO commander_binding VALUES ('observation_cohort', 'cohort', 'Test Commander', 'test')"
    )
    source, other = [r[0] for r in db.execute("SELECT source_id FROM source LIMIT 2")]
    forest, rat = "card:project:0002", "card:project:0007"
    for cid, oid, n, src, snap, role in (
        (forest, "oracle-forest", 2, source, "2026-01-01", None),
        (forest, "oracle-forest", 2, source, "2026-01-01", None),  # exact duplicate
        (forest, "oracle-forest", 2, other, "2026-01-01", None),
        (forest, "oracle-forest", 2, source, "2026-01-02", None),
        (forest, "oracle-forest", 2, source, "2026-01-01", "land"),
        (rat, "oracle-swarm-rat", 8, source, None, None),
        (forest, "oracle-swarm-rat", 9, source, None, None),
        (None, "oracle-swarm-rat", 7, source, None, None),
        (None, "oracle-forest", 0, source, None, None),
        (None, None, 1, source, None, None),
    ):
        db.execute(
            "INSERT INTO observation(card_id,oracle_id,card_name,metric,cohort,numerator,"
            "denominator,source_id,data_class,snapshot,role) "
            "VALUES (?,?,'Forest','inclusion_pct','cohort',?,10,?,'OBSERVED_DECK',?,?)",
            (cid, oid, n, src, snap, role),
        )
    rows = builder.card_detail(studio, forest, ["Test Commander"])["observations"]
    assert isinstance(rows, list)
    assert sorted(row["numerator"] for row in rows) == [0, 1, 2, 2, 2, 2]
    assert {row["source_id"] for row in rows} == {source, other}
    assert {row["role"] for row in rows} == {None, "land"}
    assert builder.card_detail(studio, forest, ["Other"])["observations"] == []
    db.execute("UPDATE card SET oracle_name='Forest' WHERE card_id=?", (rat,))
    rows = builder.card_detail(studio, forest, ["Test Commander"])["observations"]
    assert isinstance(rows, list)
    assert sorted(row["numerator"] for row in rows) == [0, 2, 2, 2, 2]


def test_usage_identity_playgroup_conflicts_never_bind_by_another_key(
    studio: StudioStore, tmp_path: Path
) -> None:
    from commander_lab.studio.import_all import completeness

    db = studio.connection
    forest, rat = "card:project:0002", "card:project:0007"
    f = tmp_path / "atlas.json"
    good = {"oracle_id": "oracle-swarm-rat", "card_name": "Swarm Rat", "live_inclusion_pct": 99}
    f.write_text(
        json.dumps(
            [
                {**good, "card_id": forest},
                {**good, "card_id": "foreign"},
                {"card_name": "Forest", "card_id": "foreign"},
                {**good, "card_name": "Forest"},
                {**good, "dataset_identifier": "oracle-forest"},
                {**good, "oracle_id": ["oracle-swarm-rat"]},
            ]
        ),
        encoding="utf-8",
    )
    assert importers.import_playgroup_atlas(studio, f)["records_imported"] == 0
    f.write_text(json.dumps(good), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, f)["records_imported"] == 1
    db.execute("UPDATE playgroup_card_atlas SET card_id=?", (forest,))  # older bad import
    for card in (forest, rat):
        assert builder.card_detail(studio, card, ["Test Commander"])["playgroup"] is None
    pool = builder.pool_cards(studio, ["Test Commander"])["cards"]
    assert isinstance(pool, list) and all(c["playgroup"] is None for c in pool)
    _, layers = completeness(studio, "Test Commander")
    assert next(layer["covered"] for layer in layers if layer["key"] == "playgroup") == 0


def test_usage_identity_playgroup_unknowns_and_source_replacement(
    studio: StudioStore, tmp_path: Path
) -> None:
    db = studio.connection
    forest, rat = "card:project:0002", "card:project:0007"
    f = tmp_path / "atlas.json"
    db.execute("UPDATE card SET oracle_name='Forest' WHERE card_id=?", (rat,))
    f.write_text(json.dumps({"card_name": "Forest"}), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, f)["records_imported"] == 0
    db.execute("UPDATE card SET oracle_name='Swarm Rat' WHERE card_id=?", (rat,))
    data = {"card_name": "Forest", "retrieved_at_utc": "2026-06-01T10:00:00Z"}
    f.write_text(
        json.dumps(
            {
                **data,
                "top_commanders": [
                    {"rank": 1, "commander_name": "Unknown"},
                    {"rank": 2, "commander_name": "Zero", "decks_count": 0},
                    {"rank": 3, "commander_name": "Fraction", "decks_count": 0.4},
                    {"rank": 4, "commander_name": "Malformed", "decks_count": "inf"},
                ],
                "times_brought": "9e900",
                "decks_running": "NaN",
                "live_inclusion_pct": "Infinity",
                "final_zones": [{"zone_name": "Unknown"}, {"zone_name": "Zero", "pct": 0}],
            }
        ),
        encoding="utf-8",
    )
    assert importers.import_playgroup_atlas(studio, f) == {
        "records_imported": 1,
        "top_commanders_imported": 1,
        "final_zones_imported": 1,
    }
    detail = builder.card_detail(studio, forest, ["Test Commander"])["playgroup"]
    assert isinstance(detail, dict)
    assert [(c["rank"], c["decks_count"]) for c in detail["top_commanders"]] == [(2, 0)]
    assert [(z["zone_name"], z["pct"]) for z in detail["final_zones"]] == [("Zero", 0.0)]
    pool = builder.pool_cards(studio, ["Test Commander"])["cards"]
    assert isinstance(pool, list)
    pg = next(c["playgroup"] for c in pool if c["card_id"] == forest)
    assert pg["source_id"] == detail["source_id"]
    assert pg["retrieved_at_utc"] == data["retrieved_at_utc"]
    assert pg["live_inclusion_pct"] is None
    assert detail["times_brought"] is None and detail["decks_running"] is None
    f.write_text(json.dumps({"card_name": "Forest", "live_inclusion_pct": 0}), encoding="utf-8")
    importers.import_playgroup_atlas(studio, f)
    updated = builder.card_detail(studio, forest, ["Test Commander"])["playgroup"]
    assert isinstance(updated, dict)
    assert updated["live_inclusion_pct"] == 0 and updated["retrieved_at_utc"] is None
    assert updated["top_commanders"] == [] and updated["final_zones"] == []


def test_usage_identity_unowned_catalog_key_is_not_an_opaque_project_id(
    studio: StudioStore, tmp_path: Path
) -> None:
    _insert_scryfall(studio, oracle_id="new", name="New Card", colors="U", type_line="Creature")
    f = tmp_path / "atlas.json"
    card = {"card_name": "New Card", "oracle_id": "new", "live_inclusion_pct": 12}
    f.write_text(json.dumps({**card, "card_id": "scryfall:other"}), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, f)["records_imported"] == 0
    f.write_text(json.dumps({**card, "card_id": "scryfall:new"}), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, f)["records_imported"] == 1
    pg = builder.card_detail(studio, "scryfall:new", [COMMANDER])["playgroup"]
    assert isinstance(pg, dict) and pg["live_inclusion_pct"] == 12
    assert pg["card_id"] is None  # no collection entry created


def test_usage_identity_only_unambiguous_names_can_bind_playgroup(
    studio: StudioStore, tmp_path: Path
) -> None:
    db = studio.connection
    path = tmp_path / "atlas.json"
    rat = {"card_name": "Swarm Rat", "oracle_id": "oracle-swarm-rat"}
    path.write_text(json.dumps({**rat, "card_id": "scryfall:oracle-swarm-rat"}), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, path)["records_imported"] == 1
    db.execute("UPDATE card SET oracle_id=NULL, oracle_name='Swarm Rat' WHERE oracle_name='Forest'")
    path.write_text(json.dumps({"card_name": "Swarm Rat"}), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, path)["records_imported"] == 0
    _insert_scryfall(studio, oracle_id="beta", name="Beta", colors="U", type_line="Instant")
    path.write_text(
        json.dumps(
            {
                "card_name": "Beta",
                "oracle_id": "beta",
                "card_id": "10000000-0000-0000-0000-000000000001",
            }
        ),
        encoding="utf-8",
    )
    assert importers.import_playgroup_atlas(studio, path)["records_imported"] == 0


def test_usage_identity_observation_front_alias_crossed_and_blank_keys(studio: StudioStore) -> None:
    db = studio.connection
    cohort = "edhrec:source"
    _bind_observation(studio, cohort)
    _insert_scryfall(studio, oracle_id="beta", name="Beta", colors="U", type_line="Instant")
    _insert_scryfall(
        studio, oracle_id="dual", name="Beta // Other", colors="U", type_line="Instant"
    )
    db.execute("UPDATE scryfall_card SET front_name='Beta' WHERE oracle_id='dual'")
    _observation(studio, "Beta", cohort, 8, 50)
    _observation(studio, "Beta // Other", cohort, 0, 30)
    assert builder.card_detail(studio, "scryfall:beta", [COMMANDER])["observations"] == []
    rows = builder.card_detail(studio, "scryfall:dual", [COMMANDER])["observations"]
    assert isinstance(rows, list) and [r["numerator"] for r in rows] == [0]
    db.execute("UPDATE card SET oracle_id='' WHERE oracle_name='Reserved Bear'")
    for cid, oid in (
        ("card:project:0002", "oracle-swarm-rat"),
        (None, ""),
        (None, "oracle-swarm-rat"),
    ):
        db.execute(
            "INSERT INTO observation(card_id, oracle_id, card_name, metric, cohort, value, "
            "numerator, denominator, data_class, source_id) VALUES "
            "(?, ?, 'Beta', 'inclusion_pct', ?, 50, 25, 50, 'OBSERVED_DECK', ?)",
            (cid, oid, cohort, _source_id(studio)),
        )
    assert builder.card_detail(studio, "card:project:0006", [COMMANDER])["observations"] == []
    assert "card:project:0002" not in builder.widest_edhrec_rows(db, [COMMANDER])
    unowned = _unowned(builder.pool_cards(studio, [COMMANDER], include_unowned=True))
    assert "Beta" not in unowned and "Beta // Other" in unowned
    assert unowned["Beta // Other"]["edhrec"]["numerator"] == 0  # type: ignore[index]

    # An explicit ID may use a different spelling, never the other card's cohort.
    _observation(studio, "Other spelling", cohort, 0, 60)
    db.execute("UPDATE observation SET oracle_id='beta' WHERE card_name='Other spelling'")
    unowned = _unowned(builder.pool_cards(studio, [COMMANDER], include_unowned=True))
    assert unowned["Beta"]["edhrec"]["denominator"] == 60  # type: ignore[index]
    from commander_lab.studio import evidence

    measured = evidence._observations(db, {"Beta": "card:project:0002"}, [COMMANDER])
    assert "card:project:0002" not in measured
    assert [r["numerator"] for r in measured["card:project:0007"]] == [25]


def test_usage_identity_only_one_resolved_source_row_and_valid_atlas(
    studio: StudioStore, tmp_path: Path
) -> None:
    from commander_lab.studio import answer_models, evidence

    db = studio.connection
    cohort = "edhrec:source"
    _bind_observation(studio, cohort)
    card = "card:project:0002"
    ids = {"Forest": card}
    for cid, oid, name in (
        (None, "oracle-forest", "Other"),
        (card, None, "Forest"),
        (None, None, "Forest"),
        (card, "oracle-forest", "Forest"),
    ):
        db.execute(
            "INSERT INTO observation(card_id, oracle_id, card_name, metric, cohort, value, "
            "numerator, denominator, data_class, source_id) VALUES "
            "(?, ?, ?, 'inclusion_pct', ?, 0, 0, 50, 'OBSERVED_DECK', ?)",
            (cid, oid, name, cohort, _source_id(studio)),
        )
        assert builder.widest_edhrec_rows(db, [COMMANDER])[card]["numerator"] == 0
        assert len(evidence._observations(db, ids, [COMMANDER])[card]) == 1
    f = tmp_path / "atlas.json"
    f.write_text(json.dumps({"card_name": "Forest", "live_inclusion_pct": 0}), encoding="utf-8")
    assert importers.import_playgroup_atlas(studio, f)["records_imported"] == 1
    answer_models.PoolAnswer.model_validate(builder.pool_cards(studio, [COMMANDER]))
    answer_models.EvidenceAnswer.model_validate(evidence.pool_evidence(studio, [COMMANDER]))
    db.execute("UPDATE playgroup_card_atlas SET format_mode='duel'")
    detail = evidence.card_evidence(studio, card, [COMMANDER])["card"]
    assert isinstance(detail, dict)
    assert detail["layers"]["observed_game"]["status"] == evidence.NOT_COLLECTED
