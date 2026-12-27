#!/usr/bin/env python3
"""Fetch a PB-03 run's current-boundary packet and summarize it in a few lines.

    pb03_packet.py RUN_ID OUT_DIR [--repo O/R] [--into LAB_ROOT]

Downloads the run's ``current-boundary-*`` packet artifact to OUT_DIR,
prints the epoch identity, verifies CURRENT_BOUNDARY_SHA256SUMS against the
packet (it must list every other file and nothing else, or the exit code is 1
and nothing is copied), and prints the FULL107 counts and every AF00-AF11 gate verdict per
candidate with its blocking rows. With --into, the packet is also copied to
LAB_ROOT/<epoch_root> (the sealing layout); run
``python scripts/regenerate_hash_manifests.py`` afterwards.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SUMS = "CURRENT_BOUNDARY_SHA256SUMS"


def gh(path: str) -> bytes:
    out = subprocess.run(["gh", "api", path], capture_output=True, check=False)
    if out.returncode != 0:
        raise SystemExit(f"gh api {path}: {out.stderr.decode().strip()}")
    return out.stdout


def check_sums(packet: Path, epoch_root: str) -> None:
    """Exit unless a non-empty checksum list covers the packet exactly and matches it."""
    listing = packet / SUMS
    lines = listing.read_text().splitlines() if listing.is_file() else []
    prefix = epoch_root.rstrip("/") + "/"
    files = {p.relative_to(packet).as_posix() for p in packet.rglob("*") if p.is_file()}
    files.discard(SUMS)
    listed: set[str] = set()
    good = 0
    for line in lines:
        digest, name = line.split(None, 1)
        name = name.strip().removeprefix(prefix).removeprefix("./")
        if name in files and name not in listed:
            good += hashlib.sha256((packet / name).read_bytes()).hexdigest() == digest
        listed.add(name)
    print(f"sha256sums: {good}/{len(lines)} verified")
    unlisted = sorted(files - listed)
    if not lines or good != len(lines) or unlisted:
        for name in unlisted[:10]:
            print(f"not listed: {name}")
        raise SystemExit(f"{SUMS} does not cover this packet exactly; nothing was copied")


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("run_id")
    p.add_argument("out_dir", type=Path)
    p.add_argument("--repo", default="moeendres-png/commander-playtest-lab")
    p.add_argument("--into", type=Path)
    a = p.parse_args()

    artifacts = json.loads(gh(f"repos/{a.repo}/actions/runs/{a.run_id}/artifacts"))["artifacts"]
    # current-boundary-xmage-* since the Forge removal; older runs uploaded
    # current-boundary-two-candidate-*, and their packets stay readable.
    packet = [
        x
        for x in artifacts
        if x["name"].startswith(("current-boundary-xmage-", "current-boundary-two-candidate-"))
    ]
    if len(packet) != 1:
        raise SystemExit(
            f"expected one current-boundary packet, found {[x['name'] for x in artifacts]}"
        )
    # OUT_DIR is emptied before unpacking: only a directory that is empty or
    # holds an earlier packet, and only once the download has succeeded.
    out = a.out_dir
    if out.exists() and any(out.iterdir()) and not (out / "EPOCH_IDENTITY.json").is_file():
        raise SystemExit(f"{out} is not empty and holds no packet; nothing was deleted")
    body = gh(f"repos/{a.repo}/actions/artifacts/{packet[0]['id']}/zip")
    archive = zipfile.ZipFile(io.BytesIO(body))
    if out.exists():
        shutil.rmtree(out)
    archive.extractall(out)

    identity = json.loads((a.out_dir / "EPOCH_IDENTITY.json").read_text())
    source = identity["producing_source"]
    print(
        f"epoch {identity['epoch_id']} root={identity['epoch_root']} "
        f"source={source['branch']}@{source['commit'][:12]} tree={source['tree'][:12]}"
    )

    check_sums(a.out_dir, identity["epoch_root"])

    for cand in ("XMAGE",):
        path = a.out_dir / f"AF00_AF11_{cand}.json"
        if not path.is_file():
            print(f"{cand}: no AF matrix")
            continue
        doc = json.loads(path.read_text())
        print(f"{cand} FULL107 {json.dumps(doc['full107_counts'], sort_keys=True)}")
        for gate in doc["gates"]:
            rows = gate.get("blocking_rows") or []
            shown = ",".join(rows[:6]) + (f",+{len(rows) - 6}" if len(rows) > 6 else "")
            print(f"  {gate['gate']} {gate['verdict']} blocking={len(rows)} {shown}")

    if a.into:
        target = a.into / identity["epoch_root"]
        if target.exists():
            raise SystemExit(f"{target} already exists; an epoch is sealed once")
        shutil.copytree(a.out_dir, target)
        print(f"copied into {target}")
    return None


if __name__ == "__main__":
    sys.exit(main())
