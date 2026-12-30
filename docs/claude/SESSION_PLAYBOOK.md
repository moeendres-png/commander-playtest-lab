# Claude session playbook (Commander Playtest Lab)

Operational know-how for a fresh Claude Code session working on this repository and its
engine fork (`moeendres-png/mage`; Forge was removed on 2026-10-13). It is tooling guidance only:
`AGENTS.md` stays the policy source, and current lane state lives in the GitHub issues, never here.
What was learned about engine, pilots, measuring, ratings and the Studio is in `docs/knowledge/`.
Moving the engine pin has its own procedure: `docs/claude/REPIN_RUNBOOK.md`.

## First ten minutes

1. Read `AGENTS.md` and `CLAUDE.md`, then run `python3 .claude/skills/lab-ops/scripts/team.py state`
   (live claims, shared board, engine pin). Open the board entries and the `docs/knowledge/` page of
   your topic, and the newest comments of your issue; the newest comment wins over older text.
2. Run `python3 .claude/skills/lab-ops/scripts/gh_ops.py brief` for the one-screen state
   (open PRs, PB-03, newest sealed epoch).
3. The SessionStart hook has built `~/.cache/commander-lab-venv` (CI's hash-pinned lock plus an
   editable install) and put it first on `PATH`.
   - The hook runs only when this repository is the session's root folder. If it did not run, build one by hand:
     `python3 -m venv <dir> && <dir>/bin/pip install --require-hashes -r requirements/lock.txt`
     (1 to 2 minutes), then call `<dir>/bin/python -m pytest …`. A bare `pytest` on `PATH` can
     belong to another interpreter.
   - In a git worktree, run tests with `PYTHONPATH=$PWD/src` so the worktree's sources win.
   - Delete `src/*.egg-info` if an editable install recreates it. The PB-03 trigger-completeness
     tests count it as an unlisted input.
4. Load the `lab-ops` skill before touching GitHub or CI. Its scripts answer in one line what raw
   API dumps answer in 10k tokens.

## GitHub from a Claude Code session

- **GraphQL is unavailable.** `gh pr view/checks` fail; use REST (`gh api repos/...`) or the
  MCP GitHub tools.
- **Review threads, auto-merge and draft state** go through the CCR routes:
  - `repos/{o}/{r}/pulls/{n}/ccr/review_threads`;
  - `…/ccr/comments/{id}/resolve`;
  - `…/ccr/auto_merge`.
- **Comments:** post them with the MCP `add_issue_comment` tool. Raw curl POSTs return 415.
- **Secrets cannot be set from a session.** The Actions secrets API returns 403 through the
  proxy. Ask the Owner to set them in the repository settings, and never echo a secret into a
  file, commit or comment.
- **Merging your own PR may be refused by the auto-mode classifier.** If the auto-mode classifier refuses the merge, ask the Owner to merge or to enable auto-merge, and don't route around the refusal.
- **Duplicate check runs.** A re-triggered or cancelled run leaves a duplicate of the same check.
  `gh_ops.py status` reports one decisive verdict per check name; a raw check list can show
  false red.
- **CI-02.** `ci-definition-integrity-shadow` is green with a warning and a report when a PR needs
  a reviewer's look at its test or gate definitions: comment once per PR. Red means a violation, an
  unclear result or a superseded head: investigate it. Never weaken it.
- **Codex review** is often out of quota. Without an external review, run the `reviewer` agent
  (Opus `high`, fresh context) before pushing qualification or security code.

## Evidence work

- **Real-engine rows:** `lab-ops/scripts/real_rows.py`.
- **PB-03 packets:** `lab-ops/scripts/pb03_packet.py RUN_ID OUT`.
- **Sealing an epoch:** use `lab-ops/scripts/seal.py RUN_ID [--replace OLD]` on a fresh branch
  from main. It runs the broad secret scan before any push. The required `security` check scans
  every tracked file, so a packet that trips it would turn main red.
  - Fix the producer at its source; never add exclusions for evidence values.
  - Example: #550 renamed `keyed_digest` to `hmac_sha256` after gitleaks flagged 88 digests.
- **PB-03 dispatch:** PB-03 has no push trigger. Dispatch `pb03-runtime-qualification.yml` on
  `main` and wait with `gh_ops.py run RUN_ID` in the background (the two repin v12 runs took
  32 and 21 minutes). A `workflow_dispatch` run does not wake a session by itself; a subscribed
  pull request does.
- **Non-claims:** UNKNOWN is never PASS, LOCAL_OBSERVED is never credit.
- **Current status:** ARCHITECTURE_FREEZE = CLAIMED (2026-10-10, Owner-signed),
  PRODUCTION_PROVIDER = XMAGE; the machine-readable status is config/rules_engines.json
  (architecture_freeze, provider_decision) and AGENTS.md section 1.

## Container and tooling pitfalls

- **Commit before running tests.** Tests that build a wheel from the commit
  (`tests/unit/test_packaging_smoke.py`) fail with `wheel_file_differs_from_source` on
  uncommitted edits.
- **`artifacts/` is tracked.** Delete only `artifacts/security/` (output of
  `scripts/run_broad_secret_scan.py`), never the whole directory; `git checkout -- artifacts`
  restores a mistake. Remove `pytest-shard-*.log` from the repository root before committing.
