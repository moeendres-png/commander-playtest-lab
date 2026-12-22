package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import mage.constants.PhaseStep;
import mage.constants.Zone;
import mage.counters.CounterType;
import mage.game.Game;
import mage.game.permanent.Permanent;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

/**
 * Sanctum Lurker and Jace's Machinations on the full-game lane with four seats (repin v17). The
 * engine offers every action; the test only picks from the offers.
 */
class XmageMultiplayerJaceSupportTest {

    private static final String LURKER = "Sanctum Lurker";
    private static final String MACHINATIONS = "Jace's Machinations";
    private static final String JACE = "Jace";
    private static final String SWAMP = "Swamp \u2014 {T}: Add {B}.";
    private static final String ISLAND = "Island \u2014 {T}: Add {U}.";
    private static final String PING = "deals 1 damage to each opponent";
    private static final String SURVEIL = "Surveil 1";
    private static final String DRAW = "Draw a card";

    @Test
    void sanctumLurkerKeepsAJaceTokenWithZeroLoyalty() {
        XmageActualCardCorpusTest.Started started = startWithSpell("jace-zero", LURKER, "Swamp");
        castAndResolve(started, "jace-zero", LURKER, SWAMP);
        assertEquals(1, loyalty(started), "empower Jace 1");

        XmageActualCardCorpusTest.submit(started, "jace-zero-surveil",
                XmageActualCardCorpusTest.labelled(started, SURVEIL));
        XmageActualCardCorpusTest.resolveAll(started, "jace-zero-resolve", null, (cls, step) -> {
            XmageActualCardCorpusTest.chooseNone(started, "jace-zero-keep-" + step);
            return true;
        });

        assertEquals(0, loyalty(started), "the token paid its last counter and stays (CR 704.5i exception)");
        assertEquals("P1", XmageActualCardCorpusTest.actorPid(started), "P1 has priority again");
        assertFalse(offered(started, PING), "one loyalty activation each turn (CR 606.3)");
    }

    @Test
    void sanctumLurkerGivesPlaneswalkersTheDamageAbility() {
        XmageActualCardCorpusTest.Started started = startWithSpell("jace-ping", LURKER, "Swamp");
        castAndResolve(started, "jace-ping", LURKER, SWAMP);

        XmageActualCardCorpusTest.submit(started, "jace-ping-activate",
                XmageActualCardCorpusTest.labelled(started, PING));
        XmageActualCardCorpusTest.resolveAll(
                started, "jace-ping-resolve", null, XmageActualCardCorpusTest.NONE);

        assertEquals(1 + 2, loyalty(started));
        assertEquals(40 + 1, started.seats().get("P1").getLife());
        for (String opponent : List.of("P2", "P3", "P4")) {
            assertEquals(40 - 1, started.seats().get(opponent).getLife(), opponent);
        }
    }

    @Test
    void jacesMachinationsAllowsOneActivationOnAnotherPlayersTurn() {
        XmageActualCardCorpusTest.Started started =
                startWithSpell("jace-instant", MACHINATIONS, "Island");
        Game game = started.session().restorationGame();
        UUID p1 = started.seats().get("P1").getId();

        passUntil(started, "jace-instant-to-turn-2", 2, PhaseStep.UPKEEP);
        assertFalse(p1.equals(game.getActivePlayerId()), "another player's turn");
        castAndResolve(started, "jace-instant", MACHINATIONS, ISLAND);
        assertEquals(8, loyalty(started), "empower Jace 8");

        passUntil(started, "jace-instant-to-main", 2, PhaseStep.PRECOMBAT_MAIN);
        int hand = started.seats().get("P1").getHand().size();
        XmageActualCardCorpusTest.submit(started, "jace-instant-draw",
                XmageActualCardCorpusTest.labelled(started, DRAW));
        XmageActualCardCorpusTest.resolveAll(
                started, "jace-instant-resolve", null, XmageActualCardCorpusTest.NONE);
        assertEquals(8 - 3, loyalty(started));
        assertEquals(hand + 1, started.seats().get("P1").getHand().size());

        passUntil(started, "jace-instant-to-end", 2, PhaseStep.END_TURN);
        assertFalse(offered(started, DRAW), "one loyalty activation each turn (CR 606.3)");
        passUntil(started, "jace-instant-to-turn-3", 3, PhaseStep.PRECOMBAT_MAIN);
        assertFalse(offered(started, DRAW), "the permission ended with the turn it was given");
    }

