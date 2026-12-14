# Direct Mana Lands (6P / Bracket 3) — Diagnostic Mechanics Results & Adjudication

**Date:** 2026-12-13  
**Tracking Issue:** Refs #2108  
**Main Source Lock SHA:** `f0d563fe63b5252515d02609241a0941799fcba4`  
**Rubric Status:** `HOLD_MISSING_FROZEN_RUBRIC` (no frozen `6P/B3` rubric on `main`; no numeric point scale invented)  
**Table Context:** 6 Players / Bracket 3 (`6P/B3`) — non-transferable to other player counts or brackets  
**Machine-Readable Artifacts:**
- [`mechanics_facts.json`](../../data/research/direct_mana_lands_6p_b3_20261213/mechanics_facts.json) (`sha256: f3642d1bd40cca4b7a211ca5e54eeda8fbac6880cb89941a9831877c305be41c`)
- [`seal_manifest.json`](../../data/research/direct_mana_lands_6p_b3_20261213/seal_manifest.json) (committed pre-opening at `4350cde5`)
- [`diagnostic_results.json`](../../data/research/direct_mana_lands_6p_b3_20261213/diagnostic_results.json) (`sha256: 5e0b00d25bd23ab489605226dd5b65cfaec9392d18a8e87f0ce6c51410f98279`)

---

## 1. Summary Counts & Seal Verification

- **Pre-opening seal verification (`adjudicator`):** **PASS (100% SHA-256 match)** for `mechanics_facts.json`, `assessor_a` (Stage 1 H + Stage 2 full), and `assessor_b` (Stage 1 H + Stage 2 full).
- **Oracle & Rules Source Verification (`oracle_verifier`):** **35/35 unique cards `legal`** in Commander on live Scryfall (`2026-12-13`), all color-identity compliant for their respective deck.
  - **Repository data finding:** Local `data/cards/pilot_card_knowledge.json` and `data/cards/xmage_card_facts.json` omit the back land faces of both MDFCs (`Bala Ged Sanctuary` and `Glasspool Shore`); live Scryfall `faces` data was used as authoritative Oracle text.
- **Counts per Deck / Role (`direct_mana_land`, `6P/B3`):**

| Scope | Total | Mechanics PASS | Mechanics HOLD | Numeric Rating Status |
|---|---:|---:|---:|---|
| Negative Controls (shared) | 10 | 10/10 rejected as immediate colored fixers | 0 | `HOLD` (`MISSING_FROZEN_RUBRIC`) |
| **TAM** (`Tam, the Possibility`, WUBRG) | 12 | **11** | **1** (`TAM-05`) | **12/12 `HOLD`** (`MISSING_FROZEN_RUBRIC`) |
| **Chulane** (`Chulane, Teller of Tales`, GWU) | 12 | **12** | **0** | **12/12 `HOLD`** (`MISSING_FROZEN_RUBRIC`) |

---

## 2. Negative Controls (10/10 Confirmed Non-Immediate Colored Fixers)

