package org.commanderlab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mage.abilities.SpellAbility;
import mage.abilities.costs.Cost;
import mage.abilities.costs.common.PayLifeCost;
import mage.abilities.costs.common.PayVariableLifeCost;
import mage.cards.Card;
import mage.constants.Zone;
import mage.game.Game;
import mage.players.Player;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

/**
 * #747: two casts the engine itself reverses, which the bridge used to report
 * as XMAGE_ACTION_EXECUTION_FAILED and so ended owner-collection coverage games.
 *
 * <p>1. Fire Covenant (Oracle): "As an additional cost to cast this spell, pay X
 * life. Fire Covenant deals X damage divided as you choose among any number of
 * target creatures." X may be announced up to the caster's life total. A
 * painland used to pay the mana ("deals 1 damage to you") lowers the life total
 * below X before the life is paid; CR 119.4 forbids paying more life than you
 * have, the cost is not paid (CR 118.3), and {@code PlayerImpl.cast} restores
 * its bookmark (CR 601.2e).</p>
 *
 * <p>2. Resculpt (Oracle): "Exile target artifact or creature." When no target
 * is legal for the spell on the stack, {@code Targets.chooseTargets} skips the
 * target without asking and the cast is reversed before any choice; XMage's
 * playable check, which reads the card in hand, can still offer it (an
 * opponent's "creatures you control can't be the targets of blue or black
 * spells this turn").</p>
 */
class XmageFullGameEngineReversalTest {

    @Test
    void xLifeThatAPainlandMadeUnpayableIsReversedNotFailed() {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Fire Covenant", 0, Zone.HAND));
        objects.add(XmageMultiplayerScenario.obj("P1", "Sulfurous Springs", 1, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P1", "Sulfurous Springs", 2, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P1", "Sulfurous Springs", 3, Zone.BATTLEFIELD));
        objects.add(XmageMultiplayerScenario.obj("P2", "Hill Giant", 0, Zone.BATTLEFIELD));
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start(
                "issue747-x-life-painland", 2, "P1", objects);
        Game game = s.session.restorationGame();
        Player p1 = s.seats.get("P1");
        int life = p1.getLife();
        XmageActualCardCorpusTest.Started started =
                new XmageActualCardCorpusTest.Started(s.session, s.seats, null);

        boolean reachedPayment = false;
        s.submit(s.action("activate_ability", "Cast Fire Covenant"));
        for (int i = 0; i < 40; i++) {
            JsonObject payload = s.session.pendingDecisionPayload();
            assertTrue(payload.get("failure").isJsonNull(),
                    "the reversal must not end the game: " + payload.get("failure"));
            String cls = s.decisionClass();
            if ("priority".equals(cls)) {
                break;
            }
            switch (cls) {
                case "announce_x", "numeric" ->
                        // all of the caster's life: legal now, unpayable after one point of pain
                        XmageActualCardCorpusTest.submitNumeric(started, "issue747-x-" + i, life);
                case "target_amount" -> {
                    JsonObject context = payload.getAsJsonObject("decision").getAsJsonObject("context");
                    int remaining = context.get("amount_remaining").getAsInt();
                    s.session.submitAction(targetAmountAction(s, remaining));
                }
                case "mana_payment" -> {
                    reachedPayment = true;
                    String unpaid = payload.getAsJsonObject("decision").getAsJsonObject("context")
                            .get("unpaid_mana").getAsString();
                    // Pay {R} and {B} with the painful abilities, the generic {1}
                    // with whatever the pool holds.
                    String colour = unpaid.contains("{R}") ? "{R}" : unpaid.contains("{B}") ? "{B}" : null;
                    // Mana already in the pool is spent first.
                    JsonObject pain = s.action("pay_cost", "from pool");
                    for (JsonElement e : s.session.legalActionsPayload().getAsJsonArray("actions")) {
                        if (pain != null) {
                            break;
                        }
                        JsonObject a = e.getAsJsonObject();
                        String label = a.getAsJsonObject("metadata").get("label").getAsString();
                        if (label.contains("Sulfurous Springs") && label.contains("damage")
                                && (colour == null || label.contains("Add " + colour))) {
                            pain = a;
                        }
                    }
                    assertNotNull(pain, "a painful Sulfurous Springs ability is offered: " + s.labels());
                    s.submit(pain);
                }
                default -> fail("unexpected " + cls + " " + s.labels() + " " + s.prompt());
            }
        }
        assertTrue(reachedPayment, "the cast reached its mana payment");
        assertEquals("priority", s.decisionClass(), "the same player is asked again");
        assertEquals("P1", s.actor(), "P1 keeps priority");
        assertEquals(life, p1.getLife(), "the rewind returned the pain and paid no life");
        assertTrue(p1.getHand().getCards(game).stream().anyMatch(c -> "Fire Covenant".equals(c.getName())),
                "Fire Covenant is back in hand");
        assertTrue(game.getStack().isEmpty(), "nothing was left on the stack");
    }

