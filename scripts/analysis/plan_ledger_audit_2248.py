"""Audit a proposed v1 plan ledger on stdin without importing it (Refs #2248 #2254).

Exit 0 means no structural/count conflicts detected. It never certifies primary
intent, hash provenance, cohort eligibility, or permission to import.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict

_COUNT = re.compile(r"\b(lf|rmp|drw|cr|lands|pw|payoffs)\s*=\s*([^\s,;)]*)")
_REQUIRED = (
    "source",
    "bracket",
    "source_id",
    "content_hash",
    "decision",
    "evidence_summary",
    "rationale",
)


def audit(payload: dict) -> dict:
    if (
        not isinstance(payload, dict)
        or type(payload.get("schema_version")) is not int
        or payload["schema_version"] != 1
    ):
        raise ValueError("Expected v1 ledger")
    rows = payload.get("decisions")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected non-empty decisions")
    findings = []
    seen = set()
    marked = 0
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError("Expected decision object")
        problems = [
            f"missing:{key}"
            for key in _REQUIRED
            if not isinstance(row.get(key), str) or not row[key].strip()
        ]
        if not problems:
            identity = (row["source"].strip(), row["source_id"].strip())
            if identity in seen:
                problems.append("duplicate_identity")
            seen.add(identity)
            if not re.fullmatch("[0-9a-f]{16}", row["content_hash"]):
                problems.append("invalid_hash")
            if row["decision"] not in ("bestätigt", "ausgeschlossen", "gemischt", "unklar"):
                problems.append("invalid_decision")
            if row["bracket"] not in ("B3", "B4", "B5"):
                problems.append("invalid_bracket")
            counts: dict[str, set[int]] = defaultdict(set)
            for field in ("evidence_summary", "rationale"):
                for key, value in _COUNT.findall(row[field]):
                    if not re.fullmatch("[0-9]{1,9}", value):
                        problems.append(f"invalid:{key}")
                    else:
                        counts[key].add(int(value))
            problems.extend(f"conflict:{key}" for key, values in counts.items() if len(values) > 1)
        marked += row.get("decision") == "bestätigt"
        if problems:
            findings.append({"row": number, "problems": sorted(set(problems))})
    return {"rows": len(rows), "marked_confirmed": marked, "findings": findings}


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def main() -> int:
    try:
        report = audit(json.load(sys.stdin, object_pairs_hook=_unique_object))
    except ValueError:
        print("Invalid ledger input", file=sys.stderr)
        return 2
    print(json.dumps(report))
    return int(bool(report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
