# AF11: Coordinator re-adjudication for XMage pin 5fb312233b, XMage-only topology

**Date:** 2026-12-28.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261227-v21/` (`7f869c9bc6`). That record remains the adjudication of every epoch run on `7f869c9bc6`.

## Why a new record

Repin v22 moved the pin to `5fb312233b` (moeendres-png/mage, Mage PR #89 and Mage PR #90, Lab #2617). The prior record says a change of the engine pin invalidates it. PB-03 run `52374791024` on main `03c3638fd7ac` (epoch `03c3638fd7ac-ca923a897297`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin.

## What changed

- **Engine pin:** `git diff --shortstat 7f869c9bc6 5fb312233b` is 12 files changed, 109 insertions, 37 deletions: deterministic `LinkedHashSet` iteration order across iterated `MageObjectReference` sets and combat watchers (Mage PR #89), plus fixing the `CardsImpl` overload ambiguity in `DimensionalBreachReturnEffect` (Mage PR #90), with `SemestersEndDeterminismTest` (issues #2604, #2571). The engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no `pom.xml` and no bundled data set changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `7f869c9bc6`, compared in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `52374791024` and of the sealed v21 epoch. The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `5fb312233b`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is `03c3638fd7ac-ca923a897297`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