- **Very long lines.** `config/rules_engines.json` has lines of more than 12 000 characters
  (the `known_stale_pointers` paragraph). Never grep it broadly: read or replace keys with
  Python, and anchor a replacement on the last occurrence (`rindex`), because paragraph
  anchors repeat. Large MCP results (job logs) arrive as a file; query it with Python.
- **`gh auth status` can report an invalid token** while the lab-ops scripts (`gh_ops.py`,
  `seal.py`, `pb03_packet.py`) work through the agent proxy. Trust the scripts. MCP servers
  disconnect now and then and come back; reload the tools afterwards.
- **Waiting.** No foreground `sleep`. Start long jobs in the background with a marker file
  and wait on the marker. A container restart kills background jobs; files under the scratch
  directory and the shared project folder survive, so long measurements run in parts with
  result files.
- **Measuring.** Compare speed only interleaved (ABBA, cold first run not counted), prefer CPU
  time to wall time, and keep a long sweep in a fixed worktree (see the repin runbook).
  `scripts/determinism_probe.py locate` stops at the first deviating run, so "two hashes" is
  not a frequency.

## Engine fork (Mage C12)

- **JDK version for local runs.** The trusted-qualification containment is a SecurityManager.
  - JDK 18+ refuses it unless `-Djava.security.manager=allow` is passed, and CI pins Java 17.
  - For local selftests, download Temurin 17 (api.adoptium.net), stage it root-owned under
    `/var/lib/c12-controls/jdk`, and run the selftest as the workflow does:
    `--sandbox-user c12cand`, root-owned JDK and Maven first on `PATH`.
  - `--smoke-honest` runs CTRL-01 in minutes.
- **Containment changes are security changes.**
  - An explicitly launched Claude Opus 5.5 session with the Owner delegation in `AGENTS.md` §8
    may decide containment-rule changes itself, recording the justification and negative controls.
    Without that delegation, a new direct Owner statement is required. The auto-mode classifier
    remains a real boundary and is never evaded.
  - Prove every admission with negative probes that fail without the containment.
  - Get a fresh-context adversarial review before the change is acted on.
- **Unfinished security work is never pushed onto a PR branch.** Park it on a `handoff/*-wip-*`
  branch and say so in the lane issue.
- **Agents and rate limits.** Subagents can be cut off by the session rate limit. Check their
  worktrees for uncommitted work before reusing or reporting it.

## Working efficiently without losing quality

Use this decision order for each new unit of work:

1. **Deterministic first.** Prefer `lab-ops`, focused grep/git queries, packet readers and exact
   test commands when they can answer the question without model judgement.
2. **Execution → the selected worker.** Implementation, bugfixes, debugging, CI repair, test/fix
   loops, qualification execution, evidence production, deterministic tooling, multi-file
   refactors and long Mage/Lab campaigns go to the worker the Owner selected for the session.
3. **No automatic fallback.** A session never switches its model on failure or quota (the other agent may
   take over the work, `AGENTS.md` §6), and do not add one without a new
   direct Owner instruction.
4. **Helpers by tier** (table and rules in `CLAUDE.md`, "Models and helpers"): `scout` (Haiku
   `low`) for lookups and log digestion, `ci-triage` (Sonnet `medium`) for one red check,
   `builder` (Sonnet `high`) for one bounded change from a complete brief, built-in `Explore`
   for a broad read-only search when grep is not enough.
5. **Opus judgement.** Planning, Rules/CR, evidence/qualification promotion, architecture,
   security/containment, cross-WS arbitration and merge decisions stay in the main session.
   `reviewer` (Opus `high`, fresh context) does every review a MATERIAL change needs.

Claude helper topology stays flat: no project helper has the `Agent` tool, and all except
`builder` are read-only. In a Claude session, `builder` is the selected worker of item 2 unless
the Owner names another.
Do not create agent teams or nested subagent trees for routine work.

**Consume delegation, do not duplicate it.** Read the compact worker report first. Re-open raw
logs/diffs/evidence only when the report is contradictory or insufficient, an authority decision
depends on the raw material, an unusual security/qualification claim needs checking, or the
contract explicitly requires independent verification.

**Dispatch packets are deltas.** Fill the task skeleton with source lock, ownership/scope,
dependencies/hard gates, required evidence, stop conditions, expected handoff and exact next
action. Global policy already in the repository is not copied into an essay. Once dispatched,
let the worker run to Semantic Completion; intervene only for a real authority/ownership gate,
canonical-state change, incomplete packet or unrecoverable/non-resumable termination.

- Every agent report ≤40 lines; every routine user status message ≤8 lines.
- Long jobs (Java suites, PB-03, CI waits, selftests) run in the background. Use
  `run_in_background` or `gh_ops.py wait`; never foreground-poll with bare `sleep`.
- Test narrow while iterating, then run the full required suite once before the push.
- When a lane/workstream changes materially, push, update the claim and prefer a
  fresh Claude session rather than compacting unrelated completed work into a giant context.
- One worktree per branch. Commit WIP before switching. No force push, history rewrite or push
  to `main`/`master`.
- End every material session with a lane checkpoint: exact heads, item state, blockers and exact
  next action.

`omitClaudeMd: true` is deliberately limited to the mechanical `scout` and bounded `ci-triage`
helpers; `builder` and `reviewer` retain project context. Do not set an explicit
subagent cache TTL until a representative benchmark shows a benefit.
