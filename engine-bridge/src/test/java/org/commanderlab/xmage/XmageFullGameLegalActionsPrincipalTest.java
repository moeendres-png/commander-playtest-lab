package org.commanderlab.xmage;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mage.cards.Card;
import mage.game.Game;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * #662 SLOT-06 R4 (AF05 production-lane component): principal scoping of
 * {@code get_legal_actions} on the full-game lane.
 *
 * <ul>
 *   <li>A read bound to a principal other than the pending actor is refused with
 *       {@code WRONG_ACTOR} and carries no part of the decision.</li>
 *   <li>The frame served to the pending actor names no hidden object of anyone
 *       else: no card in another player's hand and no library card of any player
 *       appears by engine id, across pregame and priority frames.</li>
 *   <li>That frame, the decision read and the concede offer carry neither the Rules
 *       seed nor another player's own id.</li>
 * </ul>
 */
class XmageFullGameLegalActionsPrincipalTest {

    /** Orchestrator fields: the Rules seed, its stream position and raw engine error text. */
    private static final List<String> ORCHESTRATOR_KEYS = List.of(
            "seed", "explicit_seed", "rules_seed", "rules_seed_binding", "rules_random_calls",
            "engine_error_diagnostics", "engine_game_id");

    @Test
    void anotherPrincipalIsRefusedAndTheActorsFrameHidesOthersCards() {
        XmageFullGameSession session = XmageFullGameCancelRewindTest.started("issue662-principal", 6670L);
        Game game = session.restorationGame();
        int checked = 0;
        for (int step = 0; step < 30; step++) {
            JsonObject frame = session.legalActionsPayload();
            String actor = frame.get("actor_id").getAsString();
            String other = game.getPlayers().keySet().stream()
                    .map(UUID::toString).filter(id -> !id.equals(actor)).findFirst().orElseThrow();

            JsonObject foreign = new JsonObject();
            foreign.addProperty("actor_id", other);
            XmageFullGameDecisionController.DecisionException refused = assertThrows(
                    XmageFullGameDecisionController.DecisionException.class,
                    () -> session.legalActionsPayload(foreign));
            assertTrue(refused.getMessage().startsWith("WRONG_ACTOR"), refused.getMessage());

            JsonObject own = new JsonObject();
            own.addProperty("actor_id", actor);
            String text = session.legalActionsPayload(own).toString();
            for (String hidden : hiddenFrom(game, UUID.fromString(actor))) {
                assertFalse(text.contains(hidden), "the actor's frame names another player's hidden card " + hidden);
            }
            JsonObject offer = session.concedeOfferPayload(actor);
            assertTrue(offer.get("concede_available").getAsBoolean());
            JsonObject decision = session.actingPrincipalDecisionPayload();
            assertTrue(decision.get("decision").isJsonObject());
            Set<String> othersIds = new HashSet<>();
            game.getPlayers().keySet().stream().map(UUID::toString)
                    .filter(id -> !id.equals(actor)).forEach(othersIds::add);
            for (JsonObject answer : List.of(JsonParser.parseString(text).getAsJsonObject(), offer, decision)) {
                String wire = answer.toString();
                for (String key : ORCHESTRATOR_KEYS) {
                    assertFalse(wire.contains('"' + key + '"'), "a principal's answer carries " + key);
                }
                String outcomes = answer.get("outcomes").toString();
                assertTrue(outcomes.contains(actor), "the actor knows its own id");
                for (String id : othersIds) {
                    assertFalse(outcomes.contains(id), "a principal's answer names another player's id");
                }
            }
            checked++;
            // Declared test pilot: pass priority; any other frame takes its first option.
            JsonObject answer = "priority".equals(frame.get("decision_class").getAsString())
                    ? XmageFullGameCancelRewindTest.find(frame, "pass_priority", null)
                    : frame.getAsJsonArray("actions").get(0).getAsJsonObject();
            session.submitAction(XmageFullGameCancelRewindTest.proposal(frame, answer));
        }
        assertEquals(30, checked);
    }

    @Test
    void aFailedGameNamesTheFailureCodeButNoEngineTextToAPrincipal() throws Exception {
        XmageFullGameSession session = XmageFullGameCancelRewindTest.started("issue2622-failure", 6671L);
        String actor = session.legalActionsPayload().get("actor_id").getAsString();
        Field field = XmageFullGameSession.class.getDeclaredField("controller");
        field.setAccessible(true);
        XmageFullGameDecisionController controller = (XmageFullGameDecisionController) field.get(session);
        controller.failClosed("XMAGE_FULL_GAME_FAILED", "Swords to Plowshares was in the library");
        // The failed engine thread leaves no decision behind; here it is still parked on one.
        Field pending = XmageFullGameDecisionController.class.getDeclaredField("pendingRequest");
        pending.setAccessible(true);
        pending.set(controller, null);

        XmageFullGameDecisionController.DecisionException refused = assertThrows(
                XmageFullGameDecisionController.DecisionException.class, session::legalActionsPayload);
        assertEquals("XMAGE_FULL_GAME_FAILED", refused.getMessage());
        assertEquals("{\"type\":\"engine_failure\"}",
                session.concedeOfferPayload(actor).get("failure").toString());
        assertTrue(session.pendingDecisionPayload().get("failure").toString()
                .contains("Swords to Plowshares"), "the orchestrator keeps the engine's text");
    }

    /** Engine ids of every card the actor may not see: other hands, every library. */
    private static Set<String> hiddenFrom(Game game, UUID actor) {
        Set<String> hidden = new HashSet<>();
        for (Player player : game.getPlayers().values()) {
            if (!player.getId().equals(actor)) {
                for (Card card : player.getHand().getCards(game)) {
                    hidden.add(card.getId().toString());
                }
            }
            for (Card card : player.getLibrary().getCards(game)) {
                hidden.add(card.getId().toString());
            }
        }
        return hidden;
    }
}
