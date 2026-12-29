---
name: engine-perf-duel
description: >-
  Use this skill when building the pinned XMage engine or bridge JAR locally,
  running real-engine Play/pilot tests, benchmarking simulation speed, or
  running paired `scripts/pilot_duel.py` evaluations.
---

# Local Engine Build, Perf Profiling & Pilot Duels

`AGENTS.md` §2 (XMage is sole rules authority), §4 (evidence semantics), and §10 (Studio bridge gate) govern every change here.

## Local Build at the Exact Pin

1. Read `primary_engine.commit` from `config/rules_engines.json` and check out that exact commit in the sibling `mage` checkout.
2. Install required engine modules:
   ```bash
   mvn -B -ntp -DskipTests install -am -pl Mage,Mage.Sets,Mage.Server.Plugins/Mage.Deck.Constructed,Mage.Server.Plugins/Mage.Game.CommanderFreeForAll,Mage.Server.Plugins/Mage.Game.CommanderDuel
   ```
   - On Maven Central HTTP 429, pause and retry with backoff (`AGENTS.md` §13). Never change mirrors or skip verification.
3. Build the bridge JAR:
   ```bash
   (cd engine-bridge && mvn -B -ntp -DskipTests package)
   ```
4. Export the bridge command with `PYTHONPATH="$PWD/src"` when running tests or scripts from a worktree:
   ```bash
   COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD="java -XX:+UseSerialGC -Dh2.bindAddress=127.0.0.1 -jar $PWD/engine-bridge/target/xmage-engine-bridge-0.1.0-SNAPSHOT.jar full-game"
   ```

## Measurement & Comparison Rules

1. **Warm DB parity:** Before comparing two commits or pins, ensure both working trees carry the same complete warm `.runtime/engine/db` (`cards.ready`). Missing/cold H2 databases distort runtime by up to ~34%.
2. **Same seeds, both arms:** Measure BEFORE and AFTER on the exact same `main` baseline, engine pin, and seeds. Always record commit SHA, pin, bridge JAR SHA-256, and trade-offs.
3. **Pilot decision changes (`AGENTS.md` §4):**
   - Post the acceptance criterion in the issue **before** running the first game.
   - Test on **at least 10 new seeds** with `scripts/pilot_duel.py` (swapped seats).
   - "Did not help" is a valid result: revert the change honestly and share the lesson on `#2509`.
4. **Bridge changes (`engine-bridge/`):** Follow `docs/STUDIO_BRIDGE_GATE_TOOLING.md`. Declare `NEUTRAL` (36/36 identical transcript hashes and frame digests) or `BEHAVIOUR` (new failing-before test + hidden-information check).
5. **Real-engine tests:** Skipped real-engine tests are `NOT_RUN`, never `PASS`. Report PC-only throughput measurements honestly as `NOT_RUN` when running in a remote VM.
