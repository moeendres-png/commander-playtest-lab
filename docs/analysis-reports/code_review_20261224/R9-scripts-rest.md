# R9-scripts-rest (commit 19b4f191c)

## Findings

### R9-01 P2 BUG  scripts/pilot_decision_report.py:1178-1197
Scenario: a report made with `--games-per-jvm >1` (rows carry `decisions_recorded: False`, no decision
keys) is compared with a normal report. `compare_reports` reads missing keys as 0 (`game_b.get(key, 0)`),
so every decision metric reads "before N -> after 0" and can come out `significant`/CHANGED, with no warning.
(`totals()` handles these rows; `compare_reports` does not.) UNKNOWN turned into 0.
VERIFIED: 12+12 synthetic pairs, `compare_reports(..., primary='spells_cast')` -> before 60.0, after 0.0,
significant True, warnings [].
Fix: in `compare_reports` drop pairs where either row lacks the metric (count them, warn). ~5 lines added.
MATERIAL: no (measurement tool) / yes if its verdict gates a pilot change.

## Files nobody needs (AGENTS.md section 9 "Cleanups")

Proof method: `find/R9-refs.tsv` (every script and src module; ripgrep -w fixed strings over the
whole tree plus Python AST imports; columns workflow/code/test/skill/qual/data/doc). "No consumer"
below = zero refs from workflows, non-dead code, .claude, qualification records and config; the only
refs are their own tests, dated reports (prose) and other files of the same group. TRACED, script
`find/tmp-R9-scripts-rest/dead.py`. Removing a file means removing its test (and for A/B the
committed data may stay: it is data, not code).

