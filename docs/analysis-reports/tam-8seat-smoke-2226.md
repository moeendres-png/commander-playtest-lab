# Tam at eight seats: native paired smoke and bounded run plan (#2226)

2026-12-21. Class: `SIMULATED_RESULT` on the real XMage engine, `LOCAL_OBSERVED`, no CI credit and no
qualification. The runs show that the path works. They say nothing about which list is stronger.

## Result

The Studio's own route (`POST /api/simulations/paired`, mode Estimate) plays Tam at eight seats from start to
stored result, and the same plan gives the same games again.

| Run | Games terminal | Pairs complete | Censored | Wall time | Largest engine process |
|---|---|---|---|---|---|
| 1. two seeds (2226, 2227), Tam in seat 1 | 4/4 | 2/2 | 0 | 482 s | 1053 MiB |
| 2. the same plan again | 4/4 | 2/2 | 0 | 502 s | 1003 MiB |
| 3. the same plan, cancelled and resumed | 4/4 | 2/2 | 0 | 511 s | 1036 MiB |
| 4. one seed (2226), Tam in each of the eight seats | 16/16 | 8/8 | 0 | 1887 s | 1012 MiB |

**Repeatable:** each of the four games of runs 1, 2 and 3 has the same transcript hash in all three runs, and
the two games run 4 shares with them have it too. In run 3 the cancel arrived after the first game; the second
game was finished, then the series stood at 2 of 4 games and the resume played only the rest. Run 4 ran at the
same time as runs 1 to 3 on the same machine.

**No difference between the lists was seen, and none could be:** Tam won none of the games in either arm (0/8 per arm in
run 4, 0/2 per arm in runs 1 to 3, which are the same games). All 8/8 pairs of run 4 are ties. This is no
strength claim, but it matters for the plan: the Studio's planning figures assume a win rate of 12.5 % at eight
seats, and where a list almost never wins, the winner separates two lists badly.

Five of those eight pairs are even the same game in both arms, to the hash. In exactly those five neither
swapped-out card ever shows up in the stored game; in the other three one of them does. The pairing holds
everything else fixed.

Every run read its stored game logs back and checked: planned seed, tested seat and revision, eight seats,
the seven opponents with their deck hashes in the planned order, one pin, bridge and pilot for all games, a
terminal state with a winner and a transcript hash, and the Studio's own identity check for each pair. The script exits with 1 if one of these fails.

Script: `scripts/analysis/native_8seat_paired_smoke_2226.py`. Stored results with deck hashes and transcript
hashes: `docs/analysis-reports/tam-8seat-smoke-2226/`.

## What was bound

- Engine pin `a321e213c9bec166544153675ec720fcb0fa5b94`; bridge jar SHA-256
  `2f7310ab6d018af1bd9ab6bb763997768734f5856eab4b4111ed3ddaf8c1d637`, built from the source on `main`. The bridge
  is ahead of the sealed one, so every series carries `BRIDGE_AHEAD_OF_QUALIFICATION`.
- A0: the public list 26489515 (reported bracket 3) from `data/research/tam_evidence_20261211/`. Variant:
  Radstorm to Arcane Signet and Savor the Moment to Farseek. **This is not the Owner's saved deck**, which was
  not available in this environment.
- Opponents, in this order: Lorehold Spirit, Animated Army, Token Triumph, Veloci-Ramp-Tor, Blood Rites,
  Divine Convocation, Temur Roar. They are infrastructure controls, not a bracket 3 or 4 field.
- One worker, one game per JVM, a disposable store.

The precons have a deck hash but no Studio revision. The Studio therefore reports the identity acceptance as
`UNKNOWN` for the missing `expected_opponent_revision_id`, and nothing else. For the qualified level this
stays open.

## Which Tam lists the engine accepts

Counted per reported bracket over the public lists, never added into one cohort. "Ready" means that the
Studio accepts every card of the list for a series.

| Reported bracket | Lists | Valid 100 cards | Ready |
|---|---|---|---|
| 1 | 1 | 1 | 1/1 |
| 2 | 18 | 18 | 4/18 |
| 3 | 72 | 61 | 8/61 |
| 4 | 26 | 24 | 3/24 |
| 5 | 3 | 3 | 1/3 |
| not stated | 35 | 32 | 8/32 |

"Valid" is the source's own check. Two cards cause most of the gap: Sanctum Lurker is in 106 of the 139 valid
lists and Jace's Machinations in 37. The pinned engine has no class for these two. Eleven more cards that a
series refuses appear in one to three lists each. Adding cards
means a push to the engine fork and a new pin, which only the Owner can release. Until then a saved Tam
deck with one of them does not start; replacing the card changes the question the series answers.

