# R3a-build review report (commit 19b4f191c)

## Findings

### R3a-build-01 P2 BUG  src/commander_lab/studio/decks.py:1322
Deck dossier export always prints "Ø Manawert ohne Länder: unbekannt": it reads `shape["average_mana_value"]`, but `builder.deck_shape` returns `mana_value` / `mana_value_known`.
VERIFIED: find/tmp-R3a-build/dossier.py prints "Ø Manawert ohne Länder: unbekannt" while deck_shape returns {'mana_value': 3.0, 'mana_value_known': 3.0}.
Fix: read `shape["mana_value"]` (decide what to show with unknown values: known average plus count of unknown). ~1 line. MATERIAL no.

### R3a-build-02 P2 BUG  src/commander_lab/studio/decks.py:1375-1380
Dossier role lines print "<role>: cnt / <nonland> Nichtländer", but `builder.deck_roles` counts every main-zone card including lands, so numerator and denominator are different populations (result like "ramp: 29 / 1 Nichtländer").
VERIFIED: same script.
Fix: denominator = all main-zone cards (label "Karten"), or count nonlands only. ~2 lines. MATERIAL no.

### R3a-build-03 P2 BUG  src/commander_lab/studio/castability.py `draw_sample_hand._can_cast` (~l.1180-1192)
The sample hand counts a dual land once per colour and ignores hybrid/Phyrexian symbols, so it reports unpayable spells as payable ("N von M Zaubern sind allein mit diesen Ländern bezahlbar", tisch.js). Tundra + Forest "can pay" {W}{U} (Tundra pays only one); {B/R}{B/R} is "payable" with W/U/G lands. This is the exact error deck_castability fixed in #1751 (module text, point 3).
VERIFIED: find/tmp-R3a-build/hand.py (same base: `_joint` returns with_both=0, sample hand says True). `_joint` itself matched brute force on 1500 random cases.
Fix: reuse `_joint(groups_of_kept_lands, nonland=0, draws=n_lands, min_lands=mv, need)` >0 for the colour test; report hybrid cards as unknown (None) or include them as one group requirement. ~10 lines, replaces ~8. MATERIAL no.

### R3a-build-04 P3 DEAD  src/commander_lab/studio/signals.py (SignalFileReport, import_signal_file, import_signals_directory, Mapping branch of evaluate_core_signal_rate_alarms)
Only callers: tests/unit/test_signal_rate_alarm_1416.py. SignalFileReport mirrors the FileReport TypedDict field by field (to_dict/from_dict) and import_signal_file is a second import path beside import_signals (would misread combos/decklist/topdeck files as bracket files).
TRACED: grep over src/scripts/tests. Fix: delete; port the test to import_signals. ~150 lines. MATERIAL no.

