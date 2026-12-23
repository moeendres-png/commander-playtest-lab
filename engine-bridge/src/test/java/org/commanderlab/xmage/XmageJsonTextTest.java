package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import mage.game.Game;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;

/** {@link XmageJsonText} must give Gson's own text, or every state hash and frame changes. */
class XmageJsonTextTest {

    @Test
    void everyCharacterIsWrittenAsGsonWritesIt() {
        StringBuilder all = new StringBuilder();
        for (int c = 0; c <= Character.MAX_VALUE; c++) {
            all.append((char) c);
            JsonPrimitive one = new JsonPrimitive(String.valueOf((char) c));
            assertEquals(one.toString(), XmageJsonText.of(one), "U+" + Integer.toHexString(c));
        }
        JsonObject key = new JsonObject();
        key.addProperty(all.toString(), all.toString());
        assertEquals(key.toString(), XmageJsonText.of(key));
    }

    @Test
    void everyKindOfValueIsWrittenAsGsonWritesIt() {
        JsonArray values = new JsonArray();
        values.add(JsonNull.INSTANCE);
        values.add(true);
        values.add(false);
        for (Number number : new Number[]{0, -1, Integer.MIN_VALUE, Long.MAX_VALUE, 1.0, -0.0, 1e300,
                1.5f, new BigDecimal("1E+3"), Double.NaN, Double.NEGATIVE_INFINITY}) {
            values.add(number);
        }
        values.add("");
        values.add(new JsonArray());
        values.add(new JsonObject());
        JsonObject nested = new JsonObject();
        nested.add("null", JsonNull.INSTANCE);
        nested.add("", values.deepCopy());
        nested.addProperty("z", 1);
        nested.addProperty("a", "Lim-D\u00fbl \"x\" \\ {T}: Add {G}.");
        values.add(nested);
        assertEquals(values.toString(), XmageJsonText.of(values));
        assertEquals(nested.toString(), XmageJsonText.of(nested));
    }

    @Test
    void theViewsOfAGameAreWrittenAsGsonWritesThem() {
        Game game = XmageActualCardCorpusTest.start("json-text", 4, List.of(
                new XmageNativeStateRestoration.RequestedObject("obj:bears", "Grizzly Bears", "P1", "P1",
                        mage.constants.Zone.BATTLEFIELD, false))).session().restorationGame();
        for (Player player : game.getPlayers().values()) {
            JsonObject view = XmageFullGameStateRedactor.actorView(game, player);
            assertEquals(view.toString(), XmageJsonText.of(view));
        }
    }
}
