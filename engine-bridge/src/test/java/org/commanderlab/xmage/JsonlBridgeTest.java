package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

import java.util.List;
import static org.junit.jupiter.api.Assertions.*;

class JsonlBridgeTest {

    private final JsonlBridge bridge = new JsonlBridge();

    private static String request(
            String requestId,
            String method
    ) {
        return """
                {
                  "protocol_version": "2.0.0",
                  "request_id": "%s",
                  "engine": "xmage",
                  "message_type": "%s",
                  "payload": {},
                  "method": "%s",
                  "params": {}
                }
                """.formatted(
                requestId,
                method,
                method
        );
    }

    @Test
    void startEngineLoadsRealXmageRuntime() {
        JsonlBridge.Result result =
                bridge.handle(request("r1", "start_engine"));

        JsonObject response =
                JsonParser.parseString(result.json())
                        .getAsJsonObject();

        assertTrue(response.get("success").getAsBoolean());
        assertFalse(result.shutdown());
        assertEquals(
                "xmage",
                response.getAsJsonObject("payload")
                        .get("engine")
                        .getAsString()
        );
    }

    @Test
    void providerVersionIdentifiesPinnedXmage() {
        JsonlBridge.Result result =
                bridge.handle(
                        request("r2", "get_provider_version")
                );

        JsonObject payload =
                JsonParser.parseString(result.json())
                        .getAsJsonObject()
                        .getAsJsonObject("payload");

        assertEquals("xmage", payload.get("engine").getAsString());
        assertEquals(
                "1.4.63",
                payload.get("engine_version").getAsString()
        );
        assertEquals(
                "dd51327e3caba10e15933c2133d4272113073a39",
                payload.get("engine_commit").getAsString()
        );
        assertTrue(payload.has("xmage_code_source"));
    }

    @Test
    void b4dAdvertisesProvenCapabilitiesWithoutProviderReadiness() {
        JsonlBridge.Result result =
                bridge.handle(
                        request("r3", "get_capabilities")
                );

        JsonObject capabilities =
                JsonParser.parseString(result.json())
                        .getAsJsonObject()
                        .getAsJsonObject("payload")
                        .getAsJsonObject("capabilities");

        assertEquals(
                "external_rules_engine",
                capabilities.get("runtime_kind").getAsString()
        );

        assertTrue(
                capabilities.get("commander_supported")
                        .getAsBoolean()
        );

        assertTrue(
                capabilities.get("partner_supported")
                        .getAsBoolean()
        );
        assertTrue(
                capabilities.get("multiplayer_supported")
                        .getAsBoolean()
        );

        assertEquals(
                5,
                capabilities.get("max_players")
                        .getAsInt()
        );

        assertTrue(
                capabilities.get("headless_supported")
                        .getAsBoolean()
        );
        assertTrue(
                capabilities.get("deck_import_supported")
                        .getAsBoolean()
        );
        assertTrue(
                capabilities.get("seed_supported")
                        .getAsBoolean()
        );

        assertFalse(
                capabilities.get("mulligan_supported")
                        .getAsBoolean()
        );
        assertFalse(
                capabilities.get("legal_actions_supported")
                        .getAsBoolean()
        );
        assertFalse(
                capabilities.get("action_submission_supported")
                        .getAsBoolean()
        );
        assertTrue(
                capabilities.get("event_log_supported")
                        .getAsBoolean()
        );
        assertTrue(
                capabilities.get("game_shutdown_supported")
                        .getAsBoolean()
        );

        assertTrue(
                capabilities.get("engine_shutdown_supported")
                        .getAsBoolean()
        );
    }

