# Repository audit, review and lean pass, 2026-12-04

Source lock: `main` `4ba509667`, engine pin `a321e213c9`, sealed epoch `27a179f09691-2c53af626816`.
Method: `lab-audit` (map first, verify before ranking), `lab-review` on the recent merges,
`lab-lean` in `ultra` (cut only what is proven unused; leave disputed items to the Owner).
Five read-only helpers audited four areas and the recent merges; the findings below were
re-checked against the code by the main session where it fixed them. Evidence classes follow
`AGENTS.md` section 4. Nothing here is a qualification.

## Map

- 184k lines Python (`src/commander_lab`), 93k lines Java (`engine-bridge`), 248k lines tests,
  159 scripts, 18 workflows. `ruff` clean; `mypy` shows only stub-related errors in this
  environment (not a project failure).
- Entry points: Studio web app (134 routes on 127.0.0.1), `commander-lab` CLI, workflows,
  `scripts/`. The Studio reaches the engine only through `engine/rules/full_game*` and the Java
  bridge; XMage decides every rule.
- Load: up to 100 games per series, 2 to 8 seats, up to 16 workers.

## Verdict per area

| Area | Verdict | Must | Should | Nice |
|---|---|---|---|---|
| Studio (web, store, simulation) | NEEDS_WORK | 0 | 4 | 5 |
| Engine, qualification (Python) | NEEDS_WORK | 0 | 3 | 4 |
| Java bridge | NEEDS_WORK | 0 | 2 | 3 |
| CI, scripts, tests, docs | NEEDS_WORK | 0 | 2 | 4 |
| Recent merges (review) | PASS_WITH_NOTES | 0 | 3 (P2) | 3 (P3) |

No finding reports a failure as PASS on a production path, and no hidden-information leak was
reproduced. Verified clean: local-only middleware (foreign Host 403, POST without marker 403,
cross-origin preflight 403), mandatory backup before a schema migration, simulation results never
reach the tier list, no unseeded randomness in decision paths, workflow permissions and action
pins, docs claims about pin and epoch match `config/rules_engines.json`.

## Fixed in this change (each with a test that fails without the fix)

1. `scripts/verify_studio_from_zero_1533.py` hard-coded the label `BRIDGE_AHEAD_OF_QUALIFICATION`
   and passed whenever a store file existed, so `FAIL_CLOSED` was unreachable and an existing
   store passed as "from zero". Now: the label is the live `bridge_qualification()` state, a
   non-empty directory is refused and not opened.
2. `scripts/migrate_schema22_split.py` returned `PASS` unconditionally although its docstring
   promises the round-trip hash check. Now the script compares the declared and the round-trip
   `content_sha256`; a mismatch is `FAIL_ROUNDTRIP_MISMATCH` and exit code 2.
3. `engine/rules/bridge.py` put the raw bridge line into the exception text on an invalid
   response (could carry a seat's private zones). Now `redacted_summary` is used, as in
   `full_game.py`.
4. Batch ids reached `folder / f"{id}.series.json"` and glob patterns unchecked
   (`GET /api/simulations/batch/{id}`, `from_saved_series`). Now ids must match
   `^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$` (everything the Studio generates matches).
5. `builder.card_detail`: a corrupt `quality_warnings_json` was shown as "no warnings". Now it
   is shown as an UNKNOWN marker.

## Left for the Owner or a follow-up (not done here)

Ranked by cost of being wrong. All are `CODE_DERIVED` unless noted.

1. **Wrong-looking-right results** (Studio): `builder.pod_matrix` sums runs with different
   `pilot_fingerprint`, `engine_pin` or `bridge_jar_sha256` into one win rate without showing
   the mix. Fix: show the sets or a `mixed_*` flag per row. Changes an evidence view, so it
   needs its own package.
2. **Loss placement and reason** (Java bridge, `XmageFullGameStateRedactor`):
   `placementForLostPlayer` is derived from the number of living players when the frame is built
   (three losers all report placement 2) and `lossReasonFor` guesses the reason from state (21
   commander damage has no branch). Fix: record the engine's loss order and cause, else publish
   `null`/`unknown`. This is a bridge `BEHAVIOUR` change under the Studio bridge gate. Check
   first whether any SIMULATE series consumes `placement` (then this is P1).
3. **Blocker re-ask livelock** (fork `Combat.selectBlockers` plus
   `XmageFullGamePlayer.selectBlockers`): known class, already recorded in #1628 as P3 gaps (after
   a restriction applies, voluntary blockers, no fail-closed detector). Fix: a per-combat round cap
   in the bridge that fails closed; the bridge never picks blocks for the seat.
