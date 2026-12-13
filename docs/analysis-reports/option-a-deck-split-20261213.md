# Option A: separate priority intake by deck, 2026-12-13

Refs #2108. **Inputs only.** No new judgments, score changes, live import, qualification or external review claimed.

## Why this amendment exists

The original priority manifest correctly selected the roster but hashed both decks into a single sequence. Its six packets all mixed commanders. Reproducing the exact prior six input hashes from the pinned Scryfall bulk confirmed this independently. No second-reading outputs were present on the inspected branch at intake. This does not prove that no private reads exist. Do not assign any later-discovered mixed readings to these packets.

The updated protocol preserves the selection, score anchors and source archive, but partitions the same deck-card keys by commander before sorting. The commander context is explicit: TAM planeswalkers and loyalty support; Chulane ramp, landfall and creature-card advantage without a forced infinite win plan. The sole reference is six players at B3. Neither this context nor the selection threshold is a deckbuilding requirement.

| Deck | Eligible | Single | H at least 80 | Direct screen and H at least 70 | Both | Priority union | Single outside union |
|---|---:|---:|---:|---:|---:|---:|---:|
| TAM | 1,649 | 1,072 | 92 | 32 | 9 | 115 | 957 |
| Chulane | 5,660 | 5,218 | 106 | 86 | 13 | 179 | 5,039 |

All three middle columns use only single readings. These 294 keys cover 278 distinct Oracle IDs: 16 occur in both deck contexts. Nine selected entries have multiple faces. The two TAM packets contain 58 and 57 entries; the four Chulane packets contain 45, 45, 45 and 44. Every deck-card key appears once. Do not add independent deck contexts as if they were distinct cards.

## Reproduction

Base: `30c2b19116421e22d1624feec5723ff3c14f3153`. The two JSON manifests contain source hashes and input receipts, not live ratings. The SHA-256 of `priority_manifest_v2.json` is `16b2f96edf841624b41efb54ba653d7e9e82e1af80e7a369043ba1a7c697ea95`.

Run from the repository root with the archived gzip file identified in the manifest. Set ORACLE_GZ to its local path and PRIVATE_OUT to an empty private scratch directory outside the checkout. V1 must be the exact original priority manifest from the Option A branch (SHA-256 `b4375abfc6497a0d3f374f28b6e012e78021d76bc247ec4c01b002315052f552`). V2 is the published deck-split manifest. Keep uncompressed Oracle facts and raw responses out of Git.

```sh
ZIP=data/research/tam-chulane-judgments-20261213/research-judgments.zip
python scripts/analysis/option_a_split.py "$ZIP" "$V1" "$ORACLE_GZ" "$PRIVATE_OUT"
cmp "$V2" "$PRIVATE_OUT/priority_manifest_v2.json"
python scripts/analysis/option_a_check.py "$ZIP" "$V1" "$V2" "$PACKET" "$SEALED_JSONL" "$RECEIPT_SHA256"
```

The packet generator validates the source and recomputes the original mixed hashes before emitting the amended packets. The checker accepts only a registered packet and an output matching an independently recorded digest. It does not authenticate a reader or prove the reading was blind.

## Reading and adjudication

Each reader gets one packet only in a fresh context. Do not give readers this report, either manifest, the original judgments, usage, ownership, price, simulation results, other responses or the selection rule. No cross-packet reads. Record isolation limitations honestly. Each output row must include exactly `ref`, `h`, `reason`, `oracle_quote` and `limits` in the input sequence. Use an integer from 0 to 100 divisible by five. Cite a meaningful exact passage of at least 13 characters after trimming from a single applicable face. Seal each response before comparing; preserve rejected attempts separately.

The checker verifies quote length and literal membership only. An unrelated passage is not substantive support. A shared receipt proves neither blindness nor semantic correctness. Read every result for correct timing, cost, target, game zone, commander dependency and face. For supported readings within ten points retain the original value. Differences of fifteen points or more require individual adjudication based on card text or an official rule; do not average. Invalid evidence, unresolved discrepancies and missing rows stay single and open. A structurally rejected packet cannot qualify any row by itself.

Publish a subsequent partial freeze only with the resulting counts by deck, the remaining cases, hashes and review restrictions. A separate, stratified, independently blinded counter-review follows that freeze. Report 4/6/8-seat controls and B3/B4/B5 observations separately with their own denominators. A missing observation is not a measured zero.
