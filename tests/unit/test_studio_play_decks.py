"""Decks for playing with friends: reading a list, checking it, the card pool, storing it.

The cards are real public card facts (tests/fixtures/play_deck_cards.json, from Scryfall's bulk
data); engine support comes from the checked-in facts of the pinned engine. No game is played.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, play, play_decks
from commander_lab.studio.play_decks_api import play_deck_router
from commander_lab.studio.web import create_app
from tests.unit.studio_synth import SOURCE, make_store

CARDS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "play_deck_cards.json").read_text(encoding="utf-8")
)
MARK = {"x-studio": "1"}
CHULANE = "Chulane, Teller of Tales"
GOOD = f"Commander\n1 {CHULANE}\n\nDeck\n1 Sol Ring\n1 Rhystic Study\n97 Forest\n"


def card_store(folder: Path) -> StudioStore:
    store = make_store(folder)
    for card in CARDS:
        picture = f"https://cards.scryfall.io/normal/front/0/0/{card['oracle_id']}.jpg"
        row = {
            **card,
            "scryfall_id": card["oracle_id"],
            "keywords": "[]",
            "produced_mana": "",
            "image_front": picture,
            "source_id": SOURCE,
        }
        store.connection.execute(
            f"INSERT INTO scryfall_card({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
            tuple(row.values()),
        )
    store.connection.commit()
    return store


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("cards") / "studio"
    card_store(folder).close()
    return folder


@pytest.fixture(scope="module")
def index(home: Path) -> play_decks.CardIndex:
    store = StudioStore.open(home)
    try:
        return play_decks.card_index(store)
    finally:
        store.close()


def kinds(check: dict) -> list[str]:
    return [problem["kind"] for problem in check["problems"]]


def deck(*leaders: str, main: str = "", basic: str = "Forest") -> str:
    """A full deck of these commanders: whatever is missing are basic lands."""
    amount = sum(int(line.split()[0]) for line in main.splitlines())
    head = "\n".join(f"1 {name}" for name in leaders)
    return f"Commander\n{head}\n\nDeck\n{main}\n{100 - len(leaders) - amount} {basic}\n"


# ----- reading -----

LISTS = {
    "headings": GOOD,
    "moxfield": f"1 {CHULANE} (ELD) 326 *CMDR*\n1 Sol Ring (C21) 263 *F*\n"
    "1 Rhystic Study (JMP) 169\n97 Forest (ZNR) 280",
    "archidekt": f"1x {CHULANE} (eld) 326 [Commander{{top}}]\n1x Sol Ring (c21) 263 [Ramp]\n"
    "1x Rhystic Study (jmp) 169 [Draw]\n97x Forest (znr) 280 [Land]\n1x Opt (xln) [Maybeboard]",
    "arena": f"About\nName Druid table\n\nCommander\n1 {CHULANE} (ELD) 326\n\n"
    "Deck\n1 Sol Ring (C21) 263\n1 Rhystic Study (JMP) 169\n97 Forest (ZNR) 280",
    "mtgo": f"1 Sol Ring\n1 Rhystic Study\n97 Forest\n\nSideboard\n1 {CHULANE}",
    "plain": f"{CHULANE}\n\nSol Ring\nRhystic Study\n97 Forest",
    "csv": "Count,Name,Edition,Section\n"
    f'1,"{CHULANE}",eld,Commander\n1,Sol Ring,c21,Main\n1,Rhystic Study,jmp,Main\n97,Forest,znr,Main',
    "semicolon": f'Anzahl;Kartenname;Bereich\n1;"{CHULANE}";Commander\n1;Sol Ring;Main\n'
    "1;Rhystic Study;Main\n97;Forest;Main",
}


@pytest.mark.parametrize("form", LISTS)
def test_every_usual_list_form_is_the_same_deck(index: play_decks.CardIndex, form: str) -> None:
    check = play_decks.check_text(index, LISTS[form])
    assert check["ok"], check["problems"]
    assert check["commanders"] == [CHULANE]
    assert check["count"] == 100 and check["identity"] == "WUG"
    assert {card["name"]: card["qty"] for card in check["cards"]} == {
        CHULANE: 1,
        "Forest": 97,
        "Rhystic Study": 1,
        "Sol Ring": 1,
    }
    again = play_decks.check_text(index, check["text"])
    assert again["text"] == check["text"] and again["ok"]


def test_a_name_in_the_list_is_the_name_of_the_deck(index: play_decks.CardIndex) -> None:
    named = play_decks.check_text(index, LISTS["arena"])
    assert (named["name"], named["named"]) == ("Druid table", True)
    plain = play_decks.check_text(index, GOOD)
    assert (plain["name"], plain["named"]) == (CHULANE, False)


@pytest.mark.parametrize(
    ("written", "meant"),
    [
        ("Bala Ged Recovery", "Bala Ged Recovery // Bala Ged Sanctuary"),
        ("Bala Ged Recovery // Bala Ged Sanctuary", "Bala Ged Recovery // Bala Ged Sanctuary"),
        ("Bala Ged Recovery / Bala Ged Sanctuary", "Bala Ged Recovery // Bala Ged Sanctuary"),
        ("Jotun Grunt", "Jötun Grunt"),
        ("jötun grunt", "Jötun Grunt"),
        ("Atraxa, Praetors\u2019 Voice", "Atraxa, Praetors' Voice"),
        ("Sonnenring", "Sol Ring"),
        ("Wald", "Forest"),
    ],
)
def test_names_are_found_however_they_are_written(
    index: play_decks.CardIndex, written: str, meant: str
) -> None:
    check = play_decks.check_text(index, f"1 {written}")
    assert [card["name"] for card in check["cards"]] == [meant]


def test_no_line_disappears(index: play_decks.CardIndex) -> None:
    text = GOOD + "1 Sol Rang\n0 Opt\n5000 Opt\nwhat is this\n" + "x" * 900 + "\n"
    check = play_decks.check_text(index, text)
    lines = [problem for problem in check["problems"] if problem["kind"] == "unknown"]
    assert len(lines) == 5 and not check["ok"]
    assert "Sol Ring" in lines[0]["message"] and lines[0]["similar"] == ["Sol Ring"]
    assert all(problem["message_en"] for problem in lines)
    # Saving and reading again keeps them: an unread line stays in the text.
    again = play_decks.check_text(index, check["text"])
    assert kinds(again).count("unknown") == 5
    assert {item["text"] for item in again["unread"]} == {item["text"] for item in check["unread"]}


def test_side_cards_are_left_out_and_counted(index: play_decks.CardIndex) -> None:
    check = play_decks.check_text(
        index, GOOD + "\nSideboard\n1 Opt\nMaybeboard\n1 Llanowar Elves\n"
    )
    assert check["ok"] and check["ignored"] == 2


def test_too_much_text_is_refused(index: play_decks.CardIndex) -> None:
    for text in ("x" * (play_decks.MAX_TEXT_CHARS + 1), "\n" * (play_decks.MAX_LINES + 1)):
        with pytest.raises(play_decks.PlayDeckError):
            play_decks.check_text(index, text)


# ----- construction -----


def test_without_a_mark_the_possible_commanders_are_offered(index: play_decks.CardIndex) -> None:
    check = play_decks.check_text(index, f"1 Sol Ring\n1 {CHULANE}\n98 Forest")
    (problem,) = check["problems"]
    assert problem["kind"] == "commander" and problem["candidates"] == [CHULANE]
    assert CHULANE in problem["message"] and CHULANE in problem["message_en"]


@pytest.mark.parametrize(
    ("leaders", "basic"),
    [
        (("Tymna the Weaver", "Thrasios, Triton Hero"), "Forest"),
        (("Pir, Imaginative Rascal", "Toothy, Imaginary Friend"), "Forest"),
        (("Wilson, Refined Grizzly", "Raised by Giants"), "Forest"),
        (("The Tenth Doctor", "Rose Tyler"), "Island"),
        (("Cecily, Haunted Mage", "Othelm, Sigardian Outcast"), "Plains"),
        (("Shorikai, Genesis Engine",), "Island"),
        (("Parhelion II",), "Plains"),
        (("Teferi, Temporal Archmage",), "Island"),
        (("Esika, God of the Tree",), "Forest"),
        (("Emrakul, the Promised End",), "Wastes"),
    ],
)
def test_these_may_lead_a_deck(
    index: play_decks.CardIndex, leaders: tuple[str, ...], basic: str
) -> None:
    check = play_decks.check_text(index, deck(*leaders, basic=basic))
    assert check["ok"], check["problems"]
    assert len(check["commanders"]) == len(leaders)


@pytest.mark.parametrize(
    ("leaders", "kind"),
    [
        ((CHULANE, "Tymna the Weaver"), "partner"),
        (("Pir, Imaginative Rascal", "Tymna the Weaver"), "partner"),
        (("Tymna the Weaver", "Cecily, Haunted Mage"), "partner"),
        (("Rose Tyler", "Tymna the Weaver"), "partner"),
        (("Ley Weaver", "Lore Weaver"), "commander"),
        (("Llanowar Elves",), "commander"),
        (("Raised by Giants",), "commander"),
        (("Tymna the Weaver", "Thrasios, Triton Hero", CHULANE), "commander"),
    ],
)
def test_these_may_not(index: play_decks.CardIndex, leaders: tuple[str, ...], kind: str) -> None:
    check = play_decks.check_text(index, deck(*leaders))
    assert not check["ok"] and kind in kinds(check)


@pytest.mark.parametrize(
    ("main", "kind", "card"),
    [
        ("2 Rhystic Study", "singleton", "Rhystic Study"),
        ("1 Lightning Bolt", "color_identity", "Lightning Bolt"),
        ("1 Black Lotus", "banned", "Black Lotus"),
        ("1 Shai-Hulud", "unsupported", "Shai-Hulud"),
        # the back of two melded cards: legal in the card data, but nothing one can put in a deck
        ("1 Brisela, Voice of Nightmares", "not_legal", "Brisela, Voice of Nightmares"),
    ],
)
def test_what_is_wrong_is_named_with_the_card(
    index: play_decks.CardIndex, main: str, kind: str, card: str
) -> None:
    check = play_decks.check_text(index, deck(CHULANE, main=main))
    assert [(problem["kind"], problem["card"]) for problem in check["problems"]] == [(kind, card)]


def test_a_card_only_the_import_refuses_is_named_before_the_game(
    index: play_decks.CardIndex,
) -> None:
    check = play_decks.check_text(
        index, deck("Tymna the Weaver", main="1 Mardu Outrider", basic="Swamp")
    )
    assert kinds(check) == ["unsupported"]


def test_copies_follow_the_card_text(index: play_decks.CardIndex) -> None:
    def rats(main: str) -> list[str]:
        return kinds(
            play_decks.check_text(index, deck("Tymna the Weaver", main=main, basic="Swamp"))
        )

    assert rats("40 Relentless Rats") == []
    dwarves = "7 Seven Dwarves"
    red = "Esika, God of the Tree"
    assert kinds(play_decks.check_text(index, deck(red, main=dwarves))) == []
    more = play_decks.check_text(index, deck(red, main="8 Seven Dwarves"))
    assert kinds(more) == ["singleton"]
    assert kinds(play_decks.check_text(index, deck(CHULANE, main="9 Snow-Covered Forest"))) == []


@pytest.mark.parametrize(("lands", "missing"), [(98, "1"), (100, "1")])
def test_the_count_must_be_one_hundred(
    index: play_decks.CardIndex, lands: int, missing: str
) -> None:
    check = play_decks.check_text(index, f"Commander\n1 {CHULANE}\n\nDeck\n{lands} Forest")
    assert kinds(check) == ["count"] and missing in check["problems"][0]["message"]


def test_without_card_data_nothing_passes(tmp_path: Path) -> None:
    store = make_store(tmp_path / "studio")
    check = play_decks.check_text(play_decks.card_index(store), GOOD)
    store.close()
    assert not check["ok"] and "Kartendaten" in check["problems"][0]["message"]


# ----- pool -----


def test_the_pool_holds_only_playable_cards(index: play_decks.CardIndex) -> None:
    found = play_decks.search_cards(index, limit=120)
    names = {card["name"] for card in found["cards"]}
    assert found["total"] == len(names) == len(CARDS) - 5
    assert not names & {
        "Black Lotus",
        "Brisela, Voice of Nightmares",
        "Dockside Extortionist",
        "Mardu Outrider",
        "Shai-Hulud",
    }
    assert "Hanweir Battlements" in names


def test_search_filters(index: play_decks.CardIndex) -> None:
    def names(**wanted: object) -> list[str]:
        found = play_decks.search_cards(index, **wanted)  # type: ignore[arg-type]
        return [card["name"] for card in found["cards"]]

    assert names(q="bolt") == ["Lightning Bolt"]
    assert names(q="sonnenring") == ["Sol Ring"]
    assert names(q="jotun") == ["Jötun Grunt"]
    assert "Lightning Bolt" not in names(identity="WUG")
    assert {"Sol Ring", "Command Tower"} <= set(names(identity="WUG"))
    assert "Forest" not in names(identity="C") and "Wastes" in names(identity="C")
    assert set(names(type_words="basic", identity="G")) == {
        "Forest",
        "Snow-Covered Forest",
        "Wastes",
    }
    assert names(mv_min=13, mv_max=13) == ["Emrakul, the Promised End"]
    assert "Llanowar Elves" not in names(commanders=True)
    assert {CHULANE, "Shorikai, Genesis Engine"} <= set(names(commanders=True))
    assert names(partner_of="Pir, Imaginative Rascal") == ["Toothy, Imaginary Friend"]
    assert names(partner_of=CHULANE) == []
    assert names(partner_of="Ley Weaver") == []
    assert names(sort="rank")[0] == "Sol Ring"
    assert names(limit=2) + names(limit=2, offset=2) == names(limit=4)


# ----- routes and storage -----


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    card_store(tmp_path / "studio").close()
    return TestClient(create_app(tmp_path / "studio"))


def test_a_deck_is_saved_read_changed_and_deleted(client: TestClient, tmp_path: Path) -> None:
    saved = client.post("/api/play-decks", json={"name": "Druids", "text": GOOD}, headers=MARK)
    assert saved.status_code == 200 and saved.json()["ok"]
    deck_id = saved.json()["id"]
    assert (tmp_path / "studio" / "play_decks" / f"{deck_id}.json").is_file()
    (listed,) = client.get("/api/play-decks").json()["decks"]
    assert (listed["id"], listed["name"], listed["ok"], listed["count"]) == (
        deck_id, "Druids", True, 100,
    )  # fmt: skip
    read = client.get(f"/api/play-decks/{deck_id}").json()
    assert read["text"] == saved.json()["text"] and read["updated"] == saved.json()["updated"]
    draft = {"name": "Druids", "text": f"Commander\n1 {CHULANE}", "id": deck_id}
    first = client.post("/api/play-decks", json={**draft, "updated": read["updated"]}, headers=MARK)
    assert first.status_code == 200 and not first.json()["ok"]
    stale = client.post("/api/play-decks", json={**draft, "updated": read["updated"]}, headers=MARK)
    assert stale.status_code == 409 and stale.json()["detail"]["message_en"]
    assert client.delete(f"/api/play-decks/{deck_id}").status_code == 403
    assert client.delete(f"/api/play-decks/{deck_id}", headers=MARK).status_code == 200
    assert client.get(f"/api/play-decks/{deck_id}").status_code == 404


def test_requests_that_are_refused(client: TestClient) -> None:
    body = {"text": GOOD, "name": "x"}
    assert client.post("/api/play-decks/check", json=body).status_code == 403
    assert client.post("/api/play-decks", json=body).status_code == 403
    long = {"text": "x" * (play_decks.MAX_TEXT_CHARS + 1), "name": "x"}
    assert client.post("/api/play-decks/check", json=long, headers=MARK).status_code == 422
    assert client.post("/api/play-decks", json=long, headers=MARK).status_code == 422
    for bad in ("pd-0", "..%2Fstudio", "pd-00000000000g", "pd-000000000000"):
        assert client.get(f"/api/play-decks/{bad}").status_code == 404, bad
    assert client.get("/api/play-decks/cards?identity=XY").status_code == 422


def test_guests_do_not_delete(home: Path) -> None:
    app = FastAPI()
    app.include_router(
        play_deck_router(lambda: StudioStore.open(home), lambda: home, may_delete=False)
    )
    guest = TestClient(app)
    deck_id = guest.post("/api/play-decks", json={"name": "G", "text": GOOD}, headers=MARK).json()[
        "id"
    ]
    assert guest.get("/api/play-decks").json()["may_delete"] is False
    assert guest.delete(f"/api/play-decks/{deck_id}", headers=MARK).status_code == 403
    assert guest.get(f"/api/play-decks/{deck_id}").status_code == 200


def test_a_damaged_file_hides_no_other_deck(client: TestClient, tmp_path: Path) -> None:
    client.post("/api/play-decks", json={"name": "A", "text": GOOD}, headers=MARK)
    folder = tmp_path / "studio" / "play_decks"
    (folder / "pd-0123456789ab.json").write_text("{", encoding="utf-8")
    decks = client.get("/api/play-decks").json()["decks"]
    assert sorted(item["ok"] for item in decks) == [False, True]


def test_the_game_reads_the_deck(client: TestClient, tmp_path: Path) -> None:
    home = tmp_path / "studio"
    paths = []
    texts = (
        deck(CHULANE, main="1 Bala Ged Recovery\n1 Sol Ring"),
        deck("Thrasios, Triton Hero", "Tymna the Weaver", main="1 Swords to Plowshares"),
    )
    for number, text in enumerate(texts):
        saved = client.post(
            "/api/play-decks", json={"name": f"D{number}", "text": text}, headers=MARK
        ).json()
        assert saved["ok"], saved["problems"]
        paths.append(tmp_path / f"{number}.json")
        paths[-1].write_text(
            json.dumps(play_decks.load_snapshot(home, saved["id"])), encoding="utf-8"
        )
    one, two = play.load_decks(paths)
    assert one.deck_id != two.deck_id
    draft = client.post(
        "/api/play-decks", json={"name": "Draft", "text": "1 Sol Ring"}, headers=MARK
    ).json()
    for missing in (draft["id"], "pd-000000000000"):
        with pytest.raises(ValueError):
            play_decks.load_snapshot(home, missing)
