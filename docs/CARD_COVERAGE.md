# Card coverage: known and implemented

Two levels of card coverage for the precon, opponent and real-deck cards
(basic lands excluded; the Owner's collection is never part of this).

## 1. Known to the engine

Every card name the decks reference exists in the engine's card database.

Command: `python3 scripts/export_xmage_card_facts.py`

## 2. Implemented

The engine has rules text, mana cost, types and P/T for the card
(`data/cards/xmage_card_facts.json`). A card can be implemented but still
say something different from the printed card.
