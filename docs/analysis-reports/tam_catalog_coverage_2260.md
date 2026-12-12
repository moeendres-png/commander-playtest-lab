# TAM Finder catalog coverage, Refs #2260

The source was the local Oracle gzip with SHA-256 `f2177fb9c6a4266842f4badca1c1e1809a959dd685d74299d359133cb20d10ec`. A streaming recount grouped the 39,412 source records by `oracle_id` and found 39,412 distinct IDs. The source retained no verified publication date. All runtime checks used a disposable Studio store with a synthetic deck and no owner collection, review, or price data.

| Admission step | Oracle identities |
| --- | ---: |
| Commander legality `legal` | 32,652 |
| Of those, public `games` includes `paper` | 31,606 |
| Of those, deck-admissible candidates after excluding Tam and seven combined meld results | 31,598 |
| Known Oracle text on the admitted candidates, including known blank text | 31,598 / 31,598 |
| Structurally matched multiple faces | 846 / 31,598 |
| Front image reference present | 31,598 / 31,598 |
| Separate back image reference present | 486 / 846 multi-face cards |
| Classified Oracle mana/role or attributed guide role | 2,083 / 31,598 |
| Bundled guide note | 34 / 31,598 |
| Bundled explicit guide pick | 17 / 31,598 |

The 1,046 legal records outside the paper subset were digital-only in this source. Image coverage counts references. Printed layouts such as split spells share a single image. The roles count is descriptive and includes recognized mana modes. A legacy store without source-bound paper metadata shows that availability as unknown. Reimporting the local Oracle file restores the paper flags where its `games` field supplies them.

The archived evidence import on this exact catalog stopped before publishing rows. Its Archidekt manifest declared 139 valid lists and the validator accepted 133 including duplicates. Inclusion coverage is therefore unknown for this run. Local EUR coverage and exact model reviews are also unknown here because the disposable store had no such source data. The owner collection remained outside the measurement.

The native Discovery GET and exact shortlist read agreed on Oracle IDs for Counterspell, Swords to Plowshares, Cultivate, Nature’s Lore, Three Visits, and Witch-Blessed Meadow as the back face of Witch Enchanter. An offset of 2,040 returned 20 cards and the next offset was 2,060. A stale revision was rejected with HTTP 403. The regression fixtures also exercise duplicate names, invalid faces, known digital-only cards, banned cards, tokens, and deterministic name ordering with exact-name and exact-face precedence.

The additive data table stores imported paper availability against the Oracle ID and its source. The existing schema-22 version and export format stay in use. The legacy-store regression compares all existing table rows before and after the table is installed. Refreshes modify catalog rows and paper availability in the same writer transaction.