    /**
     * #2679: Nissa, Ascended Animist ({3}{G}{G}{G/P}{G/P}) with 2 life. "Pay 2
     * life" is legal when it is announced; one point of pain in the mana step
     * makes it unpayable, and the engine takes the cast back.
     */
    @Test
    void phyrexianLifeThatAPainlandMadeUnpayableIsReversedNotFailed() {
        XmageMultiplayerScenario s = castNissa("issue2679-pain", 2, 1);
        Game game = s.session.restorationGame();
        assertEquals("priority", s.decisionClass(), "the same player is asked again");
        assertEquals("P1", s.actor(), "P1 keeps priority");
        assertEquals(2, s.seats.get("P1").getLife(), "the rewind returned the pain and paid no life");
        assertTrue(s.seats.get("P1").getHand().getCards(game).stream()
                .anyMatch(c -> "Nissa, Ascended Animist".equals(c.getName())), "Nissa is back in hand");
        assertTrue(game.getStack().isEmpty(), "nothing was left on the stack");
    }

    /** Control: with 4 life the pain and the 2 life are both paid. */
    @Test
    void phyrexianLifeThatIsStillPayableCompletes() {
        XmageMultiplayerScenario s = castNissa("issue2679-control", 4, 1);
        assertEquals(1, s.seats.get("P1").getLife(), "one point of pain and two life were paid");
    }

    /** Both symbols paid with life: the first payment is made, the second is one life short. */
    @Test
    void secondPhyrexianLifeThatAPainlandMadeUnpayableIsReversedNotFailed() {
        XmageMultiplayerScenario s = castNissa("issue2679-both", 4, 2);
        assertEquals("priority", s.decisionClass(), "the same player is asked again");
        assertEquals(4, s.seats.get("P1").getLife(), "the rewind returned the pain and the first payment");
        assertTrue(s.session.restorationGame().getStack().isEmpty(), "nothing was left on the stack");
    }

