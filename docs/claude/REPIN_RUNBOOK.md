# Repin runbook (engine fork pin to Lab)

Operational know-how for moving `primary_engine.commit` in `config/rules_engines.json` to a
new commit of the fork's candidate line. It is tooling guidance only: `AGENTS.md` stays the
policy source, `config/rules_engines.json` the pin authority, and the lock and guard test of
each repin the record of that repin. Repin v12 (`qualification/xmage-order-collections-repin-v12-20261022/`,
`tests/qualification/test_xmage_order_collections_repin_v12_20261022.py`,
`docs/performance/V12_BRIDGE_UND_MOTOR_2026-10-22.md`) is the complete worked example; copy
its lock and guard test and change the constants.

## Gates

- **Authority:** the agents decide on fork pushes, merges into the candidate line
  (`claude/xmage-mp-candidate-20260929` in `moeendres-png/mage`) and repins themselves (`AGENTS.md` §8,
  register E28). The lock's `owner_go` quotes that standing decision and names what this repin covers;
  never invent a go the Owner did not give.
- **A merged repin is not done.** It is done when `architecture_freeze.current_qualification`
  names the new engine commit. Until then `team.py state` prints
  `PIN AHEAD OF QUALIFICATION`.
- Sealed and signed records are never rewritten. The Owner-signed freeze identities in
  `architecture_freeze` (`evidence_epoch`, `engine_artifact_sha256`) stay as signed; only
  `current_qualification` moves, and only through a seal.
- The jar build is not byte-reproducible, so every rebuild is requalified by PB-03.

- **One seal per pin (E29.2, proven and enforced in `scripts/assemble_current_boundary_evidence.py`).**
  Previously a pin move needed two PB-03 runs and two seal PRs only because AF11 demanded a prior
  sealed epoch on the new pin before adjudicating it — even though the second run rebuilt a
  different jar SHA-256 and checked AF00–AF10 of Seal 1 instead of its own live run. Now the Repin
  PR carries the pin's AF11 adjudication (`owner_selection.effective_epoch` citing the immutable
  Owner-signed Freeze basis epoch `qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4`)
  and `assemble_current_boundary_evidence.py` gates AF11 fail-closed on **this exact run's**
  `FRESH_CURRENT_BOUNDARY_EXECUTION` boundary, **this exact run's** live `AF00–AF10 == PASS`, and
  **this exact run's** live jar classpath against the adjudicated licence inventory. One PB-03 run
  on `main` and one seal PR therefore bind `AF00–AF11` to the exact same jar SHA-256 (strictly
  tighter than the former two-seal chain).

## 1. Fork

1. Branch with the changes. Run the fork's CI by `workflow_dispatch` of `maven.yml` ("Build and
   run tests (github)"): on pull requests it runs only against `master`/`main`. Note the run id,
   the `Mage.Tests` counters and the `Verify` counters.
2. Push, and merge only after the full local suites and a review PASS on the exact head.

## 2. Measure before the pin moves

Build the fork jar and add the Lab bridge classes of `main` (`engine-bridge/` builds with
`mvn -B -ntp verify`, see `README.md`). Compare against the jar of the previous pin:

- **Identity gates (LOCAL_OBSERVED, hash-equal to the previous pin unless the change is meant
  to move a hash):** every precon pod (44 on 2027-01-01) with `scripts/precon_pod_sweep.py --jar … --out …
  --import-report <report of scripts/measure_precon_imports.py> --plan-seed 1 --game-seed 1`;
  36 real-pod seeds with `scripts/benchmark_xmage_full_games.py run … --seeds 1-36`
  (reference run of the current pilot and pin: `docs/performance/REFERENCE_36_SEEDS_2026-11-10b.md`); and
  `scripts/determinism_probe.py locate` (and `--raw-order`) for pods that were unstable
  before (`docs/performance/DETERMINISM_PROBE.md`).
- **Speed only interleaved** (ABBA, the cold first run not counted). CPU time (`child_cpu_s`)
  is steadier than wall time. Sweeps run one after another are not a speed claim. A lever
  below the agreed bar is dropped and written down (v12: T-1).
- **Use a fixed worktree for a long sweep** (`git worktree add <dir> <sha>`). Switching the
  Lab checkout mid-sweep makes old jars fail with "XMage commit mismatch".

## 3. Lab repin PR

