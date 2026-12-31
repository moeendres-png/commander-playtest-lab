"""A table for friends in the home network: who may do what, and what each device is shown."""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import friends, friends_web, games, launch, play
from commander_lab.studio.friends import DeckChoice, FriendsError, FriendsHost
from commander_lab.studio.qr import matrix
from commander_lab.studio.web import create_app

MARK = {"x-studio": "1"}


class FakeSession:
    def __init__(self) -> None:
        self.is_running = True
        self.ai: set[int] = set()
        self.ai_delay_ms = 400

    def ai_controls(self, seat: int) -> bool:
        return seat in self.ai

    def set_seat_control(self, seat: int, *, ai: bool) -> None:
        (self.ai.add if ai else self.ai.discard)(seat)


class FakePlay:
    """The game side of the table: records what it was asked to start."""

    def __init__(self) -> None:
        self.sessions: dict[str, FakeSession] = {}
        self.started: list[dict[str, Any]] = []

    def get(self, game_id: str | None) -> FakeSession | None:
        return self.sessions.get(str(game_id))

    def live_ids(self) -> list[str]:
        return [key for key, value in self.sessions.items() if value.is_running]

    def start_game(self, _folder: object, paths: list[Path], **options: Any) -> None:
        self.started.append({"paths": paths, **options})
        self.sessions[options["game_id"]] = FakeSession()


def _deck(ref: str) -> DeckChoice:
    if ref.endswith("broken"):
        raise FriendsError("deck", "kaputt", 422)
    name = ref.partition(":")[2]
    snapshot: dict[str, object] = {"deck_id": name, "deck_hash": "h", "cards": []}
    return DeckChoice(ref, name, ["Commander " + name], snapshot)


@pytest.fixture
def world(tmp_path: Path) -> tuple[FriendsHost, FakePlay, list[float]]:
    now = [1000.0]
    fake = FakePlay()
    table = FriendsHost(fake, lambda: tmp_path, _deck, clock=lambda: now[0])  # type: ignore[arg-type]
    return table, fake, now


def _refused(code: str, act: Any) -> None:
    with pytest.raises(FriendsError) as caught:
        act()
    assert caught.value.code == code


def test_from_the_open_table_to_the_game_and_the_next_round(
    world: tuple[FriendsHost, FakePlay, list[float]],
) -> None:
    table, fake, _ = world
    _refused("seats", lambda: table.open("Ich", 7))
    table.open("  Ich\n ", 3)
    assert table.code is not None and len(table.code) == friends.CODE_LENGTH
    seat, token = table.join(f" {table.code[:3].lower()}-{table.code[3:]} ", "Anna", "a")
    twin, _ = table.join(table.code, "anna", "b")
    assert (seat, twin) == (1, 2)
    assert [row["name"] for row in table.view(0)["seats"]] == ["Ich", "Anna", "anna 2"]  # type: ignore[attr-defined]
    _refused("full", lambda: table.join(table.code or "", "Zu viel", "c"))
    assert table.seat_of(token) == 1 and table.seat_of("x") is None and table.seat_of(None) is None
    # one free place is given to the AI
    table.set_seat_kind(2, "ai")
    _refused("deck", lambda: table.set_ready(1, True))
    for number, ref in enumerate(("play:a", "play:a", "precon:b")):
        table.choose_deck(number, ref)
    _refused("ready", table.start)
    table.set_ready(0, True)
    table.set_ready(1, True)
    game_id = table.start(seed=5)
    asked = fake.started[0]
    assert asked["human_seats"] == [0, 1] and asked["seed"] == 5
    assert asked["friends"].names == {0: "Ich", 1: "Anna", 2: "AI"}
    # the same deck twice: the engine gets two names, and no hash of the other text
    decks = [json.loads(path.read_text("utf-8")) for path in asked["paths"]]
    assert [deck["deck_id"] for deck in decks] == ["a", "a-platz-2", "b"]
    assert "deck_hash" in decks[0] and "deck_hash" not in decks[1]
    # while it runs nobody changes the table; who leaves is played on by the AI and may return
    _refused("running", lambda: table.choose_deck(1, "play:c"))
    _refused("running", lambda: table.join(table.code or "", "Spät", "d"))
    table.leave(1)
    assert fake.sessions[game_id].ai == {1} and table.seat_of(token) == 1
    table.control(1, ai=False)
    assert fake.sessions[game_id].ai == set()
    # afterwards everybody keeps seat and deck, and has to say ready again
    fake.sessions[game_id].is_running = False
    view = table.view(1)
    assert view["state"] == "lobby"
    assert [row["ready"] for row in view["seats"]] == [False, False, True]  # type: ignore[attr-defined]
    table.leave(1)
    assert table.seat_of(token) is None
    table.close()
    _refused("closed", lambda: table.set_ready(0, True))


