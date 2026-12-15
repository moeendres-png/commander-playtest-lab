"""Reproduce the *separate* C3/C4 evidence capsule from exact receipt + dated Oracle."""

from __future__ import annotations

import gzip
import json
import sys
from hashlib import sha256
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/research/tam_land_calibration_20261214"
ORACLE_SHA = "181fcaf0969f9d4c8035e4c0b02a5715e567b0f37484d0d9d587c76833a1420f"
FREEZE_SHA = "f26c4d3bb8439166521bd51ce7748e894ba922422e80c0d4b4f84f66a0f8c5ee"
RECEIPT_SHA = "16ed3f4f7fb18e4e02e23dff3eff1df4e6fd11aa10f606653f347b880af9cba5"


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("unverified review input")


def checked(path: Path, expected: str) -> bytes:
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == expected)
    return raw


def project(identities: dict[str, str]) -> bytes:
    freeze = json.loads(checked(SOURCE / "calibration_v23_freeze_manifest.json", FREEZE_SHA))
    receipt = json.loads(
        checked(SOURCE / "calibration_v23_adjudication_20261214.json", RECEIPT_SHA)
    )
    require(receipt["freeze_manifest_sha256"] == FREEZE_SHA)
    require(receipt["deck"] == freeze["deck"] == "TAM")
    require(
        receipt["table_context"]
        == freeze["table_context"]
        == {"players": 6, "bracket": 3, "transferable_to_other_tables": False}
    )
    require(receipt["overall_verdict"] == "PASS")
    cases = {}
    for pid, agreed in (("C3", 12), ("C4", 11)):
        panel = receipt["panels"][pid]
        require(panel["seal_verification_passed"] and not panel["schema_errors"])
        require(
            sorted(r["name"] for r in panel["cases"])
            == freeze["panels"][pid]["roster_names_sorted"]
        )
        require(panel["verdict"] == "PASS" and panel["directional_bias"]["pass"])
        count = 0
        for row in panel["cases"]:
            name = row["name"]
            oid = str(UUID(identities[name]))
            require(oid not in cases)
            same = row["band_a"] == row["band_b"] and abs(row["H_a"] - row["H_b"]) <= 5
            require(row["pair_pass"] is same)
            count += int(same)
            cases[oid] = {"name": name, "panel": pid, "band": row["band_a"] if same else None}
        require(count == agreed)
    require(len(cases) == len(identities) == 24)
    return (json.dumps(cases, sort_keys=True, indent=2) + "\n").encode()


def generate(bulk: Path) -> bytes:
    registry = json.loads(checked(SOURCE / "calibration_v23_freeze_manifest.json", FREEZE_SHA))
    names = {name for p in registry["panels"].values() for name in p["roster_names_sorted"]}
    identities = {}
    for line in gzip.decompress(checked(bulk, ORACLE_SHA)).splitlines():
        row = json.loads(line)
        if row["name"] in names:
            require(row["name"] not in identities)
            require("Land" in row["type_line"] and row["legalities"]["commander"] == "legal")
            identities[row["name"]] = row["oracle_id"]
    return project(identities)


if __name__ == "__main__":
    sys.stdout.buffer.write(generate(Path(sys.argv[1])))
