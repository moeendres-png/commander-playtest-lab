# TAM evidence datasets (2026-12-11)

Collected and validated for #2248 / #2254. Cohorts are never pooled; unknown is never zero; inclusion is selection/provenance evidence, never an input to blind ratings.

## Files

- `tam_bracket_signals_b{2,3,4,5}.json` (one file per bracket) — EDHREC bracket-variant card signals for Tam, the Possibility, snapshot 2026-11-17 (owner data folder export). 1,127 card rows: core/B2 263 cards, N=267 decks; upgraded/B3 269, N=769; optimized/B4 265, N=209; cedh/B5 330, N=10 (thin, 10-point steps). Bracket = EDHREC variant classification, not owner-verified. Lists are category-capped (max 50 per category): a missing card is not inclusion 0. SHA-256 of every source CSV is recorded in the file.
- `tam_guide_evidence_{1,2}.json` (two parts) — full extraction of 7 public Tam guides, retrieved 2026-12-11: 299 rows (183 `recommended` on 105 cards, 50 `conditional`, 63 `mention`, 3 `recommended_cut`), each with source, author, publication date, source-reported bracket context, role and a short verbatim quote. Mentions/listings are not recommendations. 298/299 card names canonical against Scryfall; 1 UNKNOWN ("Shalai, Silent Arbiter") deliberately left unassigned.
- `tam_cohort_lists_{edhrec,playgroup}.json` — captured deck lists, retrieved 2026-12-11: 12 EDHREC Optimized/Planeswalkers lists, 12/12 validated (exactly 100, singleton-legal, 0 banned, Chandra, Torch of Defiance 8/12, 0 duplicates) and 5 Playgroup lists that are incomplete in text retrieval (3–44 cards missing, gap not closable from the data, marked as such). EDHREC returned HTTP 429 after the first captures; remaining bracket variants are a scheduled follow-up, not silently omitted.
- `tam_curated_references.json` — 5 complete curated reference lists with source-reported bracket (Draftsim B3 2026-10-12; FoilTilt B4, list updated 2026-11-19; Nerd Leagues B2/B3/B4 2026-10-08), 2 Playgroup references with confirmed game records (12/24 and 6/10) but incomplete list capture and unverified bracket tags, 17 rejected candidates with reasons, the B5 search result (no verified B5 list found; unknown is not zero) and 5 TopDeck tournament decks (own tournament cohort, no B5 label; data provided by TopDeck.gg, https://topdeck.gg).

## Limits

- Earlier checkpoint claims (EDHREC 49/50, Playgroup 21/23, Chandra-free 23/49 and 6/21) could not be reproduced from any dataset in the repo and are superseded by the captures above.
- Overlap against the local TAM 91 / TAM-Chandra 381 cohorts requires the owner exports and remains open.
- B5 evidence is thin: aggregate N=10 in the bracket signals, no verified B5 deck list.