## Run plan for the operator

All steps are in SIMULATE, box for paired series. Nothing starts by itself.

**Before the first run**

1. Save A0 and the variant as two confirmed 100-card revisions. The variant changes one package only.
2. Open each of the two revisions and read the readiness box: it must say that all deck cards are OK (n/n). The
   box covers only the open deck, and its overall state also reacts to candidate cards outside the deck. A
   series with a missing card is refused at the start.
3. Write down seed block, budget and the question in the issue before the run.

**Settings for every step:** Basis (A) = A0, Variante (B) = the variant, Gegnertisch `Precon`, Tischgröße 8,
Method `Estimate`, Worker 1, Partien / JVM 1. Estimate plays the full budget; no interim result ends it.

| Step | Rotation | Budget | Games | Basis-Seed | Time here, one worker | Purpose |
|---|---|---|---|---|---|---|
| 1. Check | off | 8 pairs | 16 | 226000 | 31 min | every starting seat once; is anything missing or failing? |
| 2. Screening, per package | on | 64 pairs | 128 | 226100 | 4.2 h | every starting seat with every tested seat once |
| 3. Confirmation | on | 256 pairs | 512 | 226500 | 16.8 h | one package chosen after step 2, with unused seeds |

The time is 118 s per game from run 4 in a cloud container with four cores, with a second series running beside
it for most of the time (runs 1 to 3: 121 to 128 s). The Owner's PC is not measured: take the wall time of step 1
there, multiply it by 8 for step 2 and by 32 for step 3. Memory: the engine process needed up to 1053 MiB for one
game; the JVM may use up to 3 GB.

**Order of packages**, each against the same A0 and with the same seeds of step 2:

1. Setup and fixing.
2. Protection.
3. Recovery after a wipe.
4. More payoff cards, only if the budget is left.

**Go on** after each step only if all planned games are terminal, all pairs are complete and none is censored.

- After step 2, if A0 won none of its 64 games: stop. The winner cannot separate the packages at this table, and
  more pairs of the same kind do not help. Report it and choose another question or table first.
- Step 3 only for the one package with the largest positive difference in step 2, and only if that is at least
  9 percentage points. Below that, 256 pairs cannot be expected to confirm it: report "not decided".
- Only step 3 counts for the decision. Do not add the pairs of step 2 to it.

**Stop** and report if a game fails, a pair is censored, or the bridge, pilot or pin changes during the series.

**A stop in the middle gives no result.** Estimate plays all games of A first and then all games of B. In step 2 the
first complete pair therefore appears only after about half the time (2.1 h here), and a failure in B shows up
only in the second half. The form has no time limit: the operator has to watch the clock and press
"Nachtlauf abbrechen". The running game is still finished. "Serie fortsetzen" continues later with the missing
games; run 3 shows that the result is the same. Start step 2 or 3 only with the full time available, or
plan the continuation.

**What the steps can show.** The Studio's planning values for the smallest detectable difference:

| Pairs (rotated) | Games | Smallest detectable difference |
|---|---|---|
| 64 | 128 | 19.6 to 32.5 percentage points |
| 256, the most the page offers at eight seats | 512 | 8.7 to 14.4 |
| 1000, the most the route accepts | 2000 | 4.3 to 7.1 |

A difference of 5 points needs about 743 to 2044 pairs and cannot be chosen in the page. All of this rests on
assumptions about the spread and on the 12.5 % win rate, not on measurements at eight seats. A small difference is
"not decided", never "equal".

**Write into the issue after each step:** both revision ids, pin, bridge hash, pilot fingerprint, seeds, planned
and complete pairs, failures per arm, difference with its interval, wall time. Judge the candidate cards'
role fit separately from the result.

## Not measured

- The Owner's saved A0 and variants: `NOT_RUN`. Only the Owner can name them.
- Speed on the Owner's PC, more than one worker for one series, more than one game per JVM at eight seats.
- Early successful planeswalker activations, survival for a full turn cycle and recovery after a wipe:
  `NOT_MEASURED`. The stored event log has casts, zone changes, added counters and destroyed permanents, but in
  the game checked (seed 2226, A0, seat 1) no event for an activated ability, for an ability resolving or for
  removed counters. A successful activation can therefore not be read off directly, and no evaluation was written for
  the rest. No substitute number is given.
- Seven- and eight-seat PLAY stays locked. Pin, qualification records and gates are unchanged.
