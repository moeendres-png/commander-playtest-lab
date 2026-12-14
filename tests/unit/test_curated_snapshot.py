"""The offline, read-only snapshot is embedded only in the comparison response."""

import base64
import hashlib
import os
import shutil
from pathlib import Path

import pytest

from commander_lab.studio import curated_snapshot as view


def extract(studio: Path) -> bytes:
    original = (studio / "static/curated_view/index.html").read_bytes()
    assert original.count(b"<!--cpl-snapshot-->") == 1
    assert b"connect-src 'none'" in original
    page = view.comparison_page(studio)
    start, end = original.split(b"<!--cpl-snapshot-->")
    assert page.startswith(start + b'<template id="canonical-data">')
    assert page.endswith(b"</template>" + end)
    return base64.b64decode(
        page.split(b'<template id="canonical-data">')[1].split(b"<")[0], validate=True
    )


def test_same_response_exact_combined_bytes() -> None:
    raw = extract(view.STUDIO)
    assert len(raw) == 3375510
    assert (
        hashlib.sha256(raw).hexdigest()
        == "0599ab7f33eb4e138f42bf11eabaa8bc1722feb4ee3257520ae14afdfcad229f"
    )
    assert len(raw.splitlines()) == 1649 + 5660 + 294 + 12


@pytest.mark.parametrize("kind", ["missing", "short", "oversize", "same-length"])
def test_warm_cache_cannot_mask_changed_source(tmp_path: Path, kind: str) -> None:
    ui = Path("static/curated_view/index.html")
    (tmp_path / ui.parent).mkdir(parents=True)
    shutil.copyfile(view.STUDIO / ui, tmp_path / ui)
    package = tmp_path / "comparison.jsonl.gz"
    raw = (view.STUDIO / package.name).read_bytes()
    package.write_bytes(raw)
    assert extract(tmp_path)
    previous = package.stat()
    if kind == "missing":
        package.unlink()
    else:
        corrupt = {
            "short": raw[:-1],
            "oversize": raw + b"!",
            "same-length": bytes([raw[0] ^ 1]) + raw[1:],
        }
        package.write_bytes(corrupt[kind])
        os.utime(package, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    assert not extract(tmp_path)
    package.write_bytes(raw)
    assert extract(tmp_path)
