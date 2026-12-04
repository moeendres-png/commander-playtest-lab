---
name: lab-audit
description: Audit a whole area of Commander Playtest Lab (a package, the bridge, the Studio, the qualification tooling, or the repo) and return a ranked list of what to fix first. Maps entry points, data flow and expected load before judging. Use when asked for an audit, a health check or "what is the weakest part"; it finds and ranks, it does not fix.
argument-hint: "[path or area, default: whole repo]"
---

# Lab audit

`AGENTS.md` is binding. An audit is evidence about the code at one commit; it is not a
qualification, decides no gate and changes no code. Record the commit SHA you audited.

## Method

1. **Map first.** Before any judgement, write down: entry points (CLI, web routes, workflows,
   scripts), the data flow from input to stored result, who holds each principal's hidden
   information, and the expected load (games per series, decisions per game, seats up to 8,
   store size). Use `grep`, `ast-grep` and the repository's own docs; read `docs/README.md` and the
   charter only as far as the area needs.
2. **Check the same things a review checks** (`lab-review`), over the area instead of a diff:
   rule authority, hidden information, false credit (UNKNOWN or NOT_RUN reported as PASS),
   fabricated or defaulted options, fail-open paths, unbounded loops, missing or wrong-reason
   tests, dead code nothing machine-reads (`AGENTS.md` section 9, cleanups), slow paths in
   per-decision loops, stale docs that say something now false.
3. **Verify before you rank.** Reproduce each candidate finding with a command or a small test, or
   mark it `UNKNOWN`. Look for contradicting evidence before you call something a defect.
4. **Rank by cost of being wrong**: first anything that can give a wrong rule outcome, leak hidden
   information or turn a failure into PASS; then wrong results that look right; then slowness and
   maintenance cost.

## Report

At most 60 lines. Results other agents need go to GitHub at once, whatever their length
(`AGENTS.md` section 11): a short issue or PR comment, with a longer report as a file under
`docs/analysis-reports/` (file name without a model name) on a branch or PR that the comment links.

1. **Scope and commit**, the map (entry points, flow, load) in 8 lines or fewer.
2. **Must fix**, **Should fix**, **Nice to have**: each item with `path:line`, the failing
   scenario, evidence class (`DIRECTLY_VERIFIED`, `CODE_DERIVED`, `UNKNOWN`), the smallest fix and
   what happens if it is left.
3. **Not checked** (so nothing reads as covered), and **Fix first**: the one item to start with.
4. A verdict line: `HEALTHY`, `NEEDS_WORK` or `BLOCKING_ISSUES`, with the count per class.

Out-of-scope findings are recorded, never silently fixed. Open a tracked issue only when the
Owner or the workstream asks for one.
