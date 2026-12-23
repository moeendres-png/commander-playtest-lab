# docs/archive/ — historical provenance

Everything below this directory is **provenance only**. It is kept for audit and traceability and
is **not current instruction**: do not follow it as policy, and do not start work from it. Current
policy is `AGENTS.md`, `../PROJECT_MISSION.md`, `../CURRENT_EXECUTION_AUTHORITY.md` and
`../MODULE_MAP.md`; see `../README.md` for the navigation index.

## What is here

- One `README.md` per removed topic (`opencode-foundry/`, `tool-service-mcp/`,
  `deck-optimizer-j-phases/`, `mulligan-lab/`, `meta-store-primer/`, `structural-simulator/`,
  `rogshai-campaigns/`, `audits-and-hygiene/`, `handoffs-and-reviews/`, `prefreeze-campaigns/`,
  `artifacts-history/`):
  what it was, why it went, and the last commit at which the described code existed.
- `superseded/`, `optimizer-freeze/` and `J_P3_PROVIDER_DECISION.md`: former Studio scope and
  plans, frozen evaluation records and an early provider decision. Records of Owner decisions
  and frozen results are kept in the tree.
- Single documents that a data record or a current document still names.

The other 535 files (dated workstream packets, audits, handoffs, phase reports, generated
outputs) were removed on 2026-12-23. Git history is the archive; the last commit that holds them:
`git show a2b9b345819c461f099e9870997cd1cb42857b5d:docs/archive/<path>` (tree
`ec0fdbfe213dfd89f30d93940661b6e3353b8144`). That commit is an ancestor of the protected `main`, which keeps the
content retrievable (`../RETENTION_AND_LIFECYCLE_POLICY.md` §6).

## What is not here

A historical-looking doc stays in `docs/` when anything outside the archive depends on it: code,
tests, workflows, config, sealed qualification manifests or `*SHA256SUMS*`, the core governing
docs, owner decisions, ADRs and freeze records, and `docs/claude/state/`.

## Rules

- Nothing under `src/`, `scripts/`, `tests/`, `.github/`, `config/`, `qualification/` or `.claude/`
  may reference a path inside this directory.
- Selection is reproducible: `python scripts/classify_docs.py` lists the movable entries and
  `python scripts/classify_docs.py --check` (run by `tests/unit/test_docs_archive.py`) fails when a
  historical doc sits outside the archive or code references the archive.
