package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonNull;
import com.google.gson.JsonParser;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

final class JsonlBridge {

    private final XmageDeckImporter deckImporter = new XmageDeckImporter();
    private final XmageGameManager gameManager = new XmageGameManager(deckImporter);

    /*
     * Protocol game_id is stable and client-facing. The mutable XMage Game is
     * addressed internally by a process-local xmage-game-* handle.
     */
    private final Map<String, String> gameHandlesById = new HashMap<>();

    record Result(String json, boolean shutdown) {
    }

    Result handle(String input) {
        JsonObject request;
        try {
            request = JsonParser.parseString(input).getAsJsonObject();
        } catch (Exception exc) {
            return error(
                    "",
                    "invalid_json",
                    "Request is not a valid JSON object",
                    false
            );
        }

        for (String field : new String[] {"request_id", "protocol_version", "message_type", "method"}) {
            JsonElement value = request.get(field);
            if (value != null && !value.isJsonNull() && !value.isJsonPrimitive()) {
                return error("", "invalid_request", field + " must be a string or number", false);
            }
        }
        String requestId = stringValue(request, "request_id");
        String protocolVersion = stringValue(request, "protocol_version");
        if (!XmageProvider.PROTOCOL_VERSION.equals(protocolVersion)) {
            return error(
                    requestId,
                    "protocol_version_mismatch",
                    "Expected protocol "
                            + XmageProvider.PROTOCOL_VERSION
                            + " but received "
                            + protocolVersion,
                    false
            );
        }

        String messageType = stringValue(request, "message_type");
        if (messageType.isBlank()) {
            messageType = stringValue(request, "method");
        }

        return switch (messageType) {
            case "start_engine" -> success(requestId, startedPayload(), false);
            case "get_provider_version" -> success(
                    requestId,
                    XmageProvider.providerVersion(),
                    false
            );
            case "get_capabilities" -> success(
                    requestId,
                    XmageProvider.capabilitiesPayload(),
                    false
            );
            case "import_deck" -> importDeck(requestId, request);
            case "create_commander_game" -> createCommanderGame(requestId, request);
            case "start_game" -> startGame(requestId, request);
            case "get_game_state" -> getGameState(requestId, request);
            case "get_constructed_state" -> getConstructedState(requestId, request);
            case "get_legal_actions" -> getLegalActions(requestId, request);
            case "resolve_mulligan" -> resolveMulligan(requestId, request);
            case "resolve_bottom" -> resolveBottom(requestId, request);
            case "pass_priority" -> passPriority(requestId, request);
            case "submit_action" -> submitAction(requestId, request);
            case "export_event_log", "get_event_log" -> exportEventLog(requestId, request);
            case "shutdown_game" -> shutdownGame(requestId, request);
            case "shutdown_engine" -> success(requestId, shutdownPayload(), true);
            default -> error(
                    requestId,
                    "unsupported_message",
                    "Current XMage bridge does not support message type: " + messageType,
                    false
            );
        };
    }

    private Result importDeck(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_deck_payload",
                    "IMPORT_DECK requires an object payload"
            );
            if (!payload.has("deck") || !payload.get("deck").isJsonObject()) {
                return error(
                        requestId,
                        "invalid_deck_payload",
                        "IMPORT_DECK requires payload.deck",
                        false
                );
            }

            JsonObject deck = payload.getAsJsonObject("deck");
            String deckId = stringValue(deck, "deck_id");
            String deckHash = stringValue(deck, "deck_hash");
            List<String> mainboard = requiredStringArray(deck, "mainboard");
            List<String> commanders = requiredStringArray(deck, "commander_names");
            List<String> sideboard = optionalStringArray(deck, "sideboard");

            if (!sideboard.isEmpty()) {
                return error(
                        requestId,
                        "unsupported_deck_sideboard",
                        "B2 IMPORT_DECK does not support nonempty sideboard",
                        false
                );
            }

            XmageDeckImporter.ImportResult imported = deckImporter.importCommanderDeck(
                    deckId,
                    deckHash,
                    mainboard,
                    commanders
            );

            JsonObject handle = new JsonObject();
            handle.addProperty("backend", XmageProvider.ENGINE);
            handle.addProperty("handle_id", imported.deckHandle());
            handle.addProperty("deck_id", imported.deckId());
            handle.addProperty("deck_hash", imported.deckHash());

            JsonArray commanderNames = new JsonArray();
            commanders.forEach(commanderNames::add);
            handle.add("commander_names", commanderNames);
            handle.addProperty(
                    "accepted_cards",
                    imported.mainboardCount() + imported.commanderCount()
            );
            handle.add("rejected_cards", new JsonArray());
            handle.add("warnings", new JsonArray());

