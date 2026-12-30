# Commander Simulator Next — Claude skill routing

This directory is an on-demand Claude workflow layer. It supplements, and never
replaces, `AGENTS.md`, the current execution-authority document, or active
workstream contracts.

## Quota-aware execution routing

This is routing guidance only; `AGENTS.md` remains authority. For each task choose the cheapest
lane that preserves required correctness and evidence:

1. deterministic script/tool when judgement is unnecessary;
2. the worker the Owner selected for the session (the Owner picks tool and model manually) for
   implementation, debugging, tests, qualification execution, evidence production, audits,
   reviews and long engineering work; there is no automatic fallback between models;
3. bounded Claude helpers by tier (`CLAUDE.md`, "Models and helpers"): `scout` = Haiku `low`,
   `ci-triage` = Sonnet `medium`, `builder` = Sonnet `high`, built-in `Explore` for a broad
   read-only search after deterministic search is insufficient;
4. the main session for planning, Rules, evidence/qualification, architecture,
   security/containment and other high-risk adjudication; `reviewer` (Opus `high`) for every
   fresh-context review.

In a Claude session the selected worker of item 2 is `builder` unless the Owner names another;
implementation goes to it with a complete brief, not to `general-purpose`. Keep Claude helper topology flat and do not create agent teams. After delegation,
consume the compact handoff before reopening raw material, and reopen it only when authority or
independent verification requires it.

## Day-to-day skills

- `lab-ops`: compact PR/CI status, open review threads, failing-job lines, CI waiting, PB-03 packet
  summaries and real-engine row runs.
- `lab-review` (a diff with the code around it; per finding: what goes wrong, fix, cost of leaving it)
  and `lab-audit` (a ranked audit of an area, map first) are quick methods; neither replaces the
  fresh-context `reviewer` review of a MATERIAL change.
- `lab-lean` is an opt-in working style (smallest complete change, reuse first, name what was skipped);
  it never cuts rules, evidence, tests or fail-closed behaviour.
- `rules-check-drift` checks whether durable agent policy became stale; advisory.
- `ast-grep` for structural Java and Python search.

A green test suite does not imply Qualification PASS. Any conflict resolves in favor of `AGENTS.md`.

## CI / gate / remediation routing

For material engineering changes, CI/check work, remediation, or pre-merge
adjudication, prefer this sequence when applicable:

1. `systematic-debugging` — use on a failing test/build/workflow or unexpected
   runtime result before proposing fixes. Establish root cause and defect layer.
2. `post-patch-validation` — use after a defect/gate blind spot has a patch and a
   meaningful vulnerable baseline. Demand baseline reproduction plus an independent
   root-cause variant, preserved behavior, regression/security checks and suite evidence.
3. `differential-review` — use for material source/workflow/qualification/test diffs
   to inspect history, blast radius, coverage, regressions and adversarial scenarios.
4. `agentic-actions-auditor` — additionally use whenever AI-agent GitHub Actions,
   prompts, permissions, sandbox/tool access, reusable workflows or untrusted event
   data are touched.
5. `commander-quality-gate` — use as the Commander-specific integration controller:
   source lock, project-native mechanical floor, required evidence lenses, bounded
   repair, exact-head CI, drift adjudication and protected merge.
6. `verification-before-completion` — always apply before claiming a fix, gate,
   PR, milestone or workstream complete.

Security and review support:

- `sharp-edges` — when designing or reviewing containment, qualification or policy
  surfaces (for example SecurityManager admissions or fail-open defaults).
- `fp-check` — before acting on a security or audit finding, settle whether it is a
  true or false positive with code evidence.
- `receiving-code-review` — when review threads arrive, verify each point against the
  code before changing it or pushing back.

The specialized skills are complementary, not interchangeable. A `commander-quality-gate`
run may invoke several of them depending on impact. None of them turns advisory
review into Rules qualification or overrides the active issue contract.
