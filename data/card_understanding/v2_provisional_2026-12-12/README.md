# V2 provisional card ratings 2026-12-12 (TAM + Chulane)

Status: `SINGLE_FAMILY_DIAGNOSTIC / PROVISIONAL_SINGLE_RATER_WAVES`
Calibration: `NOT_ESTABLISHED`. Table measurement: `UNMEASURED`.
Production import: **blocked / not performed**. Gates: **NOT PASSED**.

These are provisional model judgements published for external audit and
reproduction. They are not calibrated, not a panel result, and must not be
used as a production rating, strength index, or simulation input until a
separate release decision says otherwise. No ownership, collection, price,
usage, or simulation data is included; inputs were card facts and rules only.

## Models

- TAM: `TAM-FUNCTION-B3-4P-V2` (Bracket 3, 4 players, normative context),
  H = round5(clamp(0.50*K1 + 0.25*K2 + 0.25*K4 + 0.25*K3)).
- Chulane: `CHULANE-LANDVALUE-B3-6TO8P-V2` (Bracket 3, 6-8 players,
  7 as reference centre, Landfall/Ramp/Advantage, no infinite-loop win plan),
  H = round5(clamp(0.45*K1 + 0.25*K2 + 0.30*K4 + 0.375*K3)).
- K1/K2/K4 in 0..100, K3 in -40..40, H on a 5-point raster.
  Bands: S 90-100, A 75-85, B 60-70, C 45-55, D 25-40, F 0-20.
  Differences under 10 points are within the noise gate.
  `HOLD_RULES` rows carry no score; unknown is never zero.

## Coverage

- TAM: 1,649 rows, 1,647 RATED, 2 HOLD_RULES (69 waves).
  Bands S17 A192 B928 C463 D47 F0. Mean H 62.05, median 60, range 25-95.
- Chulane: 6,329 rows, 6,324 RATED, 5 HOLD_RULES (264 waves).
  Bands S9 A303 B2727 C2744 D534 F7. Mean H 56.56, median 55, range 0-95.
- Total: 7,978 rows, 7,971 rated, 7 HOLD. Oracle IDs unique per deck.
  Structural validation: 0 errors (counts, unique IDs, digests, raster,
  formula recomputation for every RATED row).
- Disclosed normalization: 288 TAM rows arrived with status `OK` instead of
  `RATED`; only the status string was normalized, scores untouched.

## Pilot diagnostics (not a gate pass)

48 cards per deck, 3 isolated raters from one model family per deck:

- TAM: 48/48 complete triads, ICC(2,1) 0.751267 (gate >= 0.80: failed),
  median |delta| 5, MAE 5.0, differences >= 15: 8/144, H range 35-80.
- Chulane: 48/48 complete triads, ICC(2,1) 0.903739,
  median |delta| 5, MAE 3.681, differences >= 15: 1/144, H range 25-80.

Gates overall **NOT PASSED**: TAM ICC below threshold, only one model
family, no human holdout, no 24h-separated retest, no mechanics/pair/
separate-holistic runs in this diagnostic, semantic adjudication pending
external audit. Audit flags: TAM band distribution is B-heavy (928/1,647);
check scale compression/inflation, semantic claims, HOLD justification,
extreme H >= 85 / H <= 20 rows, and literalness of `rule_claims`.

## Files

- `tam-provisional-v2.jsonl` and `chulane-provisional-v2.part00.jsonl` …
  `part03.jsonl` (concatenate in order; combined SHA-256 in `manifest.json`)
  — one row per candidate Oracle ID with components, H, band, role, reason,
  rule claims, confidence, uncertainty, wave, and provisional status.
  The Chulane file is split only because of upload size limits.
- `summary.json`, `pilot-metrics.json` — counts and pilot diagnostics.
- `manifest.json` — status, gates, counts, and SHA-256 of the payload files (README, TAM JSONL, four Chulane parts, summary,
  pilot metrics); `SHA256SUMS`
  additionally covers `manifest.json` itself.
- `SHA256SUMS` — checksums for verification.

Refs #2272 #2108.
