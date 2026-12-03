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
    private static final String TROLL = "Challenger Troll";
    private static final String BEARS = "Grizzly Bears";

    @Test
    void theBlockDeciderCannotDeclareNoBlockWhenTheRequiredBlockersCanMeetMenace() {
        Outcome outcome = play("hordechief-menace", ATTACKER, 2, 2, false);
        assertEquals(4, outcome.deciderAsks(),
                "the empty declaration is refused and the blockers are asked again");
        assertEquals(1, outcome.blockedGroups(), "exactly one attacker is blocked, by both Bears");
        assertEquals(2, outcome.maxBlockersOfOneGroup(), "both Bears block the same attacker (menace)");
    }

    @Test
    void anEmptyDeclarationStandsWhenTooFewCreaturesMustBlockForMenace() {
        // wrong-reason control: one Bear alone can never meet menace, so nothing is required
        Outcome outcome = play("hordechief-menace-one", ATTACKER, 1, Integer.MAX_VALUE, false);
        assertEquals(1, outcome.deciderAsks(), "the single empty declaration is accepted");
        assertEquals(0, outcome.blockedGroups());
    }

    @Test
    void anEmptyDeclarationStandsWhenMenaceAndAMaximumOfOneBlockerCannotBothBeMet() {
        // Challenger Troll: this attacker can't be blocked by more than one creature, and menace
        // needs two; no declaration obeys both, so the requirement imposes nothing (CR 509.1b/c)
        Outcome outcome = play("hordechief-menace-max1", TROLL, 2, Integer.MAX_VALUE, false);
        assertEquals(2, outcome.deciderAsks(), "both Bears are asked once and the empty declaration stands");
        assertEquals(0, outcome.blockedGroups());
    }

    @Test
    void anEmptyDeclarationStandsWhenAnotherEffectLetsOnlyOneCreatureBlockEachCombat() {
        // Silent Arbiter: once one creature blocks, no other can; two Bears can never block the
        // menace attacker together, so nothing is required and the decider is not asked without end
        Outcome outcome = play("hordechief-menace-arbiter", ATTACKER, 2, Integer.MAX_VALUE, true);
        assertEquals(2, outcome.deciderAsks(), "both Bears are asked once and the empty declaration stands");
        assertEquals(0, outcome.blockedGroups());
    }

    private record Outcome(int deciderAsks, int blockedGroups, int maxBlockersOfOneGroup) {
    }

    /** Plays one turn: P1 (Hordechief, Goblin War Drums) attacks P2 with the named creature only. */
    private static Outcome play(
            String tag, String attackerName, int bears, int blockFromAsk, boolean arbiter) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(tapped(bf("P1", HORDECHIEF, 0)));
        objects.add(bf("P1", DRUMS, 0));
        objects.add(bf("P1", attackerName, 0));
        for (int index = 0; index < 5; index++) {
            objects.add(bf("P1", "Mountain", index));
        }
        if (arbiter) {
            objects.add(bf("P1", "Silent Arbiter", 0));
        }
        for (int index = 0; index < bears; index++) {
            objects.add(bf("P2", BEARS, index));
        }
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
                case "declare_attacker" -> {
                    JsonObject attack = attackOption(legal, p2);
                    if (attack != null) {
                        XmageFullGameTaxExecutionTest.submit(session, tag + "-attack-" + step, attack);
                    } else {
                        // e.g. Silent Arbiter: only one creature can attack each combat; the only option is to hold
                        XmageFullGameTaxExecutionTest.submit(session, tag + "-hold-attack-" + step,
                                legal.getAsJsonArray("actions").get(0).getAsJsonObject());
                    }
                }
                case "declare_blocker" -> {
                    // the engine asks the decider (P1) once per blocker; first round: no block at all
                    boolean block = deciderAsks >= blockFromAsk;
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
        int blockedGroups = 0;
        int maxBlockers = 0;
        for (CombatGroup group : game.getCombat().getGroups()) {
            if (!group.getBlockers().isEmpty()) {
                blockedGroups++;
                maxBlockers = Math.max(maxBlockers, group.getBlockers().size());
            }
        }
        return new Outcome(deciderAsks, blockedGroups, maxBlockers);
    }

    /** The Hordechief is tapped so it cannot attack and the named creature is the lone attacker; its ability still applies. */
    private static XmageNativeStateRestoration.RequestedObject tapped(
            XmageNativeStateRestoration.RequestedObject object) {
        return new XmageNativeStateRestoration.RequestedObject(
                object.semanticId(), object.cardIdentity(), object.owner(), object.controller(),
                object.zone(), true);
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
