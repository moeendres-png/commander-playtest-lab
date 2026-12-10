---
name: piv-review-pr
description: Full pull-request review — fetch the PR, run the project's validation, review the diff with fresh eyes (dispatching the code-reviewer agent), categorize issues by severity, post the review to GitHub (approve / request-changes / comment), and save a report. Use after piv-create-pr for independent, exact-head review evidence before protected integration.
argument-hint: "<pr-number | pr-url | branch> [--approve | --request-changes]"
---

# Review PR: Independent Exact-Head Evidence

**Input**: $ARGUMENTS

The point of this skill is **fresh eyes**: it reviews the PR in a clean context — *not* the context that wrote
the code — and can hand the deep analysis to the **`code-reviewer` agent**, which is the whole reason the review
catches what the author's own context rationalizes away. Record the verdict on the reviewed head, then return
it to the owning session. An Owner decision is required only where repo policy or the active contract requires it.

## Phase 1 — Fetch the PR

Resolve the input to a PR number (a number, a URL, or a branch via
`gh pr list --head <branch> --json number -q '.[0].number'`). Capture the full source lock first:

```bash
gh pr view {N} --json number,title,body,author,headRefName,headRefOid,baseRefName,baseRefOid,state,isDraft,additions,deletions,changedFiles,files
```

Before checkout, stop on `MERGED` or `CLOSED`. An open draft (`isDraft: true`) may receive scoped findings,
not a formal GitHub approval. Use an isolated review checkout, never another writer's worktree. Read the diff and
check out the captured candidate under that workstream's Git rules; compare `git rev-parse HEAD` to the captured
`headRefOid` and verify the captured target before attributing any tests or review verdict. If either moved,
re-establish the source lock, do not use evidence from the wrong revision.

## Phase 2 — Load the context (so you review against the right bar)

- **`AGENTS.md`**, the active workstream contract, and relevant `CLAUDE.md` / `.claude/references/` guidance are the review rubric.
- **The implementation report** (if `piv-implement` wrote one — `.claude/reports/*{branch}*`) + its plan: read the
  **documented deviations**. Judge each deviation against the acceptance criteria and applicable authority; recording it
  is not permission for a broken invariant. (No report? Review normally and note its absence.)
- The PR's own intent (title/body): what problem it claims to solve.

## Phase 3 — Run validation

Run the project's real suite (the **`piv-validate`** skill, or the plan's validation commands) — tests, type-check,
lint, build. Capture pass/fail + counts. A red suite is a finding in itself.

## Phase 4 — Review the diff (dispatch the code-reviewer agent)

Hand the deep pass to a **`code-reviewer` subagent** if the project has one (`.claude/agents/code-reviewer.md`); otherwise review in this session, in a clean context — it reviews against the
project's standards and reports **high-confidence issues only**. Read every changed file *in full* (not just the
diff) for context. Cover: correctness · type safety · pattern/standards compliance · security · performance ·
tests present · maintainability.

**Categorize every issue by severity:**

| Severity | Meaning |
|----------|---------|
| **Critical** | Blocking — security, data loss, crashes |
| **High** | Should fix before merge — type-safety holes, missing error handling, logic errors |
| **Medium** | Pattern inconsistencies, missing edge cases, *undocumented* deviations |
| **Low** | Suggestions, minor polish |

Acknowledge what's done well, too — review is constructive, not just a defect list.

## Phase 5 — Decide

- **Approve** — no critical/high issues, validation passes, matches intent.
- **Request changes** — high issues, or fixable validation failures, or undocumented pattern violations.
- **Block** (request-changes, strongly) — critical security/data issues, or wrong fundamental approach.
- A requested review flag does not override a blocking finding, an unverified applicable gate, or stale evidence. Record the verdict and the exact reviewed head SHA on the PR.

## Phase 6 — Post to GitHub + save the report

Write the report to `.claude/code-reviews/pr-{N}-review.md` (summary · issues by severity with `file:line` + fix ·
validation table · what's good · recommendation). Before posting a verdict, re-read `headRefOid`, `baseRefOid`, `state` and `isDraft`.
Do not publish an approval for a moved head, newly unverified target or closed/draft PR. Post only through the authorized review/comment path:

```bash
# approve
gh pr review {N} --approve --body-file .claude/code-reviews/pr-{N}-review.md
# request changes
gh pr review {N} --request-changes --body-file .claude/code-reviews/pr-{N}-review.md
# or just comment (draft PRs / advisory)
gh pr comment {N} --body-file .claude/code-reviews/pr-{N}-review.md
```

## Output + hand off

Print: PR number/URL · issue counts by severity · validation results · the recommendation. Then hand off:
**Return the exact-head review to the owning session.** It rechecks current head, target, applicable CI and open threads, and follows [AGENTS.md](../../../AGENTS.md) and the active workstream for normal integration. If review finds a blocker, use **`piv-fix-review-findings`** and verify the resulting head before merge.

## Notes

- **Fresh eyes is the whole point** — run this in a clean context (or let the `code-reviewer` agent be the clean
  context). Don't review with the session that wrote the code; it rationalizes instead of scrutinizing.
- Fresh-Eye is independent evidence, not permission to merge. Required Owner decisions, applicable gates and protected integration remain separate. Use [Lab Ops](../lab-ops/SKILL.md) to verify exact-head CI and downstream integrity evidence.
