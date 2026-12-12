# V2 provisional corrected ratings 2026-12-12 — 4–8P (Muse only)

Status: `PROVISIONAL_SINGLE_FAMILY_NOT_CALIBRATED`
Calibration: `NOT_ESTABLISHED`. Production import: **blocked / not performed**.
This is **not** a fresh blind rating of 7,978 cards and **not** a panel PASS.

## What this is
A usable correction layer over the existing single-rater V2 waves
(`bewertung-v2-run-2026-12-12`, 333 wave checkpoint files, preserved unchanged):
base components/H are kept with provenance (`H_base`, `base_context`), documented
semantic statement errors are fixed in the text, the 7 former `HOLD_RULES` rows
are rated individually now that rule facts exist, and the table context is
corrected to **B3 4–8 players for both decks** (TAM base was 4P only, Chulane
base was 6–8P ref7). No usage, price or simulation data entered any score.
Chulane plan emphasis stays Landfall/Ramp/Advantage; infinite-loop potential
is flagged (`INFINITE_LOOP_NOT_CREDITED_AS_WIN_PLAN`), never credited as a
win plan. Unknown is never encoded as 0 (the single H=0, Bloodstained Mire in
Bant, is a known dead slot with no legal fetch target, flagged as such).

## Counts (recalculated, validator 0 errors)
- TAM 1,649/1,649 rated, 0 HOLD. Bands S20 A202 B899 C477 D51 F0.
  Mean H 62.03, median 60, range 25–95.
- Chulane 6,329/6,329 rated, 0 HOLD. Bands S7 A297 B2707 C2766 D545 F7.
  Mean H 56.43, median 55, range 0–95.
- Total 7,978 rows in 333 wave files (`waves/*.jsonl`, SHA manifest in
  `reports/MANIFEST.sha256`); wave rows = report rows = 7,978.
- Former HOLD now rated: Fatehold Charm 70, Studious First-Year 60 (TAM);
  Carnivorous Cultivator 55, Airbender Ascension 70, Earthbender Ascension 70,
  Emeritus of Abundance 65, Emeritus of Ideation 70 (Chulane).
  Confidence medium, uncertainty stated per row.

## Corrections applied (503 log entries, `reports/corrections.jsonl`)
- Semantic text fixes on 99 rows (151 entries incl. audit notes): S1 entry
  condition (unconditional "untapped" for type/any-land search targets),
  S2 +1-mana-as-doubling, S5 Empower condition dropped, S4 cost omission
  (Squad/Prepare/mandatory sacrifice), S3 fetch colour-access scope.
  Source: 212-row semantic audit + 88-row second review, plus the same
  pattern screens run over all 7,978 rows (not extrapolated).
- Semantic score adjudication, only where the wrong statement was central:
  Kinnan 90→85, Final Showdown 80→75, Plan for All Outcomes 70→65.
  All other A/B rows: statement fixed, score effect `NOT_ASSESSED`
  (audit explicitly made no score correction; inventing one would be worse).
  Bayou 95 / Multiversal Passage 90 stay, flagged
  `SCORE_CLASS_QUESTION_UNPROVEN_NO_CORRECTION`.
- Table-context delta (one 5-point step, clear oracle classes only):
  TAM 82 up (opponent-scaling, base 4P→range centre), 86 down
  (single-target interaction dilution); Chulane 174 down (opponent-scaling,
  6–8P base→range incl. 4P). Every row carries
  `table_sensitivity {direction, delta_4p_vs_central, delta_8p_vs_central,
  four, six, eight, basis}` — TAM no longer null, Chulane no longer six/eight only.

## Gates — honest verdict: NOT PASSED
- G1 ≥2 model families: **FAIL by design** (Muse only).
- Human holdout: **FAIL / not run** (owner decision: ChatGPT audits afterwards).
- Pilot ICC: TAM 0.751 (<0.80), Chulane 0.904 (existing pilot, unchanged).
- 24h retest, mechanics/pairs, separate G_hol: **NOT_RUN**.
- Semantic adjudication: 212 rows audited + pattern screens over 7,978;
  full semantic read of all 7,978: **NOT_DONE** (residual risk ≠ 0).
- Scale noise: within-class H spread (e.g. lands/fetches) remains ±10;
  treat H as provisional ranking within a deck, uncertainty ±10.
- Usable for: provisional in-deck ranking / slot comparison at 4–8P.
  Not usable for: production import, calibrated strength, cross-deck
  comparison, tier list / strength index (simulation never enters it).

## Files
- `reports/tam-provisional-v2c-4to8p.jsonl` (1,649)
- `reports/chulane-provisional-v2c-4to8p.jsonl` (6,329)
- `reports/corrections.jsonl` (503), `reports/summary.json`, `reports/MANIFEST.sha256`
- `waves/*.jsonl` (333 checkpoints), `build_corrected.py`, `validate_corrected.py`
- Audit package: `bewertung-v2-korrektur-audit-2026-12-12.zip`
