"""The PB-03 packet and seal helpers, against a stub ``gh`` and temporary git repos."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "lab-ops" / "scripts"
EPOCHS = "qualification/current-boundary-epochs"
NEW = "aaaaaaaaaaaa-bbbbbbbbbbbb"
OLD = "cccccccccccc-dddddddddddd"
ROOT_NEW = f"{EPOCHS}/{NEW}"

FAKE_GH = """#!{python}
import json, os, sys
if sys.argv[2].endswith("/artifacts"):
    print(json.dumps({{"artifacts": [{{"id": 1, "name": "current-boundary-xmage-x"}}]}}))
else:
    sys.stdout.buffer.write(open(os.environ["FAKE_PACKET"], "rb").read())
"""


def _identity(epoch: str = NEW) -> bytes:
    return json.dumps(
        {
            "epoch_id": epoch,
            "epoch_root": f"{EPOCHS}/{epoch}",
            "producing_source": {"branch": "main", "commit": "a" * 40, "tree": "b" * 40},
        }
    ).encode()


def _sums(files: dict[str, bytes], prefix: str = f"{ROOT_NEW}/") -> str:
    return "".join(
        f"{hashlib.sha256(data).hexdigest()}  {prefix}{name}\n" for name, data in files.items()
    )


def _stub(tmp_path: Path, files: dict[str, bytes], sums: str | None) -> dict[str, str]:
    """A ``gh`` on PATH that serves one packet artifact with these files."""
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
        if sums is not None:
            archive.writestr("CURRENT_BOUNDARY_SHA256SUMS", sums)
    (tmp_path / "packet.zip").write_bytes(body.getvalue())
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir(exist_ok=True)
    gh.write_text(FAKE_GH.format(python=sys.executable), encoding="utf-8")
    gh.chmod(0o755)
    return {
        **os.environ,
        "PATH": f"{gh.parent}{os.pathsep}{os.environ['PATH']}",
        "FAKE_PACKET": str(tmp_path / "packet.zip"),
    }


def _good() -> dict[str, bytes]:
    return {"EPOCH_IDENTITY.json": _identity(), "receipts/a.json": b"{}"}


def _fetch(tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "pb03_packet.py"),
            "1",
            str(tmp_path / "out"),
            "--into",
            str(tmp_path / "lab"),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("prefix", [f"{ROOT_NEW}/", "./"])
def test_a_packet_covered_exactly_by_its_checksums_is_copied(tmp_path: Path, prefix: str) -> None:
    done = _fetch(tmp_path, _stub(tmp_path, _good(), _sums(_good(), prefix)))
    assert done.returncode == 0, done.stderr
    assert "sha256sums: 2/2 verified" in done.stdout
    assert (tmp_path / "lab" / ROOT_NEW / "receipts" / "a.json").is_file()


@pytest.mark.parametrize("case", ["mismatch", "empty", "extra", "missing", "twice", "no_list"])
def test_a_packet_its_checksums_do_not_cover_is_never_copied(tmp_path: Path, case: str) -> None:
    files = _good()
    sums: str | None = _sums(files)
    if case == "mismatch":
        files["receipts/a.json"] = b"changed"
    elif case == "empty":
        sums = ""
    elif case == "extra":
        files["receipts/unlisted.json"] = b"{}"
    elif case == "missing":
        del files["receipts/a.json"]
    elif case == "twice":
        sums = _sums(files) + _sums(files)
    else:
        sums = None
    done = _fetch(tmp_path, _stub(tmp_path, files, sums))
    assert done.returncode == 1, done.stdout
    assert not (tmp_path / "lab").exists()


def test_a_directory_that_is_no_packet_is_never_deleted(tmp_path: Path) -> None:
    keep = tmp_path / "out" / "uncommitted.txt"
    keep.parent.mkdir()
    keep.write_text("work", encoding="utf-8")
    done = _fetch(tmp_path, _stub(tmp_path, _good(), _sums(_good())))
    assert done.returncode != 0
    assert keep.read_text(encoding="utf-8") == "work"
    assert not (tmp_path / "lab").exists()


def test_an_earlier_packet_survives_a_failed_download(tmp_path: Path) -> None:
    env = _stub(tmp_path, _good(), _sums(_good()))
    assert _fetch(tmp_path, env).returncode == 0
    (tmp_path / "packet.zip").unlink()
    assert _fetch(tmp_path, env).returncode != 0
    assert (tmp_path / "out" / "receipts" / "a.json").is_file()


def _git(lab: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=lab, capture_output=True, text=True, check=True)
    return done.stdout


def _lab(tmp_path: Path, rules_engines: str = "{}") -> Path:
    lab = tmp_path / "lab"
    for name, text in {
        f"{EPOCHS}/{OLD}/EPOCH_IDENTITY.json": "{}",
        "config/rules_engines.json": rules_engines,
        "WS17_SHA256SUMS": "",
        "scripts/regenerate_hash_manifests.py": "",
        "scripts/run_broad_secret_scan.py": "print('broad secret scan: PASS')",
    }.items():
        path = lab / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(lab, "init", "-q")
    _git(lab, "add", "-A")
    _git(lab, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
    return lab


def _seal(tmp_path: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "seal.py"),
            "1",
            "--lab",
            str(tmp_path / "lab"),
            "--scratch",
            str(tmp_path / "scratch"),
            *args,
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_a_verified_packet_replaces_the_unsealed_epoch(tmp_path: Path) -> None:
    lab = _lab(tmp_path)
    done = _seal(tmp_path, _stub(tmp_path, _good(), _sums(_good())), "--replace", OLD)
    assert done.returncode == 0, done.stdout + done.stderr
    assert not (lab / EPOCHS / OLD).exists()
    assert f"{ROOT_NEW}/receipts/a.json" in _git(lab, "ls-files")


def test_a_rerun_of_the_same_source_replaces_its_own_epoch(tmp_path: Path) -> None:
    lab = _lab(tmp_path)
    (lab / EPOCHS / OLD / "stale.json").write_text("{}", encoding="utf-8")
    _git(lab, "add", "-A")
    _git(lab, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "stale")
    files = {"EPOCH_IDENTITY.json": _identity(OLD)}
    env = _stub(tmp_path, files, _sums(files, f"{EPOCHS}/{OLD}/"))
    done = _seal(tmp_path, env, "--replace", OLD)
    assert done.returncode == 0, done.stdout + done.stderr
    assert not (lab / EPOCHS / OLD / "stale.json").exists()
    assert (lab / EPOCHS / OLD / "EPOCH_IDENTITY.json").read_bytes() == _identity(OLD)


def test_a_bad_packet_leaves_the_old_epoch_alone(tmp_path: Path) -> None:
    lab = _lab(tmp_path)
    done = _seal(tmp_path, _stub(tmp_path, _good(), ""), "--replace", OLD)
    assert done.returncode != 0
    assert (lab / EPOCHS / OLD / "EPOCH_IDENTITY.json").is_file()
    assert _git(lab, "status", "--porcelain") == ""


@pytest.mark.parametrize("replace", [OLD, ".", ".."])
def test_an_epoch_the_engine_config_names_is_never_removed(tmp_path: Path, replace: str) -> None:
    lab = _lab(tmp_path, json.dumps({"evidence_epoch": f"{EPOCHS}/{OLD}"}))
    done = _seal(tmp_path, _stub(tmp_path, _good(), _sums(_good())), "--replace", replace)
    assert done.returncode != 0
    assert (lab / EPOCHS / OLD / "EPOCH_IDENTITY.json").is_file()
    assert _git(lab, "status", "--porcelain") == ""


def test_a_failed_git_add_stops_before_the_secret_scan(tmp_path: Path) -> None:
    lab = _lab(tmp_path)
    (lab / ".git" / "index.lock").write_text("", encoding="utf-8")
    done = _seal(tmp_path, _stub(tmp_path, _good(), _sums(_good())))
    assert done.returncode != 0
    assert "git add" in done.stderr
    assert "secret scan" not in done.stdout
