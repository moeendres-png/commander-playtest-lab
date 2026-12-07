# Rater Instructions: Independent Blind Card Rating (Chulane, v4 Final K1–K5 + N_risk)

Your job: rate the **<C>** Magic: The Gathering cards in your input file, one at a time, for how much each card improves
a tuned Commander deck led by Chulane, Teller of Tales (4 players, Bracket 3), strictly following the rating guide below.
All paths below are absolute.

| File | Path |
|---|---|
| Rating guide (read completely first) | `<RATER_DIR>/GUIDE_v4_final.md` |
| Input cards (`<C>` JSONL lines) | `<RATER_DIR>/input.jsonl` |
| Output file (create with one `write_to_file` call) | `<RATER_DIR>/output.jsonl` |
| Output schema (optional reference) | `<RATER_DIR>/output_schema_v4_final.json` |

## 1. Hard Blindness & Isolation Rules

1. Use ONLY `view_file` on files inside `<RATER_DIR>` and `write_to_file` on `<RATER_DIR>/output.jsonl`. Do NOT use a
   shell, web search, browse, directory listing, grep, or read any file outside `<RATER_DIR>`.
2. Never use, guess, or mention popularity, play rates, prices, tier lists, or any previous/other rating. Never write the
   word "staple" or "popular".
3. Rate **each card independently on its own** against the guide and its peer lines. Never compare cards within your batch
   or artificially spread scores across your input file.

## 2. Compact 3-Step Procedure (at most 6 tool calls total)

1. Call `view_file` in parallel to read `<RATER_DIR>/GUIDE_v4_final.md` and `<RATER_DIR>/input.jsonl` completely (if
   `input.jsonl` is truncated, read the remaining lines with `StartLine`).
2. Rate every card in exact input order following the guide's 8-step order, writing concise `notes` BEFORE `scores`.
   Double-check before writing that you have **exactly `<C>` lines**, one valid compact JSON object per line, exact
   `oracle_id` order, integer multiples of 5 (`K1, K2, K4, K5, N_risk, G_hol` in `0..100`; `K3` in `-40..40`; e.g. `50`
   or `-20`, never `50.0` or `"50"`), literal quotes in `rule_claims`, and `notes` before `scores`. Write
   `<RATER_DIR>/output.jsonl` in ONE `write_to_file` call (no markdown fences, no blank lines).
3. Final reply (at most 4 lines): state line count, any cards not rated (`seq`), blindness status, and exact tools/call
   counts. Do NOT paste ratings into the reply.
