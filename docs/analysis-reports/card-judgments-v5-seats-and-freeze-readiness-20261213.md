# Card Judgments Audit, Controlled V5 4/6/8-Seat Extension & Freeze Readiness, 2026-12-13

Refs #2108, #2272. Baseline `991ba456713ddbb9862740056ad13ba043f2dc9a`.

This report records the canonical snapshot integrity audit across all 7,309 working judgments,
the independently blind-verified V5 4/6/8-seat rules extension (8 additional `screen_direct`
cards, 22 variants, 66 deterministic vectors), the archetype/job-first B3/B4/B5 bracket-separated
usage evidence with explicit denominators, and the honest freeze-readiness gate prior to an
external blind counter-review. **No live tier list is released, no single-reading record is
relabelled as reviewed, and no numerical score is averaged.**

## 1. Canonical Snapshot & Full 7,309-Card Oracle Integrity Audit

Canonical immutable research snapshot: `data/research/tam-chulane-judgments-20261213/research-judgments.zip`
(SHA-256 `b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499`, version `research-h-2026-12-13-v1-rc2`).

Every record was audited against the public Scryfall `oracle_cards` bulk snapshot (35,420 cards,
kept outside the repository):

| Deck | Total Records | Reviewed | Single-Reading | Missing Oracle ID | Non-Legal in Commander | Color-Identity Violations | `land_lane` Mismatches | Unresolved `HOLD`/`TBD` Markers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TAM (`tam`) | 1,649 | 577 | 1,072 | 0 | 0 | 0 | 0 | 0 |
| Chulane (`chulane`) | 5,660 | 442 | 5,218 | 0 | 0 | 0 | 0 | 0 |
| **Combined** | **7,309** | **1,019** | **6,290** | **0** | **0** | **0** | **0** | **0** |

### Outlier & Cross-Deck Context Check (Individual Decisions, No Averaging)

- **Single-reading `H >= 85` nonlands:** `0` in TAM, `0` in Chulane. Every remaining single-reading
  `H >= 85` entry is a dual/bond/shock/pain land (`8` in TAM, `2` in Chulane), consistent with the
  mana-lane rubric.
- **Single-reading `H == 0`:**
  - TAM (`1`): `Extrapolate the Impossible` (`H = 0`, outside-the-game tutor — non-functional under default Commander rules).
  - Chulane (`2`): `Glittering Wish` (`H = 0`, outside-the-game wish) and `Leveler` (`H = 0`, exiles own library).
- **Shared Oracle IDs (`622` cards in both TAM and Chulane):** All `7` cards with `|H_tam - H_chulane| >= 40` reflect genuine deck-plan divergence rather than inconsistency:
  - Favoring TAM planeswalkers: `Lae'zel, Vlaakith's Champion` (85 vs 45), `Torpor Orb` (60 vs 15), `Contentious Plan` (70 vs 30), `Tekuthal, Inquiry Dominus` (80 vs 40), `Oath of Gideon` (75 vs 35).
  - Favoring Chulane ramp/creatures: `Gaddock Teeg` (10 vs 60 — locks out 4+ mana walkers in TAM), `Beastmaster Ascension` (20 vs 65).

## 2. Controlled V5 4/6/8-Seat Rules Extension (8 Cards, 22 Variants, 66 Vectors)

Extends the existing 42 deliberate 4/6/8-seat companion cases (V2: 16, V3: 8, V4: 10, V4ext: 8)
to **50 cards** total. Selected from high-priority `screen_direct` (`H >= 70`) records not yet
covered in V2–V4ext. All **22 variants × 3 seat counts = 66 deterministic vectors** were
independently blind-verified against exact Scryfall Oracle text (without exposing H values,
usage data, or the answer key); **66/66 vectors matched exactly**.

Fixed assumptions: **4 / 6 / 8 active players** (`O = 3 / 5 / 7` opponents), all players remain
in the game, sufficient mana/library unless bounded, no reactions or other effects, each variant
starts fresh. No interpolation to 5 or 7 seats; no mutation of `h_working`.

