"""Deck-readiness checks against the repo's card data (#834).

Uses repo data only (``data/cards/xmage_card_facts.json`` and
``data/cards/pilot_card_knowledge.json``), never ``data/collections/**``.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

from commander_lab.deck_readiness import (
    CardReadinessStatus,
    _cached_facts_index,
    check_deck,
)
from commander_lab.models import RulesDeckInput

ROOT = Path(__file__).resolve().parents[2]
_FACTS = json.loads((ROOT / "data/cards/xmage_card_facts.json").read_text(encoding="utf-8"))
_PILOT_CARDS = json.loads(
    (ROOT / "data/cards/pilot_card_knowledge.json").read_text(encoding="utf-8")
)["cards"]


def _known_names() -> list[str]:
    """Card names present in both card-data files (repo data only)."""
    return sorted(set(_FACTS["cards"]) & set(_PILOT_CARDS))


def _deck(names: list[str], deck_id: str = "readiness-test") -> RulesDeckInput:
    commander, *rest = names
    return RulesDeckInput(
        deck_id=deck_id,
        name=deck_id,
        commander_names=(commander,),
        mainboard=tuple((rest * 100)[:99]),
    )


def _write_deck_file(tmp_path: Path, names: list[str], deck_id: str) -> Path:
    payload = {
        "deck_id": deck_id,
        "name": deck_id,
        "commander": names[0],
        "cards": [{"oracle_name": name, "zone": "main", "quantity": 1} for name in names[1:100]]
        + [{"oracle_name": names[0], "zone": "commander", "quantity": 1}],
    }
    path = tmp_path / f"{deck_id}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _cli_script(name: str):  # type: ignore[no-untyped-def]
    path = ROOT / f"scripts/{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_deck_of_known_cards_is_ready() -> None:
    report = check_deck(_deck(_known_names()[:100]))
    assert report.ready is True
    assert report.counts[CardReadinessStatus.OK] == 100
    assert all(card.status is CardReadinessStatus.OK for card in report.cards)


def test_invented_card_is_no_card_facts() -> None:
    deck = _deck(["Invented Card Name Qzx 999", *_known_names()[1:100]])
    report = check_deck(deck)
    assert report.ready is False
    assert report.cards[0].name == "Invented Card Name Qzx 999"
    assert report.cards[0].status is CardReadinessStatus.NO_CARD_FACTS
    assert report.counts[CardReadinessStatus.NO_CARD_FACTS] == 1


def test_missing_in_xmage_is_reported(tmp_path: Path) -> None:
    # The live engine may know every card (the repo facts then list none as missing), so
    # the missing entry comes from a facts file written here.
    missing_name = "Card The Engine Does Not Implement"
    facts_path = tmp_path / "xmage_card_facts.json"
    facts_path.write_text(
        json.dumps({**_FACTS, "missing": [missing_name]}, ensure_ascii=False), encoding="utf-8"
    )
    deck = _deck([missing_name, *_known_names()[1:100]])
    report = check_deck(deck, facts_path=facts_path)
    assert report.ready is False
    assert report.cards[0].status is CardReadinessStatus.KNOWN_MISSING_IN_XMAGE
    assert report.counts[CardReadinessStatus.KNOWN_MISSING_IN_XMAGE] == 1


def test_double_faced_card_resolves_by_front_face() -> None:
    double_faced = next(name for name in _FACTS["cards"] if " // " in name and name in _PILOT_CARDS)
    deck = _deck([double_faced, *_known_names()[1:100]])
    report = check_deck(deck)
    assert report.cards[0].status is CardReadinessStatus.OK

    front_only = double_faced.split(" // ")[0]
    front_deck = _deck([front_only, *_known_names()[1:100]])
    front_report = check_deck(front_deck)
    assert front_report.cards[0].status is CardReadinessStatus.OK


def test_cli_exit_code_1_for_not_ready_deck(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = _cli_script("deck_readiness")
    deck_file = _write_deck_file(
        tmp_path, ["Invented Card Name Qzx 999", *_known_names()[1:100]], "not-ready"
    )
    assert cli.main(["--deck", str(deck_file)]) == 1
    out = capsys.readouterr().out
    assert "NOT READY" in out
    assert "NO_CARD_FACTS" in out
    assert "export_xmage_card_facts.py" in out


def test_cli_exit_code_0_and_json_for_ready_deck(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = _cli_script("deck_readiness")
    deck_file = _write_deck_file(tmp_path, _known_names()[:100], "ready")
    assert cli.main(["--deck", str(deck_file)]) == 0
    assert "READY" in capsys.readouterr().out
    assert cli.main(["--deck", str(deck_file), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is True
    assert payload["decks"][0]["counts"]["OK"] == 100
    assert payload["decks"][0]["cards"][0]["status"] == "OK"


def test_comparison_require_ready_refuses_not_ready_deck(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = _cli_script("run_full_game_deck_comparison")
    ready_file = _write_deck_file(tmp_path, _known_names()[:100], "ready")
    not_ready_file = _write_deck_file(
        tmp_path, ["Invented Card Name Qzx 999", *_known_names()[1:100]], "not-ready"
    )
    code = cli.main(
        [
            "--baseline",
            str(ready_file),
            "--variant",
            str(ready_file),
            "--opponent",
            str(not_ready_file),
            "--seeds",
            "1",
            "--out",
            str(tmp_path / "out"),
            "--require-ready",
        ]
    )
    assert code == 1
    assert "--require-ready" in capsys.readouterr().err


def test_comparison_require_ready_passes_ready_decks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = _cli_script("run_full_game_deck_comparison")
    ready_file = _write_deck_file(tmp_path, _known_names()[:100], "ready")
    opponent_file = _write_deck_file(tmp_path, _known_names()[50:150], "ready-opponent")
    code = cli.main(
        [
            "--baseline",
            str(ready_file),
            "--variant",
            str(ready_file),
            "--opponent",
            str(opponent_file),
            "--seeds",
            "1",
            "--out",
            str(tmp_path / "out"),
            "--require-ready",
            "--plan-only",
        ]
    )
    assert code == 0
    assert "is READY" in capsys.readouterr().out


def test_large_facts_index_is_cached_and_small_files_are_never_stale(tmp_path: Path) -> None:
    _cached_facts_index.cache_clear()
    deck = _deck(_known_names()[:100])
    first = check_deck(deck)
    after_first = _cached_facts_index.cache_info()
    second = check_deck(deck)
    after_second = _cached_facts_index.cache_info()
    assert first == second
    assert after_first.misses == 1
    assert after_second.hits == after_first.hits + 1

    # Small fixture overwritten in place with identical byte length and identical mtime_ns.
    small = tmp_path / "small_facts.json"
    card_a = _known_names()[0]
    card_b = _known_names()[1]
    base_payload = {
        "schema_version": _FACTS["schema_version"],
        "cards": {card_a: _FACTS["cards"][card_a]},
    }
    alt_payload = {
        "schema_version": _FACTS["schema_version"],
        "cards": {card_b: _FACTS["cards"][card_b]},
    }
    raw_a = json.dumps(base_payload, ensure_ascii=False)
    raw_b = json.dumps(alt_payload, ensure_ascii=False)
    if len(raw_a.encode("utf-8")) < len(raw_b.encode("utf-8")):
        raw_a += " " * (len(raw_b.encode("utf-8")) - len(raw_a.encode("utf-8")))
    elif len(raw_b.encode("utf-8")) < len(raw_a.encode("utf-8")):
        raw_b += " " * (len(raw_a.encode("utf-8")) - len(raw_b.encode("utf-8")))
    assert len(raw_a.encode("utf-8")) == len(raw_b.encode("utf-8"))

    small.write_text(raw_a, encoding="utf-8")
    fixed_ns = small.stat().st_mtime_ns
    os.utime(small, ns=(fixed_ns, fixed_ns))
    probe_deck = _deck([card_a, *_known_names()[2:101]])
    assert check_deck(probe_deck, facts_path=small).cards[0].status is CardReadinessStatus.OK

    small.write_text(raw_b, encoding="utf-8")
    os.utime(small, ns=(fixed_ns, fixed_ns))
    assert (
        check_deck(probe_deck, facts_path=small).cards[0].status
        is CardReadinessStatus.NO_CARD_FACTS
    )

    with pytest.raises(FileNotFoundError):
        check_deck(probe_deck, facts_path=tmp_path / "does_not_exist.json")

    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(json.dumps({"schema_version": "wrong", "cards": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported card facts schema"):
        check_deck(probe_deck, facts_path=bad_schema)

    invalid_json = tmp_path / "invalid.json"
    invalid_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        check_deck(probe_deck, facts_path=invalid_json)

    # Exact 262_144-byte boundary caches and symlink retarget invalidates immediately.
    _cached_facts_index.cache_clear()
    large_a = tmp_path / "large_a.json"
    large_b = tmp_path / "large_b.json"
    for path, raw in ((large_a, raw_a), (large_b, raw_b)):
        pad_len = 262_144 - len(raw.encode("utf-8"))
        assert pad_len > 0
        path.write_text(raw + (" " * pad_len), encoding="utf-8")
        assert path.stat().st_size == 262_144
    link = tmp_path / "facts_link.json"
    link.symlink_to(large_a)
    assert check_deck(probe_deck, facts_path=link).cards[0].status is CardReadinessStatus.OK
    misses_after_a = _cached_facts_index.cache_info().misses
    assert misses_after_a == 1
    assert check_deck(probe_deck, facts_path=link).cards[0].status is CardReadinessStatus.OK
    assert _cached_facts_index.cache_info().hits == 1
    link.unlink()
    link.symlink_to(large_b)
    assert (
        check_deck(probe_deck, facts_path=link).cards[0].status is CardReadinessStatus.NO_CARD_FACTS
    )
    assert _cached_facts_index.cache_info().misses == 2
