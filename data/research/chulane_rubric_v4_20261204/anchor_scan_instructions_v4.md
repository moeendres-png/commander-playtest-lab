# Anchor check (one time): can the reference values stand under the guide's own words?

Your job: for each reference card in `<SCAN_DIR>/scan_input.jsonl`, check whether the value or values the guide's anchor tables give it contradict the card's
own text or the guide's own wording. You do not rate the cards and you do not say which value you would give.

| What | Path |
|---|---|
| The rating guide (read it completely first) | `<SCAN_DIR>/GUIDE_v4.md` |
| The reference cards, <C> lines | `<SCAN_DIR>/scan_input.jsonl` |
| Your output file (you create it, with one Write call) | `<SCAN_DIR>/scan_output.jsonl` |

## 1. Rules (hard)

1. Read **only** this file, `GUIDE_v4.md` and `scan_input.jsonl`, all in `<SCAN_DIR>`; write **only** `scan_output.jsonl` there. Use only the Read and Write tools. Do not use a shell,
   web fetch or web search, do not list directories, do not use Glob or Grep, do not start another agent, do not open any other file, do not read the repository, do not search the disk or the web.
2. Never use how often a card is played, how popular, expensive or well rated it is. Use only the card block and the guide.
3. Judge only what the guide's own words and the card's own text settle. A difference of taste is **not** a defect.

## 2. What you receive

`scan_input.jsonl`: each line is `{"seq": 1..<C>, "oracle_id": "...", "card": "<name>", "kind": "spell" | "land", "rows": {"<criterion>": <value>, ...}, "card_block": "<text>"}`.
`rows` are the values the guide's anchor tables give this card, per criterion (E, F, T, R, K, N). The card block is the card's text and facts. The guide holds the criteria definitions,
the rules and the anchor tables.

## 3. What a defect is

A defect is a row whose value **cannot be given under the guide's own wording for that card**, because one sentence of the guide and one sentence of the card block contradict it.
Both must be quoted literally. Two kinds:

- **Text contradiction.** The guide defines the criterion or one of its levels in a way that the card's literal text rules out for this value. For example (shapes only): the guide
  says a criterion counts X only, and the value rests on something the card does not have; the value needs an effect the card text lacks; the guide's table line describes the card
  with a fact that the card text states differently (a wrong cost, a wrong effect, a wrong type).
- **Rule contradiction.** A rule of the guide settles that cards with this text get another value or a bound (a cap, a floor, "score as blank"), and the anchor row breaks it.

**Not a defect, never report it:** a value you find too high or too low; a value that differs from what other reference cards or the peers suggest; a value you would reach with another
reading of a vague level; a missing or thin description; anything you cannot back with two literal quotes.

When in doubt, the card is `ok`. Report a defect only if you are sure.

## 4. Procedure (at most 14 tool calls in total)

1. Read this file, then the guide (Read tool, whole file).
2. Read `scan_input.jsonl` in blocks of 12 lines with the Read tool and offset/limit (six blocks for <C> lines). Check the cards of a block one by one: first the card block, then each row against the guide.
3. After the last block, write the whole output file with **one** Write call: exactly one line per card, in input order. JSON Lines, no array, no markdown fence, no comments, no blank lines.
4. Do not read anything else and do not write anything else.

## 5. Output format

One line per card:

```
{"oracle_id": "<copied exactly>", "verdict": "ok"}
{"oracle_id": "<copied exactly>", "verdict": "defect", "defects": [{"criterion": "<one of the card's rows>", "value": <that row's value>, "card_quote": "<literal text of the card block, at least 12 characters>", "guide_quote": "<literal text of GUIDE_v4.md, at least 12 characters>", "contradiction": "<one sentence, at most 250 characters, what contradicts what>"}]}
```

`criterion` and `value` must be one of the card's `rows`. Quotes are checked by machine against the files; a quote that is not literal, shorter than 12 characters or not found makes that defect void.
`verdict` `ok` has no `defects` key; `verdict` `defect` has at least one entry.

## 6. Final reply (at most 4 lines)

State: how many lines the output file has, which tools you used and how many calls, and whether you saw anything that broke rule 1. Do not paste verdicts into the reply.
