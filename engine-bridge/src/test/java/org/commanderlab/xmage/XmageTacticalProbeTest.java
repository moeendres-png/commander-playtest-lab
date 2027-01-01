package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.constants.Zone;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** #2680: a combat played on a copy says what XMage makes of it, and nothing the seat may not know. */
class XmageTacticalProbeTest {

    private static final String GOBLIN = "Raging Goblin";
    private static final String GUIDE = "Goblin Guide";
    private static final String BEARS = "Grizzly Bears";

    @AfterEach
    void clearOption() {
        System.clearProperty(XmageTacticalProbe.ENABLED_PROPERTY);
    }

    private static XmageMultiplayerScenario game(String tag, String attacker, List<String> librariesOf) {
        return game(tag, attacker, librariesOf, "Mountain", List.of());
    }

    private static XmageMultiplayerScenario game(String tag, String attacker, List<String> librariesOf,
            String handCard, List<XmageNativeStateRestoration.RequestedObject> more) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>(List.of(
                XmageMultiplayerScenario.obj("P1", attacker, 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P2", BEARS, 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P2", handCard, 0, Zone.HAND),
                XmageMultiplayerScenario.obj("P3", handCard, 0, Zone.HAND)));
        objects.addAll(more);
        Map<String, List<String>> libraries = new HashMap<>();
        if (!librariesOf.isEmpty()) {
            // P1 is the seat that asks: its own hand is drawn from its library and stays the same.
            for (String pid : List.of("P2", "P3")) {
                libraries.put(pid, librariesOf);
            }
        }
        return XmageMultiplayerScenario.start(tag, 3, "P1", objects, libraries);
    }

    /** Passes priority until the first frame of the class; attacks P2 on the way. */
    private static JsonObject until(XmageMultiplayerScenario s, String decisionClass) {
        for (int step = 0; step < 60; step++) {
            JsonObject pending = s.session.pendingDecisionPayload().getAsJsonObject("decision");
            String asked = pending.get("decision_class").getAsString();
            if (decisionClass.equals(asked)) {
                return pending;
            }
            JsonArray options = pending.getAsJsonArray("legal_options");
            String chosen = ("declare_attacker".equals(asked)
                    ? attackOn(pending, s, "P2")
                    : passOption(options))
                    .get("option_id").getAsString();
            JsonObject response = new JsonObject();
            response.addProperty("decision_id", pending.get("decision_id").getAsString());
            response.addProperty("actor_id", pending.get("actor_id").getAsString());
            JsonArray selected = new JsonArray();
            selected.add(chosen);
            response.add("selected_option_ids", selected);
            response.add("ordering", new JsonArray());
            s.session.submit(response);
        }
        throw new AssertionError("no " + decisionClass + " frame");
    }

    private static JsonObject passOption(JsonArray options) {
        for (JsonElement element : options) {
            if ("pass_priority".equals(element.getAsJsonObject().get("option_type").getAsString())) {
                return element.getAsJsonObject();
            }
        }
        throw new AssertionError("no pass option: " + options);
    }

    private static JsonObject attackOn(JsonObject pending, XmageMultiplayerScenario s, String pid) {
        String defender = s.seats.get(pid).getId().toString();
        for (JsonElement element : pending.getAsJsonArray("legal_options")) {
            JsonObject metadata = element.getAsJsonObject().getAsJsonObject("metadata");
            if (metadata.has("defender_id") && defender.equals(metadata.get("defender_id").getAsString())) {
                return element.getAsJsonObject();
            }
        }
        throw new AssertionError("no attack on " + pid);
    }

    private static JsonObject request(JsonObject pending, String creature, String... targets) {
        JsonObject declaration = new JsonObject();
        if (creature != null) {
            JsonArray ids = new JsonArray();
            for (String target : targets) {
                ids.add(target);
            }
            declaration.add(creature, ids);
        }
        JsonObject request = new JsonObject();
        request.addProperty("decision_id", pending.get("decision_id").getAsString());
        request.add("declaration", declaration);
        return request;
    }

    private static JsonObject attack(XmageMultiplayerScenario s, JsonObject pending) {
        JsonObject metadata = attackOn(pending, s, "P2").getAsJsonObject("metadata");
        return request(pending, metadata.get("object_id").getAsString(), metadata.get("defender_id").getAsString());
    }

    private static JsonObject seat(JsonObject payload, int seat) {
        for (JsonElement element : payload.getAsJsonObject("actor_view").getAsJsonArray("players")) {
            if (element.getAsJsonObject().get("seat").getAsInt() == seat) {
                return element.getAsJsonObject();
            }
        }
        throw new AssertionError("no seat " + seat);
    }

    /** Answers block frames of a copy with no block, as a caller could. */
    private static JsonObject answerNoBlocks(XmageFullGameSession session, JsonObject payload) {
        while (!payload.get("decision").isJsonNull()) {
            JsonObject asked = payload.getAsJsonObject("decision");
            assertEquals("declare_blocker", asked.get("decision_class").getAsString());
            JsonObject response = new JsonObject();
            response.addProperty("decision_id", asked.get("decision_id").getAsString());
            response.addProperty("actor_id", asked.get("actor_id").getAsString());
            response.add("selected_option_ids", new JsonArray());
            response.add("ordering", new JsonArray());
            JsonObject step = new JsonObject();
            step.addProperty("probe_id", payload.get("probe_id").getAsString());
            step.add("response", response);
            payload = session.stepTacticalProbe(step);
        }
        return payload;
    }

    @Test
    void aBlockIsPlayedOutOnTheCopyAndTheLiveGameStaysUntouched() {
        XmageMultiplayerScenario s = game("probe-block", GOBLIN, List.of());
        JsonObject pending = until(s, "declare_blocker");
        JsonObject metadata = pending.getAsJsonArray("legal_options").get(0)
                .getAsJsonObject().getAsJsonObject("metadata");
        String digest = s.session.semanticStateDigest();

        JsonObject blocked = s.session.startTacticalProbe(request(pending,
                metadata.get("blocker_id").getAsString(), metadata.get("attacker_id").getAsString()));
        JsonObject open = s.session.startTacticalProbe(request(pending, null));

        assertEquals("OK", blocked.get("probe_status").getAsString(), blocked.toString());
        assertEquals(40, seat(blocked, 1).get("life").getAsInt());
        assertEquals(1, seat(blocked, 0).get("graveyard_count").getAsInt(), "the blocked 1/1 died");
        assertEquals(39, seat(open, 1).get("life").getAsInt(), "unblocked it deals one damage");
        assertEquals(0, seat(open, 0).get("graveyard_count").getAsInt());

        assertEquals(digest, s.session.semanticStateDigest());
        assertEquals(pending, s.session.pendingDecisionPayload().getAsJsonObject("decision"));
    }

    @Test
    void anAttackAsksTheCallerForTheBlocksOfTheDefender() {
        XmageMultiplayerScenario s = game("probe-attack", GOBLIN, List.of());
        JsonObject pending = until(s, "declare_attacker");
        JsonObject first = s.session.startTacticalProbe(attack(s, pending));
        assertEquals("RUNNING", first.get("probe_status").getAsString());
        assertTrue(first.get("actor_view").isJsonNull());
        assertEquals(1, first.getAsJsonObject("decision").get("seat").getAsInt());
        JsonObject done = answerNoBlocks(s.session, first);
        assertEquals("OK", done.get("probe_status").getAsString());
        assertEquals(39, seat(done, 1).get("life").getAsInt());
        assertEquals(1, s.session.restorationGame().getTurnNum());
        assertEquals(40, s.seats.get("P2").getLife());
    }

    /**
     * Goblin Guide reveals the top card of the defender's library and puts a land into its hand.
     * On real cards the answer would tell the attacker which card that is.
     */
    @Test
    void theAnswerDoesNotDependOnCardsTheSeatMayNotSee() {
        List<String> answers = new ArrayList<>();
        for (List<String> library : List.of(copies("Mountain"), copies("Dragon's Approach"))) {
            String hand = library.get(0);
            XmageMultiplayerScenario s = game("probe-hidden", GUIDE, library, hand, List.of());
            JsonObject pending = until(s, "declare_attacker");
            JsonObject frame = s.session.startTacticalProbe(attack(s, pending));
            String asked = frame.toString();
            JsonObject done = answerNoBlocks(s.session, frame);
            assertEquals("OK", done.get("probe_status").getAsString(), done.toString());
            assertEquals(s.seats.get("P2").getHand().size(), seat(done, 1).get("hand_count").getAsInt(),
                    "the revealed card is a blank, never the land that is really there");
            answers.add(withoutIds(asked + done));
        }
        assertFalse(answers.get(0).contains("Dragon's Approach"));
        assertEquals(answers.get(0), answers.get(1));
    }

    @Test
    void aFaceDownObjectTheSeatMayNotLookAtEndsTheProbe() {
        XmageMultiplayerScenario s = game("probe-face-down", GOBLIN, List.of());
        JsonObject pending = until(s, "declare_attacker");
        s.session.restorationGame().getBattlefield().getAllActivePermanents(s.seats.get("P2").getId())
                .stream().filter(permanent -> BEARS.equals(permanent.getName()))
                .forEach(permanent -> permanent.setFaceDown(true, s.session.restorationGame()));
        JsonObject answer = s.session.startTacticalProbe(attack(s, pending));
        assertEquals("HIDDEN_INFO_BOUNDARY", answer.get("probe_status").getAsString());
        assertTrue(answer.get("actor_view").isJsonNull());
        assertTrue(answer.get("decision").isJsonNull());
    }

    @Test
    void aDeclarationTheEngineDoesNotOfferIsNamedNotRepaired() {
        XmageMultiplayerScenario s = game("probe-not-offered", GOBLIN, List.of());
        JsonObject pending = until(s, "declare_blocker");
        JsonObject metadata = pending.getAsJsonArray("legal_options").get(0)
                .getAsJsonObject().getAsJsonObject("metadata");
        JsonObject answer = s.session.startTacticalProbe(request(pending,
                metadata.get("blocker_id").getAsString(), "00000000-0000-0000-0000-000000000000"));
        assertEquals("DECLARATION_NOT_OFFERED", answer.get("probe_status").getAsString());
    }

    @Test
    void withoutADeclarationTheCallerIsAskedForIt() {
        XmageMultiplayerScenario s = game("probe-asked", GOBLIN, List.of());
        JsonObject pending = until(s, "declare_blocker");
        JsonObject request = request(pending, null);
        request.add("declaration", com.google.gson.JsonNull.INSTANCE);
        JsonObject first = s.session.startTacticalProbe(request);
        JsonObject asked = first.getAsJsonObject("decision");
        assertEquals(pending.get("actor_id"), asked.get("actor_id"));
        assertEquals(pending.getAsJsonArray("legal_options").size(), asked.getAsJsonArray("legal_options").size());
        JsonObject done = answerNoBlocks(s.session, first);
        assertEquals("OK", done.get("probe_status").getAsString());
        assertEquals(39, seat(done, 1).get("life").getAsInt());
    }

    private static JsonObject option(JsonObject asked, String text) {
        for (JsonElement element : asked.getAsJsonArray("legal_options")) {
            if (element.getAsJsonObject().get("label").getAsString().contains(text)) {
                return element.getAsJsonObject();
            }
        }
        throw new AssertionError("no option " + text + ": " + asked.get("legal_options"));
    }

    /** Casts {@code spell} at {@code target} in the copy, pays for it, then passes. */
    private static JsonObject castInCopy(XmageFullGameSession session, JsonObject pending, String spell,
            String target) {
        JsonObject start = new JsonObject();
        start.addProperty("decision_id", pending.get("decision_id").getAsString());
        start.add("declaration", com.google.gson.JsonNull.INSTANCE);
        JsonObject payload = session.startTacticalProbe(start);
        boolean cast = false;
        while (!payload.get("decision").isJsonNull()) {
            JsonObject asked = payload.getAsJsonObject("decision");
            String text = switch (asked.get("decision_class").getAsString()) {
                case "priority" -> cast || spell == null ? "Pass priority" : spell;
                case "target" -> target;
                case "choose_object" -> "Unknown card";
                case "mana_payment" -> asked.get("legal_options").toString().contains("mana_pool")
                        ? "from pool" : "Add {";
                default -> throw new AssertionError("unexpected frame: " + asked);
            };
            cast = true;
            JsonArray selected = new JsonArray();
            selected.add(option(asked, text).get("option_id").getAsString());
            JsonObject response = new JsonObject();
            response.addProperty("decision_id", asked.get("decision_id").getAsString());
            response.addProperty("actor_id", asked.get("actor_id").getAsString());
            response.add("selected_option_ids", selected);
            response.add("ordering", new JsonArray());
            JsonObject step = new JsonObject();
            step.addProperty("probe_id", payload.get("probe_id").getAsString());
            step.add("response", response);
            payload = session.stepTacticalProbe(step);
        }
        return payload;
    }

    private static XmageMultiplayerScenario spellGame(String tag, String spell, String land, String handCard) {
        return game(tag, GOBLIN, List.of(), handCard, List.of(
                XmageMultiplayerScenario.obj("P1", spell, 0, Zone.HAND),
                XmageMultiplayerScenario.obj("P1", land, 0, Zone.BATTLEFIELD)));
    }

    @Test
    void aSpellIsPlayedOutOnTheCopyAndTheLiveGameStaysUntouched() {
        XmageMultiplayerScenario s = spellGame("probe-spell", "Lightning Bolt", "Mountain", "Mountain");
        JsonObject pending = s.session.pendingDecisionPayload().getAsJsonObject("decision");
        assertEquals("priority", pending.get("decision_class").getAsString());
        String digest = s.session.semanticStateDigest();

        JsonObject cast = castInCopy(s.session, pending, "Lightning Bolt", BEARS);
        JsonObject passed = castInCopy(s.session, pending, null, null);

        assertEquals("OK", cast.get("probe_status").getAsString(), cast.toString());
        assertEquals(1, seat(cast, 1).get("graveyard_count").getAsInt(), "the bolted 2/2 died");
        assertEquals("OK", passed.get("probe_status").getAsString(), passed.toString());
        assertEquals(0, seat(passed, 1).get("graveyard_count").getAsInt());
        assertEquals(digest, s.session.semanticStateDigest());
        assertEquals(pending, s.session.pendingDecisionPayload().getAsJsonObject("decision"));
    }

    /** Duress shows the caster the opponent's hand: in the copy that hand is blank. */
    @Test
    void aSpellThatRevealsAHandShowsOnlyBlanks() {
        List<String> answers = new ArrayList<>();
        for (String hand : List.of("Mountain", "Lightning Bolt")) {
            XmageMultiplayerScenario s = spellGame("probe-duress", "Duress", "Swamp", hand);
            JsonObject pending = s.session.pendingDecisionPayload().getAsJsonObject("decision");
            JsonObject done = castInCopy(s.session, pending, "Duress", "Seat 2");
            assertEquals("OK", done.get("probe_status").getAsString(), done.toString());
            answers.add(withoutIds(done.toString()));
        }
        assertEquals(answers.get(0), answers.get(1));
    }

    @Test
    void onlyThePendingDeclarationCanBeProbed() {
        XmageMultiplayerScenario s = game("probe-priority", GOBLIN, List.of());
        JsonObject priority = s.session.pendingDecisionPayload().getAsJsonObject("decision");
        assertEquals("priority", priority.get("decision_class").getAsString());
        assertThrows(XmageFullGameDecisionController.DecisionException.class,
                () -> s.session.startTacticalProbe(request(priority, null)),
                "a priority window takes no declaration");
        until(s, "declare_attacker");
        assertThrows(XmageFullGameDecisionController.DecisionException.class,
                () -> s.session.startTacticalProbe(request(priority, null)), "a stale decision id");
    }

    @Test
    void theRecordsOfTheLiveGameAreNotThoseOfTheCopy() {
        XmageMultiplayerScenario s = game("probe-records", GOBLIN, List.of());
        mage.game.Game live = s.session.restorationGame();
        mage.game.Game copy = live.createSimulationForAI();
        copy.setCustomData(new XmageFullGameStateRedactor.ProbeScope("probe:test"));
        mage.players.Player viewer = s.seats.get("P1");
        XmageFullGameStateRedactor.beginZoneFullLook(viewer, viewer, live, viewer.getLibrary().getCardList());
        try {
            XmageFullGameStateRedactor.endZoneFullLook(viewer, viewer, copy);
            assertEquals(viewer.getLibrary().size(), granted(live, viewer), "the live look stays open");
            XmageFullGameStateRedactor.recordLosses(copy);
            XmageFullGameStateRedactor.forgetGame("probe:test");
            assertEquals(viewer.getLibrary().size(), granted(live, viewer));
        } finally {
            XmageFullGameStateRedactor.endZoneFullLook(viewer, viewer, live);
        }
        assertEquals(0, granted(live, viewer));
        assertNotEquals(XmageFullGameStateRedactor.gameKey(live), XmageFullGameStateRedactor.gameKey(copy));
    }

    @Test
    void withoutTheLaunchOptionTheMessageIsUnknown() {
        String message = "{\"request_id\":\"1\",\"protocol_version\":\"" + XmageProvider.PROTOCOL_VERSION
                + "\",\"message_type\":\"start_tactical_probe\",\"payload\":{}}";
        assertTrue(new XmageFullGameJsonlBridge().handle(message).toString().contains("unsupported_message"));
        System.setProperty(XmageTacticalProbe.ENABLED_PROPERTY, "true");
        assertTrue(new XmageFullGameJsonlBridge().handle(message).toString().contains("tactical_probe_refused"));
    }

    private static int granted(mage.game.Game game, mage.players.Player viewer) {
        for (JsonElement element : XmageFullGameStateRedactor.actorView(game, viewer).getAsJsonArray("players")) {
            if (element.getAsJsonObject().get("is_actor").getAsBoolean()) {
                return element.getAsJsonObject().getAsJsonArray("granted_library").size();
            }
        }
        return -1;
    }

    private static List<String> copies(String name) {
        return java.util.Collections.nCopies(90, name);
    }

    /** Ids differ from game to game; the same id twice stays visible. */
    private static String withoutIds(String text) {
        Matcher matcher = Pattern.compile("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{64}|probe-\\d+")
                .matcher(text);
        Map<String, String> names = new HashMap<>();
        StringBuilder out = new StringBuilder();
        while (matcher.find()) {
            matcher.appendReplacement(out, names.computeIfAbsent(matcher.group(), id -> "id#" + names.size()));
        }
        return matcher.appendTail(out).toString();
    }
}
