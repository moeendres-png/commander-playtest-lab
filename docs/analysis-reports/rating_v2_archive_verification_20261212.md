# Portable verification tools for private rating freezes

Refs #2108, #2272. The superseded V2 score archive was removed from the current
tree by owner instruction on 2026-12-13. The curated judgments merged in #2373 are
the current research snapshot; they remain provisional and are not a production rating.
The generic private-freeze and pilot-evidence tools below remain available for a
separately declared future contract. Production release stays blocked.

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
