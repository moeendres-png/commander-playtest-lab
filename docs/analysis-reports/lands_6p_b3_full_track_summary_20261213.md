# Full Lands Track (`6P / Bracket 3`) — Mechanics Pool, Hardened Validator & DML-Q1 V2 TAM Panel 1

**Date:** 2026-12-13  
**Tracking Issue:** Refs #2108  
**Main Source Lock SHA:** `f0d563fe63b5252515d02609241a0941799fcba4`  
**Frozen Protocol:** [`lands_6p_b3_frozen_protocol_20261213.md`](./lands_6p_b3_frozen_protocol_20261213.md) (`DML-Q1 V2`, `sha256: 0c13a027f7a56acc85f219fbb27f08de2c1dd9b4af29109f16ca0c72d05d7c0e`)  
**Table Context:** 6 Players / Bracket 3 (`6P/B3`, label only; non-transferable to other player counts or brackets)

---

## 1. Verified Mechanics Pool (200 Rows / 190 Unique Deck-Card-Face Pairs)

Validated by [`scripts/analysis/lands_6p_b3_validator.py`](../../scripts/analysis/lands_6p_b3_validator.py) against live Scryfall (`2026-12-13`), `data/cards/pilot_card_knowledge.json`, and `data/cards/xmage_card_facts.json`:

| Dataset File | Scope / Roles | Entries | TAM | Chulane | Shared Neg. | Validator |
|---|---|---:|---:|---:|---:|---|
| `mechanics_facts.json` | Pilot (`direct_mana_land` + 10 negative controls) | 34 | 12 | 12 | 10 | `PASS` (0 errors) |
| `direct_mana_lands_batch_1a.json` | Direct Mana Lands Batch 1A (Shocks, Bonds, Pains, Horizon, Rainbow) | 38 | 28 | 10 | 0 | `PASS` (0 errors) |
| `direct_mana_lands_batch_1b.json` | Direct Mana Lands Batch 1B (Original Duals, Slowlands, Horizon, Fastlands, Tarnished Citadel) | 36 | 26 | 10 | 0 | `PASS` (0 errors) |
| `direct_mana_lands_batch_1c.json` | Direct Mana Lands Batch 1C (Triomes, Surveil, Checklands, Tango, Scry Temples) | 36 | 26 | 10 | 0 | `PASS` (0 errors) |
| `conditional_fetch_mdfc_lands.json` | Conditional (`18`), Fetch (`20`), MDFC Land Faces (`18`) — strictly separated roles | 56 | 33 | 23 | 0 | `PASS` (0 errors) |
| **Total** | **`direct_mana_land: 144`, `fetch_land: 20`, `conditional_mana_land: 18`, `mdfc_land_face: 18`** | **200** | **125** | **65** | **10** | **`PASS` (0 errors, 0 duplicates)** |

- **Cross-file deduplication (`(oracle_id, deck, evaluated_face)`):** **190 unique tuples**, `0` duplicates across all 5 files; `200` unique `candidate_id`s.
- **Role separation:** `fetch_land`, `conditional_mana_land`, and `mdfc_land_face` are strictly separated from `direct_mana_land`.
- **Schema resolutions & targeted tests (`tests/unit/test_lands_6p_b3_validator.py`, `16 passed`):**
  - **`Plaza of Heroes`:** Explicit `restricted_immediate_colors` vs. `unrestricted_conditional_colors` fields validated cleanly.
  - **Missing local MDFC back faces:** Confirmed across all 13 MDFCs in Package 2 + both pilot MDFCs (`Bala Ged Recovery // Bala Ged Sanctuary`, `Glasspool Mimic // Glasspool Shore`) that `pilot_card_knowledge.json` and `xmage_card_facts.json` omit the land back face; live Scryfall `faces` text is recorded and enforced by the validator (`local_oracle_discrepancy: true`).
  - **Adversarial tests:** Wrong UUID format, wrong `color_identity`, fabricated card name, wrong mana claim, `int`-as-`bool` trap, cross-file duplicate `(oracle_id, deck, evaluated_face)`, contradictory MDFC front face, fetch land misclassified as immediate fixer, and forbidden blindness/score keys all fail closed.

---

## 2. DML-Q1 V2 Fresh Diagnostic Scoring Pilot — TAM Panel 1 (12 Fresh Cases)

