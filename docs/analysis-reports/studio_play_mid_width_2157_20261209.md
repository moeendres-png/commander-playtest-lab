# PLAY controls at five and six seats

Refs #2157 and #2144. Baseline `a11737999b1c46bf06063beda4c55051d62b54b5`. The desktop control bar forced the pass controls, turn text and bridge status into a single flex line. The pass controls and adjacent status extended beyond the document viewport at medium widths. The bar now wraps from 1001 to 1360 pixels. This range bridges the existing mobile wrapping and the compact desktop layout described in #1933.

## Chromium evidence

SYNTHETIC. The Playwright check uses the shipped PLAY page, the existing test server and seed `20261129` with reduced motion. The before run swaps in only the baseline CSS. Measurements are document widths in CSS pixels.

| Table | Viewport | Before | After |
| --- | --- | --- | --- |
| 5 seats | 390 × 844 | 390 | 390 |
| 5 seats | 1100 × 800 | 1283 | 1100 |
| 5 seats | 1440 × 900 | 1440 | 1440 |
| 6 seats | 390 × 844 | 390 | 390 |
| 6 seats | 1100 × 800 | 1283 | 1100 |
| 6 seats | 1440 × 900 | 1440 | 1440 |

After scrolling each item into view, all six cases show the expected seat names and life totals, three or four commander-damage chips with source names, and the top stack item. At 1100 pixels the centers of all three pass buttons receive pointer hits at each table size. Tab from Continue reaches To my turn in all six cases. At 390 pixels the existing board bar covers the pass-button centers after scrolling on both the base and the patch. Mobile pointer interaction is tracked in #2171.

Reproduce with Chromium installed for Playwright using `python -m pytest -q tests/unit/test_play_animation_pipeline_1937.py -k large_play_table`. Live-engine and owner-workstation measurements are outside this evidence.
