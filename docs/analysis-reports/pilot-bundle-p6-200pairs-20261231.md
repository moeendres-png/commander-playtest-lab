# P6 5-Fix Pilot Strength Bundle Duel Report (2026-12-31)

- **Evidence classification:** `SIMULATED_RESULT` (not a qualification).
- **Pre-registration:** `#2509` comment `8248945699` (posted before game 1; 200 fresh pairs, no peeking / no interim decision).
- **Verdict:** **`UNDECIDED`** — **code change discarded per `AGENTS.md` §4** ("Did not help" is a valid result; only proven gains are kept).

## Provenance

| Field | Value |
| --- | --- |
| Base arm | `3e0e53ca5cc1d7b6b6cc60771ccef13af5eb6470` (`main`, clean) |
| Candidate arm (discarded) | `e08e3e31749700ca8314c0399b3858264acd6b9c` (local branch `feat/pilot-bundle-p6`, 624/624 pilot unit tests PASS, `mypy` 0 issues, `ruff` 0 issues; branch deleted after measurement) |
| XMage engine pin | `31e529117ac48124f62da7612f48dda6cea7db75` |
| Bridge JAR SHA-256 | `10e8859899cd7531f0a013c53d3d618ebf097e31e36af1978a91af36c070c934` |
| Warm H2 DB parity | Identical pre-warmed `.runtime/engine/db` copied into both worktrees |
| Table & seeds | 4 seats, `data/decks/precons`, swapped seats via `scripts/pilot_duel.py run`, 200 fresh pairs (`hash:p6-20261231-00:16` .. `hash:p6-20261231-11:16` plus `hash:p6-20261231-12:8`; blocks 10 and 11 split into exact 8+8 halves to stay within the 600 s shell limit without changing a single seed) |

## Candidate 5-Fix Bundle Tested (Discarded)

1. **Un-invert stack-response priority** (`priority.py`, `agents/pilots.py`): suppress Pass's `flexible_interaction` bonus and waive the proactive `-0.7` reserve penalty when responding to an opponent's spell/ability on the stack.
2. **Instant protection & temporary combat-trick timing** (`full_game_pilot_views.py`): extend timing hold gates from activated abilities to instant-speed protection, fogs, and temporary combat tricks.
3. **Deterministic library/exile/scry selection** (`choices.py`, `full_game_pilot_views.py`): score library, exile free-cast, and Scry/Surveil candidates instead of flat `0.0`.
4. **Hand/hold-color-aware generic mana payment tie-break** (`payment.py`): prefer spending surplus mana colors before scarce colors needed by held instants and castable follow-up spells.
5. **Value-aware attack trades & 21-commander-damage lethal** (`full_game_pilot_views.py`): replace flat `+0.15` trade score with blocker-vs-attacker value comparison and detect 21-commander-damage lethal.

## Combined 200-Pair Result (`scripts/pilot_duel.py report`)

| Metric | Value |
| --- | --- |
| Pairs evaluated | **199 / 200** (`pairs_left_out = 1`) |
| Failed games | **1 / 400** (`new: 1`, `base: 0`, `unknown: 0`) |
| Candidate win share | **51.76 %** |
| 95 % bootstrap CI | **[48.24 %, 55.28 %]** (contains 50 %) |
| Pair points (`2.0` new : `1.0` split : `0.0` base) | **30 : 146 : 23** |
| Exact two-sided sign test | `p = 0.4101` |
| Official `pilot_duel.py report` verdict | **`UNDECIDED`** |

### Failed Game Detail (`new` arm)

- Seed `496098316`, leg `1` (`new_seats: [3, 4]`), decks `2026_doom_prevails_collector_s_edition`, `2022_cabaretti_cacophony`, `2025_counter_intelligence`, `2014_built_from_scratch`, wall time `60.89 s`:
  `FullGameConformanceError: engine failed: ENGINE_FAILURE [ENGINE_FAILURE, XMAGE_ACTION_EXECUTION_FAILED] (diagnostics sha256:591781d9a67d0ed2)`.

## Decision & Lesson

- **Decision:** Reverted / discarded cleanly (`feat/pilot-bundle-p6` never merged and local branch deleted). Neither the statistical bar (`NEW_STRONGER`, 95 % CI strictly > 50 %, `p < 0.05`) nor the zero-new-failures bar was met.
- **Lesson:** Five individually well-motivated, unit-tested local heuristic fixes (624/624 unit tests passing) produced at most a small, statistically unprovable shift (~+1.8 pp, 30:23 with 146 splits) across diverse 4-player precons while surfacing 1 rare `XMAGE_ACTION_EXECUTION_FAILED` edge case. Meaningful step-changes in 4-player Commander pilot strength likely require deeper multi-action turn planning or lookahead rather than additional local scoring weights.