| ID | Card | Category | Key Mechanic Failure | Predicate (`direct_immediate_colored_fixer`) |
|---|---|---|---|---|
| `NEG-01` | Seaside Citadel | `RIGHT_COLOR_TOO_LATE_TAPPED` | GWU colors, always enters tapped | `false` |
| `NEG-02` | Simic Guildgate | `RIGHT_COLOR_TOO_LATE_TAPPED` | GU colors, always enters tapped | `false` |
| `NEG-03` | Evolving Wilds | `RIGHT_COLOR_TOO_LATE_FETCH_TAPPED` | Fetched basic always enters tapped; 0 immediate mana | `false` |
| `NEG-04` | Reliquary Tower | `COLORLESS_INSTEAD_OF_MISSING_COLOR` | Untapped, `{C}` only | `false` |
| `NEG-05` | Karn's Bastion | `COLORLESS_INSTEAD_OF_MISSING_COLOR` | Untapped, `{C}` only (proliferate costs `{4}, {T}`) | `false` |
| `NEG-06` | Ash Barrens | `SEARCH_TO_HAND_NOT_BATTLEFIELD_MANA` | `{C}` on board; basic landcycling `{1}` puts land to hand | `false` |
| `NEG-07` | Tolaria West | `SEARCH_TO_HAND_NOT_BATTLEFIELD_MANA` | Always tapped `{U}`; transmute `{1}{U}{U}` searches to hand | `false` |
| `NEG-08` | Simic Growth Chamber | `NON_STANDALONE_BOUNCE_AND_TAPPED` | Always tapped + returns a land on entry | `false` |
| `NEG-09` | Temple of the False God | `NON_STANDALONE_LAND_COUNT_GATE_COLORLESS` | Requires 5+ lands + `{C}` only | `false` |
| `NEG-10` | Cascading Cataracts | `NON_STANDALONE_COLOR_FILTER_COST` | `{C}` standalone; `{5}` filter requires other mana sources | `false` |

---

## 3. TAM Fresh Source Cases (`6P/B3`, Planeswalker Deck Plan, WUBRG)

| ID | Card (Face) | Conditions (`6P/B3`) | Mechanics Result | Divergence | Mechanics | Rating |
|---|---|---|---|---|---|---|
| `TAM-01` | Command Tower | Untapped; no cost; standalone | Immediate `WUBRG` | None | `PASS` | `HOLD` |
| `TAM-02` | Exotic Orchard | Untapped; depends on 5 opponents' lands; fails Seat 1 T1 standalone | Delayed/conditional `WUBRG`; non-standalone | None | `PASS` | `HOLD` |
| `TAM-03` | City of Brass | Untapped; 1 damage trigger whenever tapped; standalone | Immediate `WUBRG` | None | `PASS` | `HOLD` |
| `TAM-04` | Mana Confluence | Untapped; pay 1 life activation cost; standalone | Immediate `WUBRG` | None | `PASS` | `HOLD` |
| `TAM-05` | Plaza of Heroes | Untapped; `{C}` free; standalone `WUBRG` restricted to legendary spells; unrestricted colors need legendary permanent | Immediate `WUBRG` (legendary-restricted) + `{C}` | **Yes (`delayed_or_conditional_colors`)**: baseline `[]` vs. `assessor_a` & `assessor_b` `["W","U","B","R","G"]` (preserved without smoothing) | **`HOLD`** | `HOLD` |
| `TAM-06` | Rejuvenating Springs | Untapped if `>= 2` opponents (5 at 6P start); standalone | Immediate `GU` | None | `PASS` | `HOLD` |
| `TAM-07` | Breeding Pool | Optional untapped for 2 life; Forest/Island; standalone | Immediate `GU` | None | `PASS` | `HOLD` |
| `TAM-08` | Yavimaya Coast | Untapped; `{C}` free, `GU` deals 1 damage; standalone | Immediate `GU` + `{C}` | None | `PASS` | `HOLD` |
| `TAM-09` | Reflecting Pool | Untapped; requires another mana-producing land; cannot fix missing colors alone | Delayed/conditional `WUBRG`; non-standalone | None | `PASS` | `HOLD` |
| `TAM-10` | Interplanar Beacon | Untapped `{C}` standalone; `{1},{T}` filters to 2 different colors for planeswalker spells only | Immediate `{C}`; delayed/conditional `WUBRG` (PW-only) | None | `PASS` | `HOLD` |
| `TAM-11` | Path of Ancestry | Always enters tapped | Delayed `WUBRG`; 0 immediate mana | None | `PASS` | `HOLD` |
| `TAM-12` | Bala Ged Recovery // **Bala Ged Sanctuary** | MDFC back land face; always enters tapped (local files omitted back face) | Delayed `G`; 0 immediate mana | None | `PASS` | `HOLD` |

---

