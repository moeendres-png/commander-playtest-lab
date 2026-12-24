# AF11: Coordinator re-adjudication for XMage pin d73c1016a0, XMage-only topology

**Date:** 2026-12-24.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261224-v19/` (`cd395b6494`). That record remains the adjudication of every epoch run on `cd395b6494`.

## Why a new record

Repin v20 moved the pin to `d73c1016a0` (moeendres-png/mage, Mage PR #87, Lab #2560). The prior record says a change of the engine pin invalidates it. PB-03 run `51668431326` on main `a24ce4d2e4e5` (epoch `a24ce4d2e4e5-ea1ac2bb2465`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat cd395b6494 d73c1016a0` is 6 files changed, 165 insertions, 38 deletions: combat and event collections keep a fixed order, a creature that has left no longer ends the forced-block check early (CR 509.1c), plus one test. The engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no `pom.xml` and no bundled data set changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `cd395b6494`, compared in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `51668431326` and of the sealed v19 epoch. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `d73c1016a0`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is `a24ce4d2e4e5-ea1ac2bb2465`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
