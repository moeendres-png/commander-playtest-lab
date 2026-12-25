"""#2567: "drawn" and "played" cover the whole game, and a replayed game counts once.

The logs are written by the real ``GameRecorder`` from decisions in the shape the bridge sends
them (priority labels ``"<card> — Cast <card>"`` / ``"<card> — Play <card>"``) and public events
in the shape of ``export_event_log``; the extraction itself is under test. All data is synthetic
except the priority decisions taken from ``tests/fixtures/pilot_real_requests``.
"""

from __future__ import annotations

import gzip
import json
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from commander_lab.studio import card_outcomes
from commander_lab.studio.games import GameRecorder, games_folder

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"
FIXTURE = ROOT / "tests" / "fixtures" / "pilot_real_requests" / "real_pod_v1.jsonl.gz"
DECK = "deck/a"
OTHER = "deck/b"
HASH_A = "a" * 64
HASH_B = "b" * 64


def _header(*, seed: int = 1, deck_hash: str = HASH_A, style: float = 0.5) -> dict[str, object]:
    return {
        "seed": seed,
        "engine_commit": "c" * 40,
        "bridge_jar_sha256": "d" * 64,
        "pilot": "Pilot 1.0.0",
        "pilot_fingerprint": "e" * 64,
        "decision_policy": "policy-1",
        "strategy": "generic",
        "seats": [
            {
                "seat": 0,
                "deck_id": DECK,
                "deck_hash": deck_hash,
                "commanders": ["Cmd A"],
                "style": style,
            },
            {
                "seat": 1,
                "deck_id": OTHER,
                "deck_hash": HASH_B,
                "commanders": ["Cmd B"],
                "style": 0.5,
            },
        ],
    }


def _cards(names: Sequence[str]) -> list[dict[str, object]]:
    return [{"name": name} for name in names]


def _decision(
    turn: int,
    *,
    seat: int = 0,
    active: int = 0,
    decision_class: str = "priority",
    label: str = "Pass priority",
    hand: Sequence[str] = (),
    battlefield: Sequence[str] = (),
    graveyard: Sequence[str] = (),
) -> tuple[dict[str, object], dict[str, object]]:
    players: list[dict[str, object]] = [
        {"seat": index, "player_id": f"player-{index}", "battlefield": [], "graveyard": []}
        for index in (0, 1)
    ]
    players[seat].update(
        hand=_cards(hand), battlefield=_cards(battlefield), graveyard=_cards(graveyard)
    )
    decision: dict[str, object] = {
        "decision_class": decision_class,
        "seat": seat,
        "pilot_state": {
            "turn_number": turn,
            "active_player_id": f"player-{active}",
            "players": players,
        },
        "legal_options": [{"option_id": "o1", "label": label}],
    }
    return decision, {"selected_option_ids": ["o1"]}


def _move(name: str, source: str, to: str, *, player: int = 0) -> dict[str, object]:
    return {
        "type": "ZONE_CHANGE",
        "turn": 9,
        "player_player": f"P{player + 1}",
        "from": source,
        "to": to,
        "target_name": name,
        "target_hidden": False,
        "public_identity": True,
    }


def _cast(name: str, *, player: int = 0) -> dict[str, object]:
    return {
        "type": "SPELL_CAST",
        "turn": 9,
        "player_player": f"P{player + 1}",
        "source_name": name,
        "source_hidden": False,
    }


def _log(
    data: Path,
    game_id: str,
    decisions: Sequence[tuple[dict[str, object], dict[str, object]]],
    *,
    events: Sequence[dict[str, object]] = (),
    header: dict[str, object] | None = None,
    transcript: str | None = None,
    winners: Sequence[int] = (0,),
) -> Path:
    games_folder(data).mkdir(parents=True, exist_ok=True)
    recorder = GameRecorder(data, game_id, header or _header())
    opening = _decision(1, decision_class="mulligan", label="Keep opening hand", hand=["Forest"])
    for decision, response in (opening, *decisions):
        recorder.record(decision, response)
    recorder.save_event_log(list(events))
    result: dict[str, object] = {"status": "finished", "winner_seats": list(winners)}
    if transcript is not None:
        result["semantic_transcript_sha256"] = transcript
    return recorder.close(result)


def _own_turns_to(last: int) -> list[tuple[dict[str, object], dict[str, object]]]:
    return [_decision(turn, hand=["Forest"]) for turn in range(1, last + 1)]


def _seat(path: Path) -> card_outcomes.SeatExposure:
    game = card_outcomes.game_exposures(path)
    assert game is not None
    return game["seats"][0]


