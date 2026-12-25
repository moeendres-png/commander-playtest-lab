# R10-ci-docs: CI, workflows, docs, .claude, root leftovers (commit 19b4f191c)

Read-only review. Nothing in the checkout was edited, nothing was posted to GitHub. `gh api` was used read-only.
Document-by-document "who needs it" table: find/R10-docs.tsv.

## Findings

### R10-ci-docs-01 P1 BUG  .github/workflows/determinism-multiseed.yml:96
The step is `python scripts/benchmark_xmage_full_games.py compare twin_a.json twin_b.json | tee compare.txt` with no
`shell:` key. The GitHub default shell is `bash -e` without pipefail, so `tee`'s exit 0 wins. `compare` returns 1 on
differ / missing / frames_differ / no common game (benchmark script lines 417-484). A nondeterministic twin run is
reported green, although the step text says it fails when any seed differs. Every other `| tee` in the workflows has
pipefail; this is the only one.
VERIFIED: `bash -e -c 'false | tee /dev/null; echo $?'` prints 0 and continues; `grep -rn "| *tee" .github/workflows`.
No test covers it. Fix: `shell: bash` on the step. Removable lines 0. MATERIAL yes.
Impact note: earlier green "Determinism multiseed" runs prove nothing by their colour; read their compare.txt.

### R10-ci-docs-02 P2 BUG  .claude/skills/lab-ops/scripts/pb03_packet.py:61-62
`if a.out_dir.exists(): shutil.rmtree(a.out_dir)` runs without any guard and before the download. Passing an existing
directory (`.`, a checkout, a scratch root) deletes it with all uncommitted work, also when the download then fails.
VERIFIED: stub `gh` on PATH, OUT_DIR holding a file, zip request fails: rc=1 and the directory is gone.
Fix: refuse a non-empty OUT_DIR that holds no EPOCH_IDENTITY.json; delete only after a successful download.
Removable 0. MATERIAL no (dev tool; .claude is policy surface, so review anyway).

### R10-ci-docs-03 P2 DOC  integrations/xmage/README.md:35-87
Says the bridge has no deterministic seed control (seed null), seats 2-5, no externally controlled mulligans, combat,
targets, modes or complete game loop, no replay, "NO_PROVIDER_READY remains current", and points to "Structural
RogShai optimization". All contradicted by AGENTS.md section 1 (XMAGE selected), config/rules_engines.json, the
full-game lane (seats 2-8, seeds, replay rows) and the removed structural layer.
TRACED: read the whole file against config and Main.java. test_ws_a1d_docker_pin_authority reads the file only for pin
hygiene. Fix: keep the "Pin authority" section and a pointer to engine-bridge; delete the rest.
Removable about 80. MATERIAL no (doc), yes if counted as Rules/evidence text.

### R10-ci-docs-04 P3 PERF  .github/workflows/release-artifacts.yml:71-84,295-301,340-345
The Studio one-click on the Owner's PC runs `gh run download -n <name>` (studio/oneclick.py ~833), which fetches the
WHOLE artifact: 664,181,047 bytes measured (gh api, last main run). It reads only xmage-engine-bridge.jar, its
.sha256, ENGINE_PIN.txt and PLAYTEST_LAB_SHA256SUMS.txt. The source zip, the full-history repository zip and the git
bundle are ballast (git already holds them) and are stored again for 30 days on every main push.
TRACED + measured size. Fix: publish the engine files as their own small artifact (keep the name prefix and sums line;
adjust tests/unit/test_release_workflow_contract.py), or drop repo zip and bundle. This is the most user-visible item
of this package (Owner download time); arguably P2. Removable about 25. MATERIAL yes.

### R10-ci-docs-05 P3 SIMPLIFY  .github/workflows/exact-main-recovery.yml:1-107
Every main push builds and keeps a 247,354,134-byte recovery payload for 90 days (measured). No workflow, script or
Studio path consumes it. The only documented consumer is the one-off migration contract
XMAGE_FULL_GAME_CLOSEOUT.md:28 ("Drive copy"). It duplicates git and the release artifacts. Line 20 `if:` tests a
pull_request event although the workflow has no pull_request trigger (dead condition).
TRACED: `git grep -nE "exact-main-recovery|exact_main_recovery|Exact Main Recovery"` (own test, shard weight,
retention table in test_workflow_security.py:711, ws88 inventory, docs).
Fix: delete workflow, scripts/build_exact_main_recovery_payload.py and its test, update the retention table and the
CI doc row. qualification/ws88 names the workflow path in an inventory (record stays untouched). Deleting it is not a
required check. Removable about 430. MATERIAL yes.

