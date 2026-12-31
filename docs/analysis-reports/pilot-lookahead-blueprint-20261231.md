# Blueprint: Structural 4-Player Commander Pilot Improvements & Engine-Bridge Lookahead

- **Date:** 2026-12-31
- **Status:** Architecture & empirical research blueprint (research report only; no pilot or engine code modified)
- **Evidence classification:** Empirical trace findings are `SIMULATED_RESULT` (non-qualification); architectural feasibility findings are `CODE_DERIVED`; latency projections for Phases 2–3 are `MODELED`.
- **Source lock:**
  - Repository head: `2d68a18e2` (post-P6 report merge `#2665` / `#2666`)
  - XMage engine pin: `31e529117ac48124f62da7612f48dda6cea7db75`
  - Installed bridge JAR SHA-256: `10e8859899cd7531f0a013c53d3d618ebf097e31e36af1978a91af36c070c934` (with companion AppCDS archive)
  - Prior benchmarks referenced:
    - P6 5-fix local heuristic bundle (`docs/analysis-reports/pilot-bundle-p6-200pairs-20261231.md`): `199/200` pairs, `51.76 %` win share, 95 % CI `[48.24 %, 55.28 %]`, `p = 0.4101`, `30:146:23`, 1 `XMAGE_ACTION_EXECUTION_FAILED` (seed `496098316`), verdict **`UNDECIDED`** (discarded).
    - Historical engine lookahead `#2483` (commit `2dd21d5f5`, kept in history via `5685d5bc0`, not applied; `docs/knowledge/messen-und-piloten.md`): 4-turn rollouts over 40 pairs yielded `48.8 % [37.5 %, 60.0 %]` at roughly `7x` game wall time.
    - Historical restart-based lookahead `#2036` (`docs/analysis-reports/lookahead_2036_20261130.md`, pin `f4d12f6e`): single seed-7 search point took `1.545x` game time (`37.687 s` vs `24.391 s` with 3 workers) with flat 1-ply proxy scores `[0.6, 0.4, 0.6, 0.6]`.

---

## Executive Summary

Incremental local weight tweaks hit diminishing returns in P6 (`+1.76 pp` point estimate, `UNDECIDED` across 199 pairs), while earlier full-rollout lookahead (`#2483`) failed for two structural reasons: **flat board scoring** and **expensive 4-turn noisy rollouts that redetermined opponents' real unseen decklists**.

Mining **7,410 real decision frames** across 3 captured Chulane-vs-precon games reveals that:

