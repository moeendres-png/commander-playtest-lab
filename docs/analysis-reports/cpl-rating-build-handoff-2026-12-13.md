# CPL rating and BUILD handoff • 2026-12-13

Status: review checkpoint, **not a production rating release**. Baseline: `a3ca95148377568c4d5bc58206a4c589d634f3c5`. This is a continuation record, not a transfer of claims. Read [#2108](https://github.com/moeendres-png/commander-playtest-lab/issues/2108), [#2272](https://github.com/moeendres-png/commander-playtest-lab/issues/2272), [#2310](https://github.com/moeendres-png/commander-playtest-lab/issues/2310), and [#2314](https://github.com/moeendres-png/commander-playtest-lab/issues/2314) for current scope before starting overlapping work.

## Decision contract

- Present independent card strength first and deck fit separately. Treat inclusion and guide recommendations as descriptive evidence, never as strength, a hidden tie-break on H, or a tier. Preserve source, cohort, denominator, date, and any known seat count. Keep B3/B4/B5 and different sampling frames separate; a missing observation is not zero. Simulations stay separate from the rating and usage paths.
- Rate collection and prospective purchases by the same rubric within each deck. Keep TAM and Chulane distinct. TAM prioritizes walker plans. Chulane prioritizes ramp, landfall and card advantage, with no infinite-loop primary win plan. The 4–8-player evaluation scope does not imply numeric calibration at each seat count.
- Apply Chulane's €5 cutoff only to confirmed non-owned cards strictly above the threshold; never penalize already owned cards or assume a missing price. Cardmarket and Scryfall are distinct sources; region is only shown if supplied by the source.
- Keep the original reading, factual basis, deck-specific conditions, reviewer, adjudication, and release status distinct. Where readings differ, choose a documented reading with a reason or record a specific hold. Do not average. Verify input and result by frozen roster, deck, Oracle identity and exact evaluated face; local sample/ballot labels are not join keys.

## Rating state and attribution

| Scope | Evidence as of this checkpoint | Attribution / limits |
| --- | --- | --- |
| TAM, 1,649 eligible identities | 1,248 nonland plus 401 with land faces; all have a reasoned provisional H. 274 disputed rows adjudicated (242 nonland, 32 land); 16 targeted decisions tracked separately. Of the 1,649, 1,037 are explicitly single readings. | Astra 6.3 Medium led the contract, consistency checks, adjudication and consolidation. Sol 6.2 contributed distinct readings and checks; that does not make every card a double review. |
| TAM land-study continuation | 32 distinct fresh land readings; zero overlap with the 32 disputed land rows. 352 mechanics fields matched the reference. | Sol 6.2 made the new readings; Astra 6.3 checked the join and the comparison. Earlier Gemini artifacts are separate in [#2358](https://github.com/moeendres-png/commander-playtest-lab/pull/2358); mechanical validation is not tier calibration. No regenerated ballot is attributed to a previous seal. |
| Chulane, 5,660 eligible identities | First 807 new H judgments have individual reasons and passed structure checks. Of 60 selectively read again, 35 were close and 25 required an explicit decision; these are not an agreement estimate for the whole corpus. 144 historical diagnostics are separate. | Sol 6.2 contributed the new readings; Astra 6.3 led validation and the 25 adjudications. The remaining nonland pass and a separate 405-card new land pass are active; no release from this block. |
| Chulane historical join correction | Four diagnostic sets reused local labels differently. At least one link was wrong for each of 48 cards (45/48 A, 46/48 B). Corrected by deck, study, Oracle identity and exact face, preserving each local label. The other 96 historical rows matched both originals. All 144 are disjoint from the 5,079-card C1 roster; the already delivered 807 rows were matched to their source ballots and none was affected. | Astra 6.3 found and corrected the historical index. Original ballots and exported scores were not edited by this correction. |

See the [method decision](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7670398860), [TAM audit result](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7673097494), and [historical provenance index](rating-research-provenance-2026-12-13.md). The public record deliberately excludes source inputs, card-level ballots tied to private selections, personal records, and unpublished packages. Private deliverables exist; this file is not independent verification of those artifacts by a public reader.

## BUILD and serial merge queue

| Work | Evidence and model attribution | State |
| --- | --- | --- |
| [#2362](https://github.com/moeendres-png/commander-playtest-lab/pull/2362) Unsaved navigation | Astra 6.3 BUILD lane; independent checks and exact CI documented on the PR. | Merged; changes do not imply production qualification. |
| [#2361](https://github.com/moeendres-png/commander-playtest-lab/pull/2361) Deck-check availability and safe Retry | Astra 6.3 BUILD lane; independent scoped Chromium check; 17 applicable jobs passed on exact `9773e5972ac31bad627909f78235742a7f5da945`; exact-main admission not run for the PR. | Merged at this checkpoint's baseline. |
| [#2363](https://github.com/moeendres-png/commander-playtest-lab/pull/2363) Wishlist | Sol 6.2 independent scoped review, including clipboard and export boundaries; after main moved, 184 targeted Python tests passed on the recomposed files. | `8a9d53ab698b18b4248368c5600e31fb663c51d8`, awaiting current-base CI. |
| [#2357](https://github.com/moeendres-png/commander-playtest-lab/pull/2357) Finder usage presentation | Independent scoped review; 28 targeted Python tests passed after main moved. No extra model attributed here without a retained reviewer record. | `2e78a3e9f91286c3bfa45620ac9034c16fcdf192`, awaiting current-base CI. |
| [#2364](https://github.com/moeendres-png/commander-playtest-lab/pull/2364) Keyboard and quantity focus | Astra 6.3 implementation; Sol 6.2 independent scoped browser review; 19 targeted Python tests after recomposition. | `1ebd8b2975eef4585273cbb4d4cb51dac20b4754`, awaiting current-base CI. |
| [#2365](https://github.com/moeendres-png/commander-playtest-lab/pull/2365) Compact BUILD layout | Astra 6.3 local browser run and change; Sol 6.2 independent diff and targeted tests, not an independent browser rerun. | `acde38ae3bf0373f6dca0dbead339b22771a6b1b`, awaiting current-base CI. |
| [#2328](https://github.com/moeendres-png/commander-playtest-lab/pull/2328) Tier List itself | Astra 6.3 candidate distinct from #2357; removes usage grades from the view, clears counts after a failed refresh, keeps unknown and observed zero distinct, and preserves independent H. Local: 663 targeted Python, 28 JavaScript, and simulated-data browser at 1366 and 390. | Candidate only; independent Fresh-Eye and exact CI pending. Original PR not superseded yet. |
| [#2354](https://github.com/moeendres-png/commander-playtest-lab/pull/2354) and [#2334](https://github.com/moeendres-png/commander-playtest-lab/pull/2334) | Public diagnostic document and paired-result identity, respectively. Neither enables live ratings or proves an engine run. | `a660202d02b247f64dc845b0ddc89359f9617809`, `1ac5a20ea17e138f6c69fce35da0c585950ed481`, awaiting current-base CI. |

The retained GitHub timeline is authoritative once branches move; this is a dated checkpoint. No model is assigned to an old artifact simply because it was rechecked by that model. A build result for synthetic local inputs is not a full native-game test.

## Next checks, in order

1. Continue uniquely assigned Chulane first passes, then reconcile selected disputes and replay the deterministic mechanics controls. Count the eligible roster, usable first readings, paired reviews, holds, and exclusions separately; never add historical rows to new coverage. Independent calibration by role and seat scope remains open.
2. Keep the public live rating gate closed until an independently reviewed release artifact matches the allowed roster and the accepted method. Validate malformed input, missing/duplicate IDs, wrong face, wrong deck and unknown evidence; never infer ratings from a green CI run.
3. Re-verify latest main and exact PR heads, then merge serially only after scoped independent review and required CI. Re-run checks if a shared file has to be recomposed. The larger Navigator and native-game qualification are separate; no XMage pin change here.

Refs #2108, #2272, #2310, #2314.
