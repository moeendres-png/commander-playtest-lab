# #2196: paired full-game verification of the surviving-opponent projection

**Evidence:** DIRECTLY_VERIFIED for the narrow public projection invariant; SIMULATED_RESULT for the four XMage games, not qualification or pilot-strength evidence. Owner approval 2026-12-09: “Gepaarte Partien laufen lassen”. Plan fixed before play in [#2196](https://github.com/moeendres-png/commander-playtest-lab/issues/2196#issuecomment-7567292925).

## Source lock and setup

- Before `233f5f8e40bf45318c951f8545a9353aaf8abd92`; after `3f5a1ccd0c7a53ab5ffcbaf294174ae61c6dde43` (tree `4c1a794ce69308ecf3cc614522ca7dd888e7b12f`, [PR #2197](https://github.com/moeendres-png/commander-playtest-lab/pull/2197)). Each ran from its exact clean checkout.
- Both used OpenJDK 21.0.13.1 and XMage pin `a321e213c9bec166544153675ec720fcb0fa5b94`, bridge SHA-256 `db4c9402c931f36111f825cdd280974f312cee57ff035b66b04edfd9147f77cc`. The bridge artifact used in [#2125](https://github.com/moeendres-png/commander-playtest-lab/issues/2125#issuecomment-7563253826) passed its stored digest check. No engine, bridge or qualification edits.
- Both sizes used seed `2196001`, the repository `data/decks/deckbau/chulane_current.json` in seat 1, and the released default `precon` opponents in configured seat order. Same ordered deck-content hashes, seats, default styles (0.5), deterministic mode, and policy identity within each pair; actual Studio pilot fingerprints differed, as intended. No Owner data store, no new annotations or private-frame publication. Reserve seed 2196002 was not needed.
- Used `studio.play.load_decks` and `prepare_game` (shared Studio configuration) with `engine.rules.full_game.XmageFullGameRunner.run`, one fresh Java process per full game. Command `java -Xmx950m -XX:+UseSerialGC -jar <verified-bridge.jar> full-game`. Each table size reused its own disposable public card database slot in both arms. One read-only observer called the actual policy implementation once per request, observed `_pilot_state` outputs, and counted only public boolean loss flags and aggregate policy/option checks; it never changed a decision or supplied another action. No raw frames or option contents were saved.

## Outcome

| Starting seats | First observed loss in a risk-bearing request (both arms) | Shared remaining-opponent counts | Wrong post-loss exposure, before | Wrong post-loss exposure, after | Observed after-fix priority choices drawn from XMage offer |
| --- | ---: | --- | ---: | ---: | ---: |
| 6 | turn 35 | 4, 3, 2, 1 | 2,041/2,041 | 0/2,510 | 1,980/1,980 |
| 8 | turn 54 | 6, 5, 4, 3, 2, 1 | 1,983/1,983 | 0/1,644 | 1,375/1,375 |

- Natural terminal results with graceful shutdown: **4/4 games, 2/2 matched pairs**. No failed games. The six-seat game recorded 6,226 → 7,149 discretionary decisions and 64.56 → 77.60 s wall time; the eight-seat game 9,377 → 9,324 and 114.74 → 116.60 s. These are individual runs, not a latency conclusion.
- Pre-elimination normalized decision-kind, offer-count and selected-option-kind prefixes matched within each pair (2,770 and 5,310 observed requests respectively). This is not a full pre-elimination transcript equality claim. Complete semantic transcript digests differed after the fix; both final winners differed between arms. No winner or decision-quality claim follows from changing all pilot seats and observing two pairs.
- Full-pod exposure was unchanged and original seat positions/pod sizes stayed valid. Every after-fix affected view contained only its remaining opponent rows; after-fix exposure matched XMage's explicit losses in all **4,154** post-loss projections. These were correlated views within two games and are not an independent trial count.
- This is the paired proof for the narrowly scoped #2196 bug, not evidence that the pilots play Commander optimally or win more. The exact code PR is unchanged. Review PASS was recorded independently; pending or red applicable CI (including #2185) still blocks any merge.
