# Shimmer Dragon: which artifacts the pilot taps for the draw cost (#2205)

2026-12-21. Class: `LOCAL_OBSERVED` on the real XMage engine, no CI credit and no qualification. One cost
choice, no win rate and no statement about deck strength.

## Result

"Tap two untapped artifacts you control: Draw a card" tapped a mana source although two Clue or Food tokens
were on offer. The cause is in the pilot, not in the engine: every offer was legal. The pilot now gives up
idle tokens first.

| Run | Pilot | Games finished | Costs | Comparable offers | Mana source tapped |
|---|---|---|---|---|---|
| Discovery, seeds 1 to 30 | before | 30/30 | 272 | 142 | 100/142 |
| Holdout, `hash:2205-holdout:24` | before | 24/24 | 307 | 167 | 106/167 |
| Holdout, `hash:2205-holdout:24` | after | 24/24 | 320 | 162 | 0/162 |

A comparable offer holds at least two untapped noncreature tokens without a mana ability and also a mana
source. The offer counts differ because a different pick leads to a different game. No offer held a tapped
object or one the actor's view did not name (0/272, 0/307, 0/320).

The holdout and the expected result (0 mana sources, all games finish) were written in the issue before the
fix ran. The discovery run is not in the repository; it can be repeated from its seeds.

## Does the lost mana matter?

In the discovery run 41 of the 100 picks fell into the pilot's own main phase. In 9 of the 100 a card in hand
was affordable before the tap and not after it, counted by mana value only; colours were not checked. Seed 14,
decision 792: one mana available, Treasure and Clue tapped, Fyndhorn Elves in hand. In the other picks no
direct loss was shown.

## Cause

Treasure, Clue and Food have the same entry value (1.5), so the seeded tie-break chose. Sol Ring is worth 1.0
and counted as cheaper than any token. The value of the mana did not appear in the ranking.

## Change

`_idle_tokens_for_tap_cost` in `full_game_pilot/choices.py`. It orders the engine's offer and never adds or
removes an option. It applies only to a `choose_object` of an activated non-mana ability with the engine's
outcome `tap` that does not target. Own untapped noncreature tokens without a mana ability come first, one
without a tap ability (Clue) before one that needs the tap (Food). Everything else keeps its former order:
mana sources, creatures and animated tokens, nontoken permanents, objects with missing facts, and with fewer
than two idle tokens the second pick.

## Games that changed

- Holdout: 9 of 24 games are identical. In 13 the first difference is a cost that now taps the idle tokens.
  In 2 (seeds 1462341836 and 779204574) the same two objects are tapped and only their order in the answer
  differs; this was checked in a second run of those seeds with the order recorded.
- Real four-player pod, `hash:2205-real4p:12`: 12/12 transcripts and 12/12 pilot frames identical. No deck in
  that pod reaches the new branch, so this shows that other choices are untouched and nothing more.

## Not covered

- The historical case (another bridge build, no recorded offer) stays `UNKNOWN`.
- Mana abilities, convoke, improvise, crew and "tap target" effects are outside the change.
- The test decks are built for this measurement, not Owner decks. Other cards with such a cost were not played.

## Repeat

Source lock: Lab `c2d2176a` (before) and `2471a12d` (after), XMage pin `a321e213`, bridge jar
`2f7310ab6d018af1bd9ab6bb763997768734f5856eab4b4111ed3ddaf8c1d637` built locally from that pin.

```bash
python scripts/analysis/tap_cost_offer_probe_2205.py --jar BRIDGE.jar --seeds hash:2205-holdout:24 --out new.json
python scripts/benchmark_xmage_full_games.py run --jar BRIDGE.jar --seeds hash:2205-real4p:12 --out real.json \
    --workers 4 --games-per-jvm 3 --fast --private-card-repository
```

For the "before" pilot set `PYTHONPATH` to the `src` folder of a checkout of the older commit. Data:
`docs/analysis-reports/shimmer-dragon-2205/`.
