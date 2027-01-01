package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.constants.PhaseStep;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.combat.CombatGroup;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

/**
 * A rejected block declaration is taken back as a whole (CR 509.1, Lab #2691): the engine's next
 * ask covers every creature again, also those that blocked in the rejected round.
 */
class XmageRejectedBlocksTest {

    private static final String BEARS = "Grizzly Bears";
    private static final String GIANT = "Hill Giant";
    private static final String TROMOKRATIS = "Tromokratis";
    private static final String TITHES = "Archangel of Tithes";
    private static final String PROTECTOR = "Gaea's Protector";

    @Test
    void creaturesThatBlockedInARejectedRoundAreAskedAgain() {
        // Tromokratis can't be blocked unless all creatures of the defending player block it. With
        // the only other creature held back the declaration is illegal.
        Outcome outcome = play("rejected-blocks-all", List.of(TROMOKRATIS), List.of(BEARS, GIANT),
                List.of(TROMOKRATIS, "", TROMOKRATIS, TROMOKRATIS));
        assertEquals(4, outcome.asks(), "both creatures are asked in both rounds");
        assertEquals(Map.of(TROMOKRATIS, 2), outcome.blockers());
    }

    @Test
    void anEmptyDeclarationAfterARejectedOneLeavesNoBlockBehind() {
        Outcome outcome = play("rejected-blocks-none", List.of(TROMOKRATIS), List.of(BEARS, GIANT),
                List.of(TROMOKRATIS, "", "", ""));
        assertEquals(4, outcome.asks());
        assertEquals(Map.of(), outcome.blockers());
    }

    @Test
    void aCreatureCanBlockAnotherAttackerAfterARejectedRound() {
        // Gaea's Protector must be blocked if able; the lone blocker first takes the other attacker.
        Outcome outcome = play("rejected-blocks-other", List.of(PROTECTOR, GIANT), List.of(BEARS),
                List.of(GIANT, PROTECTOR));
        assertEquals(2, outcome.asks());
        assertEquals(Map.of(PROTECTOR, 1), outcome.blockers());
    }

    @Test
    void aBlockWithACostIsPaidOnceAndStays() {
        // Archangel of Tithes: while it attacks, each creature can block only if {1} is paid for it.
        // The payment cannot be taken back here, so the paid block of the rejected round stands.
        Outcome outcome = play("rejected-blocks-paid", List.of(TITHES, TROMOKRATIS),
                List.of(BEARS, GIANT, "Mountain", "Forest"), List.of(TROMOKRATIS, "", TROMOKRATIS));
        assertEquals(3, outcome.asks(), "only the creature that held back is asked again");
        assertEquals(2, outcome.payments(), "one payment for each blocker");
        assertEquals(Map.of(TROMOKRATIS, 2), outcome.blockers());
    }

    private record Outcome(int payments, int asks, Map<String, Integer> blockers) {
    }

