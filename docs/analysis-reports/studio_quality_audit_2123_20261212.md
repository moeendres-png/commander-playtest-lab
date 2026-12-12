# Independent Studio quality audit — 2026-12-12 — v1 (PARTIAL)

Refs #2123, #1167, #1656, #1533, #2142, #2148, #2251, #2242, #2226, #1528, #2272, #2108, #2260. Independent read-only product audit; not release approval.

## Source and claim lock
- Main af2585ef56cd176bf74e7c676bea89b51d706899; tree b89985134b365fd2d3216880a962df49e3e2f8b7. Main re-read before issue publication, unchanged; initial snapshot 23 open issues plus one open PR. #2312 subsequently created. Recursive tree response not truncated; branch inventory first page only.
- #2302, #2305–#2309 and #2258 directly confirmed merged. Latest merge #2309 at 12:32 UTC. #2305 merge 4511db69879f59951a47d4d8b45c00d7ae8b8675, #2306 115f2daa5a64bd7b0558b17ce19d47e61a6a0956, #2307 b03d412b54bfd39af72b72dedd3637777d8c8f0e, #2308 1fe9fd190ba627889f2dc82244d1e7f16901f064.
- #2278/#2279 remain claimed by studio/tam-scenario-protection-acceptance; #2310 Chulane diagnostics claimed; rating lane #2311, simulation plan lane and existing #2226 identity work are not taken over. Audit claims #1167 comment 7652990896 and 7653130971. Report-only branch, no product changes.
- AGENTS and relevant charter/owner decision/onboarding excerpts and cited issue comments reviewed; not every listed module or every owner register line exhaustively read. Local Git DNS failure; no executable checkout, browser or native engine here. Python/Node/Java available, not evidence of installed Studio. No private inputs accessed for tests. No 429 during these reads.
- Pin authority config/rules_engines.json: a321e213c9bec166544153675ec720fcb0fa5b94; sealed qualification lab revision 27a179f0969109dd1c7b007ba494895878dc31c5. Sealed engine artifact digest e4802f045bccede1d18fac83f2be9fd28158f0788f97d0a20b2dab94ce91852f is historical, not the current runtime JAR digest. Windows CI reported BRIDGE_AHEAD_OF_QUALIFICATION and null jar SHA. Actual current local JAR/bridge hash/pilot fingerprint UNKNOWN. No re-pin or qualification claim.

## Ledger
All rows except R01 refer to the exact main/tree above. Evidence and execution verdict are independent. FAIL below means failure of a modeled assertion or a directly contradicted source contract, not a native run. All proposed full-repository negative tests NOT_RUN.