    /** Vault Skirge ({1}{B/P}) cast from the graveyard with Lurrus goes back to the graveyard. */
    @Test
    void phyrexianLifeOfACastFromTheGraveyardIsReversedNotFailed() {
        XmageMultiplayerScenario s = castPayingLife("issue2679-graveyard", 2, 1, "Cast Vault Skirge", List.of(
                XmageMultiplayerScenario.obj("P1", "Vault Skirge", 0, Zone.GRAVEYARD),
                XmageMultiplayerScenario.obj("P1", "Lurrus of the Dream-Den", 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P1", "Sulfurous Springs", 0, Zone.BATTLEFIELD)));
        Game game = s.session.restorationGame();
        assertEquals("priority", s.decisionClass(), "the same player is asked again");
        assertEquals(2, s.seats.get("P1").getLife(), "the rewind returned the pain and paid no life");
        assertTrue(s.seats.get("P1").getGraveyard().getCards(game).stream()
                .anyMatch(c -> "Vault Skirge".equals(c.getName())), "Vault Skirge is back in the graveyard");
        assertTrue(game.getStack().isEmpty(), "nothing was left on the stack");
    }

    /**
     * #2686: the same with an ability. Lashwrithe's Equip {B/P}{B/P} with 2 life: 2 life for one
     * symbol, then the painland's point of damage for the other (Tekuthal stopped a real game so).
     */
    @Test
    void phyrexianLifeOfAnAbilityThatAPainlandMadeUnpayableIsReversedNotFailed() {
        XmageMultiplayerScenario s = equipLashwrithe("issue2686-pain", 2);
        assertEquals("priority", s.decisionClass(), "the same player is asked again");
        assertEquals("P1", s.actor(), "P1 keeps priority");
        assertEquals(2, s.seats.get("P1").getLife(), "the rewind returned the pain and paid no life");
        assertTrue(s.session.restorationGame().getStack().isEmpty(), "nothing was left on the stack");
    }

    /** Control: with 4 life the pain and the 2 life are both paid. */
    @Test
    void phyrexianLifeOfAnAbilityThatIsStillPayableCompletes() {
        XmageMultiplayerScenario s = equipLashwrithe("issue2686-control", 4);
        assertEquals(1, s.seats.get("P1").getLife(), "one point of pain and two life were paid");
        assertFalse(s.session.restorationGame().getStack().isEmpty(), "the ability is on the stack");
    }

    private static XmageMultiplayerScenario equipLashwrithe(String tag, int life) {
        return castPayingLife(tag, life, 1, "Equip", List.of(
                XmageMultiplayerScenario.obj("P1", "Lashwrithe", 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P1", "Grizzly Bears", 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P1", "Sulfurous Springs", 0, Zone.BATTLEFIELD)));
    }

    private static XmageMultiplayerScenario castNissa(String tag, int life, int lifePayments) {
        List<XmageNativeStateRestoration.RequestedObject> objects = new ArrayList<>();
        objects.add(XmageMultiplayerScenario.obj("P1", "Nissa, Ascended Animist", 0, Zone.HAND));
        objects.add(XmageMultiplayerScenario.obj("P1", "Karplusan Forest", 0, Zone.BATTLEFIELD));
        for (int i = 0; i < 5; i++) {
            objects.add(XmageMultiplayerScenario.obj("P1", "Forest", i, Zone.BATTLEFIELD));
        }
        return castPayingLife(tag, life, lifePayments, "Cast Nissa, Ascended Animist", objects);
    }

    /** Takes the action, answers Yes to that many "pay 2 life" and taps the painland first. */
    private static XmageMultiplayerScenario castPayingLife(String tag, int life, int lifePayments, String action,
                                                           List<XmageNativeStateRestoration.RequestedObject> objects) {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start(tag, 2, "P1", objects);
        s.seats.get("P1").setLife(life, s.session.restorationGame(), null);
        XmageFullGameUnchoosableCostTest.refreshOffers(s);
        s.submit(s.action("activate_ability", action));
        int asked = 0;
        for (int i = 0; i < 40; i++) {
            assertTrue(s.session.pendingDecisionPayload().get("failure").isJsonNull(),
                    "the reversal must not end the game: " + s.session.pendingDecisionPayload().get("failure"));
            switch (s.decisionClass()) {
                case "choose_use" -> s.submit(s.action("structural_decision", asked++ < lifePayments ? "Yes" : "No"));
                case "target" -> s.submit(s.action("choose_targets", "Grizzly Bears"));
                case "mana_payment" -> {
                    JsonObject pay = s.action("pay_cost", "from pool");
                    for (String source : List.of("deals 1 damage", "Forest")) {
                        pay = pay != null ? pay : s.action("pay_cost", source);
                    }
                    assertNotNull(pay, "a land is offered: " + s.labels());
                    s.submit(pay);
                }
                default -> {
                    assertTrue(asked >= lifePayments, "the Phyrexian mana was asked for");
                    return s;
                }
            }
        }
        return fail("the cast did not end");
    }

    @Test
    void unpayableXLifeGuardsRejectEachBrokenFact() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("issue747-x-life-guards", 2, "P1",
                List.of(XmageMultiplayerScenario.obj("P1", "Fire Covenant", 0, Zone.HAND)));
        Game game = s.session.restorationGame();
        XmageFullGamePlayer player = (XmageFullGamePlayer) s.seats.get("P1");
        SpellAbility spell = spellInHand(s, game, "Fire Covenant");
        // What AbilityImpl.activate leaves when the life cost failed: X announced
        // and the variable cost marked paid, the fixed PayLifeCost before it unpaid,
        // the mana paid.
        int x = player.getLife();
        PayVariableLifeCost variable = null;
        for (Cost cost : spell.getCosts()) {
            if (cost instanceof PayVariableLifeCost v) {
                variable = v;
            }
        }
        assertNotNull(variable, "Fire Covenant has a variable life cost");
        spell.addCost(new PayLifeCost(x), spell.getCosts().indexOf(variable));
        variable.setAmount(x, x, false);
        variable.setPaid();
        spell.getManaCostsToPay().setPaid();
        player.recordPaidSpellAbilityForBoundaryTest(spell);

        player.recordLifeAfterSpellManaPaymentForBoundaryTest(x - 1);
        assertTrue(player.reversedUnpayableLifeCost(spell, game, Zone.HAND),
                "X above the life left after the mana step is the engine-evidenced reversal");

        player.recordLifeAfterSpellManaPaymentForBoundaryTest(x);
        assertFalse(player.reversedUnpayableLifeCost(spell, game, Zone.HAND),
                "X the caster could still pay is not this reversal");

        player.recordLifeAfterSpellManaPaymentForBoundaryTest(x - 1);
        assertFalse(player.reversedUnpayableLifeCost(spell, game, Zone.COMMAND),
                "a card that is not back where it was cast from was not rewound");

        player.recordLifeAfterSpellManaPaymentForBoundaryTest(null);
        assertFalse(player.reversedUnpayableLifeCost(spell, game, Zone.HAND),
                "no recorded payment-time life, no evidence");

        player.recordLifeAfterSpellManaPaymentForBoundaryTest(x - 1);
        player.recordPaidSpellAbilityForBoundaryTest(null);
        assertFalse(player.reversedUnpayableLifeCost(spell, game, Zone.HAND),
                "no engine payment of this spell, no evidence");
    }

    @Test
    void aCastRefusedBeforeAnyChoiceIsReversedOnlyWithAllItsFacts() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("issue747-before-any-choice", 2, "P1",
                List.of(XmageMultiplayerScenario.obj("P1", "Resculpt", 0, Zone.HAND),
                        XmageMultiplayerScenario.obj("P1", "Divination", 1, Zone.HAND)));
        Game game = s.session.restorationGame();
        XmageFullGamePlayer player = (XmageFullGamePlayer) s.seats.get("P1");
        SpellAbility resculpt = spellInHand(s, game, "Resculpt");
        long decisions = player.decisionCountForBoundaryTest();
        int stack = game.getStack().size();

        assertTrue(player.reversedBeforeAnyChoice(resculpt, game, Zone.HAND, stack, decisions),
                "required target unchosen, nothing asked, card and stack as before: a reversal");
        assertFalse(player.reversedBeforeAnyChoice(resculpt, game, Zone.HAND, stack, decisions - 1),
                "a decision was handed to the pilot during the attempt");
        assertFalse(player.reversedBeforeAnyChoice(resculpt, game, Zone.GRAVEYARD, stack, decisions),
                "the card is not back where the cast started");
        assertFalse(player.reversedBeforeAnyChoice(resculpt, game, Zone.HAND, stack + 1, decisions),
                "the stack is not what it was");
        assertFalse(player.reversedBeforeAnyChoice(
                        spellInHand(s, game, "Divination"), game, Zone.HAND, stack, decisions),
                "a spell without a required target cannot be refused for want of one");
        player.recordPaidSpellAbilityForBoundaryTest(resculpt);
        assertFalse(player.reversedBeforeAnyChoice(resculpt, game, Zone.HAND, stack, decisions),
                "the engine reached the mana step, so it did not stop before any choice");
    }

    /**
     * #815: Blinding Beam with Entwine paid. {@code EntwineAbility.changeModes}
     * forces every mode; with no creature to tap the engine cannot select them
     * and reverses the cast without a mode decision (the bridge only saw the
     * Yes answer, which the test records the way chooseBoolean does).
     */
    @Test
    void anEntwinedCastWithAnUnchoosableModeIsReversedOnlyWithAllItsFacts() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("issue815-entwine-modes", 2, "P1",
                List.of(XmageMultiplayerScenario.obj("P1", "Blinding Beam", 0, Zone.HAND),
                        XmageMultiplayerScenario.obj("P1", "Resculpt", 1, Zone.HAND)));
        Game game = s.session.restorationGame();
        XmageFullGamePlayer player = (XmageFullGamePlayer) s.seats.get("P1");
        SpellAbility beam = spellInHand(s, game, "Blinding Beam");
        int stack = game.getStack().size();

        assertFalse(player.reversedUnsatisfiableModeCount(beam, game, Zone.HAND, stack),
                "the pilot accepted no optional cost");
        player.recordAcceptedOptionalCostForBoundaryTest(beam);
        assertTrue(player.reversedUnsatisfiableModeCount(beam, game, Zone.HAND, stack),
                "Entwine accepted, a mode without a choosable target, nothing else asked, card and stack as before");
        assertFalse(player.reversedUnsatisfiableModeCount(beam, game, Zone.GRAVEYARD, stack),
                "the card is not back where the cast started");
        assertFalse(player.reversedUnsatisfiableModeCount(beam, game, Zone.HAND, stack + 1),
                "the stack is not what it was");
        assertFalse(player.reversedUnsatisfiableModeCount(
                        spellInHand(s, game, "Resculpt"), game, Zone.HAND, stack),
                "another card than the one whose prompt was accepted");
        player.recordModeChoiceRequestedForBoundaryTest(true);
        assertFalse(player.reversedUnsatisfiableModeCount(beam, game, Zone.HAND, stack),
                "the pilot was asked for a mode, so the failure is not the engine's own");
        player.recordModeChoiceRequestedForBoundaryTest(false);
        player.recordPaidSpellAbilityForBoundaryTest(beam);
        assertFalse(player.reversedUnsatisfiableModeCount(beam, game, Zone.HAND, stack),
                "the engine reached the mana step");
    }

