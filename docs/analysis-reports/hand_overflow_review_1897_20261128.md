# Differential review — PLAY hand overflow #1897

**Reviewed code head:** `3ad8eefe8a7036730af4325e9d5ca825b418f3ed`
**Base:** `origin/main` `0a4e09b5a88b5184ce8193c898311e96d8488604`
**Reviewing session:** Cline worker, high effort, `differential-review` workflow
**Code-review verdict:** **APPROVE — no blocking findings**
**Repository integration status:** **INDEPENDENT_REVIEW_PENDING**. This is the worker's differential self-review, not a separate fresh-context reviewer and not merge authorization.

## Executive summary

| Severity | Count | State |
|---|---:|---|
| CRITICAL | 0 | none |
| HIGH | 0 | none |
| MEDIUM | 0 | none |
| LOW | 1 | resolved at reviewed head |

**Residual risk:** LOW. The change is local PLAY presentation and pointer/keyboard interaction. It adds no network calls, credentials, persistence, Rules decisions, or backend APIs. Engine-option classification and submission code are unchanged.

**Key metrics:** 14/14 changed files analyzed (100%, including visual review of six PNGs); 975 insertions and 28 deletions; one production hand-dock surface; zero high-blast-radius functions; zero security regressions found.

## What changed

Seven commits implement the fixed 56-px-strip hand geometry, overflow inputs/counters, shared fixed hover portal, transformed-bounds clamping, synthetic evidence, and portal metadata scrubbing. The normal merge commit `394fab4fe` integrates the upstream Studio foundation and is included in the base comparison, not counted as new out-of-scope behavior.

- `hand_ux.js`: medium interaction risk, low blast radius; one hand element per page and three `partie.js` hook sites.
- `partie.js` / `partie.css`: low presentation risk; `renderHandDock`, `showCardZoom`, and the existing hand tile are the only affected surfaces.
- Python and Node tests: low risk; assertions were strengthened, not removed.
- `.gitignore`: one pre-existing local-tool ignore rule, committed separately.
- Analysis report and six synthetic screenshots: evidence only, no executable production path.

## Finding resolved during review

### LOW — visual portal retained delegated zoom metadata

**Before:** the deep clone removed object/drag metadata but retained `data-zoom-name` on the tile and main button. The current delegated Z handler uses event-target lookup and the portal is pointer-transparent and unfocusable, so no exploit was demonstrated. Retaining action metadata was nevertheless unnecessary and could become a wrong-card zoom path if focus or delegation changed later.

**Resolution:** `hand_ux.js:673-679` now removes `data-zoom-name` on the clone and every descendant. `tests/js/hand_ux.test.mjs:169,175,233-234` seeds both attributes and asserts they are absent from the portal clone and child. Full JS result after the fix: **11 PASS, 0 FAIL**.

## Adversarial interaction analysis

1. **Forged portal action:** clicking the enlarged clone cannot submit an engine option. The clone has no event listeners, `pointer-events:none` (`partie.css:267`), no object/drag/zoom metadata, and no `zoomMetaRegistry` entry. Original tiles and their engine-authorized handlers remain separate.
2. **Scroll gesture suppresses a real action accidentally:** suppression starts only after horizontal drag arbitration and lasts 250 ms (`hand_ux.js:959-980`). Draggable hand cards are excluded at pointer-down (`hand_ux.js:924-934`). Tests verify a post-drag click is suppressed, the following ordinary click is not, vertical movement does not scroll, and engine-draggable cards do not start tray dragging.
3. **Hidden-information crossing:** the portal clones only the already-rendered, principal-scoped hand tile. It reads no other seat, store, frame, or engine object and creates no observation or log channel. Face-down tiles remain the same `(verdeckt)` text.
4. **Unreachable cards / wrong geometry:** pure geometry tests cover counts 1–30 and multiple widths. Real Chrome measured fixed 128-px cards; the 25-card 1280×720 case scrolled 120 px by wheel, reached 248/248 at End with the last card visible, and returned to zero at Home.
5. **Portal overlay outside viewport:** original-tile dimensions and centre-scale offsets are used. CDP checked actual transformed bounds on all 960 samples; every portal was `179.2×221.2` px and within the viewport.

## Historical context

`git blame origin/main -L 2239,2241 -- src/commander_lab/studio/static/partie.js` attributes the removed generic `hover(mainBtn, …)` line to `d509106d64`, the original hand-feature change for #1819/#1820, not a security fix. `bindCardZoom`, `bindPointerDrag`, `onHandCardActivate`, and their engine-offered option checks remain intact. No removed validation, authentication, privacy, or Rules guard was found.

## Test coverage and evidence

- Full JS: **11 PASS, 0 FAIL**.
- Scoped hand/board/foundation Python: **11 PASS, 0 FAIL**.
- Broad PLAY block in UTF-8 mode: **41 PASS, 1 SKIP/NOT_RUN** for unavailable Java 21 bridge configuration.
- Ruff lint/format and `git diff --check`: **PASS**.
- Synthetic Chrome/CDP: **6/6 cases, 960/960 sweep samples, 0 failures, 0 browser errors, 0 CDP issues**.
- Evidence details and screenshot hashes: `docs/analysis-reports/hand_overflow_1897_20261128.md`.

**Coverage limits:** no live engine PLAY game, real image backend, or Java-21 bridge run. These remain `UNKNOWN`, not PASS. Browser images are `SYNTHETIC`, not runtime card-behavior or qualification evidence. #1934 zone feeds are out of scope.

## Recommendations

### Before any merge (blocking process gates)

- Obtain the repository-required independent fresh-context review on the exact final PR head.
- Require `quality`, `security`, and `infrastructure` to pass on that same head.
- Re-review any subsequent code delta; do not treat this worker self-review as independent approval.

### Non-blocking follow-up

- Exercise a live PLAY hand with drag-to-play, discard/target selection, and real card images when the normal Studio runtime is available.
- Keep #1934 separate; no graveyard/exile feed was fabricated or added.

## Methodology and confidence

FOCUSED/deep review of all 14 changed files, one-hop caller tracing, removed-line blame, explicit adversarial click/hidden-information scenarios, test-gap analysis, and visual inspection of all six screenshots. Confidence is **medium-high for the reviewed local UI scope** and **not a claim of live-engine runtime coverage**.