### R10-ci-docs-06 P3 DEAD  tools/heavy_lock_guard.py, tools/merge_window.py, tools/merge_captain.py
Only callers are their own tests (tests/unit/test_eff13_lock_guard.py, tests/unit/test_eff05_07_merge_logistics.py).
No workflow, script, hook, skill, AGENTS/CLAUDE or doc reference (one research .txt mentions the idea).
VERIFIED: `git grep -nE "heavy_lock_guard|merge_window|merge_captain" -- . ':!tools'`.
Fix: delete the three files, the two tests and their shard-weight entries. tools/project_invariant_audit.py STAYS
(test_project_invariants and verify_repository_tree.py need it). Removable 2040 (1295 tool + 745 test). MATERIAL yes.

### R10-ci-docs-07 P3 DEAD  artifacts/phase12_14/ (and scripts/build_rules_coverage.py)
August snapshot, 3.2 MB (CARD_RULES_COVERAGE.json 56k lines, UNSUPPORTED_CARD_REGISTER.json 46k lines). Only
RULES_SCENARIO_REGISTRY.json and GOLDEN_RULES_CORPUS.json are read, by one test that asserts they are identical copies
of data/rules/golden_rules_scenarios.json (test_phase1214_rules_coverage.py:95-108). Everything else has no reader.
VERIFIED: `git grep -nE "phase12_14|CARD_RULES_COVERAGE|UNSUPPORTED_CARD_REGISTER" -- . ':!artifacts'`; no hit in
qualification/ or WS17_SHA256SUMS. docs/archive/artifacts-history/README.md lists the folder as "still read": only the
two alias files are. Fix: delete the folder, drop the two alias lines of the test. Removable >100,000 data lines.
MATERIAL no. Related, for the owner of engine/rules + scripts: data/rules/card_rules_coverage.json,
unsupported_card_register.json and build_rules_coverage.py (395 lines) have no src reader either (not traced further).

### R10-ci-docs-08 P3 BUG  .claude/skills/lab-ops/scripts/real_rows.py:163-167
`--commit` defaults to the literal engine pin d73c1016...; it is written into the mid-game evidence document as
candidate_commit. The pin ratchet (tests/unit/test_current_pin_fanout_ratchet.py ACTIVE_ROOTS) does not scan
.claude/, so after a repin local documents silently carry the old commit.
VERIFIED: grep for the pin literal; ratchet source read. Fix: default from canonical_xmage_engine_pin().
Removable 0. MATERIAL no.

### R10-ci-docs-09 P3 BUG  .claude/skills/lab-ops/scripts/pb03_packet.py:80-98 (+ seal.py:56-69)
`--into` copies the packet into qualification/current-boundary-epochs/ even when digests did not verify (`bad > 0`
only prints). seal.py then aborts but leaves the bad packet in the tree, and the retry dies with "an epoch is sealed
once". seal.py `--replace ID` also `git rm -r`s any epoch without checking that it is unsealed.
TRACED. Fix: exit non-zero before copytree when bad > 0. Removable 0. MATERIAL no.

### R10-ci-docs-10 P3 BUG  .github/workflows/determinism-multiseed.yml:14-23
`pull_request: types: [labeled]` with workflow-level concurrency on head_ref and `cancel-in-progress: true`: adding any
other label starts a new run that cancels the running twin games before the job-level `if` is evaluated.
TRACED (GitHub concurrency semantics, not run). Fix: put the label name into the group. Removable 0. MATERIAL yes.

### R10-ci-docs-11 P3 SIMPLIFY  .github/workflows/production-qualification.yml:15,60-124
The `exact-main-admission` job runs on every main push with provider default NO_PRODUCTION_PROVIDER_SELECTED and
asserts admission == FAIL when no command is set, although PRODUCTION_PROVIDER=XMAGE. It produces an always-FAIL record
and a 90-day artifact.
TRACED. Fix: remove the job or align it with config. It lives in a workflow that also carries a required check, so the
`infrastructure` job must not be touched; if the job counts as a gate definition it is Owner-only. Removable ~65.
MATERIAL yes.

### R10-ci-docs-12 P3 DUP  .github/workflows (engine pin and pin-resolve heredoc)
XMAGE_COMMIT is a literal in 4 workflows (external-engine-integration, xmage-full-game-conformance,
xmage-real-4p-smoke, meta-qualification) while pb03, collection-coverage, batching and determinism resolve it at run
time with copied Python heredocs; scripts/docker_resolve_engine_pin.py --format shell already does this
(studio-human-seat uses it). Every repin edits four YAML files.
TRACED. The ratchet test allows the literals on purpose ("YAML env cannot read the manifest"), but a step can.
Fix: one composite action or the script; shrink the ratchet allow list. Removable ~60. MATERIAL yes.

