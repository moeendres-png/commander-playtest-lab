package org.commanderlab.xmage;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.concurrent.CountDownLatch;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * #662 SLOT-06: {@code shutdown_game} on the full-game production lane.
 *
 * <p>Shutdown ends the native game, stops decision intake and ends the engine
 * thread; every later decision read, submission or concession is refused with a
 * typed {@code FULL_GAME_SHUT_DOWN} error, a second shutdown is refused, and the
 * engine process itself still answers (its own shutdown still works).</p>
 */
class XmageFullGameShutdownGameTest {

    @Test
    void shutdownEndsTheGameAndRefusesLaterDecisions() throws Exception {
        XmageFullGameSession session = FullGameTestPilot.realDeckSession("issue662-shutdown", 2, 6650L);
        FullGameTestPilot.play(session, 40);
        JsonObject frame = session.legalActionsPayload();
        JsonObject proposal = FullGameTestPilot.choose(frame);

        JsonObject result = session.shutdownGame();
        assertTrue(result.get("shut_down").getAsBoolean());
        assertFalse(result.get("engine_thread_alive").getAsBoolean());
        assertTrue(result.get("game_over").getAsBoolean());

        JsonObject bound = new JsonObject();
        bound.addProperty("actor_id", frame.get("actor_id").getAsString());
        bound.addProperty("decision_class", frame.get("decision_class").getAsString());
        for (Runnable refused : new Runnable[] {
                session::legalActionsPayload,
                () -> session.legalActionsPayload(bound),
                () -> session.submitAction(proposal),
                () -> session.concedeOfferPayload(frame.get("actor_id").getAsString()),
                session::shutdownGame}) {
            XmageFullGameDecisionController.DecisionException failure = assertThrows(
                    XmageFullGameDecisionController.DecisionException.class, refused::run);
            assertTrue(failure.getMessage().startsWith("FULL_GAME_SHUT_DOWN"), failure.getMessage());
        }
        // The result and the public log stay readable after the shutdown.
        assertTrue(session.eventLogPayload(0).get("latest_offset").getAsInt() > 0);
    }

    /** R7-11: a shutdown that timed out has not ended the game, so the next one must not start. */
    @Test
    void aTimedOutShutdownIsNotReportedAsShutDown() throws Exception {
        XmageFullGameSession session = FullGameTestPilot.realDeckSession("shutdown-timeout", 2, 6651L);
        FullGameTestPilot.play(session, 5);
        Field engineThread = XmageFullGameSession.class.getDeclaredField("engineThread");
        engineThread.setAccessible(true);
        Thread real = (Thread) engineThread.get(session);
        CountDownLatch release = new CountDownLatch(1);
        Thread stuck = new Thread(() -> {
            try {
                release.await();
            } catch (InterruptedException exc) {
                Thread.currentThread().interrupt();
            }
        });
        stuck.setDaemon(true);
        stuck.start();
        engineThread.set(session, stuck);
        try {
            // The pending interrupt ends the join at once instead of after the full timeout.
            Thread.currentThread().interrupt();
            XmageFullGameDecisionController.DecisionException failure = assertThrows(
                    XmageFullGameDecisionController.DecisionException.class, session::shutdownGame);
            assertTrue(Thread.interrupted(), "the interrupt is kept for the caller");
            assertTrue(failure.getMessage().startsWith("FULL_GAME_SHUTDOWN_TIMEOUT"), failure.getMessage());
            assertFalse(session.isShutDown(), "the engine thread still runs");
            assertThrows(XmageFullGameDecisionController.DecisionException.class,
                    session::legalActionsPayload, "no decision is taken in after the request");
        } finally {
            release.countDown();
            real.join(10_000);
        }
    }

    @Test
    void bridgeShutdownGameKeepsTheEngineUp() {
        XmageFullGameJsonlBridge bridge = new XmageFullGameJsonlBridge();
        JsonObject before = response(bridge, "shutdown_game");
        assertFalse(before.get("success").getAsBoolean(), "no game to shut down yet");
        JsonObject engine = response(bridge, "shutdown_engine");
        assertTrue(engine.get("success").getAsBoolean());
        assertEquals(true, engine.getAsJsonObject("payload").get("shutdown").getAsBoolean());
    }

    private static JsonObject response(XmageFullGameJsonlBridge bridge, String type) {
        JsonObject request = new JsonObject();
        request.addProperty("protocol_version", XmageProvider.PROTOCOL_VERSION);
        request.addProperty("request_id", "issue662-" + type);
        request.addProperty("message_type", type);
        request.add("payload", new JsonObject());
        return JsonParser.parseString(bridge.handle(request.toString()).json()).getAsJsonObject();
    }
}