def _splits(data: Path, card: str) -> tuple[int, int]:
    table = card_outcomes.outcomes_for_folder(games_folder(data), deck_id=DECK, min_exposed=1)
    rows = [row for row in table["cards"] if row["card"] == card]
    if not rows:
        return 0, 0
    return rows[0]["splits"]["drawn"]["exposed"], rows[0]["splits"]["played"]["exposed"]


def test_late_cards_are_drawn_and_played(tmp_path: Path) -> None:
    finisher = "Craterhoof Behemoth"
    path = _log(
        tmp_path,
        "g1",
        [
            *_own_turns_to(5),
            _decision(6, label=f"{finisher} — Cast {finisher}", hand=[finisher]),
            _decision(7, label="Gaea's Cradle — Play Gaea's Cradle", hand=["Gaea's Cradle"]),
        ],
    )
    seat = _seat(path)
    assert finisher in seat["drawn_cards"] and finisher in seat["played_cards"]
    assert finisher not in seat["seen_by_own_turn_3"]  # the early window is unchanged
    assert _splits(tmp_path, finisher) == (1, 1)
    assert _splits(tmp_path, "Gaea's Cradle") == (1, 1)


def test_milled_discarded_and_activated_cards_are_not_played(tmp_path: Path) -> None:
    _log(
        tmp_path,
        "g1",
        [
            _decision(1, hand=["Discarded Card"], graveyard=["Milled Card"]),
            _decision(2, graveyard=["Milled Card", "Discarded Card"]),
            _decision(3, label="Milled Card — {2}: Return Milled Card to your hand."),
        ],
        events=[
            _move("Milled Card", "LIBRARY", "GRAVEYARD"),
            _move("Discarded Card", "HAND", "GRAVEYARD"),
            _move("Exiled Card", "LIBRARY", "EXILED"),
        ],
    )
    assert _splits(tmp_path, "Milled Card") == (0, 0)
    assert _splits(tmp_path, "Discarded Card") == (1, 0)
    assert _splits(tmp_path, "Exiled Card") == (0, 0)


def test_events_count_casts_and_entries_but_no_token_and_no_stolen_card(tmp_path: Path) -> None:
    _log(
        tmp_path,
        "g1",
        [
            _decision(4, hand=["Quick Land", "Quick Spell"]),
            # Cascaded and reanimated cards are proven own by the own graveyard.
            _decision(8, graveyard=["Cascaded Spell", "Reanimated Creature", "Copied Creature"]),
            _decision(9, battlefield=["Stolen Creature", "Copied Creature", "Treasure"]),
        ],
        events=[
            _cast("Cascaded Spell"),
            _move("Reanimated Creature", "GRAVEYARD", "BATTLEFIELD"),
            _move("Copied Creature", "OUTSIDE", "BATTLEFIELD"),
            _move("Treasure", "OUTSIDE", "BATTLEFIELD"),
            _cast("Stolen Spell"),
            _move("Stolen Creature", "GRAVEYARD", "BATTLEFIELD"),
            _cast("Opponent Spell", player=1),
        ],
    )
    for name in ("Cascaded Spell", "Reanimated Creature"):
        assert _splits(tmp_path, name)[1] == 1, name
    for name in ("Copied Creature", "Treasure", "Stolen Spell", "Stolen Creature"):
        assert _splits(tmp_path, name)[1] == 0, name
    assert _splits(tmp_path, "Opponent Spell") == (0, 0)


def test_cast_from_hand_between_two_frames_is_drawn(tmp_path: Path) -> None:
    _log(
        tmp_path,
        "g1",
        [_decision(8, graveyard=["Instant Draw"])],
        events=[_move("Instant Draw", "HAND", "STACK"), _cast("Instant Draw")],
    )
    assert _splits(tmp_path, "Instant Draw") == (1, 1)


def test_log_without_event_log_counts_only_hand_to_battlefield(tmp_path: Path) -> None:
    _log(
        tmp_path,
        "g1",
        [
            _decision(5, hand=["Put Creature"]),
            _decision(6, battlefield=["Put Creature", "Treasure"]),
        ],
    )
    assert _splits(tmp_path, "Put Creature") == (1, 1)
    assert _splits(tmp_path, "Treasure") == (0, 0)


def test_ownership_is_proven_by_any_game_of_the_deck_state(tmp_path: Path) -> None:
    _log(tmp_path, "g1", _own_turns_to(2), events=[_cast("Cascaded Creature")])
    _log(
        tmp_path,
        "g2",
        [_decision(2, hand=["Cascaded Creature"])],
        header=_header(seed=2),
    )
    assert _splits(tmp_path, "Cascaded Creature") == (1, 1)


