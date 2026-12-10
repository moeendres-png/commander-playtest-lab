---
name: piv-validate
description: Runs the Commander Playtest Lab validation suite (ruff, ruff format, mypy, the qualification and unit tests, and the engine bridge test suites when Java changed) and reports one PASS/FAIL verdict. Use before committing, before pushing to a PR, or after finishing a chunk of work.
---

# Validate (Commander Playtest Lab)

Run every check below from the repository root (or the worktree root). Keep going after a failure so the
report covers everything; capture the output of any command that fails. Do not fix anything here.

Use a Python >= 3.12 virtualenv and the isolated worktree guidance in [Lab Ops](../lab-ops/SKILL.md). Keep generated install files out of commits; do not clean another worktree. Engine builds are
offline against a local Maven repository (`-Dmaven.repo.local=…`, `LAB_M2_REPO` in `lab-ops`).

## 1. Lint and format

```bash
ruff check src tests
ruff format --check src tests
```

## 2. Type check

```bash
mypy <every changed module under src/>
```
When broad type-checking fails outside your change, verify the exact base and report the difference; do not silently treat an unverified failure as baseline.

## 3. Python tests

```bash
python -m pytest -q tests/qualification
python -m pytest -q tests/unit -p no:cacheprovider --continue-on-collection-errors
```
Unit tests run on a dirty tree (the old `stale canonical inputs` guard was removed). Only the packaging
smoke test (`tests/unit/test_packaging_smoke.py`) compares the wheel with the committed source and needs `src` committed.
Modules needing optional deps (e.g. fastapi) fail to collect locally;
compare the failure set with main's instead of reading it as a regression.

## 4. Hash manifests (when the applicable contract requires it)

Verify without regenerating by default: `python -m pytest -q tests/qualification/test_ws17_qualification.py`.
The regeneration helper writes `qualification/SHA256SUMS` and protected root `WS17_SHA256SUMS`.
Do not run it solely because a diff touches qualification; require explicit Owner authorization for the
applicable reseal or narrow exception in [AGENTS.md](../../../AGENTS.md).

## 5. XMage engine bridge (when `engine-bridge/` changed)

```bash
cd engine-bridge && mvn -o -B test -Dmaven.repo.local=$LAB_M2_REPO
```

## 6. Real engines (when a row's behaviour can change)

`lab-ops` documents `python3 .claude/skills/lab-ops/scripts/real_rows.py` to rerun only the affected rows against the real producers (LOCAL_OBSERVED,
never credit). Run the Java suites and long engine runs in the background.

## Summary

One line per check with PASS, FAIL, NOT_RUN or UNKNOWN. For every failure, include the command and relevant output. Report local PASS only when all required local checks passed; distinguish a deliberately out-of-scope check from a required check not verified.

- CI is separate from this local suite. For GitHub job details and PR/SHA-bound Tree and Shadow evidence, use [Lab Ops](../lab-ops/SKILL.md) and the [CI trigger guide](../../../docs/CI_WHICH_CHECK_RUNS_WHEN.md). A Shadow review-required result is not a pass, and a real failure or unverified result is not an ordinary advisory.
- A green suite is not Qualification PASS: credit comes only from PB-03 on an exact head plus a sealed epoch.
- A checker that cannot fail is worthless: when changing this list, break something on purpose once and
  confirm it reports ❌.
