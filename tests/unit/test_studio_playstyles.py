"""Researched playstyle recommendations in BUILD (#2630).

The card names of the synthetic store are invented; only the two commander names are real, because
the research files are keyed by them. No test reads a price, and no value ever stands for unknown.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, builder, playstyle_data, ratings
from commander_lab.studio.web import create_app
from tests.unit.studio_synth import SOURCE, add_card, make_store

CHULANE = "Chulane, Teller of Tales"
ROOT = Path(__file__).resolve().parents[2]

Json = dict[str, object]


def _loc(text: str) -> Json:
    return {"de": f"{text} (de)", "en": f"{text} (en)"}


def _rec(oracle_id: str, name: str, *, cut: Json | None = None, sources: list[str]) -> Json:
    return {
        "oracle_id": oracle_id,
        "name": name,
        "task": _loc("task"),
        "why": _loc("why"),
        "cut_hint": None,
        "cut": cut,
        "sources": sources,
    }


def _source(source_id: str, kind: str, status: str = "read") -> Json:
    return {
        "id": source_id,
        "title": f"Title {source_id}",
        "author_or_site": "Invented site",
        "url": f"https://example.org/{source_id}",
        "published": None,
        "accessed": "2026-12-30",
        "kind": kind,
        "status": status,
        "transfer": False,
    }


def _research() -> Json:
    return {
        "schema": "studio-playstyles-1",
        "commander": CHULANE,
        "commander_oracle_id": "o-chulane",
        "observed_on": "2026-12-30",
        "note": _loc("note"),
        "sources": [
            _source("guide", "primer"),
            _source("data", "data"),
            _source("closed", "article", "snippet_only"),
        ],
        "styles": [
            {
                "id": "bounce",
                "title": _loc("Bounce"),
                "plan": _loc("plan"),
                "mulligan": _loc("mulligan"),
                "key_turns": _loc("turns"),
                "win_conditions": _loc("win"),
                "weaknesses": _loc("weak"),
                "inferred": ["mulligan"],
                "sources": ["guide", "data"],
                "recommendations": [
                    _rec("o-drake", "Owned Drake", sources=["guide"]),
                    _rec(
                        "o-owl",
                        "Busy Owl",
                        cut={"oracle_id": "o-guidecut", "name": "Guide Cut"},
                        sources=["data"],
                    ),
                    _rec(
                        "o-shop",
                        "Shop Cat",
                        cut={"oracle_id": "o-absent", "name": "Absent Card"},
                        sources=["closed", "data"],
                    ),
                    _rec("o-land", "New Land", sources=["data"]),
                    _rec("o-banned", "Banned Thing", sources=["data"]),
                    _rec("o-red", "Red Thing", sources=["data"]),
                    _rec("o-ghost", "Ghost Card", sources=["data"]),
                    _rec("o-indeck", "Already There", sources=["data"]),
                ],
            }
        ],
        "disagreements": [{"de": "uneinig", "en": "disputed", "sources": ["guide", "data"]}],
    }


def _write(folder: Path, data: Json) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "chulane.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def research(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "playstyles"
    _write(folder, _research())
    monkeypatch.setattr(playstyle_data, "FOLDER", folder)
    return folder


def _public(
    store: StudioStore,
    oracle_id: str,
    name: str,
    *,
    type_line: str = "Creature — Test",
    identity: str = "G",
    legality: str = "legal",
) -> None:
    store.connection.execute(
        "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, mana_cost, "
        "mana_value, type_line, oracle_text, color_identity, commander_legality, keywords, "
        "produced_mana, image_front, source_id) VALUES (?, ?, ?, ?, 'normal', '{2}', 2, "
        "?, '', ?, ?, '[]', '', ?, ?)",
        (
            oracle_id,
            f"s-{oracle_id}",
            name,
            name,
            type_line,
            identity,
            legality,
            f"https://cards.scryfall.io/normal/front/0/0/{oracle_id}.jpg",
            SOURCE,
        ),
    )


def _owned(
    store: StudioStore,
    oracle_id: str,
    name: str,
    *,
    type_line: str = "Creature — Test",
    identity: str = "G",
    free: int = 1,
) -> str:
    card_id = add_card(store, name, type_line=type_line, identity=identity)
    store.connection.execute(
        "UPDATE card SET oracle_id = ? WHERE card_id = ?", (oracle_id, card_id)
    )
    store.connection.execute(
        "UPDATE inventory SET available_lower_bound = ? WHERE card_id = ?", (free, card_id)
    )
    _public(store, oracle_id, name, type_line=type_line, identity=identity)
    return card_id


@pytest.fixture
def studio(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    folder = tmp_path / "studio"
    store = make_store(folder)
    ids = {
        "cmd": _owned(
            store, "o-chulane", CHULANE, type_line="Legendary Creature — Test", identity="GWU"
        ),
        "drake": _owned(store, "o-drake", "Owned Drake", identity="U"),
        "owl": _owned(store, "o-owl", "Busy Owl", identity="U", free=0),
        "guidecut": _owned(store, "o-guidecut", "Guide Cut"),
        "indeck": _owned(store, "o-indeck", "Already There"),
        "beast": _owned(store, "o-beast", "Plain Beast"),
        "oldland": _owned(store, "o-oldland", "Old Land", type_line="Land"),
        "forest": _owned(
            store, "o-forest", "Plain Forest", type_line="Basic Land — Forest", free=99
        ),
        "land": _owned(store, "o-land", "New Land", type_line="Land"),
    }
    store.connection.execute(
        "UPDATE card SET is_basic_land = 1 WHERE card_id = ?", (ids["forest"],)
    )
    _public(store, "o-shop", "Shop Cat", identity="W")
    _public(store, "o-banned", "Banned Thing", legality="banned")
    _public(store, "o-red", "Red Thing", identity="R")
    store.connection.commit()
    store.close()
    return folder, ids


def _draft(ids: dict[str, str], *names: str, size: int = 0) -> list[Json]:
    """The commander and the named cards, filled up with basic lands to ``size`` cards."""
    cards: list[Json] = [{"card_id": ids["cmd"], "quantity": 1, "zone": "commander"}]
    cards += [{"card_id": ids[name], "quantity": 1, "zone": "main"} for name in names]
    if size > len(cards):
        cards.append({"card_id": ids["forest"], "quantity": size - len(cards), "zone": "main"})
    return cards


def _ask(folder: Path, cards: list[Json], commander: str = CHULANE) -> tuple[int, Json]:
    client = TestClient(create_app(folder), headers={"X-Studio": "1"})
    answer = client.post("/api/recommendations", json={"commander": commander, "cards": cards})
    return answer.status_code, answer.json()


def _by_name(answer: Json) -> dict[str, Json]:
    styles = answer["styles"]
    assert isinstance(styles, list)
    return {item["name"]: item for item in styles[0]["recommendations"]}


def test_the_loader_reads_a_valid_file(research: Path) -> None:
    found = playstyle_data.load(CHULANE)
    assert found is not None
    assert [style["id"] for style in found["styles"]] == ["bounce"]
    assert found["styles"][0]["inferred"] == ["mulligan"]
    assert playstyle_data.recommended_oracle_ids([CHULANE]) >= {"o-drake", "o-shop"}


def test_no_file_and_no_researched_commander_are_no_research(research: Path) -> None:
    (research / "chulane.json").unlink()
    assert playstyle_data.load(CHULANE) is None
    assert playstyle_data.load("Somebody Else") is None
    assert playstyle_data.recommended_oracle_ids([CHULANE]) == frozenset()


def test_a_changed_file_is_read_again(research: Path) -> None:
    first = playstyle_data.load(CHULANE)
    assert first is not None
    changed = _research()
    changed["observed_on"] = "2027-01-02 changed"
    _write(research, changed)
    second = playstyle_data.load(CHULANE)
    assert second is not None and second["observed_on"] == "2027-01-02 changed"


def _style(data: Json) -> Json:
    return data["styles"][0]  # type: ignore[index, no-any-return]


def _first(data: Json) -> Json:
    return _style(data)["recommendations"][0]  # type: ignore[index, no-any-return]


def _spoil_schema(data: Json) -> None:
    data["schema"] = "studio-playstyles-2"


def _spoil_style_source(data: Json) -> None:
    _style(data)["sources"] = ["nobody"]


def _spoil_card_source(data: Json) -> None:
    _first(data)["sources"] = ["nobody"]


def _spoil_no_source(data: Json) -> None:
    _first(data)["sources"] = []


def _spoil_disagreement_source(data: Json) -> None:
    data["disagreements"] = [{"de": "a", "en": "b", "sources": ["nobody"]}]


def _spoil_unsourced_disagreement(data: Json) -> None:
    data["disagreements"] = [{"de": "a", "en": "b", "sources": []}]


def _spoil_price_field(data: Json) -> None:
    _first(data)["price_eur"] = 3


def _spoil_price_text(data: Json) -> None:
    _first(data)["why"] = {"de": "nur 3 € wert", "en": "cheap"}


def _spoil_english(data: Json) -> None:
    _first(data)["task"] = {"de": "nur deutsch", "en": " "}


def _spoil_url(data: Json) -> None:
    data["sources"][0]["url"] = "javascript:alert(1)"  # type: ignore[index]


def _spoil_status(data: Json) -> None:
    data["sources"][0]["status"] = "guessed"  # type: ignore[index]


def _spoil_twice(data: Json) -> None:
    rows = _style(data)["recommendations"]
    assert isinstance(rows, list)
    rows.append(copy.deepcopy(rows[0]))


def _spoil_cut(data: Json) -> None:
    del _first(data)["cut"]


def _spoil_inferred(data: Json) -> None:
    _style(data)["inferred"] = ["plan"]


@pytest.mark.parametrize(
    "spoil",
    [
        _spoil_schema,
        _spoil_style_source,
        _spoil_card_source,
        _spoil_no_source,
        _spoil_disagreement_source,
        _spoil_unsourced_disagreement,
        _spoil_price_field,
        _spoil_price_text,
        _spoil_english,
        _spoil_url,
        _spoil_status,
        _spoil_twice,
        _spoil_cut,
        _spoil_inferred,
    ],
)
def test_a_broken_file_fails_closed(research: Path, spoil: Callable[[Json], None]) -> None:
    data = _research()
    spoil(data)
    _write(research, data)
    with pytest.raises(playstyle_data.PlaystyleError):
        playstyle_data.load(CHULANE)
    assert playstyle_data.recommended_oracle_ids([CHULANE]) == frozenset()


def test_the_route_reports_ownership_deck_state_and_unknowns(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    status, answer = _ask(folder, _draft(ids, "indeck", "beast"))
    assert status == 200, answer
    assert answer["stored"] is True
    cards = _by_name(answer)
    # file order, no score, no ranking
    assert list(cards) == [
        "Owned Drake",
        "Busy Owl",
        "Shop Cat",
        "New Land",
        "Ghost Card",
        "Already There",
    ]
    drake = cards["Owned Drake"]
    assert (drake["source"], drake["owned"], drake["free"]) == ("own", 1, 1)
    assert drake["card_id"] == ids["drake"] and drake["in_deck"] is False
    assert drake["rating"] is None and drake["basis"] == "guide"
    assert cards["Busy Owl"]["free"] == 0 and cards["Busy Owl"]["basis"] == "deck_data"
    shop = cards["Shop Cat"]
    assert (shop["source"], shop["owned"], shop["free"]) == ("purchase", 0, 0)
    assert shop["card_id"] == "scryfall:o-shop"
    assert str(shop["image"]).startswith("https://cards.scryfall.io/")
    assert shop["basis"] == "deck_data"
    ghost = cards["Ghost Card"]
    assert ghost["legality"] == "unknown" and ghost["card_id"] is None
    assert ghost["source"] is None and ghost["owned"] is None and ghost["free"] is None
    assert cards["Already There"]["in_deck"] is True and cards["Already There"]["cut"] is None


def test_illegal_and_off_colour_cards_are_refused_not_offered(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    status, answer = _ask(folder, _draft(ids, "beast"))
    assert status == 200, answer
    styles = answer["styles"]
    assert isinstance(styles, list)
    assert styles[0]["refused"] == [
        {"oracle_id": "o-banned", "name": "Banned Thing", "reason": "not_legal"},
        {"oracle_id": "o-red", "name": "Red Thing", "reason": "off_colour"},
    ]


def test_a_guide_cut_counts_only_while_the_card_is_in_the_draft(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    _, answer = _ask(folder, _draft(ids, "guidecut", "beast"))
    cards = _by_name(answer)
    assert cards["Busy Owl"]["cut"] == {
        "card_id": ids["guidecut"],
        "oracle_id": "o-guidecut",
        "name": "Guide Cut",
        "origin": "guide",
    }
    # a cut the research names but the draft does not hold stays absent, without a substitute
    assert cards["Shop Cat"]["cut"] is None
    _, without = _ask(folder, _draft(ids, "beast"))
    assert _by_name(without)["Busy Owl"]["cut"] is None


def test_without_a_named_cut_the_cut_lab_order_offers_one_of_the_same_kind(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    # "Already There" is recommended by the style itself and must never be offered as the cut
    _, answer = _ask(folder, _draft(ids, "indeck", "beast", "oldland", size=100))
    cards = _by_name(answer)
    assert cards["Owned Drake"]["cut"] == {
        "card_id": ids["beast"],
        "oracle_id": "o-beast",
        "name": "Plain Beast",
        "origin": "cut_lab",
    }
    assert cards["New Land"]["cut"] == {
        "card_id": ids["oldland"],
        "oracle_id": "o-oldland",
        "name": "Old Land",
        "origin": "cut_lab",
    }
    _, none_fits = _ask(folder, _draft(ids, "indeck", size=100))
    assert _by_name(none_fits)["Owned Drake"]["cut"] is None
    assert _by_name(none_fits)["New Land"]["cut"] is None


def test_the_basis_is_the_kind_of_source_that_was_read(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    data = _research()
    rows = _style(data)["recommendations"]
    assert isinstance(rows, list)
    rows[0]["sources"] = ["data", "guide"]
    rows[1]["sources"] = ["closed"]  # an article that was only seen as a search snippet
    _write(research, data)
    cards = _by_name(_ask(folder, _draft(ids, "beast"))[1])
    assert cards["Owned Drake"]["basis"] == "guide"
    assert cards["Busy Owl"]["basis"] == "deck_data"


def test_the_cut_lab_offers_a_card_only_from_a_full_deck_and_again_after_a_swap(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    short = _by_name(_ask(folder, _draft(ids, "guidecut", "beast", size=99))[1])
    assert short["Owned Drake"]["cut"] is None
    # a cut the research names itself may still show
    assert short["Busy Owl"]["cut"]["origin"] == "guide"  # type: ignore[index]
    full = _by_name(_ask(folder, _draft(ids, "guidecut", "beast", size=100))[1])
    first = full["Owned Drake"]["cut"]
    assert isinstance(first, dict) and first["origin"] == "cut_lab"
    # the person may pick another one: the order goes on, the first is the preset
    choices = full["Owned Drake"]["cut_choices"]
    assert isinstance(choices, list) and choices[0] == first
    assert {item["card_id"] for item in choices} == {ids["guidecut"], ids["beast"]}
    assert len(full["Busy Owl"]["cut_choices"]) == 1  # type: ignore[arg-type]
    assert short["Owned Drake"]["cut_choices"] == []
    # once that card has left, the next request computes the cut again from the new list
    left = [name for name in ("guidecut", "beast") if ids[name] != first["card_id"]]
    again = _by_name(_ask(folder, _draft(ids, *left, "indeck", size=100))[1])
    second = again["Owned Drake"]["cut"]
    assert isinstance(second, dict) and second["card_id"] == ids[left[0]]


def test_a_locked_card_is_not_offered_as_the_cut(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    client = TestClient(create_app(folder), headers={"X-Studio": "1"})
    cards = _draft(ids, "beast", size=100)
    body = {"commander": CHULANE, "cards": cards, "locked": [ids["beast"]]}
    answer = client.post("/api/recommendations", json=body).json()
    assert _by_name(answer)["Owned Drake"]["cut"] is None


@pytest.mark.parametrize("setting", ["locked", "rejected"])
def test_a_named_cut_that_is_locked_or_rejected_on_the_cuts_page_is_not_offered(
    research: Path, studio: tuple[Path, dict[str, str]], setting: str
) -> None:
    folder, ids = studio
    client = TestClient(create_app(folder), headers={"X-Studio": "1"})
    cards = _draft(ids, "guidecut", "beast", size=100)
    body = {"commander": CHULANE, "cards": cards, setting: [ids["guidecut"]]}
    answer = client.post("/api/recommendations", json=body).json()
    # no substitute either: the research names this card
    assert _by_name(answer)["Busy Owl"]["cut"] is None


def test_a_card_without_a_known_legality_is_unknown_not_illegal(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    store = StudioStore.open(folder)
    card_id = add_card(store, "Ghost Card", type_line="Creature — Test", identity="G")
    store.connection.execute(
        "UPDATE card SET oracle_id = 'o-ghost', commander_legal = NULL WHERE card_id = ?",
        (card_id,),
    )
    store.connection.commit()
    store.close()
    _, answer = _ask(folder, _draft(ids, "beast", size=100))
    ghost = _by_name(answer)["Ghost Card"]
    assert ghost["legality"] == "unknown" and ghost["cut"] is None
    assert "Ghost Card" not in json.dumps(answer["styles"][0]["refused"])  # type: ignore[index]


def test_a_collection_card_without_an_oracle_id_is_matched_by_name(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    store = StudioStore.open(folder)
    named = add_card(store, "Ghost Card", type_line="Creature — Test", identity="G")
    cut = add_card(store, "Absent Card", type_line="Creature — Test", identity="G")
    store.connection.commit()
    store.close()
    ghost = _by_name(_ask(folder, _draft(ids, "beast"))[1])["Ghost Card"]
    assert (ghost["source"], ghost["owned"], ghost["free"]) == ("own", 1, 1)
    assert ghost["card_id"] == named and ghost["legality"] == "legal"
    held = [*_draft(ids, "beast"), {"card_id": named, "quantity": 1, "zone": "main"}]
    held.append({"card_id": cut, "quantity": 1, "zone": "main"})
    cards = _by_name(_ask(folder, held)[1])
    assert cards["Ghost Card"]["in_deck"] is True
    # the cut the research names is found in the draft by name as well
    assert cards["Shop Cat"]["cut"]["card_id"] == cut  # type: ignore[index]


def test_a_stored_rating_is_shown_and_never_invented(
    research: Path, studio: tuple[Path, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, ids = studio
    rating = ratings.Rating(
        oracle_id="o-drake",
        name="Owned Drake",
        h=61,
        d4=0,
        d8=0,
        role="draw",
        second_role="",
        confidence="m",
        reason="invented",
        parts=(),
        block="test",
    )
    monkeypatch.setattr(
        ratings, "load", lambda deck: ratings.RatingSet(deck, {"o-drake": rating}, {})
    )
    _, answer = _ask(folder, _draft(ids, "beast"))
    cards = _by_name(answer)
    assert cards["Owned Drake"]["rating"] == {
        "value": 61,
        "tier": ratings.tier_of(61),
        "players": 6,
    }
    assert cards["Shop Cat"]["rating"] is None

    def broken(deck: str) -> ratings.RatingSet:
        raise ValueError("damaged")

    monkeypatch.setattr(ratings, "load", broken)
    _, damaged = _ask(folder, _draft(ids, "beast"))
    assert damaged["rating_unavailable"] is True
    assert _by_name(damaged)["Owned Drake"]["rating"] is None


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(_keys(item) for item in value.values()), set())
    if isinstance(value, list):
        return set().union(*(_keys(item) for item in value), set())
    return set()


def test_the_answer_carries_no_price_and_no_game_result(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    _, answer = _ask(folder, _draft(ids, "beast"))
    words = ("price", "preis", "eur", "cents", "usd", "win_rate", "winrate", "score", "rank")
    assert not [key for key in _keys(answer) if any(word in key.lower() for word in words)]


def test_unknown_commander_missing_research_and_broken_research(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, ids = studio
    assert _ask(folder, _draft(ids, "beast"), "Nobody At All")[0] == 404
    status, other = _ask(folder, _draft(ids, "beast"), "Plain Beast")
    assert status == 200 and other["stored"] is False and other["styles"] == []
    data = _research()
    data["commander_oracle_id"] = "o-someone-else"
    _write(research, data)
    status, answer = _ask(folder, _draft(ids, "beast"))
    assert status == 500
    assert str(research) not in json.dumps(answer)


def _pool(folder: Path) -> Json:
    store = StudioStore.open(folder)
    try:
        return builder.pool_cards(store, [CHULANE], include_unowned=True)
    finally:
        store.close()


def test_the_purchase_pool_holds_the_recommended_cards(
    research: Path, studio: tuple[Path, dict[str, str]]
) -> None:
    folder, _ids = studio
    pool = _pool(folder)
    cards = pool["cards"]
    assert isinstance(cards, list)
    shop = next(card for card in cards if card["name"] == "Shop Cat")
    assert shop["selected_by"] == ["playstyle"]
    selection = pool["unowned_selection"]
    assert isinstance(selection, dict)
    assert selection["counts"]["playstyle"] == 1
    (research / "chulane.json").unlink()
    without = _pool(folder)
    assert "Shop Cat" not in {card["name"] for card in without["cards"]}  # type: ignore[union-attr]
    assert "playstyle" not in without["unowned_selection"]["counts"]  # type: ignore[index]


@pytest.mark.parametrize(("deck", "commander"), sorted(ratings.DECKS.items()))
def test_the_committed_research_names_legal_cards_in_the_commander_colours(
    deck: str, commander: str
) -> None:
    found = playstyle_data.load(commander)
    assert found is not None, deck
    cards = json.loads((ROOT / "data/cards/pilot_card_knowledge.json").read_text(encoding="utf-8"))[
        "cards"
    ]
    flags = json.loads((ROOT / "data/cards/commander_flags.json").read_text(encoding="utf-8"))
    banned = {entry["oracle_id"] for entry in flags["commander_banned"]}
    identity = set(cards[commander]["color_identity"])
    for style in found["styles"]:
        assert set(style["inferred"]) == {"mulligan", "key_turns"}
        for entry in style["recommendations"]:
            assert entry["oracle_id"] not in banned, entry["name"]
            assert set(cards[entry["name"]]["color_identity"]) <= identity, entry["name"]
    assert all(source["url"].startswith("https://") for source in found["sources"])
    # AGENTS.md section 12: the site is named, never the person who wrote the page
    assert not [s["author_or_site"] for s in found["sources"] if " / " in s["author_or_site"]]


def test_build_has_the_tab_wired_and_the_web_build_ships_the_research() -> None:
    static = ROOT / "src/commander_lab/studio/static"
    app = (static / "app.js").read_text(encoding="utf-8")
    assert '["recommend", buildCopy("Recommendations", "Empfehlungen")]' in app
    assert "recommend: (b) => StudioRecommend.render(b, recommendDeps())" in app
    assert '<script src="recommend.js"></script>' in (static / "index.html").read_text("utf-8")
    workbench = (static / "workbench.js").read_text(encoding="utf-8")
    assert '["list", "plan", "packages", "recommend", "cut"]' in workbench
    assert "recommend: [" in workbench
    build = (ROOT / "scripts/build_studio_web.py").read_text(encoding="utf-8")
    assert '"data/playstyles"' in build
    # a read sent as POST: the web version must not treat it as a change of the store
    assert 'COMPUTE = ("POST /api/strength", "POST /api/recommendations")' in build


def test_the_committed_texts_hold_what_the_review_corrected() -> None:
    both = {
        deck: (ROOT / f"data/playstyles/{deck}.json").read_text(encoding="utf-8")
        for deck in ratings.DECKS
    }
    for deck, raw in both.items():
        assert not re.search(r"Game.?Changer", raw), deck  # the Studio shows that flag itself
        assert "took this card out" not in raw and "aus dem Deck genommen" not in raw, deck
    tam = playstyle_data.load(ratings.DECKS["tam"])
    assert tam is not None
    loops = next(style for style in tam["styles"] if style["id"] == "veil_loops")
    assert "Temporal Archmage und Carth" not in loops["plan"]["de"]  # Carth untaps nothing
    assert "Temporal Archmage and Carth" not in loops["plan"]["en"]
    assert "[+1]" in loops["plan"]["de"] and "[+1]" in loops["plan"]["en"]
    laezel = next(
        entry
        for style in tam["styles"]
        for entry in style["recommendations"]
        if entry["name"].startswith("Lae'zel")
    )
    assert "plus one" in laezel["task"]["en"] and "eine mehr" in laezel["task"]["de"]