    @Test
    void importDeckCreatesRealXmageProcessLocalHandle()
            throws Exception {

        JsonlBridge.Result result =
                bridge.handle(
                        rogShaiImportRequest(
                                "r-import"
                        )
                );

        JsonObject response =
                JsonParser.parseString(
                        result.json()
                ).getAsJsonObject();

        assertTrue(
                response.get("success")
                        .getAsBoolean()
        );

        assertFalse(result.shutdown());

        JsonObject handle =
                response
                        .getAsJsonObject("payload")
                        .getAsJsonObject("deck_handle");

        assertEquals(
                "xmage",
                handle.get("backend")
                        .getAsString()
        );

        assertTrue(
                handle.get("handle_id")
                        .getAsString()
                        .startsWith("xmage-deck-")
        );

        assertEquals(
                "rogshai/current",
                handle.get("deck_id")
                        .getAsString()
        );

        assertEquals(
                "1704b6f1574e4d3152f08cf9936c389683f0ae6efa98a8a277a64daa37f583e3",
                handle.get("deck_hash")
                        .getAsString()
        );

        assertEquals(
                100,
                handle.get("accepted_cards")
                        .getAsInt()
        );

        assertEquals(
                2,
                handle.getAsJsonArray(
                                "commander_names"
                        )
                        .size()
        );

        assertEquals(
                0,
                handle.getAsJsonArray(
                                "rejected_cards"
                        )
                        .size()
        );

        assertEquals(
                0,
                handle.getAsJsonArray(
                                "warnings"
                        )
                        .size()
        );
    }

    @Test
    void shutdownIsImplemented() {
        JsonlBridge.Result result =
                bridge.handle(
                        request("r4", "shutdown_engine")
                );

        assertTrue(result.shutdown());
    }
    @Test
    void createWithoutAnExplicitStartingPlayerSeatFailsClosed() {
        JsonObject request = JsonParser.parseString(
                createGameRequest("r-no-seat", "no-seat", List.of("unused"), 0, 40)
        ).getAsJsonObject();
        request.getAsJsonObject("payload").getAsJsonObject("request")
                .remove("starting_player_seat");

        JsonObject response = JsonParser.parseString(
                bridge.handle(request.toString()).json()
        ).getAsJsonObject();

        assertFalse(response.get("success").getAsBoolean(), response.toString());
        assertEquals(
                "missing_starting_player_seat",
                response.getAsJsonArray("errors").get(0).getAsJsonObject()
                        .get("code").getAsString()
        );
    }

    @Test
    void aNullStartingPlayerSeatIsNotASeat() {
        JsonObject request = JsonParser.parseString(
                createGameRequest("r-null-seat", "null-seat", List.of("unused"), 0, 40)
        ).getAsJsonObject();
        request.getAsJsonObject("payload").getAsJsonObject("request")
                .add("starting_player_seat", com.google.gson.JsonNull.INSTANCE);

        JsonObject response = JsonParser.parseString(
                bridge.handle(request.toString()).json()
        ).getAsJsonObject();

        assertFalse(response.get("success").getAsBoolean(), response.toString());
        assertEquals(
                "missing_starting_player_seat",
                response.getAsJsonArray("errors").get(0).getAsJsonObject()
                        .get("code").getAsString()
        );
    }

