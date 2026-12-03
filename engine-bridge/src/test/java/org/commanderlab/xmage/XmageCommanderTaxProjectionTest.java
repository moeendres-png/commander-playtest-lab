package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.cards.Card;
import mage.game.Game;
import mage.watchers.common.CommanderPlaysCountState;
import mage.watchers.common.CommanderPlaysCountWatcher;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * The bridge publishes the commander tax (CR 903.8) per commander in
 * {@code commander_status[].commander_tax}. The value is read from the Rules Core's own
 * {@code Card.commanderCost}, never computed from the cast count in the bridge or the page.
 */
class XmageCommanderTaxProjectionTest {

    @Test
    void publishesTheEnginesTaxForEveryCommanderAndFollowsTheCastCount() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start(
                "commander-tax-projection", 2, "P1", List.of());
        Game game = s.session.restorationGame();

        // Fresh game: no cast from the command zone yet, so the engine adds no tax.
        for (JsonObject entry : commanderStatus(game, s)) {
            assertTrue(entry.has("commander_tax"), "commander_tax must be published");
            assertEquals(0, entry.get("commander_tax").getAsInt());
            assertEquals(0, entry.get("casts_from_command").getAsInt());
        }

        // Two earlier casts of P1's commander: the engine's own cost rule adds {4}.
        CommanderPlaysCountWatcher watcher =
                game.getState().getWatcher(CommanderPlaysCountWatcher.class);
        UUID p1Commander = game.getCommandersIds(
                s.seats.get("P1"), mage.constants.CommanderCardType.COMMANDER_OR_OATHBREAKER, false)
                .iterator().next();
        watcher.restoreStateForGameLoad(CommanderPlaysCountState.fromMap(Map.of(p1Commander, 2)), game);

        Card commander = game.getCard(p1Commander);
        assertEquals(4, XmageFullGameStateRedactor.engineCommanderTax(game, commander));

        boolean seen = false;
        for (JsonObject entry : commanderStatus(game, s)) {
            boolean isP1 = commander.getName().equals(entry.get("name").getAsString())
                    && entry.get("casts_from_command").getAsInt() == 2;
            if (isP1) {
                seen = true;
                assertEquals(4, entry.get("commander_tax").getAsInt());
            } else {
                assertEquals(0, entry.get("commander_tax").getAsInt());
            }
        }
        assertTrue(seen, "the commander with two casts must publish tax 4");
    }

    /**
     * Wrong-reason control: Liesa, Shroud of Dusk pays her tax in life, not mana. A bridge that
     * computed 2 x casts would publish 4; reading the engine's mana cost would publish 0.
     * Neither is true, so the value must stay unknown (null).
     */
    @Test
    void aTaxPaidInLifeStaysUnknownInsteadOfAFalseManaFigure() throws Exception {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start(
                "commander-tax-liesa", 2, "P1", List.of(
                        XmageMultiplayerScenario.obj("P1", "Liesa, Shroud of Dusk", 0, mage.constants.Zone.HAND)));
        Game game = s.session.restorationGame();
        Card liesa = game.getPlayer(s.seats.get("P1").getId()).getHand().getCards(game).stream()
                .filter(c -> c.getName().equals("Liesa, Shroud of Dusk")).findFirst().orElseThrow();
        CommanderPlaysCountWatcher watcher = game.getState().getWatcher(CommanderPlaysCountWatcher.class);
        java.lang.reflect.Field plays = CommanderPlaysCountWatcher.class.getDeclaredField("playsCount");
        plays.setAccessible(true);
        @SuppressWarnings("unchecked")
        Map<UUID, Integer> counts = (Map<UUID, Integer>) plays.get(watcher);
        counts.put(liesa.getMainCard().getId(), 2);

        assertEquals(null, XmageFullGameStateRedactor.engineCommanderTax(game, liesa));
    }

    @Test
    void probingTheTaxLeavesTheLiveSpellAbilityUntouched() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start(
                "commander-tax-isolation", 2, "P1", List.of());
        Game game = s.session.restorationGame();
        UUID id = game.getCommandersIds(
                s.seats.get("P1"), mage.constants.CommanderCardType.COMMANDER_OR_OATHBREAKER, false)
                .iterator().next();
        CommanderPlaysCountWatcher watcher = game.getState().getWatcher(CommanderPlaysCountWatcher.class);
        watcher.restoreStateForGameLoad(CommanderPlaysCountState.fromMap(Map.of(id, 3)), game);
        Card commander = game.getCard(id);
        int before = commander.getSpellAbility().getManaCostsToPay().manaValue();

        assertEquals(6, XmageFullGameStateRedactor.engineCommanderTax(game, commander));
        assertEquals(6, XmageFullGameStateRedactor.engineCommanderTax(game, commander), "repeatable");
        assertEquals(before, commander.getSpellAbility().getManaCostsToPay().manaValue());
    }

    @Test
    void taxStaysUnknownWithoutACommanderCard() {
        JsonObject entry = new JsonObject();
        XmageFullGameStateRedactor.addCommanderTax(entry, null, null);
        assertTrue(entry.has("commander_tax"));
        assertTrue(entry.get("commander_tax").isJsonNull());
        assertFalse(entry.get("commander_tax").isJsonPrimitive());
    }

    private static List<JsonObject> commanderStatus(Game game, XmageMultiplayerScenario s) {
        JsonObject view = XmageFullGameStateRedactor.actorView(game, s.seats.get("P1"));
        return view.getAsJsonArray("commander_status").asList().stream()
                .map(JsonElement::getAsJsonObject).toList();
    }
}
