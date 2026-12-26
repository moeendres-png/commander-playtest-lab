#!/usr/bin/env python3
"""Prepare a current-boundary epoch seal in a Lab worktree, with the CI gates a seal PR meets.

    seal.py RUN_ID [--lab .] [--replace EPOCH_ID] [--scratch DIR]

Run on a fresh branch from main. It downloads and verifies the PB-03 packet
(pb03_packet.py), only then removes a superseded unsealed epoch (--replace, via
``git rm``; never one that config/rules_engines.json names), copies the packet in,
regenerates the hash manifests, and runs the repository's broad
secret scan with the pinned gitleaks before anything is pushed: the required
``security`` check scans every tracked file, so a packet that trips it would
turn main red. It commits nothing; read the output, run ``tests/qualification``,
then commit and push.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EPOCHS = "qualification/current-boundary-epochs"


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("run_id")
    p.add_argument("--lab", type=Path, default=Path("."))
    p.add_argument("--replace", help="unsealed epoch id to remove from this branch")
    p.add_argument(
        "--scratch",
        type=Path,
        default=Path(os.environ.get("TMPDIR", tempfile.gettempdir())) / "lab-ops-seal",
    )
    a = p.parse_args()
    lab = a.lab.resolve()
    a.scratch.mkdir(parents=True, exist_ok=True)

    old = None
    if a.replace:
        if not re.fullmatch(r"[0-9a-f]{12}-[0-9a-f]{12}", a.replace):
            raise SystemExit(f"--replace takes one epoch id, not {a.replace!r}")
        # Any mention counts: an epoch the engine config names is not unsealed.
        if a.replace in (lab / "config" / "rules_engines.json").read_text(encoding="utf-8"):
            raise SystemExit(f"{a.replace} is named in config/rules_engines.json; not removed")
        old = f"{EPOCHS}/{a.replace}"
        if not (lab / old).is_dir():
            raise SystemExit(f"{old} does not exist")

    # Fetch and verify first: nothing in the Lab changes for a packet that fails.
    fetched = a.scratch / f"packet-{a.run_id}"
    packet = run(
        [sys.executable, str(HERE / "pb03_packet.py"), a.run_id, str(fetched)],
        lab,
    )
    print(packet.stdout.rstrip())
    if packet.returncode != 0:
        print(packet.stderr.rstrip(), file=sys.stderr)
        return 1

    identity = json.loads((fetched / "EPOCH_IDENTITY.json").read_text(encoding="utf-8"))
    root = identity["epoch_root"].rstrip("/")
    if root != old and (lab / root).exists():
        raise SystemExit(f"{root} already exists; an epoch is sealed once")
    if old:
        done = run(["git", "rm", "-q", "-r", old], lab)
        if done.returncode != 0:
            raise SystemExit(f"git rm {old}: {done.stderr.strip()}")
        print(f"removed {old}")
    if (lab / root).exists():
        raise SystemExit(f"{root} still holds untracked files; nothing was copied")
    shutil.copytree(fetched, lab / root)
    print(f"copied into {lab / root}")

    manifests = run([sys.executable, "scripts/regenerate_hash_manifests.py"], lab)
    print(manifests.stdout.rstrip())
    if manifests.returncode != 0:
        print(manifests.stderr.rstrip(), file=sys.stderr)
        return 1

    # The scan reads tracked files: stage the epoch so the scan sees it.
    staged = run(["git", "add", "-A", "qualification", "WS17_SHA256SUMS"], lab)
    if staged.returncode != 0:
        print(f"git add: {staged.stderr.strip()}; the scan would miss the epoch", file=sys.stderr)
        return 1
    scan = run(
        [
            sys.executable,
            "scripts/run_broad_secret_scan.py",
            "--install-dir",
            str(a.scratch / "gitleaks"),
            "--report",
            str(a.scratch / "broad-secret-scan.json"),
        ],
        lab,
    )
    lines = (scan.stdout + scan.stderr).splitlines()
    findings = [line for line in lines if line.startswith("FINDING")]
    for line in findings[:10]:
        print(line)
    if len(findings) > 10:
        print(f"... {len(findings) - 10} more findings")
    verdict = next((line for line in lines if line.startswith("broad secret scan")), None)
    print(verdict or "broad secret scan: no verdict line")
    if scan.returncode != 0 or not verdict or not verdict.endswith("PASS"):
        print(
            "the packet trips the required security check: fix the producer at its source "
            "(never add exclusions for evidence values), re-run PB-03, and seal that run",
            file=sys.stderr,
        )
        return 1
    print("ready: run tests/qualification, then commit 'Evidence: seal current-boundary epoch …'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
