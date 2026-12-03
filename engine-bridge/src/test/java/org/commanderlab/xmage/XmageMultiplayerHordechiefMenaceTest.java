package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.game.Game;
import mage.game.combat.CombatGroup;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

/**
 * CR 509.1c with menace when another player decides the blocks (Lab #1628). P1 controls Brutal
 * Hordechief ("Creatures your opponents control block this turn if able, and you choose how those
 * creatures block") and attacks P2 with a creature that has menace (Goblin War Drums). P2 controls
 * two Grizzly Bears. P1 is asked for the blocks of P2's creatures; declaring no block at all must
 * not stand, because the two Bears can block the attacker together.
 */
class XmageMultiplayerHordechiefMenaceTest {

    private static final String HORDECHIEF = "Brutal Hordechief";
    private static final String DRUMS = "Goblin War Drums";
    private static final String ATTACKER = "Hill Giant";
    private static final String BEARS = "Grizzly Bears";

    @Test
    void theBlockDeciderCannotDeclareNoBlockWhenTheRequiredBlockersCanMeetMenace() {
        String tag = "hordechief-menace";
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(bf("P1", HORDECHIEF, 0));
        objects.add(bf("P1", DRUMS, 0));
        objects.add(bf("P1", ATTACKER, 0));
        for (int index = 0; index < 5; index++) {
            objects.add(bf("P1", "Mountain", index));
        }
        objects.add(bf("P2", BEARS, 0));
        objects.add(bf("P2", BEARS, 1));
        XmageActualCardCorpusTest.Started started = XmageActualCardCorpusTest.start(tag, 2, objects);
        XmageFullGameSession session = started.session();
        Game game = session.restorationGame();
        UUID p2 = started.seats().get("P2").getId();

        boolean activated = false;
        int deciderAsks = 0;
        boolean blocksDeclared = false;
        for (int step = 0; step < 300 && !blocksDeclared; step++) {
            String cls = XmageActualCardCorpusTest.decisionClass(started);
            String actor = XmageActualCardCorpusTest.actorPid(started);
            JsonObject legal = session.legalActionsPayload();
            switch (cls) {
                case "priority" -> {
                    if (game.getStep().getType() == mage.constants.PhaseStep.DECLARE_BLOCKERS) {
                        blocksDeclared = true;
                        break;
                    }
                    if (!activated && "P1".equals(actor)
                            && game.getStep().getType() == mage.constants.PhaseStep.PRECOMBAT_MAIN) {
                        activated = true;
                        XmageActualCardCorpusTest.submit(started, tag + "-activate",
                                XmageActualCardCorpusTest.labelled(started, "block this turn"));
                        XmageActualCardCorpusTest.resolveAll(started, tag + "-resolve",
                                "Mountain \u2014 {T}: Add {R}.", (c, st) -> false);
                    } else {
                        XmageActualCardCorpusTest.pass(started, tag + "-pass-" + step);
                    }
                }
                case "declare_attacker" ->
                        XmageFullGameTaxExecutionTest.submit(session, tag + "-attack-" + step,
                                attackOption(legal, p2));
                case "declare_blocker" -> {
                    // the engine asks the decider (P1) once per blocker; first round: no block at all
                    boolean block = deciderAsks >= 2;
                    deciderAsks++;
                    if (block) {
                        selectOne(session, tag + "-block-" + step, 0);
                    } else {
                        XmageActualCardCorpusTest.chooseNone(started, tag + "-hold-" + step);
                    }
                }
                case "trigger_order" -> XmageFullGameTaxExecutionTest.submit(session, tag + "-order-" + step,
                        legal.getAsJsonArray("actions").get(0).getAsJsonObject());
                default -> fail("unexpected decision " + cls + " for " + actor + ": " + legal);
            }
        }
        assertTrue(activated, "the Hordechief ability was activated");
        assertTrue(blocksDeclared, "combat reached declare blockers");
        assertEquals(4, deciderAsks, "the empty declaration is refused and the blockers are asked again");
        // both of P1's creatures attack with menace; the decider sends the two Bears at one of them
        int blockedGroups = 0;
        for (CombatGroup group : game.getCombat().getGroups()) {
            if (!group.getBlockers().isEmpty()) {
                blockedGroups++;
                assertEquals(2, group.getBlockers().size(), "both Bears block the same attacker (menace)");
            }
        }
        assertEquals(1, blockedGroups, "exactly one attacker is blocked, by both Bears");
    }

    private static XmageNativeStateRestoration.RequestedObject bf(
            String pid, String name, int index) {
        return new XmageNativeStateRestoration.RequestedObject(
                "obj:bf-" + pid + "-" + index + "-" + name.replaceAll("[^A-Za-z]", ""),
                name, pid, pid, mage.constants.Zone.BATTLEFIELD, false);
    }

    private static JsonObject attackOption(JsonObject legal, UUID defender) {
        for (JsonElement element : legal.getAsJsonArray("actions")) {
            JsonObject meta = element.getAsJsonObject().getAsJsonObject("metadata")
                    .getAsJsonObject("xmage_option_metadata");
            if (meta.has("defender_id")
                    && defender.toString().equals(meta.get("defender_id").getAsString())) {
                return element.getAsJsonObject();
            }
        }
        fail("attack at " + defender + " not offered: " + legal);
        return null;
    }

    private static void selectOne(XmageFullGameSession session, String tag, int index) {
        JsonObject pending = session.pendingDecisionPayload().getAsJsonObject("decision");
        JsonObject legal = session.legalActionsPayload();
        JsonArray selected = new JsonArray();
        String first = null;
        int position = 0;
        for (JsonElement element : legal.getAsJsonArray("actions")) {
            String optionId = element.getAsJsonObject().getAsJsonObject("metadata")
                    .get("option_id").getAsString();
            if (selected.size() == 0 && position++ == index) {
                selected.add(optionId);
                first = optionId;
            }
        }
        String decisionId = pending.get("decision_id").getAsString();
        JsonObject proposal = new JsonObject();
        proposal.addProperty("proposal_id", tag);
        proposal.addProperty("actor_id", legal.get("actor_id").getAsString());
        proposal.addProperty("legal_action_id", decisionId + ":" + first);
        proposal.addProperty("action_type", "declare_blockers");
        proposal.add("target_ids", new JsonArray());
        proposal.add("selected_modes", new JsonArray());
        JsonObject choices = new JsonObject();
        choices.addProperty("decision_id", decisionId);
        choices.addProperty("decision_offset", pending.get("decision_offset").getAsLong());
        choices.add("selected_option_ids", selected);
        choices.add("ordering", new JsonArray());
        proposal.add("choices", choices);
        session.submitAction(proposal);
    }
}