### TAM (`Planeswalkers`)

| Card & Variant | Reported Tuple | 4P (`O=3`) | 6P (`O=5`) | 8P (`O=7`) | Key Rules Basis |
| --- | --- | :---: | :---: | :---: | --- |
| **Oath of Liliana** — A (each opp 1× 2/2, no walker ETB) | `(opp_sacrificed, zombies)` | `(3, 0)` | `(5, 0)` | `(7, 0)` | Non-targeting APNAP sacrifice; intervening-if false |
| **Oath of Liliana** — B (each opp 1× 2/2, 1 walker ETB) | `(opp_sacrificed, zombies)` | `(3, 1)` | `(5, 1)` | `(7, 1)` | Boolean intervening-if at end step (max 1 Zombie/turn) |
| **Oath of Liliana** — C (1 opp 0 creatures, rest 1× 2/2, 1 walker ETB) | `(opp_sacrificed, zombies)` | `(2, 1)` | `(4, 1)` | `(6, 1)` | Scales with opponents who control a creature (`O - 1`) |
| **Lotho, Corrupt Shirriff** — A (each player casts 1 spell/turn) | `(treasures, life_lost)` | `(0, 0)` | `(0, 0)` | `(0, 0)` | Triggers only on a player's **second** spell each turn |
| **Lotho, Corrupt Shirriff** — B (each opp casts 2, you cast 1) | `(treasures, life_lost)` | `(3, 3)` | `(5, 5)` | `(7, 7)` | Mandatory 1 life loss per trigger |
| **Lotho, Corrupt Shirriff** — C (each opp casts 3, you cast 2) | `(treasures, life_lost)` | `(4, 4)` | `(6, 6)` | `(8, 8)` | Includes your own 2nd spell (`P`); 3rd spell does not trigger |
| **Charismatic Conqueror** — A (1 untapped creature/opp, none tap) | `(vampires, opp_tapped)` | `(3, 0)` | `(5, 0)` | `(7, 0)` | Triggered ability; declining to tap creates a 1/1 lifelink Vampire |
| **Charismatic Conqueror** — B (1 untapped creature/opp, all tap) | `(vampires, opp_tapped)` | `(0, 3)` | `(0, 5)` | `(0, 7)` | Opponents may deny tokens by tapping entering permanents |
| **Charismatic Conqueror** — C (only 1st opponent taps) | `(vampires, opp_tapped)` | `(2, 1)` | `(4, 1)` | `(6, 1)` | Also triggers on artifacts; nonbo with Authority of the Consuls on creatures |
| **Authority of the Consuls** — A (1 creature enters per opp) | `(entered_tapped, life)` | `(3, 3)` | `(5, 5)` | `(7, 7)` | Static replacement + ETB life-gain trigger |
| **Authority of the Consuls** — B (2 creatures enter per opp) | `(entered_tapped, life)` | `(6, 6)` | `(10, 10)` | `(14, 14)` | Linear in opposing creature entries |
| **Authority of the Consuls** — C (existing untapped creatures, 0 new) | `(newly_tapped, life)` | `(0, 0)` | `(0, 0)` | `(0, 0)` | Does not tap permanents already on the battlefield |

### Chulane (`Ramp, Landfall, Finite Value` — Chulane in play, no optional land placed)

