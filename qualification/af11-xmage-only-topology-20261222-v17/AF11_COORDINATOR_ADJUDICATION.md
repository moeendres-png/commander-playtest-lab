# AF11: Coordinator re-adjudication for XMage pin a1440b8082, XMage-only topology

**Date:** 2026-12-22.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261204-v16/` (`a321e213c9`). That record remains the adjudication of every epoch run on `a321e213c9`.

## Why a new record

Repin v17 moved the pin to `a1440b8082` (moeendres-png/mage, engine version 1.4.62). The prior record says a change of the engine pin or of the provider classpath jar set invalidates it, and the pin changed. PB-03 run 50976575846 on main `8203a10def8c` (epoch `8203a10def8c-e6b89549bcfb`, sealed by the PR that carries this record) reports FULL107 107/107 and AF00-AF10 PASS, and AF11 UNKNOWN because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat a321e213c9 a1440b8082` is 10 files, 602 insertions, 1 deletion: Sanctum Lurker and Jace's Machinations (ported from the upstream XMage project, MIT), the 0-loyalty exception Sanctum Lurker needs, and their tests. The diff lists no `LICENSE` file and no `pom.xml`; XMage stays MIT. None of the changes touches licence, topology or the process boundary.
- **Provider classpath:** the 28 jars of the prior record, unchanged. The launch classpath recorded in the sealed epoch lists exactly these jars. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `a1440b8082`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility.

Forge keeps the role `REMOVED`. The effective epoch is `8203a10def8c-e6b89549bcfb`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with AF00-AF10 PASS. Anything else stays UNKNOWN.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
