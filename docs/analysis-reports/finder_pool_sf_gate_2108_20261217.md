# Finder pool, 4–8P player scaling and S–F gate (Refs #2108), 2026-12-17

Scope: Studio finder, 4-card comparison, and Deckbuilder integration of the filtered relevant card pool, integrated 4–8P player scaling (without bracket scoring), and fail-closed S–F release gate. No new card ratings were produced in this change. Base: `de87a2fe`.

## What changed

- **Bracket-free 2-commander + 4–8P player scaling (`player_scaling.py`, `finder_pool_filter.py`, `rating_release_gate.py`):**
  - Replaced bracket-based evaluation contexts (`B3`/`B4`/`B5` scoring) with one integrated model per commander (`chulane`, `tam`) anchored at `6P` (`deltas["6"] == 0`, anti-double-weighting invariant) with focus on `6–8P` across five scaling directions (`positive`, `neutral`, `negative`, `conditional`, `nonlinear`) and channels (`direct`, `indirect`, `both`, `none`).
  - Bracket parameters (`bracket`, `bracket_*`) are rejected fail-closed (`HTTP 422`) on Finder and gate endpoints; EDHREC bracket fields (`B3`, `B4`, `B5`) remain visible strictly as read-only reference-deck cohort metadata and never adjust H scores or tiers.
- **Reversible hiding & overlay hygiene (`finder_pool_core.py`, `finder_pool_filter.py`):**
  - Over-budget unowned cards stay hidden by default while preserving `100%` of existing over-budget ratings (`631` Chulane, `381` TAM); an explicit opt-in toggle reveals hidden cards alongside `Carpet of Flowers` (`HOLD`, no invented score).
  - Fixed non-price data-problem overlay handling (`problem_type = "nicht_commander_legal"`, e.g. `Crusade`) so non-legal cards never enter `relevant_active` (`17,112 -> 17,111`).
  - Unowned cards without a local budget decision stay `budget_unknown` (never treated as free or zero).
- **Fail-closed S–F release gate (`rating_release_gate.py`):**
  - `release_status` remains `STOP`; no live S–F tier list is enabled. Option L3 (`nonland_only_l3`) unlocks only the nonland rating lane once external nonland qualification passes, while `land_lane` stays locked until external land calibration clears.
  - `H(players)` alone determines future tiers; deck fit, usage, ownership, budget status, and simulation results stay strictly separated.
- **Routes (`web.py`, `answer_models.py`):**
  - Strict read-only routes (unknown query parameters or `bracket` return `422`):
    `/api/finder-pool/{deck}` (`players=4..8`, `include_hidden`),
    `/api/rating-release-gate/{deck}` (`players=4..8`).
  - Opt-in Deckbuilder integration on `/api/pool`: `players=4..8`, `relevant_pool=true`, `include_hidden_over_budget=true` via `attach_pool_ratings`.
- **Frontend (`finder_pool_view.js`, `card_assessments.{html,js,css}`, `index.html`, `app.js`):**
  - Removed bracket switchers; added `4P–8P` seat switcher (`6P (Anchor)`, `7P (Focus)`, `8P (Focus)`), scaling type filter, effective `H(players)` sort, `Δ` delta badges, and `4P..8P` delta comparison strips (capped at 4 cards).
  - Added `#pool-players` and `#f-relevant-pool` filters plus `rating_h` sorting and scaling delta badges in Deckbuilder (`index.html`, `app.js`).

## Real-catalog verified Studio counts (`/home/antigravity/local_pool_filter_data/studio_live_2108/`)

Verified directly against the imported local collection (`1,655` card identities) and Scryfall Oracle catalog (`35,423` cards) on `players=6` (anchor) and `players=8`:

| Metric | Chulane (`6P` / `8P`) | TAM (`6P` / `8P`) |
|---|---:|---:|
| Total catalog rows (`include_hidden=True`) | `18,681` | `32,575` |
| Visible rows (default `include_hidden=False`) | `17,114` | `30,866` |
| Relevant active pool (`relevant_owned + relevant_within_budget`) | `17,111` (`926 + 16,185`) | `30,862` (`1,653 + 29,209`) |
| Over-budget hidden (rated preserved) | `1,567` (`631`) | `1,709` (`381`) |
| `budget_unknown` (never treated as zero) | `3` | `4` |
| Existing working judgments (`reviewed + single`) | `6,460` (`620 + 5,840`) | `4,633` (`692 + 3,941`) |
| `HOLD` | `1` (`Carpet of Flowers`) | `0` |
| `scaling_assessed` / `scaling_affected` (`4–8P`) | `29` / `24` | `31` / `26` |

Sample verified live scaling shifts (`6P anchor` -> `8P focus`):
- Chulane: `Drumbellower` `80 -> 90` (`+10`), `Avatar of Growth` `50 -> 40` (`-10`), `Baird, Steward of Argive` `55 -> 50` (`-5`).
- TAM: `Oath of Liliana` `80 -> 85` (`+5`), `Baird, Steward of Argive` `65 -> 60` (`-5`), `Rejuvenating Springs` `95 -> 95` (`±0`), `Propaganda` `40 -> 40` (`±0`).

Note: `builder.pool_cards` on `/api/pool?relevant_pool=true` returns `17,112` rows for Chulane (`1` commander row + `17,111` non-commander relevant active cards).

## Gate blockers (all `UNKNOWN` or `NOT_RUN`, none counted as `PASS`)

- External two-model-family independent blind ratings with operative rater isolation and custodian verification.
- Fresh nonland first-read panels (`48` unexposed cards) and Option-A follow-ups.
- Fresh TAM land calibration (Track 2 alternative: `12` L2 resource-ledger scenarios + `2 x 12` L4 synthetic lands + `15` unexposed real TAM nonbasic holdout lands).
- Mass coverage of remaining unrated / single-read cards (`37,891` first-read + `9,013` second-read = `46,904` remaining rating slots across `chulane` and `tam`).

## Evidence

Real-catalog 1920x1080 headless Chromium screenshots captured against the live local Studio DB (`studio_live_2108`):
- [Chulane 6P finder pool](finder_pool_sf_gate_2108_20261217/chulane_6p_finder_pool.png)
- [Chulane 8P scaling sorted (`Drumbellower` `H 90`, `6P base 80`, `Δ +10`)](finder_pool_sf_gate_2108_20261217/chulane_8p_scaling_sorted.png)
- [Chulane hidden over-budget cards & `Carpet of Flowers` `HOLD`](finder_pool_sf_gate_2108_20261217/chulane_hidden_over_budget_hold.png)
- [TAM 6P finder pool](finder_pool_sf_gate_2108_20261217/tam_6p_finder_pool.png)
- [TAM 8P four-card comparison (`Oath of Liliana` `Δ +5`, `Baird` `Δ -5`)](finder_pool_sf_gate_2108_20261217/tam_8p_compare_4_cards.png)
- [Deckbuilder `/api/pool` with `4–8P` scaling & relevant-pool filter](finder_pool_sf_gate_2108_20261217/deckbuilder_4_8p_scaling.png)