- **Overlap with 24 previously exposed pilot cases:** **`0`** (all 12 cases drawn from Batches 1A–1C).
- **Pre-assessment freeze:** `dml_q1_v2_tam_panel1_freeze.json` (`ff223384`) froze protocol SHA-256, differently shuffled inputs for `rater_a` and `rater_b`, and the hidden answer key hash.
- **Pre-unsealing H seal:** `dml_q1_v2_tam_panel1_seal.json` (`ebcbe8fc`) committed both Stage-1 H SHA-256 receipts before unsealing.
- **Adjudication (`dml_q1_v2_tam_panel1_adjudication.json`):**
  - **Seal verification:** `PASS` (11/11 SHA-256 matches).
  - **Pair agreement (`same H-band` AND `|H_a - H_b| <= 5`):** **`11/12` (`PASS`, threshold `>= 10/12`)** — 9/12 exact ties (`ΔH = 0`), 3/12 within 5 points (`ΔH = 5`); only `TP1-06` (`Morphic Pool`, `70` vs `75`) crossed a band boundary (`60-70` vs `75-85`).
  - **Dominance bias:** `strictly_higher_a = 1`, `strictly_higher_b = 2` (`PASS`, both `< 9`).
  - **Life paid vs. damage taken:** **100% exact & unanimous** across both raters on all 5 critical lands (`Temple Garden`, `Brushland`, `Horizon Canopy`, `Waterlogged Grove`, `Tarnished Citadel`).
  - **Overall Panel Verdict:** **`HOLD` (fail-closed)** due to a **precommitted hidden-key boolean-contract mismatch on `early_3t_g.success`** on the 3 Turn-1-tapped lands (`TP1-07` Dreamroot Cascade [control], `TP1-08` Hinterland Harbor, `TP1-12` Spara's Headquarters [control]). Both raters recorded 100% accurate MTG rules (`entry_tapped: true`, fails T1, untaps naturally to produce `{G}` on T2 and T3, `net_usable_mana: 2`) and set `early_3t_g.success = false` under strict **3-of-3** semantics, whereas the precommitted hidden key encoded `true` (any-of-3). In accordance with DML-Q1 V2, the precommitted key was NOT rewritten post-unsealing, so the panel stays `HOLD`.

| ID | Card | Stratum | Control | `H_a` | `H_b` | `|ΔH|` | Same Band | Pair Pass | Status |
|---|---|---|---|---:|---:|---:|---|---|---|
| `TP1-01` | Tropical Island | straightforward | No | 95 | 95 | 0 | Yes | Yes | `PASS` |
| `TP1-02` | Temple Garden | straightforward | Yes | 80 | 80 | 0 | Yes | Yes | `PASS` |
| `TP1-03` | Brushland | straightforward | Yes | 65 | 65 | 0 | Yes | Yes | `PASS` |
| `TP1-04` | Forbidden Orchard | straightforward | No | 70 | 65 | 5 | Yes | Yes | `PASS` |
| `TP1-05` | Bountiful Promenade | conditional | No | 75 | 75 | 0 | Yes | Yes | `PASS` |
| `TP1-06` | Morphic Pool | conditional | Yes | 70 | 75 | 5 | No | No | `HOLD` (band boundary) |
| `TP1-07` | Dreamroot Cascade | conditional | Yes | 65 | 65 | 0 | Yes | Yes | `HOLD` (`early_3t_g` key contract: 3-of-3 vs any-of-3) |
| `TP1-08` | Hinterland Harbor | conditional | No | 70 | 70 | 0 | Yes | Yes | `HOLD` (`early_3t_g` key contract: 3-of-3 vs any-of-3) |
| `TP1-09` | Horizon Canopy | timing_depletion | No | 65 | 70 | 5 | Yes | Yes | `PASS` |
| `TP1-10` | Waterlogged Grove | timing_depletion | No | 75 | 75 | 0 | Yes | Yes | `PASS` |
| `TP1-11` | Tarnished Citadel | timing_depletion | Yes | 50 | 50 | 0 | Yes | Yes | `PASS` |
| `TP1-12` | Spara's Headquarters | timing_depletion | Yes | 60 | 60 | 0 | Yes | Yes | `HOLD` (`early_3t_g` key contract: 3-of-3 vs any-of-3) |

---

## 3. Next Steps Before Broad Scoring or Import

1. Confirm the explicit boolean contract for `early_3t_g.success` (`false` when T1 is tapped under strict 3-of-3 semantics, with T2/T3 availability tracked via `net_usable_mana: 2` and `earliest_usable_window: "T2"`).
2. Run a fresh disjoint **TAM Panel 2** (12 fresh TAM cards from the remaining verified pool) and **Chulane Panel 1 & Panel 2** (12+12 fresh Chulane cards) under the confirmed key contract.
3. No import, tierlist change, or broad batch scoring until unchanged second panels pass per deck.

---

## 4. Verified Hash & Historical Adjudication Record (2026-12-14)

- **Immutable hash verification (byte-exact):**
  - Frozen protocol (`lands_6p_b3_frozen_protocol_20261213.md`): `0c13a027f7a56acc85f219fbb27f08de2c1dd9b4af29109f16ca0c72d05d7c0e`
  - Schema clarification (`dml_q1_v2_schema_clarification_20261213.md`): `606d6c859cd7d56cc56d5ba38097450c10d744b4c7f88c6f2411324b2c2d18b9`
  - 10-file ordered replay digest (`mechanics_facts.json`, `direct_mana_lands_batch_1{a..d}.json`, and all 5 `dml_q1_v2_*_freeze.json` files): `05242469c0fd938496d43ccc15c276ae05184d98fee230c399ffa2588ed930ff` (exact match, zero bytes modified).
- **Historical panel adjudication summary (no regrading, no averaging, no known-case reuse):**
  - **Chulane Panel 1 (`dml_q1_v2_chulane_panel1_adjudication.json`):** `PASS` (seal verification `True`).
  - **Chulane Panel 2 (verified 2026-12-14 from original author turns):** `PASS` (`10/12` joint same-band and `|ΔH| <= 5`, direction `4/0/8`, `6` concealed controls × `2` raters matched, `48/48` structured rows verified).
  - **TAM Panel 1 (`dml_q1_v2_tam_panel1_adjudication.json`):** `HOLD` (seal verification `True`; immutable historical key-contract mismatch on `early_3t_g`).
  - **TAM Panel 1B (`dml_q1_v2_tam_panel1b_adjudication.json`):** `PASS` (seal verification `True`, clean rerun under v2.1 clarification; directional bias `4/0/8` `PASS`).
  - **TAM Panel 2 (historical):** `HOLD` (`4/12` joint agreement vs minimum `10/12`; directional dominance `12/12` vs maximum `8/12`). Preserved permanently as historical `HOLD` — never retried, recentered, or averaged.
- **Scope boundary:** This PR integrates the verified 6P/B3 lands mechanics pool, hardened validator, unit tests (`25/25 PASS`), and immutable historical records only (zero live tierlist or production import changes). Prospective TAM scale calibration with genuinely unseen lands proceeds separately in PR #2413.
