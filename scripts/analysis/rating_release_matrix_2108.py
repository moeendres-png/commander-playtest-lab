"""Reproduce the 2026-12-16 release STOP from Main and dated #2108 evidence.

Run from the root with python -m scripts.analysis.rating_release_matrix_2108.
Exit 1 denotes the documented hold, 2 missing or changed evidence. This
historical audit cannot authorize a future release. It reads no user store.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path

from commander_lab.studio import card_assessments as studio

RESEARCH = Path(__file__).resolve().parents[2] / "data/research"
PRIOR = "direct_mana_lands_6p_b3_20261213"
BATCHES = {
    "a": "596126852c0d8e46aa57fa872f659c31fd593fd2600fc3f38a08fd8a36222039",
    "b": "e8d7a8631a15eb5a78a7128780ea33fa35f858f5b47d9db7491b710e5ca90eb4",
    "c": "600d6500b73a9147bbf38cfe544bf16e31d13a912f1b9ebe49e37a020383ea3f",
    "d": "38e1518e98b0776b93cf5a5b46fceac24f4b737c05599a180f0078f8ff51e77a",
}
CALIBRATION = "tam_land_calibration_20261214/calibration_v23_adjudication_20261214.json"
CAL_SHA = "16ed3f4f7fb18e4e02e23dff3eff1df4e6fd11aa10f606653f347b880af9cba5"
# Prior TAM evaluations per #2108 comment 7756917028. No private inputs here.
REPORTED = {"C3": 1, "C4": 2}


def verified(path: str, digest: str) -> dict:
    raw = (RESEARCH / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("source changed")
    return json.loads(raw)


def overlaps(
    controls: Mapping[str, Mapping[str, str]], entries: Iterable[Mapping[str, str]]
) -> dict[str, set[str]]:
    """Check both identity keys, counting a matching control once per panel."""
    by_name = {row["name"].casefold(): oid for oid, row in controls.items()}
    if len(by_name) != len(controls):
        raise ValueError("ambiguous roster")
    found: dict[str, set[str]] = {panel: set() for panel in REPORTED}
    for item in entries:
        oid = item["oracle_id"]
        other = by_name.get(item["card_name"].casefold())
        if other is None and oid not in controls:
            continue
        if other != oid:
            raise ValueError("inconsistent name and Oracle identity")
        control = controls[oid]
        found[control["panel"]].add(control["name"])
    return found


def panels() -> dict:
    entries = [
        item
        for batch, digest in BATCHES.items()
        for item in verified(f"{PRIOR}/direct_mana_lands_batch_1{batch}.json", digest)["entries"]
    ]
    controls = studio.land_controls("tam")
    matches = overlaps(controls, entries)
    historic = verified(CALIBRATION, CAL_SHA)["panels"]
    result = {}
    for panel, count in REPORTED.items():
        cases = historic[panel]["cases"]
        names = {row["name"] for row in controls.values() if row["panel"] == panel}
        if len(names) != 12 or names != {row["name"] for row in cases}:
            raise ValueError("roster changed")
        result[panel] = {
            "size": len(cases),
            "joint": sum(
                row["band_a"] == row["band_b"] and abs(row["H_a"] - row["H_b"]) <= 5
                for row in cases
            ),
            "public_overlap": sorted(matches[panel]),
            "reported_prior": count,
            "fresh": False,
        }
    return result


def inventory() -> dict:
    contexts = []
    identities: set[str] = set()
    for deck in ("tam", "chulane"):
        # snapshot verifies the original members and applies complete replacements.
        rows = studio.snapshot(deck)
        identities.update(rows)
        counts = Counter(row["status"] for row in rows.values())
        working = {
            "slots": len(rows),
            "numeric": sum(row["h"] is not None for row in rows.values()),
            "reviewed": counts["reviewed"],
            "single": counts["single"],
            "hold": counts["hold"],
        }
        for seats in (6, 7, 8):
            for bracket in (3, 4, 5):
                contexts.append(
                    {
                        "deck": deck,
                        "seats": seats,
                        "bracket": bracket,
                        "working": working if (seats, bracket) == (6, 3) else None,
                        "qualified_count": None,
                    }
                )
    return {
        "decision": "STOP",
        "source": studio.source.BUNDLE_SHA,
        "distinct_oracle_ids": len(identities),
        "contexts": contexts,
        "panels": panels(),
        "reported_prior_source": "https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7756917028",
        "reader_isolation": "UNVERIFIED",
    }


def main() -> int:
    try:
        result = inventory()
    except (OSError, ValueError, KeyError, TypeError):
        print(json.dumps({"decision": "STOP", "data": "UNVERIFIED"}))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
