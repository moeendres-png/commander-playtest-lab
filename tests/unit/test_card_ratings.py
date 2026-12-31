from __future__ import annotations

import gzip
import json
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import rating_board, ratings
from commander_lab.studio.web import create_app

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import card_ratings


def _id(number: int) -> str:
    return str(UUID(int=number))


def _row(number: int, h: int = 60, **extra: object) -> dict[str, object]:
    row: dict[str, object] = {
        "oracle_id": _id(number),
        "name": f"Card {number}",
        "h": h,
        "d4": -10,
        "d8": 10,
        "role": "ramp",
        "confidence": "s",
        "reason": "why",
    }
    return {**row, **extra}


def test_repository_ratings_are_whole_and_one_yardstick() -> None:
    for deck in ratings.DECKS:
        data = ratings.load(deck)
        assert data.ratings
        assert not set(data.ratings) & set(data.sorted_out)
        assert all(rating.date for rating in data.ratings.values())
    chulane = ratings.load("chulane")
    tam = ratings.load("tam")
    assert len(chulane.ratings) == 6892
    assert len(chulane.sorted_out) == 11789
    assert all(rating.parts == () for rating in chulane.ratings.values())
    assert len(tam.ratings) == 5791
    assert len(tam.sorted_out) == 26785
    assert all(len(rating.parts) == 5 for rating in tam.ratings.values())
    assert {rating.role for rating in tam.ratings.values()} == set(rating_board.PART_LABELS)


def test_tiers_and_player_counts() -> None:
    assert [ratings.tier_of(v) for v in (100, 90, 89, 75, 60, 45, 25, 24, 0)] == list("SSAABCDFF")
    rating = ratings.parse_rating(_row(1, 95))
    assert [ratings.value_at(rating, p) for p in ratings.PLAYERS] == [85, 90, 95, 100, 100]
    with pytest.raises(ValueError, match="players"):
        ratings.value_at(rating, 3)


@pytest.mark.parametrize(
    "change",
    [{"h": 62}, {"h": None}, {"d4": 20}, {"role": "x"}, {"reason": " "}, {"extra": 1}],
)
def test_a_broken_line_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ratings.parse_rating(_row(1) | change)


@pytest.mark.parametrize(
    "change",
    [
        {"parts": [1, 2, 3, 4, 4]},
        {"second_role": "motor"},
        {"second_role": "x", "parts": [1, 2, 3, 4, 4]},
        {"second_role": "", "parts": [1, 2, 3, 4]},
        {"second_role": "", "parts": [1, 2, 3, 4, 5]},
        {"second_role": "", "parts": [1, 2, 3, 4, 0.3]},
        {"second_role": "", "parts": [1, 2, 3, 4, True]},
        {"second_role": "", "parts": "12344"},
    ],
)
def test_marks_by_task_are_whole_or_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ratings.parse_rating(_row(1) | change)
    good = ratings.parse_rating(_row(1, second_role="motor", parts=[0, 1, 2.5, 3, 4]))
    assert (good.second_role, good.parts) == ("motor", (0, 1, 2.5, 3, 4))


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "ratings"
    for deck in ratings.DECKS:
        card_ratings.write_rows(folder / deck / "20270101-a.jsonl", [_row(1), _row(2, 30)])
    card_ratings.write_manifest(folder)
    return folder


