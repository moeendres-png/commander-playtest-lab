# R8-qualification — findings (commit 19b4f191c)

Note on cost: `scripts/run_current_boundary_qualification.py`, `scripts/assemble_current_boundary_evidence.py`,
`scripts/run_midgame_capability_probe.py` and all of `src/commander_lab/qualification/current_boundary/*.py` are part of the
runner identity digest. Any edit there is MATERIAL, triggers PB-03 and changes the runner digest. Sealed epochs stay valid as
records but do not describe the edited runner. Batch these changes into one PR.

### R8-qualification-01 P2 BUG  scripts/assemble_current_boundary_evidence.py:1514 (also 1420-1428)
AF10 reports PASS, "native suites: N tests, all green", although a native suite failed.
`load_native_receipt` rejects a red receipt, so `native_suite_credit` only ever sees green groups; `failed`/`errors` are always 0.
VERIFIED: script `find/tmp-R8-qualification/af10.py` on the sealed f4dcb885097d receipts, `mechanism` (269 tests) set to returncode 1:
`rejected: NO_CREDIT: native suite exited 1`, `native_green = True`, credited `['xmage:direct']`, tests 34.
CRASH/TIMEOUT/PROTOCOL_FAILURE counters have no row producer in src/scripts (grep), so they are always 0 as well.
The gate therefore fails only if no native receipt at all is credited. The workflow prints AF verdicts and asserts none.
Mitigation: `freeze_record.py` demands per-class proofs separately, so a signed freeze is partly guarded. No test covers AF10.
Fix: require every group in `NATIVE_SUITE_BINDING[candidate]["classes"]` credited, else FAIL (rejected) / UNKNOWN (absent); derive the text
from the counts. Test: one red group. MATERIAL yes.

### R8-qualification-02 P2 BUG  src/commander_lab/qualification/current_boundary/af03.py:64-73
The colour-identity probe is refused for another reason. It replaces the mainboard by 99 Shivan Reef; the engine answers with the
singleton rule (CR 903.5b), never colour identity (CR 903.4, 903.5c). `deck_import_rejects_colour_identity_violation` = PASS is false credit.
VERIFIED from sealed `qualification/current-boundary-epochs/f4dcb885097d-0916c97b53ff/AF03_XMAGE.json`:
`COMMANDER_VALIDATION_FAILED: type=OTHER,group=Shivan Reef,...message=Too many: 99`.
`tests/qualification/test_current_boundary_af03.py:131-136` encodes the wrong assumption ("isolates the colour-identity").
Fix: swap exactly ONE basic for ONE off-colour card and require the matching refusal reason. The sealed record stays untouched. MATERIAL yes.

### R8-qualification-03 P2 BUG  src/commander_lab/qualification/current_boundary/af03.py:204
Any refusal counts as PASS (`success is False or "error" in response or "status" in response`), so an internal bridge error or a malformed
request also "proves" that the engine refused an illegal deck. This is why 02 stayed unseen. TRACED.
Fix: per-probe expected error code/message; anything else UNKNOWN (AF01 already distinguishes `_rejected_as_malformed`). MATERIAL yes.

### R8-qualification-04 P3 BUG  src/commander_lab/qualification/current_boundary/af01.py:524
`legacy_alias_handshake_not_accepted` cannot fail: `"engine_hello" in payloads` is tested against a dict filled only from
REQUIRED_HANDSHAKE_MESSAGES, `alias_probed` is always true, and a bare `except Exception` turns transport loss into "probed". TRACED.
Fix: judge the alias response itself; transport loss = UNKNOWN. MATERIAL yes.

### R8-qualification-05 P3 BUG  src/commander_lab/qualification/current_boundary/af01.py:804
`no_fabricated_legal_options` stays PASS when the live probe returned options and its own text says "which is a FAIL". AF01 as a whole still
fails through `rules_core_sole_legality_authority`. TRACED. Fix: include the live probe in the verdict. MATERIAL yes.

### R8-qualification-06 P3 BUG  src/commander_lab/qualification/current_boundary/gate_derivations.py:550
AF09 lacks the empty-denominator guard of the other gates: no REPLAY_/RNG_ rows plus a proven twin gives PASS. Not reachable while the
denominator is the fixed 107. TRACED. Fix: empty row set = UNKNOWN. MATERIAL yes.

### R8-qualification-07 P3 BUG  scripts/run_current_boundary_qualification.py:1771
Runner identity and the clean-tree check are taken after the FULL107 phase: a dirty tree is refused only after the long run, and an edit made
during the run is attributed to the later identity. TRACED. Fix: capture at start, compare at end. MATERIAL yes.

### R8-qualification-08 P3 DEAD  src/commander_lab/qualification/current_boundary/game_driver.py:1098
The `DRAW` frame branch records a pass in the tape, never submits it and continues. The bridge has no kind containing DRAW (grep over
engine-bridge/src/main/java: 0). Dead, and wrong if ever reached. Also `self_choice_pass` (:1655, only caller) and `drive_to="full_turn"` (:842, no
caller). TRACED. Remove; an unknown kind must fail closed. ~40 lines. MATERIAL yes.

