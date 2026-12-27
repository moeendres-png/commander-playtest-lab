"""Unit tests for TopDeck tournament collector (#1205)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from scripts.collect_topdeck_decks import (
    DEFAULT_107_COMMANDERS,
    export_results,
    extract_cards_from_section,
    neutral_player_labels,
    parse_decklist_text,
    process_tournaments,
    to_safe_slug,
)
from scripts.compute_topdeck_conversion import deck_files


def test_to_safe_slug() -> None:
    assert to_safe_slug("Korvold, Fae-Cursed King") == "korvold_fae-cursed_king"
    assert to_safe_slug("The Gitrog Monster") == "the_gitrog_monster"
    assert to_safe_slug("Kykar, Wind's Fury") == "kykar_winds_fury"
    assert (
        to_safe_slug("Brigid, Clachan's Heart // Brigid, Doun's Mind")
        == "brigid_clachans_heart_brigid_douns_mind"
    )


def test_extract_cards_from_section() -> None:
    # Dict format with nested count
    dict_nested = {
        "Sol Ring": {"id": "123", "count": 1},
        "Forest": {"id": "456", "count": 3},
    }
    extracted = extract_cards_from_section(dict_nested)
    assert extracted == [("Sol Ring", 1), ("Forest", 3)]

    # Dict format with int
    dict_simple = {"Swords to Plowshares": 1}
    assert extract_cards_from_section(dict_simple) == [("Swords to Plowshares", 1)]

    # List format
    list_format = [{"name": "Birds of Paradise", "count": 1}]
    assert extract_cards_from_section(list_format) == [("Birds of Paradise", 1)]


def test_parse_decklist_text() -> None:
    sample_text = """
    ~~Commanders~~
    1 The Gitrog Monster

    ~~Mainboard~~
    1 Sol Ring
    1 Command Tower
    2 Swamp
    """
    cmd, mb = parse_decklist_text(sample_text)
    assert cmd == [("The Gitrog Monster", 1)]
    assert mb == [("Sol Ring", 1), ("Command Tower", 1), ("Swamp", 2)]


def test_process_tournaments_and_completeness(tmp_path: Path) -> None:
    mock_tournaments = [
        {
            "TID": "tourney_1",
            "tournamentName": "Spring Invitational",
            "startDate": 1780000000,
            "standings": [
                {
                    "name": "Alice",
                    "leader": "The Gitrog Monster",
                    "wins": 3,
                    "draws": 0,
                    "losses": 1,
                    "deckObj": {
                        "Commanders": {"The Gitrog Monster": {"count": 1}},
                        # 99 mainboard cards
                        "Mainboard": {f"Card {i}": {"count": 1} for i in range(1, 100)},
                    },
                },
                {
                    "name": "Bob",
                    "leader": "The Gitrog Monster",
                    "wins": 1,
                    "draws": 0,
                    "losses": 2,
                    "deckObj": {
                        "Commanders": {"The Gitrog Monster": {"count": 1}},
                        # Only 50 cards (incomplete)
                        "Mainboard": {f"Card {i}": {"count": 1} for i in range(1, 51)},
                    },
                },
                {
                    "name": "Charlie",
                    "leader": "Unknown Commander XYZ",
                    "wins": 0,
                    "draws": 0,
                    "losses": 3,
                },
            ],
        },
        # Duplicate tournament with same TID
        {
            "TID": "tourney_1",
            "tournamentName": "Spring Invitational",
            "startDate": 1780000000,
            "standings": [],
        },
    ]

    stats, decks = process_tournaments(mock_tournaments, DEFAULT_107_COMMANDERS)

    assert stats["unique_tournaments"] == 1
    assert stats["standings_total_90d"] == 3
    assert stats["standings_with_leader_90d"] == 3
    assert stats["presence_counts"]["The Gitrog Monster"] == 2
    assert stats["presence_counts"]["Korvold, Fae-Cursed King"] == 0

    gitrog_decks = decks["The Gitrog Monster"]
    assert len(gitrog_decks) == 2
    complete = [d for d in gitrog_decks if d.is_complete]
    incomplete = [d for d in gitrog_decks if not d.is_complete]
    assert len(complete) == 1
    assert len(incomplete) == 1

    # Verify export
    out_dir = tmp_path / "topdeck_out"
    summary = export_results(stats, decks, out_dir, DEFAULT_107_COMMANDERS)

    assert summary["exported_commanders_count"] == 1
    assert summary["total_exported_decks"] == 1
    assert summary["total_incomplete_decks"] == 1

    presence_file = out_dir / "topdeck_commander_presence.csv"
    assert presence_file.is_file()
    with presence_file.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = {r["commander_name"]: int(r["topdeck_entries_90d"]) for r in reader}
        assert rows["The Gitrog Monster"] == 2
        assert rows["Korvold, Fae-Cursed King"] == 0

    deck_file = out_dir / "topdeck_the_gitrog_monster_decks.csv"
    assert deck_file.is_file()
    with deck_file.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        # 1 commander + 99 mainboard = 100 rows
        assert len(rows) == 100
        assert rows[0]["section"] == "commander"
        assert rows[0]["card_name"] == "The Gitrog Monster"
        assert rows[1]["section"] == "main"
        assert rows[0]["player"] == "Liste 1"
        assert rows[0]["wins"] == "3"
        assert "top_cut" in rows[0]
        assert "wins_bracket" in rows[0]
        assert "losses_bracket" in rows[0]

    readme_file = out_dir / "README.md"
    assert readme_file.is_file()
    readme_text = readme_file.read_text(encoding="utf-8")
    assert "Data provided by TopDeck.gg (https://topdeck.gg)" in readme_text
    assert "The Gitrog Monster" in readme_text


def test_neutral_player_labels() -> None:
    labels = neutral_player_labels(
        ["Max Mustermann", "Maria Muster", "Max Mustermann", "Paul Meyer"]
    )
    # First-appearance order per file; repeats keep their label; no part of
    # any name (not even initials) leaks into a label (#1263).
    assert labels == {
        "Max Mustermann": "Liste 1",
        "Maria Muster": "Liste 2",
        "Paul Meyer": "Liste 3",
    }
    assert neutral_player_labels([]) == {}


def _complete_deck(player: str) -> dict[str, object]:
    return {
        "name": player,
        "leader": "The Gitrog Monster",
        "wins": 3,
        "draws": 0,
        "losses": 1,
        "deckObj": {
            "Commanders": {"The Gitrog Monster": {"count": 1}},
            "Mainboard": {f"Card {i}": {"count": 1} for i in range(1, 100)},
        },
    }


def test_export_fixture_two_players_only_liste_labels(tmp_path: Path) -> None:
    # Issue #1263, task 2: a fixture with two names yields only "Liste 1"
    # and "Liste 2". Both names share the same initials on purpose, so an
    # initials-based label would collide; neutral labels must not.
    mock_tournaments = [
        {
            "TID": "tourney_anon",
            "tournamentName": "Anon Cup",
            "startDate": 1780000000,
            "standings": [_complete_deck("Ann Alpha"), _complete_deck("Aaron Albers")],
        }
    ]
    stats, decks = process_tournaments(mock_tournaments, DEFAULT_107_COMMANDERS)
    out_dir = tmp_path / "topdeck_out"
    export_results(stats, decks, out_dir, DEFAULT_107_COMMANDERS)

    deck_file = out_dir / "topdeck_the_gitrog_monster_decks.csv"
    text = deck_file.read_text(encoding="utf-8")
    assert "Ann Alpha" not in text
    assert "Aaron Albers" not in text
    assert "A A" not in text
    with deck_file.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 200
    assert {r["player"] for r in rows[:100]} == {"Liste 1"}
    assert {r["player"] for r in rows[100:]} == {"Liste 2"}


def test_export_same_player_keeps_label_across_tournaments(tmp_path: Path) -> None:
    # Issue #1263, task 1: the same player in several tournaments of one
    # export file keeps the same number.
    mock_tournaments = [
        {
            "TID": "tourney_a",
            "tournamentName": "Cup A",
            "startDate": 1780000000,
            "standings": [_complete_deck("Ann Alpha"), _complete_deck("Bob Beta")],
        },
        {
            "TID": "tourney_b",
            "tournamentName": "Cup B",
            "startDate": 1780100000,
            "standings": [_complete_deck("Ann Alpha")],
        },
    ]
    stats, decks = process_tournaments(mock_tournaments, DEFAULT_107_COMMANDERS)
    out_dir = tmp_path / "topdeck_out"
    export_results(stats, decks, out_dir, DEFAULT_107_COMMANDERS)

    deck_file = out_dir / "topdeck_the_gitrog_monster_decks.csv"
    with deck_file.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 300
    assert {r["player"] for r in rows[:100]} == {"Liste 1"}
    assert {r["player"] for r in rows[100:200]} == {"Liste 2"}
    assert {r["player"] for r in rows[200:]} == {"Liste 1"}


def test_committed_topdeck_deck_csvs_use_neutral_player_labels() -> None:
    # Issue #1263, task 3 (guard): every committed tournament deck CSV
    # carries only neutral "Liste N" labels in its player column.
    files = sorted(Path("data/research").rglob("topdeck_*_decks.csv"))
    assert files, "expected committed topdeck deck CSVs under data/research"
    label_re = re.compile(r"^Liste \d+$")
    for path in files:
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            assert reader.fieldnames is not None and "player" in reader.fieldnames, (
                f"{path} has no player column"
            )
            rows = list(reader)
        assert rows, f"{path} has no data rows"
        for row in rows:
            value = row["player"] or ""
            assert label_re.match(value), (
                f"{path}: player cell {value!r} is not a neutral 'Liste N' label"
            )


def test_get_api_key(monkeypatch) -> None:
    import pytest
    from scripts.collect_topdeck_decks import get_api_key

    monkeypatch.setenv("TOPDECK_API_KEY", "test-key-12345")
    assert get_api_key() == "test-key-12345"

    monkeypatch.delenv("TOPDECK_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TOPDECK_API_KEY environment variable"):
        get_api_key()


def test_split_commander_parts_assign_commander_wide_liste_labels(tmp_path: Path) -> None:
    # Issue #1309, item 9: split files (_decks_1.csv, _decks_2.csv) must keep
    # one commander-wide Liste N sequence so part 2 never restarts at Liste 1.
    mock_tournaments = [
        {
            "TID": "t1",
            "tournamentName": "Split Cup",
            "startDate": 1780000000,
            "standings": [
                _complete_deck("Alice"),
                _complete_deck("Bob"),
                _complete_deck("Carol"),
                _complete_deck("Alice"),
            ],
        }
    ]
    stats, decks = process_tournaments(mock_tournaments, DEFAULT_107_COMMANDERS)
    out_dir = tmp_path / "split_out"
    summary = export_results(
        stats,
        decks,
        out_dir,
        DEFAULT_107_COMMANDERS,
        max_decks_per_file=2,
    )
    assert summary["exported_files"] == [
        "topdeck_commander_presence.csv",
        "topdeck_the_gitrog_monster_decks_1.csv",
        "topdeck_the_gitrog_monster_decks_2.csv",
    ]
    part1 = list(csv.DictReader((out_dir / "topdeck_the_gitrog_monster_decks_1.csv").open()))
    part2 = list(csv.DictReader((out_dir / "topdeck_the_gitrog_monster_decks_2.csv").open()))
    assert [r["player"] for r in part1[::100]] == ["Liste 1", "Liste 2"]
    assert [r["player"] for r in part2[::100]] == ["Liste 3", "Liste 1"]


def test_live_fetch_is_refused_without_an_api_key_and_makes_no_request(
    monkeypatch, tmp_path: Path
) -> None:
    import pytest
    from scripts import collect_topdeck_decks as collector

    calls: list[object] = []

    def no_network(*args: object, **kwargs: object) -> None:
        calls.append(args)
        raise AssertionError("no request expected")

    monkeypatch.setattr(collector.urllib.request, "urlopen", no_network)
    with pytest.raises(RuntimeError, match="#1557"):
        collector.fetch_slice(
            0,
            86400,
            api_key="  ",
            user_agent=collector.DEFAULT_USER_AGENT,
            cache_path=tmp_path / "slice.json",
            delay=0.0,
        )
    assert calls == []


def test_a_cached_slice_still_loads_without_a_key(tmp_path: Path) -> None:
    from scripts import collect_topdeck_decks as collector

    cache = tmp_path / "slice.json"
    cache.write_text("[]", encoding="utf-8")
    assert (
        collector.fetch_slice(
            0, 86400, api_key="", user_agent=collector.DEFAULT_USER_AGENT, cache_path=cache
        )
        == []
    )


def test_default_user_agent_is_generic() -> None:
    from scripts import collect_topdeck_decks as collector

    agent = collector.DEFAULT_USER_AGENT.lower()
    for token in ("mozilla", "chrome", "safari", "http", "@", "commander", "moeendres"):
        assert token not in agent


def test_partner_pairs_are_counted_and_unsplittable_leaders_are_unknown(tmp_path: Path) -> None:
    pair = ("Ishai, Ojutai Dragonspeaker", "Rograkh, Son of Rohgahh")
    deck = {
        "Commanders": {name: {"count": 1} for name in reversed(pair)},
        "Mainboard": {f"Card {i}": {"count": 1} for i in range(98)},
    }
    standings = [
        {"name": "a", "leader": " / ".join(pair), "deckObj": deck},
        {"name": "b", "leader": "Koma, Cosmos Serpent & Someone"},
    ]
    tournaments = [{"TID": "t", "startDate": 1780000000, "standings": standings}]
    stats, decks = process_tournaments(tournaments, DEFAULT_107_COMMANDERS)
    for name in pair:
        assert stats["presence_counts"][name] == 1
        assert decks[name][0].is_complete
        assert decks[name][0].commanders[0][0] == name
    export_results(stats, decks, tmp_path, DEFAULT_107_COMMANDERS)
    with (tmp_path / "topdeck_commander_presence.csv").open(encoding="utf-8") as handle:
        rows = {r["commander_name"]: r["topdeck_entries_90d"] for r in csv.DictReader(handle)}
    assert rows[pair[0]] == "1"
    assert rows["Koma, Cosmos Serpent"] == ""
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "Gemini" not in readme
    assert "2026-05-28 bis 2026-05-28" in readme


def test_split_deck_files_are_found_and_pooled(tmp_path: Path) -> None:
    for name in ("topdeck_x_decks_1.csv", "topdeck_x_decks_2.csv", "topdeck_x_decks.csv"):
        (tmp_path / name).write_text("", encoding="utf-8")
    (tmp_path / "topdeck_card_conversions.csv").write_text("", encoding="utf-8")
    found = [p.name for p in deck_files(tmp_path, "topdeck_*_decks")]
    assert found == ["topdeck_x_decks.csv", "topdeck_x_decks_1.csv", "topdeck_x_decks_2.csv"]
    assert [p.name for p in deck_files(tmp_path, "topdeck_x_decks")] == found
