package org.commanderlab.xmage;

import com.google.gson.JsonObject;
import mage.game.Game;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Audit 2026-12-04 (the livelock class of Lab #1628): the engine asks for a defender's blocks
 * again after every declaration it rejects (CR 509.1c). The bridge bounds those rounds per
 * defender and combat (one declare-blockers step): past {@link XmageFullGamePlayer#MAX_BLOCK_DECLARATION_ROUNDS} the game
 * ends with the classified failure BLOCKER_REASK_LIMIT; the bridge never answers for the seat.
 *
 * <p>The cap is tested at the counter, on a real restored game: with the pinned engine no
 * card scenario we know of keeps asking (the menace case of #1628, which did, is fixed in the
 * pin and is {@code XmageMultiplayerMenaceMustBlockTest}), so the end-to-end path to the limit
 * is {@code UNKNOWN}, not covered.</p>
 */
class XmageMultiplayerBlockerReaskLimitTest {

    @Test
    void theRoundsOfOneDefenderAndCombatAreBoundedAndOnlyThatPairIsCounted() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(new XmageNativeStateRestoration.RequestedObject(
                "obj:bf-P2-0-GrizzlyBears", "Grizzly Bears", "P2", "P2",
                mage.constants.Zone.BATTLEFIELD, false));
        XmageActualCardCorpusTest.Started started =
                XmageActualCardCorpusTest.start("blocker-reask-limit", 3, objects);
        XmageFullGameSession session = started.session();
        Game game = session.restorationGame();
        Player seat = started.seats().get("P2");
        assertTrue(seat instanceof XmageFullGamePlayer, "the seat is the bridge's own player");
        XmageFullGamePlayer p2 = (XmageFullGamePlayer) seat;
        UUID p2Id = p2.getId();
        UUID p3Id = started.seats().get("P3").getId();

        for (int round = 1; round <= XmageFullGamePlayer.MAX_BLOCK_DECLARATION_ROUNDS; round++) {
            int at = round;
            assertDoesNotThrow(() -> p2.noteBlockDeclarationRound(game, p2Id),
                    "round " + at + " is within the bound");
        }
        // another defender in the same turn has its own count
        assertDoesNotThrow(() -> p2.noteBlockDeclarationRound(game, p3Id));

        // the next combat phase of the same turn is a new declare-blockers step: a new count.
        // Checked before the limit is hit: the classified failure wakes the game thread, which
        // then ends the game and may replace or advance the state this test reads.
        game.getState().increaseStepNum();
        for (int round = 1; round <= XmageFullGamePlayer.MAX_BLOCK_DECLARATION_ROUNDS; round++) {
            int at = round;
            assertDoesNotThrow(() -> p2.noteBlockDeclarationRound(game, p2Id),
                    "an extra combat phase starts a new count, round " + at);
        }

        XmageFullGameDecisionController.DecisionException stop = assertThrows(
                XmageFullGameDecisionController.DecisionException.class,
                () -> p2.noteBlockDeclarationRound(game, p2Id));
        assertTrue(stop.getMessage().contains("BLOCKER_REASK_LIMIT"), stop.getMessage());

        JsonObject payload = session.pendingDecisionPayload();
        assertTrue(payload.has("failure") && !payload.get("failure").isJsonNull(),
                "the game is failed closed: " + payload);
        assertTrue(payload.getAsJsonObject("failure").toString().contains("BLOCKER_REASK_LIMIT"),
                "the failure names the limit: " + payload.get("failure"));
    }
}
