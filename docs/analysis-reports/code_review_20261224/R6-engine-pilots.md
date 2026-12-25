# R6-engine-pilots (commit 19b4f191c)
Scripts: find/tmp-R6-engine-pilots/v1.py, v2.py (run with `python <script>`; constructed observations, no engine).

### R6-engine-pilots-01 P2 BUG src/commander_lab/engine/rules/full_game_pilot_views.py:1818
`attack_score` skips the "loses to blocker" test for any attacker with first strike or double strike, although first strike only helps when its damage kills the blocker first. Constructed observation: own 1/1 first strike, defender at 40 life with one untapped 5/5. Score 1.28 -> `declare_attacker` answered `atk`; the same creature without first strike scores -0.8 and is held. Mirror error: a 3/3 attacking into an untapped 3/3 first striker scores 0.75 ("trade") and attacks, but dies for nothing (CR 510.4 / 702.7b). VERIFIED (v1.py, v2.py through `ExternalPilotDecisionPolicy.decide`).
Fix: a killer is harmless only if the attacker strikes first and `power >= creature_toughness_left(blocker)`; a killer with first/double strike whose power >= attacker toughness is "bad" unless the attacker also strikes first. +4 lines. MATERIAL yes (measure on >=10 seeds).

### R6-engine-pilots-02 P2 BUG src/commander_lab/engine/rules/full_game_pilot_views.py:1922
`block_score` knows first strike only for the attacker. (a) An attacker with double strike kills the blocker in the first damage step, but `kills_attacker` stays True: a vanilla 3/3 blocks a 3/3 double striker at 40 life (score 0.3, answer = block) and dies without killing it. (b) A first-strike blocker that kills the attacker before it deals damage is rated a trade (0.3) not a free kill (2.x); with a blocker worth 1.5 more than the attacker the score is negative and the free kill is declined. (c) Two first strikers 3/3 vs 3/3 score -1.0 (chump) although they trade. VERIFIED (v1.py, v2.py; (b) decline: 0.3+(Δvalue)*0.2 <= 0, TRACED).
Fix: compute `attacker_first = {first,double strike} & attacker_keywords`, `blocker_first` likewise and resolve the two damage steps. ~6 lines. MATERIAL yes.

### R6-engine-pilots-03 P2 BUG src/commander_lab/engine/rules/full_game_pilot/choices.py:137
`_decide_mulligan` passes `free_first=True` for every table, but the engine gives a free mulligan only above two seats (`XmageFullGameSession.java:232-234`: `sessionsPlayers > 2 ? 1 : 0`). In a two-seat game (PLAY 2 seats, SIMULATE 2) the pilot sends back hands it should keep, because it believes the first mulligan costs nothing. Constructed hand Forest, Forest, Craterhoof Behemoth, Avenger of Zendikar, Hornet Queen, Woodfall Primus, Llanowar Elves: score -1.58; free_first=True -> mulligan, free_first=False -> keep. VERIFIED (v2.py) + Java read.
Fix: `free_first=self._player_count > 2` (the `free_mulligans` override needs the same value handed to the policy). MATERIAL yes.

### R6-engine-pilots-04 P2 BUG src/commander_lab/engine/rules/full_game_pilot_views.py:1681 (`target_object_bonus`; caller full_game_pilot/state.py:630)
A counterspell with several opposing spells to choose from picks at random. `_target_action` finds no owner for a stack object, so `target_threat`, `threat_score` are 0 for all of them, `target_object_bonus` returns 0.0 for every opposing stack item, and `_equal_scores_by_rng` draws. Constructed: opponent's Damnation and Ponder both on the stack, 200 decision offsets: Damnation 107, Ponder 93. `counter_target_worth` (views:1490) already prices the spell, but only for the decision to cast. VERIFIED (v2.py).
Fix: in `target_object_bonus` give an opposing stack item its mana value/role worth (shared helper with `counter_target_worth`). ~5 lines. MATERIAL yes.