| Card & Variant | Reported Tuple | 4P (`O=3`) | 6P (`O=5`) | 8P (`O=7`) | Key Rules Basis |
| --- | --- | :---: | :---: | :---: | --- |
| **Drumbellower** — A (2 tapped `{G}` dorks + tapped Chulane, re-tapped each opp turn) | `(opp_untap_steps, creature_untaps, off_turn_G_activations)` | `(3, 9, 6)` | `(5, 15, 10)` | `(7, 21, 14)` | Static turn-based action (CR 502.3); CR 701.21b requires re-tapping between turns (otherwise `3/3/3` untaps) |
| **Drumbellower** — B (removed before 1st opponent untap step) | `(opp_untap_steps, creature_untaps, off_turn_G_activations)` | `(0, 0, 0)` | `(0, 0, 0)` | `(0, 0, 0)` | No untap window before removal |
| **Kitesail Larcenist** — A (1 target/opp, 0 self) | `(opp_neutralized, chulane_cast_draw)` | `(3, 1)` | `(5, 1)` | `(7, 1)` | Up to 1 other artifact/creature per player; opponents gain Treasure mana option |
| **Kitesail Larcenist** — B (1 opp 0 targets, rest 2 each, 0 self) | `(opp_neutralized, chulane_cast_draw)` | `(2, 1)` | `(4, 1)` | `(6, 1)` | Capped at 1 target per player (`O - 1`) |
| **Kitesail Larcenist** — C (destroyed before/at ETB) | `(remaining_treasures, chulane_cast_draw)` | `(0, 1)` | `(0, 1)` | `(0, 1)` | CR 611.2b: effect never begins if Larcenist leaves before ETB; cast-draw still resolves |
| **Ethereal Investigator** — A (cast main phase after draw step; Chulane draw is 2nd card) | `(etb_clues, spirits)` | `(3, 0)` | `(5, 0)` | `(7, 0)` | Chulane cast trigger resolves **above** Investigator on the stack -> 0 Spirits |
| **Ethereal Investigator** — B (already in play; draw step + 1 creature cast) | `(spirits_on_your_turn)` | `(1)` | `(1)` | `(1)` | 2nd card draw on your turn does not scale with seat count |
| **Ethereal Investigator** — C (in play; crack 1 Clue on each opp turn) | `(spirits_across_orbit)` | `(0)` | `(0)` | `(0)` | Only 1st card drawn on each opponent's turn -> 0 Spirits |
| **Consuming Tide** — A (each keeps 1, bounces 1; post-bounce hands 3 vs 5) | `(total_bounced, cards_drawn)` | `(4, 3)` | `(6, 5)` | `(8, 7)` | Bounce precedes hand-size count; CR 608.2h simultaneous count before drawing |
| **Consuming Tide** — B (post-bounce hands 6 vs 4) | `(total_bounced, cards_drawn)` | `(4, 0)` | `(6, 0)` | `(8, 0)` | Strict inequality ("more cards"): 0 draws when ahead or tied |

## 3. Archetype/Job-First, Bracket-Separated Usage Evidence (`B3 / B4 / B5`)

Generated read-only via `scripts/analysis/role_brackets.py` against the isolated real Studio
store (12,969 source rows across all 7,309 deck-card records). Sources and brackets are strictly
separated; cohorts are never pooled; `0/N` means observed zero in that finite sample, while
missing/ambiguous identities (54 multi-face TAM names) emit `UNKNOWN` and never `0`.

- **TAM (`archidekt`, exact printed name):** `B3` denominator `61`, `B4` denominator `24`, `B5` denominator `3` (`54` multi-face cards `UNKNOWN`).
- **Chulane (`archidekt`, Oracle ID):** `B3` denominator `239`, `B4` denominator `245`, `B5` denominator `41` (`0` `UNKNOWN`).
- **Chulane (`edhrec`, Oracle ID):** `B3` denominator `632`, `B4` denominator `556`, `B5` denominator `210` (`0` `UNKNOWN`).

### V5 & Reference Anchor Excerpt (Archetype/Job First)

