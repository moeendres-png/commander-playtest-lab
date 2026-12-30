# AF11: Coordinator re-adjudication for XMage pin 31e529117a, XMage-only topology

**Date:** 2026-12-30.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261230-v23/` (`73aec526ed`). That record remains the adjudication of every epoch run on `73aec526ed`.

## Why a new record

Repin v24 moved the pin to `31e529117a` (moeendres-png/mage, Mage PR #93, Lab #2649). The prior record says a change of the engine pin invalidates it. PB-03 run `52844336222` on main `035c26c31822` (epoch `035c26c31822-c36898f1a700`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat 73aec526ed 31e529117a` is 339 files changed, 26474 insertions, 303 deletions: 120 new card classes, upstream fixes, engine events and markers for the new cards, control effects that survive the departure of another player, and tests (Mage PR #92 and #93). The engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no `pom.xml` and no bundled data set changed; three commented-out lines of the engine's own token list are activated. The new cards come from the upstream repository, from open pull requests to it (contributed to an MIT repository, so under its licence by the GitHub terms of service, section D.6), or were written for the fork. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `73aec526ed`, compared in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `52844336222` and of the sealed v23 epoch `bd228e238637-f66eafc2d64f`. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `31e529117a`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is `035c26c31822-c36898f1a700`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
