# AF11: Coordinator re-adjudication for XMage pin 3010ad6d28, XMage-only topology

**Date:** 2026-12-23.

**Authority:** Coordinator, AGENTS.md §8 (Owner delegation).

**Machine record:** `AF11_COORDINATOR_ADJUDICATION.json` (this directory).

**Supersedes, for the new pin only:** `qualification/af11-xmage-only-topology-20261222-v17/` (`a1440b8082`). That record remains the adjudication of every epoch run on `a1440b8082`.

## Why a new record

Repin v18 moved the pin to `3010ad6d28` (moeendres-png/mage, engine version 1.4.63, Mage PR #84). The prior record says a change of the engine pin or of the provider classpath jar set invalidates it, and both the pin and the five `mage-*` jars changed (`1.4.62` → `1.4.63`). PB-03 run `51434265026` on main `0ced01256e20` (epoch `0ced01256e20-a0d04d5caffb`, sealed by the PR that carries this record) reports FULL107 `107/107 PASS`, `AF00`–`AF10 PASS`, and `AF11 UNKNOWN` because the adjudication covered the earlier pin and jar version.

## What changed

- **Engine pin:** `git diff --shortstat a1440b8082 3010ad6d28` is 2554 files changed, 133810 insertions, 30300 deletions: upstream `magefree/mage` master `1c23f486b8` (`1.4.63`), twelve Commander cards, stateless mana-option merging, and the CR 103.5 London mulligan order. No `LICENSE`, `NOTICE`, or other licence file changed; XMage stays MIT.
- **POM & dependencies:** `com.twelvemonkeys.imageio:imageio-webp:3.15.3` was added only to root `<dependencyManagement>` and `Mage.Client/pom.xml` (not global, not on the bridge classpath). Root `pom.xml` also added the `google-maven-central` mirror repository/pluginRepository and disabled `jboss-public-repository` snapshots. Every other POM change is strictly the `1.4.62` → `1.4.63` version bump.
- **Provider classpath:** 28 jars total, verified in `MIDGAME_REPLAY_TWIN_EXECUTIONS.json` of run `51434265026`: the 23 non-`mage` jars are identical to v17, and the 5 `mage-*` jars (`mage`, `mage-deck-constructed`, `mage-game-commanderduel`, `mage-game-commanderfreeforall`, `mage-sets`) bumped `1.4.62` → `1.4.63` (MIT). The assembler compares the inventory with the run's classpath on each run.

## Decision

The three decisions hold for `3010ad6d28`:
- separate-process topology;
- provider-specific decision-identity shim;
- provider licence compatibility.

Forge keeps the role `REMOVED`. The effective epoch is `0ced01256e20-a0d04d5caffb`. The assembler still verifies on each run that the pin equals the executed engine, the classpath inventory matches, the entry point matches, and the effective epoch is sealed with `AF00`–`AF10 PASS`. Anything else stays `UNKNOWN`.

## Not claimed

No Architecture Freeze change, no production repository, no legal opinion.
