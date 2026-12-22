# Operational simulation policy

What a simulation may be used for. Seat limits and evidence rules: `AGENTS.md` §1 and §4.

- **Deck decisions are made on four-player tables**: one own deck, three opponents. A result at one
  table size says nothing about another.
- **Seats:** the runner and the full-game lane of the bridge seat 2 to 8, the mid-game lane 2 to 6. The
  Studio has one lock per way of starting a table (`src/commander_lab/studio/launch.py`):
  `MAX_RELEASED_SEATS` = 8 for SIMULATE (register E18), `MAX_RELEASED_PLAY_SEATS` = 6 for PLAY (E16).
  Setting a lock lower is always allowed.
- **Qualification** covers 2 to 5 seats (WS215); the conformance table runs 2 to 6. Games at 6, 7 and
  8 seats are observed only as `SIMULATED_RESULT`.
- Useful robustness axes at a table of four: opponents, pilot and mulligan policy, seat position,
  denied commander, worst case, rebuild, protection, interaction.
- A simulation never changes a deck list, inventory, purchase, opponent list or allocation.
