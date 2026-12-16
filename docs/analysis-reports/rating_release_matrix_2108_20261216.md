# #2108 · Release inventory on 16 December 2026

**STOP.** The Owner authorized import conditional on demonstrated qualification.
The evidence at Main `2192d75aed06f47ee2edd57d52eb2e76d9a0de17` does not meet it.

## Public working set

Run `python -m scripts.analysis.rating_release_matrix_2108` from the checkout.
Exit 1 records the historical hold. Exit 2 indicates unavailable or changed inputs.
The tool has no approval path. Normal and optimized runs emitted identical JSON
(SHA-256 `31bb3efcee6d4c1d34e065597a5276035140284c6ddbf2a2ad27f3c6f001e9ec`).

| 6 seats, B3 | Numeric / slots | Reviewed label | Single label | HOLD |
|---|---:|---:|---:|---:|
| TAM | 1,649/1,649 | 692 | 957 | 0 |
| Chulane | 5,659/5,660 | 620 | 5,039 | 1 |

The two rosters share 622 Oracle IDs and contain 6,687 distinct IDs in total.
Review labels do not certify independent custody. Carpet of Flowers requires an
opponent-specific resource scenario. Retain the null. The 922 historical Chulane
records at four seats are a different scope. The historical family check remains
UNKNOWN. The matrix lists each requested bracket at six, seven and eight seats.
Only two of these 18 cells have this public working set. Missing counts remain
null. Neither B4/B5 inclusion nor other seat counts supply H. B2 is excluded.

[Private V18 report](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7763122246):
TAM 4,345/4,365 numeric in focused views, Chulane 1,836/1,837. The broader TAM
union has 4,576/31,552 numeric, 20 protected and 26,956 unassessed. These are
reported figures. Private originals were unavailable for replay. Do not combine
them with the public set or treat them as independent qualification.

## Freshness and capacity

The archived C3 and C4 joint counts are 12/12 and 11/12 respectively against
a minimum of 10/12 in the same band and within five points. Each panel had
one strictly higher A and two strictly higher B, below the limit of nine.
[Prior TAM evaluations](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7756917028)
affected 1/12 and 2/12 respectively. These reported counts are distinct from
the independently reproduced C4 overlap with Blooming Marsh in public batch 1d.
The older name-only check misses the batch field `card_name`. The new check
requires both name and Oracle ID. No overlap in just these four public batches
would establish no more than disjointness from those batches. **0/2 fresh panels.**

New public-source check using the [16 December Oracle export](https://data.scryfall.io/oracle-cards/oracle-cards-20261216100247.jsonl.gz)
dated 10:02:47 UTC, 25,591,694 compressed bytes, SHA-256
`f5df321812cdc6f9fe5a812c03ad8a1aef9e8b7805a9f4453f412a8638de209e`.
This separate capacity check leaves the historical source locks untouched.
All 6,687 Studio IDs were found among 39,415 unique catalog IDs.

| Fixed text predicate | Catalog matches | Already in Studio | Remaining after Studio | Remaining after batches 1a–1d | Needed |
|---|---:|---:|---:|---:|---:|
| Straightforward | 20 | 20 | 0 | 0 | 8 |
| Timing | 22 | 20 | 2 | 0 | 8 |

To reproduce, use the normal-layout predicates in [the scope audit](rating_scope_2108.md)
verbatim on the new gzip after verifying its digest and unique IDs. Subtract the
union of keys of `card_assessments.snapshot` for both decks, then the union of
`entries[].oracle_id` from the four pinned files in the new script (122 distinct IDs).
Both residual timing IDs already occur in these batches. These are upper bounds
for those fixed predicates, before further eligibility exclusions. Conditional
capacity was not re-estimated. Two panels need four per class each. At least
16 additional unexposed identities across the two deficient classes are needed.
Changing a name, repeating a ballot or expanding deck usage cannot supply them.

## Before any dispatch

The [48-case nonland first read](first_read_2108.md) remains NOT_RUN. The separate
[follow-up](option_a_followup_2108.md) also requires external custody. This shared
workspace cannot establish separation of reader histories, files or families.
Require an external custodian, independently pinned original bytes, two isolated
reader families, a separate semantic reviewer and receipts before evaluation.
No live packets were sent. No numerical estimate of qualified cards is available.

The [active decision](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7670398860)
keeps usage, price, guides and simulation outside H. Older composite formulas
do not authorize production. No S–F tiers, production import or live acceptance
follow from this report.

## Studio check at 2560 × 1440

The Owner [confirmed on 16 December](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7785830021)
that Deck-Fit explains role, conditions and limits separately from usage.
The rating alone determines a tier after qualification.

Chromium on the actual local Studio routes at `297b968f42`, German locale,
empty temporary data directory, external requests disabled. Both API responses
declared `evidence_only`, six players and bracket 3. Both pages showed working
judgments without a live rank. Collection and image data were unavailable.
These are screenshots of the current hold, with no production acceptance credit.

- [TAM](rating_release_matrix_2108_20261216/tam.png) — search for Teferi and
  select the first result. The usage area is separate from the working number.
- [Chulane](rating_release_matrix_2108_20261216/chulane.png) — search for
  Carpet of Flowers. The unresolved case retains HOLD and its scenario limit.
