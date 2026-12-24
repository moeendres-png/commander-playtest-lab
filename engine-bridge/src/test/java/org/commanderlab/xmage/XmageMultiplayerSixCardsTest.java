package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.constants.PhaseStep;
import mage.constants.Zone;
import mage.counters.CounterType;
import mage.game.Game;
import mage.game.permanent.Permanent;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

/**
 * Cards of repin v19 on the full-game lane with four seats: the choices of Heirloom Epic, Venser
 * and Peace in Our Time reach the seat that has to make them. The engine offers every action; the
 * test only picks from the offers.
 */
class XmageMultiplayerSixCardsTest {

    private static final String EPIC = "Heirloom Epic";
    private static final String VENSER = "Venser, Visionary Traveler";
    private static final String PEACE = "Peace in Our Time";
    private static final String BEARS = "Grizzly Bears";

    @Test
    void heirloomEpicIsPaidByTappingFourCreatures() {
        XmageActualCardCorpusTest.Started started = startEpic(4);
        int hand = started.seats().get("P1").getHand().size();

        XmageActualCardCorpusTest.submit(started, "epic-activate",
                XmageActualCardCorpusTest.labelled(started, "Draw a card"));
        XmageActualCardCorpusTest.resolveAll(started, "epic", null, (cls, step) -> {
            assertEquals("P1", XmageActualCardCorpusTest.actorPid(started));
            if ("mana_payment".equals(cls)) {
                XmageActualCardCorpusTest.submit(started, "epic-pay-" + step,
                        XmageActualCardCorpusTest.labelled(started, "Tap creatures"));
            } else {
                XmageActualCardCorpusTest.chooseByExactName(started, "epic-tap-" + step, BEARS, 4);
            }
            return true;
        });

        assertEquals(hand + 1, started.seats().get("P1").getHand().size());
        Game game = started.session().restorationGame();
        for (Permanent creature : named(started, "P1", BEARS)) {
            assertTrue(creature.isTapped(), "each creature paid one mana");
        }
        assertTrue(named(started, "P1", EPIC).get(0).isTapped());
        assertTrue(game.getStack().isEmpty());
    }

    @Test
    void heirloomEpicIsNotOfferedWithThreeCreatures() {
        assertFalse(offered(startEpic(3), "Draw a card"), "three creatures can't pay {4}");
    }

    @Test
    void venserReturnsOnePermanentOfEachOpponent() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(object("P1", VENSER, 0, Zone.HAND));
        for (int index = 0; index < 4; index++) {
            objects.add(object("P1", "Island", index, Zone.BATTLEFIELD));
        }
        objects.add(object("P1", "Plains", 0, Zone.BATTLEFIELD));
        for (String opponent : List.of("P2", "P3", "P4")) {
            objects.add(object(opponent, BEARS, 0, Zone.BATTLEFIELD));
        }
        XmageActualCardCorpusTest.Started started =
                XmageActualCardCorpusTest.start("six-venser", 4, objects);
        XmageActualCardCorpusTest.cast(started, "venser-cast", VENSER);
        XmageActualCardCorpusTest.resolveAll(started, "venser-cast", null, (cls, step) ->
                "mana_payment".equals(cls) && XmageActualCardCorpusTest.payOneFromRestoredMana(
                        started, "venser-pay-" + step, List.of("Plains", "Island"),
                        Set.of("Plains \u2014 {T}: Add {W}.", "Island \u2014 {T}: Add {U}.")));
        passUntilPriorityOfP1(started, "venser-back");

        XmageActualCardCorpusTest.submit(started, "venser-minus",
                XmageActualCardCorpusTest.labelled(started, "For each opponent"));
        XmageActualCardCorpusTest.resolveAll(started, "venser", null, (cls, step) -> {
            assertEquals("P1", XmageActualCardCorpusTest.actorPid(started));
            XmageActualCardCorpusTest.chooseByExactName(started, "venser-target-" + step, BEARS, 1);
            return true;
        });

