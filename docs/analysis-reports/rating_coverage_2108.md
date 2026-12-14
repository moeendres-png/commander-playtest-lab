# Refs #2108 · Working inventory, not production

RC2 with Option A partial V2, six players/B3. This version identifies the
effective research projection, not a certified common evaluator revision
for all historic readings. The review label is retained provenance, not a
claim that every prior reviewer was independent. There is no live tier,
new judgment, change of scale, use of simulations or popularity adjustment.

| Plan and lane | Retain reviewed | Retain single | HOLD | Total |
|---|---:|---:|---:|---:|
| Tam lands | 100 | 301 | 0 | 401 |
| Tam other | 592 | 656 | 0 | 1,248 |
| Chulane lands | 72 | 353 | 0 | 425 |
| Chulane other | 548 | 4,686 | 1 | 5,235 |
| Inventory | 1,312 | 5,996 | 1 | 7,309 |

These are inventory sums, not pooled usage or judgments. 6,687 distinct
Oracle IDs; 7,308 working numbers, not 7,309. Do not recover a replaced
number for the one unresolved slot. Provenance: 7,015 unchanged RC2 rows,
282 surviving partial V1 rows and 12 V2 replacements.

## Reproduce locally

Run from the root with five separately held, authorized inputs in order:

    python scripts/analysis/rating_coverage_2108.py RC2.zip V1.jsonl V2.delta.jsonl oracle.jsonl.gz paper-supplement.json
    python -m pytest -q tests/unit/test_rating_coverage_2108.py

The source hashes in the script identify exact inputs. The program parses
the same bytes it hashes. The per-row tuple is memory-only, sorted by
(deck, Oracle ID, projection version): provenance revision, lane, review,
fact status, action, already-reviewed retention flag and paper provenance.
Only aggregates and digests leave the script. Logical ledger SHA-256:
`558c06bbe02f947b4e74d00d73533c2b3ba3a3011cf8430c9ad506060cdfd448`.
Source changes require a separate reviewed pin set, version and rerun;
never silently refresh or treat missing inputs as empty. Compare changes
by deck and Oracle ID, then inspect differences in faces, facts, rules,
role and scenario before deciding whether a new judgment is necessary.

The dated Oracle snapshot matched names, ordered faces, legal status and
commander colours. The representative printing was digital-only for
21/1,649 Tam and 62/5,660 Chulane pairs. These have affirmative paper
evidence in the separate 2026-12-12 supplement derived from Default Cards
(2026-12-11); the full underlying Default Cards bulk was not independently
replayed. Seven Chulane creatures have explicit empty rules text, costs,
stats and no keywords; two also use the paper supplement. Missing text is
not an empty string. These checks are structural, not a ruling or proof
of present-day legality, ownership, price, play or card support.

## Closure order

1. Preserve all retained rows. Reopen only on substantiated changed facts,
   missing support or contradiction. The nonland HOLD depends on an
   opponent-specific resource count: without an explicit scenario, no
   number. Conditional examples are not a measured distribution.
2. Keep the 5,996 single readings as such. The separate #2396 reread
   diagnostic uses 48 nonlands, six per precommitted cell. Verify custody
   first. No additional unrequested blanket rereads. For any actual
   disagreement follow the frozen escalation rules; never average.
3. Land diagnostics in #2358 remain independent; a panel result neither
   promotes these rows nor releases a prior HOLD. No transfer to other
   player counts, brackets, live tiers or production.

## The one Chulane exception: conditional output, not a missing task

The frozen HOLD has a documented reason. The reference scenario does not
specify how many Islands a legal target opponent controls. At the start
of each of your main phases the ability can trigger if it has not added
mana this turn. Choose one target opponent as the trigger goes on the
stack. Recheck the condition and target on resolution: an illegal sole
target means no resolution. Count that opponent's Islands then, not
everyone's, and not only basic Islands. If taking the optional mana:

| Islands under that opponent's control | Mana added |
|---|---|
| 0 | None from that resolution |
| 1 | One mana of a chosen colour |
| 2 or more | Exactly that many mana, all of one chosen colour |

Casting the permanent during the first main phase misses that phase's
beginning. A later main phase in the same turn can still supply mana
if the permanent is present and the condition holds. Declining or adding
zero does not spend the opportunity. After a positive payout this ability
cannot pay out again that turn. These are separate resource scenarios,
not frequency estimates or a combined judgment. Leave H null, including
in the zero-resource scenario; reopen only with a newly supported fixed
scenario and the required research review.

Basis: pinned Oracle snapshot above and [Comprehensive Rules](https://magic.wizards.com/en/rules),
sections 505, 603.3, 603.4, 605 and 608.2. A targeted trigger uses the
stack; this is a reading of the rules, not an engine run.
