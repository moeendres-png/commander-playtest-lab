# R2-simulate - review of 19b4f191c

Paths are relative to src/commander_lab/studio/ unless given in full. Scripts: find/tmp-R2-simulate/v1.py .. v5.py
(run with the scratch venv, fake game executors or synthetic logs; no engine was started).
VERIFIED = run; TRACED = read through all callers, not run. NOT_READ: none.
A search of the *SUMS* manifests for experiments.py, paired_comparison.py and paired.js found nothing; other modules not searched for hash binding.

### R2-simulate-01 P1 BUG card_outcomes.py:395-411
"Gezogen" and "Gespielt" only see the first three own turns: both sets are filled inside `elif len(own_turns) <= OWN_TURNS_SECONDARY`,
and the log reader (474-523) also stops there. A card cast on own turn 4 or later counts as neither drawn nor played.
The table headers (static/kartenauswertung.js:381-382) name no limit. Every late card (finishers above all) gets wrong n and win rate.
Second error in the same block: any own card in the graveyard is "played", so milled and discarded cards count as played.
VERIFIED v5.py: Craterhoof cast on own turn 4 missing from both; a "Milled Card" in the graveyard is in played_cards.
The test (tests/unit/test_sim_card_exposure_splits_1923.py) hand-writes drawn/played lists and never runs the extraction.
Fix: read the whole game for these two sets and take "played" from cast/land decisions and the battlefield; else label the columns "bis eigener Zug 3" and drop the graveyard. Bump CACHE_VERSION. Trade-off: full reads cost load time (not measured).
MATERIAL yes.

### R2-simulate-02 P1 BUG card_outcomes.py:838-890 (load_exposures)
Games are deduplicated by game_id only. simulieren.html:28, app.js:2936, paired.js:1486, web.py:479/500 all default to seed 1000,
so running the same deck and table twice replays the same deterministic games under new ids; each counts as a new independent game and the interval shrinks.
VERIFIED v2.py d9 at aggregate level: 20 synthetic games logged 5 times -> n 100, difference CI from [-28.2, 44.6] to [-8.5, 27.6] pp. That two real runs give identical games is taken from the determinism contract, not run here.
Fix: count one game per (seed, seats with deck hashes, jar, pin, pilot fingerprint), or per semantic_transcript_sha256 (play.py:594/616); report the rest as repeats.
MATERIAL yes.

### R2-simulate-03 P1 BUG simulations.py:2274, 2292
`<id>.series.json` is written once, at the end of run_worker. If the Studio is closed or crashes mid-series, the series is gone from the list and resume answers "no series record found", though finished game logs are on disk.
The "interrupted" state of normalize_disk_batch cannot arise from a real batch; test_studio_batch_history_persistence_2100.py hand-writes such a record.
VERIFIED v1.py c1. Fix: write the record atomically at start and after each game. MATERIAL no (unless >300 lines).

### R2-simulate-04 P2 BUG simulations.py:2276-2284, 2896
If saving to the store raises (locked DB), the series is "failed" without a record. Resume finds no remaining seeds and sets "completed" without saving: no run row, no record, old error text kept.
VERIFIED v1.py c2 (0 rows, 0 records, status completed). TRACED: a cancel that arrives after the last game takes the same resume path.
Fix: on resume with nothing left to play, still run the finish step; write the record in the failure path too.

### R2-simulate-05 P2 BUG simulations.py:2181 (from_saved_series), execution()
`style` is never stored, so a resume after a restart plays the rest with the default pilot style. VERIFIED v1.py c3 (0.7 -> None, fingerprint differs).
Fix: store and restore style. Reaches users only where a style is set.

### R2-simulate-06 P2 BUG simulations.py:2824-2895, 1509
Batch resume does not compare jar, engine pin or pilot with the first part (paired resume does, paired_series.py:3190-3289). After an update one win rate covers two pilots/jars; fingerprints are only joined with ", " and save_batch_to_store stamps today's engine pin on all games.
VERIFIED v3.py for the aggregate (two fingerprints -> one win_rate 0.5, n 2); missing resume check TRACED.
Fix: refuse resume on a difference, as paired does; take the pin from the logs.

