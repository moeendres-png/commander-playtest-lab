# Commander practice and Studio pilot review, first pass

Source lock: main `233f5f8e40bf45318c951f8545a9353aaf8abd92`; review also checked the exact #2197 overlay `3f5a1ccd0c7a53ab5ffcbaf294174ae61c6dde43`. This is a read-only review and research note, not a release or a claim that the pilots play optimally.

## What matters for this project

- [Wizards’ Commander format](https://magic.wizards.com/en/formats/commander): 100 cards including the commander, singleton with exceptions, colour identity, 40 starting life, commander tax from the command zone, and 21 combat damage from the same commander to the same player. Commander damage is not a synonym for all damage a commander deals or for net life change. Wizards lists 3–5 players; our 6–8-seat experience is a deliberate large-table configuration, and the large-table outcomes should stand on their own. PLAY stays through six; SIMULATE through eight per project policy.
- [Comprehensive Rules](https://magic.wizards.com/en/rules): priority and simultaneous-choice ordering are not the same; APNAP, response windows, state-based actions and a player leaving the game matter to the presentation. Life is a measurement, not a player-status flag. Platinum Angel is a useful stress case for the normal loss-at-zero action and “can't” taking precedence. XMage alone adjudicates. The Studio can explain what was observed, not reconstruct legal moves or invent missing data.
- [Wizards on multiplayer design](https://magic.wizards.com/en/news/making-magic/the-joy-of-others) and [Brackets update](https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-february-9-2026): where to use removal and whom to attack are different decisions in a free-for-all; merely being lowest in life does not make someone the urgent threat. Brackets describe expectations for a pregame conversation, not a neutral measured deck rating. Do not model table deals as if intentions were public facts.
- [Chulane release notes](https://magic.wizards.com/en/news/feature/throne-eldraine-release-notes-2019-09-20): the draw/land trigger is on **casting** a creature, resolves before it even if the spell is countered, and putting a land onto the battlefield this way is not the normal land play. Good Chulane pilots need enough early green and later white/blue, a credible path without the commander, and a way to turn resource advantage into a finite finish when the user’s deck is not built around infinite combos. Prioritising a landfall engine before the normal land play is sensible only when already payable and no more urgent interaction is needed.
- [Tam release notes](https://magic.wizards.com/en/news/feature/reality-fracture-release-notes): its activation needs WUBRG plus tapping, and the number of different planeswalker types is set on resolution from planeswalkers controlled then. In BUILD, count known printed subtype coverage (including duplicates and unavailable faces), not projected in-play X. Model mana colour readiness separately from the chance to activate. [Playgroup](https://playgroup.gg/) is a useful design reference for a readable life/damage history but its ratings and activity are not inputs to Studio simulations.

## Verified finding: live players at zero can be excluded from removal assessment

[Synthetic decision, confirmed in the actual shared pilot entry point.] `full_game_pilot_views.py:440–446` still uses life > 0 as a condition of being in play. This affects `table_threats` and `best_removal_target_value` (around lines 480–485 and 1385–1406); priority then drops an otherwise available removal option as `no_worthy_removal_target`.

Configured the production default pilots with `studio.play.load_decks` / `prepare_game` and `XmageFullGameRunner.decision_policy`: repo Chulane at seat 1, same 6/8-seat precon pods, generic strategy and default style; each fresh synthetic request offered the normal pass or a payable Swords to Plowshares and had the tested opponent publicly control Platinum Angel + Grave Titan. Only public life/loss flags changed:

| Life | Engine says lost | Opponent threat | Decision, 6 and 8 seats |
| ---: | --- | ---: | --- |
| 1 | false | 7.60975 | Cast offered Swords |
| 0 | false | absent | Pass; `no_worthy_removal_target` |
| -1 | false | absent | Pass; `no_worthy_removal_target` |
| 1 | true | absent | Pass; `no_opponent_creature_to_remove` |

This is pre-existing, not a regression in #2197; the relevant source files are byte-identical across main and the overlay. #2197 fixes the opponent rows/exposure projection (Q8 paired proof separately) but venue-specific threat/removal helpers remain inconsistent. Recommendation: use public in-game/loss flags for presence, life only as a score; retain actual loss and unknown controls. Do not bypass legality, change weights, or introduce card-specific exceptions. No new full games were started for this review.

## Positive controls and proposed next proofs

- Two matched synthetic Chulane decisions at each of 6/8 seats: when Tireless Provisioner was offered and payable alongside the normal Forest play, the pilot chose Provisioner first. When only land/pass were offered the pilot played Forest. Not a claim about all Landfall or protection sequences. Keep and extend positive controls instead of rewriting existing sequencing blindly.
- 111 existing tests passed in `test_full_game_pilot_judgment.py`, `test_full_game_pilot_lands.py`, `test_pilot_mana_hold.py` and `test_deck_plan_pilot_2a.py` on the exact #2197 tree. Zero-life probe covers 8 synthetic requests, plus four sequencing controls. No production edits or merged changes.
- Next: address the public-status discrepancy separately, then build decision examples where immediate threats, mana colours to reserve, and the commander-offline fallback each matter. For claims about better pilots use fixed deck/seed/seat matched games with one candidate seat compared to unchanged opponents, rotating the candidate where warranted; separate 6- and 8-seat results and record failures. Do not use pooled all-seat win rate to claim intelligence.
- UI next: #2194 follows the existing #2192 desktop work. Fixed seat/status view with a quiet public top-of-stack readout even in Log and local well scrolling; retain the intentional active-combat preview from #2028. Native browser proof at 1920×1080 and 2560×1440, light/dark, scaled client viewports, keyboard and pending target; do not trade useful screen space for chrome.
