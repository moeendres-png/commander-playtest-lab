"""Importer ``--scaling-input`` mode for the provisional scaling supplement (#2108); synthetic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.analysis import provisional_ratings_import_2108 as importer

from commander_lab.studio import provisional_ratings

OIDS = [f"40000000-0000-4000-8000-{n:012d}" for n in range(1, 6)]
SCALING = {
    "anchor_players": 6,
    "direction": "negative",
    "mechanism": "indirect",
    "deltas": {"4": 5, "5": 5, "6": 0, "7": -5, "8": -10},
    "note": "Synthetic.",
}


def _srow(oid: str, commander: str = "chulane", **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "commander": commander,
        "oracle_id": oid,
        "name": "Synthetic Card",
        "player_scaling": SCALING,
        "basis": "synthetic",
    }
    row.update(over)
    return row


def _run(
    tmp_path: Path, rows: list[dict[str, object]], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    source = tmp_path / "private" / "scaling.jsonl"
    source.parent.mkdir(exist_ok=True)
    source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    code = importer.main(
        [
            "--scaling-input",
            str(source),
            "--data-folder",
            str(tmp_path / "data"),
            "--repo-root",
            str(tmp_path / "repo"),
        ]
    )
    return code, capsys.readouterr().out


def test_scaling_import_writes_both_decks_and_prints_only_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        _srow(OIDS[0], name="Secret Card Name"),
        _srow(OIDS[1], "tam"),
        _srow(OIDS[2], "tam"),
    ]
    code, out = _run(tmp_path, rows, capsys)
    assert code == 0
    assert "scaling_rows=3" in out and "chulane=1" in out and "tam=2" in out
    assert "Secret Card Name" not in out and OIDS[0] not in out
    repo = tmp_path / "repo"
    chulane = provisional_ratings.load_provisional_scaling(
        tmp_path / "data", "chulane", repo_root=repo
    )
    tam = provisional_ratings.load_provisional_scaling(tmp_path / "data", "tam", repo_root=repo)
    assert chulane is not None and sorted(chulane) == [OIDS[0]]
    assert tam is not None and sorted(tam) == [OIDS[1], OIDS[2]]
    stored = chulane[OIDS[0]]["player_scaling"]
    assert isinstance(stored, dict) and stored["confidence"] == "working_single"
    # The rows lane is untouched: no rows file exists.
    assert not (tmp_path / "data" / "provisional_ratings" / "chulane.jsonl").exists()


@pytest.mark.parametrize(
    "bad",
    [
        _srow(OIDS[0], status="hold"),
        _srow(OIDS[0], h_base=70),
        _srow(OIDS[0], tier="S"),
        _srow(OIDS[0], land=True),
        _srow(OIDS[0], bracket=3),
        _srow(OIDS[0], player_scaling=None),
        _srow(
            OIDS[0], player_scaling={**SCALING, "deltas": {"4": 5, "5": 5, "6": 5, "7": 0, "8": 0}}
        ),
        _srow(OIDS[0], player_scaling={**SCALING, "confidence": "qualified"}),
        _srow(OIDS[0], commander="rogshai"),
        _srow(OIDS[0], oracle_id="not-a-uuid"),
    ],
)
def test_any_invalid_or_hold_row_exits_nonzero_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: dict[str, object]
) -> None:
    code, out = _run(tmp_path, [_srow(OIDS[1]), bad], capsys)
    assert code != 0
    assert "invalid_rows=1" in out and "written=0" in out
    assert not (tmp_path / "data").exists()


def test_duplicate_oracle_id_and_duplicate_json_key_are_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(tmp_path, [_srow(OIDS[0]), _srow(OIDS[0]), _srow(OIDS[0], "tam")], capsys)
    assert code != 0 and "invalid_rows=1" in out
    assert not (tmp_path / "data").exists()
    source = tmp_path / "dup.jsonl"
    line = json.dumps(_srow(OIDS[0]))
    source.write_text(line[:-1] + ', "basis": "again"}\n', encoding="utf-8")
    code = importer.main(
        ["--scaling-input", str(source), "--data-folder", str(tmp_path / "data"),
         "--repo-root", str(tmp_path / "repo")]
    )  # fmt: skip
    assert code != 0
    assert not (tmp_path / "data").exists()
    capsys.readouterr()


def test_paths_inside_repository_and_empty_input_fail_closed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    source = repo / "scaling.jsonl"
    source.write_text(json.dumps(_srow(OIDS[0])) + "\n", encoding="utf-8")
    args = ["--data-folder", str(tmp_path / "data"), "--repo-root", str(repo)]
    assert importer.main(["--scaling-input", str(source), *args]) != 0
    assert not (tmp_path / "data").exists()
    private = tmp_path / "scaling.jsonl"
    private.write_text(json.dumps(_srow(OIDS[0])) + "\n", encoding="utf-8")
    code = importer.main(
        [
            "--scaling-input",
            str(private),
            "--data-folder",
            str(repo / "data"),
            "--repo-root",
            str(repo),
        ]
    )
    assert code != 0 and "inside repository" in capsys.readouterr().out
    assert not (repo / "data").exists()
    empty = tmp_path / "empty.jsonl"
    empty.write_text("\n", encoding="utf-8")
    assert importer.main(["--scaling-input", str(empty), *args[:1], str(tmp_path / "d2")]) != 0
    assert not (tmp_path / "d2").exists()


def test_input_and_scaling_input_are_mutually_exclusive_and_one_is_required(
    tmp_path: Path,
) -> None:
    source = tmp_path / "x.jsonl"
    source.write_text(json.dumps(_srow(OIDS[0])) + "\n", encoding="utf-8")
    both = ["--input", str(source), "--scaling-input", str(source)]
    with pytest.raises(SystemExit):
        importer.main([*both, "--data-folder", str(tmp_path / "data")])
    with pytest.raises(SystemExit):
        importer.main(["--data-folder", str(tmp_path / "data")])
    assert not (tmp_path / "data").exists()


def test_scaling_import_keeps_rows_lane_and_other_deck_scaling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    provisional_ratings.write_provisional_ratings(
        data,
        {"chulane": [{"oracle_id": OIDS[4], "name": "Row", "h_base": 70, "status": "ok"}]},
        repo_root=repo,
    )
    assert _run(tmp_path, [_srow(OIDS[0]), _srow(OIDS[1], "tam")], capsys)[0] == 0
    assert _run(tmp_path, [_srow(OIDS[2])], capsys)[0] == 0
    chulane = provisional_ratings.load_provisional_scaling(data, "chulane", repo_root=repo)
    tam = provisional_ratings.load_provisional_scaling(data, "tam", repo_root=repo)
    assert chulane is not None and sorted(chulane) == [OIDS[2]]
    assert tam is not None and sorted(tam) == [OIDS[1]]
    rows = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo)
    assert rows is not None and sorted(rows) == [OIDS[4]]
