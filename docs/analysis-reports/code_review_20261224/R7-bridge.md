# R7-bridge: engine-bridge main sources, commit 19b4f191c

Every finding is TRACED (code path read end to end in bridge, pinned engine source, Python). Nothing was
executed: no pytest, no Maven, no engine (NOT_RUN). Each BUG needs a test that fails on the BEFORE bridge.
All changes under engine-bridge/ are MATERIAL (AGENTS §10). `B/` = engine-bridge/src/main/java/org/commanderlab/xmage/,
`E/` = Mage/src/main/java/mage/ of the pin.

## P1

### R7-bridge-01 P1 BUG  B/XmageFullGamePlayer.java:906
Spells are cast with `cast(ability, game, false, new ApprovingObject(ability, game))` instead of the engine's
`activateAbility` (E/players/PlayerImpl.java:1712-1749: canActivate -> chooseApprovingObject -> cast(approvingObject)).
The approving object is therefore the spell itself, with the default identifier. Watchers of the kind
`event.hasApprovingIdentifier(X)` never count the use: Muldrotha, Karador, Kess, Serra Paragon, One with the
Multiverse, Lurrus, Gisa and Geralf (CastFromGraveyardOnceWatcher). Scenario: Karador on the battlefield, cast a
creature from the graveyard, the permission is still open, cast a second one in the same turn. Alternative costs
keyed to an identifier (One with the Multiverse) are not found either, so the full cost is asked.
Fix: call `activateAbility(ability, game)` for spells, keep the reversal predicates. The permission choice then
arrives as an ordinary choice frame (see 05: it needs a decline option). BEHAVIOUR. MATERIAL yes.

### R7-bridge-02 P1 BUG  B/XmageFullGamePlayer.java:906
Same line, separate effect: `game.getPlayers().resetPassed()` (PlayerImpl:1746) is skipped. Its other callers are the
start of a priority round and after a resolution (GameImpl:1997, 2055). Scenario: A casts X and passes, B passes,
C casts a free spell (Force of Will, Fierce Guardianship, Deflecting Swat) or pays from floating mana, D and C pass:
A and B still count as passed, `allPassed()` is true and the spell resolves without A and B getting priority
(CR 117.3c, 117.4). Paying with a mana ability hides it, because that ability goes through activateAbility.
Fix: same as 01. BEHAVIOUR. MATERIAL yes.

### R7-bridge-03 P1 BUG  B/XmageFullGamePlayer.java:3744-3751
One frame accepts up to `max` picks from the initial possibleTargets and adds them without re-checking. Where the
legality of a pick depends on earlier picks, an illegal set is accepted: Protean Hulk (total mana value <= 6),
different names (Three Dreams, Tiamat, Shared Summons), TargetPermanentSameController, TargetCardAndOrCard,
total-value reanimation (March from the Tomb, Nethroi). 93 card files use such targets. TargetImpl.add/addTarget
check only the count; HumanPlayer picks one at a time and recomputes possibleTargets. The Python pilot takes up to
max_selections (full_game_pilot/choices.py:351-360).
Fix: before each further add, test the id against fresh `offeredTargets(...)`; stop and ask again if it left the set.
MATERIAL yes.

## P2

### R7-bridge-04 P2 BUG  B/XmageFullGameStateRedactor.java:633-647
loss_reason is inferred from an empty library, but PlayerImpl.leave() (2787) clears the library. Whoever concedes
or loses to an effect with life > 0 is reported as `empty_library`; PLAY shows "Empty deck"
(studio/static/board_ux.js:2146), and `effect_or_concede` is practically unreachable.
XmageCommanderDamageRestorationTest:213-218 empties the library by hand and encodes the same assumption.
Fix: use `player.getLibrary().isEmptyDraw()`, the fact GameImpl:2801 uses for CR 704.5b. leave() -> Library.clear()
does not reset it (only reset() does). MATERIAL yes.

### R7-bridge-05 P2 BUG  B/XmageFullGamePlayer.java:2151-2240
An optional Choice (`isRequired()==false`) is offered with a minimum of 1 and no decline. HumanPlayer can cancel.
Affected: alternative-cost menu (AbilityImpl:601, "cancelling will cancel the cast"), copy order
(StackObjectImpl:117), Gremlin Mine, World Queller, Sphinx Ambassador, and chooseApprovingObject once 01 is fixed.
A seat is forced into an option the engine lets it decline. Fix: minimum 0 when not required, return false on an
empty selection. MATERIAL yes.

### R7-bridge-06 P2 SEC  B/XmageFullGamePlayer.java:2275-2318, 4419-4432
Pile frames name every card. Abstract Performance (AbstractPerformance.java:135-150) exiles pile 1 face down and
lets an opponent choose the pile, so the opponent's frame shows hidden names (AGENTS §5).
Fix: omit the name when `card.isFaceDown(game)` and the chooser may not look. Needs a leak test. MATERIAL yes.

## P3

### R7-bridge-07 P3 BUG  B/XmageFullGamePlayer.java:1980-2041
chooseTargetAmount always demands one more target; an "any number / up to" division cannot be ended at the minimum
or declined (HumanPlayer 1090-1192 allows it; CR 601.2d). Fix: offer done when the minimum is met. MATERIAL yes.

### R7-bridge-08 P3 BUG  B/XmageFullGamePlayer.java:2203-2239
The redacted choice text is handed to ChoiceImpl.setChoice, which ignores values not in its set. No affected card
found. Fix: `choices.put(optionId, raw)`. MATERIAL yes.

### R7-bridge-09 P3 BUG  B/XmageFullGameReplayVerifier.java:74
The export records neither free_mulligans nor range_of_influence, and the verifier builds the session with the
defaults. A game created with either override cannot replay and reports DIVERGED. Fix: export and pass both, or
refuse the export. MATERIAL yes.