## 4. Chulane Fresh Source Cases (`6P/B3`, Ramp / Landfall / Card Advantage, GWU)

| ID | Card (Face) | Conditions (`6P/B3`) | Mechanics Result | Divergence | Mechanics | Rating |
|---|---|---|---|---|---|---|
| `CHU-01` | Command Tower | Untapped; no cost; standalone | Immediate `GWU` | None | `PASS` | `HOLD` |
| `CHU-02` | Bountiful Promenade | Untapped if `>= 2` opponents (5 at 6P start); standalone | Immediate `GW` | None | `PASS` | `HOLD` |
| `CHU-03` | Sea of Clouds | Untapped if `>= 2` opponents (5 at 6P start); standalone | Immediate `WU` | None | `PASS` | `HOLD` |
| `CHU-04` | Temple Garden | Optional untapped for 2 life; Forest/Plains; standalone | Immediate `GW` | None | `PASS` | `HOLD` |
| `CHU-05` | Hallowed Fountain | Optional untapped for 2 life; Plains/Island; standalone | Immediate `WU` | None | `PASS` | `HOLD` |
| `CHU-06` | Horizon Canopy | Untapped; pay 1 life per mana (no `{C}`); `{1},{T},Sac`: draw; standalone | Immediate `GW` | None | `PASS` | `HOLD` |
| `CHU-07` | Sunpetal Grove | Untapped only if controlling Forest or Plains (fails T1 standalone) | Delayed/conditional `GW`; non-standalone T1 | None | `PASS` | `HOLD` |
| `CHU-08` | Brushland | Untapped; `{C}` free, `GW` deals 1 damage; standalone | Immediate `GW` + `{C}` | None | `PASS` | `HOLD` |
| `CHU-09` | Spara's Headquarters | Always enters tapped; Forest/Plains/Island; Cycling `{3}` | Delayed `GWU`; 0 immediate mana | None | `PASS` | `HOLD` |
| `CHU-10` | Flooded Grove | Untapped `{C}` standalone; `{G/U},{T}` filter requires another `G`/`U` source | Immediate `{C}`; delayed/conditional `GU` | None | `PASS` | `HOLD` |
| `CHU-11` | Fabled Passage | Sacrifices to fetch basic tapped; untaps only at `>= 4` lands (double landfall) | Delayed/conditional `GWU`; fails T1–T3 immediate mana | None | `PASS` | `HOLD` |
| `CHU-12` | Glasspool Mimic // **Glasspool Shore** | MDFC back land face; always enters tapped (local files omitted back face) | Delayed `U`; 0 immediate mana | None | `PASS` | `HOLD` |

---

## 5. HOLD Reasons & Open Gaps

1. **`MISSING_FROZEN_RUBRIC` (24/24 ratings):** No frozen `6P/B3` TAM + Chulane rating rubric exists on `main` (`f0d563fe63b5252515d02609241a0941799fcba4`). No point scale was invented; all numeric ratings remain `HOLD`.
2. **`TAM-05` (`Plaza of Heroes`) schema boundary (`1/12` TAM mechanics `HOLD`):** Baseline recorded restricted immediate colors (`WUBRG`) and left `delayed_or_conditional_colors = []`, while both independent assessors recorded `delayed_or_conditional_colors = ["W","U","B","R","G"]` for unrestricted colored mana (which requires a legendary permanent). Recommend adding an explicit `restricted_immediate_colors` vs. `unrestricted_conditional_colors` distinction in schema v2 rather than collapsing the two.
3. **Unverified items (explicitly `UNKNOWN`):**
   - Numeric/categorical `H` and criteria scores (blocked on frozen `6P/B3` rubric).
   - XMage runtime execution/simulation of these lands in `6P/B3` games.
   - Ownership/collection mapping, pricing, and usage cohorts (intentionally excluded from blind packets).
   - GitHub Actions CI checks on this PR head (to be verified after push).
