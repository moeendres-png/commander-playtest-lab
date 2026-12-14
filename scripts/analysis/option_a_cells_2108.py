"""Private, post-custody diagnostic for #2108. Never authenticates or releases.

The custodian must first verify source/baseline, group and mapping commitments,
reviewer isolation, complete response seals, strict schema, quotations and
semantic review per #2396. Pass de-aliased records in original *draw* order,
not in reviewer order. No raw submissions or keys here. Output positions are
custodian-private: publish only aggregate counts, never positions or mappings.
"""

from collections import Counter
from hashlib import sha256
from uuid import UUID

from scripts.analysis.option_a_followup_2108 import escalation

SAMPLE = "2b52100a056bc89fcc9acaf1854036f4f1f69f022a723563a7b96ffca4090499"
SCREENS = ("screen_direct", "screen_context", "no_trigger_found")
CELLS = tuple((d, s) for d in ("tam", "chulane") for s in ("near", *SCREENS))


def check(ok):
    if not ok:
        raise ValueError("STOP: follow-up routing mismatch")


def diagnose(frame, outcomes, *, custody_verified, systematic):
    """Frame rows (deck, Oracle UUID, screen, baseline, packet 1/2).
    Outcomes (Oracle UUID, packet, A, B, dispute, unresolved) in any order.
    systematic: per-cell booleans. No averages, no acceptance status.
    """
    check(custody_verified is True)
    check(type(systematic) is dict and systematic.keys() == set(CELLS))
    check(type(frame) is list and type(outcomes) is list and len(frame) == len(outcomes) == 48)
    checked = {}
    for oid, packet, a, b, dispute, unresolved in outcomes:
        check(type(oid) is str and oid not in checked and type(packet) is int)
        checked[oid] = (packet, a, b, dispute, unresolved)
    binding = sha256()
    cells = {}
    for pos, (deck, oid, screen, old, packet) in enumerate(frame):
        check(type(oid) is str and str(UUID(oid)) == oid and oid in checked)
        check(type(packet) is int and packet in (1, 2))
        issued, a, b, dispute, unresolved = checked.pop(oid)
        check(issued == packet and screen in SCREENS)
        direct = screen == "screen_direct"
        label = "near" if old == (65 if direct else 75) else screen
        cell = CELLS[pos // 6]
        check((deck, label) == cell)
        binding.update(f"{deck}:{label}:{oid}\n".encode())
        cells.setdefault(cell, {})[str(pos)] = (old, a, b, direct, dispute, unresolved)
    check(not checked and binding.hexdigest() == SAMPLE)
    for cases in cells.values():
        check(Counter(frame[int(k)][4] for k in cases) == {1: 3, 2: 3})
    reports = {}
    for cell, cases in cells.items():
        report = escalation(cases, custody_verified=True, systematic=systematic[cell])
        triggers = {}
        for pos, (old, a, b, direct, dispute, unresolved) in cases.items():
            reasons = {
                "spread": max(old, a, b) - min(old, a, b) >= 15,
                "crosses": max(a, b) >= (70 if direct else 80),
                "dispute": dispute,
                "unresolved": unresolved,
            }
            if any(reasons.values()):
                triggers[int(pos)] = tuple(k for k, flag in reasons.items() if flag)
        check(len(triggers) == report["distinct_flagged"])
        check(all(sum(k in flags for flags in triggers.values()) == report[k] for k in reasons))
        reports[cell] = (report, triggers)
    return reports
