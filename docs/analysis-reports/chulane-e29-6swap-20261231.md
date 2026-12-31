# E29.3 Chulane 6-for-6 Owned Swap Paired Series (2026-12-31)

- **Evidence classification:** `SIMULATED_RESULT` (maturity `R1`; not a qualification, no live DB write).
- **Pre-registration:** `#2509` comment `8247331464` (posted before game 1; fixed budget `N = 160` pairs, no peeking / no early stopping).
- **Raw summary data:** `docs/analysis-reports/chulane-e29-6swap-20261231.json`
- **Verdict:** **`DECIDED_ABOVE` / `BETTER`** — the 95 % cluster-robust Student-t CI of `(variant - base)` is `[+0.922, +14.078]` pp and excludes `0`. Per E29.3, Chulane now has a proven owned swap and Tam is unlocked as an equal optimization goal.

## Provenance

| Field | Value |
| --- | --- |
| Lab commits | `2f0cb992e7e996f74b2a2de7b7b52154473cebf7` .. `3e0e53ca5cc1d7b6b6cc60771ccef13af5eb6470` (identical pilot fingerprint `fp:f07cfba5c6e593cd14aecfa27254c0fb7d10a6ddad886f58d83c742a2c37edc7`) |
| XMage engine pin | `31e529117ac48124f62da7612f48dda6cea7db75` (`ALIGNED_WITH_SEALED_EPOCH`, `sealed: yes`) |
| Bridge JAR SHA-256 | `10e8859899cd7531f0a013c53d3d618ebf097e31e36af1978a91af36c070c934` |
| Base deck | `data/decks/deckbau/chulane_current.json` (SHA-256 `4ca6e965cbb7b179278cf8440b92bc10624d4a1d6da94a1740f4d0e494783d87`, 100 cards, 0 engine/pilot gaps) |
| Variant deck | 6-for-6 owned swap (SHA-256 `22042d66922ce66353706dbb9c4f0de94d5ee531e008ba3e0d6b808377e29f28`, 100 cards, 0 engine/pilot gaps) |
| Opponent pod (4P, `--rotate-seats`) | `data/decks/precons/2026_lorehold_spirit.json`, `data/decks/precons/2024_animated_army.json`, `data/decks/precons/2022_token_triumph.json` |
| Seeds & schedule | 40 distinct seeds `7001..7040` × 4 rotated seats `[0, 1, 2, 3]` = **160 pairs** (320 real 4-player games), executed in 10 disjoint seed chunks with symmetric neutral deck IDs (no deck-guide asymmetry) and evaluated once combined via `paired_comparison.pair_exposures` + `_summarize(threshold_pp=0.0, significance_level=0.05)` |

## Card Swap (6 OUT / 6 IN — All Owned, Available, Zero Gaps)

| OUT (6) | IN (6, owned `avail >= 1`, `res = 0`, 0 engine/pilot gaps) |
| --- | --- |
| `Erdwal Illuminator` | `Augur of Autumn` |
| `Mechanized Production` | `Avacyn's Pilgrim` |
| `Open the Armory` | `Beast Within` |
| `Shimmer Dragon` | `Cultivate` |
| `Tangletrove Kelp` | `Hydroid Krasis` |
| `Tezzeret, Betrayer of Flesh` | `Path to Exile` |

## Combined 160-Pair Result (Single Final Evaluation)

| Metric | Value |
| --- | --- |
| Completed pairs | **160 / 160** (320 / 320 games finished) |
| Censored pairs / failed games | **0** censored · **0** failed base · **0** failed variant |
| Base win rate (`chulane_current.json`) | **9.38 %** (15 / 160) |
| Variant win rate (6-for-6 swap) | **16.88 %** (27 / 160) |
| Difference (`variant - base`) | **+7.50 pp** |
| 95 % cluster-robust Student-t CI (40 seed clusters) | **[+0.922, +14.078] pp** (excludes `0`) |
| Discordant pairs (variant-only : base-only : tied) | **19 : 7 : 134** |
| Exact descriptive pair sign test | `p = 0.028959` |
| Decision aid (prior sd 5.0 pp) | `P(variant better) = 0.9734`; expected loss if adopted `0.03 pp` vs if kept `5.30 pp` |
| Official Studio verdict | `DECIDED_ABOVE` / `BETTER` (`Besser (Variante schlägt Basis)`) |

## Trade-offs & Scope Limits

- Results hold for the fixed 4-player precon pod under the current default heuristic pilot (`SIMULATED_RESULT`, maturity `R1`).
- No owner live database was modified; applying the 6-for-6 swap to the live Chulane deck remains the Owner's choice in Studio BUILD.