### R9-D-A P3 DEAD  rating experiment chain, 15 files, 13,266 lines
scripts/analysis/: rating_v3_eval 2000, rating_second_run_full_eval 1792, rating_v4_stage2_bws 1783,
rating_v4_eval 1760, rating_v4_final_eval 1403, second_run_compare 821, rating_v4_final_pilot 764,
rating_v4_inputs 644, build_card_understanding_v4 644, rating_second_run_full_inputs 567,
rating_v4_arbitration 536, rating_v4_anchor_scan 297, rating_v4_round_eval 123,
rating_v4_scale_sens 89, rating_verification_common 43.
Refs: only tests/unit/test_rating_v3_*, test_rating_v4_*, test_rating_second_run_*,
test_second_run_compare, test_card_understanding_v4_build; three one-off scripts under
data/research/chulane_rubric_v4_20261204/scripts/ (same chain, delete together);
scripts/analysis/rating_freeze_verify.py and rating_pilot_evidence.py (R8's files, same chain) import
rating_verification_common / rating_v4_final_eval, so they go with it. The Studio reads only the
committed outputs (data/ratings, data/card_understanding/*v4*.jsonl). The live rating tool is
scripts/card_ratings.py (docs/knowledge/bewertungen.md) and does not import any of these.
Also adjust: tests/unit/test_audit_committed_research_data.py:194-233 (lists these scripts) and other
tests that mention them (grep `rating_v4|rating_v3|second_run` in tests/unit).
Condition: build_card_understanding_v4 is the only way to rebuild the committed v4 dataset; delete
only if that dataset is frozen (it is described as built from a frozen input). Check test hashes first.
MATERIAL yes (>300 lines).

### R9-D-B P3 DEAD  dated one-off analyses and probes, 25 files, 12,353 lines
analysis/: card_pool_filter_2108 1927, usage_gaps_2248_2254 1840, lands_6p_b3_validator 931,
validate_h_t6_t7 700, native_8seat_paired_smoke_2226 326, direct_mana_lands_6p_b3_check 297,
tap_cost_offer_probe_2205 264, chulane_b45 167, role_brackets 141, plan_ledger_audit_2248 90.
scripts/: studio_response_manifest 1132, measure_throughput_steady_state 1015,
mtgjson_global_inclusion_check 828, spike_s1_lookahead 601, verify_tam_ruling_source 429,
subarchetype_analysis 428, derive_edhrec_signals 364, derive_global_signals 180, build_corpus_fill 164,
generate_oracle_role_file 133, diagnostics/recon_2036_diagnose_s1_game.py 118,
diagnostics/RegisteredCardProbe.java 87, check_batch_failure_isolation 78, ux_benchmark_1968 66,
diagnostics/PrivateImportProbe.java 47.
spike_s1_lookahead + recon_2036_diagnose are read by scripts/diagnostics/recon_2036_evidence.py (R8's
file, same one-off; delete together, hashes it records are in docs/analysis-reports/evidence only).
MATERIAL yes (>300 lines).

### R9-D-C P3 DEAD  one-off data wave and migration, 16 files, 3,488 lines
data_wave1/ (12 files, 2,985: _common 790, derive_s2_variants 318, fetch_s1_scryfall 264,
derive_s1_subsets 240, derive_s3_commanders 232, fetch_s3_playgroup 214, validate_s2 200,
validate_s1 175, db_guard 160, fetch_s2_spellbook 151, validate_s3 148, export_collection_ids 53),
studio_import_guard 228, import_playgroup_wave1 163, migrate_schema22_split 92,
verify_studio_from_zero_1533 60.
Only tests (test_data_wave1_scripts, test_studio_store:~995-1065, test_playgroup_wave1_import_1556,
test_schema22_split_1703). _common is also imported by verify_tam_ruling_source (group B) and listed
in tests/unit/test_studio_tam_prices.py:1569 (edit there). migrate_schema22_split also writes
reference.sqlite3/simulate.sqlite3 that no code in src ever opens (grep: 0 hits).

### R9-D-D P3 DEAD  superseded coordination tooling, 10 files, 2,305 lines
verify_ci_head 579, gh_broker 349, cross_review 329, claim_lane 328, handoff_packet 310,
research_h/preview.js 128, run_gate_tests 127, check_studio_data_gate 111, research_h/index.html 37,
collect_engine_logs.sh 7. Only tests (test_verify_ci_head, test_eff12_gh_broker, test_eff08_10_context,
test_eff11_claim_ledger, test_run_gate_tests_1970, test_studio_data_gate_1746,
test_phase85_bootstrap_files, tests/js/research_h.test.mjs). Claims and CI reading are done by
.claude/skills/lab-ops (team.py, gh_ops.py), which import none of these. check_studio_data_gate is in
no workflow and not run on the repo: a gate that never runs. test_health_ledger.py (322) has one more
consumer, its own repo-wide quarantine test, so it stays unless the Lead drops that check.

### R9-D-E P3 DEAD  Python modules reached only by tests, about 1,000 lines
src/commander_lab/technical_truth.py 289, project_context.py 518, storage/database.py 210.
Only importers: each other (technical_truth -> project_context, storage.database.SCHEMA_VERSION),
storage/__init__ re-export, and tests (test_technical_truth, test_project_context,
test_generic_project_context, test_phase86_database, test_bridge_qualification_and_studio_1401:594,
test_phase1212_manual_playtest_removal). No route, script, workflow or skill calls them.
Also dead: storage/hashing.compute_scenario_hash, storage/json_store.save_model.
Caveat: some asserts in those tests check repo config consistency; keep them if wanted.
semantic_replay/capability.py has no importer but stays: named by path in
qualification/ws232-retention-nscoped-requalification/RETENTION_PREDICATES.json.

### R9-D-F P3 SIMPLIFY  manual tools with no caller (Lead decides, not counted as dead)
Test-only, run by hand at most: generate_repo_map (+docs/REPO_MAP.md), generate_full107_mapping,
build_rules_coverage, prepare_studio_card_repository, write_environment_receipt, upstream_delta (708),
report_java_dependencies, pilot_dump_reach, rank_sensitivity, mulligan_policy_eval (636),
card_synergy_report, threat_report, pilot_report_samples, collect_playgroup_card_atlas (808),
import_card_understanding, import_scryfall_oracle_tags, process_scryfall_rulings, run_real_deck_gate
(1093), run_replay_twin_campaign (the last two are pinned by tests/qualification source asserts).
Thin CLI copies of what `import-all` already does: build_inventory_workbook, import_chulane_corpus,
map_corpus_oracle_ids (src/commander_lab/studio/sources.py:444 text names one).
`commander-lab candidates` (candidates/*, repositories/candidates.py, semantic_features.py,
canonical_features.py, deck_registry.py, about 2,500 lines): documented CLI (README.md:167) that the
Studio and no script or workflow uses; only candidates/models.py (FutureXmageScenario) is product code.

Also test-only manual diagnostics with no caller outside their group: check_studio_series_identity (575),
pilot_duel (506), import_oracle_cards (353), pilot_reach_report (532) + pilot_request_corpus (349),
precon_sweep_compare (196; used by determinism_probe, which stays: named in
qualification/xmage-order-collections-repin-v12-20261022/SUCCESSOR_SOURCE_LOCK.json).

Dead total A-E: 66 script files 31,412 lines + about 1,000 lines of src, plus their tests
(about 17,000 test lines for the files of A-D).

## Dependencies

### R9-DEP-01 P3 DEAD  pyproject.toml:34-37  optional extra `openai` (openai, openai-agents) is unused
Zero `import openai`/`from agents` in src, scripts, tests, .claude. Only leftovers:
config/openai_workflow.json (zero refs anywhere) and two forbidden-import names in
tests/architecture/test_layer_boundaries.py:15-16; the module they name does not exist.
TRACED (grep). Fix: drop the extra, the two lock.in lines, regenerate requirements/lock.txt and its
digest (MATERIAL, hash-bound per AGENTS.md section 10), delete config/openai_workflow.json.

### R9-DEP-02 P3 DEAD  pytest-asyncio (pyproject dev) unused
No `async def test_` and no asyncio_mode anywhere in tests. TRACED. Same lock regeneration as DEP-01.

### R9-DEP-03 P3 SIMPLIFY  PyYAML is declared a runtime dependency, src never imports it
`yaml` is imported by 3 scripts and 24 test files, by no file in src. Move to dev. `jsonschema` is the
reverse: imported lazily by src/commander_lab/qualification/current_boundary/freeze_record.py:337 but
declared only in dev (CI tooling path only, so low). httpx2 is used (starlette TestClient). TRACED.

### R9-DEP-04 P3 DEAD  requirements/runtime.lock, quality-tools.requested.txt, quality-tools.verified-upstream.txt
Zero references in the whole tree outside data/. runtime.lock's own header says it is not a
transitive lock (dated 2026-08-07, older than lock.txt). TRACED. Delete (26 lines). Check no sealed
manifest binds them by hash before deleting (grep by name found none).

### R9-02 P2 BUG  scripts/provision_engine_bridge.py:63-68
`provision_bridge` writes ENGINE_PIN.txt = the configured pin for whatever file is given; it never asks
the engine. Any stale or foreign jar then shows doctor `engine_pin: PASS` and `engine_state.pin_matches`.
VERIFIED: a text file "not a jar" as --source -> "provisioned", `_check_engine_pin` = PASS
"Engine-Pin stimmt überein", engine_state ready=True, warning None.
Fix: ask the jar (studio/oneclick.engine_meldet_pin already does) and refuse on mismatch, or delete the
script in favour of oneclick (doctor.py:263,316 texts name it). MATERIAL yes (bridge provisioning).

### R9-03 P3 DUP  scripts/studio_start.sh:12-15, scripts/studio_start.ps1:12-17
Second way to start the Studio next to studio_oneclick.* (85 lines). It copies a newer built jar over
engine/xmage-engine-bridge.jar but leaves ENGINE_PIN.txt and .sha256, so after a rebuild at a new pin
doctor reports the old pin (FAIL) for the right jar. TRACED (doctor.py:308-331 reads only the file).
Fix: remove studio_start.* and point doctor.py:505 and docs at the one-click starter. ~85 lines.
MATERIAL no.

### R9-04 P3 SEC  scripts/verify_required_check_definitions.py:1248-1273
A new test module with module-level `os._exit(0)` is classified benign ("cannot weaken a gate"), yet it
would end pytest at collection with exit 0. VERIFIED: `_benign_module_change(None, 'import os\nos._exit(0)\n')`
-> True. The classifier is the non-required shadow check, so review still sees the diff. Fix: treat any
new module-level expression statement/`os._exit`/`sys.exit` as review-required. MATERIAL yes (gates).

### R9-05 P3 DOC  scripts/verify_required_check_definitions.py:1321-1324
Docstring says appended "imports, constants, functions or classes" are benign; the code rejects
constants and classes (VERIFIED: appending `X = 1` -> False; `_benign_module_change` docstring at :1277
is the correct one). Fix the text. MATERIAL yes (gate script), 0 lines.

### R9-06 P2 BUG  src/commander_lab/mana_analysis.py:230-262
"Enters tapped" is read only from the oracle_text of the OWNER INVENTORY snapshot. A land not in the
inventory (the normal case when testing a card you do not own yet) gets empty text and counts as
untapped, so `deck_variant_prefilter.py` / `mana_castability_report.py` overstate castability and T1
sources and can say PASS_TO_GAMES for a slower mana base, with no note.
VERIFIED: `ManaAnalyzer('.').classify_source` -> 'Meandering River' (not in inventory)
definitely_enters_tapped False; 'Tranquil Cove' (in inventory) True.
Fix: take the text from the XMage card facts / card catalog that covers all cards, or report
"tapped: unknown" for cards without text. Smallest: list them in the report. MATERIAL no.

### R9-07 P3 BUG  scripts/import_deck.py:19-47,102-105
A "Deck" header line becomes a card and set suffixes stay in the name; the script prints a warning,
writes the file and exits 0, but the deck does not load. VERIFIED: "Deck / 1 Sol Ring (C21) 263 / 99 Island"
-> rc 0, "Saved", load_deck raises "must contain exactly 100 cards; observed 102".
No code or test calls the script (docs only); studio/importers.py is the product importer.
Fix: delete it and point docs/CUSTOM_DECKS.md, DECKBAU_INTERFACE.md at the Studio import (~167 lines);
else exit 1 on total != 100. MATERIAL no. (Lead decides the delete; not in the dead total.)

### R9-08 P3 DEAD  scripts/ci_change_scope.py:63-64,103
`SOURCE_PYTHON` is never used; `PACKAGE_INIT` is redundant behind `path.startswith("src/")`.
VERIFIED (grep scripts+tests: definitions and line 103 only). Same class:
scripts/verify_packaging_smoke.py:883-884 checks a value set on line 880 (unreachable). ~5 lines.
MATERIAL yes (CI gate script).

## NOT_READ (124 files, 30384 lines that stay or await a Lead decision)
Files in groups A-E got the zero-consumer proof only (not reviewed by design). Read only in part:
scripts/build_pilot_card_knowledge.py (from line 200), scripts/studio_architecture_counts.py (100-333).
Everything below was not opened (size order), so no statement is made about it:
- scripts/run_real_deck_gate.py (1093)
- scripts/collect_topdeck_decks.py (867)
- src/commander_lab/semantic_replay/recorder.py (852)
- scripts/collect_playgroup_card_atlas.py (808)
- scripts/upstream_delta.py (708)
- src/commander_lab/semantic_replay/fingerprint.py (654)
- scripts/spellbook_combos_fetch.py (640)
- scripts/mulligan_policy_eval.py (636)
- scripts/determinism_probe.py (579)
- scripts/check_studio_series_identity.py (575)
- scripts/classify_docs.py (556)
- scripts/run_broad_secret_scan.py (536)
- scripts/audit_committed_research_data.py (534)
- scripts/pilot_reach_report.py (532)
- scripts/import_scryfall_oracle_tags.py (525)
- scripts/pilot_duel.py (506)
- src/commander_lab/semantic_features.py (500)
- src/commander_lab/repositories/candidates.py (493)
- scripts/rank_sensitivity.py (490)
- src/commander_lab/models/__init__.py (463)
- scripts/audit_workflow_impact.py (398)
- src/commander_lab/semantic_replay/comparator.py (397)
- scripts/build_rules_coverage.py (395)
- scripts/run_external_b4d_regression.py (390)
- scripts/run_external_b4c_regression.py (382)
- scripts/generate_full107_mapping.py (370)
- scripts/process_scryfall_rulings.py (354)
- scripts/import_oracle_cards.py (353)
- scripts/run_external_full_game_conformance.py (350)
- scripts/pilot_request_corpus.py (349)
- src/commander_lab/models/rules.py (344)
- scripts/run_real_4p_full_game_smoke.py (338)
- src/commander_lab/candidates/validation.py (332)
- src/commander_lab/models/engine_runtime.py (316)
- scripts/compute_topdeck_conversion.py (311)
- src/commander_lab/models/pilots.py (303)
- scripts/run_external_b4a_regression.py (302)
- scripts/pilot_dump_reach.py (298)
- src/commander_lab/meta_qualification.py (295)
- scripts/report_java_dependencies.py (281)
- scripts/run_external_b4f_illegal_action_regression.py (269)
- scripts/tactical_rules_bridge.py (264)
- scripts/run_collection_coverage_games.py (263)
- scripts/run_replay_twin_campaign.py (261)
- scripts/studio_edhrec_provenance/capture_public_chulane.py (259)
- src/commander_lab/candidates/models.py (255)
- src/commander_lab/deck_registry.py (243)
- scripts/test_hygiene_scan.py (233)
- scripts/import_card_understanding.py (228)
- scripts/precon_pod_sweep.py (225)
- src/commander_lab/semantic_replay/tape.py (224)
- scripts/run_external_b4b_regression.py (223)
- src/commander_lab/bridge_qualification.py (220)
- scripts/run_external_b3_regression.py (219)
- scripts/run_external_b4f_capability_closeout.py (218)
- scripts/measure_precon_imports.py (211)
- scripts/generate_repo_map.py (211)
- src/commander_lab/evals/models.py (207)
- scripts/verify_edhrec_v5_archive.py (202)
- src/commander_lab/models/cards.py (201)
- src/commander_lab/cards/commander_flags.py (201)
- scripts/run_external_b4f_replay.py (196)
- scripts/precon_sweep_compare.py (196)
- scripts/build_spellbook_shells.py (195)
- scripts/import_tam_drive.py (194)
- scripts/build_exact_main_recovery_payload.py (190)
- src/commander_lab/canonical_features.py (188)
- scripts/docker_resolve_engine_pin.py (184)
- src/commander_lab/freeze_readiness.py (182)
- scripts/derive_rules_engines_capabilities.py (173)
- src/commander_lab/evals/differential.py (167)
- src/commander_lab/semantic_replay/source_lock.py (160)
- scripts/run_external_b4f_provider_pin_validation.py (156)
- src/commander_lab/semantic_replay/divergence.py (153)
- scripts/fetch_candidate_head.py (153)
- src/commander_lab/models/game.py (149)
- scripts/project_owner_data.py (149)
- scripts/threat_report.py (140)
- scripts/check_fast.sh (134)
- scripts/card_synergy_report.py (128)
- src/commander_lab/semantic_replay/tape_helpers.py (122)
- src/commander_lab/models/structural.py (122)
- scripts/mana_castability_report.py (113)
- src/commander_lab/semantic_replay/canonicalization.py (112)
- scripts/verify_container_provenance.py (112)
- scripts/pilot_decision_records.py (112)
- scripts/write_environment_receipt.py (108)
- scripts/spotbugs_gate.py (106)
- scripts/build_xmage_cds_archive.py (100)
- scripts/verify_dependency_lock.py (97)
- scripts/studio_edhrec_provenance/test_capture_public_chulane.py (94)
- scripts/generate_full_game_contract_artifacts.py (94)
- src/commander_lab/candidates/contracts.py (89)
- scripts/run_meta_verification.py (88)
- scripts/run_live_consumer_mutations.py (87)
- src/commander_lab/cards/catalog.py (86)
- src/commander_lab/candidates/pipeline.py (79)
- src/commander_lab/models/opponents.py (75)
- scripts/map_corpus_oracle_ids.py (71)
- src/commander_lab/storage/command_line.py (70)
- scripts/prepare_studio_card_repository.py (70)
- src/commander_lab/deck_profile.py (68)
- scripts/deckbau_pool_readiness.py (68)
- src/commander_lab/models/common.py (65)
- scripts/ci_ruff_annotations.py (61)
- scripts/import_chulane_corpus.py (54)
- src/commander_lab/candidates/normalization.py (52)
- scripts/build_commander_flags.py (52)
- scripts/generate_architecture_schemas.py (51)
- src/commander_lab/cards/normalize.py (50)
- scripts/build_inventory_workbook.py (50)
- src/commander_lab/evals/__init__.py (45)
- scripts/docker_build_engine.sh (45)
- src/commander_lab/models/roles.py (44)
- scripts/precon_provenance.py (42)
- scripts/build_gap_matrix_from_store.py (39)
- scripts/pilot_report_samples.py (34)
- scripts/deck_bracket_label.py (34)
- src/commander_lab/candidates/io.py (28)
- src/commander_lab/decision_statistics.py (18)
- scripts/engine_container_entrypoint.sh (18)
- scripts/bootstrap_maven.sh (17)
- scripts/curated_view/index.html (13)
- src/commander_lab/cards/__init__.py (0)