4. **Mutation credit from a flag** (`meta_qualification.py:149`, `scripts/run_meta_verification.py`):
   `--runtime-hidden-killed` marks MQ-HIDDEN-001 `KILLED`; a skipped or renamed test would still
   be credited. Fix: read the surefire report for that test, else `NOT_RUN`.
5. **Tactical oracle defaults to pass** (`engine/rules/tactical.py`, `_bool(s.get(field, True))`
   at 13 sites; `registry.py:201` grants `TACTICAL_ORACLE`). A missing field counts as a pass; the
   module is also a parallel Python rules model (AGENTS.md sections 1 and 2). Reach: tests and
   scripts only. Decision for the Lead: archive the oracle or fail closed on missing fields.
6. **Gates that are not wired**: `scripts/check_studio_data_gate.py`, `run_gate_tests.py`,
   `test_health_ledger.py` describe themselves as gates but no workflow runs them (the
   `quarantine` marker is not registered). Wiring them changes a gate definition (Owner decision);
   until then they are not gates. `scripts/ux_benchmark_1968.py` measures hand-made dicts, not the
   UI; its "calibrated" claim in #1968 has no measurement behind it.
7. **Smaller items**: resume swallows an unparsable finished game log without a record
   (`simulations.py` resume scan); `awaitPriorityPause` in `XmageGameManager` returns success on a
   `RuntimeException` (race `UNKNOWN`); raw engine exception text in `XmageFullGameSession`
   failure detail (sink `UNKNOWN`); unbounded per-process maps in the Java bridge;
   `testserver` in the production Host allowlist; request bodies without size limits (local
   callers only); `StudioStore.open` re-runs the schema script per request (1.9 ms each);
   `decks.lab_snapshot` raises `TypeError` on an unknown revision (500 instead of 404);
   `pb03_runtime.py` status `NOT_RUN_OR_FAILED` is outside the evidence vocabulary; the
   `--help` flag of `regenerate_hash_manifests.py` regenerates in place;
   `.claude/hooks/session-start.sh` runs an unpinned `pip install --upgrade pip`;
   `placement_analysis.py` (497 lines) has no importer in `src` (removed, Refs #2489);
   no Mage.Tests regression test for the `Combat` change (coverage lives in the bridge tests).
   Status of item 7 on 2026-12-04: the Python items (unreadable resume log, 404 for an orphan
   revision, `--help` of the manifest script, the session hook) were fixed in #2098. The three
   bridge items stay open on purpose, each with its reason: `awaitPriorityPause` belongs to the
   mid-game `XmageGameManager`, not to the Studio full-game path, and the race has no reproduction
   (`UNKNOWN`); the raw engine exception text in the failure detail of `XmageFullGameSession` has no
   proven path to a pilot or off the machine (sink `UNKNOWN`, no evidence of a leak), and a change
   would alter every failure record; the redactor's per-game maps are released by `forgetGame`
   and the other per-process maps are bounded by the games of one process (9 per JVM in the
   Studio). None of them has a
   test that fails today, so none can pass the bridge gate as a fix; they are re-opened by a
   reproduction, not by this list.
8. **Not wired but harmless**: 18 superseded repin test files (106 passed, 76 skipped by design at
   the current pin) stay; `midgame_rows.py` (5.7k lines) and `knowledge_projection.py` (3.8k)
   are complexity hot spots named by qualification records, so a split needs impact adjudication.
9. **`WS17_SHA256SUMS` basis** for the repin chain: the Owner's repin go (2026-12-03) and the
   closing decision E21 do not name the file; recorded here and on #1533.

## Safe deletions

None under `AGENTS.md` section 9: every candidate script has an importer or a workflow consumer,
and anything under `qualification/` or `WS17_SHA256SUMS` is Owner-reserved.

## Not checked

GET routes with side effects, the static JS UI, importers and price fetchers, Windows path
behaviour, the real-engine paths (`NOT_RUN`), observation redaction in `play.py`, most of the 82
broad `except Exception` sites outside the sampled modules, `XmageBridgePlayer`, the midgame
bridges, thread safety of `nestedCopySkip`, whether set or list order feeds `choices.py:386,609`
and `combat.py:134` (seed determinism, `UNKNOWN`), the 1166 documents beyond pin and epoch claims.

## Follow-up decisions (2026-12-04, Lead under the Owner's standing go "Mach weiter nach deinen Empfehlungen")

Done: pod-matrix mixing flag (#2096), mutation credit from the surefire report (#2095), small audit fixes (#2098), loss placement and reason (#2099), blocker round cap (#2104).

1. **Loss placement and reason: fixed in the bridge (#2099, `BEHAVIOUR`).** The first decision of
   this section (hold until the closing package of E21) was replaced the same day: the Owner asked
   for the recommended fixes to be done now ("nichts aufschieben"), and the E21 package is cut
   from the sealed commit, not from `main`. What changed: `XmageFullGameStateRedactor.recordLosses`
   freezes each lost player's place when the loss is first seen (players first seen lost together
   share a place), `placement` is published only from that record, and `loss_reason` names
   `commander_damage` (CR 704.6c) before the library check. The earlier worry that a per-game cache
   in the static redactor would feed the transcript hash did not hold: on the 36-game reference set
   the semantic hash is identical 36/36, and with only `placement` and `loss_reason` removed from
   the frame digest the frames are identical 36/36 (unstripped they differ 36/36, as declared). The
   evidence path never read these fields (`finishing_scores()` ranks the result `outcomes` by
   `lost_on_turn`; `placement_analysis.py`, removed since (Refs #2489), read the `lost` flags); the only reader is the PLAY UI
   (`board_ux.js`), which keeps showing equal or missing places as unknown. `UNKNOWN`: views built
   outside the decision controller (mid-game restoration) carry no place; losses that follow each
   other with no decision request between them share one place; a later relabel of `loss_reason`
   after a commander's owner leaves is unlikely in the pin but untested. `main` is now
   `BRIDGE_AHEAD_OF_QUALIFICATION` (visible state, as `AGENTS.md` section 10 prescribes).
2. **Blocker re-ask livelock: capped in the bridge (#2104, `NEUTRAL`).** The bridge counts the
   engine's block declaration rounds per defender and combat (turn plus declare-blockers step) and fails the game with the classified
   failure `BLOCKER_REASK_LIMIT` past 64 rounds; it never picks "no blocks" for the seat. The
   reference set is identical (hashes and frames 36/36). Honest limit: no card scenario in the
   pinned engine reaches the cap (the menace case of #1628 is fixed in the pin), so the cap is
   tested at the counter on a real restored game and its end-to-end path is `UNKNOWN`; the
   gate's "fails on BEFORE" can only be met structurally. The `Combat` fix in the engine fork is
   already in the pin. Still open from #1628 (P3, no reproduction): voluntary blockers and no
   livelock detector on the human block path (`Combat.selectBlockers`).
3. **Tactical oracle: kept as is.** It already fails closed on non-boolean flags and on input keys
   it does not model (#734); the `True` defaults are explicit in the primitives, not a missing-field
   pass. `ALLOW_TACTICAL_ORACLE_FALLBACK` defaults to `false` and both workflows that set it use
   `false`. It cannot override the external engine (`registry.py`). Reach: `phase85.py` and one
   test; no sealed `qualification/` fixture uses these primitives. No change.
4. **Unwired gate scripts:** `check_studio_data_gate.py` and `run_gate_tests.py` now say in their
   docstrings that they are run by hand and are not required checks; #1970 is closed as not planned.
   Wiring them stays an Owner decision (`AGENTS.md` section 10). `test_health_ledger.py` is left
   untouched.
