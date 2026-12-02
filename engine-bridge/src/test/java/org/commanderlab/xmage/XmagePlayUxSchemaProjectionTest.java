package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.game.permanent.PermanentImpl;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.List;

import static org.commanderlab.xmage.XmageFullGameUnchoosableCostTest.onBattlefield;
import static org.junit.jupiter.api.Assertions.*;

class XmagePlayUxSchemaProjectionTest {

    @Test
    void projectsPlayUxFieldsWithoutLeakingFaceDownMana() throws Exception {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("play-ux-schema", 2, "P1", List.of(
                XmageMultiplayerScenario.obj("P1", "Elvish Mystic", 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P2", "Forest", 0, Zone.BATTLEFIELD)));
        Game game = s.session.restorationGame();
        Permanent mystic = onBattlefield(game, "Elvish Mystic");
        Field controlled = PermanentImpl.class.getDeclaredField("controlledFromStartOfControllerTurn");
        controlled.setAccessible(true);
        controlled.setBoolean(mystic, false);

        JsonObject view = XmageFullGameStateRedactor.actorView(game, s.seats.get("P1"));
        JsonObject mysticJson = permanent(view, "Elvish Mystic");
        JsonObject forestJson = permanent(view, "Forest");

        assertTrue(mysticJson.get("summoning_sick").getAsBoolean());
        assertFalse(mysticJson.get("is_token").getAsBoolean());
        assertFalse(mysticJson.get("phased_out").getAsBoolean());
        assertEquals(mysticJson.get("owner_seat").getAsInt(), mysticJson.get("controller_seat").getAsInt());
        assertTrue(mysticJson.get("attachments").isJsonArray());
        assertTrue(mysticJson.get("producible_mana_colors").getAsJsonArray().toString().contains("G"));
        assertTrue(forestJson.get("producible_mana_colors").getAsJsonArray().toString().contains("G"));

        ((PermanentImpl) mystic).setFaceDown(true, game);
        JsonObject faceDownJson = permanent(
                XmageFullGameStateRedactor.actorView(game, s.seats.get("P2")),
                "Elvish Mystic"
        );
        assertEquals(0, faceDownJson.get("producible_mana_colors").getAsJsonArray().size());
    }

    private static JsonObject permanent(JsonObject view, String name) {
        for (JsonElement p : view.getAsJsonArray("players")) {
            for (JsonElement perm : p.getAsJsonObject().getAsJsonArray("battlefield")) {
                JsonObject obj = perm.getAsJsonObject();
                if (name.equals(obj.get("name").getAsString())) {
                    return obj;
                }
            }
        }
        throw new AssertionError("missing permanent " + name);
    }
}