    @Test
    void b3CreatesAndStartsRealFourPlayerCommanderGameThroughJsonl()
            throws Exception {

        List<String> handles =
                List.of(
                        importRogShaiHandle("r-b3-import-1"),
                        importRogShaiHandle("r-b3-import-2"),
                        importRogShaiHandle("r-b3-import-3"),
                        importRogShaiHandle("r-b3-import-4")
                );

        JsonlBridge.Result createResult =
                bridge.handle(
                        createGameRequest(
                                "r-b3-create",
                                "b3-jsonl/four-player",
                                handles,
                                2,
                                40
                        )
                );

        JsonObject createResponse =
                JsonParser.parseString(
                        createResult.json()
                ).getAsJsonObject();

        assertTrue(
                createResponse.get("success")
                        .getAsBoolean()
        );

        assertFalse(createResult.shutdown());

        JsonObject created =
                createResponse
                        .getAsJsonObject("payload");

        assertEquals(
                "b3-jsonl/four-player",
                created.get("game_id")
                        .getAsString()
        );

        assertTrue(
                created.get("game_handle")
                        .getAsString()
                        .startsWith("xmage-game-")
        );

        assertFalse(
                created.get("engine_game_id")
                        .getAsString()
                        .isBlank()
        );

        assertEquals(
                4,
                created.get("player_count")
                        .getAsInt()
        );

        assertEquals(
                2,
                created.get("starting_player_seat")
                        .getAsInt()
        );

        JsonlBridge.Result startResult =
                bridge.handle(
                        startGameRequest(
                                "r-b3-start",
                                "b3-jsonl/four-player"
                        )
                );

        JsonObject startResponse =
                JsonParser.parseString(
                        startResult.json()
                ).getAsJsonObject();

        assertTrue(
                startResponse.get("success")
                        .getAsBoolean()
        );

        assertFalse(startResult.shutdown());

        JsonObject started =
                startResponse
                        .getAsJsonObject("payload");

        assertEquals(
                "b3-jsonl/four-player",
                started.get("game_id")
                        .getAsString()
        );

        assertEquals(
                created.get("game_handle")
                        .getAsString(),
                started.get("game_handle")
                        .getAsString()
        );

        assertEquals(
                created.get("engine_game_id")
                        .getAsString(),
                started.get("engine_game_id")
                        .getAsString()
        );

        assertEquals(
                4,
                started.get("player_count")
                        .getAsInt()
        );

        assertFalse(
                started.get("starting_player_id")
                        .getAsString()
                        .isBlank()
        );

        assertEquals(
                1,
                started.get("turn_number")
                        .getAsInt()
        );

        assertTrue(
                started.get("paused")
                        .getAsBoolean()
        );
    }

    @Test
    void startReportsTheAnsweredStartingPlayerPromptIdentities()
            throws Exception {

        List<String> handles =
                List.of(
                        importRogShaiHandle("r-prompt-import-1"),
                        importRogShaiHandle("r-prompt-import-2"),
                        importRogShaiHandle("r-prompt-import-3")
                );

        JsonObject createResponse =
                JsonParser.parseString(
                        bridge.handle(
                                createGameRequest(
                                        "r-prompt-create",
                                        "prompt-identities/three-player",
                                        handles,
                                        2,
                                        40
                                )
                        ).json()
                ).getAsJsonObject();

        assertTrue(
                createResponse.get("success")
                        .getAsBoolean(),
                createResponse.toString()
        );

        JsonObject startResponse =
                JsonParser.parseString(
                        bridge.handle(
                                startGameRequest(
                                        "r-prompt-start",
                                        "prompt-identities/three-player"
                                )
                        ).json()
                ).getAsJsonObject();

        assertTrue(
                startResponse.get("success")
                        .getAsBoolean(),
                startResponse.toString()
        );

        JsonObject started =
                startResponse
                        .getAsJsonObject("payload");

        /*
         * #572: the engine readback alone cannot tell a real CR 103.2 answer
         * from GameImpl.init's first-player fallback in a pod of 3+; the
         * bridge must also publish the chooser and chosen identities of the
         * prompt it answered.
         */
        String startingPlayerId =
                started.get("starting_player_id")
                        .getAsString();

        assertEquals(
                startingPlayerId,
                started.get("starting_player_chooser_id")
                        .getAsString()
        );

        assertEquals(
                startingPlayerId,
                started.get("starting_player_chosen_id")
                        .getAsString()
        );

        JsonObject stateResponse =
                JsonParser.parseString(
                        bridge.handle(
                                gameStateRequest(
                                        "r-prompt-state",
                                        "prompt-identities/three-player",
                                        "p3"
                                )
                        ).json()
                ).getAsJsonObject();

        assertTrue(
                stateResponse.get("success")
                        .getAsBoolean(),
                stateResponse.toString()
        );

        /*
         * The declared seat index 2 is the third seat; the engine's own roster
         * must bind it to the established starter and to both prompt
         * identities.
         */
        assertEquals(
                startingPlayerId,
                stateResponse.getAsJsonObject("payload")
                        .get("observer_engine_player_id")
                        .getAsString()
        );
    }

