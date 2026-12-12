# Portable verification of the V2 diagnostic archive

Refs #2108, #2272. The archive entered `main` through #2317 at `9a50a36cc6e5f854264b12aefc61bfcdd7c63c8a`. The verification started from `c55ec0039a0bb65d4357c3bc609c290fb1dfe7eb` and uses the separately pinned manifest SHA-256 `fd0b7585285e0f7dab8ffe2694c40ebaab83a81ef9c13f18e3b9c355cc024f39`. The file-list, per-file bytes and digest, part concatenation and separate checksum file are checked. The verifier keeps the validated bytes in memory for parsing and prints aggregate counts only.

```sh
python scripts/analysis/rating_v2_verify.py data/card_understanding/v2_provisional_2026-12-12
```

| Deck context in the archive | Rows | Rated | Hold | Mean stored H | Median stored H |
| --- | ---: | ---: | ---: | ---: | ---: |
| TAM, Bracket 3, 4 players | 1,649 | 1,647 | 2 | 62.05 | 60 |
| Chulane, Bracket 3, 6–8 players | 6,329 | 6,324 | 5 | 56.56 | 55 |
| Combined deck-context records | 7,978 | 7,971 | 7 | — | — |

There are 7,163 distinct Oracle IDs in the combined archive and 815 IDs in both deck contexts. All 815 agree on the archived Oracle digest string. All 7,971 scored rows reproduce the published formula, band and 5-point raster. All seven hold rows have null scores and no rating band. TAM represents hold criteria as an all-null object and Chulane as null. These are counts of the published review archive. The current legal catalog has a separate denominator.

The archive declares 8,197 rule claims. The verifier checks the transport shape and does not infer a rules verdict from arithmetic, citation fields, or hashes of unknown provenance. The source bytes for those rule facts and a separately bound Draw-Guard were absent from the published archive. Its pilot metrics report TAM ICC(2,1) 0.751267 against a 0.80 gate and Chulane 0.903739. Raw responses for that diagnostic, separate holistic sessions, cross-family runs, a human holdout and a 24-hour retest are unavailable in this archive. CI on #2317 verified repository integration rather than these method gates.

The `audit/muse-integration-20261212` packets cover integration findings on rating import, Chulane diagnostics and simulation identity. Those findings do not establish the requested F01–F20 rating closure. The independent rating audit notes that #2311 is a synthetic import candidate and documents the stale selection and self-declared authority cases. Neither this verifier nor an archive checksum can authorize that import. The V2 contexts remain historical. Any new 4–8-player model needs a separate declared contract and pilot with the requested context coverage. Production release stays blocked.
