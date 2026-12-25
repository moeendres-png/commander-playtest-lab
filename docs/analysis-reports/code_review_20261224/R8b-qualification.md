# R8b-qualification: second pass (commit 19b4f191c)

All files under src/commander_lab/qualification/current_boundary/ and the probe are in the runner identity digest: every edit there is MATERIAL
and triggers PB-03. Sealed epochs are not touched. Batch with R8. Line numbers are those of 19b4f191c.

### R8b-qualification-01 P2 BUG  scripts/run_midgame_capability_probe.py:1490 (also 45, 2460, 3167)
The standalone probe, a step of every PB-03 run, executes nothing any more. It loads the HISTORICAL 1.0.5 records (`ml.frozen_record(MATERIALIZATION, ..)`),
but the arrival pilot only keeps an opening hand that the record scripts. VERIFIED: 7 of 135 records in 1.0.5 script a mulligan, 135 of 135 in the
effective contract (`tmp-R8b-qualification/v2.py`). VERIFIED in the sealed receipt f4dcb885097d-0916c97b53ff/LIVE_MIDGAME_CAPABILITY_PROBE.json: 44 probed,
0 reachable, 0 causal reachable, 41 "accepted" (all 41 stop at "the record scripts no mulligan keep"), 3 rejected. Same counts in the 14 newest epochs I
read (2026-10-30 to 2026-12-24), 167 to 400 process-seconds each. The workflow asserts identity and freshness only, never the counts.
The label is wrong too: the receipt says ENGINE_STATE_ACCEPTED = "the engine accepted the explicit starting state", but the game stopped in the
pregame, `construction_verdict` is None and nothing was constructed.
Fix (preferred): delete `main` and what only it uses; `midgame_rows` executes these obligations for credit. Keep the shared primitives.
The workflow uses the receipt for engine identity, which the admission handshake also reports; adapt those asserts. Because this changes a PB-03
step, the Lead must first decide whether it counts as a gate definition (AGENTS.md section 8, Owner only).
Fix (minimal): take the records from `materialization.load_effective_materialization()` and name a pregame stop as such.
Removable: 1270 lines in 24 top-level symbols reachable only from `main` (AST call graph, `final.py`); of these 1001 lines have no test caller either.
Largest: main (193, no test), execute_block_partition (133, no test), drive_to_precombat_main (115), drive_causal_stack_elimination (92, no test), probe_causal_row (86, no test), execute_damage_observation (82, no test), execute_turn_sequence (80, no test), drive_causal_stack (78, no test), probe_row (76, no test), observe_scripted_decision (60), drive_causal_elimination (43, no test), build_and_eliminate (41, no test), drive_placement_obligation (36, no test), observe_priority_ring (34). This subsumes R8-10 and R8-11. MATERIAL yes.

### R8b-qualification-02 P2 BUG  src/commander_lab/qualification/current_boundary/midgame_rows.py:945 (receipt :5567)
Rows PASS although part of the record's terminal postcondition was never observed. The comment promises "an explicit check for every terminal
postcondition its prose states"; nothing enforces it (actual_card_campaign has `stale_reasons`, ROWS has no counterpart), and the receipt lists the full
prose under `obligation_exercised`. Missing observations:
- MICRO_STATE_BASED_ACTIONS "before any player receives priority": VERIFIED (`v1.py`): with two priority frames between entering and dying every token still holds.
- WS05-CMD-ELIM-4 "in one stable state before priority": no frame check.
- WS05-MP-ELIM-5 "absent from turn, priority, opponent and APNAP sets": only priority is read.
- WS05-MP-TURN-3/5 "then normal turn order resumes": the last observed turn is P2's extra turn.
- MICRO_CONTROL "owner remains P2 while controller is P1": only the GAINED_CONTROL event is read, although the readback carries owner seat and `controller`.
All five have PASS receipts in the sealed epoch. No engine error is shown; the claim is wider than the evidence. TRACED except the first.
Fix: `Frame.tape_sequence` already allows "no priority frame between two events"; read `controller`; extend the turn rows by one BEGIN_TURN
(`event_order`). Then bind each postcondition to its checks like PostconditionProof, with one test that every ROWS record is covered. MATERIAL yes.

