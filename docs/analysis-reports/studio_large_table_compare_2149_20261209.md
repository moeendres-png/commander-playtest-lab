# Studio large-table comparison audit, 2026-12-09

Refs #2148, #2149, #1167. Source lock: main `38daa3c38159168aa2f37840c3591c911423318d`, tree `708b26db27b36fc2a20502b66f7f9b7dd70f67d4`. Main unchanged at the pre-report refresh.

## Scope and ownership

Owner brief (2026-12-09): “SIMULATE — der Simulator (bis 8 Sitze).”, “PLAY — das Spielen gegen die Engine (bis 6 Sitze).”, “BUILD nur die TAM-Seite”; “Studio-Sprache ist Englisch”. No paid service, engine/pin or sealed qualification change, no reserved paths, fresh-context review and all local/CI gates before merge.

Read AGENTS.md, onboarding, charter Q1–Q11 and relevant Owner-register excerpts, source and active claims. Full project runtime audit and complete register reading are not claimed. Open PRs at the source lock: #2147 placements, #2139 paired-start lock, #2140 defender display, #2141 TAM budget coverage, #2133 rating. #2143–#2145 are existing evidence tasks; #2123, #2124, #2125 are existing audit, English conversion and human mana-payment failure. No takeover. #1528 and #1662 parts 2–4 remain Owner-gated.

## Finding and narrow implementation

`run_compare.js` previously assigned a missing numeric value the axis midpoint, and admitted missing categories into the categorical scale. The table remained the authoritative displayed data. Missing numeric results could masquerade as observations (CODE_DERIVED, confirmed by synthetic renderer regression).

On the owned branch, omit the entire line when any selected axis is unknown or non-finite. Use only fully plottable runs in the scales; retain all runs in the comparison table, including a real zero. List omitted run IDs and axes with plotted n/N in English. A run missing delta may still be plotted on seats and budget. No inference of result or Rules state, no changes to simulation math, storage, pilot, maturity, tiers, price, hidden information or engine.

## Evidence

- Regression commit `f50e88ea78a9c525b808efaf9d8070ec7c1d9b6c`; implementation commit `6a235cd0793dbf81bb2dc51777e80213fa6376cb`.
- Local isolated copies were reconstructed from connector text; `git hash-object` matched GitHub blobs exactly: base JS `dbb51fecea72b906e1afdefb4370f2f89275225a`, patch JS `dacf3a55d2ff06fbd49bcd1887c11fa260c2aba3`, new test `b82acd02391cc1875d0bff5c9c84b6a9bfa87cdc`, existing test `19d7d28751127fc55fda4a7102ce020cdf2ef512`.
- `python -m pytest -q tests/unit/test_sim_history_unknown_plot_2149.py` on base: 1 failed as expected, five polylines instead of three. On patch: 1 passed. Synthetic 6/7/8-seat controls, missing delta, nonfinite value, absent policy, selected-axis changes, zero, all missing, omission note.
- `node --check src/commander_lab/studio/static/run_compare.js`: PASS.
- `python -m pytest -q tests/unit/test_sim_history_compare_1930.py tests/unit/test_sim_history_unknown_plot_2149.py -k 'not test_index_html_loads_run_compare_before_paired'`: 3 passed, 1 deselected. The index/weights test requires files not copied into the isolated directory. No test or gate was disabled in the repository.
- These are DIRECTLY_VERIFIED local synthetic module checks, not browser, engine, simulated game, or qualification evidence.
- Full checkout blocked: `git ls-remote https://github.com/moeendres-png/commander-playtest-lab.git refs/heads/main` could not resolve github.com in this shell. Ruff absent. Broad shard suite, lint/type checks, docs checks, browser and XMage runtime: NOT_RUN. Fresh-context review: UNKNOWN/not performed. CI at final head must still be checked. No merge.

## Prioritized continuation

| Priority | Work | User value / constraints |
| --- | --- | --- |
| SIMULATE P0 | Finish #2149 gates and review | Never mistake an absent result for a measured outcome. |
| SIMULATE P1 | Audit run comparison provenance and completed versus attempted pair counts | Make comparisons trustworthy when 6/7/8-seat runs have different coverage or unknown environment. Existing source suggests attempted count is used as completed fallback; separate issue after ownership check. |
| SIMULATE P1 | Evaluate reproducible history and export readiness via stored manifest and methods | Reopen a run without guessing how it was configured; coordinate with #2143, no duplicate work. |
| SIMULATE P2 | Plan large-table land-count axis study | Compare identical opponents/seed assignments within each seat count, report uncertainty, no execution of gated #1528, no result maturity promotion. |
| PLAY P0 | Existing #2125 and #2144 | Complete a human game and keep six-seat life/damage/stack readable. No parallel write. |
| PLAY P1 | Audit existing public damage matrix and event display after evidence | Show source and recipient only if authoritative public data exists; life delta is not damage attribution. |
| PLAY P2 | Audit keyboard/reduced motion when unclaimed | Readability without visual overload; respect gated #1662. |
| TAM P1 | Audit cohort/ownership separation and superfriends filters after #2141/#2145 | Keep active_91 separate from curated_b2_4 and show missing evidence as unknown. |
| TAM P2 | Coordinate TAM English labels with #2124 | Consistent terminology; no new price integration, purchases or collection changes. |

## Handoff

Draft PR only. Next agent with a full checkout: verify latest main and PR head, review active claims and exact diff; run check_fast.sh, focused tests and broad Studio shards, ruff, mypy, Node syntax, docs classification/links as applicable, and a fresh-context review (MATERIAL per SR32 for simulation-result wording) on exact head. Check all applicable CI jobs, required quality/security/infrastructure, and mergeable clean, no unresolved threads. Do not merge without PASS or hide missing checks. Re-read main/tree after any lawful merge and release claim. No other write surfaces owned by this branch.

## Integration follow-up

Refs #2152 and #2155. The comparison draft was handed off without an active writer, and its original branch remains unchanged. The integrated patch reads the stored table size rather than the number of tested seats per seed, and serializes SVG coordinates separately from localized display text. A full fresh-context review of the production and test changes at `20172e7378c6fd9e3b784e33af7d40907251aeff` passed (five focused tests, Node syntax and Ruff; negative control on the original baseline). This report update records the handoff; check the current pull request for exact-head local gate and main-target CI status. No live engine or qualification claim is made by this report.
