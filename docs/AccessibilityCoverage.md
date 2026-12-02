# PLAY Accessibility Coverage (#1917)

This document defines the tested accessibility requirements for Commander Studio PLAY surfaces
and maps each requirement to its automated verification.

## Automated Coverage (CI-Enforced Today)

All checks below run automatically via [`tests/js/accessibility.test.mjs`](../tests/js/accessibility.test.mjs)
and [`tests/unit/test_play_accessibility_1917.py`](../tests/unit/test_play_accessibility_1917.py):

| Requirement | Contract | Automated Verification |
|---|---|---|
| Contrast floors (color tokens) | Text tokens >= 4.5:1; decision amber >= 3:1 against darkest playmats across both themes | `tests/js/accessibility.test.mjs` (`contrast`, `partie.css` token pairs) |
| Reduced motion | `prefers-reduced-motion` blocks disable non-essential animations | `tests/js/accessibility.test.mjs` (`partie.css` `@media (prefers-reduced-motion)`) |
| Color never the sole signal | Tapped, attacking, targetable, playable, and arrow states carry non-color shape/text/glyph cues | `tests/js/accessibility.test.mjs`, `drag_target_ux.js` (`ARROW_LANGUAGES`), `seat_plate.js` |
| Screenreader names | Every icon-only button provides an accessible name (`aria-label` / text) | `tests/js/accessibility.test.mjs` |
| Keyboard-only play | Space / Enter / Shift+Enter and focusable interactive controls (>= 24x24 CSS px, WCAG 2.5.8) | `tests/js/accessibility.test.mjs`, `partie.html` / `partie.js` |
| Dialog focus management | Modal dialogs trap focus and restore focus on close | `tests/js/accessibility.test.mjs` |

## Runtime `axe-core` E2E (`NOT_RUN` — External Harness Gap)

- **Status:** `NOT_RUN` (not a pass).
- **Reason:** The repository currently carries no vendored `axe-core` package and no installed Playwright browser runtime in standard CI (`requirements/lock.txt` is unchanged per `AGENTS.md` §4/§10).
- **Next step:** Once a vendored `axe-core` + Playwright E2E harness is approved and added, run it over every Studio PLAY screen and a scripted live game, and record its pass/fail evidence here.