### R8b-qualification-03 P2 BUG  src/commander_lab/qualification/current_boundary/actual_card_campaign.py:738
CARD_17 (Kaervek): "P2 is dealt 4 damage by Kaervek before the triggering spell resolves" is reported `held: true` from the token `damage:P2:4` alone.
VERIFIED (`v1.py`): 4 combat damage from "Some Other Card" AFTER the spell left the stack satisfies it. Sealed receipt: `terminal_facts` is {}.
Kaervek_trigger is a separate required token, so source confusion is unlikely; the order is not observed at all.
Fix: terminal check on DAMAGED_PLAYER with source_object obj:card_17-subject, target P2, amount 4, count 1, plus the order against obj:card17-spell leaving
the stack. It is the only plan with an unbound `event_token` proof (CARD_03's token is bound to the payment frame). MATERIAL yes.

### R8b-qualification-04 P2 BUG  .claude/skills/lab-ops/scripts/pb03_packet.py:82-97
A packet whose digests do not match is still copied into the sealing layout, with exit code 0. VERIFIED with a stub `gh`: "sha256sums: 0/1 verified",
"copied into .../epochs/bad", exit 0. An EMPTY checksum file gives "0/0 verified", exit 0, and `seal.py` accepts that (have == total). Files in the
packet that the checksum file does not list are not reported. After a mismatch `seal.py` stops, but the bad epoch already lies in the tree and a retry ends
with "already exists; an epoch is sealed once".
Fix: require a non-empty list that covers the packet exactly; on any mismatch exit 1 before `--into`. ~6 lines. No test exists for either script.
MATERIAL yes (evidence tooling).

### R8b-qualification-05 P3 BUG  .claude/skills/lab-ops/scripts/seal.py:74 (also 44)
The result of `git add` is ignored; if it fails, the secret scan reads only the previously tracked files and can print PASS without having seen the epoch.
`--replace` runs `git rm` before the download, so a failed download leaves a staged deletion, and it does not check that the epoch is unsealed as the help
says. TRACED. Fix: check the return code; remove only after the new packet verified; refuse an epoch named in config/rules_engines.json. MATERIAL yes.

### R8b-qualification-06 P3 SEC  src/commander_lab/qualification/current_boundary/knowledge_projection.py:1366
A frame whose actor_id is not one of the known principals is addressed to nobody and leaves every leak scan. VERIFIED (`v1.py`): a frame with "SECRET" for
actor "n-unknown" gives 0 hits for P1 and P2. Not observed in a real run. Fix: unknown addressee = public (None), so it is scanned for all. 1 line.
MATERIAL yes.

### R8b-qualification-07 P3 BUG  src/commander_lab/qualification/current_boundary/midgame_rows.py:3042
`keyword_absent` holds when the readback has no `keywords` field. VERIFIED (`v1.py`). The bridge omits the field when a permanent has none
(XmageNativeStateRestoration.java:2232), so a missing readback and a real absence look the same. Used by MICRO_LAYERS for layer 6, where Humility
leaves no creature with a keyword as positive control. Fix: the bridge always writes `keywords` (possibly empty) and the check requires the field, or
add a control read before Humility. MATERIAL yes.

### R8b-qualification-08 P3 BUG  src/commander_lab/qualification/current_boundary/midgame_rows.py:5536
The records' `forbidden_events` are never evaluated for ROWS, and the receipt does not mention them (the knowledge and direct receipts do). Affected:
PILOT_PRIORITY, MICRO_COPY, WS05-MP-BLOCK-4 and the seven NEGATIVE rows. MICRO_COPY, BLOCK-4 and the NEGATIVE rows are covered in substance by their
bindings or the refusal proof; PILOT_PRIORITY `adapter_synthesized_action` is not. VERIFIED (record dump, git grep).
Fix: bind forbidden tokens like required ones; an unbound one leaves the row unverified. MATERIAL yes.

### R8b-qualification-09 P3 DUP  five builders of the positive fixture receipt
midgame_rows.py:5536, actual_card_campaign.py:2698, knowledge_projection.py:3592, midgame_replay_twin.py:990 and
run_current_boundary_qualification.py:681 build the same envelope. They have drifted: only midgame names `variance_source`, so an ALLOWED_VARIANCE
card receipt does not say why; forbidden_events are in two of five; the twin has no construction_verdict. TRACED.
Fix: one `receipts.positive_fixture_receipt(record, identity, observed, extra)`. ~60 lines. MATERIAL yes.

### R8b-qualification-10 P3 DUP  src/commander_lab/qualification/current_boundary/knowledge_projection.py:636-728, 841-859, 1042-1068
Second implementation of what midgame_rows has: `_library_object_offer`, `_library_objects_offers`, `_pile_offer`, `_boolean_offer`
(= `_scripted_answer` with `library_positions`), `_engine_observation` (= `midgame_rows._principal_position` = probe `principal_position`),
`_error_code` (= `ml._error_code`), `_DECLARATION_FAMILIES` (= `DECLARATION_ONLY_FAMILIES`). `_scan_others` exists, yet its loop is written out again
in _event_audience, _search_inspection, _scry_knowledge, _shuffle_invalidates_order, _copy_face_down and _transcript_privacy. TRACED (not refactored or run).
test_knowledge_projection.py:1558-1565 calls `_pile_offer` directly. ~140 lines. MATERIAL yes.

### R8b-qualification-11 P3 DUP  src/commander_lab/qualification/current_boundary/actual_card_campaign.py:605-656
`_life`, `_events` and `_precede` equal `midgame_rows._life`, `_event` and `_before`. TRACED. Fix: import them. ~25 lines. MATERIAL yes.

### R8b-qualification-12 P3 BUG  scripts/seal_xmage_full_game_artifacts.py:63
Files named SHA256SUMS in subdirectories are neither listed nor reported. VERIFIED (`v2.py`): tampering with sub/SHA256SUMS passes `verify_manifest`.
The workflow writes none there today. Fix: exclude only `root / MANIFEST_NAME`. 1 line. MATERIAL yes (evidence).

### R8b-qualification-13 P3 DEAD  src/commander_lab/qualification/current_boundary/knowledge_projection.py:472, 565, 962
`Capture.viewer_state` is written (:602) and never read: keep the request (its answer is scanned from the tape), drop the field. The "backward-compatible"
snapshot key `projection` duplicates `projections[viewer]` (readers :2238, :2779; whether test fixtures build it is not checked). `if not passed` cannot be true after
`_unique_option_of_type`. VERIFIED (git grep). ~8 lines. MATERIAL yes.

### R8b-qualification-14 P3 DOC  stale or false comments
- midgame_rows.py:29-31 "Causal-route rows are not executed here": PILOT_CHOICE, the CMD-ZONE and the MP-ELIM rows are.
- midgame_rows.py:73 (a runtime string that goes into receipts), :162, :5584: "shared with Forge", "as the Forge scenario lane labels"; Forge is gone.
- actual_card_campaign.py:2041 "a spec with no terminal checks, so it can never verify": false, `_terminal_holds` returns True without checks. The real guard is
  `plan is not None` in `evaluate_row`.
- actual_card_campaign.py:134 "blockers are not answered by the executor at all": `_blocker_answer` does.
- actual_card_campaign.py:46 "PR #450 / PR #452" as active writers: merged, says :116 (goes with R8-18).
- actual_card_campaign.py:1330 "5/5 is the hand of exactly five cards": the plan checks 13/13 and 13 cards.
- "on P's battlefield" in TerminalCheck.describe means OWNER: the readback groups by owner (XmageNativeStateRestoration.java, getOwnerId), not controller.
TRACED. MATERIAL yes (runner digest).

## Checked, no finding
resolve_pre_freeze_contract, assemble_freeze_record (exit 0 for an ineligible record, as documented), security_evidence 340-372, option_a_evidence,
rating_pilot_evidence, rating_freeze_verify (dead: see R8-24/25), midgame_replay_twin 965-1050. Every TerminalCheck kind has a user (events_follow through
the twin). `events_precede` and `events_follow` are not vacuous. Every principal of every HIDDEN row has at least one real forbidden token after the event.

## NOT_READ
Nothing of the assigned ranges. Outside them only where a finding needed it.

Tests: xmage_full_game_artifact_integrity + option_a + rating_freeze + rating_pilot + security_evidence_scopes: 53 passed; test_actual_card_campaign: 44 passed.
Engine, Maven, PB-03, full suite: NOT_RUN.
