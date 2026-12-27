"""The mapping report of an empty store states an unknown share instead of dividing by zero."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from commander_lab.studio import repo_import

ROOT = Path(__file__).resolve().parents[2]


def test_empty_corpus_reports_an_unknown_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = importlib.util.spec_from_file_location(
        "map_corpus_under_test", ROOT / "scripts/map_corpus_oracle_ids.py"
    )
    assert spec and spec.loader
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    empty = dict.fromkeys(
        ("names_to_map", "mapped_exact", "mapped_front_face", "unresolved_names"), 0
    )
    result = empty | {"rows_with_oracle_id": 0, "rows_total": 0, "unresolved": []}
    monkeypatch.setattr(repo_import, "map_corpus_oracle_ids", lambda _db: result)
    store = tmp_path / "studio.sqlite3"
    store.touch()
    monkeypatch.setattr(sys, "argv", ["map_corpus_oracle_ids.py", "--db", str(store)])
    assert tool.main() == 0
    assert "0 of 0 (unknown)" in capsys.readouterr().out
