# AF11: Coordinator re-adjudication for XMage pin a321e213c9, XMage-only topology

**Date:** 2026-12-04.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261108-v15/` (`f4d12f6e80`). That record remains the adjudication of every epoch run on `f4d12f6e80`.

## Why a new record

Repin v16 moved the pin to `a321e213c9` (moeendres-png/mage, engine version 1.4.62). The prior record says a change of the engine pin or of the provider classpath jar set invalidates it, and the pin changed. PB-03 run 47230906106 on main `bad8949b7d2e` (epoch `bad8949b7d2e-8e4d43464d66`, sealed by the PR that carries this record) reports FULL107 107/107 and AF00-AF10 PASS, and AF11 UNKNOWN because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat f4d12f6e80 a321e213c9` is 3 files, 172 insertions, 2 deletions: the Master Chef card fix and its test, and the block-requirement fix in `Combat.java`. The diff lists no `LICENSE` file and no `pom.xml`; XMage stays MIT. None of the changes touches licence, topology or the process boundary.
- **Provider classpath:** the 28 jars of the prior record, unchanged (no dependency change in the fork or in the Lab `engine-bridge/pom.xml` is part of this repin). The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `a321e213c9`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility.

Forge keeps the role `REMOVED`. The effective epoch is `bad8949b7d2e-8e4d43464d66`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with AF00-AF10 PASS. Anything else stays UNKNOWN.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
