package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import mage.ApprovingObject;
import mage.MageItem;
import mage.MageObject;
import mage.Mana;
import mage.abilities.Ability;
import mage.abilities.ActivatedAbility;
import mage.abilities.Mode;
import mage.abilities.Modes;
import mage.abilities.PlayLandAbility;
import mage.abilities.SpellAbility;
import mage.abilities.TriggeredAbility;
import mage.abilities.costs.Cost;
import mage.abilities.costs.Costs;
import mage.abilities.costs.common.DiscardTargetCost;
import mage.abilities.costs.common.PayLifeCost;
import mage.abilities.costs.common.PayVariableLifeCost;
import mage.abilities.costs.common.RemoveCounterCost;
import mage.abilities.costs.common.SacrificeSourceCost;
import mage.abilities.costs.common.TapSourceCost;
import mage.abilities.costs.common.TapTargetCost;
import mage.abilities.costs.common.UntapSourceCost;
import mage.abilities.costs.mana.ManaCost;
import mage.abilities.costs.mana.ManaCosts;
import mage.abilities.effects.Effect;
import mage.abilities.effects.common.DoIfCostPaid;
import mage.abilities.mana.ManaOptions;
import mage.abilities.mana.AnyColorPermanentTypesManaAbility;
import mage.abilities.keyword.CastFromGraveyardAbility;
import mage.abilities.keyword.CrewAbility;
import mage.cards.Card;
import mage.cards.Cards;
import mage.cards.ModalDoubleFacedCard;
import mage.cards.SplitCard;
import mage.cards.decks.Deck;
import mage.choices.Choice;
import mage.constants.AbilityType;
import mage.constants.ManaType;
import mage.constants.MultiAmountType;
import mage.constants.Outcome;
import mage.constants.RangeOfInfluence;
import mage.constants.Zone;
import mage.filter.common.FilterCreatureForCombatBlock;
import mage.game.Game;
import mage.game.combat.CombatGroup;
import mage.game.stack.Spell;
import mage.game.stack.StackObject;
import mage.game.draft.Draft;
import mage.game.match.Match;
import mage.game.permanent.Permanent;
import mage.game.tournament.Tournament;
import mage.players.Player;
import mage.players.PlayerImpl;
import mage.players.net.UserData;
import mage.target.Target;
import mage.target.TargetAmount;
import mage.target.TargetCard;
import mage.target.Targets;
import mage.util.CardUtil;
import mage.util.MultiAmountMessage;

import java.io.Serializable;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Headless XMage player whose discretionary decisions are supplied externally.
 *
 * <p>This class intentionally models itself as a human XMage player. That keeps
 * card implementations on XMage's human/rules path instead of activating
 * {@code isComputer()} branches. Every Player decision callback is either
 * handed to {@link XmageFullGameDecisionController} or fails closed. Rules
 * randomness (shuffle, coin flips, dice, random modes) remains XMage-owned.</p>
 */
final class XmageFullGamePlayer extends PlayerImpl {

    private static final ThreadLocal<Boolean> MANA_PALETTE_ACTIVE = ThreadLocal.withInitial(() -> false);
    private static final String BOARD_COLOR_EFFECT =
            "mage.abilities.mana.AnyColorPermanentTypesManaEffect";

    private XmageFullGameDecisionController decisionController;
    /** Set only for a player of a tactical probe's copy. */
    private transient XmageTacticalProbe probe;

    /**
     * Set when the external pilot selects Cancel inside a mana-payment
     * decision. The engine then aborts the in-progress activation/cast.
     * That abort is graceful (the pilot declined to fund the action), so
     * {@link #priority} maps it to passing priority instead of failing the
     * game. Any activation/cast failure WITHOUT a preceding cancel stays
     * fatal. Reset on every priority entry; single-threaded game loop.
     */
    private boolean paymentCancelled;

    /**
     * Set when a REQUIRED target choice (min &gt; 0) inside the current
     * priority action finds zero legal options (e.g. a modal spell whose
     * chosen mode has no legal targets). Paper 601.2 rewinds the illegal
     * announcement, so {@link #priority} maps the ensuing activation/cast
     * failure to passing priority instead of failing the game. Optional
     * (min == 0) emptiness never sets this: the engine continues those
     * flows itself. Reset on every priority entry.
     */
    private boolean emptyRequiredTarget;

    /**
     * Set when a modal choice (min &gt; 0) offers no mode whose required
     * targets are currently choosable. The cast is doomed whatever the
     * pilot picks, so the ensuing failure maps to pass like a 601.2
     * rewind. Reset on every priority entry.
     */
    private boolean noViableMode;

    /**
     * Set when the player declined a choice the engine marks as optional
     * ({@code Choice.isRequired()} is false, or an "up to" division with nothing
     * chosen). Declining the permission or the alternative cost of a spell makes
     * the engine take the cast back. Reset on every priority entry; {@link
     * #reversedByTheAnswers} also requires the rewind to be proven.
     */
    private boolean optionalChoiceDeclined;

    /**
     * Set when a pick was refused because of an earlier pick and nothing legal is
     * left to reach the target's minimum: the picks so far cannot be completed, so
     * the engine takes the action back (CR 601.2e). Reset on every priority entry.
     */
    private boolean picksCannotBeCompleted;

    /** The engine began to cast the chosen spell, i.e. it passed its own timing check. */
    private boolean castStarted;

    /**
     * Set only when XMage's native concede signal retires an in-progress
     * target/payment callback. This is engine cancellation, not a pilot
     * choice; the surrounding cast/activation then unwinds without creating
     * a replacement decision.
     */
    private boolean concessionInterruptedAction;

    /**
     * The ability instance XMage handed to {@code announceX} during the
     * current priority action. That is the ability the engine is activating
     * <em>right now</em> — {@code PlayerImpl.activateAbility} activates
     * {@code ability.copy()}, so the ability the bridge holds is NOT the
     * object whose targets XMage adjusted (PlayerImpl.java:1727). Reading the
     * activated copy here is what makes the #703 evidence engine-held rather
     * than a re-derivation from the pre-activation object.
     */
    private Ability xAnnouncedAbility;

    /**
     * Set whenever this player was actually asked to choose a target during
     * the current priority action. It is the discriminator that keeps
     * #703 narrow: when the engine skips an unchoosable target it never
     * calls the player, so a failed activation with a required target left
     * unchosen AND no target callback is the engine's own skip. If the
     * callback did run, the unchosen target is a decision the pilot itself
     * declined, which is a different shape and keeps failing closed.
     *
     * <p>Only a {@code Target} choice sets it. The engine's non-target
     * {@code Choice} dialogs (a modal or creature-type menu) go through
     * {@link #choose(Outcome, Choice, Game)}, which does not set this flag:
     * such a dialog is not the declaration of a target under CR 601.2c, so an
     * engine skip that follows one is still the engine's own skip.
     */
    private boolean targetChoiceRequested;

    /**
     * #815: set when the engine handed the pilot a mode decision during the
     * current priority action. Cleared with the other per-action evidence.
     */
    private boolean modeChoiceRequested;

    /**
     * #815: the ability the engine passed to a yes/no prompt the pilot
     * answered Yes during the current priority action (an optional cost such
     * as Entwine). Cleared with the other per-action evidence.
     */
    private Ability acceptedOptionalCostSource;

    /**
     * #749: the ability instance the ENGINE passed to this player's target
     * callbacks during the current priority action, and the exact
     * {@code Target} objects it asked about (identity, not equality). Both are
     * engine-held: they are the arguments XMage handed to
     * {@link #chooseTargetInternal} and {@link #chooseTargetAmount}. Read only by
     * {@link #reversedDependentRequiredTarget}. Reset on every priority entry.
     */
    private Ability targetCallbackSource;

    /**
     * #752: activation keys of every ability whose cost a {@link #playMana}
     * frame on the current call stack is paying. Pushed on entry, popped on
     * exit, so it always mirrors the nested payments in progress.
     */
    private final java.util.Deque<String> manaPaymentsInFlight = new java.util.ArrayDeque<>();

