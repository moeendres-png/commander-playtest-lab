# New nonland first reads · research plan only · Refs #2108

**NOT_RUN. No dispatch or opening before the reviewed plan and evaluator are
merged.** Then require independent evidence below. This is not authorization,
a new production scale, a re-read of existing judgments or a fallback for
failed trials. Neither the [frozen follow-up](option_a_followup_2108.md) nor
[land diagnostics](rating_scope_2108.md) are changed.

| Change from v3 | Reason |
| --- | --- |
| New first reads only; no legacy baseline, formula or general run | Keep existing pairs immutable. No invented baseline for #2396 escalation. |
| Two disjoint panels per commander, same protocol and fixed gates | Apply [Pilot N](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7671782000), not a reliability claim about the full corpus. |
| Manual adjudication, aggregate reporting only | No automatic H, tiers, release, approval or averaging. |

## Before dispatch (external stop gates)

1. Verify the merged commit, plan and evaluator bytes independently on Main.
   A separate custodian pins the dated source snapshot and audited face text,
   Commander legality, paper eligibility, color identity, strategy and full
   exclusion ledger (both rosters, exposures, reserved cases and prior trials).
   Require *globally* fresh nonlands, no land face, 48 distinct Oracle IDs,
   no commander, no conflicting or unknown facts. Stop if insufficient.
2. Before any response, lock the 48-row frame, exact method/prompts, assignments,
   private permutations/alias maps and independently verified hidden mechanics
   and role controls. Each 12-row panel contains four primary cases in each
   class (simple, secondary role, resource trap); two per class are controls.
   Record selection rationale per row before dispatch. No replacement, retries
   or cherry-picking. The rubric digest commits the complete protocol including
   hidden controls and maps. Deposit the manifest pin independently.
3. Require verifiably separate, fresh reader families A and B, clean sessions
   per panel, no shared workspace/history, separate custodian and independent
   semantic reviewer. Bind actual context and model provenance in a dated
   external receipt. Never rely on self-attestation. Give each reader only
   its shuffled neutral facts, commander, strategy and fixed prompts. No
   earlier answers, control labels, collection, price, usage, guides, fit,
   simulation or other side channels. If isolation is unproven, STOP.
4. Fixed request: at six seats, bracket 3, consider deployment, vulnerable board
   and recovery. Tam protects and converts planeswalker loyalty; Chulane uses
   ramp, landfall and finite card advantage, not a forced infinite win.
   Judge the whole card first. H 0–100 by five: fails 0–10, tenuous 15–25,
   narrow 30–40, adequate 45–55, reliable 60–70, high impact 75–85,
   exceptional 90–100. Seal both independent complete primary answers before
   any follow-up. Then obtain separate explanations: role and net output,
   payment and timing, incremental synergy versus a named comparator, floor
   without commander. Preserve secondary roles. Never revise H.
5. Seal original follow-up bytes before opening. Independently validate all
   original-byte hashes, stage order, pairing, schema, quotes, de-aliasing and
   control answers. No reconstructed submissions. Independently audit the
   normalized transcription against originals and deposit its evidence pin
   before evaluation. Any missing proof stops the run, not a zero.

## Private evaluator contract

Use `scripts.analysis.first_read_2108.evaluate`. Only normalized nested lists,
UTF-8 compact JSON per `digest`; pins are lower-case SHA-256 from independently
retained receipts, **not** recomputed trust anchors from submitted data.
Original-byte pins refer to exact bytes, not normalized JSON. No raw submissions
or control keys in this evaluator. In order:

- Manifest: `[first-nonland-v1:6P:B3, sources_pin, rubric_pin, exclusion_pin, panels]`.
  Panels in Tam 1,2 then Chulane 1,2 order:
  `[commander_uuid, ordinal, packet_A_pin, packet_B_pin, frame]`.
  Frame row: `[oracle_uuid, simple|secondary|resource, control_bool, facts_pin]`.
- Evidence: `[manifest_pin, independent_audit_pin, outputs]`; corresponding
  output: `[digest(panel), H_A_pin, H_B_pin, K_A_pin, K_B_pin, entries]`.
  Entry in frame order: `[oracle_uuid, A, B, mechanics_correct, unexplained_reversal, supported]`.
  Correct requires both explanations mechanically correct. Supported requires
  a resolved, evidenced role for both, no unresolved disagreement and all
  applicable control expectations met. No role, disputed or unclear means
  unsupported. Any unverified review means STOP.
- All six external checks (`CHECKS`) require explicit True. These are caller
  preconditions, **not authentication**. The helper reuses #2414's stop guard;
  its fixed baseline draw and escalation are deliberately inapplicable here.
  Never call on unaudited data. Any exception means STOP.

A panel needs 10/12 same band **and** within five; neither reader strictly
higher on 9+ rows; no mechanics miss, unexplained reversal or failed control.
A failed panel holds that commander, including the affected class. Panel
candidate counts are local diagnostics only. Otherwise route only individually
supported joint pairs for manual review retaining both endpoints, never a
confidence interval. Report withheld separately. All 24 per deck remain
nonqualified even on a clean run. No transfer to other seats or brackets.

