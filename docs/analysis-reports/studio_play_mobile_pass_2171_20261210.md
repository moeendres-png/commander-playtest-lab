# PLAY mobile passing controls (#2171)

Source lock: main `41275a72af713c48f060f5f5b98054566370c15e`, after #2211. SYNTHETIC native Chromium 143, existing PLAY page and seed `20261129`, with five and six seats. This is a browser layout check, not an XMage or owner-device result.

## Cause and change

The mobile page is a vertical flex container. At 390 px the toolbar was allotted 5 px despite 327 px of vertical content. At 1000 px it was allotted 5 px for 132 px of content. The overflowing pass buttons sat under the following board bar in the normal stacking order. The board bar itself was static, not sticky, and Tab still reached the buttons.

At or below 1000 CSS px, keep the toolbar's natural height when the passing group is visible. The board bar stays in normal flow. There is no JavaScript scroll, overlay stacking change, moved button, or engine change. The rule does not apply when the pass group is hidden or above the mobile breakpoint.

## Native results

The table gives the measured toolbar height and center hits per seat count. Both five and six seats produced the same measurements.

| CSS width | Base toolbar | Patched toolbar | Base pass hits | Patched pass hits |
| --- | ---: | ---: | ---: | ---: |
| 390 | 5 px | 330 px | 0/3 | 3/3 |
| 999 | not remeasured | 135 px | not remeasured | 3/3 |
| 1000 | 5 px | 135 px | 0/3 | 3/3 |
| 1001 | not remeasured | 72 px | not remeasured | 3/3 |
| 1100 | 72 px | 72 px | 3/3 | 3/3 |
| 1440 | not remeasured | 36 px | not remeasured | 3/3 |

All 12 patched cases preserved width, the board bar's content and its own action, and the pass group's forward/reverse Tab order. The 36 mouse clicks and six touch taps in a protected priority window hit their intended buttons without changing scroll position or submitting any answer. At 390 px in a separate noncritical priority window, a deliberate mouse click and a deliberate Enter activation each submitted only the engine-offered pass. Native 390 px before and after captures for both seat counts show the board bar no longer covering the keyboard-focused pass row.

Reproduce with Chromium installed for Playwright: `python -m pytest -q tests/unit/test_play_mobile_pass_controls_2171.py`.