    private final Set<Target> offeredTargetObjects =
            java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());

    /**
     * #920: the priority option the pilot chose in the current action, and the
     * latest instance of THAT card's ability the engine handed to any callback
     * of this action ({@link #request}, the target callbacks). The first is the
     * bridge's own choice; the second is engine-held: {@code
     * PlayerImpl.activateAbility} and {@code cast} work on {@code
     * ability.copy()}, so the object whose costs and targets the engine
     * actually walked is the one in its callbacks, never the option the bridge
     * holds. Read only by {@link #reversedUnchoosableCostTarget} and {@link
     * #reversedUnchoosableAbilityTarget}. Reset on every priority entry.
     */
    private Ability actingAbility;
    private Ability engineActionAbility;

    /**
     * #920: the exact {@code Target} objects (identity, not equality) for which
     * the pilot was actually sent a decision during the current action, i.e.
     * whose legal set was non-empty. A target the engine skipped because its
     * {@code canChoose} is false ({@code Targets.makeChoice}, Targets.java:105)
     * and a target whose callback found an empty legal set are both absent.
     * {@link #offeredTargetObjects} is wider: it also holds the empty
     * callbacks. Reset on every priority entry.
     */
    private final Set<Target> askedTargetObjects =
            java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());

    /**
     * #715: set when the engine raised a NON-target choice ({@code
     * choose(Outcome, Target, Ability, Game)}) whose legal set came back
     * EMPTY during the current priority action, so the player was asked for
     * nothing and the bridge returned false without opening a frame.
     *
     * <p>It is engine evidence that a cost choice could not be made: the
     * engine itself computed the legal set, found it empty, and handed the
     * bridge a choice with nothing to choose from. Under CR 118.3 a cost that
     * cannot be paid is not paid at all, and a cost is paid during casting
     * (CR 601.2h) or activation (CR 602.2b), so an activation whose cost choice
     * has no legal option is a proposal the game cannot complete and the engine
     * reverses it (CR 601.2e / 727) rather than resolving a broken ability.
     * {@code PlayerImpl.playAbility} then restores its bookmark and
     * {@link #priority(Game)} must hand priority back to the same player
     * instead of aborting the game.
     *
     * <p>This flag means one thing only: the LAST engine choice callback in
     * this action saw an empty non-targeted legal set. It is cleared at the
     * top of every NON-EMPTY {@link #chooseTargetInternal} call and on every
     * {@link #request} — that is, on every decision actually handed to the
     * pilot. A bare "some callback ran" flag would stay set for the rest of the
     * action and would convert an UNRELATED later bridge failure into a
     * "reversal", which is exactly the masking this flag must not do: the
     * Lab may only stay silent about a failure it has engine evidence for.
     * The clearing can only ever NARROW acceptance towards fail-closed.
     *
     * <p>{@link #emptyNonTargetChoiceSource} carries the ability the engine
     * used for that empty choice, and {@link #reversedEmptyNonTargetChoice}
     * accepts only when it is the ability actually being activated. Both halves
     * are narrowing-only: either one alone keeps the previous
     * fail-closed outcome.
     *
     * <p>Distinct from {@link #emptyRequiredTarget}, which only fires when the
     * empty choice's minimum is greater than zero. A cost choice is nearly
     * always optional ({@code CrewCost.pay} builds
     * {@code new TargetPermanent(0, Integer.MAX_VALUE, filter, true)}), so an
     * empty cost choice has minimum zero and was silently discarded before
     * this flag existed.
     *
     * <p>Distinct from {@link #targetChoiceRequested}, which is set by every
     * choice including this one: it records that a callback RAN, while this
     * records that the callback had nothing to offer. Both are per-action and
     * reset with the other action-scoped flags at the top of
     * {@link #priority(Game)}.
     *
     * <p>Upstream defect, recorded not repaired (the pin is not changed here):
     * {@code CrewCost.canPay} sums power over
     * {@code getAllActivePermanents(filter, controllerId, game)}, which calls
     * {@code filter.match(perm, game)} with no source context, so
     * {@code AnotherPredicate} — which compares the permanent's id against
     * {@code input.getSourceId()} and so matches everything when that source
     * id is absent — never excludes the ability's own source and a Vehicle
     * that is already a creature counts its own power toward its crew cost.
     * {@code getPlayable} therefore offers an activation whose
     * {@code CrewCost.pay} target, built WITH the source, correctly excludes
     * that Vehicle and can be empty. The pin is left alone; the bridge
     * recognises the engine's reversal rather than the cause.
     */
    private boolean emptyNonTargetChoice;

    /**
     * #740: the ability instance XMage handed to {@link #playMana} for a SPELL
     * during the current priority action, i.e. the very instance the engine
     * paid CR 601.2f on.
     *
     * <p>{@code AbilityImpl.activate} pays the mana cost with
     * {@code getManaCostsToPay().pay(this, game, this, controllerId, false,
     * null)} (pinned XMage 1.4.62, AbilityImpl.java:465) and
     * {@code ManaCostsImpl.pay} calls {@code player.playMana(ability, unpaid,
     * promptText, game)} (:150) with that same {@code this}. So the ability the
     * engine records here is the cast copy {@code PlayerImpl.cast} pushed on
     * the stack ({@code PlayerImpl.java}: {@code ability = originalAbility.copy();
     * ... card.cast(game, fromZone, ability, playerId)}), and it is the object
     * whose {@code getCosts()} the engine then paid under CR 601.2g
     * (AbilityImpl.java:469).
     *
     * <p>Only the FIRST spell of an action is recorded and only when it is a
     * {@link SpellAbility}: a land tapped to fund the payment calls back into
     * {@code playMana} through {@code PlayerImpl.playManaAbility}, and that
     * ability is never the cast being decided. Reset at the top of
     * {@link #priority(Game)} with the other action-scoped flags, so it can
     * never outlive the action that produced it.
     */
    private Ability paidSpellAbility;

    /**
     * #747: the caster's life after the last mana step of
     * {@link #paidSpellAbility}, read by {@link #reversedUnpayableLifeCost}.
     * Reset on every priority entry.
     */
    private Integer lifeAfterSpellManaPayment;

    /** The same for the activated ability being decided, read by {@link #reversedChainedLifeCost}. */
    private Integer lifeAfterActivationManaPayment;

    /**
     * #715: the ability the engine passed to the bridge's NON-target choice
     * callback when {@link #emptyNonTargetChoice} was recorded, i.e. the
     * instance the engine used at that moment. Read back by
     * {@link #reversedEmptyNonTargetChoice} to prove the empty cost choice
     * belongs to the ability whose activation is now failing. Cleared exactly
     * where {@link #emptyNonTargetChoice} is cleared.
     *
     * <p>The pinned engine hands the bridge a DIFFERENT object from the option
     * the bridge holds, with a different {@code getId()}: {@code PlayerImpl}
     * {@code .activateAbility} calls {@code playAbility(ability.copy(), game)}
     * and {@code playAbility} then calls {@code ability.newId()} before pushing
     * it onto the stack, which regenerates {@code id} (and every effect and
     * sub-ability id) while leaving {@code originalId} untouched. {@code
     * originalId} is therefore the one identity that is stable across the copy,
     * so {@link #reversedEmptyNonTargetChoice} compares THAT and never {@code
     * getId()}. Comparing {@code getId()} rejects every genuine reversal and
     * silently turns this repair into a plain fail-closed; comparing instances
     * does the same. This was established by running the real crew path on the
     * pinned engine, not inferred.
     */
    private Ability emptyNonTargetChoiceSource;

    /** True only while an explicitly authorized native concede call is active. */
    private volatile boolean concessionInProgress;

    XmageFullGamePlayer(
            String name,
            RangeOfInfluence range,
            XmageFullGameDecisionController decisionController
    ) {
        super(name, range);
        if (decisionController == null) {
            throw new IllegalArgumentException("decisionController must not be null");
        }
        this.decisionController = decisionController;
        this.human = true;

        UserData userData = UserData.getDefaultUserDataView();
        userData.setManaPoolAutomatic(false);
        userData.setManaPoolAutomaticRestricted(false);
        userData.setPassPriorityCast(false);
        userData.setPassPriorityActivation(false);
        userData.setAutoOrderTrigger(false);
        userData.setAutoTargetLevel(0);
        userData.setUseFirstManaAbility(false);
        setUserData(userData);
    }

    private XmageFullGamePlayer(XmageFullGamePlayer player) {
        super(player);
        this.decisionController = player.decisionController;
        this.probe = player.probe;
        this.human = true;
    }

    /** Turns this player of a throw-away copy over to the probe that owns the copy. */
    void bindToProbe(XmageFullGameDecisionController probeController, XmageTacticalProbe owner) {
        this.decisionController = probeController;
        this.probe = owner;
    }

    @Override
    public XmageFullGamePlayer copy() {
        return new XmageFullGamePlayer(this);
    }

    /*
     * Performance (#731): getPlayable starts by computing this player's available mana in a
     * playable-calculation copy of the game, and the decision frames needed the same value
     * again right after it, which copied the whole game a second time per decision. The
     * value computed inside getPlayable is captured and reused instead. The game state does
     * not change in between, so the offered options are the same; only one copy is saved.
     * Not copied with the player: a simulation copy computes its own mana.
     */
    private record PlayableWithMana(List<ActivatedAbility> playable, ManaOptions available) {
    }

    private transient boolean captureManaAvailable;
    private transient ManaOptions capturedManaAvailable;

    @Override
    public ManaOptions getManaAvailable(Game game) {
        boolean capture = captureManaAvailable;
        captureManaAvailable = false;
        ManaOptions available = nestedCopySkip && game.isSimulation() && game.inCheckPlayableState()
                ? manaAvailableInPlayableCalcCopy(game)
                : super.getManaAvailable(game);
        if (capture) {
            capturedManaAvailable = available.copy();
        }
        return available;
    }

    /*
     * Performance (#1298): PlayerImpl.getManaAvailable always copies the game it is given
     * ("game must be immutable on playable calculations"). getPlayable calls it with its
     * own playable-calculation copy, and the affordability guard below does the same, so
     * the game was copied twice per calculation. When the game passed in is already such
     * a throw-away copy, the same computation runs on it directly.
     *
     * The body is PlayerImpl.getManaAvailable at the pinned XMage commit, minus its first line
     * (the copy) and with PRUNE_LIMIT (below); re-compare it at every repin (docs/claude/
     * REPIN_RUNBOOK.md). Switch off with -Dcommanderlab.nestedCopySkip=false.
     */
    private static final boolean NESTED_COPY_SKIP =
            !"false".equals(System.getProperty("commanderlab.nestedCopySkip"));

    /** The live switch; starts at the property default. Tests flip it to compare both paths in one JVM. */
    static volatile boolean nestedCopySkip = NESTED_COPY_SKIP;

    /** The engine's own computation (it copies the game itself); for the differential test. */
    ManaOptions manaAvailableEnginePathForTest(Game game) {
        return super.getManaAvailable(game);
    }

    /** The mirrored computation, run on the given playable-calculation copy; for the differential test. */
    ManaOptions manaAvailableMirroredForTest(Game playableCalcCopy) {
        return manaAvailableInPlayableCalcCopy(playableCalcCopy);
    }

    /*
     * removeFullyIncludedVariations drops every mana option that another one includes, by comparing
     * all pairs. The readers ask whether some option pays a cost (canPlay, the affordability guard) or
     * how much the largest option has (assist). An including option pays whatever the included one
     * pays and is never smaller, so the step only shortens the list. This holds for options without
     * generic mana, which the comparison ignores; no known source adds any. With thirty
     * sources of several colors the list has thousands of options: the step then took up to a second,
     * for getPlayable and once more for each Signet at every priority, and the game ran into its time
     * limit. Above this size reading the longer list is the cheaper way to the same answer.
     */
    private static final int PRUNE_LIMIT = 1_000;

    /** The live limit; tests change it to compare both paths in one JVM. */
    static volatile int pruneLimit = PRUNE_LIMIT;

    private ManaOptions manaAvailableInPlayableCalcCopy(Game game) {
        ManaOptions availableMana = new ManaOptions();
        availableMana.addMana(manaPool.getMana());
        for (mage.ConditionalMana conditionalMana : manaPool.getConditionalMana()) {
            availableMana.addMana(conditionalMana);
        }

        List<mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl>> sourceWithoutManaCosts =
                new ArrayList<>();
        List<mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl>> sourceWithCosts =
                new ArrayList<>();
        for (Card card : getHand().getCards(game)) {
            mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl> manaAbilities =
                    card.getAbilities(game).getAvailableActivatedManaAbilities(Zone.HAND, playerId, game);
            for (mage.abilities.mana.ActivatedManaAbilityImpl ability : manaAbilities) {
                mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl> noTapAbilities =
                        new mage.abilities.AbilitiesImpl<>(ability);
                if (ability.getManaCosts().isEmpty() && !ability.isPoolDependant()) {
                    sourceWithoutManaCosts.add(noTapAbilities);
                } else {
                    sourceWithCosts.add(noTapAbilities);
                }
            }
        }

        for (Permanent permanent : game.getBattlefield().getActivePermanents(playerId, game)) {
            Boolean canUse = null;
            boolean canAdd = false;
            boolean useLater = false;
            mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl> manaAbilities =
                    permanent.getAbilities(game)
                            .getAvailableActivatedManaAbilities(Zone.BATTLEFIELD, playerId, game);
            for (java.util.Iterator<mage.abilities.mana.ActivatedManaAbilityImpl> it = manaAbilities.iterator();
                    it.hasNext(); ) {
                mage.abilities.mana.ActivatedManaAbilityImpl ability = it.next();
                if (canUse == null) {
                    canUse = permanent.canUseActivatedAbilities(game);
                }
                if (canUse) {
                    if (!ability.hasTapCost()) {
                        it.remove();
                        mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl> noTapAbilities =
                                new mage.abilities.AbilitiesImpl<>(ability);
                        if (ability.getManaCosts().isEmpty() && !ability.isPoolDependant()) {
                            sourceWithoutManaCosts.add(noTapAbilities);
                        } else {
                            sourceWithCosts.add(noTapAbilities);
                        }
                        continue;
                    }
                    canAdd = true;
                    if (!ability.getManaCosts().isEmpty() || ability.isPoolDependant()) {
                        useLater = true;
                        break;
                    }
                }
            }
            if (canAdd) {
                if (useLater) {
                    sourceWithCosts.add(manaAbilities);
                } else {
                    sourceWithoutManaCosts.add(manaAbilities);
                }
            }
        }

        for (mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl> manaAbilities
                : sourceWithoutManaCosts) {
            availableMana.addMana(manaAbilities, game);
        }

        boolean anAbilityWasUsed = true;
        boolean usePoolDependantAbilities = false;
        while (anAbilityWasUsed && !sourceWithCosts.isEmpty()) {
            anAbilityWasUsed = false;
            for (java.util.Iterator<mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl>> iterator =
                    sourceWithCosts.iterator(); iterator.hasNext(); ) {
                mage.abilities.Abilities<mage.abilities.mana.ActivatedManaAbilityImpl> manaAbilities =
                        iterator.next();
                if (usePoolDependantAbilities || !manaAbilities.hasPoolDependantAbilities()) {
                    boolean used;
                    if (manaAbilities.hasPoolDependantAbilities()) {
                        used = availableMana.addManaPoolDependant(manaAbilities, game);
                    } else {
                        used = availableMana.addManaWithCost(manaAbilities, game);
                    }
                    if (used) {
                        iterator.remove();
                        anAbilityWasUsed = true;
                    }
                }
            }
            if (!anAbilityWasUsed && !usePoolDependantAbilities) {
                usePoolDependantAbilities = true;
                anAbilityWasUsed = true;
            }
        }

        if (availableMana.size() <= pruneLimit) {
            availableMana.removeFullyIncludedVariations();
        }
        availableMana.remove(new Mana());
        return availableMana.copy();
    }

    private PlayableWithMana playableWithManaAvailable(Game game) {
        captureManaAvailable = true;
        capturedManaAvailable = null;
        try {
            List<ActivatedAbility> playable = new ArrayList<>(getPlayable(game, false, Zone.ALL, false));
            // getPlayable returns early (without computing mana) in silent steps.
            ManaOptions available = capturedManaAvailable != null
                    ? capturedManaAvailable
                    : getManaAvailable(game);
            return new PlayableWithMana(playable, available);
        } finally {
            captureManaAvailable = false;
            capturedManaAvailable = null;
        }
    }

    /*
     * F-26: XMage records looked-at and revealed cards only until the next
     * client update (GameState.clearLookedAt/clearRevealed), so the external
     * pilot would never learn what a look or reveal showed. Capture the
     * engine's own call here, after the engine has done its part, and hand
     * it to the redactor's principal-scoped observation log.
     */
    @Override
    public void lookAtCards(String titleSuffix, Card card, Game game) {
        super.lookAtCards(titleSuffix, card, game);
        if (card != null && game != null && !game.isSimulation()) {
            XmageFullGameStateRedactor.recordLookedAt(game, getId(), titleSuffix, List.of(card));
        }
    }

    @Override
    public void lookAtCards(Ability source, String titleSuffix, Cards cards, Game game) {
        super.lookAtCards(source, titleSuffix, cards, game);
        if (cards != null && game != null && !game.isSimulation()) {
            XmageFullGameStateRedactor.recordLookedAt(game, getId(),
                    CardUtil.createObjectRelatedWindowTitle(source, game, titleSuffix), cards.getCards(game));
        }
    }

    @Override
    public void revealCards(Ability source, String titleSuffix, Cards cards, Game game, boolean postToLog) {
        super.revealCards(source, titleSuffix, cards, game, postToLog);
        if (cards != null && !cards.isEmpty() && game != null && !game.isSimulation()) {
            XmageFullGameStateRedactor.recordRevealed(game, getId(),
                    CardUtil.createObjectRelatedWindowTitle(source, game, titleSuffix), cards.getCards(game),
                    !postToLog);
        }
    }

    @Override
    public SpellAbility chooseAbilityForCast(Card card, Game game, boolean noMana) {
        witness("cast_ability", card, noMana);
        if (card == null || game == null) {
            fail("BRIDGE_PROTOCOL_ERROR", "cast ability choice requires card and game");
            return null;
        }
        Zone zone = game.getState().getZone(card.getMainCard().getId());
        Map<UUID, SpellAbility> castable = PlayerImpl.getCastableSpellAbilities(
                game,
                getId(),
                card,
                zone,
                noMana
        );
        if (castable.isEmpty()) {
            // An effect offers to cast this card (cascade, "you may cast it"),
            // but the engine itself lists no castable spell ability: no half of
            // a split card has a legal target, for example (#747, Wear // Tear
            // with no artifact or enchantment on the battlefield). The player
            // has no choice to make and the spell cannot be cast; every engine
            // caller treats null as "not cast". Recorded as a forced move so the
            // transcript shows it instead of hiding it.
            decisionController.recordForcedMove(
                    "choice",
                    "Choose how to cast " + card.getName(),
                    "no castable spell ability: not cast"
            );
            return null;
        }
        List<SpellAbility> legal = castable.values().stream()
                .sorted(abilityOrder(game))
                .toList();
        if (legal.size() == 1) {
            // WS229 F-RULES-03 disposition: no discretion exists with one
            // lawful ability, so the forced move auto-submits with a logged
            // forced-move record instead of bypassing pilot+transcript silently.
            SpellAbility only = legal.get(0);
            decisionController.recordForcedMove(
                    "choice",
                    "Choose how to cast " + card.getName(),
                    "single castable ability: " + abilityLabel(only, game)
            );
            return only;
        }

        JsonArray options = new JsonArray();
        Map<String, SpellAbility> byOption = new LinkedHashMap<>();
        for (SpellAbility ability : legal) {
            String optionId = abilityOptionId("cast-choice", ability);
            JsonObject metadata = abilityMetadata(ability, game);
            metadata.addProperty("card_id", card.getId().toString());
            metadata.addProperty("card_name", card.getName());
            metadata.addProperty("zone", zone == null ? "unknown" : zone.name().toLowerCase());
            metadata.addProperty("no_mana", noMana);
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    abilityLabel(ability, game),
                    "cast_ability",
                    metadata
            ));
            byOption.put(optionId, ability);
        }
        JsonObject context = new JsonObject();
        context.addProperty("choice_domain", "cast_ability");
        context.addProperty("card_id", card.getId().toString());
        context.addProperty("card_name", card.getName());
        context.addProperty("zone", zone == null ? "unknown" : zone.name().toLowerCase());
        context.addProperty("no_mana", noMana);
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "choice",
                    "Choose how to cast " + card.getName(),
                    1,
                    1,
                    options,
                    context,
                    null
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the caster left; XMage's own player chooses no way to cast.
            return null;
        }
        SpellAbility chosen = byOption.get(selected);
        if (chosen == null) {
            fail("ILLEGAL_ACTION", "cast ability option disappeared: " + selected);
        }
        // #689: the SpellAbility handed to XMage is the selected option's.
        recordNativeReturn(answeredDecisionOffset(), chosen);
        return chosen;
    }

    /**
     * The declared engine caller of the land-or-spell callback. At the pin the
     * callback has two callers: this one (at 1.4.62 {@code castSpellWithAttributesForFree}
     * delegates to {@code castSpellWithAttributes}, which now holds the body and is
     * the frame that calls in; the callback is only reached with {@code playLand},
     * that is through the free variant), and
     * {@code Vault112SadisticSimulationChapterEffect.apply} (Vault 112: Sadistic
     * Simulation), whose legality is not declared on this lane. That caller, and
     * any other, fails closed (UNSUPPORTED_DECISION_CLASS); it never receives a
     * legality this player built.
     */
    static final String LAND_OR_SPELL_CALLER = "mage.util.CardUtil#castSpellWithAttributes";

    /** The immediate engine frame that called into this player, not any frame below. */
    private static boolean calledFromCastWithAttributesForFree() {
        return StackWalker.getInstance().walk(frames -> frames
                .filter(frame -> !frame.getClassName().equals(XmageFullGamePlayer.class.getName()))
                .findFirst()
                .map(frame -> LAND_OR_SPELL_CALLER.equals(frame.getClassName() + "#" + frame.getMethodName()))
                .orElse(false));
    }

    @Override
    public ActivatedAbility chooseLandOrSpellAbility(Card card, Game game, boolean noMana) {
        witness("land_or_spell", card, noMana);
        if (card == null || game == null) {
            fail("BRIDGE_PROTOCOL_ERROR", "land-or-spell choice requires card and game");
            return null;
        }
        if (!calledFromCastWithAttributesForFree()) {
            // #662 L1: the land components below follow the declared engine caller.
            // Any other caller (Vault 112 at the pin) has no declared legality: fail closed.
            fail("UNSUPPORTED_DECISION_CLASS", "land-or-spell choice from an undeclared engine caller");
            return null;
        }
        Zone zone = game.getState().getZone(card.getMainCard().getId());
        Map<UUID, ActivatedAbility> legalById = new LinkedHashMap<>();
        PlayerImpl.getCastableSpellAbilities(game, getId(), card, zone, noMana)
                .forEach(legalById::putIfAbsent);
        getPlayableActivatedAbilities(card, zone, game).forEach((abilityId, ability) -> {
            if (ability instanceof PlayLandAbility) {
                legalById.putIfAbsent(abilityId, ability);
            }
        });
        // #662 L1: this callback is reached from an engine "you may play lands and cast
        // spells from among them" effect (CardUtil.castSpellWithAttributesForFree via
        // CardUtil.castSpellWithAttributes with playLand), where the engine plays a
        // chosen land part without timing checks.
        // The engine's own component enumeration decides which land parts qualify
        // (land drop available, active player); the usual playable list filters them
        // out by stack timing, which left a modal double-faced card's land face unoffered.
        for (Card component : mage.util.CardUtil.getCastableComponents(
                card, null, null, this, game, null, true)) {
            if (!component.isLand(game)) {
                continue;
            }
            for (Ability ability : component.getAbilities(game)) {
                if (ability instanceof PlayLandAbility playLand) {
                    legalById.putIfAbsent(playLand.getId(), playLand);
                }
            }
        }
        if (legalById.isEmpty()) {
            fail("NO_LEGAL_ACTION", "XMage supplied no legal land-or-spell ability for " + card.getIdName());
            return null;
        }
        List<ActivatedAbility> legal = legalById.values().stream()
                .sorted(abilityOrder(game))
                .toList();
        if (legal.size() == 1) {
            // WS229 F-RULES-03 disposition: single lawful ability, logged
            // forced move (see chooseAbilityForCast).
            ActivatedAbility only = legal.get(0);
            decisionController.recordForcedMove(
                    "choice",
                    "Choose land or spell ability for " + card.getName(),
                    "single legal ability: " + abilityLabel(only, game)
            );
            return only;
        }

        JsonArray options = new JsonArray();
        Map<String, ActivatedAbility> byOption = new LinkedHashMap<>();
        for (ActivatedAbility ability : legal) {
            String optionId = abilityOptionId("land-or-spell-choice", ability);
            JsonObject metadata = abilityMetadata(ability, game);
            metadata.addProperty("card_id", card.getId().toString());
            metadata.addProperty("card_name", card.getName());
            metadata.addProperty("zone", zone == null ? "unknown" : zone.name().toLowerCase());
            metadata.addProperty("no_mana", noMana);
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    abilityLabel(ability, game),
                    ability instanceof PlayLandAbility ? "play_land_ability" : "cast_ability",
                    metadata
            ));
            byOption.put(optionId, ability);
        }
        JsonObject context = new JsonObject();
        context.addProperty("choice_domain", "land_or_spell_ability");
        context.addProperty("card_id", card.getId().toString());
        context.addProperty("card_name", card.getName());
        context.addProperty("zone", zone == null ? "unknown" : zone.name().toLowerCase());
        context.addProperty("no_mana", noMana);
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "choice",
                    "Choose land or spell ability for " + card.getName(),
                    1,
                    1,
                    options,
                    context,
                    null
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the caster left; XMage's own player chooses no way to cast.
            return null;
        }
        ActivatedAbility chosen = byOption.get(selected);
        if (chosen == null) {
            fail("ILLEGAL_ACTION", "land-or-spell option disappeared: " + selected);
        }
        // #689: the ActivatedAbility handed to XMage is the selected option's.
        recordNativeReturn(answeredDecisionOffset(), chosen);
        return chosen;
    }

    @Override
    public boolean priority(Game game) {
        if (probe != null) {
            // The probe's stated assumption, never an answer in the live game.
            probe.beforePass(game);
            pass(game);
            return false;
        }
        witness("priority");
        paymentCancelled = false;
        emptyRequiredTarget = false;
        noViableMode = false;
        optionalChoiceDeclined = false;
        picksCannotBeCompleted = false;
        castStarted = false;
        concessionInterruptedAction = false;
        xAnnouncedAbility = null;
        paidSpellAbility = null;
        lifeAfterSpellManaPayment = null;
        lifeAfterActivationManaPayment = null;
        targetChoiceRequested = false;
        modeChoiceRequested = false;
        acceptedOptionalCostSource = null;
        targetCallbackSource = null;
        offeredTargetObjects.clear();
        askedTargetObjects.clear();
        actingAbility = null;
        engineActionAbility = null;
        emptyNonTargetChoice = false;
        emptyNonTargetChoiceSource = null;
        JsonArray options = new JsonArray();
        Map<String, ActivatedAbility> abilities = new LinkedHashMap<>();

        String passId = optionId("priority-pass", getId().toString());
        options.add(XmageFullGameDecisionController.option(
                passId,
                "Pass priority",
                "pass_priority",
                new JsonObject()
        ));

        // All playable abilities, one per object: getPlayable(game, false) is XMage's AI
        // variant, which drops activated abilities of different permanents whose rule text
        // is equal (hash-keyed), so e.g. a second copy of a creature or one of two {U}
        // lands was never offered, and which one survived depended on hash order (F-30).
        PlayableWithMana offered = playableWithManaAvailable(game);
        List<ActivatedAbility> playable = offered.playable();
        ManaOptions available = offered.available();
        playable.removeIf(candidate -> !manaCostAffordable(candidate, available, game));
        playable.sort(abilityOrder(game));
        for (ActivatedAbility ability : playable) {
            String optionId = abilityOptionId("priority", ability);
            JsonObject metadata = abilityMetadata(ability, game);
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    abilityLabel(ability, game),
                    priorityOptionType(ability),
                    metadata
            ));
            abilities.put(optionId, ability);
        }

        String selected = requireSingle(
                request(game, "priority", "Choose priority action", 1, 1, options, new JsonObject(), null)
        );
        // #689: priority answers with an ability or with passing priority
        // (recorded as a null ability). Recorded before the engine work the
        // answer starts, so the value is exactly the option the pilot chose.
        long answered = answeredDecisionOffset();
        if (passId.equals(selected)) {
            recordNativeReturn(answered, (ActivatedAbility) null);
            pass(game);
            return false;
        }
        ActivatedAbility ability = abilities.get(selected);
        if (ability == null) {
            fail("ILLEGAL_ACTION", "priority option disappeared: " + selected);
        }
        recordNativeReturn(answered, ability);
        actingAbility = ability;
        // Engine-held state before the engine starts on the action: the
        // proof, read again after a failure, that the engine rewound it
        // (#920). Nothing is decided from it here.
        String stateBefore = XmageStateFingerprint.ofOrNull(game);
        // Spell abilities enumerated by getPlayable are cast, never
        // "activated": the engine owns timing, costs (incl. commander tax),
        // payment (pool auto-spend, bookmark rollback on failure), targets,
        // and resolution. Anything the harness cannot operate (targets,
        // modes, choices, shortfall payments) surfaces as further engine
        // decisions, which the caller must handle or fail closed on.
        if (ability instanceof SpellAbility) {
            // #747: the engine-held facts reversedBeforeAnyChoice compares
            // after a failed cast, taken before the engine starts on it.
            Card castCard = game.getCard(ability.getSourceId());
            Zone castOrigin = castCard == null ? null
                    : game.getState().getZone(castCard.getMainCard().getId());
            int stackBefore = game.getStack().size();
            long decisionsBefore = decisionController.decisionCount();
            // Through the engine's own entry, not cast(): it names the effect
            // that permits the cast, so a "once each turn" permission is used up
            // (Karador, Muldrotha), and it clears every player's "passed" mark,
            // so everyone receives priority again (CR 117.3c, 117.4).
            boolean cast = activateAbility(ability, game);
            if (!cast) {
                if (paymentCancelled
                        || emptyRequiredTarget
                        || noViableMode
                        || reversedByTheAnswers(game, stateBefore)
                        || refusedBeforeTheCast(game, stateBefore, decisionsBefore)
                        || concessionInterruptedAction
                        || leftMidAction()
                        || reversedRequiredXTarget(game)
                        || reversedUnpayableDiscardCost(ability, game)
                        || reversedUnpayableLifeCost(ability, game, castOrigin)
                        || reversedBeforeAnyChoice(ability, game, castOrigin, stackBefore, decisionsBefore)
                        || reversedUnsatisfiableModeCount(ability, game, castOrigin, stackBefore)
                        || reversedDependentRequiredTarget(ability, game)
                        || reversedUnchoosableCostTarget(ability, game, stateBefore)
                        || reversedUnchoosableAbilityTarget(ability, game, stateBefore)) {
                    // Cancelled or uncompletable cast: the engine reversed it
                    // and restored its bookmark; the player has not passed, so
                    // the engine's priority loop asks the same player again
                    // (#662 S3). Passing here would be the Lab choosing for
                    // the player. #703's predicate applies here for the same
                    // reason it applies to activation: AbilityImpl.activate
                    // announces X (601.2b), chooses targets (601.2c) and then
                    // returns false before paying, and 601.2e's handling of
                    // illegal actions reverses the proposal to the moment
                    // before it was made. The engine ordering is identical for
                    // a spell and an activated ability, so the evidence that
                    // identifies the reversal is identical too.
                    //
                    // #715's emptyNonTargetChoice does NOT apply here on its
                    // own. An empty optional non-target choice that a SPELL's
                    // cost raises still PAYS that cost, and the failure that
                    // follows it is not by itself the engine reversing the
                    // proposal. The term is kept in the activation branch,
                    // where CrewCost.pay returning false is a genuine reversal.
                    // A cast does reach the empty callback (Collective
                    // Effort's second Escalate tap): #920's
                    // reversedUnchoosableCostTarget accepts that one, because
                    // it also requires the cost to be UNPAID with an empty
                    // required target and the rewind to be proven.
                    //
                    // #740's reversedUnpayableDiscardCost DOES apply here and
                    // is the same shape: the engine paid the mana, could not pay
                    // a mandatory additional discard cost (CR 118.3, paid under
                    // CR 601.2h), returned false at AbilityImpl.activate's
                    // CR 601.2g check and let PlayerImpl.cast restore the
                    // bookmark. It carries its own four engine-held facts (see
                    // the predicate), so it can only ever narrow this branch
                    // towards accepting that one reversal; anything unproven
                    // still fails closed below.
                    //
                    // #749's reversedDependentRequiredTarget is the
                    // complement of #703: the pilot WAS asked for an earlier
                    // target, chose legally, and that choice left a LATER
                    // required target with no legal option (Searing Blaze:
                    // "target creature that player controls"). The engine
                    // skips the later target without asking (Targets.java:105)
                    // and reverses the cast under CR 601.2c / 601.2e.
                    //
                    // #747 adds two more engine-held reversals:
                    // reversedUnpayableLifeCost (life promised by an announced
                    // X or a Phyrexian symbol, then a painland in the mana step
                    // left less, CR 119.4)
                    // and reversedBeforeAnyChoice (the engine refused the spell
                    // before asking anything, e.g. no legal target for the spell
                    // on the stack, CR 601.2c).
                    //
                    // #815's reversedUnsatisfiableModeCount: an Entwine "Yes"
                    // forces every mode, one of which has no legal target, so
                    // the engine cannot select the required number of modes
                    // (CR 700.2b) and reverses the cast.
                    //
                    // #920's reversedUnchoosableCostTarget and
                    // reversedUnchoosableAbilityTarget: the engine reached a
                    // cost or an ability target it could not fill, and the
                    // game is provably back where it was (state fingerprint).
                    return false;
                }
                fail("XMAGE_ACTION_EXECUTION_FAILED", "priority cast failed: " + selected);
            }
            return true;
        }
        boolean activated = activateAbility(ability, game);
        if (!activated) {
            if (paymentCancelled
                    || emptyRequiredTarget
                    || noViableMode
                    || reversedByTheAnswers(game, stateBefore)
                    || concessionInterruptedAction
                    || leftMidAction()
                    || reversedRequiredXTarget(game)
                    || reversedEmptyNonTargetChoice(ability)
                    || reversedUnchoosableCostTarget(ability, game, stateBefore)
                    || reversedUnchoosableAbilityTarget(ability, game, stateBefore)
                    || reversedChainedLifeCost(ability, game, stateBefore)) {
                // Cancelled or uncompletable activation: the engine reversed
                // it; the same player receives priority again (#662 S3).
                // #703 adds the engine-reversed X-target case: the announced
                // X left a required target with no legal choice, so XMage
                // skipped the target without asking the player (601.2c) and
                // reversed the proposal under 601.2e's handling of illegal
                // actions, returning the game to the moment before it.
                // #715 adds the cost-choice case: an OPTIONAL non-target
                // choice with an EMPTY legal set is not a choice the pilot
                // could make, so the cost cannot be paid (CR 118.3; paid
                // during activation under CR 602.2b) and the engine reverses
                // the proposal the same way. It is read through
                // reversedEmptyNonTargetChoice, which additionally requires
                // the empty choice to belong to THIS ability and requires no
                // later decision to have been sent to the pilot, so an
                // unrelated failure cannot be laundered as a reversal.
                // See {@link #emptyNonTargetChoice} for the engine evidence
                // and the upstream canPay defect that produces it.
                return false;
            }
            fail("XMAGE_ACTION_EXECUTION_FAILED", "priority activation failed: " + selected);
        }
        return true;
    }

    /**
     * The player declined an optional choice of this action, or picked objects that
     * cannot be completed to a legal set, and the engine took the action back: the
     * game is exactly where it was when the action was chosen.
     */
    private boolean reversedByTheAnswers(Game game, String stateBefore) {
        return (optionalChoiceDeclined || picksCannotBeCompleted) && unchangedSince(game, stateBefore);
    }

    /**
     * The engine asked something while it checked whether the spell may be cast now
     * (Offering: "Offer a Goblin to cast ...?"), and the answer made the check fail:
     * the cast never began. A refusal without a question stays a failure, because the
     * engine then offered a spell it does not let the player cast.
     */
    private boolean refusedBeforeTheCast(Game game, String stateBefore, long decisionsBefore) {
        return !castStarted
                && decisionController.decisionCount() > decisionsBefore
                && unchangedSince(game, stateBefore);
    }

    private static boolean unchangedSince(Game game, String stateBefore) {
        return stateBefore != null && stateBefore.equals(XmageStateFingerprint.ofOrNull(game));
    }

    @Override
    public boolean cast(SpellAbility ability, Game game, boolean noMana, ApprovingObject approvingObject) {
        castStarted = true;
        return super.cast(ability, game, noMana, approvingObject);
    }

    /**
     * #920: true only when the engine reversed the action because the first
     * unpaid COST of the ability it was activating needed a choice the engine
     * itself could not offer, and the game is back exactly where it was.
     *
     * <p>Seven precon cards end in this shape: Osgir, the Reconstructor
     * ("Exile an artifact card with mana value X from your graveyard"), Skeletal
     * Scrying ("exile X cards from your graveyard"), Ruthless Radrat (Squad: the
     * second "exile four cards from your graveyard"), Grim Hireling ("Sacrifice
     * X Treasures" after the {B} was paid with one of them) and Collective
     * Effort (the second Escalate "tap an untapped creature you control" after
     * the first tapped the only one). The pilot proposes an X or a promise the
     * cost cannot fund; {@code ManaCostsImpl.pay} succeeds first, then
     * {@code CostsImpl.pay} (CR 601.2g / 602.2b) reaches a cost whose target
     * the engine cannot fill.
     *
     * <p>Engine-held facts, read after the attempt:
     * <ol>
     *   <li>the ability instance the engine used for this action ({@link
     *       #engineActionAbility}) is the pilot's card and, for an activation,
     *       its very ability;</li>
     *   <li>its mana costs are paid, so the non-mana costs were reached and the
     *       failure is not a cancelled or abandoned payment;</li>
     *   <li>the FIRST unpaid cost ({@code CostsImpl.pay} returns false at the
     *       first cost whose {@code pay} fails) has a target with a minimum
     *       above zero and nothing chosen, and the pilot was never sent a
     *       decision for that target ({@link #askedTargetObjects}). The engine
     *       left it empty because it had nothing to offer:
     *       {@code Targets.makeChoice} skips a target whose {@code canChoose}
     *       is false without calling the player (Targets.java:105), and a cost
     *       such as {@code TapTargetCost} that calls {@code target.choose}
     *       itself reaches an empty callback;</li>
     *   <li>{@link XmageStateFingerprint} of the game now equals the one taken
     *       when the pilot chose. This is the rewind: {@code PlayerImpl.cast}
     *       and {@code playAbility} restore their bookmark whenever {@code
     *       activate} returns false (CR 601.2e / 727), and anything the action
     *       had already done (a tapped land, mana in the pool, an exiled card,
     *       a spell on the stack) would make the digests differ.</li>
     * </ol>
     *
     * <p>No legality is recomputed: no filter is evaluated, no X derived, no
     * option rebuilt. It does not cover a Crew cost (not a target cost: a
     * shortfall with a choice made keeps failing closed, see {@code
     * XmageFullGameCrewUnpayableCostTest}), Marath's counter cost, a cost whose
     * target was offered and answered, or a cost that failed while its target
     * was filled. It can hide an action the engine offers and can never
     * complete (a cost target that is empty for every X); the pilot's per-turn
     * attempt caps bound how often it is proposed again.
     */
    boolean reversedUnchoosableCostTarget(Ability acting, Game game, String stateBefore) {
        Ability engine = engineActionAbility;
        if (game == null || stateBefore == null || !sameActionAbility(engine, acting)) {
            return false;
        }
        ManaCosts<ManaCost> manaCostsToPay = engine.getManaCostsToPay();
        if (manaCostsToPay == null || !manaCostsToPay.isPaid()) {
            return false;
        }
        Costs<Cost> costs = engine.getCosts();
        if (costs == null || costs.isEmpty()) {
            return false;
        }
        Cost unpaid = null;
        for (Cost cost : costs) {
            if (!cost.isPaid()) {
                unpaid = cost;
                break;
            }
        }
        if (unpaid == null || !hasEmptyUnaskedRequiredTarget(costTargets(unpaid))) {
            return false;
        }
        return stateBefore.equals(XmageStateFingerprint.ofOrNull(game));
    }

    /**
     * #920: true only when the engine reversed the action because a REQUIRED
     * target of the ability had no legal option after an answer the pilot gave
     * to an earlier prompt, and the game is back exactly where it was.
     *
     * <p>Peerless Recycling: the pilot answers Yes to "Gift a card", which
     * turns the target into "two target permanent cards from your graveyard".
     * With one permanent card there the target cannot be chosen,
     * {@code Targets.makeChoice} skips it without calling the player, {@code
     * chooseTargets} returns false at AbilityImpl.activate's CR 601.2c check
     * and {@code PlayerImpl.cast} restores its bookmark. The sibling shapes
     * (#703 after an announced X, #749 after an earlier target) each name their
     * own earlier choice; this one does not need to, because the evidence is
     * the same engine facts plus the rewind.
     *
     * <p>Engine-held facts: the engine's ability instance is the pilot's
     * card/ability ({@link #sameActionAbility}); its targets are not all
     * chosen; every target the pilot was sent a decision for is chosen; some
     * target with a minimum above zero is empty and was never sent to the pilot
     * ({@link #askedTargetObjects}); and {@link XmageStateFingerprint} equals
     * the one taken before the engine started. A declined or vetoed target, a
     * target on another card, or an action that left the game changed keeps
     * failing closed with XMAGE_ACTION_EXECUTION_FAILED.
     */
    boolean reversedUnchoosableAbilityTarget(Ability acting, Game game, String stateBefore) {
        Ability engine = engineActionAbility;
        if (game == null || stateBefore == null || !sameActionAbility(engine, acting)) {
            return false;
        }
        Targets targets = engine.getTargets();
        if (targets == null || targets.isEmpty() || targets.isChosen(game)) {
            return false;
        }
        for (Target target : targets) {
            if (askedTargetObjects.contains(target) && !target.isChosen(game)) {
                return false;
            }
        }
        if (!hasEmptyUnaskedRequiredTarget(targets)) {
            return false;
        }
        return stateBefore.equals(XmageStateFingerprint.ofOrNull(game));
    }


    /**
     * True only when the engine reversed an ACTIVATION because the life it
     * promised in several costs together exceeds the life total, and the game
     * is back exactly where it was.
     *
     * <p>Lashwrithe's "Equip {B/P}{B/P}" with 2 life: the pilot answers Yes to
     * each "pay 2 life instead of {B}" (CR 107.4f), each answer alone is
     * affordable, and the engine turns them into two {@code PayLifeCost}s. The
     * first is paid, the second is not (CR 119.4: a player can pay life only up
     * to their life total, so the cost is unpaid under CR 118.3),
     * {@code AbilityImpl.activate} returns false and {@code playAbility}
     * restores its bookmark (CR 601.2e / 727).
     *
     * <p>A single promise falls short the same way when a painland tapped in
     * the mana step took the life (Tekuthal, Inquiry Dominus, #2686).
     *
     * <p>Engine-held facts, read after the attempt: it is the pilot's
     * ability ({@link #sameActionAbility}); its mana is paid; the FIRST unpaid
     * cost is a static "pay N life" {@code PayLifeCost}; the life already paid
     * by such costs plus N exceeds the life total, either now or as it was
     * recorded once the mana was paid ({@link #lifeAfterActivationManaPayment},
     * the restore gives that life back); and {@link XmageStateFingerprint} equals the one taken
     * before the engine started, so the life total is the one the payments were
     * checked against. A dynamic amount (the text carries no number), a first
     * unpaid cost of another kind or enough life keeps failing closed.
     */
    boolean reversedChainedLifeCost(Ability acting, Game game, String stateBefore) {
        Ability engine = engineActionAbility;
        if (game == null || stateBefore == null || !sameActionAbility(engine, acting)) {
            return false;
        }
        ManaCosts<ManaCost> manaCostsToPay = engine.getManaCostsToPay();
        if (manaCostsToPay == null || !manaCostsToPay.isPaid()) {
            return false;
        }
        Costs<Cost> costs = engine.getCosts();
        if (costs == null || costs.isEmpty()) {
            return false;
        }
        int paidLife = 0;
        Cost unpaid = null;
        for (Cost cost : costs) {
            if (cost.isPaid()) {
                if (cost instanceof PayLifeCost life) {
                    paidLife += life.getLifePaid();
                }
            } else {
                unpaid = cost;
                break;
            }
        }
        if (!(unpaid instanceof PayLifeCost)) {
            return false;
        }
        java.util.regex.Matcher amount = STATIC_LIFE_COST.matcher(unpaid.getText());
        if (!amount.matches()) {
            return false;
        }
        int promised = paidLife + Integer.parseInt(amount.group(1));
        int available = lifeAfterActivationManaPayment == null
                ? getLife()
                : Math.min(getLife(), lifeAfterActivationManaPayment);
        if (available >= promised) {
            return false;
        }
        return stateBefore.equals(XmageStateFingerprint.ofOrNull(game));
    }

    private static final java.util.regex.Pattern STATIC_LIFE_COST =
            java.util.regex.Pattern.compile("pay (\\d+) life");

    private boolean hasEmptyUnaskedRequiredTarget(Iterable<Target> targets) {
        for (Target target : targets) {
            if (target.getMinNumberOfTargets() > 0
                    && target.getSize() == 0
                    && !askedTargetObjects.contains(target)) {
                return true;
            }
        }
        return false;
    }

    /**
     * The targets of one cost. {@code TapTargetCost} keeps its target in a
     * private field instead of {@code getTargets()}.
     */
    private static List<Target> costTargets(Cost cost) {
        List<Target> out = new ArrayList<>(cost.getTargets());
        if (cost instanceof TapTargetCost tap && tap.getTarget() != null) {
            out.add(tap.getTarget());
        }
        return out;
    }

    /**
     * True when {@code engine}, an ability instance the ENGINE handed to a
     * callback, is the ability the pilot chose: same source object, and for an
     * activated ability the same original id (a land tapped for mana during
     * the payment calls back with its own mana ability, which is never the
     * action being decided). A cast compares the card alone: the engine casts
     * a copy of the spell ability, and Flashback casts the card's own.
     */
    private static boolean sameActionAbility(Ability engine, Ability acting) {
        if (engine == null || acting == null
                || engine.getSourceId() == null
                || !engine.getSourceId().equals(acting.getSourceId())) {
            return false;
        }
        if (acting instanceof SpellAbility) {
            return engine instanceof SpellAbility;
        }
        return engine.getOriginalId() != null
                && engine.getOriginalId().equals(acting.getOriginalId());
    }

    /**
     * Records the engine's ability for {@link #engineActionAbility} when it is
     * the pilot's card or ability (see {@link #sameActionAbility}).
     */
    private void recordEngineActionAbility(Ability source) {
        if (sameActionAbility(source, actingAbility)) {
            engineActionAbility = source;
        }
    }

    /**
     * #920 boundary tests only: package-private, no production caller. Mirrors
     * what {@link #priority} and the engine callbacks record: the chosen
     * ability, the ability instance the engine used and the targets the pilot
     * was sent a decision for.
     */
    void recordEngineActionForBoundaryTest(Ability acting, Ability engine, Target... asked) {
        actingAbility = acting;
        engineActionAbility = null;
        recordEngineActionAbility(engine);
        askedTargetObjects.clear();
        askedTargetObjects.addAll(List.of(asked));
    }

    /**
     * #703: true only when the engine itself reversed the activation because
     * the announced X left a REQUIRED target with no legal choice.
     *
     * <p>Both halves are engine-held facts, read after the attempt:
     * <ol>
     *   <li>XMage handed this exact ability to {@code announceX} during the
     *       current action, i.e. an X was actually announced for it (the
     *       cost-announcement half of the signature); and</li>
     *   <li>the ability the engine activated still carries a target whose
     *       minimum is greater than zero with nothing chosen, so
     *       {@code Targets.isChosen(game)} is false.</li>
     * </ol>
     *
     * <p>(2) is the discriminator: {@code AbilityImpl.activate} returns false
     * at its {@code chooseTargets} check only when {@code isChosen(game)} is
     * false, so an unchosen required target on the activated ability IS the
     * engine's own statement that the announcement could not be completed.
     * XMage reached that state without asking the player because
     * {@code Targets.makeChoice} skips a target whose {@code canChoose} is
     * false (Targets.java:105), which is why {@link #emptyRequiredTarget} —
     * only ever set from the bridge's own target callback — cannot see it.
     *
     * <p>No legality is recomputed here: no filter is re-evaluated, no X is
     * re-derived, and no option is reconstructed. The ability is the instance
     * the engine activated (see {@link #xAnnouncedAbility}), not the
     * pre-activation copy the bridge holds. Any activation or cast failure
     * without this evidence still fails closed with
     * XMAGE_ACTION_EXECUTION_FAILED.
     *
     * <p>Engine evidence, not a bridge guess. {@code AbilityImpl.activate}
     * calls {@code adjustTargets} and then {@code getTargets().chooseTargets}
     * (pinned XMage 1.4.62, AbilityImpl.java:424/433) for a spell and for an
     * activated ability alike, both before any cost is paid. A target whose
     * legality depends on the announced X narrows to an empty legal set;
     * {@code Targets.makeChoice} then skips it outright when {@code canChoose}
     * is false (Targets.java:105) WITHOUT calling the player, so the bridge's
     * own target callback never runs and {@link #emptyRequiredTarget} — only
     * ever set from that callback — stays false. {@code makeChoice} returns
     * {@code isChosen(game)}, false for a required target, so {@code activate}
     * returns false and {@code PlayerImpl.playAbility} restores its bookmark.
     *
     * <p>Governing chain: CR 602.2b (an activated ability on the stack is
     * activated/put on the stack under 601.2b-i, so an {X} in its cost is
     * announced and its targets chosen under 601.2), CR 601.2c (the player
     * announces their choice of a player, object or zone for each required
     * target), and CR 601.2e's handling of illegal actions: a proposal the
     * game cannot complete is reversed to the moment before it was proposed,
     * so the same player is asked again.
     *
     * <p>{@link #targetChoiceRequested} is defence in depth and keeps its
     * literal meaning: "some bridge target callback ran during this action".
     * It cannot be made a per-target signal and it does not need to be. Read
     * off this bridge's own code, {@code chooseTargetInternal} publishes
     * {@code minimum_selections = min} and
     * {@code XmageFullGameDecisionController} rejects a proposal whose
     * {@code selected.size() < min}, so a pilot cannot decline a REQUIRED
     * target through the lane at all; and {@code Targets.makeChoice} only
     * calls {@code target.chooseTarget} when {@code canChoose} is true, which
     * requires at least one legal option. The flag therefore never excludes a
     * genuine #703 reversal — the engine's silent skip is precisely the case in
     * which no callback ran — and it only ever NARROWS acceptance towards
     * fail-closed: if the bridge was asked for a target and the action still
     * failed, something other than the silent skip failed it, and the correct
     * answer is XMAGE_ACTION_EXECUTION_FAILED.
     *
     * <p>Package-visible for the #703 boundary test, which drives this
     * predicate with real engine objects rather than asserting the flag
     * through a synthetic failure.
     */
    boolean reversedRequiredXTarget(Game game) {
        Ability announced = xAnnouncedAbility;
        if (announced == null || game == null || targetChoiceRequested) {
            return false;
        }
        Targets targets = announced.getTargets();
        if (targets == null || targets.isEmpty() || targets.isChosen(game)) {
            return false;
        }
        for (Target target : targets) {
            if (target.getMinNumberOfTargets() > 0 && target.getSize() == 0) {
                return true;
            }
        }
        return false;
    }

    /**
     * #703 boundary tests only: package-private, no production behaviour
     * change and no production caller. Mirrors exactly what
     * {@link #announceX} records, so a test can reproduce on real engine
     * objects the post-announcement bridge state that
     * {@link #reversedRequiredXTarget} reads.
     */
    void recordAnnouncedAbilityForBoundaryTest(Ability ability) {
        xAnnouncedAbility = ability;
    }

    /**
     * #703 boundary tests only: package-private, no production behaviour
     * change and no production caller. Mirrors exactly what
     * {@link #chooseTargetInternal} records on its first line.
     */
    void recordTargetChoiceRequestedForBoundaryTest(boolean requested) {
        targetChoiceRequested = requested;
    }

    /**
     * #715: true only when the engine reversed {@code activating} because
     * THAT ability's cost choice came back with no legal option.
     *
     * <p>Both halves are engine-held facts, read after the attempt:
     * <ol>
     *   <li>the last choice callback in this action was a NON-targeted choice
     *       whose legal set the engine itself computed to be empty
     *       ({@link #emptyNonTargetChoice}, cleared by any later decision, so
     *       it cannot outlive the empty choice), and</li>
     *   <li>the ability the engine used for that empty choice is the ability
     *       now being activated ({@link #emptyNonTargetChoiceSource}).</li>
     * </ol>
     *
     * <p>(2) is the anti-masking discriminator. An empty optional choice is
     * not by itself proof that the proposal was reversed: it only proves the
     * engine had nothing to offer for THAT cost. A failure raised afterwards by
     * some other ability is not covered by this evidence, and reading it as a
     * reversal would silently swallow a real defect.
     *
     * <p>The two abilities are never the same object: the engine activates
     * {@code ability.copy()} and {@code playAbility} calls {@code newId()} on
     * it, so {@code getId()} differs while {@code getOriginalId()} is carried
     * across unchanged. The comparison is on {@code originalId} — see
     * {@link #emptyNonTargetChoiceSource} for the pinned-engine evidence.
     *
     * <p>No legality is recomputed here: no filter is re-evaluated, no cost is
     * re-derived, and no option is reconstructed. Any activation failure
     * without both halves still fails closed with XMAGE_ACTION_EXECUTION_FAILED.
     */
    boolean reversedEmptyNonTargetChoice(Ability activating) {
        if (!emptyNonTargetChoice || emptyNonTargetChoiceSource == null || activating == null) {
            return false;
        }
        UUID emptyChoiceId = emptyNonTargetChoiceSource.getOriginalId();
        UUID activatingId = activating.getOriginalId();
        return emptyChoiceId != null && emptyChoiceId.equals(activatingId);
    }

    /**
     * #715 boundary tests only: package-private, no production behaviour
     * change and no production caller. Mirrors exactly what
     * {@link #chooseTargetInternal} records on its empty non-targeted branch.
     */
    void recordEmptyNonTargetChoiceForBoundaryTest(Ability source) {
        emptyNonTargetChoice = source != null;
        emptyNonTargetChoiceSource = source;
    }

    /**
     * #749: true only when the engine reversed {@code casting} because a
     * target choice the pilot DID make left a later REQUIRED target of the
     * same spell with no legal option.
     *
     * <p>All facts are engine-held, read after the attempt:
     * <ol>
     *   <li>the ability the engine passed to this action's target callbacks
     *       ({@link #targetCallbackSource}) belongs to the card being cast;</li>
     *   <li>that ability's targets are not all chosen, so
     *       {@code Targets.isChosen(game)} is false: this is why
     *       {@code AbilityImpl.activate} returned false at its
     *       {@code chooseTargets} check (CR 601.2c);</li>
     *   <li>every target the engine actually asked the bridge about is chosen,
     *       so the pilot declined nothing; and</li>
     *   <li>a target with a minimum above zero, which the engine NEVER asked
     *       about, has nothing chosen. {@code Targets.makeChoice} skips a target
     *       only when it is already chosen or its {@code canChoose} is false
     *       (Targets.java:105), so this is the engine's own statement that the
     *       earlier choice left it without a legal option.</li>
     * </ol>
     *
     * <p>CR 601.2c lets a target's legality depend on an earlier choice
     * ("target creature that player controls"). When the chosen player
     * controls no such creature the announcement cannot be completed, and
     * CR 601.2e's handling of illegal actions reverses it. That is what
     * {@code PlayerImpl.cast}'s bookmark restore does, so the same player
     * receives priority again.
     *
     * <p>No legality is recomputed and no filter is re-evaluated. A failure
     * without this evidence (a declined target, a target on another card, or
     * every required target chosen) still fails closed with
     * XMAGE_ACTION_EXECUTION_FAILED.
     */
    boolean reversedDependentRequiredTarget(Ability casting, Game game) {
        Ability source = targetCallbackSource;
        if (source == null || casting == null || game == null || offeredTargetObjects.isEmpty()) {
            return false;
        }
        if (source.getSourceId() == null || !source.getSourceId().equals(casting.getSourceId())) {
            return false;
        }
        Targets targets = source.getTargets();
        if (targets == null || targets.isEmpty() || targets.isChosen(game)) {
            return false;
        }
        boolean skippedRequired = false;
        for (Target target : targets) {
            if (offeredTargetObjects.contains(target)) {
                if (!target.isChosen(game)) {
                    return false;
                }
            } else if (target.getMinNumberOfTargets() > 0 && target.getSize() == 0) {
                skippedRequired = true;
            }
        }
        return skippedRequired;
    }

    /**
     * #749 boundary tests only: package-private, no production caller. Mirrors
     * exactly what {@link #chooseTargetInternal} records on entry.
     */
    void recordTargetCallbackForBoundaryTest(Ability source, Target target) {
        recordTargetCallback(source, target);
    }

    /**
     * #749: records the engine's arguments to a target callback, for
     * {@link #chooseTargetInternal} and {@link #chooseTargetAmount} alike, so
     * every target the engine asked about is known to
     * {@link #reversedDependentRequiredTarget}. Entries from another ability
     * can never match: Target objects belong to one ability instance and the
     * predicate only reads the casting ability's own targets.
     */
    private void recordTargetCallback(Ability source, Target target) {
        targetCallbackSource = source;
        offeredTargetObjects.add(target);
        recordEngineActionAbility(source);
    }

    /**
     * #740: true only when the engine itself reversed {@code casting} because a
     * MANDATORY additional discard cost could not be paid.
     *
     * <p>The card is the issue's own: Big Score, "{@code As an additional cost
     * to cast this spell, discard a card.}" — in XMage a
     * {@code DiscardCardCost}, a {@code DiscardTargetCost} over a
     * {@code TargetCardInHand} (pinned 1.4.62:
     * {@code Mage.Sets/src/mage/cards/b/BigScore.java}: {@code
     * getSpellAbility().addCost(new DiscardCardCost(false))}). With nothing else
     * in hand the cost has no legal choice, CR 118.3 says a cost that cannot be
     * paid is not paid, and {@code AbilityImpl.activate} returns false at its
     * CR 601.2g {@code getCosts().pay(...)} check; {@code PlayerImpl.cast} then
     * runs {@code restoreState(bookmark, ...)}, the CR 601.2e / 727 rewind.
     *
     * <p>All four halves are engine-held facts, read after the attempt:
     * <ol>
     *   <li>the engine asked this bridge to pay mana for a SPELL in this action
     *       ({@link #paidSpellAbility}), which is only reached from
     *       {@code AbilityImpl.activate}'s CR 601.2f step — after the spell was
     *       put on the stack by {@code PlayerImpl.cast};</li>
     *   <li>that same instance's mana costs are fully paid, so CR 601.2g was
     *       actually reached. A cancelled or abandoned payment (the pilot
     *       pressed Cancel, or the caster left) returns from CR 601.2f with the
     *       non-mana costs untouched, and an UNPAID discard cost would then
     *       prove nothing at all;</li>
     *   <li>the FIRST cost of that instance that is still unpaid is a
     *       {@code DiscardTargetCost} whose required target has nothing chosen.
     *       {@code CostsImpl.pay} walks {@code getFirstUnpaid()} and returns
     *       false at the first cost whose {@code pay} fails, so with every
     *       earlier cost paid this is the engine's own record of WHICH cost it
     *       could not pay — no filter is re-evaluated and no cost is re-derived
     *       here; and</li>
     *   <li>the spell card is back in the caster's hand, i.e. it left the stack
     *       and the bookmark restore undid the proposal. A card cannot be in
     *       hand and on the stack at once, and (1) proves it had left.</li>
     * </ol>
     *
     * <p>The anti-masking discriminator is (1)+(4) together: the payment must
     * belong to the very card that is failing now, and that card must be back
     * where the cast started. An unrelated failure in the same action, a cast
     * that never reached payment, and a cast whose non-mana costs were never
     * touched all keep failing closed with XMAGE_ACTION_EXECUTION_FAILED.
     *
     * <p>Recorded narrowness, not repaired: the same cost can also fail with
     * its target CHOSEN (a replacement effect that stops the discard). That is
     * the same engine reversal, but the engine leaves no distinct trace of it,
     * so it stays a fail-closed case rather than a guess. A cost with no mana
     * at all is excluded for the same reason — {@code ManaCostsImpl.pay}
     * short-circuits on an empty mana cost and never calls the bridge, so there
     * is no payment to attribute the failure to.
     */
    boolean reversedUnpayableDiscardCost(Ability casting, Game game) {
        Ability paid = paidSpellAbility;
        // targetChoiceRequested: the engine skipped the discard target without
        // ever asking the bridge (Targets.makeChoice), so no target frame ran.
        if (paid == null || casting == null || game == null || targetChoiceRequested) {
            return false;
        }
        // The payment belongs to the card this cast is casting.
        if (paid.getSourceId() == null || !paid.getSourceId().equals(casting.getSourceId())) {
            return false;
        }
        // CR 601.2f completed: otherwise CR 601.2g never ran.
        ManaCosts<ManaCost> manaCostsToPay = paid.getManaCostsToPay();
        if (manaCostsToPay == null || !manaCostsToPay.isPaid()) {
            return false;
        }
        // CR 601.2g stopped at this cost: CostsImpl.pay returns false at the
        // first cost whose pay() fails, and every earlier cost is paid.
        Costs<Cost> costs = paid.getCosts();
        if (costs == null || costs.isEmpty()) {
            return false;
        }
        Cost unpaid = null;
        for (Cost cost : costs) {
            if (!cost.isPaid()) {
                unpaid = cost;
                break;
            }
        }
        if (!(unpaid instanceof DiscardTargetCost discardCost)) {
            return false;
        }
        // The engine had no legal choice for it and chose nothing
        // (Targets.makeChoice skips a target whose canChoose is false,
        // Targets.java:105), which is what left the cost unpaid.
        boolean unchosenRequiredTarget = false;
        for (Target target : discardCost.getTargets()) {
            if (target.getMinNumberOfTargets() > 0 && target.getSize() == 0) {
                unchosenRequiredTarget = true;
                break;
            }
        }
        if (!unchosenRequiredTarget) {
            return false;
        }
        // The rewind itself: the card the engine moved onto the stack is back in
        // the caster's hand.
        Card spellCard = game.getCard(paid.getSourceId());
        return spellCard != null
                && Zone.HAND.match(game.getState().getZone(spellCard.getMainCard().getId()));
    }

    /**
     * #747: true only when the engine itself reversed {@code casting} because a
     * life payment fixed during the cast could no longer be paid.
     *
     * <p>Fire Covenant: "As an additional cost to cast this spell, pay X life."
     * X is announced in CR 601.2b, up to the caster's life total
     * ({@code PayVariableLifeCost.getMaxValue}), and
     * {@code AbilityImpl.handleOtherXCosts} inserts a fixed {@code PayLifeCost}
     * of X. If a mana ability used in CR 601.2g's mana step costs life (a
     * painland: "deals 1 damage to you"), the life total can fall below X
     * before the life is paid. CR 119.4 lets a player pay life only up to
     * their life total, so the cost is not paid (CR 118.3),
     * {@code AbilityImpl.activate} returns false ("activate failed - non mana
     * costs") and {@code PlayerImpl.cast} restores its bookmark: the CR 601.2e
     * rewind.
     *
     * <p>#2679: a Phyrexian mana symbol answered with "pay 2 life" (CR 107.4f)
     * promises life the same way. Nissa, Ascended Animist with 2 life, Yes to
     * one symbol, then a Talisman's 1 damage in the mana step.
     *
     * <p>Engine-held facts, read after the attempt, as in
     * {@link #reversedUnpayableDiscardCost}:
     * <ol>
     *   <li>the engine asked this bridge to pay mana for this very card
     *       ({@link #paidSpellAbility}), and that instance's mana costs are
     *       fully paid, so the non-mana step was reached;</li>
     *   <li>the FIRST unpaid cost of that instance is a {@code PayLifeCost}
     *       ({@code CostsImpl.pay} stops at the first cost whose pay fails);</li>
     *   <li>the life those costs promise exceeds the caster's life recorded
     *       once the spell's mana was paid ({@link #lifeAfterSpellManaPayment});
     *       the restore has already given that life back, so it is recorded at
     *       payment time. The promise is every {@code PayLifeCost} already paid
     *       plus the unpaid one: the announced X of the paid
     *       {@code PayVariableLifeCost} it was fixed from, else the number in
     *       its text. A dynamic amount keeps failing closed; and</li>
     *   <li>the card is back in the zone it was cast from, i.e. the rewind
     *       happened.</li>
     * </ol>
     */
    boolean reversedUnpayableLifeCost(Ability casting, Game game, Zone castOrigin) {
        Ability paid = paidSpellAbility;
        if (paid == null || casting == null || game == null) {
            return false;
        }
        if (paid.getSourceId() == null || !paid.getSourceId().equals(casting.getSourceId())) {
            return false;
        }
        ManaCosts<ManaCost> manaCostsToPay = paid.getManaCostsToPay();
        if (manaCostsToPay == null || !manaCostsToPay.isPaid()) {
            return false;
        }
        Costs<Cost> costs = paid.getCosts();
        if (costs == null || costs.isEmpty()) {
            return false;
        }
        int paidLife = 0;
        Cost unpaid = null;
        for (Cost cost : costs) {
            if (!cost.isPaid()) {
                unpaid = cost;
                break;
            }
            if (cost instanceof PayLifeCost life) {
                paidLife += life.getLifePaid();
            }
        }
        if (!(unpaid instanceof PayLifeCost lifeCost) || lifeAfterSpellManaPayment == null) {
            return false;
        }
        // CR 119.4: more life than the caster had once the mana was paid. The
        // engine's own canPay cannot be asked here: the restore already gave the
        // life back.
        // handleOtherXCosts places the PayLifeCost it fixed from an announced X
        // just before the paid PayVariableLifeCost, which holds the amount.
        Integer announced = null;
        int next = costs.indexOf(unpaid) + 1;
        if (next < costs.size() && costs.get(next) instanceof PayVariableLifeCost variable
                && variable.isPaid()) {
            announced = variable.getAmount();
        }
        if (announced == null) {
            java.util.regex.Matcher amount = STATIC_LIFE_COST.matcher(lifeCost.getText());
            if (!amount.matches()) {
                return false;
            }
            announced = Integer.parseInt(amount.group(1));
        }
        if (paidLife + announced <= lifeAfterSpellManaPayment) {
            return false;
        }
        Card spellCard = game.getCard(paid.getSourceId());
        return spellCard != null && castOrigin != null
                && castOrigin == game.getState().getZone(spellCard.getMainCard().getId());
    }

    /**
     * #747: true only when the engine refused to cast {@code casting} before
     * it asked the player anything at all.
     *
     * <p>Resculpt ("Exile target artifact or creature") after an opponent's
     * "creatures you control can't be the targets of blue or black spells this
     * turn": XMage's playable check reads the card in hand, which is not yet a
     * blue spell, so it offers the cast; on the stack the spell has no legal
     * target. {@code Targets.chooseTargets} skips a target whose
     * {@code canChoose} is false without asking (Targets.java:105),
     * {@code AbilityImpl.activate} returns false at its CR 601.2c check and
     * {@code PlayerImpl.cast} restores its bookmark. XMage's own human player
     * sees the same: the cast does nothing and priority returns.
     *
     * <p>Engine-held facts, taken around the attempt:
     * <ol>
     *   <li>the engine handed the pilot no decision during the attempt (the
     *       controller's decision count is unchanged), and no bridge callback
     *       left any trace: no target was requested, no mana was asked for, no
     *       X was announced, no mode or cost choice came back empty;</li>
     *   <li>the spell has a target with a minimum above zero, and nothing was
     *       chosen for it (for a Flashback cast, on the card's own spell
     *       ability that the engine resolves; #864); and</li>
     *   <li>the card is back in the zone the cast started from and the stack
     *       holds exactly what it held before: the rewind happened.</li>
     * </ol>
     * A failure after any choice, or one that leaves the card or the stack
     * changed, still fails closed with XMAGE_ACTION_EXECUTION_FAILED.
     */
    boolean reversedBeforeAnyChoice(
            Ability casting,
            Game game,
            Zone origin,
            int stackBefore,
            long decisionsBefore
    ) {
        if (casting == null || game == null || origin == null) {
            return false;
        }
        if (decisionController.decisionCount() != decisionsBefore
                || targetChoiceRequested
                || paidSpellAbility != null
                || xAnnouncedAbility != null
                || emptyNonTargetChoice
                || noViableMode
                || paymentCancelled) {
            return false;
        }
        if (!hasUnchosenRequiredTarget(castSpellAbility(casting, game))) {
            return false;
        }
        Card card = game.getCard(casting.getSourceId());
        return card != null
                && origin == game.getState().getZone(card.getMainCard().getId())
                && game.getStack().size() == stackBefore;
    }

    /**
     * The ability whose targets the engine chooses for a cast, read without
     * side effects. For most spells that is the ability the pilot picked. A
     * Flashback (or Harmonize) ability carries no targets itself, the engine
     * casts a copy of the card's own spell ability. The engine's
     * {@code getSpellAbilityToResolve} is NOT used here: on the pilot's
     * original ability it registers a replacement effect ("exile it if it
     * leaves the stack") on every call, which a reversed cast must not leave
     * behind (#864). Split and modal double-faced cards pick a half by name;
     * they are not resolved here, so they keep failing closed.
     */
    private static Ability castSpellAbility(Ability casting, Game game) {
        if (casting instanceof CastFromGraveyardAbility) {
            Card card = game.getCard(casting.getSourceId());
            if (card != null
                    && !(card instanceof SplitCard)
                    && !(card instanceof ModalDoubleFacedCard)
                    && card.getSpellAbility() != null) {
                return card.getSpellAbility();
            }
        }
        return casting;
    }

    private static boolean hasUnchosenRequiredTarget(Ability ability) {
        for (Target target : ability.getTargets()) {
            if (target.getMinNumberOfTargets() > 0 && target.getSize() == 0) {
                return true;
            }
        }
        return false;
    }

    /**
     * #815: true only when the engine reversed {@code casting} because it could
     * not select the number of modes the spell requires, without the pilot
     * having been asked to pick a mode.
     *
     * <p>Blinding Beam ("Choose one -- Tap two target creatures; creatures
     * don't untap during target player's next untap step. Entwine {1}"):
     * answering Yes to the Entwine prompt makes {@code EntwineAbility.changeModes}
     * require every mode, and {@code Modes.choose} adds the modes automatically
     * (no mode decision) but only those whose targets can be chosen. With
     * fewer than two creatures "tap two target creatures" cannot be chosen, so
     * fewer modes are selected than required, {@code Modes.isSelectedValid} is
     * false, {@code AbilityImpl.activate} returns false and
     * {@code PlayerImpl.cast} restores its bookmark (CR 700.2b, CR 601.2e). The
     * bookmark restore also resets the Modes minimum, so the reversal is
     * identified by what the bridge saw instead.
     *
     * <p>Facts, read after the attempt:
     * <ol>
     *   <li>the pilot answered Yes to a prompt of this very card, and the card
     *       carries an engine {@code OptionalAdditionalModeSourceCosts}
     *       ability (Entwine), the engine's own mechanism that forces every
     *       mode;</li>
     *   <li>the card is modal and one of its modes has a required target the
     *       engine itself reports as not choosable
     *       ({@code Target.canChoose}, as {@link #modeTargetsAvailable});</li>
     *   <li>the pilot was never asked for a mode, a target, mana or X and no
     *       cancellation or empty choice was recorded; and</li>
     *   <li>the card is back in the zone the cast started from and the stack
     *       holds what it held before.</li>
     * </ol>
     * Anything else still fails closed with XMAGE_ACTION_EXECUTION_FAILED.
     */
    boolean reversedUnsatisfiableModeCount(
            Ability casting,
            Game game,
            Zone origin,
            int stackBefore
    ) {
        if (casting == null || game == null || origin == null) {
            return false;
        }
        if (modeChoiceRequested
                || targetChoiceRequested
                || paidSpellAbility != null
                || xAnnouncedAbility != null
                || emptyNonTargetChoice
                || noViableMode
                || paymentCancelled) {
            return false;
        }
        Ability accepted = acceptedOptionalCostSource;
        if (accepted == null || accepted.getSourceId() == null
                || !accepted.getSourceId().equals(casting.getSourceId())) {
            return false;
        }
        Card card = game.getCard(casting.getSourceId());
        Modes modes = casting.getModes();
        if (card == null || modes == null || modes.size() < 2) {
            return false;
        }
        boolean forcesModes = false;
        for (Ability ability : card.getAbilities(game)) {
            if (ability instanceof mage.abilities.costs.OptionalAdditionalModeSourceCosts) {
                forcesModes = true;
                break;
            }
        }
        if (!forcesModes) {
            return false;
        }
        boolean unchoosableMode = false;
        try {
            for (Mode mode : modes.values()) {
                if (!modeTargetsChoosable(mode.getTargets(), casting, game)) {
                    unchoosableMode = true;
                    break;
                }
            }
            if (!unchoosableMode) {
                unchoosableMode = !modeTargetsChoosable(casting.getTargets(), casting, game);
            }
        } catch (RuntimeException ignored) {
            return false;
        }
        return unchoosableMode
                && origin == game.getState().getZone(card.getMainCard().getId())
                && game.getStack().size() == stackBefore;
    }

    /** #815 boundary tests only: mirrors what {@link #chooseBoolean} records on Yes. */
    void recordAcceptedOptionalCostForBoundaryTest(Ability source) {
        acceptedOptionalCostSource = source;
    }

    /** #815 boundary tests only: mirrors the flag {@link #chooseMode} sets. */
    void recordModeChoiceRequestedForBoundaryTest(boolean requested) {
        modeChoiceRequested = requested;
    }

    /**
     * #747 boundary tests only: package-private, no production caller. Mirrors
     * exactly what {@link #playMana} records once a mana step of the spell ends.
     */
    void recordLifeAfterSpellManaPaymentForBoundaryTest(Integer life) {
        lifeAfterSpellManaPayment = life;
    }

    /** #747 boundary tests only: the controller's decision count, read-only. */
    long decisionCountForBoundaryTest() {
        return decisionController.decisionCount();
    }

    /**
     * #740 boundary tests only: package-private, no production behaviour change
     * and no production caller. Mirrors exactly what {@link #playMana} records.
     */
    void recordPaidSpellAbilityForBoundaryTest(Ability ability) {
        paidSpellAbility = ability;
    }

    @Override
    public boolean choose(Outcome outcome, Target target, Ability source, Game game) {
        return chooseTargetInternal(outcome, false, target, source, game, null, null);
    }

    @Override
    public boolean choose(
            Outcome outcome,
            Target target,
            Ability source,
            Game game,
            Map<String, Serializable> options
    ) {
        JsonObject context = new JsonObject();
        if (options != null && !options.isEmpty()) {
            JsonObject supplied = new JsonObject();
            options.entrySet().stream()
                    .sorted(Map.Entry.comparingByKey())
                    .forEach(entry -> supplied.addProperty(
                            entry.getKey(),
                            String.valueOf(entry.getValue())
                    ));
            context.add("xmage_options", supplied);
        }
        context.addProperty("outcome", outcome == null ? "neutral" : outcome.name().toLowerCase());
        return chooseTargetInternal(outcome, false, target, source, game, null, context);
    }

    @Override
    public boolean choose(
            Outcome outcome,
            Cards cards,
            TargetCard target,
            Ability source,
            Game game
    ) {
        JsonObject supplied = null;
        // WS229 F-RULES-03 disposition: bottom-of-library selection is
        // identified by the native putCardsOnBottomOfLibrary path (callback
        // identity), never by prompt-text heuristics in the Lab.
        if (BOTTOM_SELECTION.get()) {
            supplied = new JsonObject();
            supplied.addProperty("bottom_of_library_selection", true);
        }
        return chooseTargetInternal(outcome, false, target, source, game, cards, supplied);
    }

    @Override
    public boolean chooseTarget(Outcome outcome, Target target, Ability source, Game game) {
        JsonObject supplied = null;
        // #866: the engine's London mulligan asks for its bottom card through
        // this callback, not through choose(Outcome, Cards, ...). The marker
        // is set by the engine path itself (XmageLondonMulligan), never
        // derived from prompt text (F-RULES-03).
        if (XmageLondonMulligan.londonBottomInProgress()) {
            supplied = new JsonObject();
            supplied.addProperty("bottom_of_library_selection", true);
        }
        return chooseTargetInternal(outcome, true, target, source, game, null, supplied);
    }

    @Override
    public boolean chooseTarget(
            Outcome outcome,
            Cards cards,
            TargetCard target,
            Ability source,
            Game game
    ) {
        return chooseTargetInternal(outcome, true, target, source, game, cards, null);
    }

    @Override
    public boolean chooseTargetAmount(
            Outcome outcome,
            TargetAmount target,
            Ability source,
            Game game
    ) {
        witness("target_amount", target, source);
        recordTargetCallback(source, target);
        target.prepareAmount(source, game);
        Set<UUID> possible = offeredTargets(target, source, game, null);
        List<UUID> sorted = possible.stream()
                .sorted(XmageStableOrder.objects(game))
                .toList();
        if (sorted.isEmpty()) {
            return false;
        }

        askedTargetObjects.add(target);
        JsonArray options = objectOptions(sorted, game, "target_amount");
        int remaining = target.getAmountRemaining();
        JsonObject context = new JsonObject();
        // CR 601.2d: the whole amount is divided among the chosen targets. When
        // this is the last target that can still be chosen (one target left on
        // offer, or the target count reaches its maximum with this one), it must
        // receive the rest: a smaller share would leave an amount no target can
        // take, and the engine refuses the cast (#747, Fire Covenant).
        int maxTargets = target.getMaxNumberOfTargets();
        boolean lastTarget = sorted.size() == 1
                || (maxTargets > 0 && maxTargets - target.getSize() == 1);
        // "Up to" and "any number of" divisions may choose no target at all; once one
        // is chosen the whole amount has to be divided (TargetAmount.isChosen).
        int minimum = target.getSize() == 0 && target.getMinNumberOfTargets() == 0 ? 0 : 1;
        context.addProperty("numeric_min", lastTarget ? Math.max(1, remaining) : 1);
        context.addProperty("numeric_max", Math.max(1, remaining));
        context.addProperty("amount_remaining", remaining);
        context.addProperty("outcome", outcome == null ? "neutral" : outcome.name().toLowerCase());

        XmageFullGameDecisionController.DecisionResponse response;
        try {
            response = request(
                    game,
                    "target_amount",
                    target.getMessage(game),
                    minimum,
                    1,
                    options,
                    context,
                    source
            );
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the caster left mid-cast; XMage's own player chooses no
            // target once it cannot respond, which abandons the cast.
            return false;
        }
        if (minimum == 0 && response.selectedOptionIds().isEmpty()) {
            optionalChoiceDeclined = true;
            recordNativeReturn(answeredDecisionOffset(), null, 0);
            return false;
        }
        String selected = requireSingle(response);
        int amount = requireNumericChoice(response, "target_amount");
        UUID targetId = UUID.fromString(selected);
        // #689 P3: the answered offset is taken before addTarget, which runs
        // game.replaceEvent(TargetEvent) first and can raise a nested frame.
        long answered = answeredDecisionOffset();
        target.addTarget(targetId, amount, source, game);
        // #689: the target id and amount handed to XMage are the selected ones.
        recordNativeReturn(answered, targetId, amount);
        return true;
    }

    @Override
    public boolean chooseMulligan(Game game) {
        witness("mulligan");
        JsonArray options = new JsonArray();
        String keep = optionId("mulligan", "keep");
        String mulligan = optionId("mulligan", "mulligan");
        options.add(XmageFullGameDecisionController.option(
                keep, "Keep opening hand", "keep", new JsonObject()
        ));
        options.add(XmageFullGameDecisionController.option(
                mulligan, "Take mulligan", "mulligan", new JsonObject()
        ));
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "mulligan",
                    "Keep or mulligan",
                    1,
                    1,
                    options,
                    new JsonObject(),
                    null
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the player left before the game began. XMage's own player
            // keeps once it cannot respond; its hand left the game with it.
            return false;
        }
        // #689: the boolean handed to XMage is the selected option's value.
        recordNativeReturn(answeredDecisionOffset(), mulligan.equals(selected));
        return mulligan.equals(selected);
    }

    @Override
    public boolean chooseUse(
            Outcome outcome,
            String message,
            Ability source,
            Game game
    ) {
        JsonObject context = new JsonObject();
        context.addProperty("outcome", outcome == null ? "neutral" : outcome.name().toLowerCase());
        addEffectResolutionManaHint(context, source);
        return chooseBoolean(message, "choose_use", "Yes", "No", source, game, context);
    }

    @Override
    public boolean chooseUse(
            Outcome outcome,
            String message,
            String secondMessage,
            String trueText,
            String falseText,
            Ability source,
            Game game
    ) {
        JsonObject context = new JsonObject();
        context.addProperty("outcome", outcome == null ? "neutral" : outcome.name().toLowerCase());
        addEffectResolutionManaHint(context, source);
        if (secondMessage != null) {
            context.addProperty("secondary_prompt", secondMessage);
        }
        return chooseBoolean(
                message,
                "choose_use",
                trueText == null ? "Yes" : trueText,
                falseText == null ? "No" : falseText,
                source,
                game,
                context
        );
    }

    /** Native effect cost, only when the exact caller and current effect are unambiguous. */
    private static void addEffectResolutionManaHint(JsonObject context, Ability source) {
        if (source == null || source.getEffects() == null || source.getEffects().size() != 1) {
            return;
        }
        Effect effect = source.getEffects().get(0);
        if (effect == null || effect.getClass() != DoIfCostPaid.class) {
            return;
        }
        String caller = DoIfCostPaid.class.getName() + "#apply";
        boolean direct = StackWalker.getInstance().walk(frames -> {
            List<String> calls = frames
                    .filter(frame -> !frame.getClassName().equals(XmageFullGamePlayer.class.getName()))
                    .map(frame -> frame.getClassName() + "#" + frame.getMethodName())
                    .toList();
            return !calls.isEmpty() && caller.equals(calls.get(0))
                    && calls.stream().filter(caller::equals).count() == 1;
        });
        if (!direct) {
            return;
        }
        Cost cost = ((DoIfCostPaid) effect).getCost();
        if (!(cost instanceof ManaCost)) {
            return;
        }
        String text = cost.getText();
        if (text == null || !text.matches("(?:\\{(?:[0-9]+|[WUBRGC])\\})+")) {
            return;
        }
        context.addProperty("optional_mana_cost", text);
        context.addProperty("optional_mana_cost_scope", "effect_resolution");
    }

    @Override
    public boolean choose(Outcome outcome, Choice choice, Game game) {
        witness("choice", choice);
        // WS92-D4 key-mode Choice projection (systemic reacquisition).
        // Alternative-cost and modal menus carry items in keyChoices while the
        // plain choice set stays empty; projecting zero options would silently
        // cancel the cast. Project key -> engine text and record the pick by
        // key. The engine alone supplies the eligible set; the adapter never
        // computes legality.
        boolean keyed = choice.isKeyChoice() && !choice.getKeyChoices().isEmpty();
        // The permission menu numbers its entries by position, so its keys name no
        // object: it is ordered by its text, and the position is shown instead of the key.
        // Two permitting objects with the same text stay in the order in which the engine
        // collected them (an insertion-ordered set over its effect list, equal for equal
        // games); nothing in the choice tells them apart.
        boolean unstableKeys = keyed && "Choose the permitting object".equals(choice.getMessage());
        List<String> values = new ArrayList<>(
                keyed ? choice.getKeyChoices().keySet() : choice.getChoices());
        values.sort(String::compareTo);
        if (unstableKeys) {
            values.sort(Comparator.comparing(key -> choiceText(choice.getKeyChoices().get(key))));
        }
        JsonArray options = new JsonArray();
        Map<String, String> byOption = new HashMap<>();
        for (int index = 0; index < values.size(); index++) {
            String value = values.get(index);
            String shown = unstableKeys ? Integer.toString(index) : value;
            String text = choiceText(keyed ? choice.getKeyChoices().get(value) : value);
            String optionId = keyed ? optionId("choice-key", shown) : optionId("choice", text);
            JsonObject metadata = new JsonObject();
            if (keyed) {
                metadata.addProperty("choice_key", shown);
            }
            String label = text == null ? shown : text;
            metadata.addProperty("choice", label);
            options.add(XmageFullGameDecisionController.option(optionId, label, "choice", metadata));
            byOption.put(optionId, value);
        }
        if (options.isEmpty()) {
            return false;
        }
        int minimum = minimumFor(choice);
        List<String> selected;
        try {
            selected = request(
                    game,
                    "choice",
                    choicePrompt(choice),
                    minimum,
                    1,
                    options,
                    outcomeContext(outcome),
                    null
            ).selectedOptionIds();
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the chooser left; XMage's own player returns false.
            return false;
        }
        if (selected.isEmpty()) {
            optionalChoiceDeclined = true;
            recordNativeReturn(answeredDecisionOffset(), keyed, null);
            return false;
        }
        String value = byOption.get(selected.get(0));
        if (value == null) {
            fail("ILLEGAL_ACTION", "choice option disappeared: " + selected);
        }
        if (keyed) {
            choice.setChoiceByKey(value, false);
        } else {
            choice.setChoice(value);
        }
        // #689: the key or value handed to XMage is the selected option's.
        recordNativeReturn(answeredDecisionOffset(), keyed, value);
        return true;
    }

    /**
     * The engine lets its player cancel a choice that is not required. The colour of
     * mana is never optional: the source is already tapped for it.
     */
    static int minimumFor(Choice choice) {
        return choice.isRequired() || choice.isManaColorChoice() ? 1 : 0;
    }

    private static final java.util.regex.Pattern CHOICE_SHORT_ID =
            java.util.regex.Pattern.compile(" \\[[0-9a-z]{1,8}\\]");

    /**
     * WS92-D4 twin-stable choice text (systemic reacquisition). Strips
     * per-game identity from engine choice text (UUIDs plus GameLog short-id
     * suffixes like "Force of Will [bd5]"); Rules content untouched.
     */
    private static String choiceText(String text) {
        if (text == null) {
            return null;
        }
        String redacted = XmageFullGameDecisionController.redactObjectIds(text);
        return CHOICE_SHORT_ID.matcher(redacted).replaceAll(" [#]");
    }

    /** Engine choice message (with sub-message) or the legacy generic prompt. */
    private static String choicePrompt(Choice choice) {
        try {
            String message = choice.getMessage();
            String sub = choice.getSubMessage();
            String combined = ((message == null ? "" : message)
                    + " " + (sub == null ? "" : sub)).trim();
            if (!combined.isEmpty()) {
                return choiceText(combined);
            }
        } catch (RuntimeException ignored) {
            // Fall through to the legacy prompt.
        }
        return "Choose option";
    }

    @Override
    public boolean choosePile(
            Outcome outcome,
            String message,
            List<? extends Card> pile1,
            List<? extends Card> pile2,
            Game game
    ) {
        witness("pile", pile1, pile2);
        JsonArray options = new JsonArray();
        String first = optionId("pile", "1");
        String second = optionId("pile", "2");
        options.add(XmageFullGameDecisionController.option(
                first, "Pile 1", "pile", pileMetadata(pile1, game)
        ));
        options.add(XmageFullGameDecisionController.option(
                second, "Pile 2", "pile", pileMetadata(pile2, game)
        ));
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "pile",
                    message,
                    1,
                    1,
                    options,
                    outcomeContext(outcome),
                    null
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the chooser left; XMage's own player returns false. Both
            // piles' cards belong to the departed player and left with it.
            return false;
        }
        // #689 P3: XMage reads pile 1 as true, pile 2 as false. The selected pile's
        // own card ids are recorded beside the boolean, so the test binds the
        // answer to the engine's pile rather than to the display label (the
        // argument witness is a single slot and is overwritten by the next
        // frame long before S1 reads it).
        List<? extends Card> chosen = first.equals(selected) ? pile1 : pile2;
        recordNativeReturn(answeredDecisionOffset(), first.equals(selected),
                List.copyOf(chosen.stream().map(card -> card.getId().toString()).toList()));
        return first.equals(selected);
    }

    @Override
    public boolean playMana(
            Ability ability,
            ManaCost unpaid,
            String promptText,
            Game game
    ) {
        String inFlight = ability == null ? null : activationKey(ability);
        if (inFlight != null) {
            manaPaymentsInFlight.push(inFlight);
        }
        try {
            return playManaFrame(ability, unpaid, promptText, game);
        } finally {
            if (inFlight != null) {
                manaPaymentsInFlight.pop();
            }
            // #747: the caster's life once this mana step of the spell is done.
            // A mana ability that costs life (a painland) has already resolved
            // here; the bookmark restore after a failed cast gives the life
            // back, so reversedUnpayableLifeCost cannot read it afterwards.
            if (ability != null && ability == paidSpellAbility) {
                lifeAfterSpellManaPayment = getLife();
            } else if (ability != null && sameActionAbility(ability, actingAbility)) {
                lifeAfterActivationManaPayment = getLife();
            }
        }
    }

    private boolean playManaFrame(
            Ability ability,
            ManaCost unpaid,
            String promptText,
            Game game
    ) {
        witness("mana_payment", ability, unpaid);
        // #740: this is the ability instance the engine is paying CR 601.2f on,
        // i.e. the cast copy it put on the stack. Keeping it lets
        // reversedUnpayableDiscardCost read the engine's OWN post-payment cost
        // state instead of re-deriving legality from the pre-cast object the
        // bridge holds. Only the first spell of the action is kept: the lands
        // tapped to fund it call back in here with their own mana abilities.
        if (paidSpellAbility == null && ability instanceof SpellAbility) {
            paidSpellAbility = ability;
        }
        // getPlayable is a UI "playable" list and returns nothing while declare attackers
        // is in its pre-step part (PlayerImpl.SILENT_PHASES_STEPS) - exactly when attack
        // costs such as Ghostly Prison's are paid (CR 508.1h/i). Add the engine's own
        // per-object usable mana abilities of the player's permanents, as XMage's human
        // player uses while paying (getUseableManaAbilities: canActivate + canUse checks).
        Map<UUID, ActivatedAbility> usableManaAbilities = new LinkedHashMap<>();
        PlayableWithMana offered = playableWithManaAvailable(game);
        offered.playable().stream()
                .filter(Ability::isManaAbility)
                .forEach(manaAbility -> usableManaAbilities.putIfAbsent(manaAbility.getId(), manaAbility));
        for (Permanent permanent : game.getBattlefield().getAllActivePermanents(getId())) {
            getUseableManaAbilities(permanent, Zone.BATTLEFIELD, game).values()
                    .forEach(manaAbility -> usableManaAbilities.putIfAbsent(manaAbility.getId(), manaAbility));
        }
        ManaOptions available = offered.available();
        List<ActivatedAbility> manaAbilities = usableManaAbilities.values().stream()
                .filter(manaAbility -> manaCostAffordable(manaAbility, available, game))
                .filter(manaAbility -> !manaActivationInFlight(manaAbility))
                .filter(manaAbility -> !needsSourceTapStillOwed(manaAbility, ability))
                .sorted(abilityOrder(game))
                .toList();

        JsonArray options = new JsonArray();
        Map<String, ActivatedAbility> byId = new LinkedHashMap<>();
        Map<String, ManaType> poolManaById = new LinkedHashMap<>();
        String cancel = optionId("mana", "cancel");
        options.add(XmageFullGameDecisionController.option(
                cancel,
                "Cancel mana payment",
                "cancel_mana_payment",
                new JsonObject()
        ));
        ManaType.getTrueManaTypes().stream()
                .filter(manaType -> getManaPool().get(manaType) > 0)
                .sorted(Comparator.comparing(Enum::name))
                .forEach(manaType -> {
                    String optionId = optionId("mana-pool", manaType.name());
                    JsonObject metadata = new JsonObject();
                    metadata.addProperty("mana_type", manaType.toString());
                    metadata.addProperty("mana_available", getManaPool().get(manaType));
                    metadata.addProperty("advances_payment", poolManaAdvancesPayment(unpaid, manaType));
                    options.add(XmageFullGameDecisionController.option(
                            optionId,
                            "Spend " + manaType.toString() + " mana from pool",
                            "mana_pool",
                            metadata
                    ));
                    poolManaById.put(optionId, manaType);
                });
        for (ActivatedAbility manaAbility : manaAbilities) {
            String optionId = abilityOptionId("mana", manaAbility);
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    abilityLabel(manaAbility, game),
                    "mana_ability",
                    abilityMetadata(manaAbility, game)
            ));
            byId.put(optionId, manaAbility);
        }
        // Engine-authored special mana actions for this payment (delve,
        // convoke, improvise, ...): the same set XMage's own human player
        // offers during payment (HumanPlayer.playManaHandling ->
        // activateSpecialAction(game, unpaid)). Omitting them made those
        // payments unreachable for an external pilot.
        Map<UUID, mage.abilities.SpecialAction> specialManaActions =
                game.getState().getSpecialActions().getControlledBy(getId(), true);
        specialManaActions.values().stream()
                .sorted(abilityOrder(game))
                .forEach(specialAction -> {
                    String optionId = abilityOptionId("mana-special", specialAction);
                    options.add(XmageFullGameDecisionController.option(
                            optionId,
                            abilityLabel(specialAction, game),
                            "special_mana_action",
                            abilityMetadata(specialAction, game)
                    ));
                    byId.put(optionId, specialAction);
                });
        JsonObject context = new JsonObject();
        context.addProperty("unpaid_mana", unpaid == null ? "" : unpaid.getText());
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "mana_payment",
                    promptText,
                    1,
                    1,
                    options,
                    context,
                    ability
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // Native XMage stopped this dialog because the payer conceded.
            // No pilot response is fabricated or accepted.
            concessionInterruptedAction = true;
            return false;
        }
        if (cancel.equals(selected)) {
            // #689: a cancelled payment hands XMage "this step paid nothing".
            recordNativeReturn(answeredDecisionOffset(), "cancel");
            paymentCancelled = true;
            return false;
        }
        ManaType poolManaType = poolManaById.get(selected);
        if (poolManaType != null) {
            // #689: the pool type unlocked in XMage is the selected option's.
            recordNativeReturn(answeredDecisionOffset(), "pool", poolManaType);
            getManaPool().unlockManaType(poolManaType);
            return true;
        }
        ActivatedAbility manaAbility = byId.get(selected);
        if (manaAbility == null) {
            fail("ILLEGAL_ACTION", "mana option disappeared: " + selected);
        }
        // #689: the ability handed to XMage is the selected option's; the
        // applied payment state is the pool/mana the engine then paid.
        recordNativeReturn(answeredDecisionOffset(), "ability", manaAbility);
        // Keep a cancellation inside this activation scoped to it. XMage's
        // playManaAbility rolls back the activation on false; its HumanPlayer
        // then continues the surrounding payment instead of cancelling it.
        boolean enclosingCancellation = paymentCancelled;
        boolean activated;
        boolean cancelledDuringActivation;
        paymentCancelled = false;
        try {
            activated = activateAbility(manaAbility, game);
            cancelledDuringActivation = paymentCancelled;
        } finally {
            paymentCancelled = enclosingCancellation;
        }
        if (!activated) {
            if (leftMidAction()) {
                // F-39: the payer left the game mid-payment; the engine
                // refuses the activation, so the cast unwinds as cancelled.
                paymentCancelled = true;
                return false;
            }
            if (cancelledDuringActivation && manaAbility.getAbilityType() == AbilityType.ACTIVATED_MANA) {
                // #2125: the pilot explicitly cancelled this nested mana cost.
                // Ask XMage to continue the outer payment with the restored state.
                return true;
            }
            fail("XMAGE_ACTION_EXECUTION_FAILED", "mana activation failed: " + selected);
        }
        return true;
    }

    /**
     * #752: true when {@code manaAbility} is an ability whose own activation is
     * still being paid somewhere up the current payment chain (same source
     * object and same original ability, the engine's own key for activation
     * limits, ActivatedAbilityImpl.java:283-298).
     *
     * <p>The engine counts an activation only once its costs are paid
     * ({@code ActivatedAbilityImpl.activate}), so an ability in the middle of
     * its own payment still reads as activatable and is offered again. Taking
     * it nests one more payment for the same cost, directly (Three Tree Mascot
     * paying itself) or through another such ability (two Mascots paying each
     * other), without bound. With "Activate only once each turn" the engine later
     * refuses the stale offer, and a real 6P coverage game (seed 303, turn 30)
     * aborted with XMAGE_ACTION_EXECUTION_FAILED / "mana activation failed".
     *
     * <p>The set is the bridge's own record of the payments it is inside
     * ({@link #playMana} pushes on entry and pops on exit), not a re-derivation
     * of legality. A different ability of the same permanent, or the same card
     * on another permanent that is not mid-activation, stays offered. Activating
     * an in-flight ability again after its payment completes stays possible from
     * the pool, so no mana is lost to the player.
     */
    boolean manaActivationInFlight(Ability manaAbility) {
        return manaAbility != null && manaPaymentsInFlight.contains(activationKey(manaAbility));
    }

    /**
     * #756: true when {@code manaAbility} would tap (or untap) the very
     * permanent whose ability is being paid, while that ability still owes
     * the same {T} (or {Q}) cost.
     *
     * <p>The pinned engine pays an activated ability's mana cost before its
     * other costs. Tapping the source for mana first leaves its {T} cost
     * unpayable: the activation fails and the game aborted with
     * XMAGE_ACTION_EXECUTION_FAILED / "priority activation failed" (Grim
     * Backwoods, Arcane Lighthouse, Desolate Lighthouse and others in the
     * per-card smoke test). Read from the engine's own cost objects: an unpaid
     * {@code TapSourceCost} / {@code UntapSourceCost} on the paying ability,
     * the same kind of cost on the mana ability, and the same source object.
     * The option can never complete this payment, so leaving it out removes
     * no line of play.
     */
    static boolean needsSourceTapStillOwed(Ability manaAbility, Ability paying) {
        if (manaAbility == null || paying == null || paying.getSourceId() == null
                || !paying.getSourceId().equals(manaAbility.getSourceId())) {
            return false;
        }
        return (owesUnpaid(paying, mage.abilities.costs.common.TapSourceCost.class)
                        && owesUnpaid(manaAbility, mage.abilities.costs.common.TapSourceCost.class))
                || (owesUnpaid(paying, mage.abilities.costs.common.UntapSourceCost.class)
                        && owesUnpaid(manaAbility, mage.abilities.costs.common.UntapSourceCost.class));
    }

    private static boolean owesUnpaid(Ability ability, Class<? extends Cost> kind) {
        if (ability.getCosts() == null) {
            return false;
        }
        for (Cost cost : ability.getCosts()) {
            if (kind.isInstance(cost) && !cost.isPaid()) {
                return true;
            }
        }
        return false;
    }

    static String activationKey(Ability ability) {
        return ability.getOriginalId() + "@" + ability.getSourceId();
    }

    /** #752 boundary tests only: mirrors what {@link #playMana} pushes on entry. */
    void recordManaPaymentInFlightForBoundaryTest(Ability paying) {
        manaPaymentsInFlight.add(activationKey(paying));
    }

    @Override
    public int announceX(
            int min,
            int max,
            String message,
            Game game,
            Ability source,
            boolean isManaPay
    ) {
        // #703: this is the ability instance the engine is activating right
        // now (PlayerImpl.activateAbility activates ability.copy(), so it is
        // not the object the bridge holds). Recording it lets the post-attempt
        // check read the engine's OWN post-announcement target state instead
        // of re-deriving legality from the pre-activation copy.
        if (source != null) {
            xAnnouncedAbility = source;
        }
        return chooseNumber("announce_x", message, min, max, source, game);
    }

    @Override
    public int chooseReplacementEffect(
            Map<String, String> effectsMap,
            Map<String, MageObject> objectsMap,
            Game game
    ) {
        witness("replacement_effect", effectsMap, objectsMap);
        if (effectsMap == null || effectsMap.isEmpty()) {
            // ContinuousEffects.replaceEvent asks even when its only applicable
            // effect has no source ability (an AuraReplacementEffect), so the
            // map it builds is empty. There is nothing to choose: XMage's own
            // HumanPlayer answers 0 without asking whenever the map has at most
            // one entry, and index 0 is the only effect (#747).
            return 0;
        }
        JsonArray options = new JsonArray();
        Map<String, Integer> indexByOption = new LinkedHashMap<>();
        int index = 0;
        for (Map.Entry<String, String> entry : effectsMap.entrySet()) {
            String optionId = optionId("replacement", Integer.toString(index), entry.getKey());
            JsonObject metadata = new JsonObject();
            metadata.addProperty("xmage_key", entry.getKey());
            metadata.addProperty("index", index);
            if (objectsMap != null && objectsMap.get(entry.getKey()) != null) {
                metadata.addProperty("source_name", objectsMap.get(entry.getKey()).getName());
            }
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    entry.getValue(),
                    "replacement_effect",
                    metadata
            ));
            indexByOption.put(optionId, index);
            index++;
        }
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "replacement_effect",
                    "Choose replacement effect",
                    1,
                    1,
                    options,
                    new JsonObject(),
                    null,
                    true
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // The affected player left the game (CR 800.4a: it makes no choices),
            // for example a permanent of a player who just lost to the combat
            // damage that also destroys that permanent. XMage's own player
            // leaves the while (canRespond()) loop of HumanPlayer.chooseReplacementEffect
            // and returns 0, so no frame is published and the engine gets that
            // same no-response. Pod 040 of plan seed 13 ended with
            // PLAYER_LEFT_GAME_UNSUPPORTED_DECISION here although the game was won.
            return 0;
        }
        Integer selectedIndex = indexByOption.get(selected);
        if (selectedIndex == null) {
            fail("ILLEGAL_ACTION", "replacement option disappeared: " + selected);
        }
        // #689: XMage reads the applied effect by its own index in the native
        // map, so the index handed back is the selected option's index.
        recordNativeReturn(answeredDecisionOffset(), selectedIndex);
        return selectedIndex;
    }

    @Override
    public TriggeredAbility chooseTriggeredAbility(
            List<TriggeredAbility> abilities,
            Game game
    ) {
        witness("trigger_order", abilities);
        if (abilities == null || abilities.isEmpty()) {
            return null;
        }
        JsonArray options = new JsonArray();
        Map<String, TriggeredAbility> byId = new LinkedHashMap<>();
        List<TriggeredAbility> sorted = sortTriggeredAbilities(abilities, game);
        for (TriggeredAbility ability : sorted) {
            String optionId = abilityOptionId("trigger", ability);
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    abilityLabel(ability, game),
                    "triggered_ability",
                    abilityMetadata(ability, game)
            ));
            byId.put(optionId, ability);
        }
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    "trigger_order",
                    "Choose next triggered ability",
                    1,
                    1,
                    options,
                    new JsonObject(),
                    null
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the controller left. Answer "none": GameImpl.checkTriggered
            // plays nothing for null and stops asking a player who cannot
            // respond, so no ability of the departed player reaches the stack
            // (CR 800.4a: such objects cease to exist). XMage's own player
            // would return the first ability here, which puts it on the stack
            // and lets it resolve for a player who left (measured: 1 damage to
            // each opponent from Impact Tremors); that is deliberately not copied.
            return null;
        }
        TriggeredAbility result = byId.get(selected);
        if (result == null) {
            fail("ILLEGAL_ACTION", "trigger option disappeared: " + selected);
        }
        // #689: the TriggeredAbility put on the stack is the selected one.
        recordNativeReturn(answeredDecisionOffset(), result);
        return result;
    }

    /**
     * #1715: Twin-stable trigger ordering with full deterministic tie-breakers
     * (never relies on raw JVM UUIDs or input list iteration order on ties).
     */
    static List<TriggeredAbility> sortTriggeredAbilities(List<TriggeredAbility> abilities, Game game) {
        List<TriggeredAbility> sorted = new ArrayList<>(abilities);
        sorted.sort(Comparator
                .comparing((TriggeredAbility ability) -> safeAbilityLabel(ability, game))
                .thenComparingInt(ability -> ability.getSourceId() == null
                        ? -1
                        : game.getState().getZoneChangeCounter(ability.getSourceId()))
                .thenComparing(ability -> ability.getSourceId() == null
                        ? ""
                        : XmageStableOrder.objectKey(ability.getSourceId(), game))
                .thenComparing(ability -> ability.getRule() == null ? "" : ability.getRule())
                .thenComparing(ability -> ability.getSourceId() == null
                        ? ""
                        : XmageStableOrder.contentKey(ability.getSourceId(), game))
                .thenComparing(ability -> ability.getClass().getName())
                .thenComparingInt(TriggeredAbility::getStackMomentSourceZCC));
        return sorted;
    }

    private static String safeAbilityLabel(Ability ability, Game game) {
        if (ability == null) {
            return "";
        }
        String rule = ability.getRule();
        if (ability.getSourceId() == null) {
            return rule == null ? "" : rule;
        }
        MageObject source = game.getObject(ability.getSourceId());
        String sourceName = source == null ? "" : source.getName();
        return sourceName + (rule == null || rule.isEmpty() ? "" : ": " + rule);
    }

    @Override
    public Mode chooseMode(Modes modes, Ability source, Game game) {
        witness("mode", modes, source);
        List<Mode> available = new ArrayList<>(modes.getAvailableModes(source, game));
        // CR 700.2d: a mode already selected for this spell or ability may not be
        // selected again unless the card says it may be ("You may choose the same
        // mode more than once"). Modes.getAvailableModes only applies the
        // once-per-turn filter ("isLimitUsageByOnce"), so an already-selected mode
        // still comes back from it -- its own javadoc says the caller must filter.
        // Both of XMage's players do that filter themselves before offering a
        // mode: HumanPlayer.chooseMode skips every mode in getSelectedModes()
        // unless isMayChooseSameModeMoreThanOnce(), and ComputerPlayer.chooseMode
        // carries the same condition. Offering the mode again made a "choose one
        // or more" spell (Farewell) re-offer the mode the pilot had just taken;
        // picking it again reached Modes.addSelectedMode, which throws
        // "Wrong call of addSelectedMode: mode already selected" and aborted the
        // game (F-75). Filter here so the offered set is exactly the engine's
        // legal set: the pilot is never handed, and never has to reject, an option
        // the rules forbid.
        if (!modes.isMayChooseSameModeMoreThanOnce()) {
            List<UUID> alreadySelected = modes.getSelectedModes();
            available.removeIf(mode -> alreadySelected.contains(mode.getId()));
        }
        // Card order (Modes is ordered as printed); mode ids are random per game (F-36).
        if (available.isEmpty()) {
            return null;
        }
        // #714: a card that "may choose none" (Modes.isMayChooseNone) may end the choice
        // with zero modes, but only while none is selected yet: Modes.isSelectedValid
        // accepts selected == 0 (may choose none) or selected >= getMinModes(), never a
        // partial selection ("you may choose two" is zero or two, never one), and
        // HumanPlayer.chooseMode (pinned XMage) offers "Done" only while
        // getSelectedModes() is empty. So the minimum is 0 before the first pick and
        // once the card's minimum is met, and 1 in between.
        int min = (modes.isMayChooseNone() && modes.getSelectedModes().isEmpty())
                || modes.getSelectedModes().size() >= modes.getMinModes() ? 0 : 1;
        JsonArray options = new JsonArray();
        Map<String, Mode> byId = new LinkedHashMap<>();
        Map<Mode, Boolean> targetsAvailableByMode = new LinkedHashMap<>();
        for (Mode mode : available) {
            targetsAvailableByMode.put(mode, modeTargetsAvailable(mode, source, game));
        }
        boolean anyModeTargetsAvailable = targetsAvailableByMode.containsValue(true);
        if (!anyModeTargetsAvailable) {
            if (min > 0) {
                // No mode has choosable required targets: the cast is doomed
                // whatever the pilot picks (601.2 rewind shape). Keep every remaining
                // mode listed so the pilot still answers, and mark it so the answer
                // fails the cast (F-35).
                noViableMode = true;
            } else {
                // The minimum is already met (or the card may choose none and nothing
                // is selected yet) and nothing is left to choose, so the choice is
                // over. HumanPlayer.chooseMode (pinned XMage) ends it the same way:
                // with no choosable mode left it returns null outright when the card
                // may not choose none, and when the card may choose none with nothing
                // selected the dialog it shows holds no mode entries at all -- only
                // "Done" and "Cancel" (:2572-2575) -- so it cannot select a mode
                // either. Both ways the choice ends with no mode added, so the bridge
                // returns null rather than ask a question with no legal answer.
                //
                // Offering the remaining untargetable modes here is what made a
                // "choose one or more" spell re-offer a mode with no legal target
                // once the minimum was met: Collective Brutality with no creature in
                // play reached a third frame whose only mode was "Target creature gets
                // -2/-2". Nothing marked that cast doomed (min is 0, so noViableMode
                // stayed false), the pilot picked it, and the pick failed the cast
                // (F-35). Return null so the spell resolves on the modes actually
                // chosen, exactly as XMage's own player does.
                return null;
            }
        }
        for (Mode mode : available) {
            boolean targetsAvailable = targetsAvailableByMode.get(mode);
            // CR 700.2a/b: a mode that would be illegal (no legal targets) can't be
            // chosen. Offering it made the pilot's choice fail the cast and abort the
            // game (F-35). Only when no mode is choosable and one is still mandatory
            // do all modes stay listed, for the doomed-cast rewind above.
            if (anyModeTargetsAvailable && !targetsAvailable) {
                continue;
            }
            String optionId = mode.getId().toString();
            JsonObject metadata = new JsonObject();
            metadata.addProperty("mode_id", mode.getId().toString());
            metadata.addProperty("paw_print_value", mode.getPawPrintValue());
            metadata.addProperty("mode_targets_available", targetsAvailable);
            options.add(XmageFullGameDecisionController.option(
                    optionId,
                    mode.toString(),
                    "mode",
                    metadata
            ));
            byId.put(optionId, mode);
        }
        modeChoiceRequested = true;
        XmageFullGameDecisionController.DecisionResponse response;
        try {
            response = request(
                    game,
                    "mode",
                    modes.getText(),
                    min,
                    1,
                    options,
                    new JsonObject(),
                    source
            );
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the caster left mid-cast. XMage's own player returns no
            // mode once it cannot respond, which abandons the cast.
            return null;
        }
        if (response.selectedOptionIds().isEmpty()) {
            // #689 P2: the decline is a real native return (XMage reads null as
            // "no mode chosen"). Recording it keeps the empty-selection S1
            // acceptance witnessed instead of leaving the decision unrecorded.
            recordNativeReturn(answeredDecisionOffset(), (Mode) null);
            return null;
        }
        Mode selected = byId.get(response.selectedOptionIds().get(0));
        if (selected == null) {
            fail("ILLEGAL_ACTION", "mode option disappeared");
        }
        // #689: the Mode handed to XMage is the selected option's.
        recordNativeReturn(answeredDecisionOffset(), selected);
        return selected;
    }

    /**
     * Engine-native pool-spend affordance for the currently unpaid cost:
     * would one mana of the given pool type advance this payment
     * ({@code ManaCost.testPay} carries native hybrid/colored/generic/
     * colorless semantics)? Projected per pool option so the external
     * pilot never spends unusable pool mana in a no-progress loop. Any
     * introspection failure reports usable: unknown means the engine
     * stays the authority.
     */
    private boolean poolManaAdvancesPayment(ManaCost unpaid, ManaType manaType) {
        try {
            if (unpaid == null || manaType == null) {
                return true;
            }
            mage.Mana probe = new mage.Mana();
            switch (manaType) {
                case WHITE -> probe.setWhite(1);
                case BLUE -> probe.setBlue(1);
                case BLACK -> probe.setBlack(1);
                case RED -> probe.setRed(1);
                case GREEN -> probe.setGreen(1);
                case COLORLESS -> probe.setColorless(1);
                default -> {
                    return true;
                }
            }
            return advancesUnpaid(unpaid, probe, manaType);
        } catch (RuntimeException ignored) {
            return true;
        }
    }

    /**
     * #755: whether one mana of {@code manaType} pays part of {@code cost}.
     *
     * <p>A two-color hybrid component ({@code {B/R}}) is answered from its own
     * colors. The pinned engine's {@code HybridManaCost.testPay} switches on
     * the first color without {@code break} (HybridManaCost.java:62-88), so it
     * falls through and accepts every colored mana: "Spend green mana" was
     * reported as advancing {@code {B/R}}, the spend changed nothing, and the
     * same frame came back until the pilot's no-progress guard cancelled the
     * cast. {@code ColorlessHybridManaCost} ({@code {C/W}}) has the same
     * fall-through. Every other component keeps the engine's {@code testPay}.
     */
    static boolean advancesUnpaid(ManaCost cost, mage.Mana probe, ManaType manaType) {
        if (cost instanceof mage.abilities.costs.mana.ManaCosts<?> costs) {
            for (ManaCost component : costs) {
                if (!component.isPaid() && advancesUnpaid(component, probe, manaType)) {
                    return true;
                }
            }
            return false;
        }
        mage.constants.ColoredManaSymbol symbol = switch (manaType) {
            case WHITE -> mage.constants.ColoredManaSymbol.W;
            case BLUE -> mage.constants.ColoredManaSymbol.U;
            case BLACK -> mage.constants.ColoredManaSymbol.B;
            case RED -> mage.constants.ColoredManaSymbol.R;
            case GREEN -> mage.constants.ColoredManaSymbol.G;
            default -> null;
        };
        if (cost instanceof mage.abilities.costs.mana.HybridManaCost hybrid) {
            return symbol != null && hybrid.containsColor(symbol);
        }
        if (cost instanceof mage.abilities.costs.mana.ColorlessHybridManaCost colorlessHybrid) {
            // Same fall-through in ColorlessHybridManaCost.testPay; {C/W} takes {C} or {W}.
            return manaType == ManaType.COLORLESS
                    || (symbol != null && colorlessHybrid.containsColor(symbol));
        }
        return cost.testPay(probe);
    }

    /**
     * Engine-native per-mode target availability: every required target of
     * the mode must be choosable right now ({@code Target.canChoose}).
     * Modes with no targets are vacuously available. Any introspection
     * failure reports available: unknown means the engine stays the
     * authority, never the projection.
     */
    private boolean modeTargetsAvailable(Mode mode, Ability source, Game game) {
        try {
            if (!modeTargetsChoosable(mode.getTargets(), source, game)) {
                return false;
            }
            // Ability-level targets belong to the default (first) mode:
            // when probing that mode, they apply too. (Target.isRequired
            // is unusable here: it reports false for not-yet-activated
            // spells, so required-ness mirrors the engine target flow:
            // minNumberOfTargets > 0 must be choosable.)
            if (source.getModes().getMode() != null
                    && source.getModes().getMode().getId().equals(mode.getId())) {
                return modeTargetsChoosable(source.getTargets(), source, game);
            }
            return true;
        } catch (RuntimeException ignored) {
            return true;
        }
    }

    private boolean modeTargetsChoosable(Targets targets, Ability source, Game game) {
        // As HumanPlayer's mode filter: the ability's controller decides whether
        // a mode's targets can be chosen, also when an opponent picks the mode
        // (CR 700.2d).
        UUID controllerId = source != null && source.getControllerId() != null
                ? source.getControllerId() : getId();
        for (Target target : targets) {
            if (target.getMinNumberOfTargets() > 0 && !target.canChoose(controllerId, source, game)) {
                return false;
            }
        }
        return true;
    }

    /**
     * Engine-authoritative per-defender attack limit: a defending player can be
     * attacked by at most {@code Player.getMaxAttackedBy()} creatures each
     * combat (e.g. Crawlspace). Counts the creatures already declared as
     * attacking that player in the engine's combat state. Planeswalkers and
     * battles carry no such limit.
     */
    private static boolean attackLimitReached(UUID defenderId, Game game) {
        Player defendingPlayer = game.getPlayer(defenderId);
        if (defendingPlayer == null) {
            return false;
        }
        int max = defendingPlayer.getMaxAttackedBy();
        if (max == Integer.MAX_VALUE) {
            return false;
        }
        int attacking = 0;
        for (CombatGroup group : game.getCombat().getGroups()) {
            if (defenderId.equals(group.getDefenderId())) {
                attacking += group.getAttackers().size();
            }
        }
        return attacking >= max;
    }

    @Override
    public void selectAttackers(Game game, UUID attackingPlayerId) {
        witness("declare_attacker", attackingPlayerId);
        List<Permanent> attackers = new ArrayList<>(getAvailableAttackers(game));
        // WS92-D5 twin-stable frame sequence (systemic reacquisition): native
        // UUIDs are random per game, so declaration order follows Rules-visible
        // content (name, entry order, characteristics), never native identity.
        attackers.sort(stablePermanentOrder(game));
        List<UUID> defenders = game.getCombat().getDefenders().stream()
                .sorted(XmageStableOrder.objects(game))
                .toList();

        for (Permanent attacker : attackers) {
            if (!isInGame()) {
                // F-42: a player who left the game declares nothing more;
                // its permanents left with it (CR 800.4a).
                return;
            }
            JsonArray options = new JsonArray();
            String hold = optionId("attack", attacker.getId().toString(), "hold");
            options.add(XmageFullGameDecisionController.option(
                    hold,
                    "Do not attack with " + attacker.getName(),
                    "hold_attacker",
                    objectMetadata(attacker.getId(), attacker.getName(), game)
            ));
            Map<String, UUID> defenderByOption = new LinkedHashMap<>();
            for (UUID defenderId : defenders) {
                if (!attacker.canAttack(defenderId, game)) {
                    continue;
                }
                if (attackLimitReached(defenderId, game)) {
                    // F-25: the attacks already declared this combat reach the
                    // defending player's engine limit (e.g. Crawlspace, 508.1c);
                    // offering it would be silently refused by the engine.
                    continue;
                }
                String optionId = optionId(
                        "attack",
                        attacker.getId().toString(),
                        defenderId.toString()
                );
                JsonObject metadata = objectMetadata(attacker.getId(), attacker.getName(), game);
                metadata.addProperty("defender_id", defenderId.toString());
                options.add(XmageFullGameDecisionController.option(
                        optionId,
                        attacker.getName() + " attacks " + objectLabel(defenderId, game),
                        "declare_attacker",
                        metadata
                ));
                defenderByOption.put(optionId, defenderId);
            }
            String selected;
            try {
                selected = requireSingle(request(
                        game,
                        "declare_attacker",
                        "Choose attack for " + attacker.getName(),
                        1,
                        1,
                        options,
                        new JsonObject(),
                        null
                ));
            } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
                // F-42: the attacking player left while its frame was open. Its
                // creatures left with it (800.4a); XMage's own player declares no
                // attackers once it cannot respond.
                return;
            }
            if (hold.equals(selected)) {
                // #689: holding declares nothing; the applied combat state is
                // the witness (see selectAttackers' void return).
                recordNativeReturn(answeredDecisionOffset(), attacker.getId(), (UUID) null);
                continue;
            }
            UUID defenderId = defenderByOption.get(selected);
            if (defenderId == null) {
                fail("ILLEGAL_ACTION", "attack option disappeared: " + selected);
            }
            // #689: this callback returns void, so the native identifiers it
            // declares are the witness of the option the pilot selected.
            recordNativeReturn(answeredDecisionOffset(), attacker.getId(), defenderId);
            declareAttacker(attacker.getId(), defenderId, game, false);
        }
    }

    @Override
    public void selectBlockers(
            Ability source,
            Game game,
            UUID defendingPlayerId
    ) {
        witness("declare_blocker");
        Set<UUID> declaredBlockers = withdrawRejectedBlocks(
                noteBlockDeclarationRound(game, defendingPlayerId), game);
        // #1584: the creatures that may block are the defending player's
        // (CR 509.1a). XMage asks the player who controls how they block:
        // normally the defender itself, but a block controller other than the
        // defender (ChooseBlockersEffect: Brutal Hordechief, Master Warcraft,
        // Odric; Invasion Plans) is asked once per defender, with that
        // defender's id. Its own creatures can never block here, so taking
        // them (getAvailableBlockers) offered nothing, an unmet "blocks if
        // able" was re-asked without end, and a block the defender could have
        // made was silently skipped. Same set as getAvailableBlockers(game)
        // when the defender is this player; HumanPlayer filters the same way.
        List<Permanent> blockers = new ArrayList<>(game.getBattlefield().getAllActivePermanents(
                new FilterCreatureForCombatBlock(), defendingPlayerId, game));
        // WS92-D5 twin-stable frame sequence (see selectAttackers):
        // declaration order among co-blockers carries no Rules content itself.
        blockers.sort(stablePermanentOrder(game));
        List<UUID> attackers = game.getCombat().getAttackers().stream()
                .sorted(XmageStableOrder.objects(game))
                .toList();

        for (Permanent blocker : blockers) {
            if (!isInGame()) {
                // F-42: the player asked (the defender, or the block
                // controller of #1584) left the game and declares nothing
                // more; a defender's permanents left with it (CR 800.4a).
                return;
            }
            JsonArray options = new JsonArray();
            Map<String, UUID> attackerByOption = new LinkedHashMap<>();
            for (UUID attackerId : attackers) {
                // The engine's own acceptance test in declareBlocker: the
                // blocker's controller must be the group's defending player
                // (CR 802.4a) and the blocker must be able to block every
                // attacker of the group. Permanent.canBlock alone checks
                // only "attacker is an opponent's", so it over-offers in
                // multiplayer, and the engine then silently drops the block.
                CombatGroup group = game.getCombat().findGroup(attackerId);
                if (group == null || !group.canBlock(blocker, game)) {
                    continue;
                }
                String optionId = attackerId.toString();
                JsonObject metadata = new JsonObject();
                metadata.addProperty("blocker_id", blocker.getId().toString());
                metadata.addProperty("attacker_id", attackerId.toString());
                options.add(XmageFullGameDecisionController.option(
                        optionId,
                        blocker.getName() + " blocks " + objectLabel(attackerId, game),
                        "declare_blocker",
                        metadata
                ));
                attackerByOption.put(optionId, attackerId);
            }
            int maxBlocks = blockCapacity(blocker.getMaxBlocks(), options.size());
            if (maxBlocks <= 0) {
                continue;
            }
            XmageFullGameDecisionController.DecisionResponse response;
            try {
                response = request(
                        game,
                        "declare_blocker",
                        "Choose creatures blocked by " + blocker.getName(),
                        0,
                        maxBlocks,
                        options,
                        new JsonObject(),
                        source
                );
            } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
                // F-42: the player asked left while its block frame was open.
                // A defender's creatures left the game with it (CR 800.4a), so
                // "no block" is the only outcome, not a choice made for it. A
                // block controller of #1584 leaving here is not covered by a
                // test (listed as UNKNOWN in #1584).
                return;
            }
            List<UUID> declared = new ArrayList<>();
            long answered = answeredDecisionOffset();
            for (String selected : response.selectedOptionIds()) {
                UUID attackerId = attackerByOption.get(selected);
                if (attackerId == null) {
                    fail("ILLEGAL_ACTION", "block option disappeared: " + selected);
                }
                declared.add(attackerId);
                declareBlocker(defendingPlayerId, blocker.getId(), attackerId, game, false);
                // A block that opened a decision of its own was paid for (Archangel of Tithes). The
                // payment cannot be undone here, so that block stays instead of being charged twice.
                if (answeredDecisionOffset() == answered) {
                    declaredBlockers.add(blocker.getId());
                } else {
                    declaredBlockers.remove(blocker.getId());
                }
            }
            // #689: this callback returns void, so the blocks it declares are
            // the witness of the option set the pilot selected (empty = no
            // block, which XMage reads as an empty selection).
            recordNativeReturn(answered, blocker.getId(), List.copyOf(declared));
        }
    }

    /**
     * Upper bound on how often the engine may ask for one defender's blocks
     * within one combat (one declare-blockers step; an extra combat phase of
     * the same turn starts a new count): it asks again after every declaration it rejects (an
     * unmet "blocks if able" requirement, CR 509.1c). A pilot that keeps
     * answering the same rejected way, or a requirement the engine wrongly
     * believes satisfiable, would otherwise loop for as long as the game is
     * allowed to run. Far above anything a legal combat needs; reaching it
     * fails the game closed with a classified failure and never answers for
     * the seat.
     */
    static final int MAX_BLOCK_DECLARATION_ROUNDS = 64;

    private final Map<String, Integer> blockDeclarationRounds = new HashMap<>();
    private final Set<UUID> blockersDeclaredLast = new LinkedHashSet<>();

    /**
     * An engine that asks again has rejected the whole declaration, and an illegal declaration is
     * taken back before the player declares anew (CR 509.1). XMage leaves that to the client:
     * the blocks of the rejected round stay in its combat until they are removed. Left there, those
     * creatures could block nothing else and were not asked again, so "must be blocked" on an
     * attacker with menace could no longer be met, and a part-blocked Tromokratis was re-asked
     * without a single frame until the round limit ended the game (#2691). Known gap: blocks with
     * a cost stay declared, because their payment is not rewound.
     */
    private Set<UUID> withdrawRejectedBlocks(int round, Game game) {
        if (round > 1) {
            for (UUID blockerId : blockersDeclaredLast) {
                game.getCombat().removeBlocker(blockerId, game);
            }
        }
        blockersDeclaredLast.clear();
        return blockersDeclaredLast;
    }

    /** Counts the engine's asks for one defender's blocks; returns how many it has made by now. */
    int noteBlockDeclarationRound(Game game, UUID defendingPlayerId) {
        // one declare-blockers step is one combat: its re-asks share the step number, the
        // next combat phase of the same turn has its own
        String key = game.getState().getTurnNum() + ":" + game.getState().getStepNum()
                + ":" + defendingPlayerId;
        int rounds = blockDeclarationRounds.merge(key, 1, Integer::sum);
        if (rounds > MAX_BLOCK_DECLARATION_ROUNDS) {
            fail("BLOCKER_REASK_LIMIT",
                    "the engine asked for blocks " + rounds + " times in one turn");
        }
        return rounds;
    }

    /**
     * How many of the offered attackers one blocker may block (CR 509.1a).
     * XMage encodes "can block any number of creatures" as maxBlocks == 0
     * (CanBlockAdditionalCreatureEffect), so zero means every offered
     * attacker, never "cannot block". A positive value caps the selection.
     */
    static int blockCapacity(int engineMaxBlocks, int offeredAttackers) {
        if (offeredAttackers <= 0) {
            return 0;
        }
        if (engineMaxBlocks == 0) {
            return offeredAttackers;
        }
        return Math.min(engineMaxBlocks, offeredAttackers);
    }

    /**
     * WS92-D5 twin-stable permanent order over Rules-visible content
     * (systemic reacquisition). Native UUIDs (and their string forms) are
     * random per game and must never sequence decision frames; names, entry
     * order (zone-change counter), and characteristics reproduce identically
     * on twin re-execution. No Rules content: co-declaration order is a
     * replay framing choice, never legality.
     */
    private static Comparator<Permanent> stablePermanentOrder(Game game) {
        return Comparator
                .comparing(
                        (Permanent permanent) -> permanent.getName(),
                        Comparator.nullsFirst(String::compareTo))
                .thenComparingInt(permanent -> permanent.getZoneChangeCounter(game))
                .thenComparingInt(permanent -> permanent.getPower().getValue())
                .thenComparingInt(permanent -> permanent.getToughness().getValue())
                .thenComparing(permanent -> permanent.isTapped())
                .thenComparingInt(Permanent::getDamage)
                // #735: timestamp order, counters and rules tell otherwise equal tokens apart.
                .thenComparing(permanent -> XmageStableOrder.permanentContent(permanent, game));
    }

    @Override
    public int getAmount(
            int min,
            int max,
            String message,
            Ability source,
            Game game
    ) {
        return chooseNumber("amount", message, min, max, source, game);
    }

    /**
     * The exact dialogue titles XMage's CombatGroup uses for combat damage
     * assignment (CR 510.1c/d) at the pinned candidate. Only these frames may
     * unwind for a player who left; every other multi_amount stays fail-closed.
     */
    static final Set<String> COMBAT_DAMAGE_DIALOGUES = Set.of(
            "Assign combat damage",
            "Assign combat damage (with trample)",
            "Assign blocker combat damage");

    @Override
    public List<Integer> getMultiAmountWithIndividualConstraints(
            Outcome outcome,
            List<MultiAmountMessage> messages,
            int totalMin,
            int totalMax,
            MultiAmountType type,
            Game game
    ) {
        witness("multi_amount", messages, totalMin, totalMax);
        // WS229 joint restoration (F-RULES-02b closed): ONE joint frame with
        // the full legs+totals domain. The pilot makes a single strategic
        // vector choice; per-leg sequential frames never reappear as pilot
        // decisions. Validation is the exact isGoodValues projection.
        if (messages == null || messages.isEmpty()) {
            return List.of();
        }
        if (totalMax < totalMin) {
            fail("BRIDGE_PROTOCOL_ERROR",
                    "multi amount total band reversed: " + totalMin + ".." + totalMax);
        }
        long minSum = 0L;
        long maxSum = 0L;
        JsonArray legs = new JsonArray();
        for (MultiAmountMessage message : messages) {
            if (message == null) {
                fail("BRIDGE_PROTOCOL_ERROR", "multi amount leg is missing");
            }
            if (message.max < message.min) {
                fail("BRIDGE_PROTOCOL_ERROR", "multi amount leg has reversed bounds");
            }
            minSum += message.min;
            maxSum += message.max;
            JsonObject leg = new JsonObject();
            leg.addProperty("min", message.min);
            leg.addProperty("max", message.max);
            leg.addProperty("prompt", message.message == null ? "" : message.message);
            legs.add(leg);
        }
        if (minSum > totalMax || maxSum < totalMin) {
            fail("PILOT_RESPONSE_INVALID",
                    "multi amount domain infeasible: legs admit " + minSum + ".." + maxSum
                            + " but total requires " + totalMin + ".." + totalMax);
        }
        JsonObject context = new JsonObject();
        context.add("numeric_legs", legs);
        context.addProperty("numeric_total_min", totalMin);
        context.addProperty("numeric_total_max", totalMax);
        context.addProperty("outcome", outcome == null ? "neutral" : outcome.name().toLowerCase());
        boolean combatDamageAssignment = type != null && COMBAT_DAMAGE_DIALOGUES.contains(type.getTitle());
        // #715: this frame bypasses the private request(...) wrapper, but it is
        // still a decision handed to the pilot, so it clears the
        // empty-non-target-choice evidence exactly like every other one.
        emptyNonTargetChoice = false;
        emptyNonTargetChoiceSource = null;
        XmageFullGameDecisionController.DecisionResponse response;
        try {
            response = decisionController.request(
                    game,
                    this,
                    "multi_amount",
                    "Assign amounts (" + messages.size() + " legs)",
                    0,
                    0,
                    new JsonArray(),
                    context,
                    sourceMetadata(null, game),
                    combatDamageAssignment
            );
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-43 (pin 4e59e8b9): the controller only retires a multi_amount
            // frame of a departed player when it is a CombatGroup combat
            // damage assignment. Answer "none": CombatGroup re-resolves the
            // exact damage source after the callback and, when the source left
            // with its controller (CR 800.4a), deals no cached damage. If the
            // source still exists, CombatGroup asks this departed player again
            // and the controller fails closed (PLAYER_LEFT_GAME_UNSUPPORTED_DECISION).
            // No default vector is ever chosen for a player who left.
            return null;
        }
        List<Integer> chosen = requireJointChoices(response, context, "multi_amount");
        // Native authority gate: the engine's own isGoodValues predicate
        // over the original messages must accept the projected vector.
        // Any divergence between the Lab/controller projection and native
        // semantics fails closed here, never silently.
        if (!MultiAmountType.isGoodValues(chosen, messages, totalMin, totalMax)) {
            fail("PILOT_RESPONSE_INVALID",
                    "multi amount vector rejected by native isGoodValues gate");
        }
        // #689: the vector handed to XMage is the selected one, unchanged.
        recordNativeReturn(answeredDecisionOffset(), List.copyOf(chosen));
        return chosen;
    }

    /**
     * WS229 joint isGoodValues projection: exact vector length, strict
     * integer elements, per-leg inclusive membership, total band. Any
     * violation fails closed; there is no clamp, default, or fallback.
     */
    List<Integer> requireJointChoices(
            XmageFullGameDecisionController.DecisionResponse response,
            JsonObject context,
            String decisionClass
    ) {
        if (response == null || response.numericChoices() == null) {
            fail("PILOT_RESPONSE_INVALID", "joint numeric choice required for " + decisionClass);
        }
        try {
            XmageFullGameDecisionController.requireJointVector(response.numericChoices(), context);
        } catch (XmageFullGameDecisionController.DecisionException exc) {
            fail("PILOT_RESPONSE_INVALID", stripCode(exc.getMessage()));
        }
        return List.copyOf(response.numericChoices());
    }

    private static String stripCode(String message) {
        if (message == null) {
            return "joint numeric choice rejected";
        }
        int colon = message.indexOf(':');
        return colon < 0 ? message : message.substring(colon + 1).trim();
    }

    @Override
    public void shuffleLibrary(Ability source, Game game) {
        boolean taped = game != null && !game.isSimulation();
        long callsBefore = taped ? game.getRulesRandomCalls() : 0L;
        if (taped) {
            XmageRulesRngResultTape.beforeShuffle(game, getId(), getLibrary().getCardList());
        }
        super.shuffleLibrary(source, game);
        if (taped) {
            XmageFullGameStateRedactor.recordLibraryShuffle(game, getId());
            // AF09: the result of the engine's own Rules-RNG shuffle, as a
            // process-independent permutation digest (orchestration only).
            XmageRulesRngResultTape.afterShuffle(game, getId(), callsBefore,
                    game.getRulesRandomCalls(), getLibrary().getCardList());
        }
    }

    /**
     * F-39: this player conceded while one of its own casts or activations
     * was in progress. A player who left takes no actions (CR 800.4a), so
     * the engine refuses the rest of it; the action unwinds like a cancelled
     * payment instead of failing the lane. Nothing is chosen for the player.
     */
    private boolean leftMidAction() {
        return !isInGame();
    }

    @Override
    public void abort() {
        // Process shutdown interrupts the controller; no hidden/default game decision exists here.
    }

    @Override
    public void skip() {
        // GUI-only skip action. Priority decisions are handled explicitly by priority().
    }

    /**
     * WS213 one-shot principal-bound concession authorizations. The set holds
     * the exact native player UUIDs whose next synchronous {@code concede}
     * call was authorized by {@link XmageFullGameSession#submitConcede} after
     * a live {@code Game.canConcede} check. It is an authorization token, not
     * a decision: availability and selection stay engine/pilot-owned.
     */
    private final Set<UUID> concessionArmed = ConcurrentHashMap.newKeySet();

    void armConcession(UUID principal) {
        if (principal == null || !principal.equals(getId())) {
            fail("PILOT_RESPONSE_INVALID", "concession arming requires the exact principal");
        }
        concessionArmed.add(principal);
    }

    void disarmConcession(UUID principal) {
        concessionArmed.remove(principal);
    }

    @Override
    public void concede(Game game) {
        // WS213: unattributed engine calls (idle timeout, inherited defaults)
        // still fail closed. Only a submitConcede-authorized synchronous call
        // for the exact principal reaches the native PlayerImpl path.
        if (game != null && concessionArmed.remove(getId())) {
            concessionInProgress = true;
            try {
                super.concede(game);
            } finally {
                concessionInProgress = false;
            }
            return;
        }
        fail("OUT_OF_SCOPE_DECISION", "concession is not part of Commander full-game conformance");
    }

    @Override
    public void signalPlayerConcede(boolean stopCurrentChooseDialog) {
        // GameImpl.setConcedingPlayer invokes this native synchronization hook
        // while an open human dialog must be stopped. PlayerImpl is a no-op;
        // the headless player must explicitly retire the matching external
        // target/payment frame. Only the submitConcede-authorized principal
        // may trigger this path; controller-for-controlled concessions stay
        // on followTurnControl and are not silently cancelled here.
        if (stopCurrentChooseDialog && concessionInProgress) {
            decisionController.cancelPendingForConcession(getId());
        }
    }

    @Override
    public void sideboard(Match match, Deck deck) {
        fail("OUT_OF_SCOPE_DECISION", "sideboarding is not part of Commander full-game conformance");
    }

    @Override
    public void construct(Tournament tournament, Deck deck) {
        fail("OUT_OF_SCOPE_DECISION", "limited construction is not part of Commander full-game conformance");
    }

    @Override
    public void pickCard(List<Card> cards, Deck deck, Draft draft) {
        fail("OUT_OF_SCOPE_DECISION", "draft is not part of Commander full-game conformance");
    }

    /**
     * #736: the candidates offered for {@code target}, computed for the
     * ability's controller exactly as XMage's {@code HumanPlayer} does
     * ({@code target.getAffectedAbilityControllerId(getId())}). When another
     * player chooses a target for someone else's ability (Bolt Bend changing the
     * target of Mistveil Plains), "your graveyard" means the ability
     * controller's graveyard, not the chooser's. Offering the chooser's own cards
     * made {@code StackObjectImpl.chooseNewTarget} reject every pick and ask
     * again forever.
     */
    Set<UUID> offeredTargets(Target target, Ability source, Game game, Set<UUID> restrictedIds) {
        UUID abilityControllerId = target.getAffectedAbilityControllerId(getId());
        Set<UUID> possible;
        if (restrictedIds == null) {
            possible = target.possibleTargets(abilityControllerId, source, game);
        } else {
            possible = target.possibleTargets(abilityControllerId, source, game, restrictedIds);
        }
        return withoutRefusedChoices(possible, target, source, game);
    }

    /**
     * Drops from the offered set the choices the engine itself would refuse once
     * the pilot made them, so the pilot is never handed an option that can only
     * end in a rewind it cannot avoid. Two engine-held facts, nothing else:
     *
     * <ul>
     *   <li>a TARGET: the engine's own rule-modifying effects forbid targeting
     *       it. {@code TargetImpl.addTarget} asks
     *       {@code ContinuousEffects.preventedByRuleModification} with a
     *       {@code TargetEvent} and puts nothing when it answers true, but
     *       {@code possibleTargets} does not ask. Ground Seal ("cards in
     *       graveyards can't be the targets of spells or abilities") with
     *       Atzocan Seer's "return target Dinosaur card from your graveyard"
     *       offered every Dinosaur card, took the pilot's pick, dropped it, and
     *       the activation ended in XMAGE_ACTION_EXECUTION_FAILED;</li>
     *   <li>a RemoveCounterCost TARGET without a counter:
     *       {@code RemoveCounterCost.pay} skips a chosen object that has no
     *       counter and leaves the cost unpaid, while a card such as Scholar of
     *       New Horizons ("remove a counter from a permanent you control")
     *       declares its cost target without a counter filter, so every
     *       permanent was offered.</li>
     * </ul>
     *
     * An emptied set takes the existing empty-set path, which the rewind
     * predicates ({@link #reversedUnchoosableCostTarget}) already recognise.
     */
    private Set<UUID> withoutRefusedChoices(
            Set<UUID> offered, Target target, Ability source, Game game) {
        if (offered == null || offered.isEmpty() || game == null) {
            return offered;
        }
        boolean refuseTargeting = source != null && !target.isNotTarget();
        boolean needsCounter = isRemoveCounterCostTarget(target);
        if (!refuseTargeting && !needsCounter) {
            return offered;
        }
        Set<UUID> kept = new java.util.LinkedHashSet<>();
        for (UUID id : offered) {
            if (refuseTargeting
                    && game.getContinuousEffects().preventedByRuleModification(
                            new mage.game.events.TargetEvent(id, source), null, game, true)) {
                continue;
            }
            if (needsCounter) {
                Card object = game.getPermanent(id);
                if (object == null) {
                    object = game.getCard(id);
                }
                if (object == null || object.getCounters(game).isEmpty()) {
                    continue;
                }
            }
            kept.add(id);
        }
        return kept;
    }

    private boolean isRemoveCounterCostTarget(Target target) {
        Ability engine = engineActionAbility;
        if (engine == null || engine.getCosts() == null) {
            return false;
        }
        for (Cost cost : engine.getCosts()) {
            if (cost instanceof RemoveCounterCost) {
                for (Target costTarget : costTargets(cost)) {
                    if (costTarget == target) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    private boolean chooseTargetInternal(
            Outcome outcome,
            boolean targeted,
            Target target,
            Ability source,
            Game game,
            Cards restrictedCards,
            JsonObject suppliedContext
    ) {
        targetChoiceRequested = true;
        recordTargetCallback(source, target);
        witness("target", target, source, restrictedCards);
        Set<UUID> restrictedIds = restrictedCards == null ? null
                : restrictedCards.getCards(game).stream()
                        .map(MageItem::getId)
                        .collect(java.util.stream.Collectors.toSet());
        Set<UUID> possible = offeredTargets(target, source, game, restrictedIds);
        List<UUID> sorted = possible.stream()
                .sorted(XmageStableOrder.objects(game))
                .toList();

        int alreadySelected = target.getSize();
        int min = Math.max(0, target.getMinNumberOfTargets() - alreadySelected);
        int max = Math.max(0, target.getMaxNumberOfTargets() - alreadySelected);
        max = Math.min(max, sorted.size());
        min = Math.min(min, max);

        if (sorted.isEmpty()) {
            if (!targeted) {
                // #715: the engine computed this choice's legal set itself and
                // it is empty, so the player is asked for nothing and there is
                // no decision to decline. Returned false below, the enclosing
                // pay() reports the cost unpaid, and the activation fails;
                // this records the engine evidence that the resulting failure
                // is the engine reversing an uncompletable proposal (CR 118.3
                // with a cost paid during casting, CR 601.2h, or activation,
                // CR 602.2b) rather than a defect the Lab should abort on. Cost
                // choices are typically optional (minimum zero), which is why
                // emptyRequiredTarget below does not cover them. No legality is
                // recomputed: the set here is the engine's own, and it is the
                // bridge's own callback that observed it.
                //
                // The ability recorded is the one the ENGINE used for this
                // choice, not the option object the bridge holds: the engine
                // activates a copy of the selected ability. The IDs are equal,
                // so reversedEmptyNonTargetChoice can tie the evidence back to
                // the activation that is failing.
                emptyNonTargetChoice = true;
                emptyNonTargetChoiceSource = source;
            }
            if (min > 0) {
                // Required targets with zero legal options (e.g. modal
                // spell in a targetless mode): the ensuing activation/cast
                // failure is a paper 601.2 rewind, mapped to pass by
                // priority(). Optional emptiness stays engine-handled.
                emptyRequiredTarget = true;
            }
            return false;
        }
        // #715: a non-empty choice means the engine DID have something to offer,
        // so this callback is not the empty one. Clearing here is what keeps
        // the flag meaning "the LAST engine choice callback in this action saw
        // an empty non-targeted set": an earlier empty choice must not stay set
        // and mask a failure raised later in the same action.
        emptyNonTargetChoice = false;
        emptyNonTargetChoiceSource = null;
        askedTargetObjects.add(target);
        JsonObject context = suppliedContext == null ? new JsonObject() : suppliedContext.deepCopy();
        context.addProperty("targeted", targeted);
        context.addProperty("outcome", outcome == null ? "neutral" : outcome.name().toLowerCase());
        context.addProperty("target_description", target.getDescription());
        context.addProperty("target_name", target.getTargetName());
        context.addProperty("required", target.isRequired());

        // WS92-D2 Rules-entitled hidden-zone look window (systemic
        // reacquisition). The engine alone selected the eligible set; the
        // adapter only projects identities the deciding principal is entitled
        // to see while choosing (paper search/scry is a look), then closes
        // the window. Creates no Rules semantics: no legality, target, cost,
        // or outcome is computed or altered here.
        Player lookOwner = lookOwnerFor(restrictedCards, game);
        boolean lookGranted = false;
        boolean refusedByEarlierPick = false;
        if (lookOwner != null) {
            XmageFullGameStateRedactor.beginZoneFullLook(this, lookOwner, game, restrictedCards);
            lookGranted = true;
        }
        try {
            XmageFullGameDecisionController.DecisionResponse response;
            try {
                response = request(
                        game,
                        targeted ? "target" : "choose_object",
                        target.getMessage(game),
                        min,
                        max,
                        objectOptions(sorted, game, targeted ? "target" : "choice"),
                        context,
                        source
                );
            } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
                // Native XMage stopped this target dialog because this player
                // conceded. Returning false lets the engine unwind the cast;
                // no stale target choice is accepted from the pilot.
                concessionInterruptedAction = true;
                return false;
            }
            // #689 P3: the answered offset is taken here, before any engine work.
            // TargetImpl.addTarget runs game.replaceEvent(TargetEvent) first, and a
            // replacement effect can raise a nested decision frame, which moves
            // decisionCount() onto that nested decision (an offset this callback
            // never answered).
            long answered = answeredDecisionOffset();
            // #689 P1: the witness is what XMage actually applied, not what the
            // controller answered. addTarget/add can drop a selection entirely:
            // TargetImpl.addTarget runs the TARGETED replacement event first and
            // puts nothing when it is vetoed, and both overloads no-op once the
            // target is full. Snapshot the target so the ids actually added are
            // recoverable after the loop.
            List<UUID> beforeAdd = List.copyOf(target.getTargets());
            for (String selected : response.selectedOptionIds()) {
                UUID id = UUID.fromString(selected);
                // A pick can depend on the picks before it (total mana value,
                // different names, same controller). The engine's own player asks
                // for one object at a time against a fresh legal set.
                if (target.getSize() > beforeAdd.size()
                        && !offeredTargets(target, source, game, restrictedIds).contains(id)) {
                    refusedByEarlierPick = true;
                    break;
                }
                if (targeted) {
                    target.addTarget(id, source, game);
                } else {
                    target.add(id, game);
                }
            }
            List<String> applied = target.getTargets().stream()
                    .filter(id -> !beforeAdd.contains(id))
                    .map(UUID::toString)
                    .toList();
            // The boolean XMage reads is "the controller was given something",
            // unchanged; returned[1] stays exactly the value handed back.
            recordNativeReturn(
                    answered,
                    applied,
                    (Boolean) !response.selectedOptionIds().isEmpty()
            );
            if (!refusedByEarlierPick) {
                return !response.selectedOptionIds().isEmpty();
            }
        } finally {
            if (lookGranted) {
                XmageFullGameStateRedactor.endZoneFullLook(this, lookOwner, game);
            }
        }
        // The legal picks before the refused one stand; the player chooses again from
        // what is legal now. Every round adds at least one pick, so this ends.
        if (!offeredTargets(target, source, game, restrictedIds).isEmpty()) {
            chooseTargetInternal(outcome, targeted, target, source, game, restrictedCards, suppliedContext);
        }
        // Read after the further questions too: their answers may still fall short.
        if (target.getSize() < target.getMinNumberOfTargets()
                && offeredTargets(target, source, game, restrictedIds).isEmpty()) {
            picksCannotBeCompleted = true;
        }
        return true;
    }

    /**
     * Owner of the first library-zone card in a restricted decision set, or
     * null when the set involves no hidden library identities (hand,
     * battlefield, graveyard, stack and exile projections need no grant).
     */
    private Player lookOwnerFor(Cards restrictedCards, Game game) {
        if (restrictedCards == null || game == null) {
            return null;
        }
        try {
            for (Card card : restrictedCards.getCards(game)) {
                if (card == null) {
                    continue;
                }
                Card main = card.getMainCard();
                Zone zone = game.getState().getZone(main.getId());
                if (zone == null) {
                    zone = game.getState().getZone(card.getId());
                }
                if (zone == Zone.LIBRARY && card.getOwnerId() != null) {
                    Player owner = game.getPlayer(card.getOwnerId());
                    if (owner != null) {
                        return owner;
                    }
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    private static JsonObject outcomeContext(Outcome outcome) {
        JsonObject context = new JsonObject();
        context.addProperty(
                "outcome",
                outcome == null ? "neutral" : outcome.name().toLowerCase()
        );
        return context;
    }

    private boolean chooseBoolean(
            String message,
            String decisionClass,
            String trueText,
            String falseText,
            Ability source,
            Game game,
            JsonObject context
    ) {
        witness(decisionClass);
        JsonArray options = new JsonArray();
        String yes = optionId(decisionClass, "true");
        String no = optionId(decisionClass, "false");
        JsonObject yesMeta = new JsonObject();
        yesMeta.addProperty("value", true);
        JsonObject noMeta = new JsonObject();
        noMeta.addProperty("value", false);
        options.add(XmageFullGameDecisionController.option(yes, trueText, "boolean", yesMeta));
        options.add(XmageFullGameDecisionController.option(no, falseText, "boolean", noMeta));
        String selected;
        try {
            selected = requireSingle(request(
                    game,
                    decisionClass,
                    message,
                    1,
                    1,
                    options,
                    context,
                    source
            ));
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the chooser left the game; like XMage's own player, which
            // cannot respond once it left, it does not choose "yes".
            return false;
        }
        // #689: the boolean handed to XMage is the selected option's value.
        recordNativeReturn(answeredDecisionOffset(), yes.equals(selected));
        if (yes.equals(selected) && "choose_use".equals(decisionClass)) {
            acceptedOptionalCostSource = source;
        }
        return yes.equals(selected);
    }

    private int chooseNumber(
            String decisionClass,
            String message,
            int min,
            int max,
            Ability source,
            Game game
    ) {
        witness(decisionClass, min, max);
        if (max < min) {
            fail("BRIDGE_PROTOCOL_ERROR", "numeric bounds reversed: " + min + ".." + max);
        }
        JsonObject context = new JsonObject();
        context.addProperty("numeric_min", min);
        context.addProperty("numeric_max", max);
        XmageFullGameDecisionController.DecisionResponse response;
        try {
            response = request(
                    game,
                    decisionClass,
                    message,
                    0,
                    0,
                    new JsonArray(),
                    context,
                    source
            );
        } catch (XmageFullGameDecisionController.DecisionCancelledException cancelled) {
            // F-42: the chooser left the game. XMage's own player answers the
            // minimum once it cannot respond (announceX / getAmount).
            return min;
        }
        int chosen = requireNumericChoice(response, decisionClass);
        // #689: the int handed to XMage is the selected one.
        recordNativeReturn(answeredDecisionOffset(), chosen);
        return chosen;
    }

    int requireNumericChoice(
            XmageFullGameDecisionController.DecisionResponse response,
            String decisionClass
    ) {
        if (response == null || response.numericChoice() == null) {
            fail("PILOT_RESPONSE_INVALID", "numeric choice required for " + decisionClass);
        }
        return response.numericChoice();
    }

    private XmageFullGameDecisionController.DecisionResponse request(
            Game game,
            String decisionClass,
            String prompt,
            int min,
            int max,
            JsonArray options,
            JsonObject context,
            Ability source
    ) {
        return request(game, decisionClass, prompt, min, max, options, context, source, false);
    }

    /**
     * As above, with {@code departedUnwindQualified} marking a class whose
     * callback unwinds natively when its player left (see
     * {@link XmageFullGameDecisionController#request}).
     */
    private XmageFullGameDecisionController.DecisionResponse request(
            Game game,
            String decisionClass,
            String prompt,
            int min,
            int max,
            JsonArray options,
            JsonObject context,
            Ability source,
            boolean departedUnwindQualified
    ) {
        // #715: every decision actually handed to the pilot clears the
        // empty-non-target-choice evidence. If the pilot was asked anything at
        // all, the engine had something to offer and an earlier empty choice
        // is not what is failing now. Clearing only ever narrows acceptance
        // towards fail-closed, so it cannot mask a genuine #715 reversal: the
        // Crew path returns from chooseTargetInternal above without ever
        // reaching a request.
        emptyNonTargetChoice = false;
        emptyNonTargetChoiceSource = null;
        recordEngineActionAbility(source);
        List<String> declared = probe == null ? null : probe.declaredAnswer(this, decisionClass, options);
        if (declared != null) {
            return new XmageFullGameDecisionController.DecisionResponse(
                    "", getId().toString(), declared, List.of(), null, null);
        }
        return decisionController.request(
                game,
                this,
                decisionClass,
                prompt,
                min,
                max,
                options,
                context,
                sourceMetadata(source, game),
                departedUnwindQualified
        );
    }

    private JsonArray objectOptions(List<UUID> ids, Game game, String optionType) {
        JsonArray options = new JsonArray();
        for (UUID id : ids) {
            options.add(XmageFullGameDecisionController.option(
                    id.toString(),
                    objectLabel(id, game),
                    optionType,
                    objectMetadata(id, objectLabel(id, game), game)
            ));
        }
        return options;
    }

    private JsonObject sourceMetadata(Ability source, Game game) {
        if (source == null) {
            return null;
        }
        JsonObject metadata = new JsonObject();
        if (source.getSourceId() == null) {
            metadata.add("source_object_id", JsonNull.INSTANCE);
        } else {
            metadata.addProperty("source_object_id", source.getSourceId().toString());
        }
        metadata.addProperty("ability_original_id", source.getOriginalId().toString());
        metadata.addProperty("ability_type", source.getAbilityType().name().toLowerCase());
        MageObject object = game.getObject(source);
        if (object != null) {
            boolean hidden = object instanceof Card && isHiddenExileCard((Card) object, game);
            metadata.addProperty("source_name", hidden ? "Face-down card" : object.getName());
        }
        return metadata;
    }

    private JsonObject abilityMetadata(Ability ability, Game game) {
        JsonObject metadata = new JsonObject();
        metadata.addProperty("ability_original_id", ability.getOriginalId().toString());
        metadata.addProperty("ability_type", ability.getAbilityType().name().toLowerCase());
        if (ability.getSourceId() != null) {
            metadata.addProperty("source_object_id", ability.getSourceId().toString());
            metadata.addProperty("source_name", objectLabel(ability.getSourceId(), game));
        }
        metadata.addProperty("mana_ability", ability.isManaAbility());
        enrichAbilityCostFacts(metadata, ability, game);
        enrichBoardColorManaProduction(metadata, ability, game);
        return metadata;
    }

    /** Exposes the native production palette, not eligibility to spend mana. */
    private void enrichBoardColorManaProduction(JsonObject metadata, Ability ability, Game game) {
        if (ability.getClass() != AnyColorPermanentTypesManaAbility.class
                || game == null || game.getPhase() == null || game.inCheckPlayableState()
                || MANA_PALETTE_ACTIVE.get() || !hasExactBoardColorEffect(ability)) {
            return;
        }
        MANA_PALETTE_ACTIVE.set(true);
        try {
            AnyColorPermanentTypesManaAbility copy = ((AnyColorPermanentTypesManaAbility) ability).copy();
            if (copy.getClass() != AnyColorPermanentTypesManaAbility.class || !hasExactBoardColorEffect(copy)) {
                return;
            }
            List<Mana> mana = copy.getNetMana(game);
            if (mana == null || mana.isEmpty()) {
                return;
            }
            boolean[] colors = new boolean[5];
            for (Mana item : mana) {
                if (item == null || item.getClass() != Mana.class || item.count() != 1
                        || item.getAny() != 0 || item.getGeneric() != 0 || item.getColorless() != 0) {
                    return;
                }
                int[] amounts = {item.getWhite(), item.getBlue(), item.getBlack(), item.getRed(), item.getGreen()};
                int selected = -1;
                for (int i = 0; i < amounts.length; i++) {
                    if (amounts[i] == 1) {
                        if (selected != -1) return;
                        selected = i;
                    } else if (amounts[i] != 0) {
                        return;
                    }
                }
                if (selected < 0) return;
                colors[selected] = true;
            }
            JsonArray palette = new JsonArray();
            String[] symbols = {"W", "U", "B", "R", "G"};
            for (int i = 0; i < symbols.length; i++) {
                if (colors[i]) palette.add(symbols[i]);
            }
            JsonObject production = new JsonObject();
            production.addProperty("scope", "unrestricted_board_colors");
            production.addProperty("amount", 1);
            production.add("colors", palette);
            metadata.add("mana_production", production);
        } catch (RuntimeException ignored) {
            // An unavailable native calculation provides no advisory hint.
        } finally {
            MANA_PALETTE_ACTIVE.remove();
        }
    }

    private boolean hasExactBoardColorEffect(Ability ability) {
        return ability.getEffects().size() == 1
                && ability.getEffects().get(0).getClass().getName().equals(BOARD_COLOR_EFFECT);
    }

    /**
     * Attaches engine-factual activation-cost summary to ability metadata.
     *
     * <p>These are translated representations of engine cost objects, not
     * legality judgments: mana-amount breakdown, whether activation taps,
     * untaps, or sacrifices the source, and whether the source permanent is
     * currently tapped. External pilots use them for affordability-aware
     * discretionary choice among engine-authorized options. All enrichment is
     * defensive: any introspection failure leaves the fields absent and the
     * pilot treats them as unknown.</p>
     */
    private void enrichAbilityCostFacts(JsonObject metadata, Ability ability, Game game) {
        mage.Mana costMana = null;
        try {
            costMana = ability.getManaCostsToPay().getMana();
            if (costMana != null) {
                metadata.addProperty("mana_cost_white", costMana.getWhite());
                metadata.addProperty("mana_cost_blue", costMana.getBlue());
                metadata.addProperty("mana_cost_black", costMana.getBlack());
                metadata.addProperty("mana_cost_red", costMana.getRed());
                metadata.addProperty("mana_cost_green", costMana.getGreen());
                metadata.addProperty("mana_cost_generic", costMana.getGeneric());
                metadata.addProperty("mana_cost_colorless", costMana.getColorless());
            }
        } catch (RuntimeException ignored) {
            // Leave mana-cost fields absent; pilot treats them as unknown.
        }
        try {
            // Lossless projection of the engine-native payability fact:
            // can the deciding player's CURRENT pool fund the mana costs
            // (Mana.enough carries native color/generic/colorless semantics)?
            // Tappable permanents are deliberately excluded: pool-only
            // coverage is the conservative discretionary signal.
            if (costMana != null) {
                metadata.addProperty(
                        "pool_covers_mana_cost",
                        costMana.enough(getManaPool().getMana())
                );
            }
        } catch (RuntimeException ignored) {
            // Leave the coverage flag absent; pilot treats it as unknown.
        }
        try {
            boolean requiresTap = false;
            boolean requiresUntap = false;
            boolean requiresSacrifice = false;
            for (Cost cost : ability.getCosts()) {
                if (cost instanceof TapSourceCost) {
                    requiresTap = true;
                } else if (cost instanceof UntapSourceCost) {
                    requiresUntap = true;
                } else if (cost instanceof SacrificeSourceCost) {
                    requiresSacrifice = true;
                }
            }
            metadata.addProperty("requires_tap_source", requiresTap);
            metadata.addProperty("requires_untap_source", requiresUntap);
            metadata.addProperty("requires_sacrifice_source", requiresSacrifice);
        } catch (RuntimeException ignored) {
            // Leave cost-kind fields absent; pilot treats them as unknown.
        }
        try {
            if (ability instanceof CrewAbility && game != null) {
                Boolean payable = crewPayableWithoutSource(ability, game);
                if (payable != null) {
                    metadata.addProperty("crew_payable_without_source", payable);
                }
            }
        } catch (RuntimeException ignored) {
            // Leave the crew fact absent; pilot treats it as unknown.
        }
        try {
            // A part of a card (a split half, an adventure, a modal face) is
            // its own object; name the whole card it belongs to, so a caller
            // can bind the offer to the card it placed. Absent for whole cards.
            if (ability.getSourceId() != null && game != null) {
                mage.cards.Card part = game.getCard(ability.getSourceId());
                if (part != null && part.getMainCard() != null
                        && !part.getMainCard().getId().equals(part.getId())) {
                    metadata.addProperty(
                            "source_parent_object_id", part.getMainCard().getId().toString());
                }
            }
        } catch (RuntimeException ignored) {
            // Leave the parent field absent; the offer binds to its own source only.
        }
        try {
            if (ability.getSourceId() != null && game != null) {
                Permanent source = game.getPermanent(ability.getSourceId());
                if (source != null) {
                    metadata.addProperty("source_tapped", source.isTapped());
                }
            }
        } catch (RuntimeException ignored) {
            // Leave source-tapped field absent; pilot treats it as unknown.
        }
    }

    /**
     * #920: whether the engine's own crew cost can be paid with the Vehicle set
     * aside, the engine's own verdict asked on a playable-calculation copy of
     * the game in which the Vehicle is tapped.
     *
     * <p>{@code CrewCost.canPay} sums power over
     * {@code getAllActivePermanents(filter, controllerId, game)}, which calls
     * {@code filter.match(perm, game)} with no source context, so
     * {@code AnotherPredicate} never excludes the ability's own Vehicle and a
     * Vehicle that is already a creature counts its own power toward its crew
     * cost (see {@link #emptyNonTargetChoice}). The same filter also demands
     * {@code TappedPredicate.UNTAPPED}, so a tapped Vehicle is not counted:
     * asking {@code canPay} with the source tapped is the engine's answer to
     * "could the OTHER creatures crew it", with no rule restated here. A
     * tapped Vehicle may still be crewed (CR 702.122a), so tapping it in the
     * copy changes nothing about the real cost.
     *
     * <p>Only the engine's crew cost is asked: {@code CrewCost} is not
     * visible outside its package, so it is found by its class name, and an
     * ability without one (or any failure) reports nothing, which the pilot
     * reads as unknown. Pure calculation: the real game is not touched.
     */
    private Boolean crewPayableWithoutSource(Ability ability, Game game) {
        if (ability.getSourceId() == null || ability.getControllerId() == null) {
            return null;
        }
        Cost crewCost = null;
        for (Cost cost : ability.getCosts()) {
            if ("CrewCost".equals(cost.getClass().getSimpleName())) {
                crewCost = cost;
                break;
            }
        }
        if (crewCost == null) {
            return null;
        }
        Game simulation = game.createSimulationForPlayableCalc();
        Permanent source = simulation.getPermanent(ability.getSourceId());
        if (source == null) {
            return null;
        }
        source.setTapped(true);
        return crewCost.canPay(ability, ability, ability.getControllerId(), simulation);
    }

    private String abilityLabel(Ability ability, Game game) {
        String sourceName = ability.getSourceId() == null
                ? "unknown source"
                : objectLabel(ability.getSourceId(), game);
        return sourceName + " — " + ability.toString();
    }

    static String priorityOptionType(Ability ability) {
        if (ability == null) {
            return "activated_ability";
        }
        AbilityType abilityType = ability.getAbilityType();
        if (ability instanceof PlayLandAbility || abilityType == AbilityType.PLAY_LAND) {
            return "play_land";
        }
        if (ability instanceof SpellAbility || abilityType == AbilityType.SPELL) {
            return "cast_spell";
        }
        if (ability.isManaAbility()) {
            return "mana_ability";
        }
        return "activated_ability";
    }

    private String abilityOptionId(String prefix, Ability ability) {
        return optionId(
                prefix,
                ability.getSourceId() == null ? "<none>" : ability.getSourceId().toString(),
                ability.getOriginalId().toString()
        );
    }

    /**
     * A mana ability with a mana cost of its own (Signets, filter lands: "{1}, {T}: Add
     * {B}{R}") is only offered when that cost can be paid. XMage's playable/usable lists
     * check canActivate only, so an unaffordable one was offered and its activation failed,
     * which aborted the game (F-35). Uses the engine's own affordability test, the one
     * canPlay applies to every other ability (available mana includes the pool).
     * Non-mana abilities are left to the engine's playable calculation.
     */
    boolean manaCostAffordable(ActivatedAbility ability, ManaOptions available, Game game) {
        if (!ability.isManaAbility() || ability.getManaCostsToPay().isEmpty()) {
            return true;
        }
        if (!ability.hasTapCost() || ability.getSourceId() == null) {
            return canPayMinimumManaCost(ability, available, game);
        }
        // A {T} mana ability can't pay its own mana cost with another {T} ability of the
        // same permanent (Study Hall: "{T}: Add {C}" can't fund its own "{1}, {T}: Add
        // one mana of any color"). Ask the engine what is available with that permanent
        // tapped, in a playable-calculation copy of the game (pure calculation).
        Game simulation = game.createSimulationForPlayableCalc();
        Permanent source = simulation.getPermanent(ability.getSourceId());
        Player self = simulation.getPlayer(getId());
        if (source == null || self == null) {
            return canPayMinimumManaCost(ability, available, game);
        }
        source.setTapped(true);
        return canPayMinimumManaCost(ability, self.getManaAvailable(simulation), game);
    }

    /** Order by {@link #abilitySortKey}, each key built once: for one sort, then drop it. */
    private static Comparator<Ability> abilityOrder(Game game) {
        Map<Ability, String> keys = new IdentityHashMap<>();
        return Comparator.comparing(
                ability -> keys.computeIfAbsent(ability, key -> abilitySortKey(key, game)));
    }

    /** Twin-stable ability order (F-36): source object's stable key, then rule text, then ids. */
    private static String abilitySortKey(Ability ability, Game game) {
        return (ability.getSourceId() == null ? "" : XmageStableOrder.objectKey(ability.getSourceId(), game))
                + "#" + ability.getRule() + "#"
                + (ability.getSourceId() == null ? "" : XmageStableOrder.contentKey(ability.getSourceId(), game))
                + "#" + ability.getSourceId() + ":" + ability.getOriginalId();
    }

    private String objectLabel(UUID id, Game game) {
        Player player = game.getPlayer(id);
        if (player != null) {
            return player.getName();
        }
        // F-33: a face-down spell's identity is its controller's alone (CR 708.4-5).
        Spell spell = game.getStack().getSpell(id);
        if (spell != null && spell.isFaceDown(game) && !getId().equals(spell.getControllerId())) {
            return "Face-down spell";
        }
        Permanent permanent = game.getPermanent(id);
        if (permanent != null) {
            return permanent.getName();
        }
        Card card = game.getCard(id);
        if (card != null) {
            return isHiddenExileCard(card, game) ? "Face-down card" : card.getName();
        }
        MageObject object = game.getObject(id);
        if (object != null) {
            return object.getName();
        }
        return id.toString();
    }

    /** A card exiled face down that the engine does not let this player look at (CR 406.3). */
    private boolean isHiddenExileCard(Card card, Game game) {
        return game.getState().getZone(card.getId()) == Zone.EXILED
                && card.isFaceDown(game)
                && !XmageFullGameStateRedactor.mayLookAtFaceDown(game, this, card);
    }

    private static JsonObject objectMetadata(UUID id, String label, Game game) {
        JsonObject metadata = new JsonObject();
        metadata.addProperty("object_id", id.toString());
        metadata.addProperty("name", label);
        try {
            if (game != null) {
                Zone zone = game.getState().getZone(id);
                if (zone != null) {
                    metadata.addProperty("zone", zone.name().toLowerCase());
                    int index = zoneIndex(id, zone, game);
                    if (index >= 0) {
                        metadata.addProperty("zone_index", index);
                    }
                    // A face-up spell on the stack is offered under its own
                    // spell id; the card it was cast from is public, so its
                    // id is reported too. A face-down spell's identity stays
                    // its controller's alone (CR 708.4-5): never reported.
                    if (zone == Zone.STACK) {
                        Spell spell = game.getStack().getSpell(id);
                        if (spell != null && !spell.isFaceDown(game) && spell.getSourceId() != null) {
                            metadata.addProperty("source_card_id", spell.getSourceId().toString());
                        }
                    }
                }
            }
        } catch (RuntimeException ignored) {
            // Zone facts are advisory ranking aids; absence means unknown.
        }
        return metadata;
    }

    /**
     * Twin-stable ordinal of a card object inside its zone's native
     * iteration order (battlefield entry order, library list position,
     * hand/graveyard insertion order, stack push order). Same-seed twin
     * games admit identical zone-event streams, so identical indices pin
     * the same physical card across fresh processes without exposing
     * per-process UUIDs. Exile/command fall back to -1 (occurrence).
     */
    private static int zoneIndex(UUID id, Zone zone, Game game) {
        switch (zone) {
            case BATTLEFIELD: {
                int index = 0;
                for (Permanent permanent : game.getBattlefield().getAllPermanents()) {
                    if (permanent != null && id.equals(permanent.getId())) {
                        return index;
                    }
                    index++;
                }
                return -1;
            }
            case LIBRARY: {
                for (Player player : game.getPlayers().values()) {
                    if (player == null) {
                        continue;
                    }
                    int position = player.getLibrary().getCardPosition(id);
                    if (position >= 0) {
                        return position;
                    }
                }
                return -1;
            }
            case HAND:
            case GRAVEYARD: {
                for (Player player : game.getPlayers().values()) {
                    if (player == null) {
                        continue;
                    }
                    Cards zoneCards = zone == Zone.HAND ? player.getHand() : player.getGraveyard();
                    int index = 0;
                    for (Card card : zoneCards.getCards(game)) {
                        if (card != null && id.equals(card.getId())) {
                            return index;
                        }
                        index++;
                    }
                }
                return -1;
            }
            case STACK: {
                int index = 0;
                for (StackObject stackObject : game.getStack()) {
                    if (stackObject != null && id.equals(stackObject.getId())) {
                        return index;
                    }
                    index++;
                }
                return -1;
            }
            default:
                return -1;
        }
    }

    private JsonObject pileMetadata(List<? extends Card> pile, Game game) {
        JsonObject metadata = new JsonObject();
        JsonArray cards = new JsonArray();
        if (pile != null) {
            for (Card card : pile) {
                JsonObject item = new JsonObject();
                item.addProperty("object_id", card.getId().toString());
                boolean faceDown = card.isFaceDown(game)
                        && !XmageFullGameStateRedactor.mayLookAtFaceDown(game, this, card);
                item.addProperty("name", faceDown ? "Face-down card" : card.getName());
                if (faceDown) {
                    item.addProperty("face_down", true);
                }
                cards.add(item);
            }
        }
        metadata.add("cards", cards);
        return metadata;
    }

    private static String optionId(String... parts) {
        return XmageFullGameDecisionController.stableId(parts);
    }

    private static String requireSingle(
            XmageFullGameDecisionController.DecisionResponse response
    ) {
        if (response.selectedOptionIds().size() != 1) {
            throw new XmageFullGameDecisionController.DecisionException(
                    "PILOT_RESPONSE_INVALID: exactly one option required"
            );
        }
        return response.selectedOptionIds().get(0);
    }

    private void fail(String code, String detail) {
        decisionController.failClosed(code, detail);
        throw new XmageFullGameDecisionController.DecisionException(code + ": " + detail);
    }

    /**
     * WS229 F-RULES-03 disposition: marks the native
     * putCardsOnBottomOfLibrary selection path (London mulligan bottom and
     * other bottom-of-library orderings) so the Lab routes by structured
     * context instead of prompt-text sniffing. Proven path: PlayerImpl
     * funnels bottom selection through
     * {@code choose(Outcome, Cards, TargetCard, Ability, Game)} (pinned
     * 1.4.62 source). Thread-local because the engine drives each player
     * on its game thread; always cleared in {@code finally}.
     */
    /**
     * #662 SLOT-06 L1: the native arguments of the callback that is waiting for
     * the pilot, kept so a test can compute the engine's own option set from
     * them (an oracle independent of this player's projection). Read-only for
     * tests; never serialized, never sent to a pilot or written to evidence.
     */
    private transient volatile Object[] nativeWitness = new Object[0];
    private transient volatile long nativeWitnessOffset = -1L;

    /**
     * The witness of the callback that raised decision {@code decisionOffset}, or
     * an empty array. A callback records its arguments just before it requests its
     * decision, so the witness belongs to the pending decision only when that
     * decision is the very next one the controller issued. A witness left by an
     * earlier callback, or by an outer callback whose decision was raised by a
     * delegated inner one, never matches, and the test oracle fails closed.
     */
    Object[] nativeWitness(long decisionOffset) {
        Object[] arguments = nativeWitness;
        return nativeWitnessOffset + 1 == decisionOffset ? arguments.clone() : new Object[0];
    }

    private void witness(Object... arguments) {
        nativeWitnessOffset = decisionController.decisionCount();
        nativeWitness = arguments;
    }

    /**
     * #689 S1: the value each native callback handed back to (or applied in)
     * XMage for the pilot's answer to one decision, keyed by that decision's
     * offset.
     *
     * <p>The counterpart of {@link #nativeWitness}: the native-argument witness
     * proves which callback asked, this proves what that callback did with the
     * answer. A callback records its value under {@link #answeredDecisionOffset}
     * — read straight after {@code request()} returned, before any engine work
     * that could raise a nested decision — so an entry belongs to exactly the
     * decision it answers and to no other. Every callback records on each of
     * its return paths, including a null or empty return, so the absence of an
     * entry means the decision was never answered, not that it was declined.</p>
     *
     * <p>Transient, bounded, and read only by tests through
     * {@link #nativeReturn(long)}: never serialized with the player, never
     * projected into a frame, observation, transcript, event log, receipt or
     * artifact, and never reachable by a pilot. An unrecorded or evicted offset
     * reads as an empty array, so the test oracle fails closed instead of
     * assuming a return.</p>
     */
    private static final int NATIVE_RETURN_RING = 32;
    private transient Object[] nativeReturnValues;
    private transient long[] nativeReturnOffsets;
    private transient int nativeReturnCursor;

    /**
     * The offset of the decision this callback just answered.
     *
     * <p>The controller increments and binds a decision offset when it raises a
     * frame, so {@code decisionCount()} names the last bound frame. It must be
     * read immediately after {@code request()} returns, while that decision is
     * still the last one bound, and never after engine work that can raise a
     * nested frame — {@code TargetImpl.addTarget} and {@code addTarget(id,
     * amount, ...)} both call {@code game.replaceEvent} first, and a
     * replacement effect answering inside it binds and counts a decision this
     * callback never answered. Read too late, the record is filed under that
     * nested offset and the answered decision reads as having no return.</p>
     */
    private long answeredDecisionOffset() {
        return decisionController.decisionCount();
    }

    /**
     * Records what the callback hands to XMage for the decision it just
     * answered. The recorded shape is the callback's native return (or the
     * native identifiers it applied for a void callback) and is read back by
     * the class that owns that callback; see {@link #nativeReturn(long)}.
     */
    private synchronized void recordNativeReturn(long decisionOffset, Object... returned) {
        if (nativeReturnOffsets == null) {
            nativeReturnOffsets = new long[NATIVE_RETURN_RING];
            nativeReturnValues = new Object[NATIVE_RETURN_RING];
        }
        nativeReturnOffsets[nativeReturnCursor] = decisionOffset;
        nativeReturnValues[nativeReturnCursor] = returned;
        nativeReturnCursor = (nativeReturnCursor + 1) % NATIVE_RETURN_RING;
    }

    /**
     * The #689 S1 test oracle: the value the callback that raised decision
     * {@code decisionOffset} handed back to (or applied in) XMage, or an empty
     * array when that exact decision recorded nothing.
     */
    synchronized Object[] nativeReturn(long decisionOffset) {
        if (nativeReturnOffsets == null) {
            return new Object[0];
        }
        for (int back = 0; back < NATIVE_RETURN_RING; back++) {
            int slot = Math.floorMod(nativeReturnCursor - 1 - back, NATIVE_RETURN_RING);
            if (nativeReturnOffsets[slot] == decisionOffset) {
                Object[] returned = (Object[]) nativeReturnValues[slot];
                return returned == null ? new Object[0] : returned.clone();
            }
        }
        return new Object[0];
    }

    private static final ThreadLocal<Boolean> BOTTOM_SELECTION =
            ThreadLocal.withInitial(() -> Boolean.FALSE);

    @Override
    public boolean putCardsOnBottomOfLibrary(Cards cards, Game game, Ability source, boolean anyOrder) {
        BOTTOM_SELECTION.set(Boolean.TRUE);
        try {
            return super.putCardsOnBottomOfLibrary(cards, game, source, anyOrder);
        } finally {
            BOTTOM_SELECTION.set(Boolean.FALSE);
        }
    }
}