def test_a_later_block_replaces_and_a_changed_file_fails_closed(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    card_ratings.add_block(folder, "tam", "20270201-b", [_row(2, 75)])
    assert ratings.load("tam", folder).ratings[_id(2)].h == 75
    with pytest.raises(ValueError, match="exists"):
        card_ratings.add_block(folder, "tam", "20270201-b", [_row(2)])
    with (folder / "tam" / "20270101-a.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(_row(3)) + "\n")
    with pytest.raises(ValueError, match="manifest"):
        ratings.load("tam", folder)


def test_second_reading_is_averaged() -> None:
    first = {_id(1): ratings.parse_rating(_row(1, 60))}
    rows = [_row(1, 40)]
    card_ratings.average(rows, first)
    assert (rows[0]["h"], rows[0]["confidence"]) == (50, "u")
    for second, mean in ((55, 55), (65, 65), (50, 55)):
        rows = [_row(1, second)]
        card_ratings.average(rows, first)
        assert rows[0]["h"] == mean


def _cards(tmp_path: Path, count: int) -> Path:
    path = tmp_path / "cards.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for number in range(1, count + 1):
            card = {
                "oracle_id": _id(number),
                "name": f"Card {number}",
                "type_line": "Artifact",
                "layout": "normal",
                "color_identity": [],
                "legalities": {"commander": "legal"},
                "mana_cost": "{1}",
                "oracle_text": f"Add {number} mana.",
            }
            handle.write(json.dumps(card) + "\n")
    return path


def test_packets_hide_reference_cards_and_collect_aligns_or_refuses(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    known = {n: (n % 17) * 5 for n in range(10, 60)}
    card_ratings.write_rows(
        folder / "kontrolle" / "chulane.jsonl", [_row(n, h) for n, h in known.items()]
    )
    (folder / "leitfaden").mkdir()
    (folder / "leitfaden" / "leseauftrag.md").write_text("order", encoding="utf-8")
    cards = card_ratings.read_cards(_cards(tmp_path, 70))
    out = tmp_path / "packets"
    card_ratings.make_packets("chulane", cards, [_id(65), _id(66)], out, folder, seed=1)
    key = json.loads((out / "schluessel.json").read_text(encoding="utf-8"))
    part = key["jobs"][0]
    assert sum(bool(item.get("control")) for item in part) == card_ratings.CONTROLS
    assert "Card 65" in (out / "000_1.md").read_text(encoding="utf-8")
    # the reader sees reference cards with their value, but never one it is asked about
    shown = (out / "eichkarten.md").read_text(encoding="utf-8")
    assert "### Wert 50\nCard " in shown and "Begründung: why" in shown
    assert str(out / "eichkarten.md") in (out / "auftrag_000.md").read_text(encoding="utf-8")
    names = {key["names"][o] for item in part for o in item["cards"]}
    assert not names & {line.split(" {")[0] for line in shown.splitlines()}

    def answer(value: Callable[[int], int]) -> None:
        numbers = [UUID(item["cards"][0]).int for item in part]
        lines = [f"K{i:03d}|{value(n)}|0|0|ramp|s|why" for i, n in enumerate(numbers, 1)]
        (out / "000_1.txt").write_text("\n".join(lines), encoding="utf-8")

    answer(lambda n: 80 - known.get(n, 0))
    with pytest.raises(ValueError, match="do not follow the reference"):
        card_ratings.collect(out, folder)
    answer(lambda n: 50)
    with pytest.raises(ValueError, match="do not follow the reference"):
        card_ratings.collect(out, folder)
    # a reader ten points too mild from 30 upwards is brought back to the reference
    answer(lambda n: known[n] + (10 if known[n] >= 30 else 0) if n in known else 60)
    deck, rows, note = card_ratings.collect(out, folder)
    assert deck == "chulane" and note["shift"] == [pytest.approx(10, abs=2)]
    assert {row["name"]: row["h"] for row in rows} == {"Card 65": 50, "Card 66": 50}


def test_tam_is_read_by_task_with_marks(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    known = {n: (n % 17) * 5 for n in range(10, 60)}
    card_ratings.write_rows(
        folder / "kontrolle" / "tam.jsonl", [_row(n, h) for n, h in known.items()]
    )
    guide = folder / "leitfaden"
    guide.mkdir()
    (guide / "leseauftrag-aufgaben.md").write_text("order", encoding="utf-8")
    # a card named in the guide with its value must not come back as a hidden control
    (guide / "tam-aufgaben.md").write_text("Card\n10 4/4/4/4/4 = 50", encoding="utf-8")
    cards = card_ratings.read_cards(_cards(tmp_path, 70))
    out = tmp_path / "packets"
    card_ratings.make_packets("tam", cards, [_id(65), _id(66)], out, folder, seed=1)
    key = json.loads((out / "schluessel.json").read_text(encoding="utf-8"))
    assert _id(10) not in key["names"]
    assert not (out / "eichkarten.md").exists()
    assert "tam-aufgaben.md" in (out / "auftrag_000.md").read_text(encoding="utf-8")
    numbers = [UUID(item["cards"][0]).int for item in key["jobs"][0]]
    lines = [
        f"K{i:03d}|motor|{'schutz' if n == 65 else '-'}|3|2|4|1|0|{known.get(n, 50)}|0|0|s|why"
        for i, n in enumerate(numbers, 1)
    ]
    (out / "000_1.txt").write_text("\n".join(lines), encoding="utf-8")
    _, rows, _ = card_ratings.collect(out, folder)
    read = {row["oracle_id"]: ratings.parse_rating(row) for row in rows}
    assert (read[_id(65)].second_role, read[_id(66)].second_role) == ("schutz", "")
    assert read[_id(65)].parts == (3, 2, 4, 1, 0)

    again = [{**row, "parts": [4, 2, 4, 1, 0]} for row in rows]
    card_ratings.average(again, read)
    assert ratings.parse_rating(again[0]).parts == (3.5, 2, 4, 1, 0)
    with pytest.raises(ValueError, match="not by task"):
        card_ratings.average(
            again,
            ratings.load("tam", folder).ratings
            | {o: ratings.parse_rating(_row(UUID(o).int)) for o in read},
        )


def test_alignment_keeps_both_ends_and_the_order() -> None:
    values = [card_ratings.aligned(v, 12) for v in range(0, 101, 5)]
    assert values == sorted(values)
    assert (values[0], values[-1], card_ratings.aligned(60, 12)) == (0, 100, 50)
    # a card never helps to align itself: with its own help the outlier would drop to 75
    pairs = [(50, 50)] * 4 + [(80, 50)]
    assert card_ratings.shift_of(pairs) == 6 and card_ratings.aligned(80, 6) == 75
    assert (80, 50) in card_ratings.held_back(pairs)


SPREAD = [(v, v) for v in range(0, 100, 5)]


@pytest.mark.parametrize(
    "pairs",
    [
        [(min(95, v + 5), v) for v, _ in SPREAD],  # offset
        [(v + (15 if i % 2 else -15), v) for i, (v, _) in enumerate(SPREAD)],  # distance
        [(v + (0, 0, 0, 0, 20, -20)[i % 6], v) for i, (v, _) in enumerate(SPREAD)],  # far share
        [(50 + i % 2 * 5, 50 + i // 2 % 2 * 5) for i in range(20)],  # order
    ],
)
def test_every_limit_refuses_on_its_own(
    pairs: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    card_ratings.check_alignment(SPREAD)
    with pytest.raises(ValueError, match="do not follow the reference"):
        card_ratings.check_alignment(pairs)
    wide = {
        "MAX_OFFSET": 99,
        "MAX_DISTANCE": 99,
        "MAX_FAR_SHARE": 1.0,
        "MIN_RANK_CORRELATION": -1.0,
    }
    needed = []
    for name in wide:
        with monkeypatch.context() as patch:
            patch.setattr(card_ratings, name, wide[name])
            try:
                card_ratings.check_alignment(pairs)
            except ValueError:
                continue
            needed.append(name)
    assert len(needed) == 1, "exactly one limit refuses this case"


def _jobs(tmp_path: Path, readings: list[dict[int, int]]) -> tuple[Path, Path]:
    """Reading jobs over reference cards 100.. (value 0, 5, 10, ...); no hidden controls."""
    folder = _folder(tmp_path)
    known = [_row(100 + i, v) for i, (v, _) in enumerate(SPREAD * 3)]
    card_ratings.write_rows(folder / "kontrolle" / "chulane.jsonl", known)
    out = tmp_path / "packets"
    out.mkdir()
    for number, job in enumerate(readings):
        lines = [f"K{i:03d}|{h}|0|0|ramp|s|why" for i, h in enumerate(job.values(), 1)]
        (out / f"{number:03d}_1.txt").write_text("\n".join(lines), encoding="utf-8")
    key = {
        "deck": "chulane",
        "jobs": [[{"cards": [_id(n)]} for n in job] for job in readings],
        "names": {_id(n): f"Card {n}" for job in readings for n in job},
        "controls": {},
    }
    (out / "schluessel.json").write_text(json.dumps(key), encoding="utf-8")
    return out, folder


def test_one_careless_reader_does_not_hide_among_the_others(tmp_path: Path) -> None:
    good = [{100 + 20 * j + i: v for i, (v, _) in enumerate(SPREAD)} for j in range(2)]
    careless = {140 + i: 20 for i in range(20)}
    out, folder = _jobs(tmp_path, [*good, careless])
    with pytest.raises(ValueError, match="job 002: the readings do not follow"):
        card_ratings.collect(out, folder)


def test_the_whole_run_is_held_to_the_stricter_limits(tmp_path: Path) -> None:
    # four of twenty cards 30 points off: tolerable in one small job, not in all three together
    far = {6: 30, 8: -30, 10: 30, 12: -30}
    jobs = [
        {100 + 20 * j + i: v + far.get(i, 0) for i, (v, _) in enumerate(SPREAD)} for j in range(3)
    ]
    out, folder = _jobs(tmp_path, jobs)
    with pytest.raises(ValueError, match=r"^the readings do not follow"):
        card_ratings.collect(out, folder)


def test_one_job_has_its_own_wider_limits() -> None:
    def far(count: int) -> list[tuple[int, int]]:
        return [(v + (20 if i < count else 0), v) for i, (v, _) in enumerate(SPREAD)]

    assert card_ratings.check_alignment(far(5), job=0)["far_share"] == 0.25
    with pytest.raises(ValueError, match="job 000"):
        card_ratings.check_alignment(far(6), job=0)
    shuffled = [(50 + i % 2 * 5, 50 + i // 2 % 2 * 5) for i in range(20)]
    with pytest.raises(ValueError, match="job 000"):
        card_ratings.check_alignment(shuffled, job=0)


def test_a_tier_without_a_card_left_to_show_is_refused(tmp_path: Path) -> None:
    cards = card_ratings.read_cards(_cards(tmp_path, 3))
    known = {_id(1): (95, "why"), _id(2): (50, "why")}
    rnd = card_ratings.random.Random(1)
    assert "### Wert 95" in card_ratings.examples(known, cards, [_id(3)], rnd)
    with pytest.raises(ValueError, match=r"tier \['S'\]"):
        card_ratings.examples(known, cards, [_id(1)], rnd)


def test_reference_cards_among_the_asked_ones_count_and_too_few_are_refused(
    tmp_path: Path,
) -> None:
    out, folder = _jobs(tmp_path, [{100 + i: v for i, (v, _) in enumerate(SPREAD)}])
    assert len(card_ratings.collect(out, folder)[1]) == 20
    few = tmp_path / "few"
    few.mkdir()
    out, folder = _jobs(few, [{100 + i: v for i, (v, _) in enumerate(SPREAD[:14])}])
    with pytest.raises(ValueError, match="only 14 reference cards"):
        card_ratings.collect(out, folder)


def test_fresh_studio_shows_the_repository_ratings(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "studio"))
    for deck, known in ((d, ratings.load(d)) for d in ratings.DECKS):
        body = client.get(f"/api/ratings/{deck}", params={"players": 8}).json()
        assert body["counts"]["rated"] == len(known.ratings)
        assert body["counts"]["sorted_out"] == len(known.sorted_out)
        assert body["collection_available"] is False
        first = next(card for card in body["cards"] if card["status"] == "rated")
        assert first["tier"] == ratings.tier_of(first["h"]) and first["date"]
    assert client.get("/api/ratings/tam", params={"players": 9}).status_code == 422
    assert client.get(f"/api/ratings/tam/owned/{_id(1)}").status_code == 404


def test_cards_without_a_reading_have_neither_value_nor_tier() -> None:
    for sorted_out, status in ((True, "sorted_out"), (False, "open")):
        fields = rating_board.rating_fields(None, sorted_out, 6)
        assert (fields["status"], fields["h"], fields["tier"]) == (status, None, None)


def test_pool_fields_only_for_the_two_commanders() -> None:
    oracle_id, rating = next(iter(ratings.load("tam").ratings.items()))
    payload: dict[str, object] = {"cards": [{"oracle_id": oracle_id}]}
    rating_board.attach_pool_ratings(payload, ["Somebody Else"])
    assert payload == {"cards": [{"oracle_id": oracle_id}]}
    rating_board.attach_pool_ratings(payload, [ratings.DECKS["tam"]], players=4)
    assert payload["rating_players"] == 4
    assert payload["cards"][0]["rating_h"] == ratings.value_at(rating, 4)  # type: ignore[index]


def test_owned_card_needs_exactly_one_owned_copy_row(tmp_path: Path) -> None:
    db = sqlite3.connect(tmp_path / "studio.sqlite3")
    db.close()
    with pytest.raises((KeyError, sqlite3.Error)):
        rating_board.owned_card("tam", _id(1), tmp_path)


@pytest.mark.parametrize("name", ["neue-karten", "20270115_Neu", "20270101-0", "../20270301-x"])
def test_a_wrong_block_name_is_refused_and_nothing_is_written(tmp_path: Path, name: str) -> None:
    folder = _folder(tmp_path)

    def files() -> dict[str, bytes]:
        return {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    before = files()
    with pytest.raises(ValueError, match="block name"):
        card_ratings.add_block(folder, "tam", name, [_row(2, 75)])
    assert files() == before


def test_collect_refuses_a_name_that_would_not_replace_anything(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    out = tmp_path / "packets"
    out.mkdir()
    key = {"deck": "chulane", "jobs": [], "names": {}}
    (out / "schluessel.json").write_text(json.dumps(key), encoding="utf-8")
    card_ratings.write_rows(folder / "kontrolle" / "chulane.jsonl", [_row(1)])
    before = (folder / "manifest.json").read_bytes()
    with pytest.raises(ValueError, match="block name"):
        card_ratings.main(
            ["--data", str(folder), "collect", "--out", str(out), "--name", "neue-karten"]
        )
    assert (folder / "manifest.json").read_bytes() == before
    assert sorted(p.name for p in (folder / "chulane").iterdir()) == ["20270101-a.jsonl"]


def test_a_broken_local_store_is_503_not_500(tmp_path: Path) -> None:
    data_dir = tmp_path / "studio"
    client = TestClient(create_app(data_dir), raise_server_exceptions=False)
    data_dir.mkdir(exist_ok=True)
    (data_dir / "studio.sqlite3").write_bytes(b"not a database " * 100)
    assert client.get("/api/ratings/tam").status_code == 503


def test_without_card_data_no_card_type_is_guessed(tmp_path: Path) -> None:
    board = rating_board.board("chulane", 6, tmp_path)
    cards = board["cards"]
    assert isinstance(cards, list)
    assert any(card["role"] == "fixing" for card in cards)
    assert {card["land"] for card in cards} == {None}


def test_pages_say_what_was_read_and_label_the_model_judgement() -> None:
    static = Path(rating_board.__file__).parent / "static"
    page = (static / "bewertungen.html").read_text(encoding="utf-8")
    assert "Every card was read" not in page and "Every card with a value was read" in page
    assert "Jede Karte wurde" not in page and "Jede Karte mit Wert wurde" in page
    board = (static / "bewertungen.js").read_text(encoding="utf-8")
    assert "far too low" not in board and "weit unter jeder" not in board
    assert "at most 55" in board and "höchstens 55" in board
    assert "Model judgement, not a measured win rate." in board
    assert "Modellurteil, keine gemessene Siegrate." in board
    usage = (static / "tierliste.html").read_text(encoding="utf-8")
    assert "Card judgments &amp; comparison" not in usage


def _battle(defense: str) -> card_ratings.Card:
    return {
        "oracle_id": _id(90),
        "name": "Invasion of X // Y",
        "layout": "transform",
        "type_line": "Battle — Siege // Creature",
        "card_faces": [
            {
                "name": "Invasion of X",
                "mana_cost": "{2}{G}",
                "type_line": "Battle — Siege",
                "oracle_text": "When it enters.",
                "defense": defense,
            },
            {"name": "Y", "type_line": "Creature", "power": "3", "toughness": "3"},
        ],
    }


def test_a_battle_shows_its_defense_and_is_keyed_by_it() -> None:
    assert "Invasion of X {2}{G} | Battle — Siege | Verteidigung 5" in card_ratings.card_block(
        _battle("5")
    )
    assert card_ratings.text_key(_battle("5")) != card_ratings.text_key(_battle("1"))


def test_a_card_without_defense_keeps_its_text_key() -> None:
    card: card_ratings.Card = {
        "name": "Bear",
        "mana_cost": "{1}{G}",
        "type_line": "Creature — Bear",
        "oracle_text": "",
        "power": "2",
        "toughness": "2",
    }
    assert card_ratings.text_key(card) == '[["{1}{G}", "Creature", "", "2", "2", null]]'


def test_collect_reads_the_control_values_the_packets_were_made_with(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    card_ratings.write_rows(folder / "kontrolle" / "chulane.jsonl", [_row(1)])
    out = tmp_path / "packets"
    out.mkdir()
    numbers = range(2, 22)
    job = [{"cards": [_id(n)], "control": True} for n in numbers]
    key = {
        "deck": "chulane",
        "jobs": [job],
        "names": {},
        "controls": {_id(n): n % 10 * 10 for n in numbers},
    }
    (out / "schluessel.json").write_text(json.dumps(key), encoding="utf-8")
    lines = [f"K{i:03d}|{n % 10 * 10}|0|0|ramp|s|why" for i, n in enumerate(numbers, 1)]
    (out / "000_1.txt").write_text("\n".join(lines), encoding="utf-8")
    # the reference no longer holds these cards; the packet still knows their values
    deck, rows, note = card_ratings.collect(out, folder)
    assert (deck, rows, note["shift"]) == ("chulane", [], [0])
    del key["controls"]
    (out / "schluessel.json").write_text(json.dumps(key), encoding="utf-8")
    with pytest.raises(ValueError, match=r"no control value.*make the packets again"):
        card_ratings.collect(out, folder)


def test_task_based_board_and_pool_expose_ranks_and_parts(tmp_path: Path) -> None:
    tam_board = rating_board.board("tam", 6, tmp_path)
    assert tam_board["by_task"] is True
    assert isinstance(tam_board["part_labels"], dict)
    assert set(tam_board["part_labels"]) == set(rating_board.PART_LABELS)
    assert all(len(labels) == 5 for labels in tam_board["part_labels"].values())
    tam_cards = tam_board["cards"]
    assert isinstance(tam_cards, list)
    jace = next(c for c in tam_cards if c["name"] == "The Theorist, Jace Beleren")
    assert (jace["status"], jace["h"], jace["tier"], jace["role"]) == (
        "rated",
        90,
        "S",
        "planeswalker",
    )
    assert (jace["role_rank"], jace["role_total"]) == (1, 319)
    assert len(jace["parts"]) == 5
    # Tied #2 planeswalkers share competition rank 2 and skip to the next rank after the tie group.
    pws = sorted(
        (c for c in tam_cards if c["status"] == "rated" and c["role"] == "planeswalker"),
        key=lambda c: (-int(c["h"]), str(c["name"])),
    )
    second_value = pws[1]["h"]
    tied = [c for c in pws if c["h"] == second_value]
    after = next(c for c in pws if int(c["h"]) < int(second_value))
    assert all(c["role_rank"] == 2 for c in tied)
    assert after["role_rank"] == 2 + len(tied)

    chulane_board = rating_board.board("chulane", 6, tmp_path)
    assert chulane_board["by_task"] is False
    assert chulane_board["part_labels"] == {}
    chulane_rated = [c for c in chulane_board["cards"] if c["status"] == "rated"]  # type: ignore[attr-defined]
    assert all(c["parts"] == [] for c in chulane_rated)

    payload: dict[str, object] = {"cards": [{"oracle_id": jace["oracle_id"]}]}
    rating_board.attach_pool_ratings(payload, [ratings.DECKS["tam"]], players=6)
    enriched = payload["cards"][0]  # type: ignore[index]
    assert enriched["rating_role_rank"] == 1
    assert enriched["rating_role_total"] == 319
    assert len(enriched["rating_parts"]) == 5
    assert enriched["rating_second_role"] == jace["second_role"]


def test_rating_fields_without_reading_clear_task_fields() -> None:
    fields = rating_board.rating_fields(None, False, 6)
    assert (fields["second_role"], fields["parts"], fields["role_rank"], fields["role_total"]) == (
        None,
        [],
        None,
        None,
    )


def test_card_ratings_gate_thresholds_are_unchanged() -> None:
    assert (
        card_ratings.MAX_OFFSET,
        card_ratings.MAX_DISTANCE,
        card_ratings.MAX_FAR_SHARE,
        card_ratings.MIN_RANK_CORRELATION,
        card_ratings.MAX_JOB_FAR_SHARE,
        card_ratings.MIN_JOB_RANK_CORRELATION,
    ) == (2, 10, 0.15, 0.70, 0.25, 0.50)


def _create_minimal_store(db_path: Path, *, owned: int, oracle_id: str, name: str) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS card (
                card_id TEXT PRIMARY KEY,
                oracle_id TEXT,
                oracle_name TEXT,
                color_identity TEXT,
                type_line TEXT,
                mana_cost TEXT,
                oracle_text TEXT,
                commander_legal INTEGER
            );
            CREATE TABLE IF NOT EXISTS inventory (
                card_id TEXT PRIMARY KEY,
                owned_lower_bound INTEGER,
                available_lower_bound INTEGER,
                reserved INTEGER
            );
            DROP VIEW IF EXISTS card_fact;
            CREATE VIEW card_fact AS
                SELECT card_id, oracle_id, oracle_name, color_identity, type_line,
                       mana_cost, oracle_text, commander_legal
                FROM card;
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO card VALUES (?, ?, ?, 'G', 'Creature — Elf', '{G}', '', 1)",
            (f"scryfall:{oracle_id}", oracle_id, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO inventory VALUES (?, ?, ?, 0)",
            (f"scryfall:{oracle_id}", owned, owned),
        )
        conn.commit()


def test_ratings_endpoint_negotiates_gzip_and_caches_with_invalidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rating_board.clear_board_json_cache()
    studio_dir = tmp_path / "studio"
    oracle_id, sample = next(iter(ratings.load("chulane").ratings.items()))
    _create_minimal_store(
        studio_dir / "studio.sqlite3", owned=1, oracle_id=oracle_id, name=sample.name
    )

    calls = 0
    real_board = rating_board.board

    def counted_board(
        deck: str, players: int = ratings.ANCHOR_PLAYERS, folder: str | Path | None = None
    ) -> dict[str, object]:
        nonlocal calls
        calls += 1
        return real_board(deck, players, folder)

    monkeypatch.setattr(rating_board, "board", counted_board)
    client = TestClient(create_app(studio_dir), raise_server_exceptions=False)

    raw_resp = client.get("/api/ratings/chulane?players=6", headers={"Accept-Encoding": "identity"})
    assert raw_resp.status_code == 200
    assert "content-encoding" not in raw_resp.headers
    assert "Accept-Encoding" in raw_resp.headers.get("vary", "")
    assert raw_resp.headers.get("cache-control") == "no-store"
    assert calls == 1
    first_data = raw_resp.json()
    assert first_data["counts"]["owned"] == 1

    # Explicit q=0 forbids gzip and still hits the cache.
    no_gz_resp = client.get(
        "/api/ratings/chulane?players=6", headers={"Accept-Encoding": "gzip;q=0, *;q=1"}
    )
    assert no_gz_resp.status_code == 200
    assert "content-encoding" not in no_gz_resp.headers
    assert calls == 1

    # Gzip request hits the same cached entry and returns valid compressed JSON matching raw.
    gz_resp = client.get("/api/ratings/chulane?players=6", headers={"Accept-Encoding": "gzip"})
    assert gz_resp.status_code == 200
    assert gz_resp.headers.get("content-encoding") == "gzip"
    assert "Accept-Encoding" in gz_resp.headers.get("vary", "")
    assert gz_resp.headers.get("cache-control") == "no-store"
    assert gz_resp.json() == first_data
    assert calls == 1

    # Direct SQLite inventory edit invalidates via file change counter immediately.
    with sqlite3.connect(studio_dir / "studio.sqlite3") as conn:
        conn.execute("UPDATE inventory SET owned_lower_bound = 0, available_lower_bound = 0")
        conn.commit()
    after_db = client.get("/api/ratings/chulane?players=6", headers={"Accept-Encoding": "gzip"})
    assert after_db.status_code == 200
    assert calls == 2
    assert after_db.json()["counts"]["owned"] == 0

    # Mutating non-GET /api/ call bumps mutation_epoch and invalidates even without DB edits.
    client.post("/api/nonexistent-store-mutation", headers={"X-Studio": "1"}, json={})
    after_mut = client.get("/api/ratings/chulane?players=6", headers={"Accept-Encoding": "gzip"})
    assert after_mut.status_code == 200
    assert calls == 3

    # Adding an overlay file under finder_pool_2108 invalidates the cache.
    overlay = studio_dir / "finder_pool_2108"
    overlay.mkdir()
    (overlay / "gesamtauswertung_kartenpool_2108.json").write_text(
        '{"commanders":{}}', encoding="utf-8"
    )
    after_overlay = client.get(
        "/api/ratings/chulane?players=6", headers={"Accept-Encoding": "gzip"}
    )
    assert after_overlay.status_code == 200
    assert calls == 4

    # Corrupting the database must fail closed (503), never serve stale cached data.
    (studio_dir / "studio.sqlite3").write_bytes(b"corrupt db bytes" * 100)
    broken = client.get("/api/ratings/chulane?players=6", headers={"Accept-Encoding": "gzip"})
    assert broken.status_code == 503
    assert calls == 5

    # GZipMiddleware compresses large static assets (>1024 B) when gzip is accepted.
    static_gz = client.get("/ui.js", headers={"Accept-Encoding": "gzip"})
    assert static_gz.status_code == 200
    assert static_gz.headers.get("content-encoding") == "gzip"


def test_ui_en_copy_tightened_without_cliches_or_awkward_literals() -> None:
    static = Path(rating_board.__file__).parent / "static"
    freunde = (static / "freunde.js").read_text(encoding="utf-8")
    assert "nothing else in Studio." in freunde
    assert "nothing else of the Studio" not in freunde
    assert "their own device and sees only their own hand." in freunde
    assert "the own device" not in freunde

    bewertungen = (static / "bewertungen.js").read_text(encoding="utf-8")
    for wanted in (
        "(role-rubric readings)",
        "cards rated,",
        "excluded,",
        "unrated.",
        "Excluded during task screening",
        "Excluded without re-reading",
        '"Unrated"',
        "Body without a role",
    ):
        assert wanted in bewertungen
    for banned in ("rated by task", "sorted out", "not rated yet", "Body without a job"):
        assert banned not in bewertungen

    assert "Search or add a card" in (static / "index.html").read_text(encoding="utf-8")
    assert "Not in deck" in (static / "index.html").read_text(encoding="utf-8")
    assert "Open in builder" in (static / "tisch.html").read_text(encoding="utf-8")
    assert "Draw opening hand" in (static / "tisch.html").read_text(encoding="utf-8")
    assert "Skip to tier list" in (static / "bewertungen.html").read_text(encoding="utf-8")
    assert "function displayDeckNote(" in (static / "ui.js").read_text(encoding="utf-8")