    private static XmageActualCardCorpusTest.Started startWithSpell(
            String tag, String spell, String land) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(object("P1", spell, 0, Zone.HAND));
        for (int index = 0; index < 3; index++) {
            objects.add(object("P1", land, index, Zone.BATTLEFIELD));
        }
        return XmageActualCardCorpusTest.start(tag, 4, objects);
    }

    private static void castAndResolve(
            XmageActualCardCorpusTest.Started started, String tag, String spell, String mana) {
        XmageActualCardCorpusTest.cast(started, tag + "-cast", spell);
        XmageActualCardCorpusTest.resolveAll(
                started, tag + "-cast-resolve", mana, XmageActualCardCorpusTest.NONE);
        passUntil(started, tag + "-priority-back",
                started.session().restorationGame().getTurnNum(),
                started.session().restorationGame().getStep().getType());
    }

    /** Passes until P1 has priority with an empty stack in the given turn and step. */
    private static void passUntil(
            XmageActualCardCorpusTest.Started started, String tag, int turn, PhaseStep phaseStep) {
        Game game = started.session().restorationGame();
        for (int step = 0; step < 200; step++) {
            String cls = XmageActualCardCorpusTest.decisionClass(started);
            if ("choose_object".equals(cls) && game.getStep().getType() == PhaseStep.CLEANUP) {
                // discard to the maximum hand size; every hand holds spare Mountains
                int count = started.session().pendingDecisionPayload().getAsJsonObject("decision")
                        .get("minimum_selections").getAsInt();
                XmageActualCardCorpusTest.chooseByExactName(
                        started, tag + "-discard-" + step, "Mountain", count);
                continue;
            }
            if (!"priority".equals(cls)) {
                fail("[" + tag + "] unexpected decision " + cls + ": "
                        + started.session().legalActionsPayload());
            }
            assertTrue(game.getTurnNum() <= turn, "[" + tag + "] ran past turn " + turn);
            if (game.getTurnNum() == turn && game.getStep().getType() == phaseStep
                    && game.getStack().isEmpty()
                    && "P1".equals(XmageActualCardCorpusTest.actorPid(started))) {
                return;
            }
            XmageActualCardCorpusTest.pass(started, tag + "-" + step);
        }
        fail("[" + tag + "] bound breached");
    }

    private static int loyalty(XmageActualCardCorpusTest.Started started) {
        Game game = started.session().restorationGame();
        UUID p1 = started.seats().get("P1").getId();
        List<Permanent> tokens = game.getBattlefield().getAllActivePermanents(p1).stream()
                .filter(permanent -> JACE.equals(permanent.getName()))
                .toList();
        assertEquals(1, tokens.size(), "exactly one Jace token");
        return tokens.get(0).getCounters(game).getCount(CounterType.LOYALTY);
    }

    private static boolean offered(XmageActualCardCorpusTest.Started started, String fragment) {
        for (JsonElement element : started.session().legalActionsPayload().getAsJsonArray("actions")) {
            if (element.getAsJsonObject().getAsJsonObject("metadata").get("label").getAsString()
                    .contains(fragment)) {
                return true;
            }
        }
        return false;
    }

    private static XmageNativeStateRestoration.RequestedObject object(
            String pid, String name, int index, Zone zone) {
        return new XmageNativeStateRestoration.RequestedObject(
                "obj:" + zone + "-" + pid + "-" + index + "-" + name.replaceAll("[^A-Za-z]", ""),
                name, pid, pid, zone, false);
    }
}
