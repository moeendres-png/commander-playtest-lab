---
name: lab-ops
description: Token- and time-efficient operations for Commander Playtest Lab sessions — one-line PR/CI status and open review threads, failing-job log extraction, CI/workflow waiting, PB-03 packet download and AF00-AF11 summary, and real-engine row runs (mid-game, cardinality, scripted pregame, AF04) without ad-hoc scripts. Use whenever you check PRs or CI, wait on checks, diagnose a red job, read a PB-03 run, or validate rows against the real XMage engine.
---

# Lab ops

Run the bundled helpers from the Lab worktree root. Compact status and log commands
are read-only. Requests to rerun CI change GitHub state; packet and engine commands
can write locally. Use only the command authorized by the active workstream.

| Need | Command |
|---|---|
| Shared state: live claims, board (ideas, plans, references, research, results, lessons), engine pin | `python3 .claude/skills/lab-ops/scripts/team.py state` |
| Take, pause or release a claim; refuses a held issue or file | `python3 .claude/skills/lab-ops/scripts/team.py claim LANE --issues 1,2 --branch B --surface a.py,dir/` · `pause LANE` · `release LANE` |
| Share with every agent and account; read, filter, finish entries | `python3 .claude/skills/lab-ops/scripts/team.py share KIND --topic T --title TEXT` · `board --topic T` · `show ID` · `mark ID done` |
| One screen (≤25 lines): open PRs in Lab/mage, PB-03 runs, newest sealed epoch | `python3 .claude/skills/lab-ops/scripts/gh_ops.py brief` |
| PR head, merge state, red/pending checks, open threads | `python3 .claude/skills/lab-ops/scripts/gh_ops.py status 544 537` |
| Every open PR in Lab and mage, one line each | `python3 .claude/skills/lab-ops/scripts/gh_ops.py queue` |
| Unresolved review threads (comment id to reply to) | `python3 .claude/skills/lab-ops/scripts/gh_ops.py threads 544` |
| Why a job is red (failure lines with context) | `python3 .claude/skills/lab-ops/scripts/gh_ops.py errors JOB_ID` |
| List retry candidates without changing CI; verify actual job reason and scope | `python3 .claude/skills/lab-ops/scripts/gh_ops.py rerun-cancelled --dry-run 559 552` |
| Wait for CI on PRs / for one workflow run | `python3 .claude/skills/lab-ops/scripts/gh_ops.py wait 544` · `python3 .claude/skills/lab-ops/scripts/gh_ops.py run RUN_ID` (background) |
| PB-03 packet: identity, sha256 check, AF00-AF11 per candidate | `python3 .claude/skills/lab-ops/scripts/pb03_packet.py RUN_ID OUT [--into .]` |
| Seal an epoch only with the required Owner authorization and seal contract | `python3 .claude/skills/lab-ops/scripts/seal.py RUN_ID [--replace OLD_EPOCH]` on a fresh branch from main |
| Real-engine rows | `python3 .claude/skills/lab-ops/scripts/real_rows.py build` then `midgame FIX…`, `cardinality CAND`, `pregame CAND`, `af04 CAND PKG` |

`gh_ops.py` uses `gh api`: REST plus the CCR thread route
`repos/{o}/{r}/pulls/{n}/ccr/review_threads` where available. If this route or `gh`
is unavailable, use your session's supported GitHub connector for readback. Missing
review-thread evidence is not evidence that there are no unresolved threads.
A cancelled duplicate with no steps, annotated `not acquired by Runner`, differs
from a failing job. Treat the helper's dry-run list only as a shortlist; it matches
broader cancellation text as well. Without `--dry-run` the helper requests a
run-level failed-jobs rerun, not a retry of just the listed job. Before any authorized
retry, verify cause and scope separately; prefer a verified job-specific retry when
only one job is in scope. Never retry a reproducible failure to obtain green CI or
change branch protection, rulesets or a required check.

## Exact-head PR checks

Use `status`/`wait` for a compact first pass, not as sole merge evidence. Read the
current PR head and current target, then inspect the applicable exact-head jobs.
Keep a configured skip distinct from a workflow that did not start or had no jobs.
When there are duplicates, verify which attempt applies; do not promote a cancelled
or pending attempt to PASS, or use a green job from another head.

For PRs to `main`, the PR Integrity Signal starts the Tree Integrity and CI Definition
Integrity Shadow validators via `workflow_run`. Look for the downstream jobs from
the latest applicable signal, not only check runs attached to the candidate commit:
the workflow run can be attached to a default-branch SHA. In each relevant job's
evidence verify the bound `PR_NUMBER` and `CANDIDATE_SHA` against the live PR; an
unbound, missing or jobless result is not a pass. Use the job links in the handoff.