| ID | Priority / area | Evidence / verdict | Cause, reproduction, expected behavior, test and lane |
|---|---|---|---|
| B01 | P0 BUILD | CODE_DERIVED + SYNTHETIC/MODELED / FAIL; native NOT_RUN | app.js:4624–4626 revision save omits draft timestamp; web.py:2689–2691 cleanup; builder.py:2625–2655 deletes by base revision, not exact draft. Tab A and B share R0; B saves newer draft t2, A commits stale t1, creating R1. Cleanup deletes t2 despite successful head CAS. Model exact relevant SQL in separate connections: counterexample 1/1; base-R1 draft retained 1/1; timestamp guard control 1/1. Expected preserve newer draft or explicit conflict, no false cleanup success. Native two-client barrier test, branch unchanged until commit, assert complete newer JSON/timestamp after response, repeat stale A→B→A, retry, discard, transaction rollback. NEW #2312; separate BUILD claim required. |
| B02 | P2 candidate BUILD | CODE_DERIVED + MODELED / PARTIAL | decks.py:100–102,170–175; store.py:99–120; web.py:2675–2687; parent existence is global and FK accepts foreign revision. Synthetic schema admits cross-deck parent 1/1. Whether intentional copy/lineage is permitted remains UNKNOWN; do not prohibit legitimate copy without owner contract. Explicit clone vs same-deck save, foreign parent, missing base tests; dossier compare identity. No duplicate issue. |
| P01 | P1 PLAY | CODE_DERIVED + SYNTHETIC/MODELED / FAIL; native NOT_RUN | web.py:3957–3976 GET postgame calls record_play_session; postgame.py:385–426 selects deck/result from focus seat but human seat stays actual human; 482–529 replaces same game row. Human focus A→opponent B→A changes persisted attribution. Model 1/1 opponent overwrite and 1/1 ordering witness. GET must be byte-identical after initial DB open; separate perspective projection from canonical human-session write. Native GET order A→B→A, wrong/non-human focus, simultaneous reads, assert persisted exact deck/outcome/clicks unchanged. Existing #1662 comment 7653073208. |
| P02 | P1 PLAY | CODE_DERIVED / PARTIAL | Existing #2251: partie.js:2337–2405 and play_p1a.js:277–293 stale submission continuation; followTick partie.js:5937–5967 404/503 leaves legacy pending state path. No new runtime claim. Deferred POST A→B→A, stale frame, wrong seat, 404 retire/503 freeze/422 invalid, no action controls until fresh authorization. Existing lane. |
| S01 | P1 SIMULATE | CODE_DERIVED / PARTIAL | Existing #2226: paired_series.py:1423–1479 credits live exposures using winner seat without same identity predicate as paired_comparison.py:914–958; latter checks tested deck at seat but not B opponent identity against A here. _load_progress_jsonl:2254–2285 trusts outer arm/seed/seat and last duplicate; :2472–2480 feeds preloaded to resume. Test test_studio_paired_comparison.py:488–517 covers final misseated case only. Assert identical validator live/final/resume/export for wrong B deck/opponent, inner exposure wrong seed/seat, duplicate key, partial last line, failure only B, draw/technical loss. Handoff existing identity lane, no competition. |
| O01 | P1 acceptance gap | CODE_DERIVED / PARTIAL | backup.py:106–132 snapshots DB then copies games separately; test_studio_backup.py:123–198 concurrent note writer with fixed games file not coherent DB/log snapshot proof. Barrier: append/remove game log around DB capture; either coherent documented epoch or refuse/retry, restore validates referenced artifacts. No observed native corruption. #1533. |
| O02 | P2 acceptance gap | CODE_DERIVED / PARTIAL | backup.py:51–60 integrity_check and :197–247 restore manifest validation not equivalent to Studio schema/semantic validation; duplicate normalized paths and unrelated valid SQLite deserve rejection test. Also test symlink-outside-store policy (copy2 follows symlink unless controlled); no private data exported. #1533. |
| R01 | P2 BUILD PR | CODE_DERIVED / FAIL source contract; native NOT_RUN | #2311 head a540a87e4b5ee01a772bef26a8edcf70e0665983. rating_import.js:150–160 paginates pure function but mount:195 only default page 0 (25 rows), no mounted navigation/compare/filter controls. :202–212 ticket guards success not catch; stale A rejection overwrites B success. Test mounted 26+ matches, last row without exact name, compare across pages, deferred A/B rejection. Global bands and self-declared manifest digest cannot authorize real model import; synthetic only. Review 6313297799 (COMMENT, not approval/Fresh-Eye PASS). |

### Existing merged fixes and reserved lanes
Targeted reads of tam_compare.js confirm conflict rejection, tam_evidence_projection.py distinguishes unknown/conflict and attested source; tam_finder_price_snapshot.py binds canonical Oracle scope, rejects conflicting prices and distinguishes nonfoil/foil fallback; tam_reference_admission.py checks pinned capture/catalog/digests. These are source indicators, not independent regression PASS. #2307 nonplayable print helper and #2308 exact winner receipt still need mounted regression. #2278/#2279 read-only and A→B→A covered by their own claim, no new finding here. #2242 merged #2258; explicit zero-life not-lost acceptance needs actual runtime. Legacy ratings and multiplayer draw-window issues already assigned; not re-filed. No claim that all consumers, exports, cohorts, hidden-information paths or rules are exhaustively verified. control_campaign.py:891ff,1205ff reviewed read-only projection; no independent mutation proof.

## Directly verified CI evidence at main source lock
| Job | Actual evidence | Limitation |
|---|---|---|
| quality 150634138736 | success | automated CI, not Owner acceptance |
| security 150633444675 | success | not exhaustive privacy audit |
| infrastructure 150633014821 / exact-main-admission 150633930307 | success | not a new sealed qualification |
| human-seat-real-engine 150633015102 | 1 passed, 112 deselected, 0 skipped, 46.06 s | source test_human_seat_play_1169.py:1365–1439: TestClient, monkeypatched deck paths, seed 11, 2 seats, scripted human, natural finished/winner assertion; not browser, not 4/5/6 |
| windows-runtime 150633015009 | studio smoke 338 passed / 1 skipped (PID probe), other groups 7+2+1 passed | CI Windows, not Owner-PC; no native seat matrix inferred |
| release 150633014856 | successful packaging/roundtrip/checksums; artifact 16617006023, 1.25.0 exact-main SHA, unexpired until 2027-01-11 12:34:38 UTC | not downloaded, installed or manually tested; archive digest not JAR digest |
| recovery 150633014934 | success | not user-data restore |

PR #2311 exact head above: CI 48983874923; tests 2/4 job 150662790971 and quality 150663199407 failed; security passed. Windows running at read. Mergeable boolean alone not clean or release. No CI rerun triggered.

