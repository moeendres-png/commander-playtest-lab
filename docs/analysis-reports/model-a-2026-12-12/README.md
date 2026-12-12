# Deck Fit Score — Research Prototype V3 (2026-12-12)

`G = clamp(H + Δ, 0, 100)`, `Δ = 1.5·U + 2.0·P + 0.5·Q`, `|Δ| ≤ 4`.
Blind judgment H is stored unchanged; H, components, Δ and G are reported
separately. **Missing family weights are not renormalized** — a missing
signal stays `null` (unknown, not measured neutrality) and contributes no
points. Cap derivation: 2·4 < noise gate 10, so external evidence alone
cannot reverse a blind gap of ≥10 points. Weights are research hypotheses,
not calibrated parameters. **Provisional, calibration NOT_ESTABLISHED,
production BLOCKED. No card was re-rated.**

- **Bracket weighting (owner decision 2026-12-12):** B2 irrelevant,
  B3 basis, B5 important, B4 most important:
  `w = {B2: 0, B3: 1.0, B4: 2.0, B5: 1.5}`. Each bracket cohort is
  computed separately (own counts, shrinkage, role reference, min-n gate;
  raw counts never pooled). Within one evidence family the qualifying
  bracket signals form the weighted mean
  `F = Σ_b w_b·v_b / Σ_b w_b` with `v_b = raw_b·reliability·context`;
  the family contribution is `weight·F`, so the ±4 cap holds and a single
  present bracket behaves exactly as before. B2 is recorded as
  `BRACKET_WEIGHT_ZERO` and never enters the denominator. A bracket
  weight never overrides min-n/quality gates (TAM B5 has 10 decks: all
  `INSUFFICIENT_N`, no points despite w=1.5). Missing brackets are not
  imputed; missing families are still not renormalized. Blind H keeps its
  B3 4–8P reference context; bracket weighting applies to the external
  evidence Δ only.
- **U usage (0 to +1.5, positive-only):** per bracket cohort (never pooled),
  Beta-Binomial shrinkage (50 pseudo-decks) toward the role reference
  within the same deck+bracket, only the uncertainty-exceeding positive
  deviation: `U_b=min(1,max(0,L95(p̃−p_role))/0.20)`, min-n 100 effective
  decks per bracket. Applied run: TAM EDHREC capped-list B3/B4/B5,
  Chulane EDHREC inclusion B3/B4 + B5 capped-list signals; context factor
  0.5 (commander+bracket fit, strategy not fully verified). Rare usage
  gets no automatic malus.
- **P play results (±2.0):** matched-winrate only, interval d*, shrinkage
  200, /10pp, min-n 200 per arm, pilot concentration ≤15% required and
  must be known. **The available Playgroup atlas is cast-vs-library and
  therefore DESCRIPTIVE_ONLY — it contributes no points.** No matched
  data is present yet; that is the main external data gap.
- **Q guides (±0.5):** `Q=Σq/(n+2)·t`, at least two independent fitting
  sources, context factor 0.25 in the applied run (4P guides, no 6–8P
  evidence). Mentions and loop-only recommendations earn nothing.
- **Context factors:** 1.0 full fit / 0.5 strategy unverified / 0.25
  bracket missing or general multiplayer / 0 no fit. An unknown or
  pooled cohort label (all-bracket aggregate) is `CONTEXT_MISMATCH`,
  never a bracket signal.
  4P evidence is never presented as measured 6–8P performance.
- **Double counting:** one signal per `evidence_family_id` and
  `lineage_id` (EDHREC/Archidekt/Moxfield inclusion/synergy/lift = one
  usage family; old/new snapshots replace, never add).
- Simulation, price, ownership, salt, views: no input field, by construction.
  Existing Usage Tier List unchanged; this is a separate versioned score.

## Applied run (7,978 provisional cards, gates NOT PASSED)

| Deck | Rows | Δ≠0 | Δ mean | Δ max | Blind only |
|---|---|---|---|---|---|
| TAM | 1649 | 123 | 0.0315 | 0.8438 | 1349 |
| Chulane | 6329 | 1114 | 0.0212 | 0.75 | 395 |

Bracket-weighted run (B3 w=1, B4 w=2, B5 w=1.5, B2 w=0). Qualifying U
signals: TAM B3 265 / B4 261 / B5 0 (283 recorded `INSUFFICIENT_N`);
Chulane B3 5188 / B4 3665 / B5 207. The B3-only sensitivity variant
reproduces the previous run exactly (TAM Δ≠0 115, Chulane 1028), which
cross-checks the aggregation.

Honest asymmetry: Δ is never negative in this run because U is
positive-only by design and P has no qualifying matched data. Δ is a
bounded evidence bonus, not yet a symmetric correction.

## Sensitivity (aggregates, see sensitivity.json)

Cap 0/2/4/4.5, usage shrinkage 25/50/100, usage min-n 100/200/400,
context scale, weights ±20%, bracket weights equal (1/1/1) and B3-only,
leave-one-family-out. Grid points above
the contract (cap 4.5, weights ×1.2, context scale 2.0) are hypothetical
sensitivity probes only, never contract values. Baseline Δ≠0:
TAM 123,
Chulane 1114.
Leave-out-U collapses Chulane Δ≠0 to
0 (usage is the only
qualifying family there today). Performance min-n 200/400/769 could not be
varied on real rows — no matched-winrate data exists yet.

## UI concept (experimental, not activated)

English product surface, separate from Usage Tier List and blind bands.
Example assumes full context fit (factor 1.0); the applied run used 0.5/0.25:

```
Example Card — CHULANE · B3 · 4–8P reference · Provisional
Blind assessment 75 | External evidence +1.95 | Deck Fit 77.0
Usage evidence +1.20 · Observed gameplay +0.50 · Guide evidence +0.25
External contribution limit ±4.0 · Evidence coverage: U/P/Q present|missing
Simulation NOT_COLLECTED · Calibration NOT ESTABLISHED
```

Rules: missing evidence renders as "Blind only", never as measured 0;
component contributions and context factors are inspectable; differences
below the ±10 uncertainty guideline are not presented as a precise ranking;
Slot Fit (current deck need) stays a separate decision layer and never
rewrites the historical card score.

## Tests

Test matrix T01–T38 implemented in `tests/unit/test_external_evidence.py`
(identity/overlap, half-up rounding, hash, cap/clamp, cohort isolation,
lineage dedup, context caps, descriptive-only cast data, min-n, pilot
concentration, guide rules, price/ownership/simulation invariance, stale,
order invariance, atomic import, idempotence, partial decklists), plus
no-renormalization, guide-shrinkage, Fresh-Eye hardening tests
(NaN/Inf counts and quality rejected, empty guide ids rejected,
single Q context factor) and bracket-weighting tests (owner order
B4>B5>B3>B2=0, B2 zero/dilution-free, B4 double B3, B5 between, shares
sum to family contribution, same lineage across brackets kept, duplicate
within a bracket dropped, insufficient bracket excluded from the
denominator; 58 tests total, all passing).
