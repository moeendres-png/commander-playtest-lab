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
