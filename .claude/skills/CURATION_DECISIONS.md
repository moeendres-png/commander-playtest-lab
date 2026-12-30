# Claude skill curation — Commander Simulator Next

Upstream evaluated: `coleam00/skills@dfaa9105741fc5ba9b16b6a72551cad4bad70415`.

Decision vocabulary:

- **IMPORT** — useful now and compatible when subordinated to root `AGENTS.md`.
- **DEFER / ADAPT** — useful concept, but the upstream workflow is unsafe or incomplete
  for this project's ownership/evidence/Git model without a Commander-specific variant.
- **SKIP** — not materially useful for the current project.

| Skill | Decision | Why |
|---|---|---|
| ablate-ai-layer | DEFER / ADAPT | Empirical AI-layer pruning is interesting later, but this project currently depends on unusually strong safety/evidence instructions. Do not ablate them while core qualification architecture is still moving. |
| agent-browser | SKIP | Browser/Electron automation is not a core Commander-simulator engineering need. |
| ast-grep | IMPORT | Structural Java/Python search is valuable for finding decision fallbacks, API patterns, tests, and systemic source debt beyond regex/grep. |
| build-dark-factory | DEFER / ADAPT | The concept may become useful later, but an autonomous production factory is premature here, and no Production Repository is created (`AGENTS.md` §1). |
| drive-screen | SKIP | Desktop GUI driving is not needed for the repository-first engineering workflow. |
| hooks-create | DEFER / ADAPT | Deterministic enforcement is useful, but project-critical guarantees should be cross-tool/repository enforcement rather than Claude-only hooks unless a concrete gap justifies one. |
| piv-commit | DEFER / ADAPT | Upstream commits all uncommitted changes. This project requires exact owned mutation surfaces and must never accidentally sweep unrelated work into a commit. |
| piv-run-full-loop | DEFER / ADAPT | Too generic as-is: it lacks Commander source locks, ownership checks, evidence vocabulary, fail-closed gates, PR review and semantic-completion requirements. |
| lab-ops | FIRST-PARTY | Compact PR/CI/thread status, job-failure extraction, PB-03 packet summary and real-engine row runners, written for this repository; read-only towards GitHub. |
| plan-create-stories | SKIP | Largely superseded here by `piv-slice-epic`, which handles architecture/dependencies/parallelism more explicitly. |
| prime-backend | SKIP | Web/API backend-specific framing does not match the multi-repo Python/Java rules-engine project. |
| prime-frontend | SKIP | No material frontend surface in the current simulator qualification program. |
| rules-check-drift | IMPORT | Useful advisory check to keep durable agent rules true after structural changes. It must not silently rewrite `AGENTS.md`. |
| rules-create-global | SKIP | The project already has a mature canonical `AGENTS.md` and Claude entrypoint. Re-deriving global rules risks overwriting higher-authority policy. |
| second-brain-audit | SKIP | Technical state is deliberately GitHub/repository canonical rather than a generic notes vault. |
| second-brain-fix | SKIP | Same reason as second-brain-audit; current state repair belongs in canonical GitHub/repo checkpoints. |
| setup-ai-tutor | SKIP | Sample-project-specific and unrelated. |
| worktree-create | DEFER / ADAPT | Parallel isolation is important, but this project's workstream bootstrap, live writer locks, Bubblewrap and owned-write semantics are stricter than the generic skill. |
| worktree-merge | DEFER / ADAPT | Generic multi-branch integration is too permissive for the project's source-lock, ownership, no-rebase, exact-head evidence and merge-gate model. |

## Removed on 2026-12-30

`opportunity-scan`, `piv-create-pr`, `piv-fix-review-findings`, `piv-implement-issue`, `piv-implement`, `piv-investigate-issue`, `piv-plan-implementation`, `piv-review-changes`, `piv-review-pr`, `piv-slice-epic`, `piv-validate`, `plan-architecture`, `plan-create-prd`, `prime-codebase`, `skills-create`, `system-evolution-review`, `system-execution-report`: imported general
workflows that only referred to each other. `AGENTS.md` §10, `lab-review`, the `reviewer` helper and
`scripts/check_fast.sh` cover them; every session loaded their descriptions. Git history keeps them.

## Project-written skills

`lab-review`, `lab-audit` and `lab-lean` (2026-12-04; Owner's choice "Eigene Skills nach Vorbild bauen" on the decision card in the project thread, Refs #1167) are written for this repository.
The idea (review with the surrounding code, findings that say what goes wrong and what happens if
left; an audit that maps entry points, data flow and load before ranking) follows the public
`ponytail` skill set (MIT); `lab-lean` follows the core skill's decision order and its never-cut list, rebuilt around `AGENTS.md`, opt-in instead of always on. Only short terms and one comment format may match the upstream; no passages are copied, and no code, no hooks or install steps are taken
over, and all three skills are subordinate to `AGENTS.md`.
