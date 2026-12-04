package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.game.Game;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Audit 2026-12-04: a lost player's {@code placement} was "players alive when the frame is
 * built plus one", so every loser of a game read the same place and an earlier loser's place
 * moved when a later player lost. The place is now frozen when the loss is first observed
 * ({@link XmageFullGameStateRedactor#recordLosses}).
 *
 * <p>Four players, actual cards: P1 Lightning Bolts P2 (7 to 4) and casts Flame Rift (4 damage
 * to each player), so P2 loses while P3 and P4 are still in (P2 is fourth); then P1 Lava
 * Spikes P3 (3 to 0), who loses with P1 and P4 still in (P3 is third). After the second loss
 * P2 still reads fourth.</p>
 */
class XmageFullGameLossPlacementTest {

    private static final String MOUNTAIN_LABEL = "Mountain — {T}: Add {R}.";

    private static void castAt(XmageActualCardCorpusTest.Started started, String tag,
            String card, String victim) {
        XmageActualCardCorpusTest.cast(started, tag, card);
        XmageActualCardCorpusTest.resolveAll(started, tag, MOUNTAIN_LABEL, (cls, step) -> {
            if (!"target".equals(cls)) {
                return false;
            }
            XmageActualCardCorpusTest.submit(started, tag + "-t",
                    XmageActualCardCorpusTest.playerTarget(started, victim));
            return true;
        });
    }

    private static JsonObject row(JsonObject view, int seat) {
        for (JsonElement element : view.getAsJsonArray("players")) {
            JsonObject row = element.getAsJsonObject();
            if (row.get("seat").getAsInt() == seat) {
                return row;
            }
        }
        throw new AssertionError("no player row for seat " + seat);
    }

    @Test
    void aLostPlayersPlaceIsFrozenWhenTheLossIsFirstSeen() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(new XmageNativeStateRestoration.RequestedObject(
                "obj:hand-P1-0-FlameRift", "Flame Rift", "P1", "P1",
                mage.constants.Zone.HAND, false));
        objects.add(new XmageNativeStateRestoration.RequestedObject(
                "obj:hand-P1-0-LightningBolt", "Lightning Bolt", "P1", "P1",
                mage.constants.Zone.HAND, false));
        objects.add(new XmageNativeStateRestoration.RequestedObject(
                "obj:hand-P1-1-LavaSpike", "Lava Spike", "P1", "P1",
                mage.constants.Zone.HAND, false));
        for (int index = 0; index < 4; index++) {
            objects.add(new XmageNativeStateRestoration.RequestedObject(
                    "obj:bf-P1-" + index + "-Mountain", "Mountain", "P1", "P1",
                    mage.constants.Zone.BATTLEFIELD, false));
        }
        XmageActualCardCorpusTest.Started started = XmageActualCardCorpusTest.start(
                "loss-place-4p", 4, objects, Map.of(), 0, 424242L, 7);
        Game game = started.session().restorationGame();

        castAt(started, "lp-bolt", "Lightning Bolt", "P2");
        assertEquals(4, started.seats().get("P2").getLife());
        XmageActualCardCorpusTest.cast(started, "lp-rift", "Flame Rift");
        XmageActualCardCorpusTest.resolveAll(started, "lp-rift", MOUNTAIN_LABEL,
                (cls, step) -> false);
        assertTrue(started.seats().get("P2").hasLost(), "P2 lost to Flame Rift");
        assertFalse(started.seats().get("P3").hasLost());

        castAt(started, "lp-spike", "Lava Spike", "P3");
        assertTrue(started.seats().get("P3").hasLost(), "P3 lost to Lava Spike");
        assertFalse(game.hasEnded(), "P1 and P4 are still in");

        JsonObject view = XmageFullGameStateRedactor.actorView(game, started.seats().get("P1"));
        // the view numbers seats from 0: P2 is seat 1, P3 seat 2
        JsonObject p2 = row(view, 1);
        JsonObject p3 = row(view, 2);
        assertEquals(4, p2.get("placement").getAsInt(), "P2 was first out: fourth, still");
        assertEquals(3, p3.get("placement").getAsInt(), "P3 was second out: third");
        assertEquals("life", p2.get("loss_reason").getAsString());
        assertEquals("life", p3.get("loss_reason").getAsString());
        assertFalse(row(view, 0).has("placement"), "a player still in has no place");
        assertFalse(row(view, 3).has("loss_reason"));
        XmageFullGameStateRedactor.forgetGame(game.getId().toString());
    }
}
