# AF11: Coordinator re-adjudication for XMage pin 7f869c9bc6, XMage-only topology

**Date:** 2026-12-27.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261224-v20/` (`d73c1016a0`). That record remains the adjudication of every epoch run on `d73c1016a0`.

## Why a new record

Repin v21 moved the pin to `7f869c9bc6` (moeendres-png/mage, Mage PR #88, Lab #2602). The prior record says a change of the engine pin invalidates it. PB-03 run `52141639544` on main `f249fcff0357` (epoch `f249fcff0357-af91ed569bb0`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat d73c1016a0 7f869c9bc6` is 75 files changed, 2052 insertions, 339 deletions: the engine corrections of the code review (issue #2571) with their tests. The engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no `pom.xml` and no bundled data set changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `d73c1016a0`, compared in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `52141639544` and of the sealed v20 epoch. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `7f869c9bc6`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is `f249fcff0357-af91ed569bb0`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