    @Test
    void b3UnknownGameIdFailsClosed() {
        JsonlBridge.Result result =
                bridge.handle(
                        startGameRequest(
                                "r-b3-unknown-start",
                                "missing/game"
                        )
                );

        JsonObject response =
                JsonParser.parseString(
                        result.json()
                ).getAsJsonObject();

        assertFalse(
                response.get("success")
                        .getAsBoolean()
        );

        assertEquals(
                "unknown_game_id",
                response
                        .getAsJsonArray("errors")
                        .get(0)
                        .getAsJsonObject()
                        .get("code")
                        .getAsString()
        );
    }
    @Test
    void getGameStateRequiresExplicitPrincipalAndReturnsDistinctScopedViews()
            throws Exception {
        List<String> handles = List.of(
                importRogShaiHandle("r-scope-import-1"),
                importRogShaiHandle("r-scope-import-2"),
                importRogShaiHandle("r-scope-import-3"),
                importRogShaiHandle("r-scope-import-4")
        );
        String gameId = "b4a-jsonl/principal-scope";

        JsonObject created = JsonParser.parseString(
                bridge.handle(
                        createGameRequest("r-scope-create", gameId, handles, 0, 40)
                ).json()
        ).getAsJsonObject();
        assertTrue(created.get("success").getAsBoolean());

        JsonObject started = JsonParser.parseString(
                bridge.handle(startGameRequest("r-scope-start", gameId)).json()
        ).getAsJsonObject();
        assertTrue(started.get("success").getAsBoolean());

        JsonObject missing = JsonParser.parseString(
                bridge.handle(gameStateRequest("r-scope-missing", gameId, null)).json()
        ).getAsJsonObject();
        assertFalse(missing.get("success").getAsBoolean());
        assertEquals(
                "observer_player_id_required",
                missing.getAsJsonArray("errors").get(0).getAsJsonObject()
                        .get("code").getAsString()
        );

        JsonObject p1 = JsonParser.parseString(
                bridge.handle(gameStateRequest("r-scope-p1", gameId, "p1")).json()
        ).getAsJsonObject();
        JsonObject p2 = JsonParser.parseString(
                bridge.handle(gameStateRequest("r-scope-p2", gameId, "p2")).json()
        ).getAsJsonObject();
        assertTrue(p1.get("success").getAsBoolean());
        assertTrue(p2.get("success").getAsBoolean());

        JsonObject p1Payload = p1.getAsJsonObject("payload");
        JsonObject p2Payload = p2.getAsJsonObject("payload");
        assertEquals("p1", p1Payload.get("observer_player_id").getAsString());
        assertEquals(0, p1Payload.get("observer_seat").getAsInt());
        assertEquals("p2", p2Payload.get("observer_player_id").getAsString());
        assertEquals(1, p2Payload.get("observer_seat").getAsInt());

        JsonObject p1State = p1Payload.getAsJsonObject("state");
        JsonObject p2State = p2Payload.getAsJsonObject("state");
        assertNotEquals(p1State, p2State);

        JsonArray p1Players = p1State.getAsJsonArray("players");
        assertEquals(
                p1Payload.get("observer_engine_player_id").getAsString(),
                p1Players.get(0).getAsJsonObject().get("player_id").getAsString()
        );
        assertEquals(
                "op-1",
                p1Players.get(1).getAsJsonObject().get("player_id").getAsString()
        );
        assertEquals(
                p2Payload.get("observer_engine_player_id").getAsString(),
                p2State.getAsJsonArray("players").get(1).getAsJsonObject()
                        .get("player_id").getAsString()
        );

        JsonArray ownHand = p1Players.get(0).getAsJsonObject()
                .getAsJsonObject("zones").getAsJsonArray("hand");
        JsonArray opponentHand = p1Players.get(1).getAsJsonObject()
                .getAsJsonObject("zones").getAsJsonArray("hand");
        JsonArray ownLibrary = p1Players.get(0).getAsJsonObject()
                .getAsJsonObject("zones").getAsJsonArray("library");
        assertEquals(7, ownHand.size());
        for (var element : ownHand) {
            assertNotEquals("<hidden>", element.getAsString());
        }
        assertEquals(7, opponentHand.size());
        for (var element : opponentHand) {
            assertEquals("<hidden>", element.getAsString());
        }
        assertEquals(91, ownLibrary.size());
        for (var element : ownLibrary) {
            assertEquals("<hidden>", element.getAsString());
        }

        JsonObject unknown = JsonParser.parseString(
                bridge.handle(
                        gameStateRequest("r-scope-unknown", gameId, "not-a-live-principal")
                ).json()
        ).getAsJsonObject();
        assertFalse(unknown.get("success").getAsBoolean());
        assertTrue(
                unknown.getAsJsonArray("errors").get(0).getAsJsonObject()
                        .get("message").getAsString()
                        .contains("UNKNOWN_OBSERVER_PLAYER_ID")
        );
    }

@Test
    void protocolMismatchIsRejected() {
        String request = """
                {
                  "protocol_version": "999.0",
                  "request_id": "bad-version",
                  "engine": "xmage",
                  "message_type": "start_engine",
                  "payload": {}
                }
                """;

        JsonlBridge.Result result = bridge.handle(request);

        JsonObject response =
                JsonParser.parseString(result.json())
                        .getAsJsonObject();

        assertFalse(response.get("success").getAsBoolean());
    }
    @Test
    void aRequestIdThatIsNoStringOrNumberIsACleanError() {
        for (String bad : new String[] {"{}", "[]", "[1,2]"}) {
            String input = "{\"request_id\":" + bad + ",\"message_type\":\"start_engine\"}";
            for (String json : new String[] {
                    bridge.handle(input).json(),
                    new XmageMidgameJsonlBridge().handle(input).json(),
                    new XmageFullGameJsonlBridge().handle(input).json()}) {
                assertTrue(json.contains("invalid_request"), json);
            }
        }
    }

