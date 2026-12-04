---
name: lab-review
description: Review a diff (uncommitted, staged, a branch or a PR) the way the person who gets paged when it breaks would, for Commander Playtest Lab. Reads the code around the change, not only the hunks, and states per finding what goes wrong, the fix and the cost of leaving it. Use for a quick pre-commit or pre-merge pass; the fresh-context MATERIAL review of AGENTS.md section 10 still runs on the `reviewer` helper.
argument-hint: "[uncommitted|staged|branch|PR number or link]"
---

# Lab review

`AGENTS.md` is binding. This skill is a review method, not an authority: it never replaces the
fresh-context review of a MATERIAL change (`reviewer` helper, `AGENTS.md` section 10) and it
decides no gate.

## Scope

Default `uncommitted`. `staged` is the index, `branch` is `git diff origin/main...HEAD`, a PR
number or link is the exact head SHA of that PR (read it with `gh api`, REST only). State the
base and head SHA you reviewed at the top of the report.

## Method

1. `git diff --stat`, then every touched hunk. Then read the code the change touches: callers
   (`grep` for them before judging a changed signature or behaviour), the function around the
   hunk, and the test that is supposed to pin it. A diff alone hides most breakage.
2. For each changed behaviour, build the concrete input that breaks it. No concrete input, no
   finding.
3. Check the repository rules that diffs break most often:
   - XMage decides every rule; Python and pilots never reconstruct legality (`AGENTS.md` section 2).
   - Hidden information stays with its principal in observations, logs and errors (section 5).
   - UNKNOWN is not PASS, NOT_RUN is not PASS, LOCAL_OBSERVED is not CI credit (section 4).
   - No test or gate is skipped, weakened or deleted to get green; every new acceptance path has a
     test that fails without the change.
   - Simulation results never feed the tier list; initials only for personal names in repo data;
     counts carry their denominator.
   - Risky code without a test, a new fallback or default on a production-reachable path, a loop
     without a bound, an unbounded read of external data.
   - Slow paths: new work inside a per-decision or per-card loop, repeated I/O, repeated subprocess
     starts.
   - What can be cut: code, options or flags nothing reads (`AGENTS.md` section 9: reuse before new).
4. Run the focused tests of the touched files yourself and report each command with its counts.
   A test you did not run is `NOT_RUN`.

## Report

Findings first, most important first, at most 40 lines. Each finding has:

- severity: **P1** blocks, **P2** should fix, **P3** note;
- `path:line`;
- **What it does** and **what goes wrong** (the concrete input and the wrong result);
- **Fix** (smallest change);
- **If left**: what happens in play, in a qualification run or for a later reader.

End with one verdict line: `PASS`, `PASS_WITH_NOTES` or `FAIL`, the head SHA, the commands run,
and what you did not check. Drop every claim you cannot substantiate. Do not push, merge, comment
or edit anything; a re-review after fixes checks only the delta.
