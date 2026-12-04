package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.constants.Zone;
import mage.game.Game;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class XmageTableOptionsAndLossProjectionTest {

    @Test
    void projectsRangeOfInfluenceAndLossReasonPlacement() throws Exception {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("table-opts-loss", 2, "P1", List.of(
                XmageMultiplayerScenario.obj("P1", "Forest", 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P2", "Island", 0, Zone.BATTLEFIELD)));
        Game game = s.session.restorationGame();
        Player p1 = s.seats.get("P1");
        Player p2 = s.seats.get("P2");

        JsonObject before = XmageFullGameStateRedactor.actorView(game, p1);
        assertEquals("ALL", before.get("range_of_influence").getAsString());
        for (JsonElement el : before.getAsJsonArray("players")) {
            assertTrue(el.getAsJsonObject().get("in_range").getAsBoolean());
        }

        p2.setLife(0, game, null);
        p2.lost(game);
        // a view built before the loss was recorded carries no placement, never a guess
        JsonObject unrecorded = XmageFullGameStateRedactor.actorView(game, p1);
        for (JsonElement el : unrecorded.getAsJsonArray("players")) {
            assertFalse(el.getAsJsonObject().has("placement"));
        }
        XmageFullGameStateRedactor.recordLosses(game);
        JsonObject after = XmageFullGameStateRedactor.actorView(game, p1);
        JsonObject p2Json = null;
        for (JsonElement el : after.getAsJsonArray("players")) {
            JsonObject obj = el.getAsJsonObject();
            if (!obj.get("is_actor").getAsBoolean()) {
                p2Json = obj;
            }
        }
        assertNotNull(p2Json);
        assertTrue(p2Json.get("has_lost").getAsBoolean());
        assertEquals("life", p2Json.get("loss_reason").getAsString());
        assertEquals(2, p2Json.get("placement").getAsInt());
    }
}
