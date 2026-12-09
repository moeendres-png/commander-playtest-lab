# PLAY: nested mana cancellation in seed 2123004

Source lock: main `0ee34707c8fa5324f25eda5afccf0230fadd4e50`; XMage pin `a321e213c9bec166544153675ec720fcb0fa5b94` unchanged. The source of the official prior-main bridge is identical on this main; packaged JAR SHA-256 `9129d6f11368ab7e2fd9a5c5b542ef20ae5473373b76327717de7b80368baa7b`.

## Reproduction (DIRECTLY_VERIFIED)

Four-seat seed 2123004 on PLAY's start, poll and decision routes; tracked Chulane snapshot (99 main + commander), historical opponent order, free mulligan, range All, styles 0.5, deterministic human test script. The run reconstructed the deck from the tracked list rather than claiming recovery of the original Studio database. Game failed on human `mana_payment` at turn 33 after 469 accepted responses and 1,130 recorded frames (`ENGINE_FAILURE`). A diagnostic bridge with one scratch-only witness repeated those counts. The witness observed `ACTIVATED_MANA`, cancellation true and one enclosing payment at the execution failure site (`XMAGE_ACTION_EXECUTION_FAILED`). No raw traces or hidden state are included.

## Source explanation (CODE_DERIVED)

In the pinned engine, `PlayerImpl.playManaAbility` restores its native bookmark when activation/payment fails; `HumanPlayer.playManaHandling` keeps the outer payment active after a mana-source response. The bridge instead failed the entire game when the selected mana ability returned false, despite the explicit cancellation of that nested cost. The next step is to distinguish explicit nested cancellation from an unexplained activation failure, then verify both the targeted regression and the full four-seat seed case. No qualification is claimed.
