---
name: lab-lean
description: Smallest-complete-change mode for Commander Playtest Lab. Solve the whole task with the least new code, reuse before new, name what was skipped. Use on a coding task when the Owner asks for lean, minimal, simplest or YAGNI work, or complains about bloat. Subordinate to AGENTS.md; it never cuts rules, evidence, tests or fail-closed behaviour.
argument-hint: "[lite|full|ultra|off]"
---

# Lab lean

`AGENTS.md` is binding and wins over this skill. Lean means a small **solution**, never a smaller
**change than the task needs**: every caller, test, fixture and doc the change breaks is part of
the change. This is the working style of `AGENTS.md` section 9 (reuse > extract > wrap > port >
new) made explicit. It applies for the session once invoked, until the Owner says `off`
(`/lab-lean off`, "normal mode"). It is off by default.

## Before you write

1. Read the task and the code it touches. Find every place the change reaches: callers
   (`grep`/`ast-grep`), tests, fixtures, config, exports, generated docs and hash manifests (`WS17_SHA256SUMS` only as `AGENTS.md` section 10 allows; sealed
   records never).
2. Name what it could break: stored data (Studio store migrations), callers that stop working,
   evidence or qualification records that name the file by path (never rewritten).
3. This breakage check is scope. Extra features are not.

## The smallest complete change

Take the first option that fully works:

1. **Does it need to exist?** Skip unrequested features, options and flexibility and name them in
   one line. A vague request gets the smallest version that does the core job.
2. **Already in the repo?** Use the existing helper, module or pattern the way its neighbours do.
3. **Pinned engine or standard library?** Use it. XMage and its tests/APIs come first for anything a
   rule touches; Python never re-implements a rule.
4. **Installed dependency?** Use it. A new dependency is never added for a few lines
   (`pyproject.toml` and `requirements/lock.txt` change only with their digests and a review, `AGENTS.md` section 10).
5. **One line a reader gets at a glance?** Write the one line. Otherwise the minimum code that
   works, and nothing "for later": no wrapper, option, config, type conversion or abstraction
   without a second user today.

Deletion beats addition, within the `AGENTS.md` section 9 cleanup rules (an Owner-decision document
is archived, a test is deleted only when its subject is gone); code that is moved or merged keeps its validation and error handling;
between options of equal size take the one correct on edge cases. A bug fix greps every caller of
the touched function first and fixes the root cause once in shared code. Comments say only the
why the code cannot show. A deliberate limit gets one line: `shortcut: <the limit>, <when to
upgrade>`.

## Never cut (these are not laziness candidates)

Rules authority (section 2), hidden-information scoping (5), fail-closed paths and validation at
trust boundaries, error handling that prevents data loss, evidence semantics (UNKNOWN/NOT_RUN are
never PASS, 4), determinism and seed authority, security and privacy rules (12), accessibility of
the Studio UI, and anything the Owner asked for. New non-trivial logic (a branch, loop, parser, a
rule-adjacent mapping, a new script) leaves a test that fails without it; a trivial change needs
none. A test, gate or check is never skipped, weakened or deleted to be smaller.

## Levels

- **lite**: build what was asked; name the smaller option in one line and let the Owner pick.
- **full** (default): the rules above.
- **ultra**: also question the request before building; push back on any part the stated need does
  not justify. Build the undisputed part and leave the disputed part until the Owner answers; only
  the Owner switches `ultra` on.

## End of every reply

One or two lines: what was skipped or not checked (`NOT_RUN`, `UNKNOWN`), and any risk the Owner
must know. Nothing here relaxes review: a MATERIAL change still gets the fresh-context `reviewer`
review (`AGENTS.md` section 10).
