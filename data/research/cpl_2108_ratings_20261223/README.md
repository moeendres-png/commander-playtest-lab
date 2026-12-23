# CPL #2108 provisional rating judgments, state of 2026-12-21 (added 2026-12-23)

Together with `../cpl_2108_ratings_20261220/arbeitsurteile_*.jsonl` this is the full state of the
*provisional lane* in the Studio data folder on the Owner PC. It holds only what the older folder
lacks. The older working judgments (5,660 Chulane, 1,649 TAM) are a third source,
`../tam-chulane-judgments-20261213/research-judgments.zip`; all three together cover 18,680 Chulane
and 32,571 TAM cards. 7,283 of the scaling rows below belong to those older judgments.

| Files | Rows | Content |
|---|---|---|
| `zusatzurteile_vorlaeufig_20261221_part00..02.jsonl` | 6,514 | judgments not in the older folder: 1,999 Chulane, 4,515 TAM; 1,041 of them are lands (273 Chulane, 768 TAM) |
| `skalierung_vorlaeufig_20261221_part00..01.jsonl` | 10,050 | complete player-count scaling (6,167 Chulane, 3,883 TAM); replaces `skalierung_vorlaeufig_20261220.jsonl`, whose 8,788 rows are included with two added constant fields (`anchor_players`, `confidence`) |
| `korrekturen_vorlaeufig_20261221.jsonl` | 48 | corrections applied on top (12 Chulane, 36 TAM) |

Totals after import: 13,020 Chulane and 30,922 TAM judgments. Parts exist only because of the 3 MiB
file limit for `data/research/`.

## Status

Provisional working state, **not** a qualification. L3 non-land and TAM-land qualification are
`NOT_RUN`. The judgments never enter the tier list as a weight.

## Rebuild the Studio store

Run from the repository root. `$OUT` is a new, empty folder outside the repository. The importer
**replaces** the row file of a deck, so always pass the union of both folders.

```bash
OLD=data/research/cpl_2108_ratings_20261220; NEW=data/research/cpl_2108_ratings_20261223
IMP=scripts/analysis/provisional_ratings_import_2108.py; mkdir -p "$OUT/in"
cat $OLD/arbeitsurteile_*.jsonl $NEW/zusatzurteile_*.jsonl > "$OUT/in/rows.jsonl"
cat $NEW/skalierung_*.jsonl > "$OUT/in/scaling.jsonl"
cp $NEW/korrekturen_*.jsonl "$OUT/in/corrections.jsonl"
python $IMP --input "$OUT/in/rows.jsonl" --include-lands --data-folder "$OUT/data"
python $IMP --scaling-input "$OUT/in/scaling.jsonl" --data-folder "$OUT/data"
python $IMP --corrections-input "$OUT/in/corrections.jsonl" --data-folder "$OUT/data"
```

## Provenance and check

Read-only copy of the Owner PC store taken on 2026-12-23. SHA-256 of the files there and of the
rebuild:

| File | Owner PC | Rebuild |
|---|---|---|
| `chulane.jsonl` | `d7782118b21d481a73a2839e8aef212036586c876eefb7d5f4dadb49e780d422` | `2af44ba4cc19eef95ef14a90442e34458e71dfa6bb79b4e884ea57418108be1f` |
| `tam.jsonl` | `f98260434cc9808a8819c784a077c7a7f69665fd9e1478bd6bd8af62be199127` | `73d315b6730b380b0efc755b4fc8e3485913dad0086cc55c29ab770b70ca8a3e` |
| `chulane_scaling.jsonl` | `2a05898d1842988af7543b03389ec3a190d0a9bb6af669adf4dd2379ca4baab8` | same |
| `tam_scaling.jsonl` | `8c7fe8750fabbf3b82b7630b2f6c7fb8e51b6cb31211fde5da8c52a78b11afc4` | same |
| `chulane_corrections.jsonl` | `fa815d239db24cb1a92c8f7c2482334e39b6cc728335908503ebb58448e3bba3` | same |
| `tam_corrections.jsonl` | `6355723460309f6550af2cfe0da41c8093bdd3ed8ba0b17e9262adb7430abe55` | same |

The two row files differ in one field only: 1,249 rows (599 Chulane, 650 TAM) carry the neutral
`basis` label `second_reader_replaced` of the older repository folder instead of the label on the
Owner PC. All card ids, values, texts and scaling are equal.

Stored here by Owner decision of 2026-12-21 (`AGENTS.md` section 12). No credentials, no private
paths, no prices.