### R3a-build-05 P2 BUG  src/commander_lab/studio/packages.py build_plan step status (~l.690)
A role step shows the green badge "in mittlerer Hälfte" (static/packages.js:68) when only `known_spans // 2` of its roles lie in p25–p75: 3 of 7 for interaction. Rare roles with p25 = 0 count as "in span" at 0 cards, so a deck with no removal/board wipe/counterspell/protection can be badged "in middle half".
TRACED: status = "IN_SPAN" if in_span_count >= max(1, known_spans // 2). Fix: require all known roles in span, or show "x von y Rollen in der Hälfte". ~3 lines. MATERIAL no.

### R3a-build-06 P3 BUG  src/commander_lab/studio/packages.py upgrade_path (~l.815,830)
`float(dcard.mana_value or 0.0)` / `pcard.mana_value or 0.0`: an unknown mana value is used as 0 and shown as a numeric "Δ MW" (packages.js:231) — violates "unknown is never 0". TRACED. Fix: send mv_delta None and print "unbekannt". ~4 lines. MATERIAL no.

### R3a-build-07 P3 DEAD/PERF  src/commander_lab/studio/strength_view.py `compute` + strength.py `score_pool`
tier_stability (64 random + 2xN variants), weight_families, unknown_breakdown, stability block, role_totals, borderline_count, tier_counts(_by_kind), confidence_by_denominator(_level), zero_count_thin, confidence_basis, mixed-cohort note fields are computed and put into the /api/strength answer, but no static page reads any of them (web `_project_strength_summary` keeps card_id,name,tier,index,present,is_land; the Python consumers paired_series/ranking_check use only tier/index/name). Only tests read them (test_studio_strength*.py, test_studio_strength_ui1365.py, test_studio_tierliste_e0.py).
TRACED: grep of every key over static/*.js (no hits). MEASURED: synthetic 1000-card pool, score_pool 0.163 s, tier_stability alone 0.178 s (find/tmp-R3a-build/st.py): more than doubles the scoring time per uncached strength request.
Fix: delete the unused figures and their tests; keep tier/index. ~350-450 lines. MATERIAL yes (>300 lines). Check the Owner register before removing anything E25 keeps as "usage data view".

### R3a-build-08 P3 DUP/PERF  src/commander_lab/studio/universe_view.py:741 `_combo_partners`
Second, uncached reader of spellbook_combos.json (11 MB) beside builder._cached_combo_partners (content-stamp cache); parsed on every GET /api/cards/{id}/cooccurrence with a universe or card filter.
VERIFIED: 3 calls 0.21/0.24/0.23 s each. Fix: use builder's cache (key form "a||b" or return the dict from one cached helper). ~10 lines. MATERIAL no.

### R3a-build-09 P3 DUP  src/commander_lab/studio/universe_view.py `_build_context` vs `_extra_entries`; `pool_spread` vs `pool_spread_for_spec`
Duplicated ~25-line raw_hits/spellings block and duplicated ~25-line "universe" result dict. TRACED (read both). Fix: one helper each. ~45 lines. MATERIAL no.

### R3a-build-10 P3 DEAD  src/commander_lab/studio/universe.py:1027 `cooccurrence` (+ CooccurrenceRow/CooccurrenceResult, l.158-172)
Third co-occurrence implementation; no caller outside tests/unit/test_studio_decklist_universe.py (the route uses universe_view.card_cooccurrence, the builder its own with `cooccurrence_pairs`).
TRACED: grep src/scripts/tests. Fix: delete, move the test assertions to universe_view.card_cooccurrence. ~85 lines. MATERIAL no.

### R3a-build-11 P3 DEAD  src/commander_lab/studio/tiers.py `TierParams.cuts/fallback_tier/from_dict`, `_cut`; _coerce.to_float
Left over since Q1-b5: from_dict is called only by tests/unit/test_studio_decklist_universe.py:374-490; `cuts` only chooses SHARE_CUT vs BELOW_LOWEST_CUT, which tierliste.js:122 shows as the same text; to_float is used only by _cut.
TRACED. ~45 lines. MATERIAL no.

### R3a-build-12 P3 DEAD  unused functions/constants (no reference in src/scripts/tests/static/config, or test only)
No reference at all: builder._as_int (l.605), builder._percentile (l.1808), understanding_field_v4.with_understanding_v4 (l.423, 31 lines), understanding_field.CRITERION_NAME, finder_pool_core._as_opt_int (l.172), deck_facts.NOTE_REASONS, state_export._DEFAULT_DRAFT_KEYS.
Test only: land_advisor._compact (test_studio_perf_equivalence.py:221), state_export.write_start_copy (test_studio_state_export.py:396-411) and _TABLE_NAMES_V1 (:897), answer_cache.folder_stamp (test_studio_perf_equivalence.py:999), card_understanding_v4.load_meta (test_studio_understanding_v4.py:36).
VERIFIED: grep -rnw over src scripts tests tools .claude config .github docs. ~100 lines. MATERIAL no.

### R3a-build-13 P3 BUG src/commander_lab/studio/evidence.py:360 (_figure_row)
`captured = None` is a constant, so a card_signal inclusion figure is always `snapshot_known=False` → need "EDHREC_TIME_UNKNOWN" (badge "EDHREC-Zeit unbekannt", tierliste.js:39) although signals import stores `source.snapshot_date` for that file (signals.py:1147-1163, card_signal.source_id). Also the docstring (l.384) and comment (l.492) name `inclusion.commander_inclusion`, a module that does not exist (the figure is builder._edhrec_entry). TRACED. Fix: carry source.snapshot_date in builder's signal entry and use it (or join in _figure_row); fix the two comments. ~6 lines. MATERIAL no.

### R3a-build-14 P3 BUG src/commander_lab/studio/evidence.py:786,792,806 (role_alternatives)
`float(str(card["mana_value"] or 0))`: an unknown mana value (card_fact NULL) is counted as 0, so the swap table shows "Gleich"/"+n" (tierliste.js:1275) and sorts by it although the value is unknown. TRACED. Fix: delta None when either side is None, sort None last, JS shows unknown. ~5 lines. MATERIAL no.

### R3a-build-15 P3 DEAD src/commander_lab/studio/answer_cache.py:105,139-164
`file_answer`, `_file_answers`/`_file_lock`/`_MAX_FILE_ANSWERS`, `clear`, `folder_stamp`, `file_stamp`: the module docstring says no route uses `file_answer` since /api/tournament-conversion left (#1676); only tests/unit/test_studio_perf_equivalence.py:714,967,984-1000 call them. VERIFIED grep -rnw over src/tests/scripts. Fix: delete helpers and their test. ~55 lines (folder_stamp counted here, drop from -12). MATERIAL no. Smaller: cache.snapshot() (cache.py, ~17 lines) is also test-only.

### R3a-build-16 P2 BUG src/commander_lab/studio/postgame.py:~235-260 (_extract_card_activity)
Every name ever seen on the focus seat's battlefield is appended to `cards_drawn` (tokens, fetched/ramped lands, reanimated permanents included; `is_token` is published by the bridge but ignored). partie.js:4423 shows the list as "Drawn" and offers it for card notes. VERIFIED: frames with hand [Forest] then battlefield [Forest, Treasure Token(is_token), Plains] → drawn == ['Forest','Treasure Token','Plains']. Fix: drop the battlefield → drawn append (hand observations + cast names suffice; an uncaptured draw-and-cast is already added via `for name in cast`), and skip is_token in cur_bf. ~4 lines. MATERIAL no.

### R3a-build-17 P2 BUG src/commander_lab/studio/state_export.py:~100-125 (_TABLES / NOT_EXPORTED)
`play_note` (user-typed postgame notes), `play_session` and `tam_shortlist_marker_event` (user's shortlist markers, tam_shortlist_store.py) are neither in `_TABLES` nor in `NOT_EXPORTED`, and docs/STUDIO_STATE_EXPORT_FORMAT.md §2.3 does not name them: a restore from export / start copy loses them silently while the report says only simulation rows were left out. (store.py:1167 says on purpose not to export the shortlist markers, but the user-facing report and the format doc still do not say so; no such note exists for play_note/play_session.) VERIFIED (export→import of a store with one play_note: restored store has 0 notes; no section, not counted). Fix: new format version with the three tables (or at minimum count them in NOT_EXPORTED and name them in the doc), plus a test that every table of store.py is either exported, listed as not exported, or an import table. ~20 lines. MATERIAL yes (stored user data format).

### R3a-build-18 P2 BUG/DEAD src/commander_lab/studio/run_manifest.py:~470-524 + web.py:2040-2064
"Reproduzierbarkeit prüfen" (experiments.js:600) can never verify: the only caller passes no `replay_fn` and no `current_deck_hashes`, so the answer is always UNKNOWN. The stored receipt is also lost: the route saves a v1 `build_run_manifest`, but `experiment_detail` shows a receipt only for the v2 historical digest (`load_historical_verification`), so after reload it reads "noch nicht geprüft". VERIFIED (test fixture of test_sim_run_manifest_1928, TestClient: POST → 'UNBEKANNT (kein aktiver Replay-Runner)' total 2; GET detail verification → None). The matched/mismatch and receipt-validation code is reached only by tests (replay_fn=lambda). Smallest fix: remove button, route, verify_manifest_replay, save/load verification and receipt validation (keep the manifest export), or wire a real replay runner (feature work, Owner). ~220 lines removable (run_manifest ~190, js ~28). MATERIAL yes (>300 with tests / evidence surface).

### R3a-build-19 P3 DEAD src/commander_lab/studio/answer_models.py (474 lines)
Documentation-only response models handed to FastAPI `responses=`; the app sets `openapi_url=None, docs_url=None, redoc_url=None` (web.py:978-983), so no client ever sees them. Only other users are tests that validate answers against the models (test_studio_builder.py:2053, test_studio_search_boolean_fields.py:365, test_studio_perf_equivalence.py:2117). VERIFIED grep + read. Fix: delete module, `responses=` arguments and the OpenAPI test; if the shape checks are wanted, keep them as TypedDicts next to the producers. ~500 lines. MATERIAL yes (>300).

### R3a-build-20 P2 BUG src/commander_lab/studio/derived_games.py:~365-395 (transcript_if_untouched)
Own-seat "exile/reveal until" effects (cascade, discover, …) put the non-hit cards on the bottom without naming them or shuffling; no check refuses them. A replaced card there (e.g. removed land, added cheap nonland) makes the variant cascade differently, yet the base hash is copied as the variant's result (marked derived; only game 1 and every 10th are replayed). VERIFIED with a synthetic log (cascade trigger on the stack, swap Forest→Llanowar Elves → returns 'abc', i.e. copied); UNKNOWN how often real decks hit it — no engine run. Fix: refuse when any stack entry/source rules text of the tested seat matches `cascade|discover|until you (reveal|exile)` and add that test. ~5 lines. MATERIAL yes (evidence).

### R3a-build-21 P2 BUG src/commander_lab/studio/tokens.py:~100-125 (name fallback)
When the linked token printing id is not in `scryfall_token` (the import keeps one printing per oracle id while `all_parts` names specific printings), the fallback takes the first token of the same NAME (by scryfall_id) without comparing the link's type line, and marks it `FULL`: a different token's P/T, colours and text are shown as this card's token. VERIFIED (synthetic store: link 'Token Creature — Beast', only stored 'Beast' is 'Token Artifact Creature — Beast' 4/4 Trample → shown as 4/4 FULL). Fix: match name AND type_line; if the matches differ in P/T/colours/text, keep PARTIAL_ALL_PARTS (unknown). ~8 lines. MATERIAL no.

### R3a-build-22 P3 BUG src/commander_lab/studio/corpus_audit.py:~30 (DECK_SECTIONS)
`DECK_SECTIONS = ("commander","main")` while builder/data_report count "mainboard" too (builder.COUNTED_SECTIONS); decks written by `import-hub` (section "mainboard", importers.py:884; no commander row) would read `card_count_not_100` and `commander_not_chulane` when bound to Chulane (legacy-bound stores). TRACED; binding of hub decks in the real store UNKNOWN. Fix: include "mainboard" or drop the legacy hub importer. ~1 line. MATERIAL no.

### R3a-build-23 P3 BUG src/commander_lab/studio/chulane_textfit.py:~55 (_FOREIGN_ETB, _ANY_ETB)
Both require singular "enters", so "Whenever one or more creatures you control enter" (a form `_FOREIGN_ETB` lists as "one or more") never matches: foreign_trigger false. VERIFIED (plural → False/False, singular → foreign True). Display-only, weight 0. Fix: `enters?\b` in both. 2 lines. MATERIAL no.

### R3a-build-24 P3 BUG src/commander_lab/studio/instance_lock.py:~150-160 (stale takeover)
Takeover is read → judge stale → unlink → O_EXCL. A second starter that judged the old lock stale before the first one re-created it unlinks the fresh lock: both hold it, two servers on one SQLite file (window: two near-simultaneous starts after a crash). The comment "a racing taker fails the O_EXCL next" is wrong. VERIFIED (forced interleaving: "A held True B held True"). Fix: hold an OS exclusive lock (fcntl/msvcrt) on a guard file for the server's life, or at least around the takeover. ~10 lines. MATERIAL no.

### R3a-build-25 P3 DEAD src/commander_lab/studio/run_modes.py:114-126
apply_run_mode_preset (re-exported experiments.py:68-70) has no src/scripts caller; only tests/unit/test_sim_run_mode_presets_1922.py. Its docstring also says explicit values are kept, but purpose/stop_rule are overwritten. VERIFIED (grep src, scripts, tests). ~18 lines. MATERIAL no. (Also spellbook_shells.TAM_NAME/TAM_IDENTITY are read only by test_studio_spellbook_shells.py, ~4 lines.)

### R3a-build-26 P3 SIMPLIFY src/commander_lab/studio/printings.py (Lookup, `lookup=` path)
The injected `lookup` branch with `_BATCH` is used only by tests/unit/test_studio_printings.py; the one product caller (__main__.py:1266) passes bulk_path. VERIFIED (grep). Tests can feed a small bulk file. ~20 lines. MATERIAL no.

### R3a-build-27 P3 DEAD src/commander_lab/studio/subarchetypes.py (294) + scripts/subarchetype_analysis.py (428)
One-off research analysis (#1368); no route or CLI; callers: that script and tests/unit/test_studio_subarchetypes.py (367). Docs only mention it; STUDIO_CHARTA_V2.md:35 lists it for removal (charter not Owner-accepted beyond §5, so a Lead call). Not named under qualification/. TRACED. ~1090 lines incl. test (also update pytest_shard_weights.json, REPO_MAP, spellbook_combos_fetch.py:39). MATERIAL yes (>300 lines).

### R3a-build-28 P3 DUP card_understanding_v4.py / understanding_field_v4.py / land_advisor.py
v4 repeats the v2.1 loader helpers; `_oracle_ids` is identical in understanding_field and _v4; land_advisor._span repeats builder._span/_percentile_sorted. TRACED. ~60 lines. MATERIAL no.

## NOT_READ
No listed file skipped. Module docstrings and import headers were skipped in several files. `tests/`, `web.py` and the static JS were only searched or spot-read to trace callers.
