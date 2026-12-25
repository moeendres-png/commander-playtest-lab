# R3b-tam review (commit 19b4f191c)

Paths are under src/commander_lab/studio/ unless stated. Nothing in the checkout was modified.
All 19 files on the list were opened and read. NOT_READ: none.

Price rule (AGENTS.md §12): no violation found. Only web.py and __main__.py import tam_prices; a grep for
the price tables outside the price/store/export modules finds only help/source text; missing price stays
unknown (_cents rejects <= 0). The Chulane purchase view is permitted by §12 (register E26).

### R3b-tam-01 P2 PERF  tam_finder_evidence.py:340
`_exact_observation_name` runs a full scan of scryfall_card (`instr(' // ' || name || ' // ', ?)`) per call.
`tam_guides.load_notes` calls it per guide card (tam_guides.py:238 and :250), and `/api/tam/discovery` passes
load_notes on every request (web.py, guide_loader): every page, filter and detail click pays it.
VERIFIED: synthetic catalog of 34,000 rows, find/tmp-R3b-tam/perf.py: load_notes 0.597 s per call,
_exact_observation_name 20.3 ms per call.
Fix: build the set of face names once (one pass over names containing ' // ') and test membership, or restrict
the scan to `name LIKE '% // %'` plus indexed front_name equality and compute the map once per request.
Lines removable: 0. MATERIAL: no (Studio read path; keep the fail-closed identity tests).

### R3b-tam-02 P2 BUG  tam_reference_admission.py:324
/api/tam/reference works only while the local catalog is exactly the 2026-12-07 Oracle bulk: `_catalog`
requires 35,420 rows with the pinned source_id and the pinned projection hash over the WHOLE catalog. A normal
`import-scryfall <newer file>` / import-all runs `DELETE FROM scryfall_card` (catalog.py:614-617) and writes a new
source_id, so count is 0 and the route answers 503 catalog_snapshot_incomplete for good; the page asks the user
to check the 2026-12-07 snapshot, i.e. to go back to an old catalog. Documented as deliberate
(docs/analysis-reports/tam_reference_explorer_2277.md:11), so this is a product decision. Whether the Owner's
catalog is still that file: UNKNOWN.
TRACED (catalog replace path -> _from_pinned_snapshot/_catalog count -> web 503 -> tam_abilities.js ~1270).
Fix: bind only the referenced Oracle IDs (identity, legality), drop the whole-catalog projection, printing scan,
ReferencePins/manifest self-hashes (constant compared with constant on the only product path) and the test-only
`admit_tam_reference`; or delete the explorer (544 py + about 130 JS + tests).
Lines removable: ~250 (simplify) or ~670 (delete). MATERIAL: yes if deleted or more than 300 lines.

### R3b-tam-03 P3 DEAD  tam_payability.py:1
808-line solver that no route, CLI or module imports. Whole-repo grep: only importer is
tests/unit/test_tam_payability_2278.py (1055 lines). The product runs static/tam_payability.js (602 lines);
tests/unit/test_tam_decision_2260.py runs the JS suite, not this module. No qualification manifest names it.
VERIFIED: grep; plus 6000 random scenarios through both (find/tmp-R3b-tam/diff.py): 0 outcome differences,
265 reason-only differences (JS reports replacing_static/unknown_effects before unmodelled_cost).
Fix: port Python-only test scenarios to tests/js/tam_payability.test.mjs, then delete module, its test, the
shard-weight entry and the "mirrors tam_payability.py" comments in the JS.
Lines removable: 808 src + ~1055 test. MATERIAL: yes (>300 lines).

### R3b-tam-04 P3 DUP  tam_prices.py:1380
purchase_guide_values / chulane_purchase_guide_values (:1517) repeat dedupe, snapshot and per-card lookups;
_tam_working_list(:618)/_chulane_working_list(:659) and _is_tam_only(:600)/_is_chulane_only(:653) differ only in
commander name. TRACED. Fix: one helper parameterised by commander and error. Keep the commander gate.
Lines removable: ~70. MATERIAL: no.

### R3b-tam-05 P3 DEAD  tam_prices.py:133
chulane_budget_cap_cents, _effective_fresh_cents (:1495) and the response fields within_budget/budget_caps are
read by no page: wishlist.js chulanePurchaseRows recomputes price and cap itself (it reads only budget_cap_cents).
Only tests/unit/test_studio_chulane_budget.py reads the two fields. The cap rule exists three times
(here, finder_pool_core.py:123, wishlist.js:755). TRACED (grep). Related, outside my list:
chulanePurchaseRows' stale-approximation branch looks unreachable.
Fix: drop the server-side within_budget/budget_caps computation. Lines removable: ~35. MATERIAL: no.

