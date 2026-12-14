"""Refs #2108. Diagnostic escalation only, AFTER custody + source checks.

Consumes one complete, unblinded six-case cell after both reviewer packets
have passed Option A classify/quote/order/receipt and manual semantic QA.
Never authenticates provenance, awards ratings or authorizes production.
"""

from collections import Counter


def escalation(cases, *, custody_verified, systematic):
    """Cases keyed by custodian alias, each (baseline,A,B,direct,dispute,unresolved)."""
    if custody_verified is not True or type(systematic) is not bool:
        raise ValueError("STOP: missing custody or semantic review")
    if type(cases) is not dict or len(cases) != 6:
        raise ValueError("STOP: incomplete cell")
    flags = Counter()
    flagged = 0
    for alias, item in cases.items():
        if type(alias) is not str or not alias.strip() or alias != alias.strip():
            raise ValueError("STOP: invalid case alias")
        if type(item) is not tuple or len(item) != 6:
            raise ValueError("STOP: malformed case")
        old, a, b, direct, dispute, unresolved = item
        values = (old, a, b)
        if not all(type(v) is int and 0 <= v <= 100 and v % 5 == 0 for v in values):
            raise ValueError("STOP: invalid judgment")
        if not all(type(v) is bool for v in (direct, dispute, unresolved)):
            raise ValueError("STOP: missing semantic checks")
        gate = 70 if direct else 80
        if old >= gate:
            raise ValueError("STOP: outside sample")
        spread = max(values) - min(values) >= 15
        crosses = max(values) >= gate
        flags["spread"] += spread
        flags["crosses"] += crosses
        flags["dispute"] += dispute
        flags["unresolved"] += unresolved
        flagged += int(spread or crosses or dispute or unresolved)
    hold = bool(systematic or flagged >= 2 or flags["unresolved"])
    return {
        "status": "HOLD" if hold else ("ADJUDICATE" if flagged else "NO_TRIGGER"),
        "systematic": systematic,
        "distinct_flagged": flagged,
        "denominator": 6,
        **flags,
    }