### R8-qualification-09 P3 TEST  src/commander_lab/qualification/current_boundary/midgame_replay_twin.py:901
Row property `event_tape_free_of_native_ids` cannot fail: `twin.semantic_events` is already the output of `canonical_events`, which replaces every
top-level native id, and the check only looks at top-level values. VERIFIED: an event with a native UUID inside a list keeps that UUID and the
property is still True. A nested id would still break the twin comparison, so no wrong PASS overall. Fix: search recursively with the existing
`_native_ids`, and canonicalize with the existing recursive `_strip_ids`. MATERIAL yes.

### R8-qualification-10 P3 DEAD  scripts/run_midgame_capability_probe.py:2256
`execute_turn_sequence` returns `observed: False` on every path (:2320-2334), so the probe row "extra_turns_in_order" plays up to 400 steps for a
result that is fixed in the source. It also discards the first basic land it finds (first-option answer, AGENTS.md §2). The extra-turn rows have
their own real executor (`midgame_rows._extra_turn_spec`). TRACED. Remove function, spec entry (:366) and dispatch. ~85 lines. MATERIAL yes.

### R8-qualification-11 P3 BUG  scripts/run_midgame_capability_probe.py:1909
`observe_priority_ring` reports kind `priority_ring_with_live_response`, observed=True, after three passes by three principals; no response is ever
observed. The probe is a reachability report, so no row PASS follows. TRACED. Fix: rename to what is measured. MATERIAL yes.

### R8-qualification-12 P3 BUG  src/commander_lab/qualification/current_boundary/midgame_rows.py:5457
One lane timeout aborts the whole PB-03 run. After `MidgameLaneTimeout` the child is gone; `execute_row` catches it (:5455) and then calls
`client.events(...)` outside any try, which raises again; `run_row` (:5658) does not catch, `row_pool.run_rows` cancels the rest and re-raises.
actual_card_campaign and knowledge_projection catch per row. Fails closed, but all evidence of the run is lost. TRACED.
Fix: catch `ml.MidgameLaneError` in `run_row` and return `{"verified": False, "detail": ...}`. MATERIAL yes.

### R8-qualification-13 P3 BUG  src/commander_lab/qualification/current_boundary/midgame_rows.py:2169 (also 2185, 2234)
Three event tokens are wider than their name. VERIFIED with `verify_token`: `creature_entered` is satisfied by a Forest going HAND->BATTLEFIELD;
`spell_resolved` by a countered spell going STACK->GRAVEYARD (CR 701.6a); `entering_creature_damage:P2:3` by a Lightning Bolt.
Used, in the v1.0.5 materialization I checked, by CARD_02 and CARD_24. CARD_02 also has three terminal checks, so no wrong row PASS is shown.
Fix: bind the token to the declared object. MATERIAL yes.

### R8-qualification-14 P3 DEAD  src/commander_lab/qualification/current_boundary/semantic.py:1
Forge-versus-XMage comparison. Only caller: tests/qualification/test_current_boundary_semantic_comparison.py. VERIFIED (git grep).
Remove module (220) and test (127). 347 lines. In the runner digest: MATERIAL yes.

### R8-qualification-15 P3 DEAD  src/commander_lab/qualification/current_boundary/shortcut_campaign.py:1
Only caller: tests/qualification/test_current_boundary_shortcut_campaign.py (name also in test_first_option_ratchet.py and docs/REPO_MAP.md).
VERIFIED (git grep). Not checked: whether another executor covers the same obligation; check before deleting. 218 + 87 lines. MATERIAL yes.

### R8-qualification-16 P3 DEAD  scripts/assemble_current_boundary_evidence.py:90
"Carried forward" machinery: nothing in src, scripts, .github or .claude writes `carried_forward`; only the assembler reads it and
pb03-runtime-qualification.yml:322 asserts it is absent. `refuse_changed_fixture_carried_passes`, `_annotate_carried_gates` (:283),
`_demote_carried_rows` (:309) and their branches; tests in test_current_boundary_assembler_integrity.py and test_start2_mull_errata_conditions.py.
Keep the workflow assert. VERIFIED (git grep). ~120 lines plus tests. MATERIAL yes.

### R8-qualification-17 P3 DEAD  scripts/assemble_current_boundary_evidence.py:342
`_load_fullgame_lane_auxiliary` reads AF01_XMAGE_FULLGAME_LANE.json; no code writes that file (only 2026-09 docs and WS17_SHA256SUMS name it).
VERIFIED (git grep). ~35 lines plus its test. MATERIAL yes.

