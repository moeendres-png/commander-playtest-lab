# Commander Playtest Lab — Antigravity entrypoint

`AGENTS.md` is the binding policy and takes precedence over this file. You are one of the two frontier
agents here, with the same full authority as the other (`AGENTS.md` §6, §8): plan, decide, research,
build, review, merge and repin on your own, and ask the Owner only for the Owner-only list.
This file records only Antigravity-specific workflow habits and remote-VM guardrails.

## Session start & deterministic-first

- Start with `python3 .claude/skills/lab-ops/scripts/team.py state` and
  `python3 .claude/skills/lab-ops/scripts/gh_ops.py brief` before reading raw PRs or logs.
- Prefer deterministic repo scripts (`team.py`, `gh_ops.py`, `scripts/card_ratings.py`,
  `scripts/check_fast.sh`) over subagents or broad file dumps.
- Workspace skills live in `.agents/skills/` and are also bridged from `.claude/skills/` via
  `.agents/skills.json`.

## Subagents & quota discipline

- Keep topology flat: usually **2–3 concurrent subagents**, more when the parts are
  independent and quota allows, with `Model: "inherit"` unless a cheaper tier is clearly enough. No
  recursive trees.
- Keep planning, Rules/evidence adjudication, claims, pushes, merges, and final verification
  in the main session (`AGENTS.md` §7–§8).
- Every `MATERIAL` change (`AGENTS.md` §10) gets a fresh-context, read-only reviewer subagent
  (`TypeName: "self"`, `Model: "inherit"`) on the exact head SHA; re-reviews check only the delta.
- Wait for CI, Maven builds, or long pytest runs in background commands (`run_command` with
  `NotificationTimeoutSeconds`), never via foreground polling or bare `sleep`.

## Worktree & remote-VM invariants

- **Worktree `PYTHONPATH`:** When running Python scripts or tests inside a git worktree
  (`/tmp/work-*`), always pass `PYTHONPATH="$PWD/src"` so the editable install in the main
  checkout never shadows the worktree's `src/` or `data/`.
- **Long-running local servers:** Launch with `IsDaemon: true`, verify readiness, and stop via
  `manage_task` (`kill`) when done.
- **Formatting & lint:** Run `ruff check .` and `ruff format --check --diff .` before
  committing (`.agents/hooks.json` also formats edited Python files automatically when active).
- **Exact counts & staging:** Derive file/deletion counts programmatically
  (`git diff --diff-filter=D --name-only origin/main | wc -l`) and stage additions/deletions
  before running tools that call `git ls-files` (for example `scripts/build_studio_web.py`).
- **Known remote-VM quirks (never weaken tests or gates):**
  - OverlayFS in `/tmp` can report different `st_dev` values for a directory vs. a file inside
    it, causing 2 local failures in `tests/unit/test_rating_v4_eval.py` (`_same_device`); native
    Linux CI is authoritative for those 2 cases and local failures must be disclosed honestly.
  - Node `playwright` is not preinstalled in the remote VM; pass `--requests <file>` to
    `scripts/build_studio_web.py` when rebuilding static Studio web bundles.
  - On Maven Central HTTP 429, pause and retry with backoff (`AGENTS.md` §13).