def test_priority_labels_of_real_requests_are_read(tmp_path: Path) -> None:
    """The label format comes from real engine requests, not from this test."""
    wanted: dict[str, tuple[dict[str, object], dict[str, object]]] = {}
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as handle:
        next(handle)
        for line in handle:
            request = json.loads(line)["request"]
            if request["decision_class"] != "priority":
                continue
            for option in request["legal_options"]:
                kind = option.get("metadata", {}).get("ability_type")
                if kind in ("spell", "play_land", "activated_mana") and kind not in wanted:
                    wanted[kind] = (request, option)
    assert set(wanted) == {"spell", "play_land", "activated_mana"}
    games_folder(tmp_path).mkdir(parents=True, exist_ok=True)
    header = _header()
    header["seats"] = [
        {"seat": i, "deck_id": f"real/{i}", "deck_hash": HASH_A, "commanders": []} for i in range(4)
    ]
    # one log per request: the requests of the corpus come from different games
    for kind, (request, option) in wanted.items():
        recorder = GameRecorder(tmp_path, kind, header)
        frame = recorder.record(request, {"selected_option_ids": [option["option_id"]]})
        game = card_outcomes.game_exposures(
            recorder.close({"status": "finished", "winner_seats": [0]})
        )
        assert game is not None
        played = {name for seat in game["seats"] for name in seat["played_cards"]}
        if kind == "activated_mana":
            assert played == set(), frame["chosen"]
        else:
            assert played == {option["metadata"]["source_name"]}, frame["chosen"]


def test_fast_read_equals_full_read_over_the_whole_game(tmp_path: Path) -> None:
    decisions = []
    for turn in range(1, 30):
        for seat in (0, 1):
            decisions.append(
                _decision(turn, seat=seat, active=seat, hand=[f"Card {turn // 3}", "Forest"])
            )
    decisions.append(_decision(30, label="Odd ] Card — Cast Odd ] Card", hand=['Say "Hi"']))
    path = _log(tmp_path, "long", decisions, events=[_cast("Card 9")])
    assert card_outcomes._read(path, fast=True) == card_outcomes._read(path, fast=False)
    seat = _seat(path)
    assert {"Card 9", 'Say "Hi"'} <= set(seat["drawn_cards"])
    assert "Odd ] Card" in seat["played_cards"]


# --- repeated games ----------------------------------------------------------------------


def _table(data: Path) -> card_outcomes.CardOutcomeTable:
    return card_outcomes.outcomes_for_folder(games_folder(data), deck_id=DECK, min_exposed=1)


def test_identical_replays_count_once(tmp_path: Path) -> None:
    for i in range(5):
        _log(tmp_path, f"g{i}", _own_turns_to(2), transcript="1" * 64)
    _log(tmp_path, "other-seed", _own_turns_to(3), header=_header(seed=2), transcript="2" * 64)
    table = _table(tmp_path)
    assert table["games_total"] == 2
    assert table["games_repeated"] == 4
    assert table["games_recorded"] == 6
    assert table["games_repeat_unchecked"] == 0
    assert table["stands"][0]["games_repeated"] == 4
    assert any("4 of 6 recorded games repeat" in w for w in table["warnings"])


def test_same_seed_with_another_deck_or_pilot_stays_separate(tmp_path: Path) -> None:
    _log(tmp_path, "g1", _own_turns_to(2), transcript="1" * 64)
    _log(tmp_path, "g2", _own_turns_to(2), header=_header(deck_hash="f" * 64), transcript="1" * 64)
    other_pilot = _header()
    other_pilot["pilot_fingerprint"] = "9" * 64
    _log(tmp_path, "g3", _own_turns_to(2), header=other_pilot, transcript="1" * 64)
    table = card_outcomes.stand_tables(
        card_outcomes.load_exposures(games_folder(tmp_path))["exposures"],
        deck_id=DECK,
        min_exposed=1,
    )
    assert sum(t["games_total"] for t in table["stands"]) == 3
    assert [t["games_repeated"] for t in table["stands"]] == [0, 0, 0]


def test_old_logs_without_transcript_use_the_full_setup(tmp_path: Path) -> None:
    _log(tmp_path, "g1", _own_turns_to(2))
    _log(tmp_path, "g2", _own_turns_to(2))
    _log(tmp_path, "g3", _own_turns_to(2), header=_header(style=0.9))
    table = _table(tmp_path)
    assert (table["games_total"], table["games_repeated"]) == (2, 1)


