# Large-pod usability review, 2026-12-08

## Objective and source lock
Improve large-pod decisions in Commander Studio. Base 38daa3c38159168aa2f37840c3591c911423318d, tree 708b26db27b36fc2a20502b66f7f9b7dd70f67d4. #2123 owns the end-to-end audit, #2125 the human mana-payment failure, #2124 the main English conversion. #2133 concerns rating calibration. Keep those surfaces and owner-only work separate.

## User priorities and acceptance
1. SIMULATE. Protect paired-series submission during slow starts. A Chulane player changing an eight-seat table while it starts must not queue a second expensive series inadvertently. Exercise real form events against a delayed response.
2. PLAY. Verify exact combat highlighting for abbreviated public seat names. At six seats the defender and their neighbour must be distinguishable. Use existing board renderer fixtures including multiple defenders.
3. TAM. Make partial shopping-list totals legible with a budget applied. A deckbuilder needs the number of visible rows out of all rows when judging a filtered sum. Reuse existing local price and ownership projections, synthetic fixtures only.

## Delivery
One bounded branch and PR per fix with a claim before edits. Record source, tests, limitations and next action after each push. Every merge needs local checks, independent fresh-context PASS on exact SHA, clean merge state and exact-head CI. No engine, dependency, qualification or policy changes. Stop on overlapping ownership or failed gates and persist the handoff. No new owner-PC or qualification claims.

## Implementation records
- [SIMULATE delayed start](https://github.com/moeendres-png/commander-playtest-lab/issues/2135)
- [PLAY defender identification](https://github.com/moeendres-png/commander-playtest-lab/issues/2136)
- [TAM filtered subtotal](https://github.com/moeendres-png/commander-playtest-lab/issues/2137)
