package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.game.Game;
import mage.game.combat.CombatGroup;
import mage.game.permanent.Permanent;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

/**
 * CR 509.1c with menace (Lab #1628). P1 attacks P2 with Prized Unicorn ("All creatures able to
 * block Prized Unicorn do so.") that has menace from Goblin War Drums. P2 controls two Grizzly Bears.
 * No single Bears can block the Unicorn, but together they can, so the requirement is satisfiable
 * and the engine blocks with the pair. Regression guard for the ordinary must-block path; the
 * Brutal Hordechief path of #1628 (block decider differs from the defender) is NOT covered here.
 */
class XmageMultiplayerMenaceMustBlockTest {

    private static final String UNICORN = "Prized Unicorn";
    private static final String DRUMS = "Goblin War Drums";
    private static final String BEARS = "Grizzly Bears";

    @ParameterizedTest(name = "{0} players")
    @ValueSource(ints = {3, 4})
    void twoRequiredBlockersBlockAMenaceAttackerTogether(int playerCount) {
        String tag = "menace-must-" + playerCount + "p";
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(bf("P1", UNICORN, 0));
        objects.add(bf("P1", DRUMS, 0));
        objects.add(bf("P2", BEARS, 0));
        objects.add(bf("P2", BEARS, 1));
        XmageActualCardCorpusTest.Started started =
                XmageActualCardCorpusTest.start(tag, playerCount, objects);
        XmageFullGameSession session = started.session();
        Game game = session.restorationGame();
        UUID p2 = started.seats().get("P2").getId();

        int p2Asks = 0;
        boolean blocksDeclared = false;
        for (int step = 0; step < 200 && !blocksDeclared; step++) {
            String cls = XmageActualCardCorpusTest.decisionClass(started);
            String actor = XmageActualCardCorpusTest.actorPid(started);
            JsonObject legal = session.legalActionsPayload();
            switch (cls) {
                case "priority" -> {
                    if (game.getStep().getType() == mage.constants.PhaseStep.DECLARE_BLOCKERS) {
                        blocksDeclared = true;
                        break;
                    }
                    XmageActualCardCorpusTest.pass(started, tag + "-pass-" + step);
                }
                case "declare_attacker" ->
                        XmageFullGameTaxExecutionTest.submit(session, tag + "-attack-" + step,
                                attackOption(legal, p2));
                case "declare_blocker" -> {
                    if ("P2".equals(actor)) {
                        boolean block = p2Asks >= 2;
                        p2Asks++;
                        if (block) {
                            selectAll(session, tag + "-block-" + step);
                        } else {
                            XmageActualCardCorpusTest.chooseNone(started, tag + "-hold-" + step);
                        }
                    } else {
                        XmageActualCardCorpusTest.chooseNone(started, tag + "-noblock-" + step);
                    }
                }
                default -> fail("unexpected decision " + cls + " for " + actor + ": " + legal);
            }
        }
        assertTrue(blocksDeclared, "combat reached declare blockers");
        Permanent unicorn = only(game, started.seats().get("P1").getId(), UNICORN);
        CombatGroup group = game.getCombat().findGroup(unicorn.getId());
        assertNotNull(group, "the Unicorn attacks");
        assertEquals(2, group.getBlockers().size(),
                "both Bears are forced to block together; no empty declaration is possible");
        assertEquals(40, game.getPlayer(p2).getLife(), "the Unicorn was blocked");
    }

    private static XmageNativeStateRestoration.RequestedObject bf(
            String pid, String name, int index) {
        return new XmageNativeStateRestoration.RequestedObject(
                "obj:bf-" + pid + "-" + index + "-" + name.replaceAll("[^A-Za-z]", ""),
                name, pid, pid, mage.constants.Zone.BATTLEFIELD, false);
    }

    private static Permanent only(Game game, UUID controller, String name) {
        Permanent found = null;
        for (Permanent permanent : game.getBattlefield().getAllActivePermanents(controller)) {
            if (name.equals(permanent.getName())) {
                assertTrue(found == null, "unique " + name);
                found = permanent;
            }
        }
        assertNotNull(found, name);
        return found;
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

    private static void selectAll(XmageFullGameSession session, String tag) {
        JsonObject pending = session.pendingDecisionPayload().getAsJsonObject("decision");
        JsonObject legal = session.legalActionsPayload();
        JsonArray selected = new JsonArray();
        String first = null;
        for (JsonElement element : legal.getAsJsonArray("actions")) {
            String optionId = element.getAsJsonObject().getAsJsonObject("metadata")
                    .get("option_id").getAsString();
            selected.add(optionId);
            first = first == null ? optionId : first;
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