    private String importRogShaiHandle(
            String requestId
    ) throws Exception {

        JsonlBridge.Result result =
                bridge.handle(
                        rogShaiImportRequest(
                                requestId
                        )
                );

        JsonObject response =
                JsonParser.parseString(
                        result.json()
                ).getAsJsonObject();

        assertTrue(
                response.get("success")
                        .getAsBoolean()
        );

        return response
                .getAsJsonObject("payload")
                .getAsJsonObject("deck_handle")
                .get("handle_id")
                .getAsString();
    }

    /**
     * AF01 v2 fail_closed_invariants.unsupported_production_reachable_decision
     * (TYPED_UNSUPPORTED_OR_TERMINAL_FAILURE_NO_DEFAULT): a live, externally controlled
     * game asked for legal actions of a decision class it is not presenting answers
     * with a typed error, never with the pending decision's options, and the pending
     * decision is unchanged afterwards (F-37).
     */
    @Test
    void anUnsupportedDecisionClassFailsClosedWithoutADefault() throws Exception {
        List<String> handles = List.of(
                importRogShaiHandle("r-af01-import-1"),
                importRogShaiHandle("r-af01-import-2")
        );
        String gameId = "af01/unsupported-decision-class";
        JsonObject create = JsonParser.parseString(
                createGameRequest("r-af01-create", gameId, handles, 0, 40)).getAsJsonObject();
        create.getAsJsonObject("payload").getAsJsonObject("request").addProperty("external_control", true);
        JsonObject created = JsonParser.parseString(bridge.handle(create.toString()).json()).getAsJsonObject();
        assertTrue(created.get("success").getAsBoolean(), created.toString());
        JsonObject started = JsonParser.parseString(
                bridge.handle(startGameRequest("r-af01-start", gameId)).json()).getAsJsonObject();
        assertTrue(started.get("success").getAsBoolean(), started.toString());

        JsonObject pending = legalActions("r-af01-pending", gameId, null);
        assertTrue(pending.get("success").getAsBoolean(), pending.toString());
        String kind = pending.getAsJsonObject("payload").get("decision_kind").getAsString();
        String decisionId = pending.getAsJsonObject("payload").get("decision_id").getAsString();

        JsonObject matching = legalActions("r-af01-matching", gameId, kind);
        assertTrue(matching.get("success").getAsBoolean(), "the pending class is served: " + matching);

        JsonObject unsupported = legalActions("r-af01-unsupported", gameId, "wsr22_unsupported_decision_class");
        assertFalse(unsupported.get("success").getAsBoolean(), unsupported.toString());
        assertEquals("unsupported_decision_class",
                unsupported.getAsJsonArray("errors").get(0).getAsJsonObject().get("code").getAsString());
        assertTrue(!unsupported.has("payload") || !unsupported.getAsJsonObject("payload").has("actions"),
                "no default options: " + unsupported);

        JsonObject after = legalActions("r-af01-after", gameId, null);
        assertEquals(decisionId, after.getAsJsonObject("payload").get("decision_id").getAsString(),
                "no game mutation");
    }