def test_a_game_without_a_named_seed_gets_one_nobody_can_work_out(
    world: tuple[FriendsHost, FakePlay, list[float]],
) -> None:
    table, fake, _ = world
    table.open("Ich", 2)
    table.set_seat_kind(1, "ai")
    seeds = set()
    for _ in range(3):
        for number in (0, 1):
            table.choose_deck(number, f"play:{number}")
        table.set_ready(0, True)
        fake.sessions[table.start()].is_running = False
        seeds.add(fake.started[-1]["seed"])
    assert len(seeds) == 3


def test_guessing_the_code_is_slowed_down_per_device(
    world: tuple[FriendsHost, FakePlay, list[float]],
) -> None:
    table, _, now = world
    table.open("Ich", 4)
    code = table.code or ""
    for _ in range(friends.WRONG_CODES):
        _refused("code", lambda: table.join("AAAAAAA", "X", "bad"))
    _refused("wait", lambda: table.join(code, "X", "bad"))
    assert table.join(code, "Y", "other device")[0] == 1
    now[0] += friends.WRONG_CODE_WINDOW + 1
    assert table.join(code, "X", "bad")[0] == 2


def test_the_view_keeps_the_code_with_the_host_and_shows_who_is_gone(
    world: tuple[FriendsHost, FakePlay, list[float]],
) -> None:
    table, _, now = world
    table.open("Ich", 3)
    _, token = table.join(table.code or "", "Anna", "a")
    table.choose_deck(1, "play:geheim")
    assert "code" not in table.view(1) and table.view(0, host=True)["code"] == table.code
    other = table.view(0, host=True)["seats"][1]  # type: ignore[index]
    assert other["deck_ref"] is None and other["deck_name"] == "geheim" and other["online"]
    assert token not in json.dumps([table.view(0, host=True), table.view(1)])
    now[0] += friends.ONLINE_SECONDS + 1
    assert table.view(0, host=True)["seats"][1]["online"] is False  # type: ignore[index]
    table.say(1, "  hallo\n" + "x" * 1000)
    line = table.view(0)["chat"][0]  # type: ignore[index]
    assert line["name"] == "Anna" and len(line["text"]) <= friends.MAX_CHAT


# ---- the server the friends reach -----------------------------------------------------------


@pytest.fixture
def studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setattr(friends_web.GuestServer, "start", lambda self: setattr(self, "port", 8766))
    monkeypatch.setattr(friends_web, "home_addresses", lambda: ["192.168.0.5"])
    app = create_app(tmp_path)
    with TestClient(app, base_url="http://127.0.0.1") as host:
        yield app, host


def _guest(app: Any) -> TestClient:
    return TestClient(app.state.guest_server._make_app(), base_url="http://192.168.0.5:8766")


def _open(host: TestClient) -> dict[str, Any]:
    reply = host.post("/api/friends/open", json={"name": "Ich", "seats": 3}, headers=MARK)
    assert reply.status_code == 200, reply.text
    return dict(reply.json())


