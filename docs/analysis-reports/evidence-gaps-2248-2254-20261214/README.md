# Evidence gaps for the two card finders — Refs #2248 #2254

Research-only curation for Dot. This package does **not** import data into
Studio, activate a ranking, change a card judgement, or merge anything.
#2407 remains on HOLD; its ledger is treated as an unattested lead list, not
as admitted evidence.

## Source lock

- Repository: `moeendres-png/commander-playtest-lab`
- Claim basis: `68718aac689767e9ef37bf5116a6f6eed69b0edf`
- Main rechecked during curation: `566d5bb0dbe502ef1bab7047ccf264a8435bd872`
- Claim: #2248 comment `7704776245`, #2254 comment `7704776908`
- Branch: `research/evidence-gaps-2248-2254-20261214`

## Thresholds kept unchanged

- Cohort admission requires `N >= 20`, complete lists, deduplication, and
  independently attested primary-plan evidence.
- A card occurrence needs `n >= 2` before it can contribute.
- Existing #2254 weights remain B3 `1.0`, B4 `1.5`, B5 `2.0`, damping `20`,
  guide contribution capped at `+0.25`; this package applies none of them.
- Lift is only `AB * N / (A * B)` inside one sufficiently evidenced cohort,
  with `N >= 20` and `AB >= 2`. Lift is co-occurrence, never card strength.
- B3/B4/B5 and EDHREC/Archidekt/Playgroup/guides/tournaments stay separate.
  Cross-source duplicates are marked, never added.

## Register scope and status taxonomy

Deck-lead rows cover B4/B5 only. B3 is represented by cohort and
card-evidence summaries, not by individual deck rows; in particular the
104 Chulane B3 HOLD leads are counted above but not listed as deck rows.
Status describes the evidence state, never admission by itself; admission
is only `threshold_qualified=true` after every gate passes.

- `recorded`: a source fact was captured; it is not admitted evidence
  unless `threshold_qualified=true`.
- `unknown`: a source exists, but bracket, plan, identity, or duplicate
  classification is unresolved.
- `source_missing`: no usable source capture exists for the slice.
- `not_loaded`: an aggregate denominator is known, but card-level rows are
  not loaded or not admitted for the decktype slice.
- `not_displayed`: the public API/UI exposes no such card slice.
- `sample_too_small`: the denominator, or the independently attested
  subset, is below `N >= 20`.
- `mixed_plan`, `excluded`, `theory_list`, `duplicate`: lead-level
  classifications; duplicates are marked and never added.
- `measured_zero`: only a real denominator with `n=0`; none was found.

`source_rows_recorded` counts rows present in a source snapshot. It is not
observed inclusion coverage and must not be read against
`candidate_oracle_ids` as a coverage rate.

## Counts by source and bracket

### Tam, the Possibility — planeswalker Superfriends

| Source | B3 | B4 | B5 | Reading |
|---|---:|---:|---:|---|
| Archidekt composition | 61 | 23 | 3 | B4 primary-plan prose only 2/21 claimed; B5 thin |
| Archidekt explicit plan subset | unknown | 2 | none attested in reviewed lists | `28468515`, `27266873`; not a cohort; not a measured usage zero |
| EDHREC aggregate | 769 | 209 | 10 | category-capped, decktype-unfiltered |
| Playgroup card slice | not displayed | not displayed | not displayed | no public card endpoint/filter |
| Tournament context | — | — | 6 entries / 4 pilots | 5 Superfriends-led entries, 3 independent pilots, 1 mixed |
| Guides/references | Draftsim | FoilTilt, NerdLeagues | none admitted | guide evidence, not denominators |

TAM B4 claimed-list audit: 2 explicit author descriptions, 10 title/tag
leads, 7 without an unambiguous plan signal, 1 mixed Combo tag, 1 theory
list. `27517582` is a cross-source duplicate. FoilTilt and NerdLeagues are
references, not cohort members. No measured zero was found.

### Chulane, Teller of Tales — Ramp / Landfall / card advantage