    private JsonObject legalActions(String requestId, String gameId, String decisionClass) {
        JsonObject payload = new JsonObject();
        payload.addProperty("game_id", gameId);
        if (decisionClass != null) {
            payload.addProperty("decision_class", decisionClass);
        }
        JsonObject request = new JsonObject();
        request.addProperty("protocol_version", "2.0.0");
        request.addProperty("request_id", requestId);
        request.addProperty("engine", "xmage");
        request.addProperty("game_id", gameId);
        request.addProperty("message_type", "get_legal_actions");
        request.addProperty("method", "get_legal_actions");
        request.add("payload", payload);
        request.add("params", new JsonObject());
        return JsonParser.parseString(bridge.handle(request.toString()).json()).getAsJsonObject();
    }

    private static String createGameRequest(
            String requestId,
            String gameId,
            List<String> deckHandles,
            int startingPlayerSeat,
            int startingLife
    ) {
        JsonArray handles =
                new JsonArray();

        deckHandles.forEach(
                handles::add
        );

        JsonObject gameRequest =
                new JsonObject();

        gameRequest.addProperty(
                "game_id",
                gameId
        );

        gameRequest.add(
                "deck_handles",
                handles
        );

        gameRequest.addProperty(
                "format",
                "commander"
        );

        gameRequest.add(
                "seed",
                com.google.gson.JsonNull.INSTANCE
        );

        gameRequest.addProperty(
                "starting_player_seat",
                startingPlayerSeat
        );

        gameRequest.addProperty(
                "starting_life",
                startingLife
        );

        gameRequest.add(
                "deterministic_starting_state",
                com.google.gson.JsonNull.INSTANCE
        );

        JsonObject payload =
                new JsonObject();

        payload.add(
                "request",
                gameRequest
        );

        JsonObject request =
                new JsonObject();

        request.addProperty(
                "protocol_version",
                "2.0.0"
        );

        request.addProperty(
                "request_id",
                requestId
        );

        request.addProperty(
                "engine",
                "xmage"
        );

        request.addProperty(
                "game_id",
                gameId
        );

        request.addProperty(
                "message_type",
                "create_commander_game"
        );

        request.addProperty(
                "method",
                "create_commander_game"
        );

        request.add(
                "payload",
                payload
        );

        request.add(
                "params",
                new JsonObject()
        );

        return request.toString();
    }