Tree Integrity must pass. Shadow is an advisory reviewer aid: it can pass, report
`GATE_DEFINITION_CHANGED_REVIEW_REQUIRED`, or report a real failure/unknown.
Review-required is a green job with a `Review required` warning and an attached
report, shown in the workflow run and not on the PR's check list; it is never a
PASS, so read `overall_classification`. Inspect the exact reasons
and invariant results; do not carry a previous disposition to a different head or
PR, and never treat a genuine failure or unknown as a routine test-change notice.
Apply the active review and authorization rules; do not edit the tests or the gate
to hide a result. See [CI trigger and gate definitions](../../../docs/CI_WHICH_CHECK_RUNS_WHEN.md)
and [repo rules](../../../AGENTS.md).

## Local test environment

A fresh container has no project venv. Create one outside the worktree and point
it at the worktree under test:

```
uv venv -q -p 3.12 "$SCRATCH/venv" && VIRTUAL_ENV="$SCRATCH/venv" uv pip install -q -e ".[dev]"
PYTHONPATH="$PWD/src" "$SCRATCH/venv/bin/python" -m pytest -q -p no:cacheprovider tests/qualification
```

`PYTHONPATH` keeps another worktree's editable install from shadowing this one. The
same applies to `scripts/build_studio_web.py` and `scripts/card_ratings.py` in worktrees;
after building a web bundle, verify `web.json["commit"]` plus `updated` and `counts`
in the pre-baked `/api/ratings/...` answer referenced by `web.json["answers"]`
match the intended commit before packing or uploading. The
editable install can leave generated `src/*.egg-info` in the worktree; use an isolated
owned worktree or the prepared test environment for source-clean checks. Keep generated
security reports out of commits; `seal.py` can keep its own report in scratch. Do not
clean files you did not create.

## Working efficiently without losing evidence quality

The output of each command decides the next step, so read it all; just don't pull more into context than that decision needs.

- **One screen first.** `gh_ops.py brief` covers open PRs, PB-03 and the newest epoch before any `status` call; a fresh session starts with `team.py state`.
- **Status over dumps.** Prefer `gh_ops.py status` / `threads` / `errors` to the MCP `get_check_runs`, `get_review_comments` and `get_job_logs` calls. Those return 5–15k tokens where one line answers the question. Use MCP for writes: replies, resolves, merges, PRs.
- **Wait in the background.** Run `gh_ops.py wait` / `run` or long suites with `run_in_background`, then continue other work. Never poll in the foreground and never use bare `sleep`.
- **Test narrow first, then wide, once.**
  - While iterating: the changed module's tests and `ruff`/`mypy` on the changed files.
  - Before the push: the full `tests/qualification` suite once, and `tests/unit` when `src/` changed.
  - XMage bridge suites (about 25 min): once per Java change, in the background.
- **Real engines only where the change reaches.** Re-run the affected rows with `real_rows.py`, not the whole 60-minute mid-game regression. A row change still needs its local real-producer run plus wrong-reason controls (AGENTS.md); `real_rows.py` makes that one command.
- **Read narrowly.**
  - `grep -n` the symbol, then read a `sed -n A,Bp` window. Do not re-read a file you just edited.
  - Summarize big JSON with a short `python3 -c` filter instead of printing it.
- **Batch independent calls in one message.** This covers status checks across PRs, replies plus resolves, and reads of unrelated files.
- **Delegate mechanical sweeps.** A broad search over many files or logs goes to a subagent that returns the conclusion, not the file dumps: `scout` for logs, evidence JSON and lookups, `ci-triage` for a red check, `Explore` for code location. Helper model and effort are pinned per agent frontmatter (`scout` Haiku `low`, `ci-triage` Sonnet `medium`, `builder` Sonnet `high`, `reviewer` Opus `high`; table in `CLAUDE.md`). Judgement, evidence adjudication and CR reasoning stay in the main session.
- **Keep the stack moving.**
  - After a base PR merges, inspect dependency drift per owned head. Retarget or merge the current base into that branch only when its workstream authorizes it; do not update another writer's branch. Reverify exact head, target and applicable gates.
  - Regenerate hash manifests with `scripts/regenerate_hash_manifests.py`; never resolve `WS17_SHA256SUMS` by hand.
  - Unit tests run on a dirty tree; `tests/unit/test_packaging_smoke.py` compares the wheel with the committed source, so commit `src` edits before it.
- **Never trade evidence for speed.** UNKNOWN ≠ PASS, LOCAL_OBSERVED is not credit, and no option or default is fabricated. A shortcut that skips a gate the policy requires is not an efficiency.