def test_a_guest_reaches_the_own_table_and_nothing_else_of_the_studio(studio: Any) -> None:
    app, host = studio
    opened = _open(host)
    assert opened["links"] == [f"http://192.168.0.5:8766/?c={opened['code']}"]
    assert opened["qr"].startswith("data:image/svg+xml")
    guest = _guest(app)
    for path in ("/api/games", "/api/friends/precons", "/api/play-decks", "/img-name?name=Island"):
        reply = guest.get(path)
        # the ready-made decks are no secret; everything else needs a seat
        assert reply.status_code == (200 if path.endswith("precons") else 403), path
    joined = guest.post(
        "/api/friends/join", json={"code": opened["code"], "name": "Anna"}, headers=MARK
    )
    assert joined.status_code == 200 and joined.json()["you"] == 1
    cookies = joined.headers.get_list("set-cookie")
    assert len(cookies) == 2 and all("HttpOnly" in c and "SameSite=strict" in c for c in cookies)
    assert guest.get("/api/games").json() == []
    # host actions and the other areas of the Studio do not exist on this server
    for method, path in (
        ("POST", "/api/friends/close"),
        ("POST", "/api/friends/start"),
        ("POST", "/api/friends/seat/0"),
        ("GET", "/api/status"),
        ("GET", "/api/collection"),
        ("GET", "/index.html"),
        ("GET", "/api/play/some-other-game"),
        ("GET", "/..%2fweb.py"),
    ):
        reply = guest.request(method, path, headers=MARK, json={} if method == "POST" else None)
        assert reply.status_code in {404, 405}, (path, reply.status_code)
    own_revision = guest.post("/api/friends/deck", json={"ref": "revision:x"}, headers=MARK)
    assert own_revision.status_code == 404
    page = guest.get("/partie.html")
    assert page.status_code == 200 and 'data-guest="1"' in page.text
    # the same device again keeps its seat instead of taking a second one
    again = guest.post(
        "/api/friends/join", json={"code": opened["code"], "name": "Anna"}, headers=MARK
    )
    assert again.json()["you"] == 1


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"x-studio": "1", "host": "evil.example"}, 403),  # another name for this computer
        ({}, 403),  # a form on a foreign page cannot set the marker
    ],
)
def test_requests_from_foreign_pages_are_refused(
    studio: Any, headers: dict[str, str], status: int
) -> None:
    app, host = studio
    code = _open(host)["code"]
    body = {"code": code, "name": "X"}
    reply = _guest(app).post("/api/friends/join", json=body, headers=headers)
    assert reply.status_code == status


def test_only_the_home_network_is_served(studio: Any) -> None:
    app, _ = studio
    make = app.state.guest_server._make_app
    for address, status in (("192.168.0.9", 200), ("fe80::1", 200), ("8.8.8.8", 403)):
        client = TestClient(make(), base_url="http://192.168.0.5:8766", client=(address, 5))
        assert client.get("/freunde.html").status_code == status, address


def test_the_qr_code_is_the_one_an_independent_reader_decoded() -> None:
    # read back with the jsQR library on 2026-12-30; the digest pins the picture it read
    grid = matrix("http://192.168.178.23:8766/?c=ABC234")
    digest = hashlib.sha256(json.dumps(grid).encode()).hexdigest()
    assert len(grid) == 29
    assert digest == "309cda69c87fa5a6e2eb9b9f33129fbfdbd767bd9b97e7577c54c2f5009c4fbc"


# ---- what a person sees while somebody else decides -----------------------------------------


def _state(count: int, graveyard: list[dict[str, object]]) -> dict[str, object]:
    empty: dict[str, object] = {"battlefield": [], "exile": [], "command": []}
    return {
        "turn_number": 3,
        "phase": "combat",
        "step": "declare_attackers",
        "stack": [],
        "players": [
            {"seat": 0, "hand_count": 1, "graveyard": [], "hand": [_card("Secret")], **empty},
            {"seat": 1, "hand_count": count, "graveyard": graveyard, **empty},
        ],
    }


def _card(name: str) -> dict[str, object]:
    return {"name": name, "object_id": f"id-{name}"}


