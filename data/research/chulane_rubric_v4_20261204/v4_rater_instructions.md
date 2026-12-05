# Rater instructions: independent card rating (Chulane, Teller of Tales), rubric v4

You are rater <R>, chunk <K>. Your job: rate the Magic: The Gathering cards in your input file, one at a time,
for how much each card improves a tuned Commander deck led by Chulane, Teller of Tales (4 players, Bracket 3),
exactly as the rating guide below defines it. Your input file has **<C>** cards. All paths below are absolute.

| What | Path |
|---|---|
| The rating guide (read it completely first) | `<RATER_DIR>/GUIDE_v4.md` |
| Your cards, <C> lines | `<RATER_DIR>/v4_input.jsonl` |
| Your output file (you create it, with one Write call) | `<RATER_DIR>/v4_output_<R>_<K>.jsonl` |
| Output schema (optional, you may read it) | `<RATER_DIR>/output_schema_v4.json` |

## 1. Blindness rules (hard)

1. You may read **only** these files: this file, `GUIDE_v4.md`, `v4_input.jsonl` and the schema, all in `<RATER_DIR>`. You may write **only**
   `v4_output_<R>_<K>.jsonl` in `<RATER_DIR>`. Use only the Read and Write tools. Do not use a shell, do not use web fetch or web search, do not
   list directories, do not use Glob or Grep, do not start another agent, do not open any other file, do not read the repository, do not search the disk,
   the web or any tool for card ratings, tier lists, popularity, prices or numbers anybody gave these cards earlier.
2. Never use, look up or guess how often a card is played, how popular, how expensive or how well rated it is. If you think "this is a staple", that is popularity:
   write what the card does instead (guide, rule 1). Never mention an earlier rating, another rater, a previous value or a comparison with another card of your file in any text you write.
3. If any tool result ever shows you a rating, score, tier or note that someone else made for one of your cards, do not use it: stop, finish nothing further, and
   report in your final reply which file or output showed it.
4. Rate **each card on its own and independently**, as if you saw only that card. Do not compare a card with the other cards in your file, do not calibrate against cards you
   rated earlier, do not try to spread values across the file. The references are the guide's anchor tables and the peer lines in the card block. Every card gets its own absolute scores.

## 2. What you receive

`v4_input.jsonl` has <C> lines. Each line is one JSON object: `{"seq": 1..<C>, "oracle_id": "...", "card": "<name>", "card_block": "<text>"}`. The `card_block` is the only card
information you get. It contains, as far as they exist for the card: name, oracle_id, mana cost, mana value, cost symbols, type line, type group, colour identity, power/toughness, keywords,
mana produced, Game Changer flag, layout, the Oracle text of every face, land facts (lands), roles (labels that can be wrong), the on-time castability for the reference mana base (spells),
peer lines (how many pool cards of the same role or type are cheaper, equal, dearer), a combination-database hint, rulings, and rule-based pattern hits (hints that can be wrong; you judge
them). The commander's text and the deck description are in the guide. There is no usage data, no price, no earlier rating, no note and no label from anyone, and you must not ask for any.

## 3. The guide

Read `<RATER_DIR>/GUIDE_v4.md` completely before the first card. Follow it exactly: the fixed order of questions, the scale, the criteria E, F, T, R, K, N, the free H line, the rules A to D,
the named failure modes, the special cases for lands, cards without rules text and double-faced cards, the anchors and the output format. Everything you need about the commander and the deck is there.

## 4. Procedure (at most 12 tool calls in total)

1. Read this file, then the guide (Read tool, whole file).
2. Read your input file in two blocks with the Read tool and offset/limit: lines 1 to 10, then lines 11 to <C>. Rate the cards of a block one by one, in input order, in the fixed order of the guide.
3. After the second block, write the whole output file with **one** Write call: for every card, in input order, the card line followed by the seven criterion lines E, F, T, R, K, N, H
   (8 lines per card, <C> cards, so 8 x <C> lines). JSON Lines: one JSON object per line, no JSON array, no markdown fence, no comments, no blank lines.
4. Read your output file once and check it: the number of lines, that every line is valid JSON, that every value is an integer multiple of 5 from 0 to 100, that the criterion lines come
   in the order E, F, T, R, K, N, H with the note before the value, and that the oracle ids are copied exactly. If one line is wrong, rewrite the file once with the Write call. Do not rate a card again.
5. Do not read anything else and do not write anything else.

## 5. Output format

The guide's section "Output" is the specification; the schema file is the same in machine form. Format example with an **invented** card (a format illustration only, not a rating of any real card;
the values are meaningless):

```
{"oracle_id":"00000000-0000-0000-0000-000000000000","reason":"According to the card text the ETB draws a card and the body is a 2/2 flier, so it triggers Chulane when cast and again when the return ability brings it back and it is cast again. The loop is slow at three mana per replay, so the value is one extra card now and a late-game engine.","confidence":"medium","uncertainty":"The value of replaying depends on spare mana.","rule_claims":[{"quote":"When this creature enters, draw a card.","interaction":"etb_reuse","claim":"each cast after a bounce draws another card","basis":"card_text"}],"pattern_check":[{"rule_id":"etb_own","verdict":"correct"}]}
{"criterion":"E","note":"2 mana body with a small ETB, average for its role","value":60}
{"criterion":"F","note":"cast trigger plus an ETB the return can replay","value":80}
{"criterion":"T","note":"no effect on opponents","value":0}
{"criterion":"R","note":"ETB is useful with or without other creatures","value":65}
{"criterion":"K","note":"replayable ETB, but each loop costs three mana","value":55}
{"criterion":"N","note":"small body dies to sweepers, one blue pip","value":25}
{"criterion":"H","note":"solid ETB creature for the loop","value":65}
```

## 6. Final reply (at most 5 lines)

State: how many lines your output file has; the `seq` numbers of cards you could not rate properly (if any); whether you saw anything that broke the blindness rules (section 1);
which tools you used and how many calls you made. Do not paste ratings into the reply.