    /** P1 attacks P2 with everything; P2 answers its block frames with {@code answers} in order. */
    private static Outcome play(
            String tag, List<String> attackers, List<String> defenders, List<String> answers) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        attackers.forEach(name -> objects.add(onBattlefield("P1", name)));
        defenders.forEach(name -> objects.add(onBattlefield("P2", name)));
        XmageActualCardCorpusTest.Started started = XmageActualCardCorpusTest.start(tag, 2, objects);
        XmageFullGameSession session = started.session();
        Game game = session.restorationGame();
        int asks = 0;
        int payments = 0;
        for (int step = 0; step < 100; step++) {
            String decisionClass = XmageActualCardCorpusTest.decisionClass(started);
            switch (decisionClass) {
                case "priority" -> {
                    if (game.getStep().getType() == PhaseStep.DECLARE_BLOCKERS) {
                        return new Outcome(payments, asks, blockers(game));
                    }
                    XmageActualCardCorpusTest.pass(started, tag + "-pass-" + step);
                }
                case "declare_attacker" -> XmageFullGameTaxExecutionTest.submit(
                        session, tag + "-attack-" + step, offered(session, "defender_id", ""));
                case "declare_blocker" -> {
                    assertTrue(asks < answers.size(), "the engine asks more often than expected");
                    String attacker = answers.get(asks++);
                    if (attacker.isEmpty()) {
                        XmageActualCardCorpusTest.chooseNone(started, tag + "-hold-" + step);
                    } else {
                        block(session, tag + "-block-" + step,
                                offered(session, "attacker_id", attacker));
                    }
                }
                case "choose_use" -> {
                    payments++;
                    XmageActualCardCorpusTest.submit(started, tag + "-pay-" + step,
                            XmageActualCardCorpusTest.labelled(started, "Yes"));
                }
                case "mana_payment" -> XmageActualCardCorpusTest.submit(
                        started, tag + "-mana-" + step, mana(session));
                default -> fail("unexpected decision " + decisionClass);
            }
        }
        return fail("combat did not get past the blocks");
    }

    /** The first way to pay: a land, or the mana it just made. */
    private static JsonObject mana(XmageFullGameSession session) {
        for (JsonElement element : session.legalActionsPayload().getAsJsonArray("actions")) {
            JsonElement type = element.getAsJsonObject().getAsJsonObject("metadata").get("option_type");
            if (type != null && type.getAsString().startsWith("mana_")) {
                return element.getAsJsonObject();
            }
        }
        return fail("nothing to pay with: " + session.legalActionsPayload());
    }

    private static Map<String, Integer> blockers(Game game) {
        Map<String, Integer> result = new TreeMap<>();
        for (CombatGroup group : game.getCombat().getGroups()) {
            for (UUID attackerId : group.getAttackers()) {
                if (!group.getBlockers().isEmpty()) {
                    result.put(game.getPermanent(attackerId).getName(), group.getBlockers().size());
                }
            }
        }
        return result;
    }

    /** The first offered option with this metadata key, for a block on {@code attacker} if one is named. */
    private static JsonObject offered(XmageFullGameSession session, String key, String attacker) {
        for (JsonElement element : session.legalActionsPayload().getAsJsonArray("actions")) {
            JsonObject action = element.getAsJsonObject();
            boolean named = attacker.isEmpty() || action.toString().contains("blocks " + attacker);
            if (named && action.getAsJsonObject("metadata")
                    .getAsJsonObject("xmage_option_metadata").has(key)) {
                return action;
            }
        }
        return fail("no option for " + attacker + ": " + session.legalActionsPayload());
    }

    private static void block(XmageFullGameSession session, String tag, JsonObject action) {
        JsonObject pending = session.pendingDecisionPayload().getAsJsonObject("decision");
        String decisionId = pending.get("decision_id").getAsString();
        String optionId = action.getAsJsonObject("metadata").get("option_id").getAsString();
        JsonArray selected = new JsonArray();
        selected.add(optionId);
        JsonObject choices = new JsonObject();
        choices.addProperty("decision_id", decisionId);
        choices.addProperty("decision_offset", pending.get("decision_offset").getAsLong());
        choices.add("selected_option_ids", selected);
        choices.add("ordering", new JsonArray());
        JsonObject proposal = new JsonObject();
        proposal.addProperty("proposal_id", tag);
        proposal.addProperty("actor_id",
                session.legalActionsPayload().get("actor_id").getAsString());
        proposal.addProperty("legal_action_id", decisionId + ":" + optionId);
        proposal.addProperty("action_type", "declare_blockers");
        proposal.add("target_ids", new JsonArray());
        proposal.add("selected_modes", new JsonArray());
        proposal.add("choices", choices);
        session.submitAction(proposal);
    }

    private static XmageNativeStateRestoration.RequestedObject onBattlefield(String pid, String name) {
        return new XmageNativeStateRestoration.RequestedObject(
                "obj:bf-" + pid + "-0-" + name.replaceAll("[^A-Za-z]", ""),
                name, pid, pid, Zone.BATTLEFIELD, false);
    }
}