def test_the_own_hand_stays_visible_without_cards_that_left_it() -> None:
    known = [_card("Island"), _card("Opt")]
    assert games.remembered_hand(known, _state(2, []), 1) == (["Island", "Opt"], False)
    assert games.remembered_hand(known, _state(1, [_card("Opt")]), 1) == (["Island"], False)
    assert games.remembered_hand(known, _state(3, []), 1)[1] is True  # drew a card since


def _question(**more: object) -> dict[str, object]:
    return {
        "decision_id": "d",
        "decision_class": "choose_object",
        "seat": 0,
        "prompt": "Search for a Swamp",
        "legal_options": [{"option_id": "o", "label": "Swamp"}],
        "pilot_state": _state(2, []),
        **more,
    }


def test_waiting_people_see_the_table_but_not_the_question_or_the_hand() -> None:
    view = play._SeatView(frozenset({1}))
    view.hands[1] = [_card("Island"), _card("Opt")]
    shown = games.table_view_of(_question(), frozenset({1}))
    view.show_own_hands(shown, _question())
    text = json.dumps(shown)
    assert "Swamp" not in text and "Secret" not in text
    own = next(row for row in shown["players"] if row["seat"] == 1)  # type: ignore[attr-defined]
    assert own["hand"] == ["Island", "Opt"] and "hand_outdated" not in own


def test_a_hand_that_went_back_in_a_mulligan_is_forgotten() -> None:
    view = play._SeatView(frozenset({0}))
    options = [{"option_id": "k", "label": "Keep"}, {"option_id": "m", "label": "Take mulligan"}]
    asked = _question(decision_class="mulligan", legal_options=options)
    view.keep_hands(asked)
    view.forget_mulligan(asked, {"selected_option_ids": ["k"]})
    assert [card["name"] for card in view.hands[0]] == ["Secret"]
    view.forget_mulligan(asked, {"selected_option_ids": ["m"]})
    assert view.hands[0] == []


def test_an_answer_without_the_number_is_refused_before_it_reaches_the_engine() -> None:
    """The engine ends a game when a number it asked for is missing."""
    sent: list[object] = []

    def enqueue(command: Any) -> bool:
        sent.append(command.payload)
        command.resolve({"accepted": True})
        return True

    def answer(context: dict[str, object], **given: object) -> dict[str, object]:
        pending = {"decision_id": "d", "actor_id": "a", "legal_options": [], "context": context}
        session = SimpleNamespace(
            _view_of=lambda _seat: SimpleNamespace(pending=pending),
            _lock=threading.Lock(),
            _running=True,
            _pending_raw_decision=pending,
            _enqueue_command=enqueue,
        )
        payload = {"decision_id": "d", "selected_option_ids": [], **given}
        return play.InteractiveGameSession.submit_decision(cast(Any, session), payload)

    for context in ({"numeric_min": 0, "numeric_max": 4}, {"numeric_legs": [{"min": 0}]}):
        with pytest.raises(ValueError, match="needs a number"):
            answer(dict(context))
    assert sent == []
    assert answer({"numeric_min": 0, "numeric_max": 4}, numeric_choice=0)["accepted"]
    assert answer({"numeric_legs": [{"min": 0}]}, numeric_choices=[0])["accepted"]
    assert answer({})["accepted"]


def test_nobody_waits_for_a_person_who_conceded() -> None:
    """The open question of a seat that gave up goes to the AI, and the seat stays given up."""
    source = SimpleNamespace(
        human_seats=frozenset({0, 1}),
        private_seats=True,
        _lock=threading.RLock(),
        _player_ids_by_seat={1: "p1"},
        _conceded_seats=set(),
        _eliminated_seats=set(),
        _can_concede_by_seat={},
        _ai_controlled=set(),
        _ever_ai_controlled=set(),
        _publish_status=lambda *_: None,
        _notify_change=lambda: None,
    )
    session = cast(Any, source)
    still_asked = {"terminal": False, "decision": {"seat": 1}}
    match = SimpleNamespace(
        concede_offer=lambda _actor: {"concede_available": True},
        concede=lambda _actor, raise_on_failure: still_asked,
    )
    command = play._InteractiveCommand("concede", 1)
    play.InteractiveGameSession._run_concede_command(session, cast(Any, match), command, {})
    assert command.error is None and command.result is not None
    assert command.result["eliminated"] and not command.result["concede_pending_decision"]
    assert source._ai_controlled == {1}
    assert play.InteractiveGameSession.ai_controls(session, 1) is False  # gone, not "AI plays on"
    back = play._InteractiveCommand("seat_control", (1, False))
    play.InteractiveGameSession._run_seat_control(session, back)
    assert isinstance(back.error, ValueError) and source._ai_controlled == {1}