### R6-engine-pilots-05 P2 BUG src/commander_lab/engine/rules/full_game_pilot/payment.py:1535 (`_decide_numeric`)
Every plain number question ("amount") is answered with the MAXIMUM, because a missing outcome defaults to "benefit" and the bridge never sends an outcome for it (`XmageFullGamePlayer.chooseNumber` line 3875-3900 adds only numeric_min/max). For "How much life do you pay?" with bounds 0..20 at 20 life the pilot answers 20 and loses the game. XMage asks exactly this with `getAmount(0, controller.getLife(), ...)` (e.g. PhyrexianProcessor.java). VERIFIED (v2.py, v6.py with the real source names and prompts: Necrodominance "Pay any amount of life" at 38 life -> 38; Phyrexian Processor at 20 -> 20; Vizkopa Confessor at 30 -> 30) + Java read. Five XMage cards pass `getLife()` as the upper bound: Necrodominance, PhyrexianProcessor, VizkopaConfessor, MinionOfTheWastes, PlagueOfVermin. The engine's reaction was not run.
Fix: when no outcome is given and the prompt names life (or source text "pay any amount of life"), cap at life minus a reserve; send the outcome where XMage knows it. MATERIAL yes.

### R6-engine-pilots-06 P2 BUG src/commander_lab/engine/rules/full_game_pilot/choices.py:925 (`_decide_boolean`)
Default Yes: any outcome that is neither in the benefit nor in the harm set gives both answers the same score, and the tie is broken by the action id, where "boolean:True" sorts above "boolean:False". Asked with outcome neutral, losslife, loselife, sacrifice, discard, damage, destroypermanent or aidontuseit the pilot answers Yes in every case. `_judged_boolean` (line 840) covers only the commander-to-hand and shuffle questions before that. Verified also with source names: Desecration Demon, Clackbridge Troll and Hakbal (aidontuseit), "Pay 5 life?" (loselife), "Sacrifice a creature?" (sacrifice). In the pinned source, literal `chooseUse(Outcome.X` calls: Neutral 72, Damage 19, AIDontUseIt 17, Sacrifice 14, LoseLife 8, Discard 4. `AIDontUseIt` is XMage's own marker for "an automatic player must not take this". AGENTS.md section 2 forbids default yes/no answers in production-reachable paths. VERIFIED (v2.py, v6.py). For some of these cards Yes can be the right answer; the defect is that nothing is weighed.
Fix: map cost outcomes to the harm side for the own seat, `aidontuseit` to No, and let a real tie go through the seeded rng with an `UNDECIDED_OUTCOME` reason, not through the id. MATERIAL yes.

### R6-engine-pilots-07 P2 BUG src/commander_lab/engine/rules/full_game.py:849,857,902,1120,1134,1142,1156
"Card repository ready" means only `is_file()`. A zero-byte or truncated `db/cards.h2.mv.db` (interrupted copy, disk full, killed first start) counts as ready: `ensure_shared_card_repository` returns False ("already there"), every worker slot copies the empty file, and `_release_private_directory` refuses to replace it with a slot's good database. Every worker rebuilds the 260 MB database on each new slot, forever. VERIFIED (v1.py: empty file -> returns False; slot copy 0 bytes; a finished 1000-byte slot file is not promoted, shared file stays 0). `scripts/prepare_studio_card_repository.py:53` relies on the same check.
Fix: one helper `_card_repository_ready(path)` = is_file and size above a floor and H2 header `H:2`; use it at all seven places. +6 lines. MATERIAL no.

### R6-engine-pilots-08 P2 BUG src/commander_lab/engine/rules/full_game.py:681
A failed start leaks the worker slot. `start()` locks a slot and copies the card database, then `Popen` raises (Java missing, wrong path); `close()` never runs because `__enter__` raised, and `XmageFullGameSeriesSession._ensure_jvm` (full_game_series.py:289-292) calls `bridge.start()` before it stores the bridge, so `_end_life` sees None. The lock stays with the process and every retry takes a NEW slot with a new 260 MB copy. VERIFIED (v1.py: three failed starts -> slot-0, slot-1, slot-2, three open locks).
Fix: in the `except OSError` branch call `_release_private_directory(...)` before raising. 1-2 lines. MATERIAL no.

