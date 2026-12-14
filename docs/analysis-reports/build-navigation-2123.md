# BUILD comparison history · 2026-12-14

Refs #2123, #2272, #2428. DIRECTLY_VERIFIED on `1c94241845efc17194381ded44a2218278862e81`.
The bundled comparison restored its commander and both example cards on **12/12 persisted returns**
in headless Chromium 156.0.8078.79 on Linux. Each cell below covers two Back returns and one
Forward return to the comparison. All recorded native `pageshow.persisted === true`.

| Example | Desktop 2560×1440 | Touch emulation 390×844 |
| --- | --- | --- |
| TAM · Arcane Signet and Farseek | 3/3 | 3/3 |
| Chulane · Lotus Cobra and Tireless Provisioner | 3/3 | 3/3 |

## Reproduce

1. Set `COMMANDER_LAB_STUDIO_DATA` to an empty temporary directory and run
   `PYTHONPATH=src python -m commander_lab.studio serve --port 18763` on loopback.
   Launch Chromium through Playwright with `ignore_default_args=["--disable-back-forward-cache"]`.
   Before navigation, install a listener recording each document's pageshow persistence flags.
2. Open `theme_sources.html#tam` or `theme_sources.html#chulane`. Click the matching
   `curated_view/index.html#idea-<deck>` link. In the new tab navigate to the source page,
   then use Back, Forward and Back. The viewer's flags were `[false, true, true]`.
3. Navigate from sources to the same comparison URL in one tab. Use Back to sources
   and Forward to the viewer. The fresh viewer's flags were `[false, true]`.
   Wait for navigation commit and visible card content. A persisted page can resume without
   a new load event.
4. On each viewer visit check the selected commander and both names in `#compare`.
   Document scroll width matched viewport width. The RC2 + Partial V2 viewer displayed
   692/1,649 reviewed for TAM and 620/5,660 for Chulane. These counts describe the displayed
   overlay only and confer no approval on the underlying judgments.

NOT_RUN here: physical devices, other browsers, manual file persistence, populated Finder
return, purchase and ownership checks, draft writes, autosave and concurrent edits.
Overall BUILD acceptance remains open.

## Separate edit checks on the same application source

A second run used a disposable SQLite backup of an existing local test store with
one Chulane deck. Keep the original store untouched. External browser requests
were blocked. Each conflict check used two tabs in a fresh Chromium context.
The variant save used one tab in its own context. All card counts are editor counts, including the commander.

1. Desktop 2560×1440. Load the same 100-card revision in both tabs. Remove the
   first removable entry in one tab and wait for draft PUT 200. Remove the second
   removable entry in the stale tab. Its PUT returned 409, the conflict notice was visible and
   the status area contained at least two buttons in the DOM. Reloading the first tab restored 99/100 cards.
2. Touch emulation 390×844. Open the saved draft and use the overflow menu to
   save a separate variant. POST returned 200 with a revision ID. Reload and
   select that variant again. It showed 99/100 cards. In a fresh context the
   original branch still opened at 100/100.
3. In two touch tabs select that 99-card variant, then repeat the two distinct
   removals in the same order. First draft PUT 200, stale PUT 409, visible
   conflict and at least two buttons in the status DOM. Reloading the first tab restored 98/100.

These runs verify status, visible conflict notices and counts. They do not prove
card-by-card equality, recovery button visibility or outcomes, TAM editing or complete Finder
coverage. The original comparison checks above used a separate empty store.
