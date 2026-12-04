"""The handback ZIP: what goes in, what is redacted, and that the data folder stays untouched."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import zipfile
from pathlib import Path, PureWindowsPath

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


def test_redaction_covers_every_windows_form_and_any_case() -> None:
    home = PureWindowsPath("C:/Users/MoritzMuster")
    raw = json.dumps(
        {"a": str(home / "x"), "b": "C:\\USERS\\MORITZMUSTER\\y", "c": "C:/Users/MoritzMuster/z"}
    )
    out = handback.redact(raw, home=home, user="")  # type: ignore[arg-type]
    assert "MoritzMuster" not in out and "MORITZMUSTER" not in out
    assert out.count("<HOME>") == 3


def test_user_name_is_replaced_but_short_names_are_not() -> None:
    assert handback.redact("moritzmuster", home=Path("/h/x"), user="moritzmuster") == "<USER>"
    assert handback.redact("max_wins", home=Path("/h/x"), user="max") == "max_wins"


def test_game_files_are_redacted_before_they_are_packed_and_hashed(tmp_path: Path) -> None:
    home = Path(handback.__file__).anchor + "Users" + os.sep + "Testperson"
    data = _data_dir(tmp_path)
    games = data / "games"
    series = games / "s-new.series.json"
    series.write_text(json.dumps({"log_path": home + os.sep + "g.out"}), encoding="utf-8")
    out_file = games / "g-new.out"
    out_file.write_text(f"Traceback in {home}{os.sep}x.py", encoding="utf-8")
    gz = games / "g-new.jsonl.gz"
    gz.write_bytes(gzip.compress(f'{{"p": "{home}"}}\n'.encode()))
    for path in (series, out_file, gz):
        os.utime(path, (NOW - 86400, NOW - 86400))
    zip_path = tmp_path / "r.zip"
    manifest = handback.collect(
        data,
        zip_path,
        days=3,
        doctor=_fake_report,
        engine_status=_fake_report,
        now=NOW,
        home=Path(home),
        user="Testperson",
    )
    with zipfile.ZipFile(zip_path) as archive:
        packed = {n: archive.read(n) for n in archive.namelist()}
    assert b"Testperson" not in packed["games/s-new.series.json"]
    assert b"Testperson" not in packed["games/g-new.out"]
    assert b"Testperson" not in gzip.decompress(packed["games/g-new.jsonl.gz"])
    for entry in manifest["files"]:  # type: ignore[attr-defined]
        assert entry["sha256"] == hashlib.sha256(packed[entry["name"]]).hexdigest()


def test_an_unchanged_gz_file_is_copied_byte_for_byte(tmp_path: Path) -> None:
    gz = tmp_path / "g.jsonl.gz"
    gz.write_bytes(gzip.compress(b"nothing personal here"))
    assert handback.pack_game_file(gz, home=Path("/h/nobody"), user="") == gz.read_bytes()


def test_a_binary_or_broken_file_is_not_altered(tmp_path: Path) -> None:
    raw = tmp_path / "g.out"
    raw.write_bytes(b"\xff\xfe\x00broken")
    assert handback.pack_game_file(raw, home=Path("/h/x"), user="") == raw.read_bytes()
    bad = tmp_path / "g.jsonl.gz"
    bad.write_bytes(b"not gzip")
    assert handback.pack_game_file(bad, home=Path("/h/x"), user="") == b"not gzip"


def test_a_failing_report_is_recorded_and_the_zip_is_still_written(tmp_path: Path) -> None:
    data = _data_dir(tmp_path)

    def broken(folder: Path) -> dict[str, object]:
        raise RuntimeError("kaputt")

    out = tmp_path / "b.zip"
    manifest = handback.collect(
        data, out, days=3, doctor=broken, engine_status=_fake_report, now=NOW
    )
    assert any("doctor.json" in p and "kaputt" in p for p in manifest["problems"])  # type: ignore[attr-defined]
    assert str(Path.home()) not in json.dumps(manifest)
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


def test_a_failed_write_leaves_no_part_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _data_dir(tmp_path)
    out = tmp_path / "x.zip"

    def boom(self: zipfile.ZipFile, *args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(zipfile.ZipFile, "writestr", boom)
    with pytest.raises(OSError):
        handback.collect(
            data, out, days=3, doctor=_fake_report, engine_status=_fake_report, now=NOW
        )
    assert not out.exists() and not (tmp_path / "x.zip.part").exists()


def test_the_wrapper_reports_failure_through_its_exit_code() -> None:
    text = (ROOT / "Abgabe packen.cmd").read_text(encoding="utf-8")
    assert "exit /b 1" in text and "ABGABE_FEHLER" in text


def test_a_non_utf8_out_file_is_still_redacted(tmp_path: Path) -> None:
    out = tmp_path / "g.out"
    out.write_bytes("für Jar C:\\Users\\Testperson\\x.jar".encode("cp1252"))
    packed = handback.pack_game_file(out, home=PureWindowsPath("C:/Users/Testperson"), user="")  # type: ignore[arg-type]
    assert b"Testperson" not in packed and "für".encode("cp1252") in packed


def test_a_truncated_gz_log_is_redacted_and_repacked(tmp_path: Path) -> None:
    whole = gzip.compress(b'{"p": "C:/Users/Testperson/x"}\n' * 200)
    cut = tmp_path / "g.jsonl.gz"
    cut.write_bytes(whole[: len(whole) // 2])
    packed = handback.pack_game_file(cut, home=PureWindowsPath("C:/Users/Testperson"), user="")  # type: ignore[arg-type]
    assert b"Testperson" not in gzip.decompress(packed)
