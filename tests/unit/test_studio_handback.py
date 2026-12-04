"""The handback ZIP: what goes in, what is redacted, and that the data folder stays untouched."""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

import pytest

from commander_lab.studio import handback

ROOT = Path(__file__).resolve().parents[2]
NOW = 1_800_000_000.0


def _data_dir(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    games = data / "games"
    games.mkdir(parents=True)
    (data / "engine").mkdir()
    (data / "engine" / "ENGINE_PIN.txt").write_text("a321e213c9\n", encoding="utf-8")
    for name, age_days in (
        ("g-new.jsonl.gz", 1),
        ("g-new.out", 1),
        ("s-new.series.json", 2),
        ("g-old.jsonl.gz", 10),
        ("notes.txt", 0),
    ):
        path = games / name
        path.write_bytes(name.encode())
        stamp = NOW - age_days * 86400
        os.utime(path, (stamp, stamp))
    return data


def _fake_report(folder: Path) -> dict[str, object]:
    return {"data_dir": str(folder), "home": str(Path.home()), "ok": True}


def test_zip_holds_reports_pin_recent_games_and_manifest(tmp_path: Path) -> None:
    data = _data_dir(tmp_path)
    out = tmp_path / "out" / "abgabe.zip"
    manifest = handback.collect(
        data, out, days=3, doctor=_fake_report, engine_status=_fake_report, now=NOW
    )
    with zipfile.ZipFile(out) as archive:
        names = sorted(archive.namelist())
        stored = json.loads(archive.read("MANIFEST.json"))
    assert names == [
        "ENGINE_PIN.txt",
        "MANIFEST.json",
        "doctor.json",
        "engine_status.json",
        "games/g-new.jsonl.gz",
        "games/g-new.out",
        "games/s-new.series.json",
    ]
    assert manifest["game_files"] == 3 == stored["game_files"]
    assert {e["name"] for e in stored["files"]} == set(names) - {"MANIFEST.json"}
    assert not (out.parent / (out.name + ".part")).exists()


def test_all_takes_old_files_too(tmp_path: Path) -> None:
    data = _data_dir(tmp_path)
    out = tmp_path / "a.zip"
    manifest = handback.collect(
        data, out, days=None, doctor=_fake_report, engine_status=_fake_report, now=NOW
    )
    assert manifest["game_files"] == 4 and manifest["window"] == "all"


def test_reports_have_home_folder_and_user_name_replaced(tmp_path: Path) -> None:
    home = tmp_path / "Users" / "moritzmuster"
    text = redact_sample(home)
    assert str(home) not in text and "moritzmuster" not in text
    assert "<HOME>" in text


def redact_sample(home: Path) -> str:
    raw = json.dumps({"p": str(home / "x"), "u": "moritzmuster", "q": home.as_posix()})
    return handback.redact(raw, home=home, user="moritzmuster")


def test_short_user_names_are_not_replaced() -> None:
    assert handback.redact("a ab abc", home=Path("/h/ab"), user="ab") == "a ab abc"


def test_a_failing_report_is_recorded_and_the_zip_is_still_written(tmp_path: Path) -> None:
    data = _data_dir(tmp_path)

    def broken(folder: Path) -> dict[str, object]:
        raise RuntimeError("kaputt")

    out = tmp_path / "b.zip"
    manifest = handback.collect(
        data, out, days=3, doctor=broken, engine_status=_fake_report, now=NOW
    )
    assert any("doctor.json" in p and "kaputt" in p for p in manifest["problems"])  # type: ignore[attr-defined]
    with zipfile.ZipFile(out) as archive:
        assert "kaputt" in archive.read("doctor.json").decode()


def test_the_data_folder_is_not_changed(tmp_path: Path) -> None:
    data = _data_dir(tmp_path)
    before = sorted((p.relative_to(data).as_posix(), p.stat().st_mtime) for p in data.rglob("*"))
    handback.collect(
        data, tmp_path / "c.zip", days=3, doctor=_fake_report, engine_status=_fake_report, now=NOW
    )
    after = sorted((p.relative_to(data).as_posix(), p.stat().st_mtime) for p in data.rglob("*"))
    assert before == after


def test_missing_games_folder_gives_an_empty_selection(tmp_path: Path) -> None:
    assert handback.select_game_files(tmp_path / "nope", days=3, now=NOW) == []


def test_default_output_lies_in_the_abgabe_folder(tmp_path: Path) -> None:
    path = handback.default_output(tmp_path, now=NOW)
    assert path.parent == tmp_path / "abgabe" and path.suffix == ".zip"


@pytest.mark.parametrize("name", ["Abgabe packen.cmd"])
def test_the_wrapper_is_ascii_thin_and_calls_the_module(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    assert text.isascii() and len(text.splitlines()) <= 40
    assert "-m commander_lab.studio handback" in text
    assert "Remove-Item" not in text and "del " not in text.lower().replace("model", "")


def test_the_cli_command_is_registered() -> None:
    from commander_lab.studio.__main__ import _parser

    args = _parser().parse_args(["handback", "--days", "7", "--out", "x.zip"])
    assert args.command == "handback" and args.days == 7.0 and args.all is False