### R8-qualification-18 P3 SIMPLIFY  src/commander_lab/qualification/current_boundary/actual_card_campaign.py:2325
Blocker triage from the multi-writer phase. `DEFAULT_FOREIGN_OWNED_SURFACES` is `{}`, so the "foreign writer" branch can only run in tests; no code
outside the module and its test reads `blocker_class`/`blocker_surface`. No branch gives a PASS. VERIFIED (git grep).
Fix: keep outcome plus the raw engine detail. ~200 lines. MATERIAL yes.

### R8-qualification-19 P3 SIMPLIFY  scripts/run_current_boundary_qualification.py:1046
Second-candidate leftovers although `--candidate` allows only `xmage`: here and :1428, :1480; assembler `_af11_measure` :534-558, :601-609;
full107.py:1178-1191; game_driver.py:388-398. Usage text (:17) still offers `--candidate all`. TRACED. ~80 lines. MATERIAL yes.

### R8-qualification-20 P3 DUP  scripts/run_current_boundary_qualification.py:968
PB03_ADMISSION_MATRIX.json is a second copy of PB03_DIMENSION_ADMISSION.json; no code, test or workflow reads it. VERIFIED (git grep). 1 line.
MATERIAL yes.

### R8-qualification-21 P3 DOC  src/commander_lab/qualification/current_boundary/source_lock.py:42
`FULL107_SUCCESSOR_CONTRACT = "1.0.16-successor"` is written into every FULL107 row (full107.py:157), while tests bind the authority to v1.0.31.
Wrong provenance label, no effect on a verdict. TRACED. Fix: take it from CURRENT_PRE_FREEZE_CONTRACT.json. MATERIAL yes.

### R8-qualification-22 P3 DEAD  several files (small symbols, no production caller)
VERIFIED by git grep: receipts.verify_candidate_identity (:458, test only), materialization.requires_starting_state (:223, test + re-export; full107.py:65
is a comment), midgame_replay_twin.first_shuffle_digest (:851, test only), freeze_record.git_blob_identity (:61, tests only),
bridge_launcher.iter_responses (:673), `_last_timeout_s` in bridge_launcher.py:469 and midgame_lane.py:318/525 (written, never read).
From the AST scan only, recheck before deleting: actual_card_campaign :96-103, :165-166; bridge_launcher :151, :378; gate_derivations :37, :42;
lifecycle :41-44; materialization :195-197; receipts :822; replay_twins :89-98, :118, :147. ~120 lines plus tests. MATERIAL yes.

### R8-qualification-23 P3 DEAD  scripts/diagnostics/recon_2036_evidence.py:1
One-off of issue 2036. Only docs/analysis-reports/lookahead_2036_20261130.md names it; no test, workflow or import. VERIFIED (git grep). 158 lines.
MATERIAL no.

### R8-qualification-24 P3 DEAD  scripts/analysis/rating_freeze_verify.py:1 and rating_pilot_evidence.py:1
One-offs of the rating v2 archive check. Callers: one unit test each and docs/analysis-reports/rating_v2_archive_verification_20261212.md, which
gives them as commands on a private archive. If that check must stay repeatable, keep them. VERIFIED (git grep). 167 + 207 lines plus tests.
MATERIAL yes (> 300 lines).

### R8-qualification-25 P3 DEAD  scripts/analysis/option_a_evidence.py:1
Imported only by scripts/analysis/chulane_b45.py (167; caller: its test) and usage_gaps_2248_2254.py (1840; callers: its test and one report).
The three form one finished chain, 2156 lines. VERIFIED (git grep). The other two are outside this package and I did not read them; decide together.
Not counted in the total. MATERIAL yes (> 300 lines).

## Checked, no significant finding
decision_boundary, dimension_admission, evidence_epoch, freeze_record, generic_construction, refusal, starting_player, row_pool, pb03_runtime,
midgame_lane, h4_verify_materialization_evidence (PARTIAL exits 0, but the workflow asserts EVIDENCE_COMPLETE), security_evidence (to :355),
qualify_game_batching.

## NOT_READ (original line numbers)
- midgame_rows.py 1-2018, 2421-2743, 3121-4605, 5491-5535
- actual_card_campaign.py 1-2079 (mostly obligation plans)
- knowledge_projection.py 1-2776
- run_midgame_capability_probe.py 3149-3266; midgame_replay_twin.py 970-994; security_evidence.py 355-end
- resolve_pre_freeze_contract.py, seal_xmage_full_game_artifacts.py, assemble_freeze_record.py, recon_2036_evidence.py, option_a_evidence.py,
  rating_pilot_evidence.py, rating_freeze_verify.py, .claude seal.py, .claude pb03_packet.py: content not read, references checked only
- Read without comments/docstrings: most modules (stripped dumps), so stale comments are under-reported.

Tests run: test_current_boundary_af03.py 15 passed; assembler_integrity + semantic_comparison + shortcut_campaign 109 passed.
No engine, Maven or full suite: NOT_RUN.