### R10-ci-docs-13 P3 BUG  .devcontainer/devcontainer.json:3
It builds docker/xmage/Dockerfile without build args, but the Dockerfile exits 1 when ENGINE_REPOSITORY,
ENGINE_COMMIT or ENGINE_PROTOCOL_VERSION is missing (no defaults by design). The devcontainer can never build.
TRACED (both files read; no Docker run). Fix: delete .devcontainer (tests test_ws_a1d_docker_pin_authority and
test_phase85_bootstrap_files name it) or pass args. The whole Docker path (docker/, compose, h4 workflow 309 lines,
docker_build_engine.sh, provenance gate) serves no BUILD/PLAY/SIMULATE use; sealed records under qualification/ name
docker/xmage/Dockerfile and the h4 verifier, so removing it is a Lead decision. Removable 22 (devcontainer).
MATERIAL yes.

### R10-ci-docs-14 P3 DOC  docs/engine_setup.md:70,89
Both `ENGINE_START_COMMAND` examples run `java -jar ...jar` without `full-game`, while line 5 of the same file says any
other argument shape starts the historical compatibility bridge, not production.
VERIFIED against engine-bridge Main.java:37-52 (read). Fix: append ` full-game` (check the h4 workflow, which does).
MATERIAL no.

### R10-ci-docs-15 P3 DOC  docs/STUDIO_DECKBUILDER.md (2070 lines)
(a) Never describes bewertungen.html, which is the tier list since register E25; still calls the strength index "the
only lettered scale of the tier list" (line 209) and describes tierliste.html (now the usage-data page) as the tier list.
(b) "Scope ... one commander (Chulane)" although TAM is in BUILD (E14). (c) "Not built: purchase mode" although the TAM
purchase list and the Chulane purchase view (E26) exist. (d) Keeps superseded strength-index versions next to the
current one ("This section supersedes...", tier-cut history), which AGENTS.md section 9 forbids.
TRACED: register E25/E26, shell.js areas, bewertungen.js:78. Fix: rewrite the tier-list part, delete superseded
sections. Removable roughly 400-500. MATERIAL no (yes if > 300 changed lines).

### R10-ci-docs-16 P3 DEAD  docs/DECKBUILDER_TIERLIST_DESIGN.md
423-line pre-implementation design stating "there is no tier system in CPL Studio". Referenced only by prose
(docs/README.md, DECKBUILDER_DATA_1205.md); no code, test or qualification record; no Owner decision record.
VERIFIED: `git grep -l`. Fix: delete with its two links. Removable 423. MATERIAL no.

### R10-ci-docs-17 P3 DOC  docs/CUSTOM_DECKS.md:58
"At pin 043579bb 182 of 195 precons import; 13 decks fail on 31 names" next to "173 precons" on the same page; since
repin v14 all 173 import (docs/PRECON_VALIDATION.md; data/decks/precons holds 173). Misleads the Owner about PLAY.
TRACED. Fix: delete the paragraph or state the current fact. Removable ~5. MATERIAL no.

