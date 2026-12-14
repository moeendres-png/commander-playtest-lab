# Refs #2108 · What remains open after the partial review

## Reuse decisions, not another full rating wave

At main `d2f2ffd9ba4387a289db55e4a25c46cbab0ffbd3` the [coverage ledger](rating_coverage_2108.md)
retains 1,312 reviewed and 5,996 single readings. These 7,308 working numbers
plus one conditional null cover 7,309 deck-specific slots, not 7,309 distinct cards.
Carpet of Flowers remains a conditional explanation, not zero or a fabricated
average across opponents. Continue serving the research-only comparison and
status labels. This is not a production tier list. No price, use, deck fit or
simulation in H. No result here applies beyond 6P/B3.

The [original receipt decision](https://github.com/moeendres-png/commander-playtest-lab/pull/2358#issuecomment-7694383549)
supersedes the former missing-byte concern. Preserve the Chulane direct-land
P2 diagnostic PASS (10/12 joint) and historical TAM P1 and P2 HOLD (P2 4/12,
one reader higher 12/12). Do not rerun or rescale either panel. Neither the
TAM result nor the null requires repeating all nonland judgments. The separate
[48 nonland QA cases](option_a_followup_2108.md) are precommitted, not dispatched.
The post-custody diagnostic cannot verify isolation, authenticate readers, or
authorize any new ballot. Its draw hash binds deck, derived stratum and identity
in order, **not** baseline, actual screen or assignment; require those independently
bound and verified per the preregistration before calling it.

## Why enlarging the deck-list corpus cannot rescue this design

Use the [fixed class predicates](https://github.com/moeendres-png/commander-playtest-lab/blob/5837e7ddabd44a5950a7afb47b5f284baadbf087/docs/analysis-reports/tam-land-calibration-2358.md)
and [global exposure policy](https://github.com/moeendres-png/commander-playtest-lab/pull/2413#issuecomment-7694867026).
Drop all eligibility filters except normal layout and the two necessary text
predicates. Remove **only** RC2 exposure, across both decks. This superset gives
an upper bound even without checking legality, paper, role, entry flags, external
archives, reserved cases, control suitability or other trials. It is not a claim
about every possible land or another Oracle revision.

Run this private aggregate replay with Python 3, passing the pinned gzip JSONL
and then the public RC2 ZIP as positional arguments. No keys or ballots.

```python
import gzip, hashlib, json, re, sys, zipfile
from pathlib import Path

src, rc = map(Path, sys.argv[1:])


def require(value):
    if not value:
        raise ValueError("STOP: source mismatch")


require(
    hashlib.sha256(src.read_bytes()).hexdigest()
    == "e859b6af5e03d46539f0635d718cfdc6716ce03c8cef7f7d32454de8f36c680d"
)
require(
    hashlib.sha256(rc.read_bytes()).hexdigest()
    == "b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499"
)
with zipfile.ZipFile(rc) as z:
    seen = {
        json.loads(line)["oracle_id"]
        for d in ("tam", "chulane")
        for line in z.read(d + ".jsonl").splitlines()
    }
simple, timed, all_ids = set(), set(), set()
with gzip.open(src) as f:
    for line in f:
        x = json.loads(line)
        oid = x["oracle_id"]
        require(oid not in all_ids)
        all_ids.add(oid)
        if x["layout"] != "normal":
            continue
        t = re.sub(r"\{[WUBRG]\}", "X", x.get("oracle_text") or "")
        if t in (
            "({T}: Add X or X.)",
            "{T}: Add {C}.\n{T}: Add X or X. This land deals 1 damage to you.",
        ):
            simple.add(oid)
        if "This land enters tapped." in t and ("Cycling {3}" in t or "surveil 1." in t):
            timed.add(oid)
require(len(all_ids) == 39412 and len(seen) == 6687 and seen <= all_ids)
for group in (simple, timed):
    print(len(group), len(group & seen), len(group - seen))
```

Observed (total / RC2 overlap / at most remaining): straightforward 20/20/0;
timing 22/20/2. Even one 4/4/4 panel cannot be filled. Two need eight per class:
at least 8 + 6 = 14 short globally, before any conditional shortfall. In the
narrower original eligible pool, 0/2/2 gives a shortfall of at least 20.
Additional exclusions can only reduce capacity. Reopen that route only if
genuinely new identities pass the original process with independently verified
provenance and sufficient controls. Do not fill gaps by changing the class mix.

## Proposed smaller QA experiment · separate preregistration · NOT_RUN

Question: can an explanation distinguish a useful non-green pip, delayed
availability and damage from paying life? This checks explanation consistency,
not rating reliability. Use only newly authored fictional scenarios, no real
IDs, numerical H, rank, prior responses or control labels. Do not mix with
the 48-case campaign or credit any result toward real-land panels.

- Freeze three contrasts before collecting outputs: repeatable U versus G,
  identical G/U choice entering tapped versus untapped, and G/U with one damage
  after colored activation versus one life as an activation cost. Each source
  is otherwise free, usable once per untap, with no external modifiers.
- For each contrast use both alternatives against two independent requests
  (G, U): 12 unique scenarios. Hold the source from entry through the next
  normal untap. Start each scenario at ten life. Record requested pip available
  immediately and after untap, plus life paid and damage separately for each
  successful use. No optional action if a requested pip cannot be produced.
  A non-green source can serve U; one lost window is not a permanent failure.
- Before any dispatch, precommit exact prompts, answer tables, order shuffles,
  rubric and hashes, two verified isolated readers and separate custodian.
  Bind complete original output bytes before opening. If isolation, authorship,
  matching inputs or verification fails, stop. No substituted scenarios.
- Require 12/12 exact rows per reader against independently checked expectations,
  with the distinction explicit in each rationale. Any disagreement stops the
  affected explanation family for manual correction; preserve originals and
  report each family separately out of four. Even a perfect run validates only
  those fictional explanation cases. No dispatch, production authority, blind
  calibration credit or historical verdict change follows from merging this note.