    /**
     * Purify the Grave ("Exile target card from a graveyard", Flashback {W}) with
     * no other card in any graveyard: the playable check reads the card in the
     * graveyard, where it is itself a legal target, and offers the flashback cast.
     * On the stack it is not in a graveyard, so no target is legal and the engine
     * reverses the cast before asking anything (CR 601.2c) -- the same reversal as
     * Resculpt, started from the graveyard. It used to end the game (coverage
     * sweep run 38958475012, pod chulane/gitrog/juri/korvold, seed 17).
     */
    @Test
    void aFlashbackCastWithNoTargetOutsideItselfIsReversedNotFailed() {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("flashback-self-target", 2, "P1",
                List.of(XmageMultiplayerScenario.obj("P1", "Purify the Grave", 0, Zone.GRAVEYARD),
                        XmageMultiplayerScenario.obj("P1", "Plains", 1, Zone.BATTLEFIELD)));
        Game game = s.session.restorationGame();
        int replacementEffectsBefore = game.getContinuousEffects().getReplacementEffects().size();

        s.submit(s.action("activate_ability", "Flashback"));

        JsonObject payload = s.session.pendingDecisionPayload();
        assertTrue(payload.get("failure").isJsonNull(),
                "the reversal must not end the game: " + payload.get("failure"));
        assertEquals("priority", s.decisionClass(), "the same player is asked again");
        assertEquals("P1", s.actor(), "P1 keeps priority");
        assertTrue(game.getStack().isEmpty(), "nothing was left on the stack");
        assertTrue(s.seats.get("P1").getGraveyard().getCards(game).stream()
                        .anyMatch(c -> "Purify the Grave".equals(c.getName())),
                "Purify the Grave is still in the graveyard");
        assertEquals(replacementEffectsBefore, game.getContinuousEffects().getReplacementEffects().size(),
                "a reversed cast leaves no replacement effect behind (the guard only reads)");
    }

