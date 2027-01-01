package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import mage.cards.Card;
import mage.cards.CardImpl;
import mage.constants.PhaseStep;
import mage.constants.TurnPhase;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.game.stack.Spell;
import mage.game.stack.StackObject;
import mage.players.Player;
import mage.util.ThreadUtils;
import mage.util.XmageThreadFactory;

import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;

/**
 * What one combat declaration or one priority window leads to, played by XMage on a throw-away copy
 * of the game.
 *
 * <p>The caller (an external pilot) names the whole declaration, or answers the asking seat's
 * priority frames until it passes. The copy plays on until the stack is empty and a combat under way
 * is over, and the caller gets the asking seat's own view of the board that results. The bridge
 * scores nothing, ranks nothing and never changes the live game.</p>
 *
 * <p>Assumptions, stated in every reply: every player passes priority (a seat that probes its
 * priority window: once it has passed itself), and defending players other
 * than the asking one declare no further blocks while a block declaration is probed. Every other
 * decision the copy raises goes back to the caller.</p>
 *
 * <p>Hidden information (AGENTS.md section 5): before the copy runs, every library and every hand the
 * asking seat may not see is replaced card by card with a blank card, so no result can depend on
 * what those cards are. A face-down object the seat may not look at stops the probe.</p>
 */
final class XmageTacticalProbe {

    /** Opt-in per launch; without it the bridge refuses the probe messages. */
    static final String ENABLED_PROPERTY = "commanderlab.fullGame.tacticalProbe";

    static final String STATUS_RUNNING = "RUNNING";
    static final String STATUS_OK = "OK";
    static final String STATUS_HIDDEN = "HIDDEN_INFO_BOUNDARY";
    static final String STATUS_REJECTED = "DECLARATION_REJECTED";
    static final String STATUS_NOT_OFFERED = "DECLARATION_NOT_OFFERED";
    static final String STATUS_LIMIT = "STEP_LIMIT";
    static final String STATUS_ERROR = "ENGINE_ERROR";

    static final String BLANK_CARD_NAME = "Unknown card";

    private static final Duration TIMEOUT = Duration.ofSeconds(10);
    private static final int MAX_PRIORITY_PASSES = 400;
    private static final Set<String> DECLARATIONS = Set.of("declare_attacker", "declare_blocker");
    private static final String PRIORITY = "priority";
    private static final AtomicLong SEQUENCE = new AtomicLong();

    private final String probeId = "probe-" + SEQUENCE.incrementAndGet();
    private final Game copy;
    private final UUID viewerId;
    private final String declarationClass;
    private final Map<String, Set<String>> declaration;
    private final Set<String> declared = new HashSet<>();
    private final XmageFullGameDecisionController controller;
    private final Thread thread;
    private final int errorsBefore;
    private int priorityPasses;
    private boolean viewerPassed;
    private volatile boolean stopping;
    private volatile String status = STATUS_RUNNING;
    private volatile String detail = "";

    /** Ends the copy's engine thread from inside a callback; not an engine failure. */
    static final class ProbeFinished extends Error {
        ProbeFinished() {
            super("TACTICAL_PROBE_FINISHED", null, false, false);
        }
    }

    static boolean enabled() {
        return Boolean.getBoolean(ENABLED_PROPERTY);
    }

