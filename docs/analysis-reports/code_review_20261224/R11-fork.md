# R11-fork: moeendres-png/mage, 1c23f486b8..d73c1016a0f5ab6eb70922ff788ceaeb776be016
All TRACED (code read end to end, no Maven, no test run). Every fork patch needs the Owner's Go for the push and is MATERIAL.
Paths: M = Mage/src/main/java/mage, C = Mage.Sets/src/mage/cards. Upstream state after the base NOT checked (gh 403).

### R11-fork-01 P2 BUG M/game/combat/Combat.java:1430-1500 (checkBlockRequirementsAfter, APPLY loop) + isCreatureDoingARequiredBlock
Pre-existing upstream. A = menace + "must be blocked if able", B = "must be blocked if able", defender has exactly two creatures X, Y.
Every declaration is refused: none -> refused; X on B -> refused (Y idle, message for A; Y alone may not block menace); X+Y on A -> refused because of B
("blocks with other creatures"); X+Y on B -> refused because of A; X on A, Y on B -> refused by menace. CR 509.1c: one requirement obeyed is the maximum,
so X on B and X+Y on A are legal. selectBlockers is while(true); the 20-try exit is only for isComputer(), the Lab seat sets human=true
(XmageFullGamePlayer.java:347) -> endless re-ask. Same with a menace attacker that must be blocked and a Silent Arbiter restriction.
Cause: the minimum check counts all potential blockers, also those that are bound or not allowed together.
Fix: before `requirementFulfilled`, replace the size check by
  int usable = combatGroup.getBlockers().size();
  // idle potential blockers that combatGroup.canBlock(..) accepts one after another (reuse the probe of canMeetBlockMinimumTogether
  // with the participant list as parameter), plus for each other group with a must-be-blocked attacker only its surplus
  // max(0, size - max(1, minBlockedBy of its attacker)); blockers of groups without a requirement count fully,
  // creatures in creatureMustBlockAttackers that block their forcing attacker count 0
  if (usable < minPossibleBlockersMap.get(id)) continue;
Tests: the four declarations above, plus Silent Arbiter. Whether the bridge breaks a repeated question itself: UNKNOWN.

### R11-fork-02 P2 BUG C/z/ZinniaValleysVoice.java addOptionalAdditionalCosts (ASKED_KEY)
Key = "ZinniaOffspringAsked" + ability.getId(), never removed (GameState.values is only cleared by clear()). PlayerImpl.cast (1327) uses originalAbility.copy(),
which keeps the id. A creature card cast once, bounced or recast from the command zone is never asked for offspring again. No test recasts.
Fix: String askedKey = ASKED_KEY + ability.getId() + '_' + game.getState().getZoneChangeCounter(ability.getSourceId()); (a cancelled cast restores the state).
Test: cast, Unsummon, cast again with offspring.

### R11-fork-03 P2 BUG (determinism) C/c/Cybership.java:79, C/d/DeathInHeaven.java:83,116, C/t/TheCyberController.java:91
New fork cards collect cards in HashSet<Card>. CardImpl has no hashCode, so the order is identity hash and differs per JVM; CybermanFaceDown.putOntoBattlefield
iterates it: battlefield order and enter-trigger order change at the same seed. Violates the fork's AGENTS.md "Stable order".
Fix: LinkedHashSet in the four places. Also C/s/SpaceBeleren.java SpaceSectors.get/assign: HashMap keyed by MageObjectReference -> LinkedHashMap (P3, Un-card).

### R11-fork-04 P2 BUG (determinism) M/game/Game.java:880,900; M/players/PlayerImpl.java:106,341
The fork made `res` in getCommanderCardsFromAnyZones a LinkedHashSet, but fills it from needCommandersCards = Collectors.toSet() (Card identity hash), and
getCommanderCardsFromCommandZone still returns toSet(). commandersIds is a HashSet of random UUIDs. With two commanders (partner, background, Doctor) the option order
of TargetCardInCommandZone, Command Beacon, Netherborn Altar, Road of Return etc. differs per run. The fork's change there has no effect.
Fix: Collectors.toCollection(LinkedHashSet::new) at both places, new LinkedHashSet<>() for commandersIds (field and copy constructor); check GameImpl.getCommandersIds.

### R11-fork-05 P2 BUG M/game/GameImpl.java:3971-4004 (monarch upstream, initiative fork)
Holder B leaves while the active player A has already left in the same turn (both die to one sweep): isActivePlayer(B) is false, so the designation goes to A,
who is not in the game. No one draws or ventures until combat damage, which cannot be dealt to A. CR 725.4 / 726.4: with no active player the next player in turn order gets it.
The monarch branch also calls getPlayerList().getNext(..) on the live turn list (the initiative branch names that as the reason for its copy).
Fix: one helper for both: active != null && getPlayer(active).isInGame() && !active.equals(playerId) ? active : copy of the list, setCurrent(playerId), getNext(this, false); null if none.