### R6-engine-pilots-09 P2 BUG src/commander_lab/agents/card_knowledge.py:453-478 (`evasion`)
Keywords are found by substring in the whole rules text, so a card that only MENTIONS a keyword is taken to have it. Measured over the 18199 creatures of the pilot catalogue: 643 count as flying, 211 first strike, 104 double strike, 130 deathtouch, 217 indestructible, 154 menace without having the keyword on the card (some gain it conditionally). "can't be blocked" anywhere = unblockable: 63 creatures only grant it to others, 586 have a restricted form ("can't be blocked by/except by ...") and are read as fully unblockable. Constructed attacks: Amphin Pathmage ("{2}{U}: Target creature can't be blocked this turn") and Aboshan, Cephalid Emperor ("Tap all creatures without flying") attack into three/two untapped 9/9 (one of them flying); a vanilla creature of that size holds. VERIFIED (v3.py, v4.py). Same helper feeds blocks, so an opponent's text can also make a legal block look impossible or a menace attacker look unblockable.
Fix: accept a keyword only from `facts.keywords` or from an ability line that consists of keywords; unblockable only for "this creature / <own name> can't be blocked" followed by end of sentence. ~10 lines. MATERIAL yes.

### R6-engine-pilots-10 P3 BUG src/commander_lab/engine/rules/full_game_pilot_lands.py:254
`enters_tapped` returns False for every "unless you have two or more opponents" land without looking at the table. In a two-seat game (or after only one opponent is left) those lands enter tapped, so the land choice counts mana that is not there. TRACED. Fix: count living opponents in `state["players"]`. +1 line. MATERIAL yes.

### R6-engine-pilots-11 P3 BUG src/commander_lab/engine/rules/full_game.py:833-841
Worker-slot search treats every `OSError` of the lock call as "slot taken" and tries the next number without limit. On a file system without `flock` (ENOLCK/ENOTSUP) the start loops forever creating slot files instead of failing. TRACED. Fix: continue only on `BlockingIOError`/EACCES/EAGAIN, else raise. 1 line. MATERIAL no.

### R6-engine-pilots-12 P3 BUG src/commander_lab/engine/rules/full_game.py:239
The hidden-information audit accepts seat numbers 0..5 only, so a leak at seat 7 or 8 (SIMULATE allows eight) is reported as "seat invalid exposes hand". The leak is still counted; only the message is wrong. VERIFIED (v1.py last line). Fix: bound 0..7. MATERIAL yes (hidden information).

### R6-engine-pilots-13 P2 DEAD src/commander_lab/engine/rules/tactical.py (whole file), registry.py, manager.py, replay.py, phase85.py, scripts/tactical_rules_bridge.py
About 60 hand-written card and rule results in Python ("tactical oracle"): a second rules model, which AGENTS.md section 2 forbids even as a test helper. No route, Studio module, CLI command or qualification run uses it. Chain: `TacticalRuleOracle` <- registry, `TacticalRulesAdapter` <- manager, scripts/tactical_rules_bridge.py <- phase85 `_tactical_contract` <- only tests/contract/test_phase86_phase85_claims.py and tests/integration/test_phase85_validation.py (which windows-runtime.yml runs). `RulesEngineManager` has no caller at all beyond re-exports; `build_validation_registry`, `load_interaction_catalog` have test callers only. TRACED (git grep over src, scripts, tests, config, workflows, docs, .claude, qualification).
Blocker to clear first: `qualification/ws88-xmage-integrated-successor-promotion/verify.py:170` and tests/unit/test_ws_a1d_docker_pin_authority.py:282 read phase85.py by path; config/rules_engines.json names the group. AGENTS.md section 9 keeps a file named by a qualification record, so keep phase85.py as a file or adjudicate it.
Removable: tactical 1154 + registry 254 + manager 30 + replay 84 + bridge script 264 (+ phase85 321 if the record allows) = 1786 (2107), plus about 750 test lines whose subject goes. MATERIAL yes.

### R6-engine-pilots-14 P3 DEAD src/commander_lab/agents/pilots.py:1209-1370,1594-1748,1751-1923
Every productive caller (Studio play, launch, series, all scripts) builds with `pilot_name="auto"`, and `live_routing` refuses the six Korvold classes. The five RogShai sub-pilots are never returned by any auto route. "Legacy/ensemble paths" named in the docstrings do not exist any more. Callers: only tests (test_pilots.py, test_multi_pilot_ensembles.py, test_phase12_4_packages.py, test_full_game_pilot_lethal_window.py, test_generic_multideck_decommission.py). The routing refusal in live_routing.py:12-21 and :99-102 goes too (unknown name already raises). TRACED. Removable: 474 + about 50 (registration, `auto_pilot_name` "korvold" branch, exports, routing). MATERIAL yes.

