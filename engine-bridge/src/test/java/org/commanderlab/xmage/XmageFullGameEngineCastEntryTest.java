package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.cards.Card;
import mage.choices.ChoiceImpl;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.commanderlab.xmage.XmageFullGameUnchoosableCostTest.Answers;
import static org.commanderlab.xmage.XmageFullGameUnchoosableCostTest.drive;
import static org.commanderlab.xmage.XmageFullGameUnchoosableCostTest.onBattlefield;
import static org.commanderlab.xmage.XmageFullGameUnchoosableCostTest.optionLabelled;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * The review findings R7-01 to R7-07 (#2569): a spell is cast through the engine's own
 * entry, a choice the engine marks as optional can be declined, a pick that depends on
 * the picks before it is checked again, and nobody is told what a hidden card is.
 *
 * <p>Real cards on the pinned engine, through the real decision lane.
 */
class XmageFullGameEngineCastEntryTest {

    private static final String KARADOR = "Karador, Ghost Chieftain";
    private static final String MEMNITE = "Memnite";
    private static final String ORNITHOPTER = "Ornithopter";
    private static final String BEARS = "Grizzly Bears";
    private static final List<String> TWO_DROPS =
            List.of("Goblin Piker", "Goblin Raider", "Ironclaw Orcs", "Borderland Marauder");

    /** Karador: "Once during each of your turns, you may cast a creature spell from your graveyard." */
    @Test
    void aOncePerTurnCastingPermissionIsUsedUp() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", KARADOR, 0, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P1", MEMNITE, 0, Zone.GRAVEYARD));
        objects.add(XmageMultiplayerScenario.obj("P1", ORNITHOPTER, 0, Zone.GRAVEYARD));
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-01-karador", 2, "P1", objects);
        Game game = s.session.restorationGame();

        JsonObject cast = cast(s, MEMNITE);
        assertNotNull(cast, "the permission is open: " + s.labels());
        assertNotNull(cast(s, ORNITHOPTER), "for either creature: " + s.labels());
        s.submit(cast);
        drive(s, new Answers());
        passUntilStackIsEmpty(s, game);

        assertNotNull(onBattlefield(game, MEMNITE), "the first creature was cast");
        assertEquals("P1", s.actor());
        assertNull(cast(s, ORNITHOPTER),
                "one creature per turn: the permission is used up. " + s.labels());
    }

    /** CR 117.3c and 117.4: after a spell is cast, everyone has to pass again. */
    @Test
    void afterAFreeSpellEveryPlayerReceivesPriorityAgain() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", MEMNITE, 0, Zone.HAND));
        objects.add(XmageMultiplayerScenario.obj("P3", "Pact of Negation", 0, Zone.HAND));
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-02-pact", 3, "P1", objects);
        Game game = s.session.restorationGame();

        s.submit(cast(s, MEMNITE));
        drive(s, new Answers());
        pass(s, "P1");
        pass(s, "P2");
        assertEquals("P3", s.actor());
        JsonObject pact = cast(s, "Pact of Negation");
        assertNotNull(pact, "P3 may counter Memnite for free: " + s.labels());
        s.submit(pact);
        drive(s, new Answers());
        assertEquals(2, game.getStack().size(), "the Pact is on the stack above Memnite");
        pass(s, "P3");

        assertEquals(2, game.getStack().size(), "nothing resolves before everyone passed again");
        assertEquals("P1", s.actor(), "P1 passed on Memnite, not on the Pact");
        pass(s, "P1");
        assertEquals("P2", s.actor());
        assertEquals(2, game.getStack().size());
    }

    /**
     * Protean Hulk: "any number of creature cards with total mana value 6 or less". Four
     * cards of mana value 2 are offered one by one legally, but not together.
     */
    @Test
    void aPickThatBreaksASharedLimitIsRefusedAndAskedAgain() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Protean Hulk", 0, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P1", "Slaughter Pact", 0, Zone.HAND));
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-03-hulk", 2, "P1", objects,
                Map.of("P1", TWO_DROPS));
        Game game = s.session.restorationGame();

        s.submit(cast(s, "Slaughter Pact"));
        while (!"priority".equals(s.decisionClass())) {
            s.submit(s.action("choose_targets", "Protean Hulk") != null
                    ? s.action("choose_targets", "Protean Hulk")
                    : s.session.legalActionsPayload().getAsJsonArray("actions").get(0).getAsJsonObject());
        }
        for (int i = 0; i < 12 && "priority".equals(s.decisionClass()); i++) {
            pass(s, s.actor());
        }
        List<String> picks = twoDrops(s);
        assertEquals(4, picks.size(), s.decisionClass() + ": " + s.labels());
        answer(s, picks);

        for (int i = 0; i < 5 && !"priority".equals(s.decisionClass()); i++) {
            assertTrue(twoDrops(s).isEmpty(), "nothing fits any more: " + s.labels());
            answer(s, List.of());
        }
        assertTrue(s.session.pendingDecisionPayload().get("failure").isJsonNull());
        assertEquals(3, game.getBattlefield().getAllActivePermanents().stream()
                .filter(permanent -> TWO_DROPS.contains(permanent.getName())).count(),
                "three of them have a total mana value of 6, four have 8");
    }

    /** The alternative-cost menu: "not required, cancelling will cancel the cast". */
    @Test
    void anOptionalChoiceCanBeDeclinedAndTheCastIsTakenBack() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Fireblast", 0, Zone.HAND));
        for (int i = 0; i < 6; i++) {
            objects.add(XmageMultiplayerScenario.obj("P1", "Mountain", i, Zone.BATTLEFIELD));
        }
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-05-fireblast", 2, "P1", objects);
        Game game = s.session.restorationGame();

        s.submit(cast(s, "Fireblast"));
        assertEquals("choice", s.decisionClass(), "the alternative cost is offered: " + s.labels());
        assertEquals(0, pending(s).get("minimum_selections").getAsInt());
        answer(s, List.of());

        assertTrue(s.session.pendingDecisionPayload().get("failure").isJsonNull(),
                "declining is no bridge failure: " + s.session.pendingDecisionPayload().get("failure"));
        assertEquals("priority", s.decisionClass());
        assertEquals("P1", s.actor());
        assertTrue(game.getStack().isEmpty());
        assertNotNull(cast(s, "Fireblast"), "the card is back in hand");
    }

    /** Vivien, Arkbow Ranger: "Distribute two +1/+1 counters among up to two target creatures you control." */
    @Test
    void anUpToDivisionMayChooseNoTarget() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Vivien, Arkbow Ranger", 0, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P1", BEARS, 0, Zone.BATTLEFIELD));
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-07-vivien", 2, "P1", objects);
        Game game = s.session.restorationGame();

        JsonObject plus = s.action("activate_ability", "istribute two");
        assertNotNull(plus, s.labels().toString());
        s.submit(plus);
        assertEquals("target_amount", s.decisionClass(), s.labels().toString());
        assertEquals(0, pending(s).get("minimum_selections").getAsInt());
        answer(s, List.of());

        assertTrue(s.session.pendingDecisionPayload().get("failure").isJsonNull());
        assertEquals("priority", s.decisionClass());
        assertEquals(1, game.getStack().size(), "the ability was activated without a target");
    }

    /** Whoever leaves the game has an empty library, but did not lose to it. */
    @Test
    void leavingTheGameIsNotReportedAsAnEmptyLibrary() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-04-leave", 3, "P1", List.of());
        Game game = s.session.restorationGame();
        Player leaver = s.seats.get("P2");
        leaver.lost(game);
        leaver.leave();
        assertEquals(0, leaver.getLibrary().size(), "precondition: leaving empties the library");
        assertEquals("effect_or_concede", lossReason(s, game, 1));

        Player decked = s.seats.get("P3");
        decked.getLibrary().clear();
        decked.getLibrary().drawFromTop(game);
        decked.lost(game);
        assertEquals("empty_library", lossReason(s, game, 2));
    }

    /** Abstract Performance: an opponent chooses between a face-down and a face-up pile. */
    @Test
    void aPileChoiceDoesNotNameAFaceDownCard() {
        List<String> top = List.of(MEMNITE, "Goblin Piker", BEARS, "Raging Goblin", ORNITHOPTER);
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Abstract Performance", 0, Zone.HAND));
        for (String name : top) {
            objects.add(XmageMultiplayerScenario.obj("P1", name, 0, Zone.GRAVEYARD));
        }
        for (int i = 0; i < 6; i++) {
            objects.add(XmageMultiplayerScenario.obj("P1", "Island", i, Zone.BATTLEFIELD));
        }
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-06-pile", 2, "P1", objects);
        Game game = s.session.restorationGame();
        List<Card> graveyard = new ArrayList<>(s.seats.get("P1").getGraveyard().getCards(game));
        for (int i = top.size() - 1; i >= 0; i--) {
            String name = top.get(i);
            graveyard.stream().filter(c -> name.equals(c.getName())).findFirst().orElseThrow()
                    .moveToZone(Zone.LIBRARY, null, game, true);
        }

        s.submit(cast(s, "Abstract Performance"));
        drive(s, new Answers().pay("Island"));
        assertFalse(game.getStack().isEmpty(), "the spell is on the stack");
        pass(s, "P1");
        pass(s, "P2");

        assertEquals("pile", s.decisionClass(), s.prompt());
        assertEquals("P2", s.actor());
        String options = pending(s).getAsJsonArray("legal_options").toString();
        assertFalse(options.contains(MEMNITE) || options.contains(BEARS), options);
        assertTrue(options.contains("face_down"), options);
        assertTrue(options.contains(ORNITHOPTER), "a face-up card stays named: " + options);
    }

    /** Barrin's Spite: two creatures of one controller. A pair that cannot be completed is taken back. */
    @Test
    void picksThatCannotBeCompletedTakeTheCastBack() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Barrin's Spite", 0, Zone.HAND));
        objects.add(XmageMultiplayerScenario.obj("P1", MEMNITE, 0, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P2", ORNITHOPTER, 0, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P2", BEARS, 0, Zone.BATTLEFIELD));
        for (int i = 0; i < 2; i++) {
            objects.add(XmageMultiplayerScenario.obj("P1", "Island", i, Zone.BATTLEFIELD));
            objects.add(XmageMultiplayerScenario.obj("P1", "Swamp", i, Zone.BATTLEFIELD));
        }
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-03-short", 2, "P1", objects);

        s.submit(cast(s, "Barrin's Spite"));
        assertEquals("target", s.decisionClass());
        List<String> mixed = new ArrayList<>(optionIds(s, MEMNITE));
        mixed.addAll(optionIds(s, ORNITHOPTER));
        answer(s, mixed);

        assertTakenBack(s, "Barrin's Spite");
        s.submit(cast(s, "Barrin's Spite"));
        List<String> pair = new ArrayList<>(optionIds(s, BEARS));
        pair.addAll(optionIds(s, ORNITHOPTER));
        answer(s, pair);
        assertEquals("mana_payment", s.decisionClass(), "a legal pair goes on: " + s.prompt());
    }

    /** Pulsemage Advocate: three cards of one graveyard. A graveyard with fewer is not offered. */
    @Test
    void picksOfSeveralGraveyardsAreAskedAgainWithinOne() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Pulsemage Advocate", 0, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P1", MEMNITE, 0, Zone.GRAVEYARD));
        for (String name : List.of("Goblin Piker", "Raging Goblin", "Goblin Guide")) {
            objects.add(XmageMultiplayerScenario.obj("P2", name, 0, Zone.GRAVEYARD));
        }
        for (String name : List.of(BEARS, ORNITHOPTER, "Mogg Fanatic")) {
            objects.add(XmageMultiplayerScenario.obj("P3", name, 0, Zone.GRAVEYARD));
        }
        for (String name : List.of("Air Elemental", "Hill Giant")) {
            objects.add(XmageMultiplayerScenario.obj("P4", name, 0, Zone.GRAVEYARD));
        }
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-03-three", 4, "P1", objects);

        s.submit(s.action("activate_ability", "Pulsemage Advocate"));
        assertEquals("target", s.decisionClass());
        assertEquals(List.of(), optionIds(s, "Hill Giant"), "two cards can never be three");
        answer(s, List.of(optionIds(s, "Goblin Piker").get(0), optionIds(s, BEARS).get(0),
                optionIds(s, ORNITHOPTER).get(0)));
        assertEquals("target", s.decisionClass(), "asked again: " + s.prompt());
        assertEquals(List.of(), optionIds(s, BEARS), "the first pick fixed the graveyard");
        List<String> rest = new ArrayList<>(optionIds(s, "Raging Goblin"));
        rest.addAll(optionIds(s, "Goblin Guide"));
        answer(s, rest);
        assertNoFailure(s);
        assertEquals("target", s.decisionClass(), "the creature card to return: " + s.prompt());
        answer(s, optionIds(s, MEMNITE));
        passUntilStackIsEmpty(s, s.session.restorationGame());

        assertNoFailure(s);
        assertTrue(s.seats.get("P1").getGraveyard().getCards(s.session.restorationGame()).isEmpty(),
                "Memnite came back");
    }

    /** Command Tower: the source is tapped for the mana, so its colour is not optional. */
    @Test
    void theColourOfManaIsNotOptional() {
        assertEquals(0, XmageFullGamePlayer.minimumFor(new ChoiceImpl(false)));
        assertEquals(1, XmageFullGamePlayer.minimumFor(new ChoiceImpl(true)));
        ChoiceImpl colour = new ChoiceImpl(false);
        colour.setManaColorChoice(true);
        assertEquals(1, XmageFullGamePlayer.minimumFor(colour));
    }

    /** Patron of the Akki with a spell on the stack: castable only by offering a Goblin. */
    @Test
    void aCastRefusedAfterAnAnswerReturnsPriority() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Patron of the Akki", 0, Zone.HAND));
        objects.add(XmageMultiplayerScenario.obj("P1", MEMNITE, 0, Zone.HAND));
        objects.add(XmageMultiplayerScenario.obj("P1", "Raging Goblin", 0, Zone.BATTLEFIELD));
        for (int i = 0; i < 6; i++) {
            objects.add(XmageMultiplayerScenario.obj("P1", "Mountain", i, Zone.BATTLEFIELD));
        }
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("cast-refused", 2, "P1", objects);
        s.submit(cast(s, MEMNITE));
        drive(s, new Answers());

        s.submit(cast(s, "Patron of the Akki"));
        assertEquals("choose_use", s.decisionClass(), s.prompt());
        s.submit(optionLabelled(s, "No"));
        assertTakenBack(s, "Patron of the Akki");
    }

    private static void assertNoFailure(XmageMultiplayerScenario s) {
        assertTrue(s.session.pendingDecisionPayload().get("failure").isJsonNull(),
                s.session.pendingDecisionPayload().get("failure").toString());
    }

    private static void assertTakenBack(XmageMultiplayerScenario s, String card) {
        assertNoFailure(s);
        assertEquals("priority", s.decisionClass());
        assertEquals("P1", s.actor());
        assertTrue(s.seats.get("P1").getHand().getCards(s.session.restorationGame()).stream()
                .anyMatch(c -> card.equals(c.getName())), card + " is back in hand");
    }

    /** CR 708.4: a spell cast face down is a nameless 2/2 to everyone else. */
    @Test
    void theEventLogDoesNotNameASpellCastFaceDown() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Battering Craghorn", 0, Zone.HAND));
        for (int i = 0; i < 3; i++) {
            objects.add(XmageMultiplayerScenario.obj("P1", "Mountain", i, Zone.BATTLEFIELD));
        }
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("r7-face-down-spell", 2, "P1", objects);
        Game game = s.session.restorationGame();

        JsonObject morph = cast(s, "Battering Craghorn using Morph");
        assertNotNull(morph, s.labels().toString());
        int before = s.session.eventLogPayload(0).getAsJsonArray("events").size();
        s.submit(morph);
        drive(s, new Answers().pay("Mountain"));
        assertEquals(1, game.getStack().size(), "the face-down spell is on the stack");
        passUntilStackIsEmpty(s, game);

        String log = s.session.eventLogPayload(before).toString();
        assertTrue(log.contains("SPELL_CAST"), log);
        assertFalse(log.contains("Craghorn"), log);
        assertNull(onBattlefield(game, "Battering Craghorn"), "it is face down on the battlefield");
        Permanent faceDown = game.getBattlefield().getAllActivePermanents().stream()
                .filter(permanent -> permanent.isFaceDown(game)).findFirst().orElse(null);
        assertNotNull(faceDown);
    }

    private static String lossReason(XmageMultiplayerScenario s, Game game, int seat) {
        JsonObject view = XmageFullGameStateRedactor.actorView(game, s.seats.get("P1"));
        return view.getAsJsonArray("players").get(seat).getAsJsonObject().get("loss_reason").getAsString();
    }

    private static JsonObject cast(XmageMultiplayerScenario s, String name) {
        return s.action("activate_ability", "Cast " + name);
    }

    private static JsonObject pending(XmageMultiplayerScenario s) {
        return s.session.pendingDecisionPayload().getAsJsonObject("decision");
    }

    private static void pass(XmageMultiplayerScenario s, String expected) {
        assertEquals("priority", s.decisionClass(), s.labels().toString());
        assertEquals(expected, s.actor());
        s.submit(s.action("pass_priority", ""));
    }

    private static void passUntilStackIsEmpty(XmageMultiplayerScenario s, Game game) {
        for (int i = 0; i < 10 && !game.getStack().isEmpty(); i++) {
            pass(s, s.actor());
        }
        assertTrue(game.getStack().isEmpty());
    }

    private static List<String> optionIds(XmageMultiplayerScenario s, String name) {
        List<String> ids = new ArrayList<>();
        for (JsonElement element : s.session.legalActionsPayload().getAsJsonArray("actions")) {
            JsonObject metadata = element.getAsJsonObject().getAsJsonObject("metadata");
            if (metadata.get("label").getAsString().contains(name)) {
                ids.add(metadata.get("option_id").getAsString());
            }
        }
        return ids;
    }

    private static List<String> twoDrops(XmageMultiplayerScenario s) {
        return TWO_DROPS.stream().flatMap(name -> optionIds(s, name).stream()).toList();
    }

    /** Answers the pending decision with exactly these options, none included. */
    private static void answer(XmageMultiplayerScenario s, List<String> selected) {
        JsonObject decision = pending(s);
        String decisionId = decision.get("decision_id").getAsString();
        JsonObject proposal = new JsonObject();
        proposal.addProperty("proposal_id", "r7-" + decision.get("decision_offset").getAsLong());
        proposal.addProperty("actor_id", decision.get("actor_id").getAsString());
        proposal.addProperty("action_type", selected.isEmpty() ? "structural_decision" : "choose_targets");
        if (!selected.isEmpty()) {
            proposal.addProperty("legal_action_id", decisionId + ":" + selected.get(0));
        }
        proposal.add("target_ids", new JsonArray());
        proposal.add("selected_modes", new JsonArray());
        JsonObject choices = new JsonObject();
        choices.addProperty("decision_id", decisionId);
        choices.addProperty("decision_offset", decision.get("decision_offset").getAsLong());
        JsonArray ids = new JsonArray();
        selected.forEach(ids::add);
        choices.add("selected_option_ids", ids);
        choices.add("ordering", new JsonArray());
        proposal.add("choices", choices);
        s.session.submitAction(proposal);
    }
}
