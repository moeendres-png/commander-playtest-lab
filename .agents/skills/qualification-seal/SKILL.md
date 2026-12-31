---
name: qualification-seal
description: >-
  Use this skill when performing an XMage engine-pin update, evaluating PB-03
  workflow runs, or creating a single-seal qualification evidence PR under `qualification/`.
---

# XMage Pin & Single-Seal Qualification Runbook

Read `AGENTS.md` §8 and §10 before starting. Fork merges, a new
`primary_engine.commit` in `config/rules_engines.json` and new seals are the agents' decision, on this
path only. Existing sealed records are never altered.

## Sequence (E29.2 Single-Seal Path)

Verified end-to-end (for example v25 `73933bf1d572-89d5629f00b9`).

1. **Fork & repin PR (carries the pin's AF11 adjudication):**
   - Merge reviewed fork PR in `moeendres-png/mage` (full suites and review PASS on its exact head).
   - Open CPL PR updating `config/rules_engines.json` (`primary_engine.commit`), the new
     `SUCCESSOR_SOURCE_LOCK.json` + guard test, and the new pin's AF11 adjudication
     (`qualification/af11-xmage-only-topology-<date>-vN/AF11_COORDINATOR_ADJUDICATION.{json,md}`
     citing `owner_selection.effective_epoch = "qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4"`
     and pointing `AF11_ADJUDICATION` in `scripts/assemble_current_boundary_evidence.py` at it).
   - **Critical invariant:** `test_af11_adjudication_covers_the_live_pin_and_keeps_the_prior_record`
     (`tests/qualification/test_current_boundary_assembler_integrity.py`) asserts
     `record["decisions"] == [d for d in prior["decisions"] if d["id"] != "FORGE_SEPARATE_PROCESS"]`.
     Do **not** paraphrase wording inside prior decision records (for example `LICENSE at the pin`);
     change only fields intended to move.
   - Re-run `scripts/regenerate_hash_manifests.py`, complete `conformance`, run `MATERIAL` review +
     required CI (`quality`, `security`, `infrastructure`), and merge.
2. **PB-03 Run (single `workflow_dispatch` on the merged `main` commit):**
   - Wait in background with `python3 .claude/skills/lab-ops/scripts/gh_ops.py run RUN_ID`.
   - **A green PB-03 workflow run is NOT a PASS:** always download and verify identity, SHA-256 sums,
     `FULL107`, and `AF00–AF11` inside the packet via
     `python3 .claude/skills/lab-ops/scripts/pb03_packet.py RUN_ID OUT`.
   - Confirm `sha256sums`, `FULL107` (107/107), and `AF00–AF11` all report `PASS blocking=0` on the
     exact same jar SHA-256 (AF11 fails closed as `UNKNOWN` if any live `AF00–AF10` gate is non-PASS).
3. **Single Seal PR (seals epoch and advances `current_qualification`):**
   - Branch freshly from `origin/main` in a dedicated worktree.
   - Run `python3 .claude/skills/lab-ops/scripts/seal.py RUN_ID`.
   - In the same PR update `config/rules_engines.json` (`architecture_freeze.current_qualification`:
     `evidence_epoch`, `engine_commit`, `engine_artifact_sha256`, `lab_commit`,
     `freeze_eligible: true`, `note`), then re-run **both**
     `python scripts/regenerate_hash_manifests.py` and
     `python scripts/derive_rules_engines_capabilities.py --check`.
   - Run qualification tests, fresh-context `MATERIAL` review, required CI, and merge. After
     `gh pr merge --delete-branch`, clean up worktrees (`git worktree remove` + `git worktree prune`)
     if refs moved.

*(Fallback: if a repin PR merged without its AF11 adjudication, AF11 reports `UNKNOWN`; seal that run
with the AF11 adjudication, run a second PB-03 on `main`, and seal the second run with `--replace OLD_EPOCH`.)*

## Final Verification & Downstream Sync

1. Run `python3 .claude/skills/lab-ops/scripts/team.py state` and confirm `engine pin` matches the new commit and `current_qualification epoch` matches the sealed epoch with `freeze_eligible=True` and zero warnings.
2. Refresh `deckbuild-studio`'s card-finder allowlist (`data/table_cards.json`) via `tools/build_table_cards.py` against the updated CPL + `mage` folders (E30).
3. Release the claim on `#1167` and share the epoch result on `#2509`.