### R10-ci-docs-18 P3 DOC  docs/CARD_COVERAGE.md:20-45
Tells the reader to run scripts/card_text_drift_report.py, removed in commit 9710a688e (#1318);
docs/card_text_drift/{REPORT.md,report.json} are stale outputs without a generator or reader.
VERIFIED: `git log --diff-filter=D -- scripts/card_text_drift_report.py`; `git grep card_text_drift`.
Fix: delete the section and docs/card_text_drift/. Removable ~25 + 44 KB. MATERIAL no.

### R10-ci-docs-19 P3 DOC  docs/RETENTION_AND_LIFECYCLE_POLICY.md:4-5
Header states `ARCHITECTURE_FREEZE = NOT CLAIMED`, `PRODUCTION_PROVIDER = NOT SELECTED`; AGENTS.md section 1 and
CURRENT_EXECUTION_AUTHORITY.md say CLAIMED / XMAGE. Appendix G still discusses Forge images.
VERIFIED by reading; tests reading the file do not assert the header. Fix: correct the header. MATERIAL yes (policy).

### R10-ci-docs-20 P3 DOC  .claude/skills/CURATION_DECISIONS.md:45-80, COMMANDER_ROUTING.md:30-55
Agent guidance says to "preserve PRODUCTION_PROVIDER = NOT_SELECTED and ARCHITECTURE_FREEZE = NOT_CLAIMED", treats the
Production Repository as waiting for the Freeze, names a Forge engineering environment and "#479 issue contracts".
The active state is the opposite. An agent following it would act on a false policy.
TRACED. Fix: delete "Recommended planning sequence now" and the current-mode paragraphs. Removable ~40. MATERIAL yes.

### R10-ci-docs-21 P3 DOC  stale "open" statements
- docs/STUDIO_OWNER_PC_SETUP.md:231-233: 5/6-seat lock "#1520 still open", "#1521 follows". Both issues are closed, the
  locks are released to 6 (PLAY) / 8 (SIMULATE).
- docs/STUDIO_ABNAHME_PROTOKOLL.md:104-135: measurement commands are "[placeholder from package #1521]" (closed).
- docs/CI_GATES_IMPROVEMENT_PLAN_20261112.md:56,91,110: item 7 "check_fast.sh" listed as open; scripts/check_fast.sh
  exists and AGENTS.md documents it.
- XMAGE_FULL_GAME_CLOSEOUT.md:11: gate pin cfc36f445... (the ws88 inventory calls this file a living contract), against
  the config rule that prose must not restate pins; also names removed Structural/Tactical simulators.
- docs/STUDIO_TARGET_SCOPE.md: self-declared superseded, still says 5-6 seats deferred; move to docs/archive/superseded.
VERIFIED: `gh api .../issues/1520|1521` (closed), launch.py:50-51, ls scripts. Removable ~120. MATERIAL no.

### R10-ci-docs-22 P3 SIMPLIFY  docs/REPO_MAP.md + scripts/generate_repo_map.py
The 1500-token cap drops the whole "Key symbols" section ("297 more files ... omitted") and cuts the studio list, so
the map gives no line ranges it promises. A test fails on every file add or remove, costing each PR a regeneration.
No AGENTS/CLAUDE/.claude use (only README links).
VERIFIED: read the output; `python scripts/generate_repo_map.py --check`. Fix: delete map, script and its tests.
Removable ~250 incl. tests. MATERIAL no.

### R10-ci-docs-23 P3 DEAD  research calculation scripts, raw data and screenshots under docs/
- docs/research/series_statistics_calc.py (467) and docs/research/studio_abschluss_20261118/calc/*.py (177): mentioned
  in prose only; nothing runs them.
- about 8 MB of PNG screenshots under docs/analysis-reports/ and committed raw game logs (e.g. chulane_series_2492
  games.jsonl, result.json), while AGENTS.md section 11 says raw measurement data stays outside.
TRACED: git grep per file name. Exception: studio/paired_series.py:273 cites the chulane report by path (keep the
report text). Fix: delete scripts, screenshots, raw logs; keep reports. Removable 644 script lines + data.
MATERIAL no.

### R10-ci-docs-24 P3 SEC  .claude/settings.json permissions.allow
`mcp__github__merge_pull_request` is allowed without a repository restriction, so a session with the engine fork
attached could merge a PR in moeendres-png/mage without a prompt, although fork changes need the Owner's word
(AGENTS.md section 8). The Bash rule next to it is scoped to the Lab.
TRACED (commit 8f93505f6; no test). Fix: keep only the scoped Bash rule, or ask the Owner. MATERIAL yes (Owner surface).

## Checked and clean
All third-party `uses:` are SHA-pinned; no `${{ github.event.* }}`, head_ref or inputs expression is pasted into a run
script; no unsafe interpolation found. ruff hook, session-start hook, team.py, gh_ops.py, .claude/agents, .gitleaks.toml,
pyproject dependencies, MANIFEST.in, vendor/README.md and the two .cmd starters: no finding. No local home paths with
personal names in docs, .github or .claude. `classify_docs.py --check/--links` pass.
Erratum contract generators (10 files, 6480 lines) stay: tests execute them and they assert their predecessor contract.

## Addendum to 23
- docs/analysis-reports/evidence/lookahead_2036_20261130/recon_2036_diagnose_s1_game.py hard-codes a local Windows drive
  path (`S:\...`), against AGENTS.md section 12, and can run only on that machine. The spike script beside it names a
  `scripts/spike_s1_lookahead.py` that does not exist. scripts/diagnostics/recon_2036_evidence.py names both files,
  so check it before deleting.
- docs/provider_readiness_packet_20261007/ (504 KB) is kept only by a test that pins its own bytes
  (tests/qualification/test_retired_provider_readiness_packet.py). Delete candidate; Lead decision.

## NOT_READ (not read line by line)
- 10 docs/*/generate_contract_*.py (6480 lines): guards, write paths and callers checked, bodies not read.
- spike_s1_lookahead_at_1180.py and series_statistics_calc.py: head only. calc.py: first part.
- post_patch_validation.py: function index, execution and cleanup paths only (vendored, byte-pinned).
- pre_freeze_completion WORKSTREAM_STATE.yaml: first 60 lines.
- STUDIO_DECKBUILDER.md: about half (lines 136-195, 260-542, 600-686, 730-1949 not read).
- DECKBUILDER_TIERLIST_DESIGN.md after line 60; both OWNER_DECISIONS_STUDIO registers (searched, not read);
  tails of STATE_EXPORT_FORMAT, RETENTION, B4F, WS_A1D, EVIDENCE_INDEX, PRECON_VALIDATION.
- Vendored .claude/skills/*/SKILL.md texts and references.
