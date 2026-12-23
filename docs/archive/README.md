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
- Records of Owner decisions and frozen results: `superseded/` (former Studio scope and plans),
  `optimizer-freeze/` with `J_P5_HOLDOUT_CONSUMPTION_RECORD.md`,
  `deck-optimizer-j-phases/roadmap/J_P2_HOLDOUT_EVALUATION.md`,
  `artifacts-history/audit/G_HOLDOUT_EVAL_RESULTS.json`, `J_P3_PROVIDER_DECISION.md`,
  `coordinator_adjudication_20260930/`, `PROJECT_UPDATE_ROGSHAI_SOLE_ACTIVE_2026-08-11.md` and
  the authority records under `opencode-foundry/` and `audits-and-hygiene/`.
- `xmage_elim_life_substitution_forward_only_20261007.md`: why older sealed receipts keep the
  label `EXACT`.
- `workstream_lab_sixplayer_20260921/`, a sealed evidence packet, and single documents that a data record or a current document still names.

The other 517 files (dated workstream packets, audits, handoffs, phase reports, generated
outputs) were removed on 2026-12-23. Git history is the archive; the last commit that holds them:
`git show a2b9b345819c461f099e9870997cd1cb42857b5d:docs/archive/<path>` (commit tree
`a9304705ead30e4a2d5a07c116d2490e6b35f8c9`, tree of `docs/archive/`
`ec0fdbfe213dfd89f30d93940661b6e3353b8144`). That commit is an ancestor of the protected `main`,
which keeps the content retrievable (`../RETENTION_AND_LIFECYCLE_POLICY.md` §6).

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