1. Replace the old pin everywhere outside sealed records. Find the places with
   `git grep -l <old-pin-prefix> -- . ':!qualification' ':!candidate-qualification'`. In v12
   these were `config/rules_engines.json` (capability lists only through
   `scripts/derive_rules_engines_capabilities.py`), four workflows
   (`external-engine-integration.yml`, `meta-qualification.yml`,
   `xmage-full-game-conformance.yml`, `xmage-real-4p-smoke.yml`), `XmageProvider.java`,
   `JsonlBridgeTest.java`, `XmageCandidateEngineFingerprintTest.java`,
   `.claude/skills/lab-ops/scripts/real_rows.py` and the pin-authority tests
   (`test_ws_a1d_docker_pin_authority.py`, `test_ws_a1r_pin_authority.py`,
   `test_ws_arclose_d1_authority_drift.py`, `test_current_pin_fanout_ratchet.py`).
   The bridge carries one copy of engine code: `XmageFullGamePlayer.manaAvailableInPlayableCalcCopy`
   is `PlayerImpl.getManaAvailable` of the pinned commit without its first line (#1298) and with
   `PRUNE_LIMIT` around `removeFullyIncludedVariations`.
   `XmageMirroredEngineMethodPinTest` holds the SHA-256 of the pin it was compared at, so a search for the
   old pin does not find it: set it to the digest of the new pin after the comparison.
   Compare the two bodies at the new pin and take over every change; if the engine method
   can no longer be mirrored, delete the override (the engine method then runs, slower).
2. Add the new lock `SUCCESSOR_SOURCE_LOCK.json` in state `PIN_MOVED_LAB_EVIDENCE_PENDING`
   and its guard test; let the predecessor's guard test point to its successor.
3. Add the new pin's AF11 adjudication (`qualification/af11-xmage-only-topology-<date>-vN/AF11_COORDINATOR_ADJUDICATION.{json,md}`)
   covering the exact new `engine_commit`, verified `pin_delta`, verified `provider_classpath`, and
   `owner_selection.effective_epoch = "qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4"`
   (the Owner-signed Freeze basis epoch), and point `AF11_ADJUDICATION` in
   `scripts/assemble_current_boundary_evidence.py` at it. Keep `decisions` wording identical to the
   prior record (`test_af11_adjudication_covers_the_live_pin_and_keeps_the_prior_record`).
4. Re-run `scripts/regenerate_hash_manifests.py` after **every** file change under
   `qualification/` (also after `ruff format`); a stale manifest fails `tests/qualification`.
5. Open the PR. Wait for the "XMage Full Game Conformance" workflow (check `conformance`, about
   18 minutes). Enter run id, job, artifact id, zip digest and the jar sha256 (step "Record
   engine artifact identity") in the lock, which then becomes `EVIDENCE_BOUND`. Push again;
   `pb03-runtime-qualification.yml` also runs on the PR and verifies `AF00–AF11` and the live
   classpath against the new adjudication. Wait for `quality`, `security` and `infrastructure`,
   review PASS, merge.

## 4. Requalification

1. **PB-03 on `main` (single run).** PB-03 has no push trigger: dispatch
   `pb03-runtime-qualification.yml` on the merged `main` commit and wait in the background
   (`gh_ops.py run RUN_ID`). Expected: `FULL107` 107/107 PASS and `AF00–AF11` ALL PASS on the
   exact same jar SHA-256. A green workflow alone does not prove that: it also ends green with
   failed rows (run 52651521696: 87/107, AF05 and AF06 FAIL). Read the counts and gates from the
   packet; `pb03_packet.py` / `seal.py` prints them.
2. **Single Seal PR.** On a fresh branch from `main`: `.claude/skills/lab-ops/scripts/seal.py RUN_ID`,
   and in the same PR advance `architecture_freeze.current_qualification` (`evidence_epoch`,
   `engine_commit`, `engine_artifact_sha256`, `lab_commit`, `freeze_eligible: true`, `note`) and
   verify `scripts/derive_rules_engines_capabilities.py --check`. Merge after MATERIAL review and
   required checks, then run `team.py state`: the pin line must show no `PIN AHEAD OF QUALIFICATION`.

(Fallback: if a repin was merged without its AF11 adjudication, PB-03 fails closed with `AF11
UNKNOWN`; in that case seal that run together with the AF11 adjudication, dispatch a second PB-03
run on `main`, and seal that second run with `--replace OLD_EPOCH` to move `current_qualification`.)

(Since 2026-11-12 a bridge change made for the Studio does not go through this runbook: it
merges under the Studio bridge gate, `AGENTS.md` §10, and is not sealed. When a new sealed epoch
is wanted for a bridge change on the same pin, the same single-run, single-seal path applies.)

**Afterwards** renew the card-finder list in `deckbuild-studio` with its `tools/build_table_cards.py`
(E30) and the read-only `data/cards/xmage_card_facts.json` in `owner-build-studio` (E32): both BUILD
studios feed decks to the table here as exported text lists.

A `workflow_dispatch` run does not wake a session by itself; a subscribed pull request does.