    /**
     * @param pending     the live game's pending declaration frame of {@code viewerId}
     * @param declaration creature id to the ids it attacks or blocks; a creature that is not named
     *                    does not attack or block; null sends every declaration frame to the caller
     */
    XmageTacticalProbe(Game live, JsonObject pending, UUID viewerId, Map<String, Set<String>> declaration) {
        this.declarationClass = pending.get("decision_class").getAsString();
        if (!DECLARATIONS.contains(declarationClass) && !PRIORITY.equals(declarationClass)) {
            throw refused("TACTICAL_PROBE_UNSUPPORTED_DECISION: " + declarationClass);
        }
        if (PRIORITY.equals(declarationClass) && declaration != null) {
            throw refused("PILOT_RESPONSE_INVALID: a priority window is answered frame by frame");
        }
        if (!viewerId.toString().equals(pending.get("actor_id").getAsString())) {
            throw refused("WRONG_ACTOR: the pending decision belongs to another player");
        }
        if (pending.has("acting_for_seat")) {
            throw refused("TACTICAL_PROBE_UNSUPPORTED_CONTROL: the seat declares for another player");
        }
        if (DECLARATIONS.contains(declarationClass) && declarationUnderWay(live, viewerId)) {
            throw refused("DECLARATION_UNDER_WAY: a probe needs the first frame of a declaration");
        }
        this.viewerId = viewerId;
        this.declaration = declaration;
        this.controller = new XmageFullGameDecisionController(TIMEOUT, false);
        this.copy = live.createSimulationForAI();
        this.errorsBefore = copy.getTotalErrorsCount();
        copy.setCustomData(new XmageFullGameStateRedactor.ProbeScope("probe:" + probeId));
        for (Player player : copy.getPlayers().values()) {
            if (!(player instanceof XmageFullGamePlayer external)) {
                throw refused("TACTICAL_PROBE_UNSUPPORTED_PLAYER");
            }
            external.bindToProbe(controller, this);
        }
        if (hidesFaceDownObject(copy, viewer())) {
            finish(STATUS_HIDDEN, "a face-down object the asking seat may not look at");
            this.thread = null;
            return;
        }
        blankHiddenZones(copy, viewer());
        // A stream of its own: the copy never repeats or foretells the live game's Rules randomness.
        XmageRulesSeedBinding.bind(copy, probeSeed(copy));
        this.thread = new XmageThreadFactory(
                ThreadUtils.THREAD_PREFIX_GAME + " tactical-" + probeId, true
        ).newThread(this::play);
    }

    String probeId() {
        return probeId;
    }

    synchronized JsonObject start() {
        if (thread != null) {
            thread.start();
            settle(null);
        }
        return payload();
    }

    synchronized JsonObject step(JsonObject response) {
        JsonObject pending = controller.pendingDecision();
        if (pending == null || !STATUS_RUNNING.equals(status)) {
            throw refused("STALE_DECISION: the probe asks nothing");
        }
        controller.submit(response);
        settle(pending.get("decision_id").getAsString());
        return payload();
    }

    /** Ends the copy's thread and drops its records. Safe to call more than once. */
    synchronized void close() {
        stopping = true;
        controller.shutDown();
        if (thread != null && thread.isAlive()) {
            thread.interrupt();
            try {
                thread.join(TIMEOUT.toMillis());
            } catch (InterruptedException exc) {
                Thread.currentThread().interrupt();
            }
        }
        XmageFullGameStateRedactor.forgetGame(XmageFullGameStateRedactor.gameKey(copy));
    }

    boolean threadAlive() {
        return thread != null && thread.isAlive();
    }

    // ---- callbacks of the copy's players (engine thread of the copy) ------------------------

    /** Whether this priority frame of the copy belongs to the caller. */
    boolean asksPriority(Player asked) {
        return PRIORITY.equals(declarationClass) && !viewerPassed && viewerId.equals(asked.getId());
    }

    /** The caller answered its priority window with a pass: from here on everybody passes. */
    void viewerPassed() {
        viewerPassed = true;
    }

    /** Called when a player of the copy would receive priority and passes. */
    void beforePass(Game game) {
        if (game.getTurnPhaseType() != TurnPhase.COMBAT || game.getTurnStepType() == PhaseStep.END_COMBAT) {
            if (game.getStack().isEmpty()) {
                finish(STATUS_OK, "");
                throw new ProbeFinished();
            }
        }
        if (++priorityPasses > MAX_PRIORITY_PASSES) {
            finish(STATUS_LIMIT, "more than " + MAX_PRIORITY_PASSES + " priority passes");
            throw new ProbeFinished();
        }
    }

