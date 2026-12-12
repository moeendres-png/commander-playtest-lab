# Handover 2026-12-12 (research, production BLOCKED)

Purpose: everything an external session needs to continue read-only review
and refinement, in the repository, with manifests. No score changes, no
gate lowering, UNKNOWN is never 0, brackets/table sizes are never pooled.
Rating scope: BR3/BR4/BR5 focus, B5 important, B2 not important for rating;
Deck Fit bracket weights B2=0, B3=1, B4=2, B5=1.5, delta=1.5U+2P+0.5Q,
cap +/-4, blind H dominant, external contribution shown separately.

## Where the data lives
- PR #2335 `data/research/bewertung_neu_20261212/`: blind re-rating
  7,978 rows (TAM 1,649 + Chulane 6,329), raw, deckfit, validation,
  summary, iteration/pilot blind packages, pilot retest, statistik/,
  input/ (333 blind input waves, card facts only).
- PR #2325: Deck Fit prototype code/tests, sensitivity, summary and
  reports/ (per-card model-a rows), bracket-weight update.
- PR #2336: CCER phase-B freeze candidate B0-B4. PR #2330 phase-A anchor
  (stays open, do not merge; close only after #2336 merges).
- PR #2322: V2 audit packages. PR #2324 draft: provisional V2c, untouched.
- This branch: STAND.md, PROMPT.md, ABSPRACHE.md, github-stand.json and
  externe-daten/ (curated external data, cleaned: usage, bracket signals,
  guide evidence, playgroup, prices; nested audit zips omitted because
  their contents are in #2322/#2324; see externe-daten/MANIFEST.sha256).

## Order / blockers
1. #2331 self-hosted runner CI green on exact head, fresh-eye, merge.
2. Then serial merge chain, #2320 P0 first; fresh-eye + green required
   checks (quality/security/infrastructure) on exact head before any merge.
3. Rating: independent-family pilot + human holdout + retest before any
   production use. Gates NOT PASSED, calibration NOT_ESTABLISHED.

Manifests: MANIFEST-handover.sha256 at branch root of this push and
per-package manifests inside the folders above.