| Source | B3 | B4 | B5 | Reading |
|---|---:|---:|---:|---|
| Archidekt composition/non-combo screen | 49 | 13 | 1 | B4/B5 thin; primary-plan prose unattested |
| EDHREC aggregate | 763 | 697 | 232 | category-capped, decktype-unfiltered, combo included |
| Playgroup card slice | not displayed | not displayed | not displayed | no public card endpoint/filter |
| Tournament context | — | — | 83 entries / 81 tournaments | repeat pilots and primary-loop separation unresolved |
| Other discovery | — | DeckCheck AI leads; EDHTuner aggregate 6 | EDHTuner aggregate 2 | 10-deck aggregate, bracket for remaining 2 not captured; no author plan/ID dedupe |
| HOLD ledger leads | 104 rows | 50 rows | 3 rows | not admitted; register deck rows cover B4/B5 only |

Scope of the HOLD counts: the whole ledger has 245 rows, 122 marked
confirmed, and seven confirmed rows contradict themselves on the same
numeric field. The Chulane subset is 157 leads (104 B3, 50 B4, 3 B5), of
which 39 are marked confirmed, six confirmed Chulane rows are
self-contradictory, and 100 are Archidekt rows. The figure 106 is confirmed
Archidekt rows across both commanders, not Chulane alone. None of these
rows binds the full source/Oracle/plan evidence required for admission.
Eleven Chulane content-hash groups occur in both Archidekt and the EDHREC
corpus; six are B3 and therefore outside this register's B4/B5 deck-row
scope, and the five B4/B5 EDHREC copies are marked `duplicate` here.
An incidental combo does not exclude a Chulane list. A forced infinite-loop
primary plan is outside this cohort. Mechanical feature counts alone do not
prove that primary plan.

Chulane B4 has credible open landfall/value discovery leads, but still no
admissible `N >= 20` cohort: Archidekt verified non-combo is 13, so seven
more equally defined, deduplicated, intent-checked lists would be needed.
Chulane B5 has no admissible open guide or cohort evidence in this curation;
Archidekt verified non-combo is 1 and the reviewed cEDH guides/archetype
lines are loop-primary, so the correct state remains unknown/not collected,
not weak and not replaceable by B3/B4. Bracketless Chulane guides stay
guide-only. A combo-screen mirror lists 90 Chulane combos in 25 ways;
combo presence alone does not prove a loop-primary plan.

## Card evidence and prices

`register.jsonl` contains cohort rows, deck-lead rows, card-evidence
summaries, guide/combo rows, and price-status rows. Card-level rows are not
admitted in this package where Oracle binding, category caps, or the
primary-plan cohort remain unresolved. Missing, not loaded, and not
displayed are distinct from a measured zero.

Budget highlighting, if Dot later admits it, must happen after Oracle-ID
deduplication and must distinguish native from estimate evidence. TAM native
Cardmarket trend values stay local and are never committed; printing, finish,
product, and guide date are required. Scryfall EUR values are estimates with
printing/finish/snapshot date. Unknown is never free. Chulane displays no
prices under current policy. No private ownership join is included.

## Files

- `register.jsonl` — curated gap register.
- `manifest.json` — source and package manifest with SHA-256 values.
- `scripts/analysis/validate_evidence_gaps_2248_2254.py` — reproducible validator.
- `tests/unit/test_validate_evidence_gaps_2248_2254.py` — negative controls.

Validate with:

```bash
python scripts/analysis/validate_evidence_gaps_2248_2254.py \
  docs/analysis-reports/evidence-gaps-2248-2254-20261214/register.jsonl \
  --manifest docs/analysis-reports/evidence-gaps-2248-2254-20261214/manifest.json
```

## Remaining unknowns for Dot

1. TAM B4: reconcile 23 composition lists versus 21 claimed lists and obtain
   first-party plan evidence plus latest-revision binding for at least 20
   independent lists, or keep the cohort thin.
2. TAM B5: tournament existence proof only; no independent `N >= 20` cohort.
3. Chulane B4/B5: independently review mixed/loop-suspect leads and resolve
   the HOLD ledger contradictions before any denominator is admitted.
4. Playgroup: no documented public card-level commander/decktype/bracket API.
5. Prices: native TAM coverage and budget thresholds remain unknown locally;
   no price values are in this package.