### R7-bridge-10 P3 BUG  B/XmageFullGameJsonlBridge.java:240-253
An unknown `range_of_influence` silently becomes ALL and negative free_mulligans becomes 0
(XmageFullGameSession:233). Python validates first, so only direct callers are hit. Fix: refuse. MATERIAL yes.

### R7-bridge-11 P3 BUG  B/XmageFullGameSession.java:334-365
`shutDown=true` is set before the join. After FULL_GAME_SHUTDOWN_TIMEOUT the engine thread still lives, but
XmageFullGameJsonlBridge:169 accepts the next game when games_per_jvm > 1. The Python reaction to that error was not
traced to the end. Fix: set the flag after a successful join. MATERIAL yes.

### R7-bridge-12 P3 DOC  B/XmageFullGameSession.java:1403-1404
The comment says a result does not enumerate opponents' real ids; `ActorSafeIdentity.forSeat(game, player, player)`
emits exactly those for every seat. Python and the replay verifier need them for concede. Fix: correct the comment.

### R7-bridge-13 P3 PERF  per-decision cost (not measured)
XmageFullGameSession:561 deep-copies the whole frame to read one string; submitAction/legalActionsPayload copy it
three times; XmageFullGameDecisionController:498-513 builds a second full view only to hash it; the replay record
computes the semantic keys twice; XmageStateFingerprint is computed before every non-pass action but read only on
failure (Player:891); looks and reveals since turn 1 are resent in every frame. Measure before changing;
docs/performance/BRIDGE_VIEW_COST_2026-12-23.md exists and was not compared. MATERIAL yes.

### R7-bridge-14 P3 DUP  B/XmageFullGameDecisionController.java:1051-1113, 1241-1295 vs B/XmageFullGameActionProjection.java:661-748
Joint-vector validation and strict-integer parsing exist twice. Fix: keep the controller's. About 90 lines.

### R7-bridge-15 P3 DEAD
No caller in main or test, and no reflective lookup by name: Player private 6-argument `chooseBoolean` 3812-3829;
Redactor private `ids` 1106-1113 and `addUuid` 1132-1138; Session `isTerminal()` 1153. About 36 lines.
Test-only callers: Session.seatOrder() (XmageFullGameNameCanaryTest, XmageMultiplayerLeaverStackTest), Redactor
2-argument publicPermanent 763 (reflection, Ws92D1D2D3ProjectionTest:190).

### R7-bridge-16 P3 DEAD/SIMPLIFY  legacy lanes, 5,149 main lines
See the lane table. No product path; one non-required workflow keeps them alive. `java -jar bridge.jar` without an
argument starts this lane, where XmageBridgePlayer without a controller answers with defaults (pass, no mulligan,
minimum X, replacement effect 0), which AGENTS §2 forbids in production-reachable paths.

## Lanes
| Lane | Classes | Still needed by |
|---|---|---|
| full-game | XmageFullGame* | Studio PLAY/SIMULATE, h4-docker, release-artifacts, conformance, human-seat |
| midgame | XmageMidgame*, NativeStateRestoration, Causal*, Lossless/HiddenState, Temporal, FirstTurnSetup, ControlDivergence | pb03-runtime-qualification (bridge_launcher.py:611); no product path |
| full-game-replay | XmageFullGameReplayVerifier | clean-process replay check; no launcher found in src, scripts or .github |
| default (no argument) | JsonlBridge, XmageGameManager, ExternalDecisionController, XmageBridgePlayer, XmageActionExecutor, LibraryShuffleWatcher, StartingPlayerPrompt | external-engine-integration.yml:75 (B3, B4-A..D, B4-F scripts) |
| phase6 | Phase6DifferentialAdapter (+ XmageBridgePlayer) | external-engine-integration.yml:77, evals/differential.py |

XmagePublicEventWatcher is shared with full-game (Session:302). Class names occur in about 245 files under
qualification/; those records stay untouched.

## Proposals
1. Cast through `PlayerImpl.activateAbility` (01, 02). Cost: small. Risk: play changes, new choice frame.
   Migration: fix 05 first, BEHAVIOUR gate, tests with Karador and a free counterspell.
2. Retire the default and phase6 lanes; Main refuses unknown arguments. Saves 5,149 main lines plus their tests.
   Risk: engine/rules/bridge.py and process_manager.py still import the client side. Migration: move the B3/B4
   checks worth keeping to full-game, drop the workflow, then delete. Not a required check.
3. Let the engine return a typed reason for a reversed cast or activation instead of the bridge's `reversed...`
   predicates and its mirrored getManaAvailable body. Up to about 900 bridge lines. Risk: fork change and repin,
   Owner only. Migration: engine patch, both in parallel under test, then delete the predicates.
4. Put the midgame/restoration classes into their own Maven module, so the product jar carries no state injection.
   Cost: medium (bridge_launcher reads target/classes and cp-wsr22.txt). Risk: PB-03 identity; NOT_SEALED until resealed.
5. Build one view per decision (public part plus actor overlay) and send looks/reveals as a delta. Risk: frame
   digests change, so BEHAVIOUR. Only after a measurement shows the share.

## NOT_READ or partly read
Partly (first part only): XmageNativeStateRestoration (to ~1678 of 2913), XmageMidgameJsonlBridge (to ~1582 of 1725),
XmageGameManager (to ~127 of 1683). Not read: JsonlBridge, XmageMidgameCausalBridge, XmageLosslessHiddenPlan,
XmageHiddenStateRestoration, XmageCausalStackReconstruction, XmageControlDivergenceReconstruction,
XmageCausalEliminationReconstruction. Files read after the first thirteen were read with comments stripped.
