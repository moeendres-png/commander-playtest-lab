"""Import measurement: infrastructure failures are not deck failures, and every unknown card of a
deck is named, not only the first one the importer reports."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "measure_precon_imports", ROOT / "scripts/measure_precon_imports.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _deck() -> dict[str, Any]:
    return {
        "commander": {"commanders": ["Missy"]},
        "cards": [
            {"oracle_name": "Sol Ring", "quantity": 1},
            {"oracle_name": "Psychic Paper", "quantity": 1},
            {"oracle_name": "Cybership", "quantity": 1},
        ],
    }


def _importer(unknown: set[str]):
    def try_import(deck: dict[str, Any]) -> tuple[str, str]:
        names = [c["oracle_name"] for c in deck["cards"]] + deck["commander"]["commanders"]
        for name in names:
            if name in unknown:
                return (
                    "FAILED",
                    f"X: bridge message 3 failed: deck_import_failed: UNKNOWN_CARD_NAME: {name}",
                )
        return "OK", ""

    return try_import


def test_only_an_importer_rejection_is_a_deck_failure() -> None:
    module = _module()
    rejection = "RulesEngineProtocolError: bridge message 3 failed: deck_import_failed: UNKNOWN_CARD_NAME: Missy"
    assert module.classify_error(rejection) == "FAILED"
    assert (
        module.classify_error("RulesEngineTimeout: no response in 300s") == "INFRASTRUCTURE_ERROR"
    )
    assert module.classify_error("BrokenPipeError: [Errno 32]") == "INFRASTRUCTURE_ERROR"


def test_enumeration_names_every_unknown_card_with_its_role_and_keeps_the_deck() -> None:
    module = _module()
    deck = _deck()
    original = copy.deepcopy(deck)
    report = module.enumerate_missing(deck, _importer({"Missy", "Psychic Paper", "Cybership"}))
    assert report["final_status"] == "OK_AFTER_REPLACEMENT"
    assert {(m["card"], m["role"]) for m in report["missing_cards"]} == {
        ("Missy", "commander"),
        ("Psychic Paper", "mainboard"),
        ("Cybership", "mainboard"),
    }
    assert deck == original


def test_enumeration_of_a_deck_without_unknown_cards_reports_none() -> None:
    report = _module().enumerate_missing(_deck(), _importer(set()))
    assert report == {"missing_cards": [], "final_status": "OK_AFTER_REPLACEMENT"}


def test_enumeration_stops_on_another_error_and_on_a_card_it_cannot_replace() -> None:
    module = _module()
    other = module.enumerate_missing(
        _deck(), lambda d: ("FAILED", "X: deck_import_failed: DECK_SIZE")
    )
    assert other["final_status"].startswith("OTHER_ERROR")
    phantom = module.enumerate_missing(
        _deck(), lambda d: ("FAILED", "X: deck_import_failed: UNKNOWN_CARD_NAME: Not In Deck")
    )
    assert phantom["final_status"] == "NOT_REPLACEABLE: Not In Deck"


def test_a_color_identity_error_after_replacements_means_every_name_was_found() -> None:
    module = _module()

    def try_import(deck: dict[str, Any]) -> tuple[str, str]:
        names = [c["oracle_name"] for c in deck["cards"]]
        if "Cybership" in names:
            return "FAILED", "X: deck_import_failed: UNKNOWN_CARD_NAME: Cybership"
        return (
            "FAILED",
            "X: deck_import_failed: COMMANDER_VALIDATION_FAILED: Invalid color identity",
        )

    report = module.enumerate_missing(_deck(), try_import)
    assert report["final_status"] == "ALL_NAMES_FOUND"
    assert [m["card"] for m in report["missing_cards"]] == ["Cybership"]
    # Without a replacement the same error is a different problem, not an enumeration result.
    untouched = module.enumerate_missing(
        _deck(), lambda d: ("FAILED", "X: deck_import_failed: COMMANDER_VALIDATION_FAILED: x")
    )
    assert untouched["final_status"].startswith("OTHER_ERROR")


def test_the_importer_names_the_bridge_lane_it_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _module()
    started: list[tuple[str, ...]] = []

    class _Stop(Exception):
        pass

    def adapter(_backend: Any, command: tuple[str, ...], **_options: Any) -> None:
        started.append(command)
        raise _Stop

    monkeypatch.setattr(module, "ExternalRulesAdapter", adapter)
    monkeypatch.setattr(
        sys,
        "argv",
        ["measure", "--jar", "b.jar", "--workdir", str(tmp_path), "--out", str(tmp_path / "o")],
    )
    with pytest.raises(_Stop):
        module.main()
    assert started[0][-1] == "legacy-jsonl"


def test_the_report_names_the_jar_and_deck_folder_without_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _module()
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"synthetic jar bytes")
    decks = tmp_path / "decks"
    decks.mkdir()
    (decks / "broken.json").write_text("{}", encoding="utf-8")

    class _Adapter:
        def probe(self) -> Any:
            return SimpleNamespace(
                backend_version="x", availability=module.RulesEngineAvailability.AVAILABLE
            )

        def close(self) -> None:
            pass

    monkeypatch.setattr(module, "ExternalRulesAdapter", lambda *_a, **_k: _Adapter())
    out = tmp_path / "report.json"
    argv = ["measure", "--jar", str(jar), "--workdir", str(tmp_path), "--out", str(out)]
    monkeypatch.setattr(sys, "argv", [*argv, "--deck-dir", str(decks)])
    module.main()
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["jar"] == "bridge.jar"
    assert report["deck_dir"] == "decks"