        assertEquals(2, named(started, "P1", VENSER).get(0)
                .getCounters(started.session().restorationGame()).getCount(CounterType.LOYALTY));
        for (String opponent : List.of("P2", "P3", "P4")) {
            assertEquals(0, named(started, opponent, BEARS).size(), opponent);
            assertEquals(1, started.seats().get(opponent).getHand()
                    .getCards(started.session().restorationGame()).stream()
                    .filter(card -> BEARS.equals(card.getName())).count(), "in the owner's hand");
        }
    }

    @Test
    void peaceInOurTimeAsksThePlayerWhoseCombatItIs() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(object("P1", PEACE, 0, Zone.BATTLEFIELD));
        XmageActualCardCorpusTest.Started started =
                XmageActualCardCorpusTest.start("six-peace", 4, objects);
        Game game = started.session().restorationGame();
        Set<String> asked = new TreeSet<>();
        for (int step = 0; step < 400 && game.getTurnNum() <= 3; step++) {
            String cls = XmageActualCardCorpusTest.decisionClass(started);
            String actor = XmageActualCardCorpusTest.actorPid(started);
            if ("priority".equals(cls)) {
                XmageActualCardCorpusTest.pass(started, "peace-" + step);
            } else if (game.getStep().getType() == PhaseStep.BEGIN_COMBAT) {
                assertEquals(started.seats().get(actor).getId(), game.getActivePlayerId());
                assertTrue(asked.add(actor), "asked once each turn");
                XmageActualCardCorpusTest.submit(started, "peace-draw-" + step,
                        XmageActualCardCorpusTest.labelled(started, "Yes"));
            } else if ("choose_object".equals(cls)
                    && game.getStep().getType() == PhaseStep.CLEANUP) {
                int count = started.session().pendingDecisionPayload().getAsJsonObject("decision")
                        .get("minimum_selections").getAsInt();
                XmageActualCardCorpusTest.chooseByExactName(
                        started, "peace-discard-" + step, "Mountain", count);
            } else {
                fail("unexpected decision " + cls + " of " + actor + ": "
                        + started.session().legalActionsPayload());
            }
        }
        assertEquals(3, asked.size(), "three turns, three different players: " + asked);
        assertEquals(3, named(started, "P1", PEACE).get(0)
                .getCounters(game).getCount(CounterType.PEACE));
    }

    private static XmageActualCardCorpusTest.Started startEpic(int creatures) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(object("P1", EPIC, 0, Zone.BATTLEFIELD));
        for (int index = 0; index < creatures; index++) {
            objects.add(object("P1", BEARS, index, Zone.BATTLEFIELD));
        }
        return XmageActualCardCorpusTest.start("six-epic-" + creatures, 4, objects);
    }

    private static void passUntilPriorityOfP1(
            XmageActualCardCorpusTest.Started started, String tag) {
        for (int step = 0; step < 8; step++) {
            assertEquals("priority", XmageActualCardCorpusTest.decisionClass(started));
            if ("P1".equals(XmageActualCardCorpusTest.actorPid(started))) {
                return;
            }
            XmageActualCardCorpusTest.pass(started, tag + "-" + step);
        }
        fail("[" + tag + "] bound breached");
    }

    private static List<Permanent> named(
            XmageActualCardCorpusTest.Started started, String pid, String name) {
        return started.session().restorationGame().getBattlefield()
                .getAllActivePermanents(started.seats().get(pid).getId()).stream()
                .filter(permanent -> name.equals(permanent.getName()))
                .toList();
    }

    private static boolean offered(XmageActualCardCorpusTest.Started started, String fragment) {
        for (JsonElement element : started.session().legalActionsPayload().getAsJsonArray("actions")) {
            JsonObject metadata = element.getAsJsonObject().getAsJsonObject("metadata");
            if (metadata.get("label").getAsString().contains(fragment)) {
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
