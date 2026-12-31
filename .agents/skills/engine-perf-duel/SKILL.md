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
   - `scripts/pilot_duel.py` auto-detects `<jar>.jsa` beside `--jar` (do **not** pass a duplicate `--jvm-option=-XX:SharedArchiveFile=...`).
5. Export the printed bridge command (with `PYTHONPATH="$PWD/src"` inside any worktree):
   ```bash
   COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD="java -XX:+UseSerialGC -Dh2.bindAddress=127.0.0.1 -jar $PWD/engine-bridge/target/xmage-engine-bridge-0.1.0-SNAPSHOT.jar full-game"
   ```

## Measurement, 600 s Cap & Comparison Rules

1. **Idle CPU & 600 s remote-VM cap:**
   - Never run `compare-decks`, `scripts/pilot_duel.py`, or `build_studio_web.py` alongside `Mage.Tests` or `pytest --shards=4`.
   - Run `Mage.Tests` with `-DforkCount=2 -DreuseForks=true` (`LC_ALL=C.UTF-8`) and `pytest -q --shards=4` standalone so neither hits the 600 s command timeout.
   - **Chunk sizing (no peeking between chunks):**
     - `compare-decks` (`--rotate-seats`): use **16 pairs** (4 seeds × 4 seats = 32 games) with `--workers 4 --games-per-jvm 16` (~410 s, zero mid-chunk JVM restarts).
     - `scripts/pilot_duel.py run`: keep all workers busy by setting `--seeds-per-jvm` to `ceil(chunk_pairs / workers)` (for 16 pairs on 4 workers, use `--workers 4 --seeds-per-jvm 4`; `--seeds-per-jvm 8` leaves 2 workers idle). If a 16-pair block approaches 600 s, split its exact pre-registered seeds into 8+8 comma-separated halves via `benchmark_xmage_full_games._seeds(...)` (`--seeds-per-jvm 2`) and aggregate once via `pilot_duel.py report`.
2. **Warm DB parity:** Before comparing two commits or pins, ensure both working trees carry the same complete warm `.runtime/engine/db` (`cards.ready`). Missing/cold H2 databases distort runtime by up to ~34%.
3. **Same seeds, both arms:** Measure BEFORE and AFTER on the exact same `main` baseline, engine pin, and seeds. Always record commit SHA, pin, bridge JAR SHA-256, and trade-offs.
4. **Pilot decision changes (`AGENTS.md` §4):**
   - Post the acceptance criterion on `#2509` / the issue **before** running game 1 (no local `/tmp` or `/home` paths in `team.py share`).
   - Test on **at least 10 new seeds** (200 fresh pairs for full pilot bundles) with `scripts/pilot_duel.py` (swapped seats).
   - "Did not help" is a valid result: revert the change honestly and share the lesson on `#2509`. (Lesson from P6: 5 local heuristic scoring tweaks yielded `51.76 %` `UNDECIDED` across 199/200 pairs; target structural planning or log-verified high-frequency blunders instead of incremental local weight tuning.)
5. **Bridge changes (`engine-bridge/`):** Follow `docs/STUDIO_BRIDGE_GATE_TOOLING.md`. Declare `NEUTRAL` (36/36 identical transcript hashes and frame digests) or `BEHAVIOUR` (new failing-before test + hidden-information check).
   - **In-JVM lookahead hazards (`#2509` blueprint):** Before building any in-JVM lookahead probe, read `docs/analysis-reports/pilot-lookahead-blueprint-20261231.md` and resolve all known `GameImpl.copy()` / hidden-zone / RNG isolation hazards: `GameImpl.copy()` shares `game.id` (colliding in `XmageFullGameStateRedactor` static maps), `XmageFullGameStateRedactor.endZoneFullLook()` clears across all games, `recordLibraryShuffle` lacks a `game.isSimulation()` guard (and `isSimulation()` disables `checkIfGameIsOver()`), and probes must use hidden-zone blanking (never reshuffle real unseen opponent decklists).
6. **Real-engine tests & historical fixture isolation:** Skipped real-engine tests are `NOT_RUN`, never `PASS`. Report PC-only throughput measurements honestly as `NOT_RUN` when running in a remote VM. Deterministic seed-specific regression tests (for example `#2125` seed `2123004` in `tests/unit/test_human_seat_play_1169.py`) must load archived immutable deck lists (`data/research/chulane_rubric_v4_20261204/chulane_baseline_20261031.txt`) instead of mutable `chulane_current.txt`.
