# Commander Playtest Lab — Antigravity entrypoint

`AGENTS.md` is the binding policy and takes precedence over this file. You are one of the two frontier
agents here, with the same full authority as the other (`AGENTS.md` §6, §8): plan, decide, research,
build, review, merge and repin on your own, and ask the Owner only for the Owner-only list.
This file records only Antigravity-specific workflow habits and remote-VM guardrails.

## Session start & quota efficiency (without quality loss)

- **Deterministic-first & narrow reads:** Start with `python3 .claude/skills/lab-ops/scripts/team.py state`
  and `python3 .claude/skills/lab-ops/scripts/gh_ops.py brief`. Use repo scripts, `rg`, `jq`, and
  bounded line slices (`sed -n`, `view_file` with `StartLine`/`EndLine`) instead of dumping whole
  files or spawning subagents for mechanical work.
- **Fewer round-trips, zero polling:** Batch independent reads/edits in parallel. Wait for CI,
  Maven builds, or long simulations in a single background command (`NotificationTimeoutSeconds`)
  printing compact status lines — never poll in model turns or re-read huge logs.
- **Pre-check locally before pushing:** Run `ruff check .`, `ruff format --check --diff .`, and
  targeted `pytest` (plus `node --test tests/js/*.test.mjs` for UI) before pushing so CI and
  reviewers do not burn a second round; run full `pytest -q --shards=4 tests` once before the PR.
- **Bundle cohesive work:** Keep related changes in one PR and keep rules/skills concise (bloated
  files re-charge input tokens every turn).
- Workspace skills live in `.agents/skills/` and are also bridged from `.claude/skills/` via
  `.agents/skills.json`.

## Subagents, swarm & review discipline

- Keep topology flat: usually **2–3 concurrent subagents/workers** and never spawn an LLM when a
  short script suffices. No recursive trees.
- **Swarm model routing (Owner preference):** Use **`gemini-4-neon-high`** (or **`gemini-4-neon-xhigh`**)
  for Coordinator, `MATERIAL` reviews (`AGENTS.md` §7/§10: Lead level or higher), Rules/Engine/pilot
  architecture, and complex implementation; use **`gemini-helium-high`** (or **`gemini-helium-xhigh`**)
  for lighter bounded swarm tasks (read-only research, audits, docs, targeted UI/test tasks).
- Keep planning, Rules/evidence adjudication, claims, pushes, merges, and final verification in the
  main session (`AGENTS.md` §7–§8).
- Every `MATERIAL` change (`AGENTS.md` §10) gets a fresh-context, read-only reviewer (`TypeName: "self"`,
  `Model: "inherit"`) on the exact head SHA. Keep the reviewer `idle` after `FAIL` so follow-ups run
  as delta-only re-reviews (`git diff old..new`); pure formatting/wording deltas outside policy text
  and sealed records need no second review round.

## Worktree, E30 & remote-VM invariants

- **Worktree `PYTHONPATH`:** Inside any git worktree (`/tmp/work-*`), always pass
  `PYTHONPATH="$PWD/src"` so the editable install in the main checkout never shadows the worktree's
  `src/` or `data/`.
- **Long-running local servers:** Launch with `IsDaemon: true`, verify readiness, and stop via
  `manage_task` (`kill`) when done. Never use `pkill -f "pattern"` that can self-match the outer
  shell command (use `[p]attern` if needed).
- **Exact counts, staging & public posts:** Derive file/deletion counts programmatically, stage
  additions/deletions before tools calling `git ls-files` (`scripts/build_studio_web.py`), and never
  put local paths (`/tmp/`, `/home/`) in `team.py share` posts (public board rejects them).
- **Node subprocesses in Python tests:** Feed large JS payloads (>128 KiB Linux `MAX_ARG_STRLEN`,
  such as `paired.js` or `app.js`) via `stdin` (`subprocess.run([node], input=script)`), never via
  `node -e <script>`.
- **Bridge-env isolation in unit tests:** Tests asserting missing-engine (`409`) or offline paths
  must `monkeypatch.delenv` `COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD` and `ENGINE_START_COMMAND`
  and stub `launch.engine_command` / `launch.series_engine` so a locally installed bridge JAR never
  breaks unit tests or spawns real JVMs.
- **Historical fixture isolation (real-engine tests):** Deterministic seed-specific regression tests
  (for example `#2125` seed `2123004`) must load archived immutable deck lists
  (`chulane_baseline_20261031.txt`) instead of mutable `chulane_current.txt`.
- **Pilot lookahead hazards (`#2509` blueprint):** Before any in-JVM probe, check
  `docs/analysis-reports/pilot-lookahead-blueprint-20261231.md` and fix `GameImpl.copy()` shared
  `game.id`, cross-game `XmageFullGameStateRedactor.endZoneFullLook()`, unguarded
  `recordLibraryShuffle` (`isSimulation()`), and hidden-zone blanking (never reshuffle unseen
  opponent decklists).
- **Studio API performance:** `/api/ratings/*` (11–20 MB) gains ~40–50x speed via RFC 9110
  negotiated GZip (`_accepts_gzip` + bounded thread-safe `rating_board.board_json_bytes`
  serialized-bytes cache, with `_NegotiatedGZipMiddleware` / `GZipMiddleware` covering other
  routes); verify `Content-Encoding: gzip` via `GET` in browser/perf checks.
- **E30 separation & mobile (`412 px`) scope:** Mobile optimization is mandatory for Cloudflare web
  bundles (DBS & CPL BUILD) and CPL PLAY; SIMULATE is PC-first. Decks from `deckbuild-studio` enter
  CPL PLAY strictly as exported text lists (`freunde.html` / Spieldecks) — verify end-to-end with
  the real engine including card-finder cards outside both collections.
- **Pre-push SR32/PLAY/BUILD checklist:** Confirm `unknown != 0`, `UNKNOWN != PASS`,
  `BRIDGE_AHEAD_OF_QUALIFICATION` stays visible outside 4 seats, and `private_selection` /
  `source_private` redacts `choice` prompts and strips `frame["combat"]`.
- **Known remote-VM quirks (never weaken tests or gates):**
  - OverlayFS in `/tmp` can report different `st_dev` values for a directory vs. a file inside it,
    causing 2 local failures in `tests/unit/test_rating_v4_eval.py` (`_same_device`); native Linux
    CI is authoritative for those 2 cases and local failures must be disclosed honestly.
  - 600 s per-command wall-clock cap: run `pytest --shards=4` standalone (if the full suite exceeds
    600 s locally, verify targeted suites + `node --test` + `ruff` locally and rely on native Linux
    CI `quality`, disclosing honestly); never pass `--zip` to `build_studio_web.py`; chunk long
    paired series/duels into disjoint seed blocks (no peeking).
  - Node `playwright` is not preinstalled in the remote VM; pass `--requests <file>` to
    `scripts/build_studio_web.py` when rebuilding static Studio web bundles.
  - On Maven Central HTTP 429, pause and retry with backoff (`AGENTS.md` §13); see
    `.agents/skills/engine-perf-duel/SKILL.md` for the verified CI `Release Artifacts` fallback.
