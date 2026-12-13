#!/usr/bin/env python3
"""Deterministisches ZIP + MANIFEST.sha256 (ohne work/, __pycache__)."""
import hashlib, pathlib, zipfile
ROOT = pathlib.Path(__file__).resolve().parent
TOP = "v2-vollaudit-evaluator"
EXCLUDE = {"work", "__pycache__"}
files = sorted(p for p in ROOT.rglob("*") if p.is_file()
               and not (set(p.relative_to(ROOT).parts) & EXCLUDE)
               and p.name not in ("MANIFEST.sha256",)
               and p.suffix != ".zip")
lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  "
         f"{p.relative_to(ROOT)}" for p in files]
(ROOT / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")
out = ROOT / "v2-vollaudit-evaluator-2026-12-12.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in files + [ROOT / "MANIFEST.sha256"]:
        info = zipfile.ZipInfo(f"{TOP}/{p.relative_to(ROOT)}",
                               date_time=(2026, 12, 12, 0, 0, 0))
        info.external_attr = 0o644 << 16
        z.writestr(info, p.read_bytes())
print(out.name, hashlib.sha256(out.read_bytes()).hexdigest(),
      len(files) + 1, "files")