### R2-simulate-07 P2 BUG simulations.py:2824-2912 (resume_batch)
The "already active" check releases the lock before the work starts: two quick resumes both start. VERIFIED v1.py c5 (interleaving forced with a barrier): every seed played twice into the same log ids. No cross-process reservation on resume either (TRACED).
Fix: set status to pending under the manager lock; claim the id like start_batch.

### R2-simulate-08 P2 BUG simulations.py:2843-2849
Resume without a ready engine is not refused (start_batch does, 2710). VERIFIED v1.py c6: all chunks start with engine None. TRACED: the remaining games then become failed rows instead of one clear message.
Fix: same check and message as start_batch.

### R2-simulate-09 P2 BUG simulations.py:1252
games_rotted = offered - cast over totals, not per game. One game offered-not-cast plus one cast-without-seen-in-hand gives 0 instead of 1. Same for "cast after offer" (cast/offered can exceed 1). Shown in app.js:3276-3277, 4317 and tierliste.js:425, 1207.
VERIFIED v1.py c7 (synthetic). Cast without offer needs a card never seen in a hand frame, e.g. cast from library or graveyard.
Fix: count per game `offered and not cast` / `offered and cast`.

### R2-simulate-10 P2 BUG paired_series.py:2618-2631, deck_series.py:387-401
running.lock counts as alive when its PID exists. The heartbeat is written and never read. After a crash and PID reuse the series stays "running"; the experiment cannot be withdrawn (TRACED).
VERIFIED v2.py d8: 104-day-old heartbeat, unrelated live PID -> alive. Fix: also require a fresh heartbeat (and refresh it), or store the process start time.

### R2-simulate-11 P2 BUG card_outcomes.py:99
CACHE_VERSION 6 dates from 2026-11-21 (f16efad48); drawn/played were added on 2026-12-01 (4b844bf5e) without a bump. Cached games from between have no played list and count as "not played". VERIFIED v2.py d10 (played key removed from entries: they are still accepted). Fix: version 7 (together with 01).

### R2-simulate-12 P2 BUG experiments.py:347-365
The seed check for a confirmation looks only at explorations. maturity.py:496-505 also counts seeds of controls and legacy series as used, and control_campaign.py:17-18 promises that. So a confirmation on control seeds is accepted, played, and then barred from R1.
VERIFIED v3.py: overlapping control accepted, overlapping exploration refused. The maturity side is TRACED. Fix: use the same seed set in both places.

### R2-simulate-13 P2 BUG simulate_export.py:237-246
The export row "Plan-SHA stimmt mit Plan und Serie überein" is PASS from plan_state alone, which compares plan file and index only (deck_series.py:779). A series with another plan SHA has status plan_mismatch and still exports PASS.
VERIFIED v2.py d25 on _controls with status plan_mismatch; not run through a full export. Fix: FAIL when entry.status is plan_mismatch. MATERIAL yes (evidence).

### R2-simulate-14 P2 BUG static/experiments.js:596
"Reproduzierbarkeit prüfen" calls api(path, {method, body}), but ui.js:408 is request(path, method, body). fetch gets an object as method, so the button always ends in an error. TRACED (not run in a browser); the route itself is tested, the button only by a static guard.
Fix: ctx.api(path, "POST", {}).

### R2-simulate-15 P2 BUG static/paired.js:1181-1193, 1215-1221; simulate_export.py:527-537
The conditions line reads job.table_size, mulligan_policy, pilot, seed_origin; the job payload has none of them. It always shows "Sitze: unbekannt ... Seeds: frisch", also for repeated seeds. The export invents "Policy: standard" and "Seeds: frisch" the same way.
VERIFIED v2.py d25 for the export; paired.js TRACED against the key list. Fix: fill from table/validity_block, unknown stays "unbekannt", drop the policy part.

### R2-simulate-16 P2 BUG chulane_diagnostics.py:792, 806
The bare alternatives `\bhexproof\b` / `\bindestructible\b` count a creature's own keyword, and even "loses hexproof", as protection for "creatures you control". VERIFIED v2.py d27 (4 texts). Fix: remove the bare alternative, add the granted forms.

