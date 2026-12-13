#!/usr/bin/env python3
"""Deterministic package ZIP + MANIFEST.sha256 (Lane TECH, 2026-12-12).

Writes MANIFEST.sha256 (every package file except the ZIP and the
manifest itself) and a ZIP with sorted entries and a fixed timestamp
under one top-level folder, so it can be unpacked anywhere and run
without PYTHONPATH, cwd tricks or a workspace checkout:

    unzip v2-draw-2026-12-12-tech.zip
    python3 v2-draw-tech/freeze_pipeline.py --self-test
    python3 -m unittest discover -s v2-draw-tech/tests
    python3 -m unittest discover -s v2-draw-tech/validator/tests
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import sys
import zipfile

TOP = "v2-draw-tech"
FIXED_DATE = (2026, 12, 12, 0, 0, 0)
ZIP_NAME = "v2-draw-2026-12-12-tech.zip"
EXCLUDED_DIRS = {"__pycache__", ".git"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".zip"}


def package_files(root: pathlib.Path):
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if rel.suffix in EXCLUDED_SUFFIXES:
            continue
        files.append((rel.as_posix(), path))
    return files


def build(root: pathlib.Path, out: pathlib.Path, force: bool = False) -> str:
    root = root.resolve()
    files = package_files(root)
    manifest_lines = []
    for rel, path in files:
        if rel == "MANIFEST.sha256":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest_lines.append(f"{digest}  {rel}")
    (root / "MANIFEST.sha256").write_text(
        "\n".join(manifest_lines) + "\n", encoding="utf-8")
    files = package_files(root)  # now including MANIFEST.sha256
    if out.exists():
        if not force:
            raise SystemExit(f"refusing to overwrite {out} (use --force)")
        out.unlink()
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as zf:
        for rel, path in files:
            info = zipfile.ZipInfo(f"{TOP}/{rel}", date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
    return hashlib.sha256(out.read_bytes()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=pathlib.Path,
                    default=pathlib.Path(__file__).resolve().parent)
    ap.add_argument("--out", type=pathlib.Path, default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    out = args.out or (args.root / ZIP_NAME)
    digest = build(args.root, out, force=args.force)
    print(f"{digest}  {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