    private static SpellAbility spellInHand(XmageMultiplayerScenario s, Game game, String name) {
        for (Card card : s.seats.get("P1").getHand().getCards(game)) {
            if (name.equals(card.getName())) {
                return card.getSpellAbility();
            }
        }
        throw new AssertionError(name + " must be in P1's hand");
    }

    /** The only offered target with the whole remaining amount. */
    private static JsonObject targetAmountAction(XmageMultiplayerScenario s, int amount) {
        JsonObject legal = s.session.legalActionsPayload();
        JsonObject pending = s.session.pendingDecisionPayload().getAsJsonObject("decision");
        JsonElement first = legal.getAsJsonArray("actions").get(0);
        String optionId = first.getAsJsonObject().getAsJsonObject("metadata").get("option_id").getAsString();
        String decisionId = pending.get("decision_id").getAsString();
        JsonObject proposal = new JsonObject();
        proposal.addProperty("proposal_id", "issue747-share");
        proposal.addProperty("actor_id", legal.get("actor_id").getAsString());
        proposal.addProperty("legal_action_id", decisionId + ":" + optionId);
        proposal.addProperty("action_type", "choose_targets");
        proposal.add("target_ids", new com.google.gson.JsonArray());
        proposal.add("selected_modes", new com.google.gson.JsonArray());
        JsonObject choices = new JsonObject();
        choices.addProperty("decision_id", decisionId);
        choices.addProperty("decision_offset", pending.get("decision_offset").getAsLong());
        com.google.gson.JsonArray selected = new com.google.gson.JsonArray();
        selected.add(optionId);
        choices.add("selected_option_ids", selected);
        choices.addProperty("numeric_choice", amount);
        choices.add("ordering", new com.google.gson.JsonArray());
        proposal.add("choices", choices);
        return proposal;
    }
}
