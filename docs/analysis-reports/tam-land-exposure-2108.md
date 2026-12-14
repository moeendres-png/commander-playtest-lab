# TAM direct lands: exposure stop and teaching addendum (proposal v0.1)

Refs #2108, #2358, #2413. **STOP / research only.** Six active players, B3,
TAM Planeswalkers. No assignment, production score, eligibility certificate,
changed cutoff or claim about other tables. Keep original TAM P1 and P2 on
HOLD. The [corrected receipt](https://github.com/moeendres-png/commander-playtest-lab/pull/2358#issuecomment-7694383549)
resolves the original-text question but not TAM agreement (4/12, A higher
12/12) or missing mechanical detail. Chulane's limited P2 pass is separate.

## Custodian: apply the exposure filter before interpreting capacity

Use only the Python block in the [pinned structural replay](https://github.com/moeendres-png/commander-playtest-lab/blob/5837e7ddabd44a5950a7afb47b5f284baadbf087/docs/analysis-reports/tam-land-calibration-2358.md)
(document Git blob `710bb12cb63af34a9e1c201b8fbf77e8601ca627`). Append
the following block in the same file. Run `python replay.py FACTS_DIR RC2_ZIP`
where FACTS_DIR is the ten public files specified there (their ordered digest
is checked by the first block) and RC2_ZIP is the unchanged public
`data/research/tam-chulane-judgments-20261213/research-judgments.zip`.
Do not use a private roster. The upstream “capacity only” line is **not**
the decision. Exit 2 here means STOP; exceptions also stop. No assignment
or individual output is generated. This fixed snapshot can never authorize
a future round.

```python
from zipfile import ZipFile

archive = Path(sys.argv[2])
if hashlib.sha256(archive.read_bytes()).hexdigest() != (
    "b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499"
):
    raise ValueError("unexpected RC2 bytes")
with ZipFile(archive) as z:
    seen = {
        json.loads(line)["oracle_id"]
        for filename in ("tam.jsonl", "chulane.jsonl")
        for line in z.read(filename).splitlines()
    }
remaining = Counter(group(sets["TAM"][oid]) for oid in sorted(t - c - seen))
classes = ("straightforward", "conditional", "timing")
available = tuple(remaining[key] for key in classes)
if (len(seen), len(t - c), available, remaining["defer"]) != (6687, 58, (0, 2, 2), 3):
    raise ValueError("unexpected exposure replay")
for panels in (1, 2):
    print("minimum additional by class", panels, tuple(max(0, panels * 4 - n) for n in available))
print("STOP: no complete panel; reader isolation and control eligibility not certified")
raise SystemExit(2)
```

Of 58 TAM-only identities after pilot, panel and shared-pool exclusions, 51
occur in public RC2 across **either** commander. Of seven survivors only
four are structurally usable. One balanced panel needs at least **4/2/2**
additional identities by class, two disjoint panels at least **8/6/6**.
These are lower bounds, not twenty arbitrarily interchangeable cards:
any further exposure, missing controls or unverifiable facts increase them.
The [historical wider check](https://github.com/moeendres-png/commander-playtest-lab/pull/2413#issuecomment-7694867026)
also reported seven survivors after #2324/#2340. It is not a fresh clearance
for these four. Do not recover capacity by moving deferred cases, counting
printings separately, reusing an exposed control or recycling another deck's IDs.

## Proposed common reader addendum only (invented; no hidden controls)

Keep the common plan and protocol. Name the slot's intended job **before**
choosing a description. Use a single fixed basic per comparison and specify
which windows it covers. Compare each line with the nearest alternative
description and explain the material distinction. These teaching examples
are not rated, not evidence of improvement and never test cases.

| Change one property | Checkable observation | Distinction to explain |
| --- | --- | --- |
| Untapped G only versus untapped G or U | Each supplies G on three successive turns. Only the choice supplies missing U beside Forest and Plains; neither supplies two pips per tap. | Narrower fixing is not unreliable G. What additional job actually changed? |
| G or U enters tapped unconditionally | Played first, the three G attempts are false/true/true. It cannot supply U immediately on a fresh third-land branch, but can after untapping. | Name the missed window once, then describe retained value. Do not subtract the delay again from the independent floor. |
| Each colored activation requires paying one life, starting at 40 with no other effects | Three separate successful G taps leave 37 life; a free G basic leaves 40. An alternative source dealing one damage instead is not a life-payment requirement even when the totals coincide. | State the cumulative trade-off and the option actually gained. Do not invent combat or confuse damage with a cost. |
| Untapped G or U with two counters; remove one per use, inert at zero | Early attempts true/true/false; counters 2 to 1 to 0 to 0. A fresh late branch starts with two, not zero. | Track attrition across the same branch; reset unrelated branches. Never assume a refill or use two taps in one turn. |

## Custodian: conditions for a different, future version

1. Independently verify new public paper Oracle identities against the same
   mechanical definitions, both decks' exposure and reservation ledgers,
   historical trials, every teaching example and all prior controls. Require
   two disjoint 12-case panels, four per class and two concealed controls
   per class per panel. Freeze facts, control expectations, independent
   shuffles and hashes privately before fielding. A second custodian must
   reproduce them. No fallbacks for missing facts.
2. Adopt and freeze one version of the common text and method for both
   panels before results. Verify isolation from history, keys, tools and
   peers in advance for distinct readers. A new task name or a synthetic
   checksum test is not isolation. Rehearse exact author-byte retrieval,
   ordering and tamper rejection **before** dispatch. No demonstrated
   isolated dispatch here; the earlier [context stop](https://github.com/moeendres-png/commander-playtest-lab/pull/2413#issuecomment-7694881591)
   is not a failed ballot. Never send this custodian report as a reader prompt.
3. Retain the pinned protocol, v2.1 clarification and #2413 release
   checklist, including both unchanged Stage 1 H receipts sealed before
   Stage 2 proof/K, packet-position and digest binding, complete original
   bytes and independent adjudication. At least 10/12 same band **and**
   absolute difference at most five; neither direction above eight;
   zero failed controls or unresolved mechanics, role reversal, missing
   receipt or contradictory rationale. No offsets or averaging. Stop on
   failure. Panel two only after panel one passes unchanged. Two passes
   permit proposing limited review, never automatic release.