1. **87.7 % of priority decisions** (`4,721 / 5,382`) have zero non-mana options (pass or float mana only). True multi-option tactical forks represent only **4.6 % of priority decisions** (`249 / 5,382`, or `3.36 %` of all decisions). Combat declarations add `5.74 %` (`425 / 7,410`). **Only ~9–11 % of decisions warrant search or planning.**
2. High-severity, repeatable **structural blunders** appear immediately even in 2.5 games:
   - **Graveyard / selection blindness:** `Angel of Indemnity` reanimated a `Mountain` over `Drumbellower`, `Serra Paragon`, `Teshar, Ancestor's Apostle`, `Augusta, Order Returned`, `Mind Stone`, `Lotus Field`, and `Anger` (14 options).
   - **Self-bounce / commander-engine sequencing:** `Shrieking Drake` cast twice with no Chulane and no other creature on board (burning `{U}` and tempo twice to bounce itself); later on T43 (Round 11) with Chulane on board and 12 untapped mana, `Shrieking Drake` was offered 3 times and chosen 0 times while the pilot stacked `Oracle of Mul Daya` + `Crop Rotation` (sacrificing its sole basic `Island` out of 11 lands, keeping 5 `Forest`s) + Chulane `{3},{T}` bounce + `Lander Token` activation 5 items deep.
   - **Unpayable multi-step mana payments & solver blowups:** `Scion of Calamity` (`{3}{G}{G}`) and `Ao, the Dawn Sky` (`{3}{W}{W}`) were cast with zero green/white lands on board (`4` total `cancel_mana_payment` events); five consecutive `Scion of Calamity` payment frames on T33 consumed **`1,993 ms`** (`1,128.44 ms` max — `700x` mean `1.61 ms/dec`, **30 %** of Game 101's Python CPU time).
   - **Context-blind instant timing & floating mana waste:** `Veil of Summer` cast on Chulane's own main phase with only own `Loran of the Third Path` and `Psychosis Crawler` trigger on stack; `54` floating-mana pass/step-drain events and `55` standalone priority `mana_ability` picks across Games 101 and 202 (e.g., spending floating `{C}` on `Sunscorched Divide` with an empty hand).
   - **Combat & triggered-keyword blindness:** Chulane (`2/4`, controller at `38` life) blocked `Bellowing Aegisaur` (`3/5` with *Enrage* — buffing every other Seat 4 creature with `+1/+1` counters without killing it); Seat 3 (`9` life) stacked all 4 blockers (`13/11` total) onto a single `2/2` `Psychosis Crawler`.
3. **Engine-bridge lookahead is feasible without weakening `AGENTS.md` §2 or §5**, provided it uses **hidden-zone blanking** (never reshuffling opponents' real unseen decklists or exposing face-down identities) and **bounded 1-ply / own-turn public-state probes** instead of multi-turn rollouts. Several concrete bridge isolation defects exist today (`GameImpl.copy()` shares `game.id`; `XmageFullGameStateRedactor.endZoneFullLook()` clears across all games; `recordLibraryShuffle` lacks `isSimulation()` guard) and must be fixed before any in-JVM probe runs.

---

## 1. Empirical Partielog Blunder Mining

### 1.1 Capture Setup & Scope Limits

- **Driver:** `XmageFullGameRunner` (full-game lane, `private_card_repository=True`, AppCDS enabled, `deck_plan=True`).
- **Pod (4 seats, fixed seating):**
  - Seat 1: `data/decks/deckbau/chulane_current.json` (`Chulane, Teller of Tales`)
  - Seat 2: `data/opponents/hosts_of_mordor_precon.json` (`Sauron, Lord of the Rings`)
  - Seat 3: `data/opponents/lorehold_spirit_precon.json` (`Quintorius, History Chaser`)
  - Seat 4: `data/decks/precons/2023_veloci_ramp_tor.json` (`Pantlaza, Sun-Favored`)
- **Seeds:** `101`, `202`, `303` (single 3-game JVM batch under a `120 s` wall-clock cap).
- **Honest truncation disclosure:** The `120 s` timeout fired while Game 303 was at XMage Turn 17 (Round 5). All three compressed streams lacked end-of-stream gzip trailers, yielding **complete, valid JSONL prefixes** totaling **7,410 decisions** (note: XMage turn numbers count individual player turns, so T44 = table Round 11):
  - **Game 101:** `3,619` decisions, reached T44 (Round 11) `combat/first_combat_damage`; Seats 2 (`-16`) and 3 (`0`) eliminated, Seat 1 at `18` life (`20` permanents), Seat 4 at `38` life (`32` permanents); Python CPU `6.628 s`.
  - **Game 202:** `3,076` decisions, reached T44 (Round 11) `combat/declare_blockers`; Seats 1 (`-23`) and 2 (`-5`) eliminated, Seat 3 at `2` life (`32` permanents), Seat 4 at `14` life (`25` permanents); Python CPU `4.818 s`.
  - **Game 303:** `715` decisions, reached T17 (Round 5) `combat/declare_attackers`; all seats alive (`41/38/40/40`); Python CPU `0.460 s`.

### 1.2 Decision-Class & Hotspot Distribution (`N = 7,410`)

| Decision Class | Count | Share | Discretionary (`>1` opt / non-forced) | Python CPU Sum | p50 (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `priority` | 5,382 | 72.63 % | 3,102 (57.6 %) | 5,911.8 ms | 1.01 | 3.30 | 17.42 |
| `mana_payment` | 1,052 | 14.20 % | 1,050 (99.8 %) | 3,126.6 ms | 0.76 | 3.01 | **1,128.44** |
| `declare_attacker` | 252 | 3.40 % | 252 (100.0 %) | 744.2 ms | 2.38 | 6.99 | 15.36 |
| `declare_blocker` | 173 | 2.33 % | 173 (100.0 %) | 505.3 ms | 0.92 | 13.41 | 42.89 |
| `target` | 161 | 2.17 % | 130 (80.7 %) | 740.5 ms | 3.53 | 11.66 | 22.64 |
| `choose_use` | 124 | 1.67 % | 124 (100.0 %) | 219.8 ms | 1.63 | 2.78 | 7.75 |
| `choice` | 93 | 1.26 % | 93 (100.0 %) | 362.4 ms | 0.64 | 7.60 | 108.91 |
| `trigger_order` | 70 | 0.94 % | 70 (100.0 %) | 111.6 ms | 1.42 | 2.67 | 3.73 |
| `choose_object` | 55 | 0.74 % | 37 (67.3 %) | 125.9 ms | 2.03 | 5.22 | 6.84 |
| `mode` | 18 | 0.24 % | 17 (94.4 %) | 31.8 ms | 1.66 | 3.92 | 3.92 |
| `mulligan` | 16 | 0.22 % | 16 (100.0 %) | 8.7 ms | 0.41 | 2.84 | 2.84 |
| `multi_amount` | 10 | 0.13 % | 0 (0.0 %) | 12.4 ms | 1.12 | 2.65 | 2.65 |
| `announce_x` | 3 | 0.04 % | 3 (100.0 %) | 3.6 ms | 1.20 | 1.20 | 1.20 |
| `replacement_effect` | 1 | 0.01 % | 1 (100.0 %) | 1.2 ms | 1.21 | 1.21 | 1.21 |
| **Total** | **7,410** | **100.00 %** | **5,068 (68.4 %)** | **11,906.0 ms** | — | — | **1,128.44** |

**Priority tactical-fork breakdown (`N = 5,382`):**

| Subclass | Count | Share of `priority` | Share of All Decisions | Lookahead Relevance |
| --- | ---: | ---: | ---: | --- |
| 0 non-mana options (pass / float mana only) | 4,721 | 87.7 % | 63.7 % | None (never probe) |
| 1 non-mana option (cast/activate vs pass) | 412 | 7.7 % | 5.6 % | Stack/timing probe only when stack non-empty |
| `>=2` non-mana options (true multi-action fork) | **249** | **4.6 %** | **3.4 %** | **Primary planner / search target** |
| Non-empty stack & `>=1` non-mana option | **169** | **3.1 %** | **2.3 %** | **Primary stack-resolution probe target** |

> Note: Python pilot CPU averages `1.61 ms/dec` (`~4.5 s` per full 3,000-decision game across all 4 seats), so **engine JVM time + JSONL IPC dominate current wall time (~10–15 s/game per seat equivalent, or ~12–20 s/game with AppCDS on warm H2)**. Even minor solver blowups (`1,993 ms` in one turn) immediately distort throughput.

### 1.3 Ranked Concrete Structural Blunders (with Exact Trace Quotes)

> False-positive check performed: `Augusta, Order Returned` exile prompts (`21` of `22` graveyard prompts across Games 101–202) say *"each player exiles a card from their graveyard. When one or more nonland cards are exiled this way, put that many +1/+1 counters on target attacking creature."* Exiling `Mountain`/`Plains` there is **not** a blunder and is excluded below.

#### Blunder Class 1 — Unpayable Mana Attempts, Standalone Mana Taps & Floating-Mana Waste
- **Observed counts:** `4` `cancel_mana_payment` events (`3` in Game 101, `1` in Game 202); `55` standalone priority `mana_ability` picks (`31 + 24`); `54` floating-mana pass or step-drain events (`33 + 21`); `7` slow decisions `>50 ms` (5 of 7 on one unpayable cast).
- **Root cause:** `full_game_pilot_payment_plan.py` explores up to `_NODE_CAP = 20000` states without a cheap color-reachability pre-check, while `priority.py`'s `needs_mana_first` path taps lands one-by-one into priority without verifying the whole sequence or hand utility.
- **Exact quotes:**
  - **Game 101, T33 (R9), Seat 2 (`idx 2127–2134`):** Attempted `Scion of Calamity` (`unpaid={3}{G}{G}`) while Seat 2's mana-producing lands were `['Frostboil Snarl', 'Swamp', 'Sunken Hollow', 'Smoldering Marsh', 'Mountain', "Rogue's Passage"]` (zero green). Tapped 6 lands into `pool={'b': 3, 'r': 2, 'c': 1}`, hit `unpaid={G}{G}`, chose `Cancel mana payment`. The 5 solver frames took **`1,128.44 ms`, `467.84 ms`, `234.33 ms`, `107.65 ms`, `54.75 ms`** (`1,993 ms` total — **30.1 %** of Game 101's Python CPU).
  - **Game 202, T28 (R7), Seat 2 (`idx 1587–1593`):** Attempted `Ao, the Dawn Sky` (`unpaid={3}{W}{W}`) while holding `Command Tower` unplayed in hand and controlling only `['Swamp', 'Swamp', 'The Black Gate', 'Underground River']` (zero white). Tapped 4 lands into `pool={'b': 2}`, hit `unpaid={W}{W}`, chose `Cancel mana payment`.
  - **Game 202, T25 (R7), Seat 3 (`idx 1339–1343`):** Cast `Fellwar Stone`, tapped `Sol Ring` (`{C}{C}`), spent 1 `{C}`, then with `hand=[]` activated `Sunscorched Divide — {1}, {T}: Add {R}{W}` to convert floating `{C}` into `{R}{W}`, then passed `precombat_main` and lost both mana moving to `begin_combat`.
- **Structural fix:** Multi-step mana feasibility check before casting (and fast color-set upper-bound pruning before backtracking in `full_game_pilot_payment_plan.py`), plus suppressing floating mana conversion when no affordable spell/ability uses those colors.

#### Blunder Class 2 — Engine-Piece Anti-Sequencing & Missed Chulane Bounce Loops
- **Observed counts:** `2 / 2` premature `Shrieking Drake` casts without Chulane or any creature payoff (Game 202); `1` major multi-action sequencing collapse on Chulane's biggest turn (Game 101 T43, `Shrieking Drake` offered `3` times / picked `0` times); `3` Chulane `{3},{T}` bounces firing into active stacks or suboptimal targets.
- **Root cause:** Greedy single-action utility scoring sees `Shrieking Drake` as a `1`-mana creature regardless of whether any cast/ETB payoff exists, and evaluates `Crop Rotation`, Chulane `{3},{T}`, and `Lander Token` independently instead of sequencing an own-turn line.
- **Exact quotes:**
  - **Game 202, T11 (R3) & T19 (R5), Seat 1 (`idx 450–462`, `954–976`):** With Chulane still in the command zone and no other creature on board, Seat 1 played `Exotic Orchard` (T11) / `Sungrass Prairie` (T19) and cast `Shrieking Drake`, forcing trigger `Select a creature you control -> ['Shrieking Drake']` (only legal option). Tempo wasted twice in the first five rounds.
  - **Game 101, T43 (R11), Seat 1 (`idx 3460–3508`):** Chulane on board, `12` untapped mana sources, hand `['Felidar Retreat', 'Shrieking Drake', 'Environmental Scientist', 'Lonis, Cryptozoologist', 'Crop Rotation']`. Pilot cast `Oracle of Mul Daya`, immediately stacked `Crop Rotation` on top (sacrificing its **only `Island`** among `11` lands while controlling `5` `Forest`s and `2` `Plains`, fetching `Sungrass Prairie`), tapped `Plains`/`Plains`/`Temple of Mystery` into priority to stack Chulane `{3},{T}` bouncing `Horizon Explorer`, then tapped `Command Tower` + `Exotic Orchard` to stack `Lander Token` `{2},{T}` — **5 items on the stack**, `Shrieking Drake` (`{U}` = draw + land drop loop with Chulane) **0 casts across 3 offers**.
- **Structural fix:** Multi-action main-phase sequence planner (Phase 1 beam over legal cast/land/bounce sequences) that models *play-then-trigger* synergy (`Chulane` + `Shrieking Drake` + `Oracle` / `Felidar Retreat` / `Lonis`), preserves scarce basic types on `Crop Rotation` sacrifice, and suppresses self-bounce casts with zero engine payoff on board.

#### Blunder Class 3 — Context-Blind Stack-Response & Instant-Timing Errors
- **Observed counts:** `41` passes on opponent stacks with non-mana options (`32` Chulane, mostly `Lander Token`); `1` glaring self-stack `Veil of Summer` waste in Game 101; `1` main-phase `Path to Exile` hold across 13 opportunities (Game 303 S4 T9–T14 until `Angel of Finality` ETB trigger); `1` proactive own-upkeep `Swords to Plowshares` on `Guttersnipe` (Game 101 T10 S3).
- **Exact quotes:**
  - **Game 101, T32 (R8), Seat 1 (`idx 2011–2014`):** On Chulane's own `precombat_main` (`Active = True`), with stack containing only `['stack ability (Whenever you draw a card, each opponent loses 1 life.)', 'Loran of the Third Path']` (zero opponent spells or abilities), pilot cast **`Veil of Summer`** (`{G}`), leaving `Cloudblazer`, `Erdwal Illuminator`, and `Horizon Explorer` unplayed.
  - **Game 101, T33 (R9), Seat 2 (`idx 2135–2136` / repeat tracker):** Repeated `Shelob, Dread Weaver` activation `3` times on the identical stack window before passing (`repeats=4`, triggering repeated-window behavior).
- **Structural fix:** Distinguish *reactive* stack-protection instants (counterspells, hexproof/uncounterable protection like `Veil of Summer`, fogs) from proactive threats using public stack controller identity — never cast protection onto an own-only stack unless protecting against a live opponent spell/ability.

#### Blunder Class 4 — Graveyard / Recursion / Tutor Value Blindness
- **Observed counts:** Verified recursion blunder on `Angel of Indemnity` (`1 / 1` non-`Augusta` reanimation prompt in trace); plus `4` multi-action main-phase passes with affordable spells (`Game 303 T10 S1` skipped `Shattered Acolyte` with `2` untapped mana and `Forest` in hand).
- **Exact quote:**
  - **Game 101, T26 (R7), Seat 3 (`idx 1412`):** `Angel of Indemnity` trigger (`Select a permanent card with mana value 4 or less from your graveyard`, `14` options):
    `['Drumbellower', 'Mountain', 'Mind Stone', 'Anger', 'Rugged Prairie', 'Lotus Field', 'Serra Paragon', 'Currency Converter', 'Excava, the Risen Past', 'Plains', "Teshar, Ancestor's Apostle", 'Plains', 'Augusta, Order Returned', 'Mountain']`.
    Seat 3 already had `4` lands across `7` permanents — pilot picked **`Mountain`**, leaving `Drumbellower`, `Serra Paragon`, `Teshar, Ancestor's Apostle`, `Augusta, Order Returned`, `Lotus Field`, `Mind Stone`, and `Anger` in the yard.
- **Structural fix:** Route `target` / `choose_object` prompts that return/reanimate permanents (`from your graveyard`) through role- and mana-value-weighted permanent evaluation instead of flat/name-order selection (and strictly separate `exile` cost/opponent-choice prompts like `Augusta`).

#### Blunder Class 5 — Combat Keyword, Commander-Defense & Multi-Blocker Overcommit Errors
- **Observed counts:** `252` `declare_attacker` decisions, `173` `declare_blocker` decisions; `3` held attackers against an open opponent (`Game 101 T26 S3`: `Angel of Indemnity`, `Relic Retriever`, `Spirit Token` vs Seat 1 at `34` life); `7` Chulane zero-block decisions; `1` severe Enrage blunder; `1` 4-for-1 blocker pile-on.
- **Exact quotes:**
  - **Game 101, T27 (R7), Seat 1 (`idx 1537`):** At **`38` life**, Seat 1 blocked attacking **`Bellowing Aegisaur` (`3/5`, *Enrage — Whenever dealt damage, put a `+1/+1` counter on each other creature you control*)** with its **commander `Chulane, Teller of Tales` (`2/4`)**. Chulane failed to kill Aegisaur and dealt `2` damage directly into *Enrage*, permanently buffing Seat 4's entire board to save 3 life.
  - **Game 101, T32 (R8), Seat 3 (`idx 2083–2086`):** At `9` life, Seat 3 assigned **all four blockers** (`Angel of Indemnity 5/5`, `Relic Retriever 2/1`, `Spirit Token 3/2`, `Venerable Warsinger 3/3` — `13` total power) onto a single `2/2` `Psychosis Crawler`, while `n_opts=1` sequentially committed each blocker without recognizing `Angel of Indemnity` alone already killed it cleanly.
  - **Attack spread (Game 202 S3):** `15` attacks vs Seat 1, `22` vs Seat 4, `10` vs Seat 2 — moderate focus drift across non-archenemy tables.
- **Structural fix:** Evaluate combat on *joint attacker/blocker assignments* rather than per-creature greedy prompts, penalize damaging *Enrage*/damage-triggered creatures unless lethal, protect engine commanders from non-lethal blocks at healthy life totals, and apply **Phase 2 1-ply combat probes** to resolve keywords/triggers accurately under XMage rules.

---

## 2. Engine-Bridge Lookahead Feasibility & Architecture

### 2.1 Existing Bridge & XMage Codebase Audit (`CODE_DERIVED`)

| File (Lines) | Relevant Role | Critical Lookahead Finding |
| --- | --- | --- |
| `engine-bridge/.../XmageGameManager.java` (`1,744`) | Legacy Protocol-2 lane (`buildPrincipalState` delegates to `XmageFullGameStateRedactor.actorView`). | Not the production full-game lane. Note latent fallback (lines 1545–1549) computing `landsPerTurn - landsPlayed` directly from `managed.players` if `land_plays_remaining` is missing; keep probes strictly on the full-game lane. |
| `engine-bridge/.../XmageFullGameSession.java` (`1,519`) | Production full-game lane: single `engineThread` parked on `XmageFullGameDecisionController`; `releaseStaticGameRecords()` cleans redactor + RNG tape. | Clean natural pause point while `controller.pendingDecision() != null` — the real `Game` is completely quiescent while external pilot decides, making synchronous copy-and-probe safe *if* static maps are isolated. |
| `engine-bridge/.../XmageFullGameStateRedactor.java` (`1,125`) | Sole entitlement projection (`actorView`, `publicView`). Holds 6 static maps keyed by `game.getId().toString()`: `ZONE_FULL_LOOK`, `ZONE_LOOK_CARDS`, `RESTORED_FACE_DOWN_IDENTITIES`, `OBSERVED_CARDS`, `LIBRARY_SHUFFLE_EPOCHS`, `LOSS_PLACEMENTS`. | **Two live isolation bugs for probes:** (1) All 6 maps key by `game.getId().toString()`, colliding with `realGame.copy()` (`GameImpl` keeps `this.id = game.id`). (2) `endZoneFullLook(Player, Player)` (lines 357–370) iterates over `ZONE_LOOK_CARDS.values()` and `ZONE_FULL_LOOK.values()` **globally across all games**, so a probe closing a look window would wipe the live game's grants. (3) `recordLibraryShuffle` lacks `game.isSimulation()`. |
| `engine-bridge/.../XmageFullGameActionProjection.java` (`909`) | Strict action projection (`project`) and allow-listed response validation (`toDecisionResponse`). | Reusable verbatim inside probes: no raw engine objects escape, no undeclared targets/modes can be smuggled. |
| `engine-bridge/.../XmageRulesRngResultTape.java` (`187`) | Orchestration HMAC tape of library shuffle permutations, keyed by `game.getId().toString()`. | Already skips `game.isSimulation()` in `beforeShuffle` (line 111) and `afterShuffle` (line 120). Requires `simulation = true` on probe copies (or `gameKey` isolation) so probes never pollute replay tapes. |
| `mage/.../mage/game/GameImpl.java` | Engine copy constructor (`GameImpl(final GameImpl)`), `LAZY_CARD_COPY`, `createSimulationForAI()`, `createSimulationForPlayableCalc()`, `isSimulation()`. | Line 232 sets **`this.id = game.id`**. `LAZY_CARD_COPY` (lines 131, 241–246, 379–393) already exists for zero-eager-copy card maps! **Crucial side effect:** `isSimulation() == true` disables `checkIfGameIsOver()` at line 1287 (and silences combat/stack/phase log output). Probe termination must therefore check `copy.checkIfGameIsOver()` explicitly or run with a separate probe-scoped win check. |
| `mage/.../mage/game/GameCommanderImpl.java` | Subclass copy constructor (lines 45–52). | Copies commander-specific flags (`alsoHand`, `alsoLibrary`, `startingPlayerSkipsDraw`, `checkCommanderDamage`, `castOnlyOneCommanderPerGame`) cleanly. |

**Why the historical `#2483` probe (`XmageLookaheadProbe.java`, `2dd21d5f5`) fell short:**
1. It copied `realGame` **without** `LAZY_CARD_COPY` (`deepCopyObject(game.gameCards)` cloned all 400 cards eagerly on every probe start).
2. It ran **4-turn rollouts** across 3 samples × 3 candidates (`~9` rollouts × `~190–1,200` decisions = massive overhead, `~7x` slower) scored by a coarse linear `board_score` proxy.
3. Its `redetermineHiddenZones()` **pooled and shuffled opponents' real unseen `hand + library` cards** — which **leaks exact unseen opponent decklists** into rollouts (e.g., whether a deck contains specific wipes/counters) and **did not redact face-down permanents or face-down exiled cards** (`copyRestoredFaceDownIdentities` even copied restored face-down identities into the probe!).

### 2.2 Hidden-Information Safety (`AGENTS.md` §5)

**Hard rule:** An engine-side lookahead probe must **never** compute a result whose value depends on any hidden card identity, hidden library order, or face-down identity the deciding principal (`viewer`) is not entitled to see.

**Required design — Hidden-Zone Blanking (NOT real-decklist shuffling):**

1. **Public-information tactical probes (Phase 2 — zero hidden-zone leakage by construction):**
   - On `copy = lazyCopy(realGame)`:
     - **Opponents' hands:** Replace every owned card with an anonymous neutral placeholder card (same count, no text/mana/flash/triggers, *unplayable* stub — or set `hand` cards to non-castable blank tokens of identical count so `hand_count`-dependent P/T like `Psychosis Crawler` / `Maro` / *discard* counts stay exact!). If a specific card was publicly `revealed` or `looked_at` by `viewer` (without subsequent zone departure), that name may optionally remain known in Phase 3; Phase 2 keeps **all opponent hands blank**.
     - **Libraries (all seats, including viewer unless top card is publicly revealed or `granted_library` is active):** Keep `player.isTopCardRevealed()` card pinned at index 0; replace all other hidden library entries with neutral blank placeholder cards (preserving exact `library_count` for mill/library-size effects and `CR 704.5b` checks). Note: viewer's **own** hand and CR 723.4 controlled player's hand remain intact.
     - **Face-down permanents & face-down exiled cards (not entitled to `viewer`):** Strip `RESTORED_FACE_DOWN_IDENTITIES` for unentitled objects (do **not** copy real identities into probe state!) and replace underlying hidden card faces with inert 2/2-or-empty placeholder faces matching public characteristics (`CR 708.4`). If a probe would flip or move an unentitled face-down card to a public zone (triggering `CR 708.9` reveal), **abort the probe and return `probe_status: "HIDDEN_INFO_BOUNDARY"`**!
     - **Static-map isolation:** Introduce `IdentityHashMap<Game, String> PROBE_GAME_KEYS` (prefix `"probe:"`) and route **all** 6 maps in `XmageFullGameStateRedactor` through `gameKey(game)`. Change `endZoneFullLook` to take `Game game` so it only mutates `gameKey(game)`. Guard `recordLibraryShuffle` with `if (game.isSimulation()) return;`. Never emit probe records into `XmageRulesRngResultTape` or `XmageAuditEventLog`.
     - **Mandatory pass-all / no-hidden-action continuation:** Inside a Phase 2 tactical probe, opponents do not cast hidden cards — they execute `pass_priority` (and mandatory triggers/SBAs resolve strictly via XMage!). Thus the probe answers exact Rules questions like *"if I attack/block this way or put this spell on the stack and nobody casts an unseen instant, what is the exact board, life, commander-damage, Enrage-counter, death-trigger, and token state after resolution?"*
     - **Unknown-information disclosure:** Return `hidden_zones_blanked: true`, `assumed_opponent_response: "pass_all"` alongside the delta so Python explicitly accounts for open-mana opponent risk externally (using public board mana + `hand_count`, never hidden hand contents).
   - **Determinism & RNG safety:** Bind an explicit derived `probe_seed` via `XmageRulesSeedBinding.bind(copy, probeSeed)` (isolated `GameRandom`, never touching `realGame.rulesRandom`). If the probe encounters a genuine rules-random event not visible to `viewer` (coin flip, random target, blind cascade/mill beyond pinned top), either return `probe_status: "NON_DETERMINISTIC_EFFECT"` (fail closed to pilot heuristic) or sample `k` seeds over *blanked* zones only.
   - **Mandatory hidden-information adversarial test (`AGENTS.md` §5):** Construct two games identical in all public zones and `viewer`'s hand, differing **only** in (a) opponents' hidden hands, (b) opponents' hidden library orders, and (c) an opponent's unentitled face-down morph/foretell card. Assert the probe response JSON is **byte-identical** between the two games (and fails immediately on a leaking probe).

### 2.3 Rules-Authority Safety (`AGENTS.md` §2) & Studio Bridge Gate (`AGENTS.md` §10)

**Rules-authority contract (`AGENTS.md` §2):**
- The bridge exposes **read-only objective probe RPCs** (e.g., `probe_combat_outcome`, `probe_stack_resolution`, and in Phase 3 `probe_action_sequence`), gated behind a default-off capability/launch flag (`COMMANDER_LAB_LOOKAHEAD_PROBE=0` by default).
- The probe returns **only** structured, normalized **post-resolution public-state deltas** (and `actorView` deltas scoped strictly to `viewer`):
  - `life_delta_by_seat`, `poison_delta_by_seat`, `commander_damage_delta_by_seat`, `eliminated_seats`
  - `permanent_deltas` (entered, died, exiled, returned to hand, tapped/untapped, counter deltas such as `Bellowing Aegisaur`'s `+1/+1` counters!)
  - `hand_count_delta_by_seat`, `graveyard_count_delta_by_seat`, `viewer_draw_count`, `stack_empty`, `terminal_game_over`
  - `probe_status`: `"OK"` | `"HIDDEN_INFO_BOUNDARY"` | `"NON_DETERMINISTIC_EFFECT"` | `"STEP_CAP_HIT"` | `"ENGINE_ERROR"`
- The bridge **never** scores positions, **never** ranks options, **never** selects an option for a seat, and **never** alters the live `Game` object or real `pendingRequest`. Option choice stays 100 % in the out-of-process Python pilot.
- Any `ENGINE_ERROR` or `STEP_CAP_HIT` inside a probe fails closed to `"ENGINE_ERROR"` / `"STEP_CAP_HIT"` (the live game continues unaffected; probe cleanup always joins thread and calls `unregisterProbeGame(copy)` in `finally`).

**Exact Studio Bridge Gate path (`docs/STUDIO_BRIDGE_GATE_TOOLING.md`, `AGENTS.md` §10):**
- **Declared kind:** **`BEHAVIOUR`** (adds opt-in probe RPCs; note that fixing `endZoneFullLook` / `gameKey` isolation changes zero live behaviour when probes are off).
- **Default-off invariance:** With probes disabled by default, run the fixed 36-seed reference set (`scripts/run_real_4p_full_game_smoke.py` pod, seeds `1-36`, `--workers 4 --games-per-jvm 9 --fast --private-card-repository`) on BEFORE (`origin/main` merge base) and AFTER (exact PR head), same pin, different `bridge_jar_sha256`:
  ```text
  scripts/benchmark_xmage_full_games.py compare before.json after.json --expect-games 36 --require-different-jars
  ```
  Expect `identical 36/36` semantic transcript hashes **and** `frames identical 36/36` normalized frame digests (zero failures, zero missing games), plus one `--games-per-jvm 1` AFTER run on `>=6` seeds matching BEFORE.
- **Failing-before tests required for `BEHAVIOUR`:**
  1. Probe RPC test that fails on BEFORE (missing RPC) and proves live game hash/state is untouched after probing.
  2. **Hidden-information invariance test** (§5) that fails if opponent hand, library order, or unentitled face-down identity leaks into probe output.
  3. **Bridge-concurrency / `endZoneFullLook` isolation test** proving a probe cannot clear or mutate live redactor maps.
  4. **Unreached paths:** Document any unreached paths (human seat, `>4` seats, time limits, concede, unimplemented card triggers) explicitly as `UNKNOWN`.
  5. **Gate artifacts:** `bridge_jar_sha256` recorded on all reports; reports carry `BRIDGE_AHEAD_OF_QUALIFICATION` while `engine-bridge/` differs from the sealed qualification source. Do not edit `benchmark_xmage_full_games.py` or transcript-hash code.
  6. **PB-03:** Must run; `NOT_SEALED` (never `PASS`) if failing solely for lack of a new seal; any real failure blocks merge.

### 2.4 Cost & Latency Budget (`MODELED` from Empirical Counts)

Current baseline (Games 101 & 202, ~3,350 decisions/game, warm H2 + AppCDS):
- Python pilot CPU: `~1.61 ms/dec` (`~5.7 s/game` total, or `~3.7 s/game` once the T33 `1.99 s` payment-solver stall is eliminated).
- Engine + IPC + redaction wall time: `~14 s/game` (typical optimized 4-player game reference).
- **Per-decision `Game.copy()` estimate (`MODELED`, to be benchmarked in Phase 2 spike before committing):**
  - Eager `deepCopyObject(gameCards)` (~400 cards) took ~5–15 ms; with **`LAZY_CARD_COPY`** (already in `GameImpl.java`!) + reusing a single `copy` snapshot across `K` candidate branches at one decision point, copy setup should drop to **~1–4 ms** per branch plus **~2–8 ms** to resolve 1 combat step or stack frame on a pass-all continuation (zero IPC round-trips inside Java — unlike `#2483`'s Python-driven `step_lookahead_probe` loop!).
  - **Crucial architectural win vs `#2483`:** Keeping the pass-all resolution **entirely inside the bridge JVM** eliminates 50–1,000 JSONL IPC round-trips per candidate!

**Hotspot-gated budget per game (~3,350 decisions):**

| Hotspot Trigger | Observed Count / 7,410 | Est. / 3,350-dec Game | Candidates (`K`) | Modeled Extra Cost / Probe | Total Extra Time / Game |
| --- | ---: | ---: | ---: | ---: | ---: |
| `priority` with `0` non-mana options | 4,721 (63.7 %) | ~2,135 | 0 (skip) | 0 ms | **0 ms** |
| `priority` with `>=2` non-mana options (Phase 3 own-turn beam) | 249 (3.4 %) | ~112 (top ~50 after heuristic filter) | 3–5 | ~15–30 ms (in-JVM) | **~0.8–1.5 s** |
| `priority` stack non-empty & `>=1` non-mana option (Phase 2) | 169 (2.3 %) | ~76 | 2–3 | ~8–15 ms | **~0.6–1.1 s** |
| `declare_attacker` (Phase 2 joint combat probe) | 252 (3.4 %) | ~114 (once per combat round, ~12–20 rounds!) | 3–6 | ~15–30 ms | **~0.3–0.6 s** |
| `declare_blocker` (Phase 2 joint block probe) | 173 (2.3 %) | ~78 (~12–20 rounds!) | 3–6 | ~15–30 ms | **~0.3–0.6 s** |
| **Combined Phase 2 (hotspots only, in-JVM)** | **~594 (~8.0 %)** | **~110–130 probe calls** | **2–6** | **~8–30 ms** | **~1.2–2.3 s/game (+9–16 %)** |
| **Combined Phase 2 + Phase 3 (bounded own-turn lines)** | **~843 (~11.4 %)** | **~160–180 probe calls** | **3–6** | **~12–40 ms** | **~2.0–3.8 s/game (+14–27 %)** |

Compare **+15–27 % (`~16–18 s/game`)** against `#2483`'s **`+600 %` (`~100 s/game`)** — an **~25x efficiency gain** strictly from eliminating (a) irrelevant 88 % decisions, (b) 4-turn noisy rollouts, (c) Python-to-Java per-step IPC, and (d) eager full-card cloning.

*Caveat:* `LAZY_CARD_COPY` in `GameImpl.copy()` shares `gameCards` references until read; probe code **must** verify thread-safety (safe because the real `engineThread` is parked on `controller` during the entire synchronous probe call, and `copy` is discarded before `controller.submit()` resumes the live game!). Measure real ms/probe on a 10-seed benchmark before enabling Phase 2 in duels.

---

## 3. Concrete 3-Phase Roadmap

### Phase 1 — Zero-Bridge-Change Structural Python Improvements & Turn Planner

- **Scope (Python only; zero `engine-bridge/` changes, zero bridge-gate cost):**
  1. **Fast mana-reachability & solver guard** (`full_game_pilot_payment_plan.py`, `priority.py`): Before invoking backtracking (`_NODE_CAP = 20000`) or offering a spell, check that the multiset of visible untapped/pool sources can cover every colored pip (`{G}{G}`, `{W}{W}`). Eliminates `Scion`/`Ao` cancellations and recovers the `1.99 s` T33 CPU spike immediately.
  2. **Suppress empty-hand / dead floating-mana taps & self-stack protection** (`priority.py`, `full_game_pilot_abilities.py`): Stop converting floating mana (`Sunscorched Divide`) with no castable card; gate reactive protection instants (`Veil of Summer`, hexproof/uncounterable) so they do not fire on own-only stacks.
  3. **Graveyard recursion & `choose_object` value ranking** (`choices.py`): Score graveyard-to-battlefield / graveyard-to-hand picks (`Angel of Indemnity`, `Sevinne's Reclamation`) by card value/roles/synergy instead of picking lands; keep exile-cost prompts (`Augusta, Order Returned`) strictly distinct.
  4. **Commander/engine-aware multi-action own-turn planner (Python sequence beam, depth 2–4):** At `priority` forks (`>=2` non-mana options, empty stack, own main phase — `3.4 %` of decisions), simulate abstract *known-hand + board + command-zone* mana/land/trigger sequences (e.g., *play land -> cast Chulane -> cast Shrieking Drake -> bounce & recast -> trigger land drops*; *preserve scarce basic types on `Crop Rotation`*; suppress payoff-less `Shrieking Drake` casts). Output the first legal action of the highest-valued sequence (validated strictly against engine-offered `legal_options`).
  5. **Joint combat & keyword heuristic upgrades** (`combat.py`, `full_game_pilot_views.py`): Penalize damaging *Enrage*/damage-triggered blockers with non-lethal power (and protect commanders at healthy life); track cumulative damage assigned to each attacker across sequential `declare_blocker` asks so `4` blockers stop piling onto one `2/2`.
- **Expected ROI:** High (directly eliminates all 5 empirically mined blunder classes + cuts Game 101 Python CPU spikes by ~30 %; **zero bridge latency tax**).
- **Risk:** Low–Medium (planner abstractions can mismodel rare replacement/cost effects — mitigated by validating only against engine-offered options and testing via `pilot_duel.py`).

### Phase 2 — Engine-Bridge Hidden-Zone-Blanked 1-Ply Tactical Probes (`BEHAVIOUR`, Default Off)

- **Prerequisites:** Phase 1 merged or measured; isolated `PROBE_GAME_KEYS` + fixed `endZoneFullLook(Game, ...)` + `isSimulation()` guard on `recordLibraryShuffle` + explicit probe-local `checkIfGameIsOver()` helper + `LAZY_CARD_COPY` microbenchmark (`<10 ms` median probe target).
- **Scope (`engine-bridge/` + Python caller):**
  1. New RPCs `probe_combat_outcome` and `probe_stack_resolution` (default-off behind launch flag; `XmageFullGameJsonlBridge` + `XmageFullGameSession` executing synchronously while live `engineThread` is parked).
  2. Strict hidden-zone blanking (§2.2): anonymous count-preserving placeholders for opponent hands and hidden libraries, stripped `RESTORED_FACE_DOWN_IDENTITIES`, fail-closed `HIDDEN_INFO_BOUNDARY` on unentitled reveals/flips, `NON_DETERMINISTIC_EFFECT` on unseeded/hidden RNG forks.
  3. **Objective public-state delta return payload only** (never scores or selects an option).
  4. Python evaluates combat candidates (solving Enrage, deathtouch, first strike, trample, double strike, lifelink, death triggers, commander damage, and multi-block assignments **exact-per-XMage!**) and stack responses (`Veil of Summer`, removal, counters, combat tricks) using an upgraded **multi-feature board evaluator** (card advantage + mana development + engine permanents + commander-tax-adjusted presence + life/poison/commander-damage lethal proximity — replacing `#2483`'s flat `board_score` proxy!).
- **Expected ROI:** High on combat-heavy and stack-interactive Commander pods (eliminates exact rules misreads Python heuristics can never mirror cleanly without duplicating XMage).
- **Risk:** Medium (bridge `BEHAVIOUR` gate, `LAZY_CARD_COPY` mutation audit, edge cases with card triggers inside `isSimulation() == true`; mitigated by default-off flag, adversarial §5 byte-identity tests, and 36/36 reference set).

### Phase 3 — Bounded Multi-Step Engine-Line Search (Chulane / Tam Focus)

- **Prerequisites:** Phase 2 proven `NEW_STRONGER` (or neutral-with-verified-latency-budget) and upgraded board evaluator validated against Phase 1/2 traces.
- **Scope:**
  - New opt-in `probe_action_sequence` RPC (executing a caller-supplied list of `2..6` priority/target decisions on a single hidden-zone-blanked copy under pass-all opponent continuation, returning the exact post-line delta).
  - Trigger strictly on own main-phase forks (`priority`, empty stack, `>=2` non-mana options, mana `>=3`, known engine/draw/bounce/tutor permanents — `~20–50` calls/game).
  - Enables exact discovery of Chulane bounce/recast land-drop chains (`Shrieking Drake` / `Whitemane Lion` / `Fleetfoot Panther` + `Tatyova` / `Felidar Retreat` / `Lonis` / `Oracle of Mul Daya`), Tam lines (once Tam becomes active target per E29/E31), and multi-spell sequencing before combat.
- **Expected ROI:** Highest ceiling specifically for engine/combo commanders (`Chulane`, `Tam`) where P6-style local weights cannot look past one cast.
- **Risk:** Medium–High (branching factor explosion & risk of overfitting to opponent `pass_all` when opponents hold open mana — mitigated by beam width `<=6`, depth `<=6`, and explicit open-mana interaction risk discount in Python).

---

## 4. Pre-Registered Measurement Design (`AGENTS.md` §4)

Every phase is measured **separately** (never bundled with unrelated changes) so regressions and wins are cleanly attributable:

1. **Pre-registration before game 1:** Post acceptance criterion, exact base/candidate SHAs, engine pin, bridge JAR SHA-256, warm H2 DB parity note, deck pool, and exact seed blocks on the tracking issue / `#2509` before running any duel game.
2. **Primary strength gate (`scripts/pilot_duel.py run`, swapped seats, 4 players):**
   - **Precon generality arm:** **200 fresh pairs** (`400` games, disjoint from `p6-20261231-*` and dev seeds, chunked into `16`-pair blocks on `4` workers / `--seeds-per-jvm 4`, no peeking between blocks).
   - **Commander-engine arm (specifically Phases 1.4 & 3):** Separate **120+ fresh pairs** (`240+` games) with Chulane (`chulane_current.json`, post-E31 baseline) vs 3 varied precons (rotated seats, swapped pilot arms) — because engine-line search gains concentrate in engine decks and can be diluted across random precons.
   - **Acceptance thresholds:**
     - `NEW_STRONGER`: 95 % bootstrap CI lower bound strictly `> 50.0 %`, exact two-sided sign test `p < 0.05`, **0** new candidate-caused `ENGINE_FAILURE` / `XMAGE_ACTION_EXECUTION_FAILED` / timeout regressions vs base.
     - **Wall-time & CPU budget:** Phase 1 `<= +5 %` wall time (target negative via payment solver fix); Phase 2 `<= +25 %` wall time; Phase 3 `<= +50 %` wall time.
     - **Blunder-rate secondary check (non-qualifying diagnostic):** Re-mine 10 fixed dev seeds with `--record` before/after to verify exact reduction in the 5 blunder classes (cancelled payments, self-bounce without payoff, own-stack `Veil`, `Angel of Indemnity` land picks, Enrage/commander blocks) independently of win-rate noise.
3. **Failure handling:** `"UNDECIDED"` or `"Did not help"` discards the change cleanly (`AGENTS.md` §4) and publishes the lesson on `#2509` — never cherry-pick small dev-set wins (recall P6/Package T/Package A/lookahead `#2483`).
