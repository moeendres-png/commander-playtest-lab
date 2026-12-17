# Finder pool and S–F gate (Refs #2108), 2026-12-17

Scope: Studio finder integration of the relevant card pool and a fail-closed S–F release gate.
No ratings were produced in this change. Base: `e9542e24`.

## What changed

- `finder_pool_filter.py`: reversible hiding of over-budget cards. Ratings are never deleted.
  The filter reads no price table: an unowned card without a price status is `price_unknown`
  (never 0, never shown).
- `rating_release_gate.py`: S–F gate matrix. `release_status` is `STOP`; no live tiers.
  H alone determines a future tier; deck fit, usage, price, ownership and simulation stay separate.
- Routes (read only, strict query parameters, others answer 422):
  `/api/finder-pool/{deck}` (players, bracket, include_hidden) and
  `/api/rating-release-gate/{deck}` (players, bracket). Opt-in on `/api/pool`:
  `relevant_pool=true`, `include_hidden_over_budget=true`.
- UI: gate banner, hidden-card toggle, context labels, four-card comparison (cap 4) kept.
- 18 contexts (2 commanders × B3/B4/B5 × 6P/7P/8P): no rating moves between contexts.

## Kept ratings

Over-budget ratings kept (6P/B3): Chulane 631, TAM 381. Carpet of Flowers (Chulane) stays HOLD;
no value was invented.

## Gate blockers (all UNKNOWN or NOT_RUN, none counted as PASS)

- Two independent rater families and operative isolation with external custody.
- Fresh land panels (simple, time-dependent, conditional): Owner decision on the panel shape open.
- Nonland first read and follow-ups.
- Rating coverage of the remaining contexts (8P/B4 shows 0 reviewed).

## Evidence

Screenshots (preview seed, headless browser against the Studio daemon): see
`finder_pool_sf_gate_2108_20261217/`: Chulane 6P/B3, hidden cards revealed with Carpet of Flowers
HOLD, TAM 6P/B3, TAM 8P/B4 (context separated, no transfer), four-card comparison.
The preview seed lacks the full catalog; its counts are not official coverage.