## Acceptance matrix — v1
All planned cases below are synthetic inputs unless explicitly native; common planned target source lock above, actual execution revision NONE/UNKNOWN, actual pin/bridge/JAR/pilot, deck fingerprint, seed, measured n/N UNKNOWN, logs/screenshots absent. Every case NOT_RUN here, not zero-success. Store must be isolated; do not expose private data. Commands are execution contracts, not claimed commands run. Use actual repository-supported entrypoints and test selectors, verify them on checkout before use.
| Test ID | Mode / proposed command or harness | Expected outcome / execution owner |
|---|---|---|
| B-100 | pytest tests/unit/test_studio_deck_to_series_roundtrip.py + synthetic 100-card A/B draft/commit/export | exact Oracle IDs/quantity/commander/revision, A/B lineage, invalid 99/101, duplicate nonbasic, DFC ambiguous, missing Oracle; no scope bleed, atomic conflict and stale draft tests; BUILD |
| B-MODEL | node --test tests/js/tam_provisional.test.mjs tests/js/tam_decision.test.mjs tests/js/tam_payability.test.mjs + mounted latest import suite | legacy/new model separation, 7,978 candidates only where correct scope, full filter/page, unknown vs zero, no usage/price/simulation effect on model; rating lane |
| B-REF | mounted Finder/Compare with synthetic matching, mismatched and absent receipt | exact print/finish/date/source; nonplayable print not playable, reference read-only, scope A/B/A; TAM lane |
| P-2 | native browser + pinned engine, 2-seat | legal human action, authoritative natural ending; CI API evidence separately above |
| P-3 | native 3-seat if allowed | same, independent record; determine support before execution |
| P-4 | native 4-seat | same plus Owner natural game separately |
| P-5 | native 5-seat | same, scroll board and overview |
| P-6 | native 6-seat | same, scroll board and overview |
| P-7/P-8 | distinct rejected 7- and 8-seat PLAY requests | no session/process created; not inferred from 6 |
| P-NEG | pytest tests/unit/test_human_seat_play_1169.py tests/unit/test_studio_play_from_builder.py tests/unit/test_studio_play_concede_1829.py + native delayed API tests | stale A/B/A, 404/503/422, replay/spectator/hidden information, 0 HP explicitly not-lost, no fabricated combat damage or decision |
| S-2 | native minimal paired SIMULATE 2 seats | plan→reserve→worker→live→final→resume→history/export, exact identity |
| S-3 | native 3-seat if supported | same; separate |
| S-4 | native 4-seat | same |
| S-5 | native 5-seat if supported | same; separate |
| S-6 | native 6-seat | same |
| S-7 | native 7-seat | same |
| S-8 | smallest feasible native 8-seat A/B after budget confirmed | same; no claim about effect size or power |
| S-9 | reject 9-seat before spawn | no reservation leak |
| S-NEG | pytest tests/unit/test_studio_paired_comparison.py plus actual series/resume/control tests | identity, duplicate seeds, opponent reorder, cancel/resume/worker death, missing artifact, censored/attempted n/N, independent seed clusters, no auto-rating |
| UI-1080/1440 | browser EN/DE each resolution | keyboard/focus, errors, no stale success, no hidden info in DOM/network; all four combinations separately |
| PRIV | isolated browser/DB/log inspection | no private data in remote requests/logs, name/notes XSS fixtures, read-only GET after migration |
| OPS | pytest tests/unit/test_studio_backup.py + actual isolated upgrade/restore and clean release setup | byte-identical reads, corruption/path aliases/foreign SQLite, DB/log cross-file consistency, disk full and rollback |
| OWNER-PC | actual release installed from zero by Owner | UNKNOWN/NOT_RUN; distinct from Windows CI |
| OWNER-PLAY | Owner plays natural 4-seat game through native page | <=2 clicks, <=10s measured per existing #1662 contract; UNKNOWN/NOT_RUN |

## #1533 six completion criteria (historical 2026-11-24 table refreshed only for examined evidence)
SR25 PLAY owner acceptance UNKNOWN; SR26 Chulane meaningful experiment NOT_RUN in this audit, Chat 3 design is not result; SR27 BUILD partial (integration and data-loss audit remains, Owner tier acceptance UNKNOWN); SR28 rule/numerical honesty PARTIAL (current bridge ahead, no exhaustive consumer check); SR29 docs PARTIAL (no exhaustive contradiction scan); SR30 clean Owner-PC deployment NOT_RUN, current CI release exists. No new qualification claim.

## Handoff / closure
New issue #2312, #1662 comment 7653073208, #2311 review 6313297799. Existing #2251/#2226 retain open scope. First fix B01, then canonical postgame identity and pair identity; independent checkout-based reviewer required for every implementation. Next audit session: read AGENTS, current main/tree/claims, recheck all findings against any intervening merge, run synthetic negatives first on isolated store, then native seat matrix using confirmed budget, collect exact runtime fingerprints and logs locally. Audit report only; no code commits, no product merge, no test execution in repository or Owner-PC. This report is not a full acceptance and must not be used as approval.