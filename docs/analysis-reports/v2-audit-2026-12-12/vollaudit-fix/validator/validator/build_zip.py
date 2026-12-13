#!/usr/bin/env python3
"""Build the deterministic validator-package ZIP (sorted, fixed date).

Unpack anywhere, then: ``python3 -m unittest discover -s tests`` and
``python3 repro_adversarial.py`` -- no workspace paths, no PYTHONPATH.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from freeze_v2 import EXCLUDED_DIRS, EXCLUDED_SUFFIXES  # noqa: E402
from v2core import sha256_bytes  # noqa: E402

TOP = "v2-vollaudit-fix-validator"
FIXED_DATE = (2026, 12, 12, 0, 0, 0)


def build(tech_root: pathlib.Path, out: pathlib.Path) -> str:
    tech_root = tech_root.resolve()
    files = []
    for path in sorted(tech_root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(tech_root)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if rel.suffix in EXCLUDED_SUFFIXES:
            continue
        files.append((rel.as_posix(), path))
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as zf:
        for rel, path in files:
            info = zipfile.ZipInfo(f"{TOP}/{rel}", date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
    return sha256_bytes(out.read_bytes())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=pathlib.Path,
                    default=pathlib.Path(__file__).resolve().parent.parent)
    ap.add_argument("--out", type=pathlib.Path,
                    default=pathlib.Path(__file__).resolve().parent.parent
                    / "v2-vollaudit-fix-validator.zip")
    args = ap.parse_args(argv)
    digest = build(args.root, args.out)
    print(f"{digest}  {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
