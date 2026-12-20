"""Importer ``--corrections-input`` mode for the provisional corrections layer (#2108); synthetic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.analysis import provisional_ratings_import_2108 as importer

from commander_lab.studio import provisional_ratings

OIDS = [f"50000000-0000-4000-8000-{n:012d}" for n in range(1, 8)]
SCALING = {
    "anchor_players": 6,
    "direction": "negative",
    "mechanism": "indirect",
    "deltas": {"4": 5, "5": 5, "6": 0, "7": -5, "8": -10},
    "note": "Synthetic.",
}


def _arow(oid: str, h: int | None, status: str = "ok") -> dict[str, object]:
    return {"oracle_id": oid, "name": "Row", "h_base": h, "status": status}


def _seed(tmp_path: Path) -> tuple[Path, Path]:
    data = tmp_path / "data"
    repo = tmp_path / "repo"
    provisional_ratings.write_provisional_ratings(
        data,
        {
            "chulane": [_arow(OIDS[0], 50), _arow(OIDS[1], 80), _arow(OIDS[2], None, "hold")],
            "tam": [_arow(OIDS[3], 60)],
        },
        repo_root=repo,
    )
    return data, repo


def _crow(
    oid: str, h_old: int, h_new: int, commander: str = "chulane", **over: object
) -> dict[str, object]:
    row: dict[str, object] = {
        "commander": commander,
        "oracle_id": oid,
        "name": "Secret Card Name",
        "h_old": h_old,
        "h_new": h_new,
        "reason": "Secret reason text.",
        "source": "synthetic adjudication",
        "decided_at": "2026-12-20",
    }
    row.update(over)
    return row


def _run(
    tmp_path: Path, rows: list[dict[str, object]], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    source = tmp_path / "private" / "corrections.jsonl"
    source.parent.mkdir(exist_ok=True)
    source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    code = importer.main(
        [
            "--corrections-input",
            str(source),
            "--data-folder",
            str(tmp_path / "data"),
            "--repo-root",
            str(tmp_path / "repo"),
        ]
    )
    return code, capsys.readouterr().out


def _snapshot(data: Path) -> dict[str, bytes]:
    folder = data / provisional_ratings.FOLDER_NAME
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


def _load(tmp_path: Path, deck: str) -> dict[str, dict[str, object]] | None:
    return provisional_ratings.load_provisional_corrections(
        tmp_path / "data", deck, repo_root=tmp_path / "repo"
    )


def test_import_writes_corrections_and_pin_only_and_prints_only_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data, repo = _seed(tmp_path)
    provisional_ratings.write_provisional_scaling(
        data,
        {
            "chulane": [
                {"oracle_id": OIDS[0], "name": "Row", "player_scaling": SCALING, "basis": ""}
            ]
        },
        repo_root=repo,
    )
    before = _snapshot(data)
    rows = [_crow(OIDS[0], 50, 70), _crow(OIDS[1], 80, 60), _crow(OIDS[3], 60, 40, "tam")]
    code, out = _run(tmp_path, rows, capsys)
    assert code == 0
    assert "correction_rows=3" in out and "chulane=2" in out and "tam=1" in out
    assert "Secret" not in out and OIDS[0] not in out
    after = _snapshot(data)
    assert set(after) - set(before) == {"chulane_corrections.jsonl", "tam_corrections.jsonl"}
    for name in ("chulane.jsonl", "tam.jsonl", "chulane_scaling.jsonl"):
        assert after[name] == before[name]
    chulane = _load(tmp_path, "chulane")
    assert chulane is not None and sorted(chulane) == sorted([OIDS[0], OIDS[1]])
    assert chulane[OIDS[0]]["h_new"] == 70
    tam = _load(tmp_path, "tam")
    assert tam is not None and tam[OIDS[3]]["h_old"] == 60
    manifest = json.loads(after["manifest.json"])
    assert manifest["decks"]["chulane"]["scaling"]  # the scaling pin survives
    stored = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo)
    assert stored is not None and stored[OIDS[0]]["h_base"] == 50  # the stored H stays


@pytest.mark.parametrize(
    "bad",
    [
        _crow(OIDS[0], 55, 70),  # h_old does not equal the stored H
        _crow(OIDS[4], 50, 70),  # oracle id is not in the rows file
        _crow(OIDS[2], 50, 70),  # hold row has no H
        _crow(OIDS[0], 50, 70, "tam"),  # that id is Chulane's, not TAM's
        _crow(OIDS[0], 50, 50),
        _crow(OIDS[0], 50, 72),
        _crow(OIDS[0], 50, 70, land=True),
        _crow(OIDS[0], 50, 70, h_base=70),
        _crow(OIDS[0], 50, 70, bracket=3),
        _crow(OIDS[0], 50, 70, reason=""),
        _crow(OIDS[0], 50, 70, source="  "),
        _crow(OIDS[0], 50, 70, decided_at="2026-12-32"),
        _crow(OIDS[0], 50, 70, commander="nobody"),
    ],
)
def test_any_bad_row_exits_nonzero_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: dict[str, object]
) -> None:
    data, _repo = _seed(tmp_path)
    before = _snapshot(data)
    code, out = _run(tmp_path, [_crow(OIDS[1], 80, 60), bad], capsys)
    assert code != 0
    assert "written=0" in out
    assert _snapshot(data) == before
    assert "Secret" not in out and OIDS[0] not in out


def test_stale_h_old_is_counted_separately_from_invalid_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(tmp_path)
    code, out = _run(tmp_path, [_crow(OIDS[0], 55, 70), _crow(OIDS[1], 80, 60)], capsys)
    assert code != 0 and "stale_rows=1" in out and "invalid_rows=0" in out


def test_duplicate_oracle_id_and_duplicate_json_key_are_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data, _repo = _seed(tmp_path)
    before = _snapshot(data)
    code, out = _run(tmp_path, [_crow(OIDS[0], 50, 70), _crow(OIDS[0], 50, 60)], capsys)
    assert code != 0 and "invalid_rows=1" in out
    source = tmp_path / "dup.jsonl"
    line = json.dumps(_crow(OIDS[0], 50, 70))
    source.write_text(line[:-1] + ', "reason": "again"}\n', encoding="utf-8")
    code = importer.main(
        ["--corrections-input", str(source), "--data-folder", str(data),
         "--repo-root", str(tmp_path / "repo")]
    )  # fmt: skip
    assert code != 0
    assert _snapshot(data) == before
    capsys.readouterr()


def test_missing_rows_file_or_empty_input_exit_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(tmp_path, [_crow(OIDS[0], 50, 70)], capsys)  # no store at all
    assert code != 0 and "written=0" in out
    assert not (tmp_path / "data").exists()
    _seed(tmp_path)
    before = _snapshot(tmp_path / "data")
    assert _run(tmp_path, [], capsys)[0] != 0
    assert _snapshot(tmp_path / "data") == before


def test_paths_inside_repository_fail_closed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    source = repo / "corrections.jsonl"
    source.write_text(json.dumps(_crow(OIDS[0], 50, 70)) + "\n", encoding="utf-8")
    data, _ = _seed(tmp_path)
    args = ["--data-folder", str(data), "--repo-root", str(repo)]
    before = _snapshot(data)
    assert importer.main(["--corrections-input", str(source), *args]) != 0
    assert "inside repository" in capsys.readouterr().out
    private = tmp_path / "private.jsonl"
    private.write_text(json.dumps(_crow(OIDS[0], 50, 70)) + "\n", encoding="utf-8")
    code = importer.main(
        ["--corrections-input", str(private), "--data-folder", str(repo / "data"),
         "--repo-root", str(repo)]
    )  # fmt: skip
    assert code != 0 and "inside repository" in capsys.readouterr().out
    assert not (repo / "data").exists()
    assert _snapshot(data) == before


def test_modes_are_mutually_exclusive(tmp_path: Path) -> None:
    source = tmp_path / "x.jsonl"
    source.write_text("{}\n", encoding="utf-8")
    for other in ("--input", "--scaling-input"):
        with pytest.raises(SystemExit):
            importer.main(
                ["--corrections-input", str(source), other, str(source),
                 "--data-folder", str(tmp_path / "data")]
            )  # fmt: skip
    assert not (tmp_path / "data").exists()


def test_second_import_extends_the_ledger_and_replaces_the_same_card(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(tmp_path)
    assert _run(tmp_path, [_crow(OIDS[0], 50, 70)], capsys)[0] == 0
    code, out = _run(tmp_path, [_crow(OIDS[1], 80, 60), _crow(OIDS[0], 50, 30)], capsys)
    assert code == 0 and "chulane=2" in out
    loaded = _load(tmp_path, "chulane")
    assert loaded is not None and sorted(loaded) == sorted([OIDS[0], OIDS[1]])
    assert loaded[OIDS[0]]["h_new"] == 30 and loaded[OIDS[1]]["h_new"] == 60


def test_corrupt_existing_corrections_file_blocks_the_import(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data, _repo = _seed(tmp_path)
    assert _run(tmp_path, [_crow(OIDS[0], 50, 70)], capsys)[0] == 0
    path = data / provisional_ratings.FOLDER_NAME / "chulane_corrections.jsonl"
    path.write_bytes(path.read_bytes() + b" \n")
    before = _snapshot(data)
    code, out = _run(tmp_path, [_crow(OIDS[1], 80, 60)], capsys)
    assert code != 0 and "written=0" in out
    assert _snapshot(data) == before
