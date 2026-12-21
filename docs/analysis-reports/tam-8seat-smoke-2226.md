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

**Few pairs differ after a two-card swap:** in run 4 five of the eight pairs are the same game in both arms, to the
hash. In exactly those five neither swapped-out card ever shows up in the stored game; in the other three
one of them does. That is correct pairing, and it matters for the plan: a package of two cards leaves most
pairs at zero difference (5/8 here, one seed), so small packages need far more pairs than large ones.

Every run read its stored game logs back and checked: planned seed, tested seat and revision, eight seats,
the seven opponents with their deck hashes in the planned order, terminal state, and the Studio's own
identity check for each pair. The script exits with 1 if one of these fails.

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

"Valid" is the source's own check. Two cards cause most of it: Sanctum Lurker is in 106 of the 139 valid lists and Jace's Machinations in 37.
The pinned engine has no class for them. Eleven more cards appear in one to three lists each. Adding cards
means a push to the engine fork and a new pin, which only the Owner can release. Until then a saved Tam
deck with one of them does not start; replacing the card changes the question the series answers.

## Run plan for the operator

All steps are in SIMULATE, box for paired series. Nothing starts by itself.

**Before the first run**

1. Save A0 and the variant as two confirmed 100-card revisions. The variant changes one package only.
2. Check that the Studio shows both as ready for simulation.
3. Write down seed block, budget and the question in the issue before the run.

**Settings for every step:** Basis (A) = A0, Variante (B) = the variant, Gegnertisch `Precon`, Tischgröße 8,
Method `Estimate`, Worker 1, Partien / JVM 1. Estimate plays the full budget; no interim result ends it.

| Step | Rotation | Budget | Games | Basis-Seed | Time here, one worker | Purpose |
|---|---|---|---|---|---|---|
| 1. Check | off | 8 pairs | 16 | 226000 | 31 min | every starting seat once; is anything missing or failing? |
| 2. Screening, per package | on | 64 pairs | 128 | 226100 | 4.2 h | every starting seat with every tested seat once |
| 3. Confirmation | on | fixed before the start | from the measured spread | 226500 | budget times 118 s per game | only for a package chosen after step 2, with unused seeds |

The time is 118 s per game (run 4; 121 to 128 s in the short runs), measured in a cloud container with four cores. The Owner's PC is not measured:
take the wall time of step 1 there and multiply it by eight before starting step 2. Memory: one game
needs up to 1053 MiB for the engine process; the JVM may use up to 3 GB.

**Order of packages**, each against the same A0 and with the same seeds of step 2:

1. Setup and fixing.
2. Protection.
3. Recovery after a wipe.
4. More payoff cards, only if the budget is left.

**Go on** to the next step only if all planned games are terminal, all pairs are complete and none is
censored. **Stop** and report if a game fails, a pair is censored, the bridge, pilot or pin changes
during the series, or the time limit you set is reached. The stop button acts between games: the running game is finished first. After a stop,
resume continues the same series; the run above shows that the result is the same.

**What step 2 can show.** With 64 pairs over eight seeds the Studio's planning value for the smallest
detectable difference is about 19.6 to 32.5 percentage points. A difference of 5 points needs about 743 to
2044 pairs. Both are assumptions about the spread, not measurements at eight seats. Step 2 therefore finds only
very large effects. A small difference there is "not decided", not "equal".

**Write into the issue after each step:** both revision ids, pin, bridge hash, pilot fingerprint, seeds, planned
and complete pairs, failures per arm, difference with its interval, wall time. Judge the candidate cards'
role fit separately from the result.

## Not measured

- The Owner's saved A0 and variants: `NOT_RUN`. Only the Owner can name them.
- Speed on the Owner's PC, more than one worker for one series, more than one game per JVM at eight seats.
- Early successful planeswalker activations, survival for a full turn cycle and recovery after a wipe:
  `NOT_MEASURED`. The stored logs hold offered and chosen options, not a confirmed chain from cast to
  resolution to loyalty change. No substitute number is given.
- Seven- and eight-seat PLAY stays locked. Pin, qualification records and gates are unchanged.
