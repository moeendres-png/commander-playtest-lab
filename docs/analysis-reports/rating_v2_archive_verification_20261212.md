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

The seven `audit/muse-integration-20261212` files at `e55fbfe96197886292e330f73a9cc6325f2fc279` cover rating import, Chulane diagnostics, simulation identity, PLAY/BUILD, TAM, archived ratings and CI, and an audit handoff. Packet 06 distinguishes previous semantic labels from its recalculation. It reports 212 previous decisions, split into 136 pass, 44 minor, 29 material, and 3 hold. These labels do not establish the requested F01–F20 rating closure. The independent rating audit identifies #2311 as a synthetic import candidate and documents the stale selection and self-declared authority cases. Neither this verifier nor an archive checksum can authorize that import. The V2 contexts remain historical. Any new 4–8-player model needs a separate declared contract and pilot with the requested context coverage. Production release stays blocked.

## Private freeze integrity

```sh
python scripts/analysis/rating_freeze_verify.py /path/to/private/freeze --manifest-sha256 "$TRUSTED_FREEZE_SHA256"
```

Supply the manifest hash from an independently trusted record. The local `freeze.json` uses `schema_version` 1 and an `artifacts` object. Its roles are `contract`, `validator`, `evaluator`, `rule_facts`, `draw_guard`, `draw_guard_evidence`, `audit_register`, `pilot_plan`, and `blind_inputs`. Each role declares a relative `path`, byte count `bytes`, and lowercase `sha256`. Every payload is hashed from disk. The receipt is strict JSON with `draw_guard_sha256`, `rule_facts_sha256`, and `blind_inputs_sha256`. These three values must match the bytes verified from the corresponding roles. A changed input therefore invalidates its old receipt even after an intentional manifest rewrite.

The structural `evidence_binding` failure identifies a receipt for different bytes. Mechanical rule errors and plausible-but-disputed scores require distinct review findings against the authoritative audit register. An integrity pass carries `semantics=UNVERIFIED` and `production_release=BLOCKED`. The authentic F01–F20 register, rule facts, Draw-Guard, frozen session plan and blinded inputs were unavailable in the verified public sources. No release manifest has been emitted from substitute content.

## Pilot reliability arithmetic

```sh
python scripts/analysis/rating_pilot_evidence.py /path/to/private/responses.json
```

The tool reads one deck-context panel per invocation. `panel` maps slots `A`, `B` and `C` to maps of the same 48 candidate IDs and their score or null. `retest` maps those slots to `[original_completion_utc, retest_start_utc, response_map]` with 12 sealed IDs from the panel in each response map. A separate blind session ledger must verify slot identity, selection, and times. The report shows pair coverage out of 144, complete numeric triads out of 48, and comparable retests out of 12 for each slot. Numeric checks use at least 44 complete triads as a conservative data-availability floor. The adjudicability gate of at least 44/48 still requires blind review of the individual cases. A retest median with incomplete pairs remains unverified. Missing scores cannot contribute to the ten-within-ten count.

The published criteria are ICC(2,1) at least 0.80, median absolute pair difference at most 10, at most 20% of absolute pair differences at least 15, median retest difference at most 5 and at least 10 of 12 within 10. The retest delay is at least 24 hours. An undefined coefficient or a missing measurement cannot pass its check. The separate holistic judgment, 24 role pairs, 12 mechanics, at least 12 Chulane edge cases, semantics, human holdout and sensitivity remain distinct. The tool reports reliability arithmetic with `production_release=BLOCKED` even when all numeric checks pass. No cross-family sessions or retests were run for this verification.