### R11-fork-06 P2 BUG C/a/AlchemistsRefuge.java (known suspect, upstream) and the other CompositeCost(mana) activations
{G}{U} sits in a CompositeCost: getManaCosts() is empty, CompositeCost.canPay -> ManaCostsImpl.canPay -> ManaCostImpl.canPay returns true always.
So the ability is offered without {G}{U} available, cost changes for activated abilities miss it, and the payment then fails and rolls back. Not only a label.
Fix: Ability ability = new SimpleActivatedAbility(new AddContinuousEffectToGame(..), new ManaCostsImpl<>("{G}{U}")); ability.addCost(new TapSourceCost()); this.addAbility(ability);
Files with the pattern (check each: only activation costs are affected):
  b/BanonTheReturnersLeader.java
  h/HeartwoodShard.java
  p/Purgatory.java
  p/PearlShard.java
  c/CrystalShard.java
  c/ConspiracyTheorist.java
  c/CaptainHowlerSeaScourge.java
  g/GraniteShard.java
  s/SkeletonShard.java
  z/ZoralineCosmosCaller.java
  a/AlchemistsRefuge.java

### R11-fork-07 P3 BUG/DUP C/d/DoomsdayConfluence.java apply
Sacrifice and discard are chosen and carried out player by player in getPlayersInRange/getOpponents order, not all choices in APNAP order and then together (CR 101.4).
The fork fixed exactly this in SacrificeAllEffect. Fix: loop new SacrificeAllEffect(1, nonartifact creature filter).apply(game, source) and DiscardEachPlayerEffect for opponents; about 25 lines less.

### R11-fork-08 P3 BUG M/game/combat/CombatGroup.java blockerDamage / attackerDamage
assignedBlockerIds is rebuilt after the callback. If a creature owned by a third player leaves during it (that player concedes), amounts of size n are zipped with n-1 ids:
the amounts move to the wrong creature; in the trample branch all 5 retries fail. Fix: collect the ids next to damageDivision and use that list in both places.

### R11-fork-09 P3 SIMPLIFY getOpponentsInGame
Game.getOpponentsInGame(id) and getOpponents(id) both are getOpponents(id, true). 44 call sites in 32 main files differ from upstream without effect. Keep the method (Lab fingerprint),
put the call sites back to getOpponents(id): 0 behaviour, much smaller distance to upstream. A few sites were getOpponents(id, true): restore as upstream.

### R11-fork-10 P3 DEAD
- setMatchSeed / getMatchSeed / isMatchSeedExplicit (Match, MatchImpl): no caller in fork, tests or Lab. Keep matchRandom, about 25 lines removable.
- GameRandom.nextNextGaussian / haveNextNextGaussian: java.util.Random has its own private cache, these are never read by nextGaussian; the Javadoc claim (cache cleared, copied) is false. No nextGaussian call in rules code. About 8 lines.
- CommanderPlaysCountWatcher.getStateForGameLoad: no caller. 3 lines plus Javadoc.
- `player != null` in requestLegalFreeBlockerAssignment (checked above); unused parameter `held` in PhaseOutHeldBySourceEffect.sourceHolds.
- CR61412_LAYER6_ABILITY_REMOVAL_SUPPORT is named in a comment of ReplacementEffectImpl and exists nowhere else.
- Combat.checkAttackRequirements: the size()>1 branch and the loop below do the same check; one loop is enough.

### R11-fork-11 P3 DOC
New methods were put between an existing Javadoc and its method: checkStateBasedActions (GameImpl, the 117.5 text now heads getPlayersInApnapOrderIncludingLeft) and querySQL (CardRepository).

### R11-fork-12 P3 SIMPLIFY Mage.Server draft/tournament changes, FBB/4BB sets, TRK booster
217+/135- server lines, two set files, two notes and tests serve drafts and server tournaments, not BUILD/PLAY/SIMULATE. Candidates to put back to upstream; decide as one package.

## Suspects adjudicated
- menace + must-be-blocked: confirmed, 01.
- tiered without paying: engine is right. AbilityImpl clears the mana cost for noMana (302) before it adds the mode cost (399-407), so the tier is still paid (CR 118.9d). Only whether an unpayable tier is offered: UNKNOWN, not run.
- Alchemist's Refuge: confirmed and more than a label, 06.
- Heirloom Epic rollback: documented limit (creature counted by Phyrexian Altar / Springleaf Drum and by tapping), rollback restores the state, no wrong result. No fix; the pilot must not repeat the same refused activation.
- other unordered collections: 03 and 04. No rules-reachable RandomUtil left except set/booster creation, token images and ChoiceImpl.setRandomChoice (2 files, not traced).

## Checked, no finding
London mulligan (bottom at once, CR 103.5), lazy card/trigger copies (all gameCards reads covered), library move of spell copies (707.10a), priority after an SBA loss, player control ending (800.4a),
APNAP commander question, 614.12 probe, mana condition equality (no subclasses with state), Rhystic Study / Mystic Remora order, Master Chef, other new cards.

## NOT_READ
Tests (about 200 files, 18,800 lines): only searched by name, so "passes without the change" is not adjudicated. sets/ForeignBlackBorder.java, FourthEditionForeignBlackBorder.java. Upstream after the base.
180 card files whose hunks are only LinkedHash*/getRulesRandom/getOpponentsInGame were classified by script, not read one by one.
