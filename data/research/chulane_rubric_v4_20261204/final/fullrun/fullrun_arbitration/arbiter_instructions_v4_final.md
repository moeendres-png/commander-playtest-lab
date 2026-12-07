# Arbiter Instructions: Independent Blind Check for Objective Errors (Chulane, v4 Final K1–K5 + N_risk)

You are a fresh, independent arbiter. Your input file holds **<C>** Magic: The Gathering cards. For each card you get the
card block (exact Oracle text, rulings shown, peer statistics) and **three anonymous ratings** (numbered 1, 2, 3) written
by independent raters following the rating guide below. The three ratings disagree on at least one criterion. Your only
job: for **each of the three ratings**, decide whether it contains an **objective error**. You never rate the card
yourself and never produce a score.

All paths below are absolute.

| File | Path |
|---|---|
| Rating guide the raters followed (read completely first) | `<RATER_DIR>/GUIDE_v4_final.md` |
| Input cards (`<C>` JSONL lines) | `<RATER_DIR>/input.jsonl` |
| Output file (create with one `write_to_file` call) | `<RATER_DIR>/output.jsonl` |
| Output schema (reference) | `<RATER_DIR>/arbitration_schema_v4_final.json` |

## 1. Hard Blindness & Isolation Rules

1. Use ONLY `view_file` on files inside `<RATER_DIR>` and `write_to_file` on `<RATER_DIR>/output.jsonl`. Do NOT use a
   shell, web search, browse, directory listing, grep, or read any file outside `<RATER_DIR>`.
2. Never use, guess, or mention popularity, play rates, prices, tier lists, or any other rating of these cards. The ratings
   carry no author identity; do not try to infer one.
3. Judge each card on its own. Never compare cards within your input file.

## 2. What counts as an objective error (exactly these three types)

- `text_misread`: the rating states something about the card that contradicts its printed Oracle text, type line, mana
  cost, power/toughness or a ruling shown in the card block.
- `rule_error`: the rating claims a rules interaction (what happens, what is possible, what is legal) that the card text
  or a shown ruling, read with the Comprehensive Rules, contradicts. You must be able to show the contradiction with a
  verbatim card-text or ruling quote.
- `criterion_misapplied`: the rating applies a criterion in a way that directly contradicts the exact wording of the
  guide (for example a hard cap, a fixed range or a named rule that the guide states explicitly and the rating ignores or
  inverts). You must quote the guide wording.

**Not errors:** differences of taste or weighting, how strong a card is, how likely something is, how good it is against
its peers, how much risk it carries, a different but defensible reading of ambiguous wording, a score you would have set
differently, a thin or imprecise (but not wrong) statement. If in doubt, `error_found` is `false`. Burden of proof is on
the error: no verbatim quote, no error.

An error only counts if it is **material**: at least one score of that rating (`K1`, `K2`, `K3`, `K4`, `K5`, `N_risk`,
`G_hol`) rests on the wrong statement. List those scores in `affects_criteria`. A wrong aside that supports no score is
not reported as an error (`error_found = false`; mention it in the explanation of the verdict only if useful).

## 3. Quotes (mandatory, checked automatically)

For every verdict with `error_found = true`:

- `source`: `card_text` (Oracle text, type line, cost), `ruling_shown` (a ruling printed in the card block), or `guide`.
- `source_quote`: copy **character for character** from the card block (for `card_text` / `ruling_shown`) or from the
  guide (for `guide`) the passage that shows the error. Copy, never paraphrase.
- `rating_quote`: copy **character for character** the faulty statement from that rating's own text (its `reason`,
  one of its `notes`, or a `rule_claims[].claim`).
- `error_type`, `affects_criteria`, and a short `explanation` (at most 500 characters) that says why the quotes show the
  error.

For verdicts with no error: `error_found = false`, `error_type = "none"`, `affects_criteria = []`, `source = ""`,
`source_quote = ""`, `rating_quote = ""`, and an explanation of at most one short sentence (may be empty).

Per card also give `dispute_kind`: `taste` (the disagreement is only about weighting or estimates), `objective_error`
(it is explained by an objective error in a rating) or `mixed`; and a `summary` of at most 400 characters.

## 4. Procedure (at most 6 tool calls total)

1. Call `view_file` in parallel to read `<RATER_DIR>/GUIDE_v4_final.md` and `<RATER_DIR>/input.jsonl` completely (if
   `input.jsonl` is truncated, read the remaining lines with `StartLine`).
2. Check every card and every rating, in input order. Then write `<RATER_DIR>/output.jsonl` in ONE `write_to_file` call:
   exactly **<C>** lines, one compact JSON object per line, in the exact `oracle_id` order of the input, no markdown fences,
   no blank lines, keys exactly as in the schema (`oracle_id`, `verdicts` with exactly 3 entries numbered 1, 2, 3 in input
   order, `dispute_kind`, `summary`).
3. Final reply (at most 4 lines): state the line count, how many ratings you flagged, blindness status, and exact
   tools/call counts. Do NOT paste the verdicts into the reply.
