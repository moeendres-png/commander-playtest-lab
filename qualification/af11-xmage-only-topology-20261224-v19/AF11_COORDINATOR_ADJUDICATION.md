# AF11: Coordinator re-adjudication for XMage pin cd395b6494, XMage-only topology

**Date:** 2026-12-24.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261223-v18/` (`3010ad6d28`). That record remains the adjudication of every epoch run on `3010ad6d28`.

## Why a new record

Repin v19 moved the pin to `cd395b6494` (moeendres-png/mage, Mage PR #86, Lab #2553). The prior record says a change of the engine pin invalidates it. PB-03 run `51614995595` on main `7d2ea654d7a4` (epoch `7d2ea654d7a4-99ce383be3d1`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat 3010ad6d28 cd395b6494` is 24 files changed, 2326 insertions, 1 deletion: six Commander cards with tests and set entries, and small additions in the engine core. The engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no `pom.xml` and no bundled data set changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `3010ad6d28`, verified in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `51614995595`. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `cd395b6494`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is `7d2ea654d7a4-99ce383be3d1`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