    /**
     * The caller's declaration for one creature, or null when the frame belongs to the caller.
     * Only ids the engine offers are ever returned.
     */
    List<String> declaredAnswer(Player asked, String decisionClass, JsonArray options) {
        if (!DECLARATIONS.contains(decisionClass)) {
            return null;
        }
        if (!viewerId.equals(asked.getId())) {
            return declarationClass.equals("declare_blocker") && decisionClass.equals("declare_blocker")
                    ? List.of() : null;
        }
        if (declaration == null || !declarationClass.equals(decisionClass)) {
            return null;
        }
        boolean attack = "declare_attacker".equals(decisionClass);
        String creature = null;
        String hold = null;
        Map<String, String> optionByTarget = new LinkedHashMap<>();
        for (JsonElement element : options) {
            JsonObject option = element.getAsJsonObject();
            JsonObject metadata = option.getAsJsonObject("metadata");
            creature = metadata.get(attack ? "object_id" : "blocker_id").getAsString();
            String optionId = option.get("option_id").getAsString();
            String target = attack ? "defender_id" : "attacker_id";
            if (metadata.has(target)) {
                optionByTarget.put(metadata.get(target).getAsString(), optionId);
            } else {
                hold = optionId;
            }
        }
        if (creature == null || !declared.add(creature)) {
            finish(STATUS_REJECTED, "the engine asked again after the declaration");
            throw new ProbeFinished();
        }
        List<String> answer = new ArrayList<>();
        for (String target : declaration.getOrDefault(creature, Set.of())) {
            String optionId = optionByTarget.get(target);
            if (optionId == null) {
                finish(STATUS_NOT_OFFERED, "the engine does not offer a declared attack or block");
                throw new ProbeFinished();
            }
            answer.add(optionId);
        }
        if (answer.isEmpty() && attack) {
            if (hold == null) {
                finish(STATUS_NOT_OFFERED, "the engine does not let this creature stay out");
                throw new ProbeFinished();
            }
            return List.of(hold);
        }
        return answer;
    }

    // ---- internals ---------------------------------------------------------------------------

    private void play() {
        try {
            copy.resume();
            if (STATUS_RUNNING.equals(status)) {
                finish(STATUS_OK, "");
            }
        } catch (ProbeFinished expected) {
            // The combat is over, or the probe stopped with a status of its own.
        } catch (Throwable exc) {
            if (!stopping) {
                finish(STATUS_ERROR, exc.getClass().getSimpleName());
            }
        } finally {
            controller.markTerminal();
        }
    }

    private void finish(String newStatus, String newDetail) {
        detail = newDetail;
        status = newStatus;
    }

    private void settle(String answeredDecisionId) {
        if (!controller.awaitDecisionAfter(answeredDecisionId, TIMEOUT)) {
            finish(STATUS_ERROR, "the copy did not advance in time");
            return;
        }
        if (controller.pendingDecision() == null) {
            try {
                thread.join(TIMEOUT.toMillis());
            } catch (InterruptedException exc) {
                Thread.currentThread().interrupt();
            }
            if (thread.isAlive()) {
                finish(STATUS_ERROR, "the copy did not end in time");
            }
        }
        if (copy.getTotalErrorsCount() != errorsBefore) {
            finish(STATUS_ERROR, "XMage reported an internal error in the copy");
        }
    }

    private Player viewer() {
        return copy.getPlayer(viewerId);
    }

    private JsonObject payload() {
        JsonObject payload = new JsonObject();
        payload.addProperty("probe_id", probeId);
        payload.addProperty("probe_status", status);
        payload.addProperty("probe_detail", detail);
        payload.addProperty("hidden_zones_blanked", true);
        payload.addProperty("assumed_priority", PRIORITY.equals(declarationClass)
                ? "every_player_passes_after_the_asking_seat" : "every_player_passes");
        payload.addProperty("assumed_other_blocks",
                "declare_blocker".equals(declarationClass) ? "none" : "asked");
        JsonObject pending = STATUS_RUNNING.equals(status) ? controller.pendingDecision() : null;
        payload.add("decision", pending == null ? JsonNull.INSTANCE : pending);
        payload.add("actor_view", STATUS_OK.equals(status)
                ? XmageFullGameStateRedactor.actorView(copy, viewer()) : JsonNull.INSTANCE);
        return payload;
    }

