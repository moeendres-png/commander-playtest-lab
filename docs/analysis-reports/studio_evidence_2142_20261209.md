# Commander Studio evidence checkpoint

Source lock `38daa3c38159168aa2f37840c3591c911423318d`. Refs #2142, #2143, #2144, #2145. Evidence only; no real-engine or qualification claim.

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

**Browser evidence complete: 6/6 synthetic viewport cases**, Chromium 143.0.7499.0, reduced motion, actual `partie.html` on the existing test server, seed 20261129, pinned source `38daa3c38159168aa2f37840c3591c911423318d`. No page errors, live engine or network card/price fetches. Reused the normal seat and stack renderers. Coordinates are CSS pixels; reachability means bounds fit in the viewport after scrolling, not that everything is visible at once.

| Seats | Viewport | Document width | Reachable names/life | Reachable rendered damage chips | Top stack item y before scrolling |
| --- | --- | ---: | --- | --- | ---: |
| 5 | 1440×900 | 1440 | 5/5 of each | 3/3 | 1353 |
| 5 | 1100×800 | **1284** | 5/5 of each | 3/3 | 1394 |
| 5 | 390×844 | 390 | 5/5 of each | 3/3 | 2610 |
| 6 | 1440×900 | 1440 | 6/6 of each | 4/4 | 1480 |
| 6 | 1100×800 | **1284** | 6/6 of each | 4/4 | 1521 |
| 6 | 390×844 | 390 | 6/6 of each | 4/4 | 2963 |

- Five seats show life 31/19/8/0/33; six show 31/19/8/25/0/12. At the eliminated seat, the UI shows 0 even though the fixture has −4. `Seat 1…6` names fit and long labels remain in titles. Damage chips identify Krag with 16 and 7, Veyra with 3, and Ketu with 21 at six seats. The additional published Ketu→seat 1 value is not one of the compact chips; the summary is not a completeness claim for all damage.
- The displayed top stack item was Burnout Bolt, reachable after scrolling in 6/6. Both middle-width cells exhibit **184 px page overflow**, and the top stack text is well below the mobile fold. These are readability findings, not claims about rules or match completion.
- Existing PLAY/TAM regression selection: 83/83 passed. No screenshots needed for the observed geometry; local browser logs were synthetic and are not committed.

Follow-up: #2157 (width at 1100 px).

## TAM – budget interaction

**Browser evidence complete: 5/5 synthetic interaction cases**, Chromium 143.0.7499.0 at 1440×900, pinned source `38daa3c38159168aa2f37840c3591c911423318d`. Used the actual TAM modal call site, app DOM helper and purchase renderer, with a stub for its local data response (three rows: €2, €12, and unknown). No external price requests, writes, checkout or page errors.

| Keyboard input | Rows | Subtotal | Invalid note | Focus |
| --- | ---: | --- | --- | --- |
| 5 | 1 | €2.00 | No | Budget |
| 1 | 0 | Unknown, not €0 | No | Budget |
| oops | 3 | €14.00 known subtotal | Yes, unfiltered | Budget |
| Clear | 3 | €14.00 known subtotal | No | Budget |
| Chulane control | — | — | — | 0 TAM controls, 0 data requests |

Budget was reachable after six native Tab presses from the open control; all four updates retained focus. Chromium AX tree reported the result container as generic with no live/atomic/relevant property (4/4); the page has no explicit live/status feedback for these updates. Actual screen-reader announcement remains UNKNOWN. Existing PLAY/TAM regression selection: 83/83 passed.

Follow-up: #2158 (accessible result announcement).
