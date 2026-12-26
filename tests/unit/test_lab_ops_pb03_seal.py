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
