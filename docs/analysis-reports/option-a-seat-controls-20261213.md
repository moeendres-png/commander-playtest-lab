# Option A: what changes with seats, and what does not?

Refs #2108, #2272. Research companion to the selected-only PARTIAL V2 delta
`72a6ed2b627b83f2f13ddd6d1ba1331c34c91dec`. No H change, tier, forecast,
qualification, engine run or game-state import. These seven cards are not the
50 earlier companion cases (V2 through V5, including #2381). Do not count
this as a further blind panel. V2 working judgments still describe 6P/B3.

## Controlled questions

These seven identities are selected from the 12 exact names and Oracle IDs in V2
`judgments.delta.jsonl`; checked against Scryfall Oracle bulk of Dec 13,
SHA-256 of compressed input
`e859b6af5e03d46539f0635d718cfdc6716ce03c8cef7f7d32454de8f36c680d`.
No raw text required in this projection. Columns below are **conditional**
outcomes for one free-for-all with all players still in the game. No unrelated
effects, draws, taxes or replacements; costs payable, cards available, legal
targets stay legal, spells and triggers resolve unless specified. Each row is
an independent setup. A slash inside a result separates alternatives, not rates.

| Setup and counted event | 4 players | 6 players | 8 players |
| --- | --- | --- | --- |
| Your Narset, Parter of Veils stays: each opponent tries two draws on one turn, none drawn yet. Total opposing draws prevented | 3 | 5 | 7 |
| Same Narset, but just one opponent tries two, all others one. Prevented | 1 | 1 | 1 |
| First setup, one draw per opponent on each of two different turns. Prevented | 0 | 0 | 0 |
| Your Glimpse of Nature resolved. Cast 0 / 1 / 2 subsequent creature spells that turn. Net hand contribution from Glimpse alone (draws minus its own card) | −1 / 0 / +1 | −1 / 0 / +1 | −1 / 0 / +1 |
| Two follow-ups, your Chulane in play, no optional land put down, your own Narset. Total draws from Chulane and Glimpse | 4 | 4 | 4 |
| Same two casts, **opposing** Narset instead, you drew at start of turn. Extra draws | 0 | 0 | 0 |
| Play Canopy Vista with 1 / 2 **basic** lands already controlled. Immediately usable mana from it | 0 / 1 | 0 / 1 | 0 / 1 |
| Play Rejuvenating Springs without any basic lands. Immediately usable mana from it | 1 | 1 | 1 |
| Play Arid Mesa, pay one life and sacrifice it to find Scrubland. Net lands added since before the land play | 1 | 1 | 1 |
| Same, but the search ability is countered. Net lands added; life and Mesa still spent | 0 | 0 | 0 |
| Cast Ugin, Eye of the Storms with Tam in play; each opponent has one colored permanent. Choose one; Ugin is countered but its cast trigger resolves. Exiled | 1 | 1 | 1 |
| Resolve Ugin instead; choose a legal colored permanent both on cast and when you later cast one colorless spell. Exiled across these two spells | 2 | 2 | 2 |

Narset resets the limit per turn, not per opponent's own turn. Own casts do
not require creature resolution for either draw trigger. The Glimpse margin
is not final hand size: it excludes the cards used for follow-up spells and
all other draw sources. A nonbasic with basic land types does not satisfy
Vista's basic count. Springs checks actual opponents as it enters; with just
one left it enters tapped regardless of starting seats. These lands fix
different color pairs, not interchangeable slots. Scrubland qualifies via
Plains and supplies white **or** black, not both. Ugin costs six generic
with Tam alone; its separate cast trigger is not a second self-trigger.

## Source-specific use, not strength

Run `python scripts/analysis/option_a_evidence.py` from the repository root.
Pinned input tree digest `152d355d6c53fc1f61d8f3e1c4a0ce55715f4bcda42935fef88e915367eb2501`
covers TAM Archidekt files in numeric order 1 through 10, then the six
Chulane folders (Archidekt B3/B4/B5, then EDHREC B3/B4/B5), files sorted
lexically within each Chulane folder
(relative POSIX path, colon, file SHA-256, LF). No network. A different
input digest requires a fresh audit. Separately, the SHA-256 of the entire
compact stdout (input digest line plus nine count rows, LF including the final LF)
is `863a149386131d64de5450c2e478c97e4b443be454482ff075cdc4f4b569a73b`.

This **different sensitivity slice**, not a substitute for #2379's linked
Oracle cohorts, counts exact single-face names in archived 100-card lists.
Source-reported bracket only. TAM needs valid flag and sole commander;
Chulane needs a sole commander. Chulane Archidekt rejects lists flagged
for missing names or deleted entries. Card precedence matches the importer:
skip companions first, count Commander even on mixed labels, then exclude
Sideboard or Maybeboard, otherwise count main. Thus additional Commander
labels can disqualify a list. There are 13 Commander plus board-label rows
(B3: 11, B4: 2, B5: 0). Giving the board label priority instead would admit
one additional B3 list (Springs 81/195) and one B4 list (Vista 67/204);
these alternatives do not enter the tables. One commander copy required. Deduplicate
sorted exact name/quantity multisets within each source and bracket only.
Spelling aliases may escape matching or deduplication. No source pooling,
no assertion of legality, deck subtype, actual use in play or table size.
Read each row as input − excluded − duplicates = N; each following count
is n/N within that row. Both means co-occurrence of the two lands, **not**
guaranteed access or a successful search. Names describe roles, not an
archetype filter.

| TAM Archidekt | Input − excluded − duplicates = N | Ugin | Arid Mesa | Scrubland | Both |
| --- | --- | --- | --- | --- | --- |
| B3 | 72 − 11 − 0 = 61 | 5/61 | 15/61 | 7/61 | 5/61 |
| B4 | 26 − 2 − 0 = 24 | 1/24 | 4/24 | 4/24 | 0/24 |
| B5 | 3 − 0 − 0 = 3 | 0/3 | 2/3 | 1/3 | 1/3 |

| Chulane | Input − excluded − duplicates = N | Narset | Glimpse | Vista | Springs | Both |
| --- | --- | --- | --- | --- | --- | --- |
| Archidekt B3 | 269 − 75 − 0 = 194 | 3/194 | 4/194 | 71/194 | 80/194 | 26/194 |
| Archidekt B4 | 263 − 60 − 0 = 203 | 2/203 | 16/203 | 66/203 | 80/203 | 24/203 |
| Archidekt B5 | 46 − 11 − 2 = 33 | 0/33 | 2/33 | 1/33 | 14/33 | 1/33 |
| EDHREC B3 | 764 − 9 − 0 = 755 | 9/755 | 23/755 | 286/755 | 284/755 | 81/755 |
| EDHREC B4 | 700 − 1 − 0 = 699 | 11/699 | 41/699 | 198/699 | 332/699 | 69/699 |
| EDHREC B5 | 233 − 0 − 0 = 233 | 5/233 | 8/233 | 18/233 | 120/233 | 10/233 |

Separate TAM EDHREC capped aggregates, 2026-11-17:
inspect `data/research/tam_evidence_20261211/tam_bracket_signals_b{3,4,5}.json`
by exact card, fields num_decks / potential_decks, not inferred from deck
lists. Arid Mesa B3 192/769, B4 90/209, B5 4/10. Scrubland B3 unknown,
B4 48/209, B5 5/10. Ugin unknown in all three. No aggregate co-occurrence
available. Missing from a capped export is **not** an observed zero, unlike
no exact-name Ugin in the three TAM B5 lists. Both TAM B5 sources are thin.

For deckbuilding: count feasible same-turn follow-ups for Glimpse and actual
early basics for Vista. Do not predict opposing Narset from own-deck usage.
Extra opponents add potential draw restrictions, not more self-casts or
extra targets per Ugin trigger. Seat-by-bracket observed game data remain
unknown; do not derive nine cross-cell win rates from these two separate axes.
