from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from commander_lab.models import CommanderConfiguration, Deck, DeckEntry, DeckZone
from commander_lab.storage import compute_data_snapshot_hash, compute_deck_hash


def test_deck_hash_ignores_entry_order_and_grouping() -> None:
    common = {
        "deck_id": "x",
        "name": "x",
        "commander": CommanderConfiguration(commanders=("Korvold, Fae-Cursed King",)),
    }
    deck_a = Deck(
        **common,
        cards=[
            DeckEntry(oracle_name="Korvold, Fae-Cursed King", zone=DeckZone.COMMANDER),
            DeckEntry(oracle_name="Forest", quantity=98),
            DeckEntry(oracle_name="Sol Ring"),
        ],
    )
    deck_b = Deck(
        **common,
        cards=[
            DeckEntry(oracle_name="Sol Ring"),
            DeckEntry(oracle_name="Forest", quantity=40),
            DeckEntry(oracle_name="Korvold, Fae-Cursed King", zone=DeckZone.COMMANDER),
            DeckEntry(oracle_name="Forest", quantity=58),
        ],
    )
    assert compute_deck_hash(deck_a) == compute_deck_hash(deck_b)


def test_data_snapshot_hash_changes_with_file_content(tmp_path: Path) -> None:
    path = tmp_path / "data.txt"
    path.write_text("a", encoding="utf-8")
    first = compute_data_snapshot_hash([path], root=tmp_path)
    path.write_text("b", encoding="utf-8")
    second = compute_data_snapshot_hash([path], root=tmp_path)
    assert first != second


# scripts/regenerate_hash_manifests.py takes no options: --help explains and writes nothing. The
# tests run a copy inside a scratch tree, so a regression could never rewrite the sealed manifests.
_REGENERATE = Path(__file__).resolve().parents[2] / "scripts" / "regenerate_hash_manifests.py"


def _run_regenerate(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / _REGENERATE.name).write_bytes(_REGENERATE.read_bytes())
    (tmp_path / "qualification").mkdir()
    (tmp_path / "qualification" / "record.json").write_text("{}", encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(scripts / _REGENERATE.name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_regenerate_manifests_help_prints_the_explanation_and_writes_nothing(
    tmp_path: Path,
) -> None:
    proc = _run_regenerate(tmp_path, "--help")
    assert proc.returncode == 0
    assert "Regenerate the qualification hash manifests" in proc.stdout
    assert not (tmp_path / "qualification" / "SHA256SUMS").exists()


def test_regenerate_manifests_refuses_an_unknown_argument_without_writing(tmp_path: Path) -> None:
    proc = _run_regenerate(tmp_path, "--surprise")
    assert proc.returncode == 2
    assert not (tmp_path / "qualification" / "SHA256SUMS").exists()


def test_regenerate_manifests_without_arguments_still_regenerates(tmp_path: Path) -> None:
    """Control: the scratch copy does write when asked (it stops at the missing root inputs)."""
    proc = _run_regenerate(tmp_path)
    assert proc.returncode == 1
    assert (tmp_path / "qualification" / "SHA256SUMS").exists()
