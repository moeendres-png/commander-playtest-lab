---
name: qualification-seal
description: >-
  Use this skill when performing an XMage engine-pin update, evaluating PB-03
  workflow runs, or creating Seal 1 and Seal 2 evidence PRs under `qualification/`.
---

# XMage Pin & Two-Seal Qualification Runbook

Read `AGENTS.md` §8 and §10 before starting. Pushing to `moeendres-png/mage`, changing
`primary_engine.commit` in `config/rules_engines.json`, and altering existing sealed records
each require explicit Owner Go. Creating new seals through the standard pipeline is allowed.

## Sequence

1. **Fork & pin PR:**
   - Merge reviewed fork PR in `moeendres-png/mage` (only after Owner Go).
   - Open CPL PR updating `config/rules_engines.json` (`primary_engine.commit`) and derived capabilities (`scripts/derive_rules_engines_capabilities.py`), run `MATERIAL` review + required CI, merge.
2. **PB-03 Run #1 (on the pin-merge `main` commit):**
   - Wait in background with `python3 .claude/skills/lab-ops/scripts/gh_ops.py run RUN_ID`.
   - Download and verify identity, SHA-256 sums, FULL107, and AF00–AF11 with `python3 .claude/skills/lab-ops/scripts/pb03_packet.py RUN_ID OUT`.
3. **Seal 1 PR (AF11 adjudication for the new pin):**
   - Branch freshly from `origin/main` in a dedicated worktree.
   - Generate Seal 1 artifacts via `python3 .claude/skills/lab-ops/scripts/seal.py RUN_ID`.
   - **Critical invariant:** `test_af11_adjudication_covers_the_live_pin_and_keeps_the_prior_record` (`tests/qualification/test_current_boundary_assembler_integrity.py`) asserts `record["decisions"] == [d for d in prior["decisions"] if d["id"] != "FORGE_SEPARATE_PROCESS"]`. Do **not** paraphrase wording inside prior decision records (for example `LICENSE at the pin`); fix only fields intended to change.
   - Run targeted qualification tests, fresh-context `MATERIAL` review, required CI (`quality`, `security`, `infrastructure`), and merge.
4. **PB-03 Run #2 (on the Seal-1 merge `main` commit):**
   - Wait via `gh_ops.py run RUN_ID` and inspect with `pb03_packet.py`.
   - Confirm `sha256sums`, `FULL107`, and `AF00–AF11` all report `PASS blocking=0`.
5. **Seal 2 PR (advances `current_qualification`):**
   - Run `seal.py RUN_ID --replace OLD_EPOCH` on a fresh branch from `origin/main`.
   - Do not advance `current_qualification` before Seal 2.
   - Run qualification tests, fresh-context `MATERIAL` review, required CI, merge, and remove worktrees.

## Final Verification

Run `python3 .claude/skills/lab-ops/scripts/team.py state` and confirm:
- `engine pin` matches the new commit.
- `current_qualification epoch` matches the Seal 2 epoch with `freeze_eligible=True` and zero warnings.
- Release the claim on `#1167` and share the epoch result on `#2509`.
