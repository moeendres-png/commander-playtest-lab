"""Private post-custody diagnostic only. See first_read_2108.md before use."""

import json
import re
from collections import Counter
from hashlib import sha256
from uuid import UUID

from scripts.analysis.option_a_cells_2108 import check

COMMANDERS = {
    "tam": "c92c7744-0c92-4a36-9ada-4ffca812009e",
    "chulane": "ebf7ce9b-9e5e-4557-9e28-76556997f0ee",
}
SCOPE = "first-nonland-v1:6P:B3"
CLASSES = ("simple", "secondary", "resource")
PANELS = tuple((d, n) for d in COMMANDERS for n in (1, 2))
CHECKS = {"plan_merged", "sources", "exclusions", "isolation", "custody", "semantics"}


def digest(record):
    return sha256(json.dumps(record, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _shape(value):
    if type(value) is list:
        for part in value:
            _shape(part)
    else:
        check(type(value) in (str, int, bool))


def _seal(value):
    check(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))


def _band(value):
    check(type(value) is int and value in range(0, 101, 5))
    return sum(value > n for n in (10, 25, 40, 55, 70, 85))


def _panel(frame, reviews):
    composition = Counter()
    pairs = higher_a = higher_b = candidates = 0
    blocked = False
    for (_, category, control, _), (a, b, correct, reversal, supported) in zip(
        frame, reviews, strict=True
    ):
        check(category in CLASSES and type(control) is bool)
        composition[category, control] += 1
        check(all(type(flag) is bool for flag in (correct, reversal, supported)))
        joint = _band(a) == _band(b) and abs(a - b) <= 5
        pairs += int(joint)
        higher_a += int(a > b)
        higher_b += int(b > a)
        blocked |= not correct or reversal or (control and not supported)
        candidates += int(joint and supported and correct and not reversal)
    check(composition == Counter({(c, k): 2 for c in CLASSES for k in (False, True)}))
    hold = blocked or pairs < 10 or max(higher_a, higher_b) >= 9
    return {
        "joint": pairs,
        "higher_a": higher_a,
        "higher_b": higher_b,
        "hold": hold,
        "panel_candidates": 0 if hold else candidates,
    }


def evaluate(manifest, evidence, *, manifest_pin, evidence_pin, attestations):
    """Check normalized private receipts, never raw packets. No production path."""
    check(
        type(attestations) is dict
        and attestations.keys() == CHECKS
        and all(v is True for v in attestations.values())
    )
    _seal(manifest_pin)
    _seal(evidence_pin)
    _shape(manifest)
    _shape(evidence)
    check(digest(manifest) == manifest_pin and digest(evidence) == evidence_pin)
    scope, sources, rubric, exclusion, panels = manifest
    bound, audit, outputs = evidence
    check(scope == SCOPE and bound == manifest_pin and len(panels) == len(outputs) == 4)
    for pin in (sources, rubric, exclusion, audit):
        _seal(pin)
    seen = set(COMMANDERS.values())
    seals = set()
    reports = []
    for key, panel, output in zip(PANELS, panels, outputs, strict=True):
        deck, number = key
        commander, ordinal, packet_a, packet_b, frame = panel
        check(commander == COMMANDERS[deck] and type(ordinal) is int and ordinal == number)
        panel_pin, h_a, h_b, k_a, k_b, entries = output
        check(panel_pin == digest(panel) and len(frame) == len(entries) == 12)
        for pin in (packet_a, packet_b, h_a, h_b, k_a, k_b):
            _seal(pin)
            check(pin not in seals)
            seals.add(pin)
        reviews = []
        for row, entry in zip(frame, entries, strict=True):
            oid, _, _, facts = row
            check(
                type(oid) is str
                and str(UUID(oid)) == oid
                and UUID(oid).version in (1, 3, 4, 5)
                and oid not in seen
            )
            seen.add(oid)
            _seal(facts)
            subject, *review = entry
            check(subject == oid)
            reviews.append(review)
        reports.append(_panel(frame, reviews))
    result = {}
    for i, deck in enumerate(COMMANDERS):
        pair = reports[2 * i : 2 * i + 2]
        hold = any(p["hold"] for p in pair)
        count = 0 if hold else sum(p["panel_candidates"] for p in pair)
        result[deck] = {
            "panels": pair,
            "route": "HOLD" if hold else "MANUAL_REVIEW",
            "review_candidates": count,
            "withheld": 24 - count,
            "nonqualified": 24,
        }
    return result
