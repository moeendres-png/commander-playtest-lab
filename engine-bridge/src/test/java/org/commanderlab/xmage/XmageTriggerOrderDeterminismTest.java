package org.commanderlab.xmage;

import mage.abilities.Ability;
import mage.abilities.TriggeredAbility;
import mage.abilities.TriggeredAbilityImpl;
import mage.abilities.effects.common.GainLifeEffect;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.events.GameEvent;
import mage.game.permanent.Permanent;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;

class XmageTriggerOrderDeterminismTest {

    private static final class StubTrigger extends TriggeredAbilityImpl {
        private final String customRule;

        StubTrigger(UUID sourceId, String customRule) {
            super(Zone.BATTLEFIELD, new GainLifeEffect(1), false);
            this.setSourceId(sourceId);
            this.customRule = customRule;
        }

        StubTrigger(final StubTrigger ability) {
            super(ability);
            this.customRule = ability.customRule;
        }

        @Override
        public StubTrigger copy() {
            return new StubTrigger(this);
        }

        @Override
        public boolean checkEventType(GameEvent event, Game game) {
            return false;
        }

        @Override
        public boolean checkTrigger(GameEvent event, Game game) {
            return false;
        }

        @Override
        public String getRule() {
            return customRule;
        }
    }

    @Test
    void sortTriggeredAbilitiesBreaksTiesDeterministicallyRegardlessOfInputOrder() throws Exception {
        XmageMultiplayerScenario s = XmageMultiplayerScenario.start("trigger-order-det", 2, "P1", List.of(
                XmageMultiplayerScenario.obj("P1", "Forest", 0, Zone.BATTLEFIELD),
                XmageMultiplayerScenario.obj("P2", "Island", 0, Zone.BATTLEFIELD)));
        Game game = s.session.restorationGame();
        List<Permanent> perms = new ArrayList<>(game.getBattlefield().getAllPermanents());
        UUID idA = perms.get(0).getId();
        UUID idB = perms.get(1).getId();

        TriggeredAbility alpha = new StubTrigger(idB, "Alpha trigger");
        TriggeredAbility beta = new StubTrigger(idA, "Beta trigger");

        List<TriggeredAbility> forward = XmageFullGamePlayer.sortTriggeredAbilities(List.of(alpha, beta), game);
        List<TriggeredAbility> reversed = XmageFullGamePlayer.sortTriggeredAbilities(List.of(beta, alpha), game);

        assertEquals(2, forward.size());
        assertEquals(
                forward.stream().map(Ability::getRule).toList(),
                reversed.stream().map(Ability::getRule).toList()
        );
    }
}
