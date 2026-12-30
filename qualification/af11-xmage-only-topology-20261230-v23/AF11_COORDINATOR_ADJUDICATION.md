# AF11: Coordinator re-adjudication for XMage pin 73aec526ed, XMage-only topology

**Date:** 2026-12-30.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261228-v22/` (`5fb312233b`). That record remains the adjudication of every epoch run on `5fb312233b`.

## Why a new record

Repin v23 moved the pin to `73aec526ed` (moeendres-png/mage, Mage PR #91, Lab #2629). The prior record says a change of the engine pin invalidates it. PB-03 run `52661235059` on main `f31e0ae832f3` (epoch `f31e0ae832f3-7066f203f4b6`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat 5fb312233b 73aec526ed` is 223 files changed, 630 insertions, 406 deletions: insertion order in sets and maps of cards, permanents and players whose iteration order reaches the game, with `CollectionOrderDeterminismTest` and `EverythingComesToDustTest` (Mage PR #91, issue #2622). Luminate Primordial also sums the power of two exiled creatures with one controller. The engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no `pom.xml` and no bundled data set changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `5fb312233b`, compared in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `52661235059` and of the sealed v22 epoch. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `73aec526ed`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is `f31e0ae832f3-7066f203f4b6`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
