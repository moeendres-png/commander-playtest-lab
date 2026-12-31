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

1. Read `primary_engine.commit` from `config/rules_engines.json` and create a **separate detached pin worktree** (never switch the branch of the working `../mage` checkout):
   ```bash
   git -C ../mage worktree add --detach ../xmage-pin <PIN>
   ```
   When building feature branches inside `../mage`, always pass `-Dmaven.repo.local=<parent>/m2-mage` so CPL's pinned artifacts in `~/.m2` are never overwritten.
2. Install required engine modules from `../xmage-pin`:
   ```bash
   mvn -B -ntp -DskipTests install -am -pl Mage,Mage.Sets,Mage.Server.Plugins/Mage.Deck.Constructed,Mage.Server.Plugins/Mage.Game.CommanderFreeForAll,Mage.Server.Plugins/Mage.Game.CommanderDuel
   ```
   - On Maven Central HTTP 429, pause and retry with backoff (`AGENTS.md` §13). Never change mirrors or skip verification.
3. Build the bridge JAR:
   ```bash
   (cd engine-bridge && mvn -B -ntp -DskipTests package)
   ```
   - **Verified CI `Release Artifacts` fallback (on persistent HTTP 429):** When `engine-bridge/` is unchanged since the sealed pin, you may download the official `Release Artifacts` package (`commander-playtest-lab-release-engine-*`) for that exact pin and verify `sha256sum -c xmage-engine-bridge.jar.sha256`, `PLAYTEST_LAB_SHA256SUMS.txt`, and `ENGINE_PIN.txt` before placing the JAR in `engine-bridge/target/`. Report the local Maven bridge build honestly as `NOT_RUN`; real-engine tests and duels are unblocked.
4. Build the companion AppCDS archive (`<jar>.jsa`) once for faster JVM launches:
   ```bash
   .venv/bin/python -m commander_lab.studio --data /tmp/appcds-tmp build-appcds
   ```
5. Export the printed bridge command (with `PYTHONPATH="$PWD/src"` inside any worktree):
   ```bash
   COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD="java -XX:+UseSerialGC -Dh2.bindAddress=127.0.0.1 -jar $PWD/engine-bridge/target/xmage-engine-bridge-0.1.0-SNAPSHOT.jar full-game"
   ```

## Measurement, 600 s Cap & Comparison Rules

1. **Idle CPU & 600 s remote-VM cap:**
   - Never run `compare-decks`, `scripts/pilot_duel.py`, or `build_studio_web.py` alongside `Mage.Tests` or `pytest --shards=4`.
   - Run `Mage.Tests` with `-DforkCount=2 -DreuseForks=true` (`LC_ALL=C.UTF-8`) and `pytest -q --shards=4` standalone so neither hits the 600 s command timeout.
   - Split long `compare-decks` or `pilot_duel.py` runs into disjoint pre-registered seed chunks (each ~3–7 min) and evaluate **once** combined at the end — never peek at win rates between chunks.
2. **Warm DB parity:** Before comparing two commits or pins, ensure both working trees carry the same complete warm `.runtime/engine/db` (`cards.ready`). Missing/cold H2 databases distort runtime by up to ~34%.
3. **Same seeds, both arms:** Measure BEFORE and AFTER on the exact same `main` baseline, engine pin, and seeds. Always record commit SHA, pin, bridge JAR SHA-256, and trade-offs.
4. **Pilot decision changes (`AGENTS.md` §4):**
   - Post the acceptance criterion on `#2509` / the issue **before** running game 1.
   - Test on **at least 10 new seeds** (200 fresh pairs for full pilot bundles) with `scripts/pilot_duel.py` (swapped seats).
   - "Did not help" is a valid result: revert the change honestly and share the lesson on `#2509`.
5. **Bridge changes (`engine-bridge/`):** Follow `docs/STUDIO_BRIDGE_GATE_TOOLING.md`. Declare `NEUTRAL` (36/36 identical transcript hashes and frame digests) or `BEHAVIOUR` (new failing-before test + hidden-information check).
6. **Real-engine tests:** Skipped real-engine tests are `NOT_RUN`, never `PASS`. Report PC-only throughput measurements honestly as `NOT_RUN` when running in a remote VM.