    private static String startGameRequest(
            String requestId,
            String gameId
    ) {
        JsonObject payload =
                new JsonObject();

        JsonObject request =
                new JsonObject();

        request.addProperty(
                "protocol_version",
                "2.0.0"
        );

        request.addProperty(
                "request_id",
                requestId
        );

        request.addProperty(
                "engine",
                "xmage"
        );

        request.addProperty(
                "game_id",
                gameId
        );

        request.addProperty(
                "message_type",
                "start_game"
        );

        request.addProperty(
                "method",
                "start_game"
        );

        request.add(
                "payload",
                payload
        );

        request.add(
                "params",
                new JsonObject()
        );

        return request.toString();
    }

    private static String gameStateRequest(
            String requestId,
            String gameId,
            String observerPlayerId
    ) {
        JsonObject payload = new JsonObject();
        if (observerPlayerId != null) {
            payload.addProperty("observer_player_id", observerPlayerId);
        }

        JsonObject request = new JsonObject();
        request.addProperty("protocol_version", "2.0.0");
        request.addProperty("request_id", requestId);
        request.addProperty("engine", "xmage");
        request.addProperty("game_id", gameId);
        request.addProperty("message_type", "get_game_state");
        request.addProperty("method", "get_game_state");
        request.add("payload", payload);
        request.add("params", new JsonObject());
        return request.toString();
    }

    private static String rogShaiImportRequest(
            String requestId
    ) throws Exception {

        String repoRoot =
                System.getProperty(
                        "commanderlab.repoRoot"
                );

        if (repoRoot == null
                || repoRoot.isBlank()) {
            throw new IllegalStateException(
                    "commanderlab.repoRoot is missing"
            );
        }

        Path path =
                Path.of(
                        repoRoot,
                        "data",
                        "decks",
                        "rogshai_current.json"
                ).normalize();

        JsonObject source =
                JsonParser.parseString(
                        Files.readString(
                                path,
                                StandardCharsets.UTF_8
                        )
                ).getAsJsonObject();

        JsonArray mainboard =
                new JsonArray();

        JsonArray commanders =
                new JsonArray();

        source
                .getAsJsonArray("cards")
                .forEach(element -> {
                    JsonObject card =
                            element.getAsJsonObject();

                    String name =
                            card.get("oracle_name")
                                    .getAsString();

                    int quantity =
                            card.get("quantity")
                                    .getAsInt();

                    String zone =
                            card.get("zone")
                                    .getAsString();

                    JsonArray destination;

                    if ("main".equals(zone)) {
                        destination = mainboard;
                    } else if (
                            "commander".equals(zone)
                    ) {
                        destination = commanders;
                    } else {
                        throw new IllegalStateException(
                                "Unexpected zone: "
                                        + zone
                        );
                    }

                    for (
                            int copy = 0;
                            copy < quantity;
                            copy++
                    ) {
                        destination.add(name);
                    }
                });

        assertEquals(
                98,
                mainboard.size()
        );

        assertEquals(
                2,
                commanders.size()
        );

        JsonObject deck =
                new JsonObject();

        deck.addProperty(
                "deck_id",
                source.get("deck_id")
                        .getAsString()
        );

        deck.addProperty(
                "name",
                source.get("name")
                        .getAsString()
        );

        deck.addProperty(
                "deck_hash",
                source.get("deck_hash")
                        .getAsString()
        );

        deck.add(
                "mainboard",
                mainboard
        );

        deck.add(
                "commander_names",
                commanders
        );

        deck.add(
                "sideboard",
                new JsonArray()
        );

        JsonObject payload =
                new JsonObject();

        payload.add(
                "deck",
                deck
        );

        JsonObject request =
                new JsonObject();

        request.addProperty(
                "protocol_version",
                "2.0.0"
        );

        request.addProperty(
                "request_id",
                requestId
        );

        request.addProperty(
                "engine",
                "xmage"
        );

        request.addProperty(
                "message_type",
                "import_deck"
        );

        request.addProperty(
                "method",
                "import_deck"
        );

        request.add(
                "payload",
                payload
        );

        request.add(
                "params",
                new JsonObject()
        );

        return request.toString();
    }

}
