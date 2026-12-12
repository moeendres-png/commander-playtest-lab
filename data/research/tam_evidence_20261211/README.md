# TAM evidence datasets (2026-12-11)

Collected and validated for #2248 / #2254. Cohorts are never pooled; unknown is never zero; inclusion is selection/provenance evidence, never an input to blind ratings.

## Files

- `tam_bracket_signals_b{2,3,4,5}.json` (one file per bracket) — EDHREC bracket-variant card signals for Tam, the Possibility, snapshot 2026-11-17 (owner data folder export). 1,127 card rows: core/B2 263 cards, N=267 decks; upgraded/B3 269, N=769; optimized/B4 265, N=209; cedh/B5 330, N=10 (thin, 10-point steps). Bracket = EDHREC variant classification, not owner-verified. Lists are category-capped (max 50 per category): a missing card is not inclusion 0. SHA-256 of every source CSV is recorded in the file.
- `tam_guide_evidence_{1,2}.json` (two parts) — full extraction of 7 public Tam guides, retrieved 2026-12-11: 301 rows (184 `recommended` on 106 cards, 50 `conditional`, 63 `mention`, 4 `recommended_cut`), each with source, author, publication date, source-reported bracket context, role and a short verbatim quote. Mentions/listings are not recommendations. Frozen 2026-12-11 stand: 299 rows, 183 `recommended` on 105 cards, 104 Oracle identities, 1 UNKNOWN ("Shalai, Silent Arbiter"). Correction 2026-12-11: that row was two cards (Shalai, Voice of Plenty + Silent Arbiter), split into two `recommended` rows — 184 rows, 106 names, 106 Oracle identities resolved (both split identities attested via Scryfall named-card lookup 2026-12-11), 104 bonus-eligible after the conflict rule. DeckCortex Teferi's Protection cut added with B2-floor condition (301 relations). The original `validation` block in both parts is the frozen stand; `validation_correction` records this.
- `tam_cohort_lists_{edhrec,playgroup}.json` — captured deck lists, retrieved 2026-12-11: 12 EDHREC Optimized/Planeswalkers lists, 12/12 validated (exactly 100, singleton-legal, 0 banned, Chandra, Torch of Defiance 8/12, 0 duplicates) and 5 Playgroup lists that are incomplete in text retrieval (3–44 cards missing, gap not closable from the data, marked as such). EDHREC returned HTTP 429 after the first captures; remaining bracket variants are a scheduled follow-up, not silently omitted.
- `tam_curated_references.json` — 5 complete curated reference lists with source-reported bracket (Draftsim B3 2026-10-12; FoilTilt B4, list updated 2026-11-19; Nerd Leagues B2/B3/B4 2026-10-08), 2 Playgroup references with confirmed game records (12/24 and 6/10) but incomplete list capture and unverified bracket tags, 17 rejected candidates with reasons, the B5 search result (no verified B5 list found; unknown is not zero) and 5 TopDeck tournament decks (own tournament cohort, no B5 label; data provided by TopDeck.gg, https://topdeck.gg).

## Limits

- Earlier checkpoint claims (EDHREC 49/50, Playgroup 21/23, Chandra-free 23/49 and 6/21) could not be reproduced from any dataset in the repo and are superseded by the captures above.
- Overlap against the local TAM 91 / TAM-Chandra 381 cohorts requires the owner exports and remains open.
- B5 evidence is thin: aggregate N=10 in the bracket signals, no verified B5 deck list.
- `tam_card_signals.json` — EDHREC overall card signals for Tam, snapshot 2026-11-17: 271 cards, N=9,094 decks (one row N=9,017, kept as-is), no bracket split. Category-capped; missing card is not inclusion 0. Do not pool with the bracket signals.
- `tam_archidekt_decks_{1..10}.json` — Archidekt public decks captured 2026-12-11: 155 decks in detail, 139 valid and unique (exactly 100, singleton/banned/not-legal clean), author-declared bracket B1 1, B2 18, B3 61, B4 24, B5 3, none 32 (valid unique); Chandra, Torch of Defiance 77/139; 0 internal duplicates, 1 exact duplicate against the EDHREC capture. Selection bias and coverage loss (511 metadata decks seen, search count capped at 1000) are recorded in the files.
- `tam_playgroup_decks.json` — Playgroup capture 2026-12-11: 7 decks, 0 complete in text retrieval (56–97/100), bracket B3 snippet-backed for 3, null for 4 including the two game-record references. Completion needs a live-browser pass.
- `tam_other_sources.json` — 1 additional complete list (Proxy Scriptorium B3, related to the Nerd Leagues B3 build) and 23 rejected source groups with reasons (DeckCheck, MTGGoldfish, TableCommander, EDH.Wiki averages, etc. without complete attributable lists).

## Privacy

Author/creator identities in these datasets are stable pseudonyms
(`author-NNN`); e-mail addresses and profile handles are removed.
Pseudonyms preserve distinct-author counting without identifying people.