# ---- what the review of the first version found -----------------------------------------------


def test_nobody_stands_up_or_closes_the_table_while_the_game_starts(
    world: tuple[FriendsHost, FakePlay, list[float]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The seat would be empty in a game that still waits for its person."""
    table, fake, _ = world
    table.open("Ich", 2)
    table.join(table.code or "", "Anna", "a")
    for number in (0, 1):
        table.choose_deck(number, "play:a")
        table.set_ready(number, True)
    begin = fake.start_game

    def slowly(*args: Any, **options: Any) -> None:
        _refused("running", lambda: table.leave(1))
        _refused("running", table.close)
        begin(*args, **options)

    monkeypatch.setattr(fake, "start_game", slowly)
    game_id = table.start()
    assert table.view(1)["state"] == "running" and table.view(1)["game_id"] == game_id
    # closing in the game: the friends cannot reach it any more, the AI plays their seats on
    table.close()
    assert fake.sessions[game_id].ai == {1}


def test_who_sits_down_later_sees_nothing_of_the_game_before(studio: Any) -> None:
    app, host = studio
    opened = _open(host)
    table: FriendsHost = app.state.friends_table
    anna, carl = _guest(app), _guest(app)
    for guest, name in ((anna, "Anna"), (carl, "Ben")):
        body = {"code": opened["code"], "name": name}
        assert guest.post("/api/friends/join", json=body, headers=MARK).status_code == 200
    # the game of the three that ended a moment ago
    table.game_id = "tisch-3p-0123456789"
    table._players = {n: seat.token_hash for n, seat in enumerate(table._seats)}
    assert anna.get("/api/friends/table").json()["game_id"] == table.game_id
    assert carl.post("/api/friends/leave", headers=MARK, json={}).status_code == 200
    body = {"code": opened["code"], "name": "Carl"}
    assert carl.post("/api/friends/join", json=body, headers=MARK).json()["you"] == 2
    assert table.played(1) and not table.played(2)
    assert carl.get("/api/friends/table").json()["game_id"] is None
    assert carl.get("/api/games").json() == []
    for path in ("", "/postgame"):
        area = "games" if path else "play"
        assert carl.get(f"/api/{area}/{table.game_id}{path}").status_code == 404


def test_a_device_without_a_seat_learns_only_that_there_is_a_table(studio: Any) -> None:
    app, host = studio
    _open(host)
    host.post("/api/friends/chat", json={"text": "geheim"}, headers=MARK)
    seen = _guest(app).get("/api/friends/table").json()
    assert seen["open"] and seen["you"] is None
    assert seen["seats"] == [] and seen["chat"] == [] and "Ich" not in json.dumps(seen)


def test_a_body_sent_in_pieces_is_refused(studio: Any) -> None:
    app, host = studio
    opened = _open(host)
    text = json.dumps({"code": opened["code"], "name": "Anna"})
    headers = {**MARK, "content-type": "application/json", "transfer-encoding": "chunked"}
    reply = _guest(app).post("/api/friends/join", content=iter([text.encode()]), headers=headers)
    assert reply.status_code == 413
    headers["content-length"] = "10"
    reply = _guest(app).post("/api/friends/join", content=text.encode(), headers=headers)
    assert reply.status_code == 413


def test_a_guest_reads_neither_the_decks_of_other_devices_nor_a_deck_another_seat_plays(
    studio: Any,
) -> None:
    app, host = studio
    opened = _open(host)
    table: FriendsHost = app.state.friends_table
    anna, ben = _guest(app), _guest(app)
    made = {}
    for who, client in (("Anna", anna), ("Ben", ben), ("Host", host)):
        if client is not host:
            body = {"code": opened["code"], "name": who}
            client.post("/api/friends/join", json=body, headers=MARK)
        body = {"name": who, "text": "1 Island"}
        made[who] = client.post("/api/play-decks", json=body, headers=MARK).json()["id"]

    def listed(client: TestClient) -> set[str]:
        return {deck["id"] for deck in client.get("/api/play-decks").json()["decks"]}

    assert listed(host) == set(made.values())
    assert listed(anna) == {made["Anna"], made["Host"]}
    assert anna.get(f"/api/play-decks/{made['Ben']}").status_code == 404
    assert anna.get(f"/api/play-decks/{made['Host']}").status_code == 200
    table._decks[0] = DeckChoice(f"play:{made['Host']}", "Host", [], {})
    assert listed(anna) == {made["Anna"]}
    assert anna.get(f"/api/play-decks/{made['Host']}").status_code == 404
    # and none of the two can be taken by naming it
    for name in ("Ben", "Host"):
        body = {"ref": f"play:{made[name]}"}
        assert anna.post("/api/friends/deck", json=body, headers=MARK).status_code == 404
    # the own deck stays the own one, also when the host gives it to the AI
    table._decks[2] = DeckChoice(f"play:{made['Anna']}", "Anna", [], {})
    assert anna.get(f"/api/play-decks/{made['Anna']}").status_code == 200
    body = {"ref": f"play:{made['Anna']}"}
    # 422: the deck check has read it (these decks are far too small); hidden decks are a 404
    assert anna.post("/api/friends/deck", json=body, headers=MARK).status_code == 422
    # somebody who plays the same deck knows it already
    table._decks[1] = table._decks[0]
    assert anna.get(f"/api/play-decks/{made['Host']}").status_code == 200


def test_a_guest_gets_no_path_seed_or_deck_plan_of_a_game(
    studio: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, host = studio
    opened = _open(host)
    table: FriendsHost = app.state.friends_table
    anna = _guest(app)
    body = {"code": opened["code"], "name": "Anna"}
    anna.post("/api/friends/join", json=body, headers=MARK)
    table.game_id = "tisch-3p-0123456789"
    table._players = {1: table._seats[1].token_hash}
    ended = {
        "header": {"seed": 77, "seats": [{"seat": 0, "deck_plan": {"x": 1}}]},
        "result": {
            "status": "failed",
            "failure_class": "X",
            "failure_message": "C:/Users/me/x",
            "log": "C:/Users/me/games/x.jsonl",
        },
    }
    monkeypatch.setattr(play.InteractivePlayManager, "snapshot", lambda *_a, **_k: ended)
    seen = anna.get(f"/api/play/{table.game_id}").json()
    assert seen["result"] == {"status": "failed", "failure_class": "X"}
    assert seen["header"] == {"seats": [{"seat": 0}]}


def test_the_host_cannot_give_up_for_a_friend(studio: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _app, host = studio
    asked: list[object] = []

    def session(private: bool) -> object:
        return SimpleNamespace(
            private_seats=private, concede=lambda seat: asked.append(seat) or {"conceded": True}
        )

    for private in (True, False):
        monkeypatch.setattr(
            play.InteractivePlayManager, "get", lambda *_a, now=session(private): now
        )
        host.post("/api/play/g/concede", json={"seat": 1}, headers=MARK)
    assert asked == [None, 1]


def test_every_ready_made_deck_can_sit_at_the_friends_table(tmp_path: Path) -> None:
    """Sauron's file wraps the deck: every start with it ended in an internal error."""
    load = friends_web.deck_loader(lambda: cast(Any, None), lambda: tmp_path)
    listed = launch.opponent_decks()
    assert listed
    for deck in listed:
        choice = load(f"precon:{deck['deck_id']}")
        assert choice.snapshot["deck_id"] == deck["deck_id"]
        assert choice.commanders == deck["commanders"], deck["deck_id"]
        assert choice.snapshot["cards"], deck["deck_id"]
