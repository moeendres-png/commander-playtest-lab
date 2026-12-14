# Offline research H preview (Refs #2272)

Open `index.html` locally in a modern browser with Web Crypto, select the deck and a research JSONL file, then choose **Review locally**. Changing the deck or file, clearing, or leaving discards the view. A replacement starts empty. No startup hook, storage, Finder join, CSV conversion, S–F assignment or live effect. V2 is unchanged.

This is a self-declared 6-seat B3 scenario, not observed play. The reader verifies schema and package-internal integrity only. It has no trusted roster: another sender can replace IDs, face claims or decisions and recompute every hash. Never infer ownership, verified Oracle text, completeness or authorization from this view. Only use trusted local files. Do not copy real data to this repository.

## Wire contract

One UTF-8 file (no BOM, LF after every line including the last, max 32 MiB). Each line is a compact canonical JSON array as produced by JavaScript JSON.stringify, not an object. Header under 8192 bytes and each data line at most 8192 UTF-16 code units. All hashes are lowercase SHA-256 hex.

1. Header: `["RESEARCH_H_V1",commander_oracle_id,rubric,6,"B3",YYYY-MM-DD,source_sha256,count,payload_sha256,scope_sha256]`. Date is the source snapshot's UTC date, source hash binds its exact bytes. Rubric tags are TAM_WALKERS_H1 or CHULANE_FINITE_H1, paired with the Commander IDs in preview.js. Payload hash covers exact bytes following the first LF.
2. Exactly 1–20000 rows in ascending lowercase canonical Oracle UUID order, excluding that commander: `[oracle_id,name,faces_sha256,role,H,first,supplement,second,status,reason,conditions]`. The face claim hashes the ordered full source face array, UTF-8 canonical compact JSON with object keys sorted and Unicode unescaped. Keep all faces together. Scope hash covers UTF-8 JSON.stringify of `[commander_oracle_id,rubric,6,"B3",date,source_sha256,[oracle_id,name,faces_sha256],...]` with the row triples in file order.
3. All H fields: null or integer 0–100 by five. First and supplement cannot both be numeric. Unknown: all null. Hold: working H null. Single: H equals the only numeric primary (first or supplement), second null. Reviewed: both primary and second numeric, H exactly one of them. Use lowercase statuses. Reason and conditions are mandatory; identify corrections, distinct sources and why the retained reading was selected there. Never encode a missing reading as zero.
4. Test with `node --test tests/js/{rating_import,research_h}.test.mjs` in Bash. Only synthetic examples belong in tests.
