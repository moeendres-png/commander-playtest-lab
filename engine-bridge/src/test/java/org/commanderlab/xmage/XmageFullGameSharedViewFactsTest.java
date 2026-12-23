package org.commanderlab.xmage;

import com.google.gson.JsonObject;
import mage.cards.Card;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * #2485: the views of one decision read viewer-independent facts from the engine once. A view
 * built from shared facts must equal the view built alone, whoever was served first, and must
 * not carry what only another viewer may see.
 */
class XmageFullGameSharedViewFactsTest {

    private static XmageNativeStateRestoration.RequestedObject object(
            String owner, String card, Zone zone, int index) {
        return new XmageNativeStateRestoration.RequestedObject(
                "obj:" + zone + "-" + owner + "-" + index + "-" + card.replace(' ', '-'),
                card, owner, owner, zone, false);
    }

    private static XmageActualCardCorpusTest.Started table(String tag) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        int index = 0;
        for (String owner : List.of("P1", "P2")) {
            objects.add(object(owner, "Grizzly Bears", Zone.BATTLEFIELD, index++));
            objects.add(object(owner, "Command Tower", Zone.BATTLEFIELD, index++));
            objects.add(object(owner, "Birds of Paradise", Zone.BATTLEFIELD, index++));
            objects.add(object(owner, "Plains", Zone.EXILED, index++));
            objects.add(object(owner, "Plains", Zone.EXILED, index++));
            objects.add(object(owner, "Island", Zone.EXILED, index++));
        }
        return XmageActualCardCorpusTest.start(tag, 4, objects);
    }

    @Test
    void sharedFactsGiveEveryViewerTheViewItWouldGetAlone() {
        XmageActualCardCorpusTest.Started started = table("shared-view-facts");
        Game game = started.session().restorationGame();
        Map<String, Player> seats = started.session().restorationSeats();
        for (Permanent permanent : game.getBattlefield().getAllActivePermanents()) {
            if ("Command Tower".equals(permanent.getName())) {
                permanent.setTapped(permanent.isControlledBy(seats.get("P1").getId()));
            }
        }
        JsonObject publicAlone = XmageFullGameStateRedactor.publicView(game);
        assertTrue(publicAlone.toString().contains("Birds of Paradise"), "the table is in the view");
        assertTrue(publicAlone.toString().contains("\"exile\":[{"), "exiled cards are in the view");
        for (Player first : seats.values()) {
            XmageFullGameStateRedactor.SharedFacts facts = new XmageFullGameStateRedactor.SharedFacts();
            XmageFullGameStateRedactor.actorView(game, first, facts);
            for (Player viewer : seats.values()) {
                assertEquals(
                        XmageFullGameStateRedactor.actorView(game, viewer).toString(),
                        XmageFullGameStateRedactor.actorView(game, viewer, facts).toString(),
                        viewer.getName() + " after " + first.getName());
            }
            assertEquals(publicAlone.toString(),
                    XmageFullGameStateRedactor.publicView(game, facts).toString(),
                    "public view after " + first.getName());
        }
    }

    @Test
    void sharedFactsDoNotCarryAFaceDownIdentityToAnotherViewer() {
        XmageActualCardCorpusTest.Started started = table("shared-view-face-down");
        Game game = started.session().restorationGame();
        Map<String, Player> seats = started.session().restorationSeats();
        Player owner = seats.get("P1");
        Permanent hidden = game.getBattlefield().getAllActivePermanents(owner.getId()).stream()
                .filter(permanent -> "Grizzly Bears".equals(permanent.getName()))
                .findFirst().orElseThrow();
        UUID hiddenId = hidden.getId();
        Card exiled = game.getExile().getCardsOwned(game, owner.getId()).stream()
                .filter(card -> "Island".equals(card.getName()))
                .findFirst().orElseThrow();
        hidden.setFaceDown(true, game);
        exiled.setFaceDown(true, game);

        XmageFullGameStateRedactor.SharedFacts facts = new XmageFullGameStateRedactor.SharedFacts();
        String ownView = permanent(XmageFullGameStateRedactor.actorView(game, owner, facts), hiddenId);
        assertTrue(ownView.contains("private_identity"), "the controller may look at it: " + ownView);

        JsonObject other = XmageFullGameStateRedactor.actorView(game, seats.get("P2"), facts);
        JsonObject open = XmageFullGameStateRedactor.publicView(game, facts);
        for (JsonObject view : List.of(other, open)) {
            assertFalse(permanent(view, hiddenId).contains("private_identity"), "identity leaked");
            assertFalse(view.toString().contains(exiled.getId().toString()), "face-down exile leaked");
        }
        assertEquals(XmageFullGameStateRedactor.actorView(game, seats.get("P2")).toString(),
                other.toString());
        assertEquals(XmageFullGameStateRedactor.publicView(game).toString(), open.toString());
    }

    @Test
    void paddedKeysEqualTheFormatTheyReplace() {
        for (int value : new int[]{0, 1, -1, 7, 99, -9_999_999, -10_000_000, -10_000_001,
                89_999_999, 90_000_000, Integer.MAX_VALUE, Integer.MIN_VALUE}) {
            assertEquals(String.format("%08d", value + 10_000_000), XmageStableOrder.padded(value),
                    "value " + value);
        }
    }

    private static String permanent(JsonObject view, UUID id) {
        for (var player : view.getAsJsonArray("players")) {
            for (var item : player.getAsJsonObject().getAsJsonArray("battlefield")) {
                if (id.toString().equals(item.getAsJsonObject().get("object_id").getAsString())) {
                    return item.toString();
                }
            }
        }
        throw new AssertionError("permanent is not in the view: " + id);
    }
}