### R2-simulate-17 P3 BUG maturity.py:913-924
_plan_fingerprint leaves out style although the docstring claims the same arguments as resolve_plan; a plan with a style never matches the current pilot. VERIFIED v2.py d20. Fix: pass style.

### R2-simulate-18 P3 DEAD experiments.py:972-1273
Knockout and screening planners (5 functions): only callers are tests/unit/test_sim_knockout_ablation_1924.py and test_sim_screening_1931.py. VERIFIED by git grep over the tree. Also faulty: a missing delta becomes 0.0 (1068). Remove about 300 lines plus the two test files.

### R2-simulate-19 P3 DEAD paired_comparison.py:1749-1862
compare_logs has no caller in src or scripts: tests (test_studio_paired_comparison.py, test_bridge_qualification_and_studio_1401.py, test_studio_db_c_paired_readiness.py) and one line in docs/STUDIO_GAME_VIEWER.md:218. VERIFIED by grep. It also pairs by deck_id only and pools deck states. Remove about 113 lines; move tests that cover shared helpers first.

### R2-simulate-20 P3 DEAD static/paired.js:208-212, 1663-1780, 1792-1813
Used by tests only: loadPairedPlanLines, renderControlArmsBuilder, formatStopAndNotDecidedSummary, MULLIGAN_POLICY_PROFILES/normalizeMulliganPolicy. renderPairedProgressCurve is called (1173) but needs job.progress_points, which nothing publishes; progressStateLabel serves only these. VERIFIED by grep. Remove about 145 lines.

### R2-simulate-21 P3 DUP small leftovers
paired_series.py:923 `_resolve_opponent_paths` alias (one use); card_outcomes.py:948 wilson_unrounded repeats simulations.wilson_score_interval; from_saved_series saved_workers/saved_batch are always overridden by resume_batch. TRACED. About 20 lines.

### R2-simulate-22 P3 SIMPLIFY simulate_export.py:224-430
_controls spells out 18 near-identical dict blocks; one row helper removes about 100 lines. TRACED.

### R2-simulate-23 P3 PERF card_outcomes.py:855, 872
A warm cache entry is read and validated twice per request (_is_cached, then _read). TRACED, not measured. Fix: keep the first result.

### R2-simulate-24 P3 PERF control_campaign.py:570-594; deck_series.py experiment views
Every gate evaluation loads all exposures of the games folder once per source control; one experiment entry reads its plan three times. TRACED, not measured.

### R2-simulate-25 P3 BUG simulations.py:2295, 2511-2550
_write_record is not atomic and hides OSError, so a full disk loses the series silently. After a chunk timeout, games that never started are recorded as failed "TimeoutExpired". TRACED.

### R2-simulate-26 P3 DOC static/kartenauswertung.js:386-397
The forest plot claims "the table's own order" but sorts by name; the table sorts by lower CI bound. TRACED. Fix: use outcomesSortCards (about 5 lines less).

### R2-simulate-27 P3 BUG pilot_audit.py:89-99
A repeated audit that crashes leaves its new plain file, but the old .gz is preferred. TRACED. Fix: remove the old .gz when a recording starts.

## Not a finding / open
- Refuted: double counting in Mission Control progress (_games_played excludes failed games); slow batch status (to_dict with 500 games: 10 ms).
- UNKNOWN: whether a JVM survives a chunk timeout. Only the play-batch process is killed, no process group; the bridge should end on stdin EOF, but a hung engine was not tested.
- Idea, not measured: batch series and paired series above 4 seats still use chunked play-batch while paired up to 4 seats uses GamePool. One path would remove the chunk code; needs a real game comparison first.
- Checked, no error found: O'Brien-Fleming looks, sign test, Mantel-Haenszel/Sato, Holm families, paired resume provenance, pool worker handling, series_reservation, audit sampling.
- Existing tests run: test_sim_knockout_ablation_1924, test_sim_screening_1931, test_studio_batch_history_persistence_2100: 12 passed.

Removable: about 680 lines of source (300 + 113 + 145 + 20 + 100 + 5), estimate, plus tests.
