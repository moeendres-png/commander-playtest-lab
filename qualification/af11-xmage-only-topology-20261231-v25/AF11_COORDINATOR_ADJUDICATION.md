# AF11: Coordinator re-adjudication for XMage pin dd51327e3c, XMage-only topology (E29.2 single-seal)

**Date:** 2026-12-31.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation) and E29.2 single-seal path.

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261230-v24/` (`31e529117a`). That record remains the adjudication of every epoch run on `31e529117a` (including sealed epochs `035c26c31822-c36898f1a700` and `041a7ae62a09-21fff020e904`).

## Why a new record

Repin v25 moves the XMage pin to `dd51327e3c` (`moeendres-png/mage`, Mage PR #94, #95 and #96) and bundles Dependabot PR #2653's 1-line `engine-bridge/pom.xml` build-plugin update (`maven-surefire-plugin` `3.6.1` -> `3.7.0`). The prior AF11 record states that a change of the engine pin invalidates it. Under the E29.2 single-seal path (`docs/OWNER_DECISIONS_STUDIO_20261118.md` E29.2, `scripts/assemble_current_boundary_evidence.py`), the repin PR carries the new pin's AF11 adjudication citing the immutable Owner-signed Architecture Freeze basis epoch (`qualification/current-boundary-epochs/f881d56fb33f-aef9f7f660b4`), while the assembler gates `AF11 PASS` fail-closed on the live PB-03 run's own `FRESH_CURRENT_BOUNDARY_EXECUTION` boundary, live `AF00`–`AF10 PASS`, and live `cp-wsr22.txt` classpath match against the exact jar SHA-256.

## What changed

- **Engine pin:** `git diff --shortstat 31e529117a dd51327e3c` in `moeendres-png/mage` is 13 files changed, 392 insertions, 28 deletions: 4 files under `Mage/` (`GameImpl.java`, `Spell.java`, `PlayerImpl.java`, `CardUtil.java`), 2 under `Mage.Sets/` (`Species8472.java`, `WordOfCommand.java`), 4 under `Mage.Tests/` (`WordOfCommandMultiplayerLeaveTest.java`, `Species8472Test.java`, `AllGoodThingsTest.java`, `ChiraAllInTest.java`), and 3 repository agent-policy/entrypoint Markdown documents (Mage PR #94, #95, #96). Zero new cards and zero set files changed; the engine version stays `1.4.63`.
- **Lab bridge build plugin:** `engine-bridge/pom.xml` bumps `maven-surefire-plugin` from `3.6.1` to `3.7.0` (Apache-2.0 Maven build/test-runner plugin only; Dependabot PR #2653). It does not enter the runtime or test classpath.
- **Licences and data:** no `LICENSE`, `NOTICE` or `COPYING` file, no fork `pom.xml`, no `tokens-database.txt` and no bundled `ratings/*.csv` changed. XMage stays MIT; the attribution duty for the 33 `CC BY 4.0` rating CSVs (17Lands.com) continues.
- **Provider classpath:** the same 28 jar names as on `31e529117a` (and the sealed v24 epoch `041a7ae62a09-21fff020e904`). The assembler verifies the exact 28-jar inventory against `engine-bridge/target/cp-wsr22.txt` live on every PB-03 run.

## Decision

The three decisions hold for `dd51327e3c`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility (with the `CC BY 4.0` attribution condition recorded in `AF11_COORDINATOR_ADJUDICATION.json`).

Forge keeps the role `REMOVED`. The effective epoch is the Owner-signed Architecture Freeze basis epoch `f881d56fb33f-aef9f7f660b4`. On each PB-03 run, the assembler verifies fail-closed that the pin equals the executed engine, the live classpath inventory matches, the entry point matches, this run itself executes under `FRESH_CURRENT_BOUNDARY_EXECUTION` with `AF00`–`AF10 PASS`, and the effective epoch seal and `AF00`–`AF10 PASS` hold. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
