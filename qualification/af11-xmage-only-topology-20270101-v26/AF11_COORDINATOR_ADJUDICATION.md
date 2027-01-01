# AF11: Coordinator re-adjudication for XMage pin eefba8b061, XMage-only topology (E29.2 single-seal)

**Date:** 2027-01-01.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation) and E29.2 single-seal path.

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261231-v25/` (`dd51327e3c`). That record remains the adjudication of every epoch run on `dd51327e3c` (including sealed epoch `73933bf1d572-89d5629f00b9`).

## Why a new record

Repin v26 moves the XMage pin to `eefba8b061` (`moeendres-png/mage`, Mage PR #97, Lab #2691). The prior AF11 record states that a change of the engine pin invalidates it. Under the single-seal path (`docs/OWNER_DECISIONS_STUDIO_20261118.md` E29.2, `scripts/assemble_current_boundary_evidence.py`) the repin PR carries this record. It cites the Owner-signed Architecture Freeze basis epoch `qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4`; the assembler gives `AF11 PASS` only on the PB-03 run's own `FRESH_CURRENT_BOUNDARY_EXECUTION` boundary, its own `AF00`–`AF10 PASS` and its own classpath.

## What changed

- **Engine pin:** 4 files changed, 99 insertions, 13 deletions: `DelayedTriggeredAbilities.java`, `TheRuinousPowers.java` and two test classes. No new card, no set file; the engine version stays `1.4.63`.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no fork `pom.xml`, no `tokens-database.txt` and no bundled `ratings/*.csv` changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `dd51327e3c`. The assembler verifies them against `engine-bridge/target/cp-wsr22.txt` on every PB-03 run.

## Decision

The three decisions hold for `eefba8b061`: separate-process topology, provider-specific decision-identity shim, and provider licence compatibility (with the `CC BY 4.0` attribution condition of the machine record). Forge keeps the role `REMOVED`. Anything the assembler cannot verify stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