            JsonObject responsePayload = new JsonObject();
            responsePayload.add("deck_handle", handle);
            return success(requestId, responsePayload, false);
        } catch (XmageDeckImporter.ImportException exc) {
            return error(requestId, "deck_import_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_deck_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result createCommanderGame(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_game_payload",
                    "CREATE_COMMANDER_GAME requires an object payload"
            );
            if (!payload.has("request") || !payload.get("request").isJsonObject()) {
                return error(
                        requestId,
                        "invalid_game_payload",
                        "CREATE_COMMANDER_GAME requires payload.request",
                        false
                );
            }

            JsonObject gameRequest = payload.getAsJsonObject("request");
            String gameId = stringValue(gameRequest, "game_id").trim();
            if (gameId.isBlank()) {
                return error(
                        requestId,
                        "invalid_game_payload",
                        "game_id must be nonblank",
                        false
                );
            }

            String format = stringValue(gameRequest, "format").trim();
            if (!"commander".equals(format)) {
                return error(
                        requestId,
                        "unsupported_game_format",
                        "B4 compatibility bridge supports only format=commander",
                        false
                );
            }

            Long rulesSeed;
            try {
                rulesSeed = requestedRulesSeed(gameRequest);
            } catch (IllegalArgumentException exc) {
                return error(requestId, "invalid_seed", exc.getMessage(), false);
            }
            if (gameRequest.has("deterministic_starting_state")
                    && !gameRequest.get("deterministic_starting_state").isJsonNull()) {
                return error(
                        requestId,
                        "unsupported_game_option",
                        "B4-D does not support deterministic_starting_state",
                        false
                );
            }

            List<String> deckHandles = requiredStringArray(gameRequest, "deck_handles");
            // The bridge never defaults the starting/choosing seat (#572): the
            // caller must declare it explicitly, and absent or null is a
            // fail-closed refusal rather than a seat-0 default. On this
            // compatibility lane the declared seat is the engine's CR 103.2
            // choosing player, whose narrow init exception selects itself; the
            // start response reports the established player for readback.
            if (!gameRequest.has("starting_player_seat")
                    || gameRequest.get("starting_player_seat").isJsonNull()) {
                return error(
                        requestId,
                        "missing_starting_player_seat",
                        "CREATE_COMMANDER_GAME requires an explicit starting_player_seat; "
                                + "the bridge never defaults to seat 0",
                        false
                );
            }
            int startingPlayerSeat = requiredInt(gameRequest, "starting_player_seat");
            int startingLife = optionalInt(gameRequest, "starting_life", 40);
            boolean externalControl = optionalBoolean(
                    gameRequest,
                    "external_control",
                    false
            );

            if (gameHandlesById.containsKey(gameId)) {
                return error(
                        requestId,
                        "duplicate_game_id",
                        "Game already exists: " + gameId,
                        false
                );
            }

            XmageGameManager.CreateResult created = gameManager.createCommanderGame(
                    gameId,
                    new ArrayList<>(deckHandles),
                    startingPlayerSeat,
                    startingLife,
                    externalControl,
                    rulesSeed
            );
            gameHandlesById.put(created.gameId(), created.gameHandle());

            JsonObject responsePayload = new JsonObject();
            responsePayload.addProperty("game_id", created.gameId());
            responsePayload.addProperty("game_handle", created.gameHandle());
            responsePayload.addProperty("engine_game_id", created.engineGameId());
            responsePayload.addProperty("player_count", created.playerCount());
            responsePayload.addProperty("starting_player_seat", created.startingPlayerSeat());
            responsePayload.addProperty("external_control", created.externalControl());
            addSeedAcknowledgement(responsePayload, created.rulesSeedBinding());
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(created.gameHandle())
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "game_creation_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_game_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    /**
     * The explicit Rules seed requested for a new game, or null when none is
     * requested. The seed may be supplied as {@code seed}, {@code rules_seed},
     * {@code options.seed} or {@code options.rules_seed}; every supplied value
     * must be an integral JSON number in signed 64-bit range, and all supplied
     * values must agree. Anything else fails closed: a malformed or ambiguous
     * seed is never silently dropped and never coerced.
     */
    static Long requestedRulesSeed(JsonObject gameRequest) {
        Long seed = null;
        String firstKey = null;
        JsonObject options = null;
        if (gameRequest.has("options") && !gameRequest.get("options").isJsonNull()) {
            if (!gameRequest.get("options").isJsonObject()) {
                throw new IllegalArgumentException("options must be an object");
            }
            options = gameRequest.getAsJsonObject("options");
        }
        String[][] sources = {
                {"seed", null},
                {"rules_seed", null},
                {"options.seed", "seed"},
                {"options.rules_seed", "rules_seed"},
        };
        for (String[] source : sources) {
            JsonObject container = source[1] == null ? gameRequest : options;
            String key = source[1] == null ? source[0] : source[1];
            if (container == null || !container.has(key) || container.get(key).isJsonNull()) {
                continue;
            }
            long value = integralSeed(container.get(key), source[0]);
            if (seed == null) {
                seed = value;
                firstKey = source[0];
            } else if (seed != value) {
                throw new IllegalArgumentException(
                        "conflicting seeds: " + firstKey + "=" + seed
                                + " but " + source[0] + "=" + value
                );
            }
        }
        return seed;
    }

    private static long integralSeed(JsonElement element, String name) {
        if (!element.isJsonPrimitive() || !element.getAsJsonPrimitive().isNumber()) {
            throw new IllegalArgumentException(name + " must be an integral JSON number");
        }
        String literal = element.getAsJsonPrimitive().getAsString();
        if (!literal.matches("-?[0-9]+")) {
            throw new IllegalArgumentException(
                    name + " must be an integral JSON number without fraction or exponent"
            );
        }
        try {
            return Long.parseLong(literal);
        } catch (NumberFormatException exc) {
            throw new IllegalArgumentException(name + " must fit a signed 64-bit integer");
        }
    }

    /**
     * Orchestration-scoped seed acknowledgement. {@code rules_seed} is the
     * engine readback, not the request echo; an uncontrolled game carries no
     * seed field at all, so it can never be classified as controlled.
     */
    private static void addSeedAcknowledgement(JsonObject payload, JsonObject binding) {
        if (binding == null) {
            payload.addProperty("seed_controlled", false);
            return;
        }
        payload.addProperty("seed_controlled", binding.get("seed_supported").getAsBoolean());
        payload.addProperty("rules_seed", binding.get("rules_seed").getAsLong());
        payload.add("rules_seed_binding", binding);
    }

    private Result startGame(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_start_payload",
                    "START_GAME requires an object payload"
            );
            String gameId = requestGameId(request, payload);
            if (gameId.isBlank()) {
                return error(
                        requestId,
                        "invalid_start_payload",
                        "START_GAME requires nonblank game_id",
                        false
                );
            }

            String gameHandle = gameHandlesById.get(gameId);
            if (gameHandle == null) {
                return error(
                        requestId,
                        "unknown_game_id",
                        "Unknown process-local game_id: " + gameId,
                        false
                );
            }

            XmageGameManager.StartResult started = gameManager.startGame(gameHandle);
            JsonObject responsePayload = new JsonObject();
            responsePayload.addProperty("game_id", started.gameId());
            responsePayload.addProperty("game_handle", started.gameHandle());
            responsePayload.addProperty("engine_game_id", started.engineGameId());
            responsePayload.addProperty("player_count", started.playerCount());
            responsePayload.addProperty("starting_player_id", started.startingPlayerId());
            /*
             * The identities of the CR 103.2 prompt the bridge actually
             * answered. Absent when no answer was recorded, so the caller can
             * tell a real answer from GameImpl.init's first-player fallback
             * (#572).
             */
            if (started.startingPlayerChooserId() != null) {
                responsePayload.addProperty(
                        "starting_player_chooser_id",
                        started.startingPlayerChooserId()
                );
            }
            if (started.startingPlayerChosenId() != null) {
                responsePayload.addProperty(
                        "starting_player_chosen_id",
                        started.startingPlayerChosenId()
                );
            }
            responsePayload.addProperty("turn_number", started.turnNumber());
            responsePayload.addProperty("paused", started.paused());
            responsePayload.addProperty("external_control", started.externalControl());
            addSeedAcknowledgement(responsePayload, started.rulesSeedBinding());
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "game_start_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_start_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    /**
     * Normalized constructed state for the generic lane's construction proof
     * (Commander-Lab #441 decision (c)). An orchestration channel, not a
     * principal observation: refused on every launch without an orchestration
     * key, and hidden zone content leaves only as HMAC digests under that key.
     */
    private Result getConstructedState(String requestId, JsonObject request) {
        if (!XmageRulesRngResultTape.enabled()) {
            String problem = XmageRulesRngResultTape.keyProblem();
            return error(requestId, "orchestration_channel_not_enabled",
                    problem == null ? "this launch carries no orchestration key" : problem, false);
        }
        try {
            JsonObject payload = optionalObjectPayload(request);
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            JsonObject responsePayload = new JsonObject();
            responsePayload.addProperty("game_id", gameId);
            responsePayload.add("constructed_state", gameManager.constructedState(gameHandle));
            return success(requestId, responsePayload, false, gameManager.latestEventOffset(gameHandle));
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "constructed_state_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(requestId, "invalid_constructed_state_payload",
                    exc.getClass().getSimpleName(), false);
        }
    }

    private Result getGameState(String requestId, JsonObject request) {
        try {
            JsonObject payload = optionalObjectPayload(request);
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            String observerPlayerId = stringValue(payload, "observer_player_id").trim();
            if (observerPlayerId.isBlank()) {
                return error(
                        requestId,
                        "observer_player_id_required",
                        "GET_GAME_STATE requires nonblank payload.observer_player_id",
                        false
                );
            }

            XmageGameManager.StateSnapshot snapshot =
                    gameManager.snapshotState(gameHandle, observerPlayerId);
            JsonObject responsePayload = new JsonObject();
            responsePayload.addProperty("game_id", snapshot.gameId());
            responsePayload.addProperty("engine_game_id", snapshot.engineGameId());
            responsePayload.addProperty("state_observation_offset", snapshot.stateObservationOffset());
            responsePayload.addProperty("observer_player_id", snapshot.observerPlayerId());
            responsePayload.addProperty(
                    "observer_engine_player_id",
                    snapshot.observerEnginePlayerId()
            );
            responsePayload.addProperty("observer_seat", snapshot.observerSeat());
            // Principal-scoped observation: report only whether the Rules RNG is
            // bound, never the seed value (seed + engine determines library order).
            responsePayload.addProperty("seed_controlled", gameManager.seedControlled(gameHandle));
            responsePayload.addProperty("legal_actions_complete", false);
            responsePayload.addProperty("event_log_supported", true);
            responsePayload.addProperty("event_log_scope", "external_bridge_audit_boundaries");
            responsePayload.add("state", snapshot.state());
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "game_state_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_state_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result getLegalActions(String requestId, JsonObject request) {
        try {
            JsonObject payload = optionalObjectPayload(request);
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            XmageGameManager.LegalActionsSnapshot snapshot = gameManager.legalActions(gameHandle);

            // AF01 v2 fail_closed_invariants.unsupported_production_reachable_decision
            // (TYPED_UNSUPPORTED_OR_TERMINAL_FAILURE_NO_DEFAULT): a request for a decision
            // class this game is not presenting is never answered with the pending
            // decision's options (that would be a default). It gets a typed error and no
            // game state changes (the snapshot is read-only).
            if (payload.has("decision_class") && !payload.get("decision_class").isJsonNull()) {
                String requested = payload.get("decision_class").getAsString();
                if (!requested.equals(snapshot.decisionKind())) {
                    return error(
                            requestId,
                            "unsupported_decision_class",
                            "decision class " + requested + " is not the pending decision ("
                                    + snapshot.decisionKind() + "); no default options are offered",
                            false
                    );
                }
            }

            JsonObject responsePayload = legalActionsPayload(snapshot);
            responsePayload.addProperty("global_capability_promoted", false);
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "legal_actions_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_legal_actions_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result resolveMulligan(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_mulligan_payload",
                    "RESOLVE_MULLIGAN requires an object payload"
            );
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            String decisionId = stringValue(payload, "decision_id").trim();
            String actorId = stringValue(payload, "player_id").trim();
            if (actorId.isBlank()) {
                actorId = stringValue(payload, "actor_id").trim();
            }
            if (decisionId.isBlank() || actorId.isBlank()) {
                return error(
                        requestId,
                        "invalid_mulligan_payload",
                        "RESOLVE_MULLIGAN requires decision_id and player_id/actor_id",
                        false
                );
            }
            if (!payload.has("keep")
                    || !payload.get("keep").isJsonPrimitive()
                    || !payload.get("keep").getAsJsonPrimitive().isBoolean()) {
                return error(
                        requestId,
                        "invalid_mulligan_payload",
                        "RESOLVE_MULLIGAN requires boolean keep",
                        false
                );
            }
            boolean keep = payload.get("keep").getAsBoolean();
            List<String> bottomCardIds = optionalStringArray(payload, "bottom_card_ids");

            String preStateHash = gameManager.stateHashIfAvailable(gameHandle);
            XmageActionExecutor.ExecutionResult executed = gameManager.resolveMulligan(
                    gameHandle,
                    decisionId,
                    actorId,
                    keep,
                    bottomCardIds
            );
            String postStateHash = gameManager.stateHashIfAvailable(gameHandle);
            gameManager.recordExternalAction(
                    gameHandle,
                    executed,
                    preStateHash,
                    postStateHash
            );

            XmageGameManager.LegalActionsSnapshot after = gameManager.legalActions(gameHandle);
            JsonObject responsePayload;
            if (postStateHash == null) {
                responsePayload = new JsonObject();
                responsePayload.addProperty("game_id", gameId);
                responsePayload.addProperty("executed_decision_id", executed.decisionId());
                responsePayload.addProperty("executed_action_id", executed.actionId());
                responsePayload.addProperty("executed_action_type", executed.actionType());
                responsePayload.addProperty("executed_actor_id", executed.actorId());
                responsePayload.add("state_observation_offset", JsonNull.INSTANCE);
                responsePayload.add("observer_player_id", JsonNull.INSTANCE);
                responsePayload.add("observer_engine_player_id", JsonNull.INSTANCE);
                responsePayload.add("observer_seat", JsonNull.INSTANCE);
                responsePayload.add("state", JsonNull.INSTANCE);
                responsePayload.add("next_decision", nextDecisionPayload(executed.actorId(), after));
                responsePayload.addProperty("state_available", false);
                responsePayload.addProperty(
                        "state_unavailable_reason",
                        "XMage has not established turn phase/step during mulligan"
                );
            } else {
                XmageGameManager.StateSnapshot state =
                        gameManager.snapshotState(gameHandle, executed.actorId());
                responsePayload = actionExecutionPayload(executed, state, after);
                responsePayload.addProperty("state_available", true);
            }
            responsePayload.addProperty("keep", keep);
            responsePayload.addProperty("mulligan_choice_external", true);
            responsePayload.addProperty("bottom_selection_injected", false);
            responsePayload.addProperty("global_capability_promoted", false);
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "resolve_mulligan_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_mulligan_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    /**
     * Submit the external answer to a pending {@code london_bottom} decision.
     *
     * <p>The bridge never picks the card: {@code card_ids} must be exactly the
     * engine-required count of distinct ids from the offered bottom actions. The
     * controller rejects a stale decision id, a wrong actor, a wrong count, a
     * duplicate id or a non-offered id with a named EXTERNAL_DECISION_* code and
     * leaves the decision pending, so there is no default or fallback choice.</p>
     */
    private Result resolveBottom(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_bottom_payload",
                    "RESOLVE_BOTTOM requires an object payload"
            );
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            String decisionId = stringValue(payload, "decision_id").trim();
            String actorId = stringValue(payload, "player_id").trim();
            if (actorId.isBlank()) {
                actorId = stringValue(payload, "actor_id").trim();
            }
            if (decisionId.isBlank() || actorId.isBlank()) {
                return error(
                        requestId,
                        "invalid_bottom_payload",
                        "RESOLVE_BOTTOM requires decision_id and player_id/actor_id",
                        false
                );
            }
            List<String> cardIds = requiredStringArray(payload, "card_ids");

            String preStateHash = gameManager.stateHashIfAvailable(gameHandle);
            XmageActionExecutor.ExecutionResult executed = gameManager.resolveBottom(
                    gameHandle,
                    decisionId,
                    actorId,
                    cardIds
            );
            String postStateHash = gameManager.stateHashIfAvailable(gameHandle);
            gameManager.recordExternalAction(
                    gameHandle,
                    executed,
                    preStateHash,
                    postStateHash
            );

            XmageGameManager.LegalActionsSnapshot after = gameManager.legalActions(gameHandle);
            JsonObject responsePayload;
            if (postStateHash == null) {
                responsePayload = new JsonObject();
                responsePayload.addProperty("game_id", gameId);
                responsePayload.addProperty("executed_decision_id", executed.decisionId());
                responsePayload.addProperty("executed_action_id", executed.actionId());
                responsePayload.addProperty("executed_action_type", executed.actionType());
                responsePayload.addProperty("executed_actor_id", executed.actorId());
                responsePayload.add("state_observation_offset", JsonNull.INSTANCE);
                responsePayload.add("observer_player_id", JsonNull.INSTANCE);
                responsePayload.add("observer_engine_player_id", JsonNull.INSTANCE);
                responsePayload.add("observer_seat", JsonNull.INSTANCE);
                responsePayload.add("state", JsonNull.INSTANCE);
                responsePayload.add("next_decision", nextDecisionPayload(executed.actorId(), after));
                responsePayload.addProperty("state_available", false);
                responsePayload.addProperty(
                        "state_unavailable_reason",
                        "XMage has not established turn phase/step during the mulligan sequence"
                );
            } else {
                XmageGameManager.StateSnapshot state =
                        gameManager.snapshotState(gameHandle, executed.actorId());
                responsePayload = actionExecutionPayload(executed, state, after);
                responsePayload.addProperty("state_available", true);
            }
            responsePayload.addProperty("bottom_selection_external", true);
            responsePayload.addProperty("bottom_card_count", cardIds.size());
            responsePayload.addProperty("global_capability_promoted", false);
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "resolve_bottom_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_bottom_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result passPriority(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_pass_priority_payload",
                    "PASS_PRIORITY requires an object payload"
            );
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            XmageGameManager.LegalActionsSnapshot before = gameManager.legalActions(gameHandle);
            String preStateHash = gameManager.stateHash(gameHandle);

            XmageActionExecutor.ExecutionResult executed = XmageActionExecutor.passPriority(
                    gameManager.requireGame(gameHandle),
                    before,
                    stringValue(payload, "decision_id").trim(),
                    stringValue(payload, "actor_id").trim(),
                    stringValue(payload, "action_id").trim()
            );

            String postStateHash = gameManager.stateHash(gameHandle);
            gameManager.recordExternalAction(
                    gameHandle,
                    executed,
                    preStateHash,
                    postStateHash
            );
            XmageGameManager.StateSnapshot state =
                    gameManager.snapshotState(gameHandle, executed.actorId());
            XmageGameManager.LegalActionsSnapshot after = gameManager.legalActions(gameHandle);
            JsonObject responsePayload = actionExecutionPayload(executed, state, after);
            responsePayload.addProperty("bounded_submission", true);
            responsePayload.addProperty("global_capability_promoted", false);
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageActionExecutor.ActionException exc) {
            return error(requestId, "external_action_rejected", exc.getMessage(), false);
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "pass_priority_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_pass_priority_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result submitAction(String requestId, JsonObject request) {
        try {
            JsonObject payload = requireObjectPayload(
                    request,
                    "invalid_submit_action_payload",
                    "SUBMIT_ACTION requires an object payload"
            );
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            if (!payload.has("proposal") || !payload.get("proposal").isJsonObject()) {
                return error(
                        requestId,
                        "invalid_submit_action_payload",
                        "SUBMIT_ACTION requires payload.proposal",
                        false
                );
            }

            XmageGameManager.LegalActionsSnapshot before = gameManager.legalActions(gameHandle);
            String preStateHash = gameManager.stateHash(gameHandle);
            XmageActionExecutor.ExecutionResult executed = XmageActionExecutor.submitAction(
                    gameManager.requireGame(gameHandle),
                    before,
                    stringValue(payload, "decision_id").trim(),
                    payload.getAsJsonObject("proposal")
            );

            String postStateHash = gameManager.stateHash(gameHandle);
            gameManager.recordExternalAction(
                    gameHandle,
                    executed,
                    preStateHash,
                    postStateHash
            );
            XmageGameManager.StateSnapshot state =
                    gameManager.snapshotState(gameHandle, executed.actorId());
            XmageGameManager.LegalActionsSnapshot after = gameManager.legalActions(gameHandle);
            JsonObject responsePayload = actionExecutionPayload(executed, state, after);
            responsePayload.addProperty("bounded_submission", true);
            responsePayload.addProperty("global_capability_promoted", false);
            return success(
                    requestId,
                    responsePayload,
                    false,
                    gameManager.latestEventOffset(gameHandle)
            );
        } catch (XmageActionExecutor.ActionException exc) {
            return error(requestId, "external_action_rejected", exc.getMessage(), false);
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "submit_action_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_submit_action_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result exportEventLog(String requestId, JsonObject request) {
        try {
            JsonObject payload = optionalObjectPayload(request);
            String gameId = requestGameId(request, payload);
            String gameHandle = requireGameHandle(gameId);
            long afterOffset = optionalLong(payload, "after_offset", 0L);
            XmageGameManager.EventLogSnapshot snapshot =
                    gameManager.exportEventLog(gameHandle, afterOffset);

            JsonObject responsePayload = new JsonObject();
            responsePayload.add("log", snapshot.log());
            responsePayload.addProperty("game_id", snapshot.gameId());
            responsePayload.addProperty("engine_game_id", snapshot.engineGameId());
            responsePayload.addProperty("latest_event_offset", snapshot.latestEventOffset());
            responsePayload.addProperty("returned_event_count", snapshot.totalEvents());
            responsePayload.addProperty("event_log_source", "xmage_bridge_external_control");
            responsePayload.addProperty("raw_internal_xmage_gameevent_exhaustive", false);
            return success(
                    requestId,
                    responsePayload,
                    false,
                    snapshot.latestEventOffset()
            );
        } catch (XmageGameManager.GameException exc) {
            return error(requestId, "event_log_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_event_log_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private Result shutdownGame(String requestId, JsonObject request) {
        JsonObject payload;
        String gameId = "";
        String gameHandle = null;
        try {
            payload = optionalObjectPayload(request);
            gameId = requestGameId(request, payload);
            gameHandle = requireGameHandle(gameId);
            XmageGameManager.ShutdownResult shutdown = gameManager.shutdownGame(gameHandle);
            gameHandlesById.remove(gameId, gameHandle);

            JsonObject responsePayload = new JsonObject();
            responsePayload.addProperty("game_id", shutdown.gameId());
            responsePayload.addProperty("engine_game_id", shutdown.engineGameId());
            responsePayload.addProperty("shutdown", true);
            responsePayload.addProperty("final_event_offset", shutdown.finalEventOffset());
            responsePayload.addProperty(
                    "released_deck_handle_count",
                    shutdown.releasedDeckHandleCount()
            );
            responsePayload.addProperty("stored_game_count", shutdown.storedGameCount());
            responsePayload.add("final_log", shutdown.finalLog());
            return success(
                    requestId,
                    responsePayload,
                    false,
                    shutdown.finalEventOffset()
            );
        } catch (XmageGameManager.GameException exc) {
            if (!gameId.isBlank() && gameHandle != null) {
                gameHandlesById.remove(gameId, gameHandle);
            }
            return error(requestId, "game_shutdown_failed", exc.getMessage(), false);
        } catch (Exception exc) {
            return error(
                    requestId,
                    "invalid_game_shutdown_payload",
                    exceptionMessage(exc),
                    false
            );
        }
    }

    private String requireGameHandle(String gameId) {
        if (gameId == null || gameId.isBlank()) {
            throw new IllegalArgumentException("game_id must be nonblank");
        }
        String gameHandle = gameHandlesById.get(gameId);
        if (gameHandle == null) {
            throw new XmageGameManager.GameException(
                    "Unknown process-local game_id: " + gameId
            );
        }
        return gameHandle;
    }

    private static JsonObject legalActionsPayload(
            XmageGameManager.LegalActionsSnapshot snapshot
    ) {
        JsonObject payload = new JsonObject();
        payload.addProperty("game_id", snapshot.gameId());
        payload.addProperty("engine_game_id", snapshot.engineGameId());
        payload.addProperty("decision_offset", snapshot.decisionOffset());
        payload.addProperty("decision_id", snapshot.decisionId());
        payload.addProperty("actor_id", snapshot.actorId());
        payload.addProperty("decision_kind", snapshot.decisionKind());
        if (snapshot.context() == null) {
            payload.add("context", JsonNull.INSTANCE);
        } else {
            payload.add("context", snapshot.context().deepCopy());
        }
        payload.addProperty("complete", snapshot.complete());
        JsonArray actions = new JsonArray();
        snapshot.actions().forEach(actions::add);
        payload.add("actions", actions);
        return payload;
    }

    /**
     * The answer to one actor names the next decision, but never carries another
     * actor's options or context (they can hold that actor's hand).
     */
    private static JsonObject nextDecisionPayload(
            String executedActorId,
            XmageGameManager.LegalActionsSnapshot after
    ) {
        JsonObject payload = legalActionsPayload(after);
        if (!executedActorId.equals(after.actorId())) {
            payload.remove("actions");
            payload.remove("context");
            payload.addProperty("options_withheld", true);
        }
        return payload;
    }

    private static JsonObject actionExecutionPayload(
            XmageActionExecutor.ExecutionResult executed,
            XmageGameManager.StateSnapshot state,
            XmageGameManager.LegalActionsSnapshot after
    ) {
        JsonObject payload = new JsonObject();
        payload.addProperty("game_id", state.gameId());
        payload.addProperty("engine_game_id", state.engineGameId());
        payload.addProperty("executed_decision_id", executed.decisionId());
        payload.addProperty("executed_action_id", executed.actionId());
        payload.addProperty("executed_action_type", executed.actionType());
        payload.addProperty("executed_actor_id", executed.actorId());
        if (executed.sourceObjectId() == null) {
            payload.add("executed_source_object_id", com.google.gson.JsonNull.INSTANCE);
        } else {
            payload.addProperty("executed_source_object_id", executed.sourceObjectId());
        }
        if (executed.sourceName() == null) {
            payload.add("executed_source_name", com.google.gson.JsonNull.INSTANCE);
        } else {
            payload.addProperty("executed_source_name", executed.sourceName());
        }
        payload.addProperty("state_observation_offset", state.stateObservationOffset());
        payload.addProperty("observer_player_id", state.observerPlayerId());
        payload.addProperty("observer_engine_player_id", state.observerEnginePlayerId());
        payload.addProperty("observer_seat", state.observerSeat());
        payload.add("state", state.state());
        payload.add("next_decision", nextDecisionPayload(executed.actorId(), after));
        return payload;
    }

    private static JsonObject requireObjectPayload(
            JsonObject request,
            String code,
            String message
    ) {
        if (!request.has("payload") || !request.get("payload").isJsonObject()) {
            throw new IllegalArgumentException(code + ": " + message);
        }
        return request.getAsJsonObject("payload");
    }

    private static JsonObject optionalObjectPayload(JsonObject request) {
        return request.has("payload") && request.get("payload").isJsonObject()
                ? request.getAsJsonObject("payload")
                : new JsonObject();
    }

    private static String requestGameId(JsonObject request, JsonObject payload) {
        String gameId = stringValue(request, "game_id").trim();
        if (gameId.isBlank()) {
            gameId = stringValue(payload, "game_id").trim();
        }
        return gameId;
    }

    private static List<String> requiredStringArray(JsonObject object, String property) {
        if (!object.has(property) || object.get(property).isJsonNull()) {
            throw new IllegalArgumentException("Missing required array: " + property);
        }
        return stringArray(object, property);
    }

    private static List<String> optionalStringArray(JsonObject object, String property) {
        if (!object.has(property) || object.get(property).isJsonNull()) {
            return List.of();
        }
        return stringArray(object, property);
    }

    private static List<String> stringArray(JsonObject object, String property) {
        if (!object.get(property).isJsonArray()) {
            throw new IllegalArgumentException(property + " must be an array");
        }

        JsonArray array = object.getAsJsonArray(property);
        List<String> values = new ArrayList<>(array.size());
        for (int index = 0; index < array.size(); index++) {
            if (!array.get(index).isJsonPrimitive()
                    || !array.get(index).getAsJsonPrimitive().isString()) {
                throw new IllegalArgumentException(
                        property + "[" + index + "] must be a string"
                );
            }
            String value = array.get(index).getAsString().trim();
            if (value.isBlank()) {
                throw new IllegalArgumentException(
                        property + "[" + index + "] must be nonblank"
                );
            }
            values.add(value);
        }
        return List.copyOf(values);
    }

    private static int optionalInt(JsonObject object, String property, int defaultValue) {
        long value = optionalLong(object, property, defaultValue);
        if (value < Integer.MIN_VALUE || value > Integer.MAX_VALUE) {
            throw new IllegalArgumentException(property + " is outside integer range");
        }
        return (int) value;
    }

    /** A required integer property; absence is a refusal, never a default. */
    private static int requiredInt(JsonObject object, String property) {
        if (!object.has(property) || object.get(property).isJsonNull()) {
            throw new IllegalArgumentException("missing required integer: " + property);
        }
        long value = optionalLong(object, property, 0);
        if (value < Integer.MIN_VALUE || value > Integer.MAX_VALUE) {
            throw new IllegalArgumentException(property + " is outside integer range");
        }
        return (int) value;
    }

    private static long optionalLong(JsonObject object, String property, long defaultValue) {
        if (!object.has(property) || object.get(property).isJsonNull()) {
            return defaultValue;
        }
        if (!object.get(property).isJsonPrimitive()
                || !object.get(property).getAsJsonPrimitive().isNumber()) {
            throw new IllegalArgumentException(property + " must be an integer");
        }
        String raw = object.get(property).getAsString();
        if (!raw.matches("-?\\d+")) {
            throw new IllegalArgumentException(property + " must be an integer");
        }
        return Long.parseLong(raw);
    }

    private static boolean optionalBoolean(
            JsonObject object,
            String property,
            boolean defaultValue
    ) {
        if (!object.has(property) || object.get(property).isJsonNull()) {
            return defaultValue;
        }
        if (!object.get(property).isJsonPrimitive()
                || !object.get(property).getAsJsonPrimitive().isBoolean()) {
            throw new IllegalArgumentException(property + " must be a boolean");
        }
        return object.get(property).getAsBoolean();
    }

    private static JsonObject startedPayload() {
        XmageProvider.verifyRuntimeLoaded();
        JsonObject payload = new JsonObject();
        payload.addProperty("engine", XmageProvider.ENGINE);
        payload.addProperty("started", true);
        payload.addProperty("phase", "B4D_EVENT_LOG_LIFECYCLE");
        return payload;
    }

    private static JsonObject shutdownPayload() {
        JsonObject payload = new JsonObject();
        payload.addProperty("engine", XmageProvider.ENGINE);
        payload.addProperty("shutdown", true);
        return payload;
    }

    private static Result success(String requestId, JsonObject payload, boolean shutdown) {
        return success(requestId, payload, shutdown, 0L);
    }

    private static Result success(
            String requestId,
            JsonObject payload,
            boolean shutdown,
            long engineEventOffset
    ) {
        JsonObject response = baseResponse(requestId);
        response.addProperty("success", true);
        response.addProperty("status", "ok");
        response.add("payload", payload);
        response.addProperty("engine_event_offset", engineEventOffset);
        return new Result(response.toString(), shutdown);
    }

    private static Result error(
            String requestId,
            String code,
            String message,
            boolean retryable
    ) {
        JsonObject response = baseResponse(requestId);
        response.addProperty("success", false);
        response.addProperty("status", "error");

        JsonObject error = new JsonObject();
        error.addProperty("code", code);
        error.addProperty("message", message);
        error.addProperty("retryable", retryable);
        JsonArray errors = new JsonArray();
        errors.add(error);

        response.add("errors", errors);
        response.addProperty("engine_event_offset", 0);
        return new Result(response.toString(), false);
    }

    private static JsonObject baseResponse(String requestId) {
        JsonObject response = new JsonObject();
        response.addProperty("protocol_version", XmageProvider.PROTOCOL_VERSION);
        response.addProperty("request_id", requestId);
        return response;
    }

    private static String stringValue(JsonObject object, String property) {
        if (!object.has(property) || object.get(property).isJsonNull()) {
            return "";
        }
        return object.get(property).getAsString();
    }

    private static String exceptionMessage(Exception exc) {
        return exc.getClass().getSimpleName() + ": " + exc.getMessage();
    }
}
