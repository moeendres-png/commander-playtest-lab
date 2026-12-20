"""Importer for the private provisional working judgments (#2108); synthetic rows only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.analysis import provisional_ratings_import_2108 as importer

from commander_lab.studio import provisional_ratings

OIDS = [f"30000000-0000-4000-8000-{n:012d}" for n in range(1, 8)]
SCALING = {
    "anchor_players": 6,
    "direction": "negative",
    "mechanism": "indirect",
    "deltas": {"4": 5, "5": 5, "6": 0, "7": -5, "8": -10},
    "note": "Synthetic.",
}


def _in(oid: str, commander: str = "chulane", **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "alias_id": "A-0001",
        "h_base": 70,
        "status": "ok",
        "player_scaling": None,
        "role": "ramp",
        "reason": "Synthetic reason.",
        "limit": None,
        "commander": commander,
        "oracle_id": oid,
        "name": "Synthetic Card",
        "basis": "synthetic",
    }
    row.update(over)
    return row


def _run(
    tmp_path: Path, rows: list[dict[str, object]], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    source = tmp_path / "private" / "working.jsonl"
    source.parent.mkdir(exist_ok=True)
    source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    code = importer.main(
        [
            "--input",
            str(source),
            "--data-folder",
            str(tmp_path / "data"),
            "--repo-root",
            str(tmp_path / "repo"),
        ]
    )
    return code, capsys.readouterr().out


def test_import_writes_both_decks_and_prints_only_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        _in(OIDS[0], name="Secret Card Name", player_scaling=SCALING),
        _in(OIDS[1], "tam", h_base=45),
        _in(OIDS[2], "tam", h_base=95),
    ]
    code, out = _run(tmp_path, rows, capsys)
    assert code == 0
    assert "chulane=1" in out and "tam=2" in out
    assert "Secret Card Name" not in out
    assert OIDS[0] not in out
    data = tmp_path / "data"
    chulane = provisional_ratings.load_provisional_ratings(
        data, "chulane", repo_root=tmp_path / "repo"
    )
    tam = provisional_ratings.load_provisional_ratings(data, "tam", repo_root=tmp_path / "repo")
    assert chulane is not None and sorted(chulane) == [OIDS[0]]
    assert tam is not None and sorted(tam) == [OIDS[1], OIDS[2]]
    scaling = chulane[OIDS[0]]["player_scaling"]
    assert isinstance(scaling, dict) and scaling["confidence"] == "working_single"
    assert "alias_id" not in chulane[OIDS[0]]


def test_land_and_hold_rows_are_counted_not_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        _in(OIDS[0]),
        _in(OIDS[1], land=True),
        _in(OIDS[2], type_line="Land — Forest"),
        _in(OIDS[3], type_line="Creature // Land", h_base=60),
        _in(OIDS[4], status="hold", h_base=None),
    ]
    code, out = _run(tmp_path, rows, capsys)
    assert code == 0
    assert "dropped_land=2" in out and "dropped_hold=1" in out
    loaded = provisional_ratings.load_provisional_ratings(
        tmp_path / "data", "chulane", repo_root=tmp_path / "repo"
    )
    assert loaded is not None and sorted(loaded) == [OIDS[0], OIDS[3]]


@pytest.mark.parametrize(
    "bad",
    [
        _in(OIDS[0], h_base=73),
        _in(OIDS[0], h_base="80"),
        _in(OIDS[0], status="reviewed"),
        _in(OIDS[0], commander="rogshai"),
        _in(OIDS[0], oracle_id="not-a-uuid"),
        _in(OIDS[0], bracket=3),
        _in(OIDS[0], price_eur=1.5),
        _in(
            OIDS[0], player_scaling={**SCALING, "deltas": {"4": 5, "5": 5, "6": 5, "7": 0, "8": 0}}
        ),
    ],
)
def test_any_invalid_row_exits_nonzero_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: dict[str, object]
) -> None:
    code, out = _run(tmp_path, [_in(OIDS[1]), bad], capsys)
    assert code != 0
    assert "invalid_rows=1" in out
    assert not (tmp_path / "data").exists()


def test_duplicate_oracle_id_per_deck_is_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(tmp_path, [_in(OIDS[0]), _in(OIDS[0]), _in(OIDS[0], "tam")], capsys)
    assert code != 0
    assert "invalid_rows=1" in out
    assert not (tmp_path / "data").exists()


def test_data_folder_inside_repository_fails_closed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "working.jsonl"
    source.write_text(json.dumps(_in(OIDS[0])) + "\n", encoding="utf-8")
    repo = tmp_path / "repo"
    code = importer.main(
        [
            "--input",
            str(source),
            "--data-folder",
            str(repo / "data"),
            "--repo-root",
            str(repo),
        ]
    )
    assert code != 0
    assert "inside repository" in capsys.readouterr().out
    assert not (repo / "data").exists()


def test_input_inside_repository_fails_closed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    source = repo / "working.jsonl"
    source.write_text(json.dumps(_in(OIDS[0])) + "\n", encoding="utf-8")
    code = importer.main(
        ["--input", str(source), "--data-folder", str(tmp_path / "data"), "--repo-root", str(repo)]
    )
    assert code != 0
    assert not (tmp_path / "data").exists()


def test_nothing_importable_is_an_error_and_missing_input_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(tmp_path, [_in(OIDS[0], land=True)], capsys)
    assert code != 0 and "dropped_land=1" in out
    assert not (tmp_path / "data").exists()
    missing = importer.main(
        ["--input", str(tmp_path / "none.jsonl"), "--data-folder", str(tmp_path / "data")]
    )
    assert missing != 0


def test_second_run_replaces_its_deck_and_keeps_the_other(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, [_in(OIDS[0]), _in(OIDS[1], "tam")], capsys)[0] == 0
    assert _run(tmp_path, [_in(OIDS[2])], capsys)[0] == 0
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    chulane = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo)
    tam = provisional_ratings.load_provisional_ratings(data, "tam", repo_root=repo)
    assert chulane is not None and sorted(chulane) == [OIDS[2]]
    assert tam is not None and sorted(tam) == [OIDS[1]]


def test_import_rejects_duplicate_json_keys_in_an_input_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "private" / "working.jsonl"
    source.parent.mkdir()
    line = json.dumps(_in(OIDS[0]))
    source.write_text(line[:-1] + ', "h_base": 95}\n', encoding="utf-8")
    code = importer.main(
        [
            "--input",
            str(source),
            "--data-folder",
            str(tmp_path / "data"),
            "--repo-root",
            str(tmp_path / "repo"),
        ]
    )
    assert code != 0
    assert not (tmp_path / "data" / "provisional_ratings").exists()
    capsys.readouterr()