### R6-engine-pilots-15 P3 DEAD src/commander_lab/agents/pilots.py:774,811
`should_take_reaction` (17 lines) and `choose_target` (7) have no caller in src or scripts, only tests/unit/test_pilots.py. NOT dead: `default_weights` (class table of every pilot) and `generic_weights` (agents/deck_guides.py:71, used by scripts/pilot_decision_report.py). VERIFIED (dead.py + git grep). Removable 24. MATERIAL yes (file), no behaviour.

### R6-engine-pilots-16 P3 DEAD src/commander_lab/engine/structural/xmage_calibration.py, fixtures.py, profiles.py:1261
The structural simulator is gone (simulator.py is one constant), its helpers stayed. xmage_calibration: `load_xmage_pods`, `load_pod_summary` have no caller; `calibration_metrics`, `split_pods`, `spearman`, `pod_from_record`, `XmagePod` only test_structural_xmage_calibration.py: 130 lines. fixtures.py (538 lines) is reached only through `include_synthetic_fixtures` / `include_current_opponents`, which only tests set (the one productive caller, deck_profile.py, uses the defaults). `generate_project_profiles`: test only, 9 lines. TRACED. Keep `fact_deck_profile`, `known_card_profiles`. Removable about 700 incl. the two options in project.py. MATERIAL no, except by size.

### R6-engine-pilots-17 P3 DEAD src/commander_lab/engine/rules/full_game_comparison.py:801-944
`reanalyze_paired_variant`, `format_reanalysis_summary`, `ClusterReanalysisResult`, `_interval_excludes_zero`: a finished one-time re-evaluation (z to t quantiles). Only tests/unit/test_comparison_precision.py calls it. Also misleading: `new_verdict = paired.verdict`, so `verdict_changed` can never be True. TRACED. Removable 144. MATERIAL yes (evidence module), no behaviour.

### R6-engine-pilots-18 P3 DUP src/commander_lab/engine/rules/full_game_batch.py:199,391-411,793,668-777
(a) `_STARTUP_RETRY_CODES/_ATTEMPTS/_BACKOFF_SECONDS` and `_is_startup_collision` repeat `full_game.is_startup_collision` and `FULL_GAME_STARTUP_*`; scripts/qualify_game_batching.py imports the private copy. (b) `_games_per_jvm_permitted` alias and static `_failed` (no caller). (c) `_run_parallel` and `_run_parallel_chunks` are the same executor code; a single case is a chunk of one apart from the submitted function. TRACED. Removable about 55. MATERIAL yes (sealed-lane runner).

### R6-engine-pilots-19 P3 DEAD small
`full_game.py:122 ClaimEvidenceStatus` (6), public wrapper `full_game.py:1716 validate_handshake` (8), aliases `_public_error`, `_is_startup_collision`, `_STARTUP_ATTEMPTS`; `process_manager.py:318 stop_process_from_state` (27); `style.style_weights(base_strength)` is accepted and ignored (style.py:89). VERIFIED (dead.py + git grep). Removable about 46. (`frame_digest.normalize_frame` has test callers only but is the direct test entry of a live normaliser: keep.)

## Checked and refuted
- Pilot takes only one of "up to three" targets: XMage's `TargetImpl.chooseTarget` loop asks again until the pilot declines.
- Held-back joint lethal attack: holding was right in the constructed case (counter-attack lethal).
- Per-decision cost: 0.7 ms attack with 37 own / 30 opposing permanents. The priority sample (0.1 ms) passed early without scoring every card, so the priority cost with many castable cards is UNKNOWN; no finding claimed.
- Shared runner audit state across batch threads: `_parallel_runner` copies the runner per case.
- NOT_RUN: no real engine game; 01-06 and 09 are verified on constructed observations through the production policy class. Effect on win rates UNKNOWN.

## NOT_READ
None. Comments and docstrings of the later files (from full_game_pilot_lands.py on) were stripped before reading; code was read in full.

## Totals
19 findings: P1 0, P2 10, P3 9; BUG 12, DEAD 6, DUP 1. Removable source lines about 3280 (13: 1786, 14: 524, 15: 24, 16: 700, 17: 144, 18: 55, 19: 46), plus about 750 test lines with 13.
