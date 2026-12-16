# Studio verification, 2026-12-16

Source: main `479f89c517910d840e6255ae06882198c44ba1ea`, tree
`793ad4b65930cbeb4bf3cafbb95c09564f4d502f`, XMage
`a321e213c9bec166544153675ec720fcb0fa5b94`. Local checks below carry no CI credit.
The initial GitHub inventory had ten open issues and no open PRs.
All seven original #1167 children (#1168 through #1174) now report closed/completed.
The parent remains the coordination point for the newer work.

## #2280 — deferred

Recounted the ten `tam_archidekt_decks_*.json` files in
`data/research/tam_evidence_20261211/`. Select valid rows, group by bracket_reported,
deduplicate by fingerprint within each group, and count exact names in cards.
A is Ichormoon Gauntlet and B is Teferi, Master of Time.

| Bracket | Valid rows | Unique N | A | B | Both | Lift |
|---|---:|---:|---:|---:|---:|---:|
| B3 | 61 | 61 | 41 | 26 | 22 | 1.259 |
| B4 | 24 | 24 | 21 | 17 | 16 | 1.076 |
| B5 | 3 | 3 | 2 | 2 | 1 | withheld |

Lift = both × N / (A × B). Higher B4 joint frequency coincides with higher marginals.
These counts establish neither rules interactions nor strength. The import, protection
and payability suites (#2248, #2279, #2278) passed 96/96 locally. Those issues and
#2277 are closed. Resume only on a recurring practical BUILD question the existing
comparison cannot answer.

## #2108 — qualification still open

[Private review](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7763122246)
reports 26,956 unassessed entries outside targeted views. The private tree was unavailable
for an independent recount. Both files in `data/card_understanding/SHA256SUMS_v4`
verified locally. Integrity does not establish independent judgement. Require isolated
readers, documented custody, independent family verification and the existing qualification
gates before requesting approval. No score, S–F release or production import.

## #2205 — UNKNOWN

The local bridge JAR SHA-256 begins `207ce023`, different from the earlier reported
`f8aecd8b`. Verify artifact provenance before comparing runs. Capture the native
Shimmer Dragon activation with distinct untapped Clue and Treasure choices, including
the offered and selected IDs through the normal controller. Pilot unit suites
(mana and may, judgment) passed 199/199 and midgame replay twin tests passed 65/65.
None demonstrates this native offer. No pilot change is supported.
