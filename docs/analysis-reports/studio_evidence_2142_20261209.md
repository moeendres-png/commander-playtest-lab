# Commander Studio evidence checkpoint

Source lock `38daa3c38159168aa2f37840c3591c911423318d`. Refs #2142, #2143, #2144, #2145. Evidence only; no product-fix or real-qualification claim.

## SIMULATE – paired method

**SYNTHETIC: 6/6 API-fixture cases reproduced the same information loss.** Source lock `38daa3c38159168aa2f37840c3591c911423318d`. Used real `PairedSeriesBody`, POST, paired manager/persistence, fresh-manager GET/history, resume and export with the #1702 test player. No engine games.

| Request | Seats | Parsed / sent to manager | Snapshot / disk detail & history | JSON export before / after legacy index | Resume |
| --- | ---: | --- | --- | --- | --- |
| Explore | 6 | All three mode fields discarded | purpose=unspecified; no mode/stop rule | 404 / 200 with fallback `decide` | unspecified |
| Explore | 8 | Same | Same | Same | unspecified |
| Estimate | 6 | Same | Same | Same | unspecified |
| Estimate | 8 | Same | Same | Same | unspecified |
| No method key | 6 | No method fields | purpose=unspecified, then purpose absent in historical-control copy | Same | unspecified; legacy input lacked purpose |
| No method key | 8 | Same | Same | Same | unspecified; legacy input lacked purpose |

Explicit requests sent canonical `run_mode`, `purpose`, and `stop_rule`; parsed API model and manager call received none. Compare `web.py:398,1796`, `paired_series.py:1819,2466,2497`, `experiments.py:831`, `deck_series.py:804`, and `run_modes.py:62`. Existing export reads from the experiment index, hence 404 before building it; indexed legacy detail feeds the fallback, so the resulting `decide` is **not evidence that Decide was chosen**. Original method remains UNKNOWN. The six cases prove current behavior; they do not pass #2138 acceptance. Probe reused `tests.unit.test_seats_5_6_simulate_1702.lab` via `pytest -q -s -p no:cacheprovider -p tests.conftest` (6 passed). Browser dialog, real engine, and older real data NOT_RUN. Next: #2138 must preserve real method or explicit unknown through all consumers, including the legacy export fallback; no production edits here.

## PLAY – large-table viewport

**SYNTHETIC fixture inspected (2/2 sizes); browser geometry NOT_RUN (0/6).** Source lock `38daa3c38159168aa2f37840c3591c911423318d`, `tests/js/browser/scenario.js`, seed 20261129. Fixture life at five seats: 31, 19, 8, −4, 33; at six: 31, 19, 8, 25, −4, 12. Public commander data carries Krag → 16/7 in both, plus Ketu → 9/21 at six; the scenario supplies several stack entries, including Moonlit Rite. These are fixture values, not verified rendering. The real synthetic server started. The cloud browser could not reach its local port; the local Chromium executable is absent and standard provisioning failed. No screenshot or DOM measurements are claimed.

| Seats | 1440×900 | 1100×800 | 390×844 |
| --- | --- | --- | --- |
| 5 | NOT_RUN | NOT_RUN | NOT_RUN |
| 6 | NOT_RUN | NOT_RUN | NOT_RUN |

Next: run the existing `tests/js/browser/server.js` harness with supported Chromium, use actual seat/stack regions and capture geometry at the six fixed viewports. No changes to PLAY or any active branch.

## TAM – budget interaction

**SYNTHETIC component result: 5/5 cases. Browser keyboard, viewport and AX-tree NOT_RUN.** Source lock `38daa3c38159168aa2f37840c3591c911423318d`. Exercised the exact `openTamPurchase` function from `app.js` and `StudioWishlist.tamPurchaseView` from `wishlist.js` in Node with a minimal replaceChildren shim, mocked read endpoint, no checkout, writes or actual price traffic. Three temporary rows: €2 entered, €12 entered, unknown.

| Input | Rows | Subtotal | State |
| --- | ---: | --- | --- |
| 5 | 1 | €2.00 | input node retained |
| 1 | 0 | unknown | not €0; input node retained |
| oops | 3 | €14.00 of 2 known | invalid input shown |
| cleared | 3 | €14.00 of 2 known | invalid notice gone |
| Chulane control | n/a | n/a | 0 price requests, 0 price controls |

The rendered results have no explicit `aria-live`, `role=status`, alert or log. That is a DOM-props observation, not a screen-reader result. The shim verifies control identity, not keyboard focus. Browser connection/provisioning blocked as in #2144. Next: verify Tab/focus and announcements with a real browser; don't modify #2141 or translate/change prices as part of this probe.