@pytest.mark.parametrize("missing", ["seed", "bridge_jar_sha256"])
def test_old_logs_with_a_missing_component_are_not_merged(tmp_path: Path, missing: str) -> None:
    header = _header()
    del header[missing]
    _log(tmp_path, "g1", _own_turns_to(2), header=header)
    _log(tmp_path, "g2", _own_turns_to(2), header=header)
    table = _table(tmp_path)
    assert (table["games_total"], table["games_repeated"]) == (2, 0)
    assert table["games_repeat_unchecked"] == 2
    assert any("could not be checked for repeats" in w for w in table["warnings"])


# --- cache -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "key", ["drawn_cards", "played_cards", "owned_cards", "from_hand_cards", "replay_key"]
)
def test_cache_entry_without_a_required_key_is_read_again(tmp_path: Path, key: str) -> None:
    path = _log(tmp_path, "g1", _own_turns_to(2), transcript="1" * 64)
    first = card_outcomes.load_exposures(games_folder(tmp_path))["exposures"]
    cache = card_outcomes._cache_file(path)
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert stored["version"] == card_outcomes.CACHE_VERSION == 7
    exposure = stored["exposure"]
    del (exposure if key == "replay_key" else exposure["seats"][0])[key]
    cache.write_text(json.dumps(stored), encoding="utf-8")
    assert card_outcomes.load_exposures(games_folder(tmp_path))["exposures"] == first
    assert json.loads(cache.read_text(encoding="utf-8")) != stored


def test_a_warm_request_reads_each_cache_entry_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for i in range(3):
        _log(tmp_path, f"g{i}", _own_turns_to(2))
    card_outcomes.load_exposures(games_folder(tmp_path))
    calls: list[Path] = []
    real = card_outcomes._cached

    def counting(cache: Path, size: int, mtime_ns: int) -> object:
        calls.append(cache)
        return real(cache, size, mtime_ns)

    monkeypatch.setattr(card_outcomes, "_cached", counting)
    report = card_outcomes.load_exposures(games_folder(tmp_path))
    assert len(report["exposures"]) == 3
    assert len(calls) == len(set(calls)) == 3


# --- page --------------------------------------------------------------------------------


def _node(script: str) -> object:
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    proc = subprocess.run(
        ["node", "-e", script], cwd=STATIC, capture_output=True, text=True, check=True
    )
    return json.loads(proc.stdout)


def test_page_names_repeated_games_with_their_denominator() -> None:
    out = _node(
        "const KA = require('./kartenauswertung.js');\n"
        "global.StudioUI = {num: (v) => String(v)};\n"
        "console.log(JSON.stringify([\n"
        "  KA.outcomesRepeatText({games_repeated: 4, games_recorded: 6,"
        " games_repeat_unchecked: 0}),\n"
        "  KA.outcomesRepeatText({games_repeated: 0, games_recorded: 2,"
        " games_repeat_unchecked: 2}),\n"
        "  KA.outcomesRepeatText({games_repeated: 0, games_recorded: 2,"
        " games_repeat_unchecked: 0}),\n"
        "]));"
    )
    assert out == [
        "Wiederholungen identischer Partien nicht gezählt: 4 von 6 aufgezeichneten Partien",
        "Aufgezeichnete Partien ohne Wiederholungsprüfung (gezählt): 2 von 2",
        "",
    ]


def test_event_cards_and_replay_key_edge_cases(tmp_path: Path) -> None:
    played, from_hand = card_outcomes._event_cards(
        [
            {
                "type": "SPELL_CAST",
                "player_player": "P1",
                "public_identity": False,
                "source_name": "Hidden Spell",
            },
            {
                "type": "ZONE_CHANGE",
                "player_player": "P1",
                "public_identity": False,
                "from": "HAND",
                "to": "BATTLEFIELD",
                "target_name": "Hidden Permanent",
            },
        ],
        0,
    )
    assert played == set() and from_hand == set()

    header = _header()
    header["seats"] = [{**dict(header["seats"][0]), "style": None}, *header["seats"][1:]]  # type: ignore[index,dict-item]
    _log(tmp_path, "n1", _own_turns_to(2), header=header)
    _log(tmp_path, "n2", _own_turns_to(2), header=header)
    table = _table(tmp_path)
    assert (table["games_total"], table["games_repeated"]) == (2, 0)
    assert table["games_repeat_unchecked"] == 2

    non_list_log = _log(tmp_path, "non-list", _own_turns_to(5))
    raw_lines = gzip.decompress(non_list_log.read_bytes()).decode("utf-8").splitlines()
    last = json.loads(raw_lines[-1])
    last["event_log"] = "unexpected"
    raw_lines[-1] = json.dumps(last)
    non_list_log.write_bytes(gzip.compress(("\n".join(raw_lines) + "\n").encode("utf-8")))
    assert card_outcomes._read(non_list_log, fast=True) == card_outcomes._read(
        non_list_log, fast=False
    )