| Deck | Archetype / Job (`role`) | Card | Working H (`review`) | Archidekt `B3` | Archidekt `B4` | Archidekt `B5` | EDHREC `B3` | EDHREC `B4` | EDHREC `B5` |
| --- | --- | --- | --- | :---: | :---: | :---: | :---: | :---: | :---: |
| TAM | multiplayer removal and defense | Oath of Liliana | 80 (`single`) | `3/61` | `0/24` | `0/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | treasure engine | Lotho, Corrupt Shirriff | 75 (`single`) | `0/61` | `0/24` | `0/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | defense and tempo | Charismatic Conqueror | 75 (`single`) | `0/61` | `1/24` | `0/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | tempo defense | Authority of the Consuls | 70 (`single`) | `3/61` | `1/24` | `0/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | draw engine | The Theorist, Jace Beleren | 95 (`reviewed`) | `39/61` | `16/24` | `3/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | walker support | Commodore Guff | 85 (`reviewed`) | `38/61` | `14/24` | `2/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | selection and live tempo | Teferi, Master of Time | 80 (`reviewed`) | `26/61` | `17/24` | `2/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| TAM | combat restriction | Silent Arbiter | 80 (`single`) | `3/61` | `5/24` | `1/3` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| Chulane | Untap engine | Drumbellower | 80 (`single`) | `5/239` | `7/245` | `1/41` | `24/632` | `17/556` | `1/210` |
| Chulane | multiplayer neutralization | Kitesail Larcenist | 80 (`single`) | `0/239` | `5/245` | `0/41` | `8/632` | `1/556` | `2/210` |
| Chulane | board draw value | Ethereal Investigator | 80 (`single`) | `1/239` | `0/245` | `0/41` | `4/632` | `2/556` | `0/210` |
| Chulane | board reset | Consuming Tide | 70 (`single`) | `0/239` | `0/245` | `0/41` | `2/632` | `3/556` | `0/210` |
| Chulane | creature land ramp | Wood Elves | 85 (`reviewed`) | `51/239` | `48/245` | `2/41` | `135/632` | `92/556` | `7/210` |
| Chulane | landfall engine | Scute Swarm | 85 (`reviewed`) | `55/239` | `64/245` | `0/41` | `187/632` | `133/556` | `13/210` |
| Chulane | tokens | Rampaging Baloths | 80 (`single`) | `55/239` | `43/245` | `1/41` | `136/632` | `88/556` | `3/210` |
| Chulane | early fixing | Avacyn's Pilgrim | 80 (`single`) | `128/239` | `138/245` | `31/41` | `331/632` | `349/556` | `165/210` |

## 4. Honest Freeze Gate & External Counter-Review Readiness

- **Current canonical status:** `PARTIAL` (`1,019 / 7,309` multi-pass `reviewed`; `6,290 / 7,309` remain `single`-reading — `1,072` TAM + `5,218` Chulane). Per repository evidence policy (`PARTIAL != FULL`), single-reading records are **not** relabelled as reviewed without genuine independent numerical second readings and individual adjudication (no averaging).
- **What is ready right now:**
  1. All 7,309 records pass 100% Oracle-fact, legality, color-identity, and `land_lane` integrity checks (`0` defects, `0` unresolved `HOLD` placeholders).
  2. Controlled 4/6/8-seat rules companion expanded from 42 to **50** blind-verified cases (V5 adds 8 cards / 22 variants / 66 vectors, 66/66 exact match).
  3. All 12,969 archetype/job-first `B3 / B4 / B5` usage rows with explicit denominators are verified and reproducible via `scripts/analysis/role_brackets.py`.
  4. **Disclosure boundary preserved:** Do not expose `tam.jsonl` or `chulane.jsonl` working H values to any evaluator in a blind counter-review; supply only card Oracle IDs, deck plan, rubric, and disjoint unseen holdout cases.
- **Owner Decision Needed Before Full Freeze / External Counter-Review:**
  - **Option A (Recommended):** Freeze a **phased release** first — complete independent blind second readings + individual adjudication for the high-impact `single` subset (`H >= 70` and `screen_direct`: `~200` priority cards across TAM and Chulane) before sealing the first freeze for external counter-review, while keeping lower-tier `single` rows explicitly marked `single`.
  - **Option B:** Run a full multi-session blind second-pass campaign across all remaining `6,290` single-reading cards (`1,072` TAM + `5,218` Chulane) in disjoint batches before sealing the freeze and launching external counter-review.
  - **Option C:** Freeze `research-h-2026-12-13-v1-rc2` + V5 seats + `role_brackets.py` immediately as-is (with `1,019 reviewed` / `6,290 single` provenance intact) and run external counter-review on a stratified unseen holdout first.
