#!/usr/bin/env python3
"""Prüft quellen-sha256.txt gegen die Dateien unter ~/workspace/cpl-ccer-v3/.

Exit 0 = alle Hashes stimmen. Exit 1 = Abweichung/fehlende Datei
(Quelle seit 2026-12-12 verändert; Doku-Stand gilt dann nicht mehr).
Nur Standardbibliothek, kein Netz, keine Uhr.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # ~/workspace/cpl-ccer-v3
MANIFEST = HERE / "quellen-sha256.txt"


def sha256_hex(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    failures = 0
    checked = 0
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        expected, _, rel = line.partition("  ")
        rel = rel.strip()
        target = ROOT / rel
        checked += 1
        if not target.is_file():
            print(f"MISSING  {rel}")
            failures += 1
            continue
        actual = sha256_hex(target)
        if actual != expected:
            print(f"MISMATCH {rel}\n  erwartet {expected}\n  aktuell  {actual}")
            failures += 1
        else:
            print(f"OK       {rel}")
    print(f"{checked - failures}/{checked} OK")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
