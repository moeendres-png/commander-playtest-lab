# Option A: stratified repeat reading of the partial freeze

Refs #2108. Research only. The original [6P/B3 freeze](https://github.com/moeendres-png/commander-playtest-lab/blob/195b0713dfd284579105d753bb3d2933c911ac43/data/research/tam-chulane-option-a-20261213/partial-v1/manifest.json) is preserved. No other seat or bracket, no live import, qualification or production clearance.

## Sampling and metric

Seed: exact lowercase SHA-256 text of that manifest, `421c4b1d33d5821ac211d0906b9bbb2d5da888fc644b472443817a168c7c4182`. Exclude HOLD. Process TAM then Chulane, semantic retains then individually decided rows. This distinguishes the **review path**, not whether the selected number changed. In each path take 12, cycling Walker, Land, Other, skipping exhausted cells and any Oracle ID already selected. Any face with that type counts, Walker first. Sort each cell by ascending SHA-256 of UTF-8 `seed|deck:oracle_id`. Re-sort chosen rows in each path with `seed|split|deck:oracle_id`, alternating between two packets per deck. Within a packet sort by `seed|order|deck:oracle_id`. Four fresh contexts each received a single 12-row packet with deck plan, reference setting, scale and card facts. Technical isolation is UNKNOWN; the same model family may share errors.

| Deck / path | Eligible W/L/O | Sample W/L/O | Skipped overlaps | Within 10 W/L/O | Within 10 / valid / planned | Lower / same / higher |
|---|---:|---:|---:|---:|---:|---:|
| TAM retained | 10/20/50 | 4/4/4 | 0 | 4/4/4 | 12/12/12 | 2/4/6 |
| TAM decided | 5/5/25 | 4/4/4 | 0 | 4/4/4 | 12/12/12 | 1/6/5 |
| Chulane retained | 1/5/80 | 1/4/7 | 1 | 0/3/5 | 8/12/12 | 8/2/2 |
| Chulane decided | 8/7/77 | 4/4/4 | 1 | 3/2/4 | 9/12/12 | 4/3/5 |

Compare new H minus **frozen** H, before any follow-up edits. All four packet seals matched; 48 distinct Oracle IDs in order, no missing or malformed responses, no rejected exact-face excerpts. TAM 24/24 within 10, signed differences −10×1, −5×2, 0×10, +5×9, +10×2. Chulane 17/24 within 10, −25×2, −15×4, −10×3, −5×3, 0×5, +5×5, +10×1, +15×1. These are counts, not probabilities or an estimate for the full archive. Differences do not by themselves establish rules errors.

## Semantic audit

All 48 rows were read against their packet facts, regardless of score spread. Two frozen descriptions needed factual repairs: playing Scrubland normally adds a land, not an additional land play; Drumbellower untaps creature lands too. Six further precision edits cover non-targeted searching, loyalty timing, multi-type survivors, all revealed lands, poison versus damage and creature casts outside the hand. A repeat reader also conflated a useful counter placement with a prerequisite for activating the Village. The original hold stays outside these comparisons.

All seven large differences received individual analysis. No averaging.

## Narrow overlay

The twelve distinct cases above (three TAM, nine Chulane, overlapping flags counted once) received a second, open review. Ten selected values stand. Two Chulane positions move to the reliable contribution band: delayed early fixing without a proved basic-land or search setup, and burst draw where net gain requires repeated same-turn creature casts. These decisions follow card facts and the plan, not the arithmetic midpoint or a majority vote. Five other Chulane differences keep their selected values: creature-wide untapping, immediate multiplayer fixing, flexible land deployment with a defensive alternative, creature-restricted green mana and asymmetric draw denial. The amounts of mana actually reused and opposing draws actually denied are unknown.

Apply this file only as a **research overlay** on the exact frozen projection, joining on deck plus Oracle ID, replacing the twelve complete matching rows. Do not append them, rebrand a single as reviewed or alter previous bytes. The one unresolved single remains HOLD with null in the base projection; it has no replacement row. The original denominators, comparisons and hold are unchanged. The updated judgments were not themselves independently blind-tested. Public files contain only the selected working values, not the other readings. Sampling deliberately overrepresents small cells and excludes one unresolved case. No pooling, generalization, ability to certify process isolation, or permission to update live ratings is implied.
