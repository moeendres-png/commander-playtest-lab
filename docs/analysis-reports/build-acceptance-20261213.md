# BUILD Runtime Acceptance Report (Chulane & TAM), 2026-12-13

Refs #2123. Baseline `fd204631109e4b822fd0f039e8a9d08da22dd37d`.

This report documents the isolated end-to-end BUILD runtime acceptance across both active
commanders (**Chulane, Teller of Tales** and **Tam, the Possibility**), on Desktop (`1366×768`
and `1440×900`) and Mobile (`390×844`), using isolated copies of real collection, deck, corpus,
and usage data outside the repository. No live tier list, production rating import, or XMage
engine qualification is claimed here.

## Isolated Real-Data Fixture

- **Collection:** `data/research/collection_1655/` (1,655 inventory rows; 927/927 Chulane legal pool COMPLETE).
- **Card Facts:** Public Scryfall `oracle_cards` bulk snapshot (35,420 cards, stored outside repo).
- **Chulane Usage & Corpus:** `data/research/deckbuilder_1655/` and repo research corpora (10,128 source decks, 59,820 Chulane signal rows, 147 cohorts).
- **Chulane Deck:** Confirmed 100/100 snapshot `data/research/tam-chulane-judgments-20261213/chulane-2026-12-08.txt` (`chulane-2026-12-08`, 79 distinct entries, 100 cards).
- **TAM Evidence:** `data/research/tam_evidence_20261211/` (5,690 observations, 139 valid unique Archidekt decks, EDHREC bracket signals B2–B5, curated references, guide evidence).
- **TAM Decks (per Owner decision 2026-12-13):** No owner TAM deck exists; acceptance used explicitly labelled 100/100 reference decks from `tam_curated_references.json`: `tam-ref-draftsim-b3` ("Referenzdeck: TAM draftsim-b3 (kein Owner-Deck)") and `tam-ref-foiltilt-b4` ("Referenzdeck: TAM foiltilt-b4 (kein Owner-Deck)").

## Defect Found & Fixed During Acceptance

- **Finding:** On `tierliste.html` at Mobile `390×844` (both Chulane and TAM), `#top .pill { white-space: nowrap }` in `app.css` beat `#tier-pill` specificity, causing `#tier-pill` ("Usage: counted n/N, not strength · Game outcomes: not rated") to clip and overflow the document horizontally (`scrollWidth = 394 > clientWidth = 390`). Additionally, `#pool-body .table-wrap { overflow: visible }` needed `overflow-x: auto; max-width: 100%` below `700px`.
- **Fix (`src/commander_lab/studio/static/tierliste.css`):** Added `#top #tier-pill { white-space: normal; max-width: 100%; flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere }` inside `@media (max-width:600px)` and `#pool-body .table-wrap { overflow-x: auto; max-width: 100% }` inside `@media (max-width:700px)`.
- **Verification (Before -> After):**
  - Before fix: `tierliste.html` Chulane `394/390` (FAIL), TAM `394/390` (FAIL).
  - After fix: `tierliste.html` Chulane `390/390` (PASS), TAM `390/390` (PASS), visually verified via before/after mobile screenshots.

## Acceptance Matrix (All Checks PASS)

| Area | Scope | Viewport | Result | Observed Evidence |
| --- | --- | --- | --- | --- |
| Chulane BUILD load & layout | `chulane-2026-12-08` (100/100) | 1366×768, 1440×900, 390×844 | PASS | `100 / 100`, 0 overflow (`1366/1366`, `1440/1440`, `390/390`) |
| Chulane all 16 BUILD tabs | `list`, `state`, `numbers`, `evidence`, `plan`, `packages`, `check`, `facts`, `tokens`, `compare`, `similar`, `diff`, `modules`, `primer`, `cut`, `sim` | 1366×768, 390×844 | PASS | 16/16 reachable, 0 overflow, 0 errors |
| Chulane collection-only boundary | No price/Richtwert UI on Chulane | 1366×768 | PASS | No purchase price UI shown on Chulane |
| Chulane edit, autosave & reload | `+1` Forest -> `PUT /draft` (200) -> reload | 1366×768 | PASS | `100 / 100` -> `101 / 100` -> reloaded `101 / 100` |
| TAM BUILD load & layout | Labelled `tam-ref-draftsim-b3` & `tam-ref-foiltilt-b4` (100/100 each) | 1366×768, 1440×900, 390×844 | PASS | Both reference decks loaded cleanly, 0 overflow |
| TAM all 16 BUILD tabs | All 16 `#deck-tabs` destinations | 1366×768, 390×844 | PASS | 16/16 reachable, 0 overflow, 0 errors |
| TAM edit, autosave & reload | `+1` card -> `PUT /draft` (200) -> reload | 1366×768 | PASS | Draft persisted cleanly across full reload |
| TAM Tierliste / Finder | `tierliste.html?commander=Tam, the Possibility` | 1366×768, 390×844 | PASS | 0 overflow (after CSS fix), missing prices never shown as `0 €` / `0,00 €` |
| Secondary BUILD pages | `tierliste.html`, `decks.html`, `daten.html` | 1366×768, 390×844 | PASS | All rendered with 0 overflow (after CSS fix) |
| Two-tab conflict (3 scenarios) | `chulane-2026-12-08` & `tam-ref-foiltilt-b4` via `POST /revisions` (`X-Studio: 1`, `expected_parent`) | API/Browser | PASS | Tab B save `200`, Tab A stale `409 Conflict`, Tab A reload+save `200` (both commanders) |
| Revision readback & CSRF | `/api/revisions/{id}` & missing `X-Studio` check | API/Browser | PASS | 100/100 readback (Chulane 79 distinct, TAM FoilTilt B4 97 distinct); missing header rejected `403` |
| Runtime hygiene | Console errors, uncaught pageerrors, HTTP 5xx | All viewports | PASS | 0 console errors, 0 pageerrors, 0 HTTP 5xx |

## Operational Note & Boundaries

- Rapidly cycling all 16 analytical tabs in <5 seconds queues heavy analysis endpoints (`/api/castability`, `/api/deck-facts`, `/api/similar`, `/api/evidence`) against the single local server worker; normal interactive editing (`PUT /draft`) completes immediately.
- Evidence classification: `DIRECTLY_VERIFIED` for local isolated browser/API BUILD acceptance; `NOT_RUN` for XMage engine games and PLAY/SIMULATE native play (out of scope for BUILD acceptance).
- Before/after screenshots were captured outside the repository in the session artifact directory (no binary screenshots or private data committed).