### R3b-tam-06 P3 DEAD  tam_prices.py:1070
selected_guide_value: the only product caller passes trend_only=True; the low-price basis path (~:1103-1120) is
reached only by tests/unit/test_tam_finder_guide_2241.py:87. TRACED (grep). Fix: drop the flag and that path.
Lines removable: ~15. MATERIAL: no.

### R3b-tam-07 P3 DUP  tam_cardmarket.py:59
Python Filters.query/card_slug/card_link duplicate wishlist.js (the links the user clicks). The Python link only
fills tam_cardmarket_price.source_url, which nothing reads back, and `link_kind`, which app.js ignores. A parity
test exists (test_studio_tam_cardmarket.py:115). TRACED. Fix (optional): stop building the link server-side;
keep the column for stored data. Lines removable: ~25. MATERIAL: no.

### R3b-tam-08 P3 BUG  __main__.py:1298
`import-tam-prices` catches nothing: an undated or bad file ends in a traceback (the other price import catches).
VERIFIED: `python -m commander_lab.studio --data <tmp> import-tam-prices x.json` -> traceback ending in
"ValueError: no bulk date". `import-tam-cardmarket-csv` (:1324) catches KeyError/ValueError but not OSError, so a
missing file is a traceback too (TRACED).
Fix: catch (OSError, ValueError) -> SystemExit in both. Lines removable: 0. MATERIAL: no.

### R3b-tam-09 P3 DEAD  tam_finder_price_snapshot.py:85
coverage(), candidate_count, file_sha256, FinderEstimate.archive_set_code/archive_collector_number are read only
by tests/unit/test_studio_tam_finder_price_snapshot.py; BudgetAlternatives.job (tam_budget_pairs.py:44) is read
by no product code. TRACED (grep in tam_prices/web/tam_discovery). Keep the parser's input validation.
Lines removable: ~20. MATERIAL: no.

### R3b-tam-10 P3 DEAD  tam_shortlist.py:60
ShortlistEntry and apply_change (:157) are used only by tests/unit/test_tam_shortlist_2240.py.
VERIFIED (grep src, tests, scripts). Lines removable: ~20. MATERIAL: no.

### R3b-tam-11 P3 DUP  tam_shortlist_store.py:113
_tam_identity/_sole_tam/_draft_tam/_verified_variant (:113-207) and tam_finder_evidence
_unique_canonical/_is_tam/_authorize (:53-133) authorise the same TAM variant with different strictness (the
store also rejects bad non-commander draft rows, duplicate JSON keys, and counts bytes, not characters). The
evidence route uses one, discovery and shortlist the other. TRACED. Fix: one authoriser (the strict one).
Lines removable: ~60. MATERIAL: no, unless acceptance changes (then needs its own test).

### R3b-tam-12 P3 SIMPLIFY  _tam_guide.py:1
Data fields the loader never reads: land_facts, table_effect, group, labels, limits, observed_on, strategy_cards
id/examples/mechanics (some asserted by tests). The blob is 59,961 of a 60,000-byte limit (tam_guides._MAX_BYTES):
39 bytes more and all notes and tips are silently empty (CI test catches it). VERIFIED (loaded all 34 cards and
5 tips; size and hash measured). Fix: drop unread fields, re-pin the digest.
Lines removable: ~150. MATERIAL: no.

### R3b-tam-13 P3 BUG  tam_discovery.py:1373
sqlite3.Error/OSError/RuntimeError become ScopeError -> HTTP 403 "TAM Discovery is not available for this
variant"; a locked or damaged store (timeout 1 s) is reported as a wrong deck. Same in
tam_finder_evidence.py:563. The shortlist routes use 503 store_unavailable. TRACED.
Fix: separate store error -> 503. Lines removable: 0. MATERIAL: no.

### R3b-tam-14 P3 DEAD  tam_draft_roles.py:95
Profile, digest, the `profiles` parameter (assess/read/read_local), the "reviewed_profile" source and the
store-based read() (:359) have no product caller: web.py calls read_local(folder, scope) only. Only
tests/unit/test_tam_draft_roles_2260.py. TRACED (grep incl. static JS). Lines removable: ~45. MATERIAL: no.

### R3b-tam-15 P3 DEAD  tam_decision.py:296
board_subtypes (:296) and guide_coverage() (:306) are called only by
tests/unit/test_tam_decision_projection_2260.py (guide_coverage serves as the drift guard for the GUIDE_COVERAGE
constant). TRACED (grep). Fix: delete board_subtypes; move the recount into the test.
Lines removable: ~60. MATERIAL: no.

### R3b-tam-16 P3 SIMPLIFY  tam_walker_fit.py:19
13 records stored as an escaped JSON string literal, then checked at runtime against a hash of that same literal
plus type/count checks. This guards nothing a test does not. TRACED. Fix: plain tuple of records, keep the
per-card Oracle-text fingerprint (the real gate), move counts into the test.
Lines removable: ~50. MATERIAL: no.
