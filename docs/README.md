# docs/ — index

Navigation aid, not authority. Where this page and a governing document disagree, the
governing document wins (`../AGENTS.md` §3). Filenames with `CURRENT`, `FINAL` or `LATEST`
confer no authority.

## What the product is

Commander Studio is a local application (`../src/commander_lab/studio`) to build Commander
decks, play them and simulate them. Games are full rules games on the pinned XMage engine
through the Java bridge (`../engine-bridge/`), played by the pilots in
`../src/commander_lab/engine/rules` and `../src/commander_lab/agents`. The sealed
qualification epoch (`../qualification/`, `../candidate-qualification/`,
`../src/commander_lab/qualification`, `../tests/qualification`) is the evidence that the engine
and bridge are fit for this; it is never edited.

## Current guidance

| Document | What it is |
|---|---|
| `PROJECT_MISSION.md` | Governing mission and gates |
| `STUDIO_CHARTA_V2.md` | Studio charter v2 (the Owner accepted only its §5, Q1 to Q11); required reading with the decision register |
| `STUDIO_AGENT_ONBOARDING.md` | Entry page for another agent: reading order, surface map, shared files, checks, traps, handover |
| `OWNER_DECISIONS_STUDIO_20261118.md`, `OWNER_DECISIONS_STUDIO_20261112.md`, `OWNER_DECISION_STUDIO_BUILD_PLAY_SIMULATE_20261110.md`, `OWNER_DECISION_SIX_PLAYER_MAX_20261108.md` | Owner decisions for the Studio; `OWNER_DECISIONS_STUDIO_20261118.md` with its older part `OWNER_DECISIONS_STUDIO_20261112.md` is the decision register (required reading), its section 6 holds the rules carried over from the archived scope, plan and roadmap (PLAY 2–6 seats subject to E16, SIMULATE 2–8 seats under E18, default 4, measurements remain pre-qualification, simulation never a tier-list weight, evidence with maturity R0–R3, E15 Q1) |
| `OWNER_DECK_FOCUS_CURRENT.md` | Owner-deck work focus: Chulane only |
| `archive/superseded/STUDIO_TARGET_SCOPE.md` | Target scope merged with PR #1510; superseded by the scope (now archived) and the decision register |
| `STUDIO_DECKBUILDER.md`, `STUDIO_GAME_VIEWER.md`, `DECKBUILDER_DATA_1205.md` | Deck builder, spectator page and data design |
| `STUDIO_OWNER_PC_SETUP.md`, `STUDIO_ABNAHME_PROTOKOLL.md` | Owner-PC setup prerequisites, preflight and fillable acceptance protocol (AK-1 to AK-8) |
| `STUDIO_START_EINFACH.md` | One-click start for the Owner (`Studio starten.cmd`): the eight steps and what each red or yellow line means |
| `STUDIO_TAM_PREISE.md` | Owner guide to the TAM purchase prices (#1637): entered Cardmarket prices, the Cardmarket price guide download, the Scryfall approximation, spot check |
| `STUDIO_WEB_BUILD.md` | Web version of the Studio (BUILD without PLAY and SIMULATE, Python in the browser, static files behind an access gate): design, build, publishing, limits |
| `STUDIO_STATE_EXPORT_FORMAT.md` | Export format `studio-user-state-1` of the Studio user state: backup, migration path, round-trip check (#1668) |
| [Handover register 2026-12-14](analysis-reports/handover-register-20261214.md) | Dated inventory of canonical inputs in this repository vs. deliberately local/private material, with hashes and gates (Refs #1656, #2108) |
| [TAM/Chulane research judgments 2026-12-13](analysis-reports/tam-chulane-judgments-2026-12-13.md) | Canonical provisional judgments ZIP, manifest, counts; no live tier list (Refs #2108) |
| [Studio comparison regression evidence](analysis-reports/studio_large_table_compare_2149_20261209.md) | Dated large-table comparison audit and handoff (Refs #2149) |
| [PLAY controls at medium widths](analysis-reports/studio_play_mid_width_2157_20261209.md) | Synthetic five- and six-seat viewport measurements (Refs #2157) |
| [PLAY recorded damage evidence](analysis-reports/studio_recorded_damage_2167_20261209.md) | Archived damage-tape coverage and postgame projection (Refs #2167) |
| `STUDIO_BRIDGE_GATE_TOOLING.md` | Bridge and gate tooling used by the Studio, with the fixed reference set of the Studio bridge gate |
| `CURRENT_EXECUTION_AUTHORITY.md` | Who runs what, at which effort (with `AGENTS.md` §6–§8) |
| `CI_WHICH_CHECK_RUNS_WHEN.md`, `CI_GATES_IMPROVEMENT_PLAN_20261112.md` | Which check starts when; open CI points |
| `claude/REPIN_RUNBOOK.md` | How the engine pin is moved |
| [`knowledge/`](knowledge/README.md) | What the agents learned, by topic: engine and bridge, measuring and pilots, ratings, Studio. Read the page of your topic before you start, extend it in the pull request that found something out |
| `claude/SESSION_PLAYBOOK.md` | Session know-how |
| `engine_setup.md`, `engine_troubleshooting.md` | Install and run the engine (Python setup: `../README.md`) |
| `engine_adapter_protocol.md` | Bridge protocol (schema: `../schemas/engine_adapter_protocol.schema.json`) |
| `DECK_VARIANT_WORKFLOW.md`, `CUSTOM_DECKS.md`, `PRECON_VALIDATION.md`, `CARD_COVERAGE.md`, `coverage/` | Deck variants, own decks, precon and card coverage measurements |
| `performance/` | Dated measurement reports of speed and determinism; each header names pin and commit. Raw data named there is in the Git history up to `a2b9b345819c461f099e9870997cd1cb42857b5d`, except files a sealed record names |
| `research/`, `studio/`, `analysis-reports/` | Data-derived reports, source catalogs, and code/analysis reports (including the [large-pod usability review](analysis-reports/large_pod_usability_20261208.md)) behind the Studio's data pipeline |
| `EVIDENCE_INDEX_REQUIREMENTS.md`, `RETENTION_AND_LIFECYCLE_POLICY.md` | Evidence index schema and retention policy |
| `architecture/`, `architecture_freeze_20261010/`, `owner_decision_*/`, `engine_strategy_*/` | Architecture direction and the decisions that fixed it (XMage only) |

Several dated directories (`af09_*`, `architecture_freeze_readiness_*`, `final_prefreeze_*`,
`workstream_*`, `*_erratum_*`, `J_P*.json`, ...) stay in place because a test, script, workflow
or machine-read sealed record reads them by path. They are records of the sealed epoch, not
guidance.

## Archive

`archive/` keeps a short note per removed topic, records of old Owner decisions and frozen
results, as provenance only (`archive/README.md`). Everything else that was archived is in the
Git history; the archive README names the commit.
`archive/superseded/` holds the former binding Studio scope, the simulator plan and the
roadmap of 2026-11-12 (`archive/superseded/STUDIO_SCOPE.md`,
`archive/superseded/STUDIO_PLAN_SIMULATOR.md`,
`archive/superseded/STUDIO_ROADMAP_20261112.md`), archived by the Owner answer 8a of
2026-11-21; their binding rules are in `OWNER_DECISIONS_STUDIO_20261118.md`, section 6.

Selection is reproducible: `python scripts/classify_docs.py` (plan),
`--inventory FILE` (every document with class and anchor) and `--check`.
