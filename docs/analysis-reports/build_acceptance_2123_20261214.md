# BUILD Desktop 2560x1440 Acceptance Report (Refs #2123)

- **Date:** 2026-12-14
- **Exact `main` HEAD verified:** `db9d1731aee367a83fe1f73a33bc126ebc9b2581` (tree `c5e975b44b896a724407bb80fd2829cd8893e14a`)
- **Viewport:** Desktop `2560x1440`, DPR `1` (headless Chromium via Playwright against live local Studio server)
- **Scope:** BUILD only (Chulane, Teller of Tales + Tam, the Possibility). PLAY and SIMULATE were not touched or tested (`NOT_RUN`).
- **Evidence classification:** `DIRECTLY_VERIFIED` for executed local Playwright/Chromium checks, Node JS unit tests, and pytest unit tests on `db9d1731`; `UNKNOWN` / `NOT_RUN` for unmeasured surfaces (e.g. live Scryfall/Cardmarket price downloads, Windows native install, PLAY/SIMULATE).

## 1. Prerequisites Merged Before Acceptance

1. **PR #2432 (`Refs #2279`)** — EN/DE singular/plural grammar for TAM protection counts (`tam_protection.js`, `tam_protection.test.mjs`). Updated onto `16ca1825`, independent fresh-context review PASS (`759cbf74`), 16/16 hosted CI checks PASS, merged at `76e98860`.
2. **PR #2429 (`Refs #2248 #2254`)** — Evidence ledger conflict/blank/duplicate-key validator (`scripts/analysis/plan_ledger_audit_2248.py`, `tests/unit/test_plan_ledger_audit_2248.py`). Updated onto `76e98860`, independent fresh-context review PASS (`b14b0e62`), hosted CI checks PASS, merged at `b41965c7`.
3. **PR #2435 (`Refs #2278`)** — Lifted the artificial 2-card UI cap on explicit TAM mana scenario cards to `StudioTamPayability.MAX_RESOURCES` (32), preserving 4 comparison slots, explicit scenario confirmation, bounded solver (`MAX_RESOURCES = 32`, `MAX_SEARCH_NODES = 30000`), and `close()` DOM cleanup (`tam_abilities.js`, `tam_payability.js`, `tam_decision.test.mjs`). Independent fresh-context review PASS (`3c178a03`), 16/16 hosted CI checks PASS, merged at `db9d1731`.

## 2. Real-Data Test Environment (Disposable Store)

A fresh disposable Studio store was created outside the repository (`/tmp/studio-accept-2123/`, never committed) from repository data:

- **Collection:** `data/research/collection_1655/` rebuilt via `scripts/build_inventory_workbook.py` and imported via `python3 -m commander_lab.studio --data /tmp/studio-accept-2123 import-inventory` → `1,655` cards, `1,655` inventory rows (`1,650` exact printing candidates, `5` unresolved, `36` multi).
- **Chulane deck (`chulane-real-2123`):** `Chulane, Teller of Tales` + full 99-card list from `data/decks/chulane_current.txt` (`100 / 100` cards, `0` missing from collection).
- **TAM deck (`tam-real-2123`):** `Tam, the Possibility` + 59 owned collection cards (11 owned Planeswalkers, owned artifacts/lands from `collection_1655`, `60 / 100` initial draft). Owned cards were never tested as purchases (`Zukauf`).
- **Curated research comparison:** Autoloaded embedded snapshot (`src/commander_lab/studio/comparison.jsonl.gz`) covering TAM (`1,649` entries: `692` gegengeprüft, `957` Einzelurteile, `0` HOLD) and Chulane (`5,660` entries: `620` gegengeprüft, `5,040` Einzelurteile incl. `1` HOLD) without a file picker.

## 3. Automated Test Suites on Exact `db9d1731`

| Suite | Command | Result |
|---|---|---|
| Full Studio JS unit suite | `node --test tests/js/*.test.mjs` | **258 / 258 PASS** |
| TAM decision & payability JS suite | `node --test tests/js/tam_decision.test.mjs tests/js/tam_payability.test.mjs tests/js/tam_compare.test.mjs tests/js/tam_protection.test.mjs` | **70 / 70 PASS** |
| BUILD Python unit suite (TAM + Chulane + Budget + Ledger Audit) | `PYTHONPATH=src python3 -m pytest -p no:cacheprovider -q tests/unit/test_studio_chulane_budget.py tests/unit/test_studio_tam_prices.py tests/unit/test_plan_ledger_audit_2248.py tests/unit/test_tam_*.py tests/unit/test_chulane_*.py` | **542 passed, 29 subtests passed** (0 failed) |

Note: Budget/Zukauf price filter tests (`tests/unit/test_studio_chulane_budget.py`, `tests/unit/test_studio_tam_prices.py`, `tests/js/chulane_budget_zukauf.test.mjs`, `tests/js/tam_finder_price.test.mjs`) use explicitly synthetic (`SYNTHETIC`) price fixtures only; unknown/stale prices (>14 days) never default to `0 €`, and owned cards are unaffected by price caps.

## 4. Desktop 2560x1440 Live Browser Verification

Every BUILD route was loaded at `2560x1440` (DPR 1) against `http://127.0.0.1:8765` on `db9d1731`:

| Route / View | `overflowX` | Console / Page Errors | HTTP ≥ 400 | Visual Inspection & Notes |
|---|---:|---:|---:|---|
| `/` (Chulane Real 2123, 100/100) | `0` | `0 / 0` | `0` | 8-column card grid, wrapped sidebar checkboxes, mana curve and stacks clean |
| `/` Check tab (Chulane) | `0` | `0 / 0` | `0` | Data check (`No issues found`), Engine check, Simulation readiness (`83/83` unique cards) clean |
| `/` (TAM Real 2123, 60/100) | `0` | `0 / 0` | `0` | `Tam, the Possibility` WUBRG header, 11 owned planeswalkers, `Find Planeswalker abilities` + `Discover cards for Tam` visible |
| `/` Check tab (TAM) | `0` | `0 / 0` | `0` | Data check honestly flags `60 cards (a Commander deck has 100)`, Simulation readiness `60/60` |
| `/decks.html` | `0` | `0 / 0` | `0` | Clean layout; `0` source decks shown honestly (`denominator: 0`) when corpus not imported |
| `/tierliste.html` | `0` | `0 / 0` | `0` | Usage-only view, EN rules-text fit clean; rightmost `Inclusion` column scrolls inside table container |
| `/daten.html` | `0` | `0 / 0` | `0` | Clean 2560x1440 grid, `Collection: 1,655 cards`, honest `Missing` layer indicators; see minor visual note below |
| `/curated_view/` (TAM autoload) | `0` | `0 / 0` | `0` | Autoloaded `1,649` TAM entries without file picker; centered 1440p container width |
| `/curated_view/` (Chulane switch) | `0` | `0 / 0` | `0` | `5,660` Chulane entries (`620` gegengeprüft, `5,039` Einzelurteile mit H, `1` HOLD) |

### Interactive Deliberate-Edit & Persistence Check

- Opened `TAM Real 2123` (`60 / 100`), clicked owned card `Abolish` → modal `Add to deck` → closed modal → clicked `Save revision` → deck updated to `61 / 100` (saved revision `tam-real-2123@9815c65ea70a1dfd`).
- Reloaded in a fresh Chromium context and re-selected `Tam, the Possibility` → deck reopened unchanged at `61 / 100`.
- Confirmed zero automatic deck mutations on page load or commander/deck switch.

### Local Screenshot Artifacts (kept outside repository, SHA-256)

- `01_index_build.png`: `9aa3fe83ac532df7afdea3afbd668ea9e3d56ddb82924366cc6476706aa8cebb`
- `02_decks.png`: `0594b1549592a6146c5eef0a7fac8597d5664bee08043c43c71ca4aab1ebd2c7`
- `03_tierliste.png`: `f97af1224a3022be7c050cf231abca441947a9f2f4b839535c5396576e42ee0b`
- `04_daten.png`: `895263198fddee90916864ac2200557693d7fcc63e92429cc71ace77b78b5f21`
- `05_curated_tam.png`: `8be509d88abf0c33d2e55d291d28d8913d0f3096c92a73ebb75fd2f2e0659d83`
- `07_chulane_check_2560x1440.png`: `804abe1d7032f50fd7c7aba713c01df4a8a42475a467b4a14b5953666f729119`
- `08_tam_build_2560x1440.png`: `9179536b650245ddbcc1f7c5a4d4429e49997b255d327e37e3e75d1680e10d2c`
- `09_tam_check_2560x1440.png`: `346a7a7301bf685d119029f6920f42ba160b74e00988c17d4acec5fc008484dc`
- `10_curated_chulane_2560x1440.png`: `91f945dc44c386c5bf3bed39d07cea73fc039a2afc1a766fe5a754edd3d15580`

## 5. Open Points & Remaining BUILD Backlog Triage

### Minor Visual Observation (Non-Blocking)
- **`/daten.html` at 2560x1440:** When 5 cards sit in a single row (`minmax(460px, 1fr)`), the `Game Changer band` sub-table inside the rightmost card (`Corpus, universes & signal alerts`) requires horizontal scroll inside the card (`Decks with unresolved...` header is partially clipped until scrolled). Page-level `overflowX` is `0`.

### Remaining Open BUILD Issues (Live Status as of `db9d1731`)
- **#2239 (Budget Finder):** Chulane 5 € / 2 € caps and 14-day Scryfall staleness guard merged in #2433; TAM Discovery budget filter & live Scryfall/Cardmarket price coverage audit remain open for follow-up.
- **#2278 (TAM Mana Scenarios):** Multi-card scenario selection up to `MAX_RESOURCES = 32` merged in #2435; broader deck-wide payment analysis / deeper card registry coverage remain open.
- **#2279 (TAM Protection):** EN/DE singular/plural fix merged in #2432; compact protection review remains low-priority per 2026-12-14 scope alignment.
- **#2248 / #2254 (Evidence for TAM & Chulane Finders):** Ledger conflict validator merged in #2429; #2407 stays HOLD; fresh B4 → B5 → B3 evidence expansion (separated by source/archetype/job/bracket/n/N, never folded into H/tier) remains open.
- **#2310 (Chulane Diagnostics), #2277 (Reference Explorer), #2260 (Decision Workspace), #2272 (Private Reviews/Autoload), #2148 (Large-Table Usability), #1558 (BUILD Efficiency):** Core features verified on `db9d1731`; remaining issue-specific follow-ups stay open for incremental PRs.
- **#2108 (Rating v4 BUILD Remainder):** 7,308 working judgments (1,649 TAM + 5,659 Chulane + 1 HOLD) autoloaded in `/curated_view/`; #2358 and #2413 stay Draft/HOLD; targeted missing collection ratings and disputed cases remain open (no blanket re-rating, no averages, no live tier list without Owner go).
- **#2280:** Remains deferred until re-entry gates are met.
- **#2123:** Remains open overall because PLAY and SIMULATE full-runtime acceptance are outside this BUILD-only acceptance (`NOT_RUN`).