    private static boolean declarationUnderWay(Game live, UUID viewerId) {
        if (live.getTurnStepType() == PhaseStep.DECLARE_ATTACKERS) {
            return !live.getCombat().getAttackers().isEmpty();
        }
        return live.getCombat().getBlockers().stream()
                .map(live::getPermanent)
                .anyMatch(blocker -> blocker != null && blocker.isControlledBy(viewerId));
    }

    private static boolean hidesFaceDownObject(Game copy, Player viewer) {
        for (Permanent permanent : copy.getBattlefield().getAllPermanents()) {
            if (permanent.isFaceDown(copy)
                    && !XmageFullGameStateRedactor.canViewFaceDownPermanent(copy, permanent, viewer)) {
                return true;
            }
        }
        for (Card card : copy.getExile().getAllCards(copy)) {
            if (card.isFaceDown(copy) && !XmageFullGameStateRedactor.mayLookAtFaceDown(copy, viewer, card)) {
                return true;
            }
        }
        for (StackObject object : copy.getStack()) {
            if (object instanceof Spell spell && spell.isFaceDown(copy) && !spell.isControlledBy(viewer.getId())) {
                return true;
            }
        }
        return false;
    }

    /**
     * Swaps every card the viewer may not see for a blank one: all libraries (the viewer's own
     * order is hidden from it too) except a top card played revealed, and the hands of everybody
     * whose hand it may not see. Zone sizes stay exact.
     */
    static void blankHiddenZones(Game copy, Player viewer) {
        for (Player player : copy.getPlayers().values()) {
            List<UUID> library = new ArrayList<>(player.getLibrary().getCardList());
            Card revealedTop = player.isTopCardRevealed() && !library.isEmpty()
                    ? copy.getCard(library.remove(0)) : null;
            player.getLibrary().clear();
            if (revealedTop != null) {
                player.getLibrary().putOnBottom(revealedTop, copy);
            }
            for (Card blank : replaceWithBlanks(copy, player, library)) {
                player.getLibrary().putOnBottom(blank, copy);
            }
            if (player.getId().equals(viewer.getId())
                    || viewer.getId().equals(player.getTurnControlledBy())) {
                continue;
            }
            List<UUID> hand = new ArrayList<>(player.getHand());
            player.getHand().clear();
            for (Card blank : replaceWithBlanks(copy, player, hand)) {
                blank.setZone(Zone.HAND, copy);
                player.getHand().add(blank);
            }
        }
    }

    private static Set<Card> replaceWithBlanks(Game copy, Player owner, List<UUID> hidden) {
        Set<Card> blanks = new LinkedHashSet<>();
        for (UUID cardId : hidden) {
            copy.setZone(cardId, Zone.OUTSIDE);
            blanks.add(new BlankCard(owner.getId()));
        }
        copy.loadCards(blanks, owner.getId());
        return blanks;
    }

    /** From public facts only, so equal public positions get equal streams. */
    private static long probeSeed(Game copy) {
        return 1L + copy.getTurnNum() * 1009L + copy.getState().getStepNum();
    }

    private static XmageFullGameDecisionController.DecisionException refused(String message) {
        return new XmageFullGameDecisionController.DecisionException(message);
    }

    /** Stands for a card nobody may name: no type, no cost, no ability. */
    private static final class BlankCard extends CardImpl {
        private BlankCard(UUID ownerId) {
            super(ownerId, BLANK_CARD_NAME);
        }

        private BlankCard(BlankCard card) {
            super(card);
        }

        @Override
        public BlankCard copy() {
            return new BlankCard(this);
        }
    }
}
