# #1927 design note: control arms as plan blocks with a PASS/FAIL_CLOSED gate (phase 1, no code)

- **Date:** 2026-11-29 · **Refs:** `#1927`, `#1528`, `#1167`, `#1926`, `#1920` (PR #2041) · **Class:** `CODE_DERIVED` (design from the source at `main` `b5f66bdac`); nothing here was run. All future measurements stay `SIMULATED_RESULT`, tier-list weight 0 (`AGENTS.md` §1, §4). Held: SR8 (plan file before the first game), SR9 (`SIMULATED_RESULT` cohort), SR10 (packages and axes, not single swaps); XMage stays the only rules authority, no rule is decided here.
## Lead decisions 2026-11-29 (approved; they replace the recommendations of section 8)

1. Evidence binding: `table_hash`, `pilot_fingerprint`, `engine_pin` and the base deck hash must match between control and main arm, else the control is `UNKNOWN` (never `PASS`). A `bridge_jar_sha256` mismatch blocks the main arms unless the explicit confirmation of #1926 (`confirm_fingerprint_deviation` pattern) is given and recorded.
2. Campaign wrapper under `games/experiments/campaigns/<id>/` (`campaign.json`, `gate.json`); no schema change, no migration, `plan_sha` of existing plans unchanged.
3. Negative control = copy deck with its own `deck_id` and equal `deck_hash`; `resolve_plan` accepts a foreign `deck_id` for control members only (a non-control member with a foreign `deck_id` stays refused, pinned by a test).
4. Positive control `PASS` = sign only as in #1528; the detection limit (#2041 `below_detection_limit`) is shown before the start; no invented tolerance.
5. Negative control `PASS` = the #1528 CI rule (95 % cluster-t CI contains 0, or zero spread via `difference_pp == 0` and `tied_pairs == pairs_completed`); the discordant count is reported; no strict option.
6. Analytic: chi-square df=2 on bins 0-1 / 2-4 / 5+, alpha 0.01 per arm "from plan A1", no multiplicity correction; if any expected bin count is < 5 the analytic result is `UNKNOWN` (not `PASS`).
7. Gate advance = manual `start-main` only, no auto-chaining.
8. Below the detection limit = warning plus an explicit acknowledgement recorded in the campaign, not a block.
6a. **Lead amendment: adjacent-bin merging.** Decision 6 is refined, because with "expected bin < 5 gives UNKNOWN" the #1528 sample sizes (n = 80, expected 1.23 hands with 5+ lands at K = 27) could never pass. When an expected bin count is < 5, adjacent bins are merged (5+ into 2-4, then, if still < 5, 0-1 into the merged bin) until every expected count is >= 5, with df = bins - 1 (n = 80, K = 27: bins 0-1 / 2+, df = 1). Fewer than 2 bins left: `UNKNOWN`, never `PASS`; `FAIL` and `UNKNOWN` still block the gate. The result and every report show the original and merged bins, df, expected counts and "alpha 0.01 (alpha from plan A1)" (`control_stats.analytic_method_note`).
9. Everything not derivable (|delta| bound, contrast tolerance, minimum hands, multiplicity) is a named constant set to `None`, meaning `UNKNOWN`: the gate reports `UNKNOWN` and does not pass; never a default number.
10. The gate logic is MATERIAL class A (evidence semantics): independent review required. Phase 2a = backend and CLI only (no routes, no UI).

- **Real-engine control runs are `NOT_RUN` in the cloud container.** Every test of phase 2 uses fake players and fixtures (`play_override` of `start_series`, recorded summaries). No claim about the real engine follows from them.

## 0. What the code forces (read before the rest)

1. **One series = one variant.** `resolve_plan` refuses `len(variants) != 1`. The #1528 plan (base B36; N36, P27, V38, V40) is four series plus a check, so it cannot be one `ExperimentPlan`. The design needs a parent object, the **campaign**, whose members are ordinary `ExperimentPlan`s.
2. **N36 cannot be a second revision of the same deck.** `decks.create_revision` derives the id as `<deck_id>@<hash16>`: identical content under one `deck_id` is the same revision. `ExperimentPlan`/`start_series` refuse `base == variant`, `_arm_index` tells the arms apart by `deck_id`, and `resolve_plan` demands the variant belong to `plan.deck_id`. A negative control therefore needs a copy deck under its own `deck_id` with `deck_hash(copy) == deck_hash(base)`, and `resolve_plan` must accept a foreign `deck_id` for control members only. How #1528 built N36 is `UNKNOWN` (by hand, outside the store).
3. **Controls are already outside the Holm family** (`maturity.py` ~420-460: only `purpose == "confirmation"`, keyed by `(base_ref, table_hash)`), and played control seeds already count as "used" for a confirmation (same file, `used.extend`). Both match #1528.

## 1. Data model (no schema change, no DB migration; schema 22 stays)

**Campaign** = new file family beside the index, invisible to `rebuild_index` (it globs `exp-*/plan.json` only): `games/experiments/campaigns/<camp-id>/` with
- `campaign.json` (`studio-control-campaign-1`, written once, before the first control game; carries `campaign_sha = sha256_of(body)`): the registered pre-plan, the SR8 "plan before the first game" for the whole set.
- `gate.json` (`studio-control-gate-1`): append-only evaluations, atomic rewrite (like `run.json`); holds `members: {block_id: experiment_id}`, per-control state, gate state, reasons, released mains.

```json
{"schema":"studio-control-campaign-1","data_class":"SIMULATED_RESULT","campaign_id":"camp-...",
 "question":"...","deck_id":"chulane","base":{"revision_id":"..."},"table":{<TableSpec>},
 "gate":{"mode":"hold_main_until_controls_pass"},          // or "off": controls informational
 "controls":[
  {"block_id":"N36","type":"negative","variant":{"revision_id":"<copy deck>"},"budget_pairs":80,"first_seed":10000},
  {"block_id":"P27","type":"positive","variant":{"revision_id":"..."},"budget_pairs":80,"first_seed":11000,
   "expect":{"direction":"variant_worse","contrast_pp":null},"acknowledge_below_detection_limit":false},
  {"block_id":"HYP","type":"analytic","sources":["N36","P27"],"alpha":0.01,"bins":[[0,1],[2,4],[5,7]],"hand_size":7}],
 "main":[{"block_id":"V38","variant":{...},"budget_pairs":240,"first_seed":12000,"purpose":"confirmation",...},
         {"block_id":"V40",...}],
 "registered_member_plan_sha":{"N36":"...","V38":"..."}}      // resolved at registration, drift check at release
```
- Engine members expand 1:1 to `ExperimentPlan` (control: `purpose="control"`, `look_every_pairs == budget_pairs` = fixed budget as in the A1 plan; main: as written). Each runs through the unchanged `start_experiment` (start gate #1926, seed register, own `plan.json`/`plan_sha`). `start_experiment` gets one keyword `campaign: Mapping | None`, written into `provenance.campaign` (outside `plan_sha`, same precedent as `expected_fingerprints`) and into the `experiment` dict of the series file. A plan without it hashes and records exactly as before (pinned by a test).
- `analytic` has no series: it reads `first_dealt_hand` (`card_outcomes.SeatExposure`, with `revision_id`/`deck_hash`) from the games of its `sources`. K = land count of the arm's resolved deck, N = main-zone size, both derived from the snapshot, never user input. Reuse `castability.at_least_lands` (exact; bin = difference of two tails), no new hypergeometric code (`AGENTS.md` §9). Chi-square df=2 survival is `exp(-x/2)`, no new dependency.
- **Mains are not registered as experiments while held.** `campaign.json` fixes their full plan body; at release the exact plan is passed to `start_experiment`, and a changed resolved plan (deck hash drift) refuses. This avoids index rows without a series and keeps Holm families clean.

## 2. States, gate rule, PASS criteria

States of a control: `PENDING`, `RUNNING`, `PASS`, `FAIL` (measurement contradicts the control), `FAIL_CLOSED` (criterion not met, not contradicted: underpowered, as P27), `NOT_RUN` (no series/result file or plan not intact), `UNKNOWN` (cannot be judged: too few clusters, missing hands, evidence not bound). **Gate:** `PASS` iff every control is `PASS`; any `FAIL`/`FAIL_CLOSED` makes the gate `FAIL_CLOSED` (terminal, visible, with one reason per control); otherwise it is `PENDING`/`RUNNING`/`UNKNOWN`. `UNKNOWN`, `NOT_RUN` and a missing result never count as `PASS` and block mains while `gate.mode` is on. Mode `off`: mains start, the report still shows the controls and the text "gate off".

| Type | Statistic (field of the stored series result) | `PASS` | Else | Source |
|---|---|---|---|---|
| negative | `difference_ci95_pp` (95 % cluster-t; not `decision_ci_pp`, the look-adjusted one) | CI contains 0; or CI `None` with `difference_pp == 0` and `tied_pairs == pairs_completed` (zero spread, as N36 `0/80`) | CI excludes 0: `FAIL`; CI `None` otherwise (< 2 seed clusters): `UNKNOWN` | plan §2, controls §2 |
| positive | same CI, `expect.direction` | `variant_worse`: upper < 0 (`variant_better`: lower > 0) | CI contains 0: `FAIL_CLOSED`, reason shows `detectable_difference_pp` vs `contrast_pp`; wrong-sign CI: `FAIL`; `None`: `UNKNOWN` | controls §2 (P27 `[-18.951; +3.951]`, 16.162 pp) |
| analytic | chi-square df=2 on bins 0-1 / 2-4 / 5+ lands, observed vs exact, per arm deck | `p >= alpha` | `p < alpha`: `FAIL`; no source result or no hand: `NOT_RUN`/`UNKNOWN` | plan §3, controls §3 |

Common preconditions (else `NOT_RUN`/`UNKNOWN`, never `PASS`): series status "completed" with `counts_as_result`, `plan_intact`, `pairs_completed == budget_pairs` (A1: fixed budget, no early stop). **Evidence binding:** a control covers a main arm only if `table_hash`, `pilot_fingerprint`, `engine_pin` and the base `deck_hash` equal the main's (else `UNKNOWN`: "control does not cover this setup"); a different `bridge_jar_sha256` is a deviation (Q1).
**Not derivable from #1528, therefore `UNKNOWN` / Lead decision, no value invented:** a bound `|delta| < X` for the negative control (the plan says only "CI contains 0"); a tolerance of the observed vs the declared contrast (no magnitude was pre-stated for P27; the plan uses direction only); `alpha` of the analytic check (only the A1 plan gives `p >= 0.01`; the 11-24 plan says "no significant contradiction"); the minimum number of hands; multiplicity across arms; small-expected-count handling (5+ lands expects about 1.2 hands at n=80, chi-square is shaky there, #1528 used it anyway).
Two cautions: first hands of paired games with identical or slot-aligned decks are not independent samples (N36 hands = its base hands), so the sample is taken per distinct `(seed, seat)` per arm and never pooled with its own pair partner; the analytic check on **main** arms is a post-hoc validity check ("sonst wird die Serie verworfen") and cannot gate the main's start, it needs played games.

## 3. Seed blocks and Holm family

- Plan-time check on the resolved seed ranges (`resolve_plan` `seeds.first..last`): control blocks pairwise disjoint and disjoint from every main block (a refusal names both ranges). Main blocks may coincide with each other (V38/V40 both 12000, common random numbers; the deck revisions differ). `check_seed_register` still runs per member; no seed recycling between exploration and confirmation.
- Holm: the family is every non-withdrawn `confirmation` member with the same `(base_ref, table_hash)` (`{V38, V40}`); controls are never members. The report states the members. Risk: the existing grouping also pulls in confirmations of other campaigns with the same base and table, so a second campaign on B36 changes the first one's adjusted p (shown as family size, no new rule).

## 4. Audit trail: one report

`experiment_detail` (and the main series' result file via `experiment.campaign`) gets a `campaign` block: `campaign_id`, `campaign_sha`, gate mode/state/reasons, per control `{block_id, type, state, experiment_id, plan_sha, series_id, seeds, n/N, difference_pp, ci95, detectable_pp, discordant, bridge_jar_sha256, reason}`, the analytic table (K, N, E, SD, observed vs exact per bin, chi-square, p, n/N hands), and the registered-versus-played difference. At release the main series records a copy of the gate snapshot (state, evaluated-at, control ids and shas), so the main result file alone proves which controls it was released on. Every number with its n/N; nothing is summed over arms or series.

## 5. API and UI

- `POST /api/campaigns/preview` (read-only: validation, seed disjointness, per-block cost table, `below_detection_limit`; no write), `POST /api/campaigns` (register + start controls, sequentially), `GET /api/campaigns/{id}` (state + evaluation, read-only), `POST /api/campaigns/{id}/start-main` (pull gate, below). CLI: `experiment --campaign FILE --action preview|register|gate|start-main|run` (`run` waits in process like today's `experiment`).
- Pull gate: `start-main` recomputes the gate from the result files at that moment, refuses (409, reasons) unless `PASS`, starts each main once (exclusive `run.json` as today), and the #1926 fingerprint gate still applies. It survives a restart; nothing chains silently (Q7).
- Pre-start warning per positive block: `paired_series.planned_with_cost_table(budget, seats_per_seed, table_size, target_pp=contrast_pp)`; show `budget_detectable_pp_low/high`, `below_detection_limit`, the cost rows (reuse of #2041; "Paired: ungemessen" stays). Computed here: 80 pairs at 4 seats gives a planned band of 20.8-27.5 pp (measured 16.162); a 7.5 pp contrast needs 562-984 pairs, so even A1's 360 pairs (9.4-12.4 pp) shows the warning (conservative planning sd 0.63, #1590 measured band UNKNOWN). A block below the limit needs `acknowledge_below_detection_limit: true` (Q8).
- UI: no experiment plan form exists today (`paired.js` posts the plan-less `/api/simulations/paired`; `experiments.js` only lists, decides, withdraws). New `static/campaign.js`: block list (type select "Negativ (identisch)", "Positiv (bekannter Kontrast)", "Analytisch (Hypergeometrie-Gegenprobe)"), gate checkbox, cost table, state pills, a `FAIL_CLOSED` banner with the reasons, "Start main arms" enabled only when `PASS`. English UI text where new; numbers via `StudioUI.num`/number contract; DOM via `h()`.

## 6. The 1:1 rebuild test for #1528

`tests/unit/test_control_campaign_1528_rebuild.py` builds the campaign from the #1528 blocks and compares a **structure dict** (seeds and store ids removed) field by field with a dict transcribed from plan §2/§4: roles `[B36 base, N36 negative, P27 positive, V38 main, V40 main, HYP analytic]`; budgets `80/80/240/240`; purposes `control/control/confirmation/confirmation`; deck relations `N36 = identical hash`, `P27 = -9 lands/+9 creatures` (declared contrast), `V38 = +2`, `V40 = +4`; fixed budget on controls; Holm members `{V38, V40}`; analytic sources and bins; gate mode on; control blocks disjoint, main blocks equal. A golden SHA is added only as a stability pin (it proves nothing about correctness). Mutation cases: each changed field must change the structure.

## 7. Tests (names, what they pin; in writing order) and files

1. `test_hypergeom_bins_match_1528_table`: E/SD/bin probabilities for K 27/36/38/40 equal plan §3; chi-square p reproduces the controls report (B36 1.580/0.4538, N36 1.621/0.4447, P27 3.408/0.1820).
2. `test_negative_evaluator_cases`: N36 fixture `PASS` (zero spread), CI containing 0 `PASS`, CI excluding 0 `FAIL`, < 2 clusters `UNKNOWN`.
3. `test_positive_evaluator_cases`: P27 fixture `FAIL_CLOSED`; upper < 0 `PASS`; wrong sign `FAIL`; `variant_better` mirror; `None` `UNKNOWN`.
4. `test_gate_fold`: only all-`PASS` is `PASS`; `NOT_RUN`/`UNKNOWN`/missing file block; `FAIL_CLOSED` carries reasons; mode `off` does not block but shows.
5. `test_campaign_model_validation`: unique ids, controls fixed budget, seed disjointness (controls/main), shared main block allowed, negative copy-deck hash equality (a manipulated copy is refused at registration), analytic sources exist.
6. `test_campaign_1528_structure_rebuild` (section 6) and `test_plan_without_campaign_hashes_as_before`.
7. `test_positive_block_detection_limit_warning`: contrast 7.5 pp at 80 pairs warns, start needs the acknowledgement.
8. `test_start_main_pull_gate`: fake starter; refuses while held or `FAIL_CLOSED`, starts exactly once at `PASS`, refuses on stale evidence (table/pilot/pin/base hash), JAR mismatch needs confirmation, deck drift since registration refuses.
9. `test_negative_control_manipulated_arm_fails` (fake `play_override` whose variant outcomes diverge): control `FAIL`, gate `FAIL_CLOSED`, main never started.
10. `test_analytic_from_fixture_logs`: per-arm K, dedupe by `(seed, seat)`, missing hands `UNKNOWN`, small n.
11. `test_campaign_routes` (preview writes nothing, 409 on `start-main`), `test_experiment_detail_campaign_block`, `test_campaign_js_contract`.
- **Files:** new `studio/control_stats.py` (pure, ~150 lines), `studio/control_campaign.py` (~450), `static/campaign.js` (~250); edits `experiments.py` (+~50: `campaign` kwarg, control-member deck rule), `deck_series.py` (+~40), `web.py` (+~100), `__main__.py` (+~70), `index.html` (+1). Tests: 4-5 new files, ~35-45 test functions, ~700 lines. **Total about 1,700 lines in ~10 files**; split into 2a (stats, model, gate, CLI, tests 1-10, ~1,100 lines) and 2b (routes, UI, detail block, ~600). `pyproject.toml`, lock, `qualification/`, `engine-bridge/`, workflows: untouched. Class B MATERIAL (> 300 lines) needs the fresh-context review; the gate logic touches evidence semantics, so treat it as class A for review depth.

## 8. Risks, `NOT_RUN`, open questions for the Lead (each with recommendation)

Risks: wrong contrast produces `FAIL_CLOSED` again (mitigated by the warning, not removed); control copy decks clutter the deck list (hide by name prefix; a deck-table flag would be a schema change, avoided); controls cost wall time (N36 17 min + P27 14 min at 80 pairs); no reuse of a control across campaigns in phase 2.
`NOT_RUN`: all real-engine control runs, bridge/JAR behaviour, the A1 identity probe (`check_studio_series_identity.py`, a fourth criterion of the A1 plan, not modeled: possible later type `identity`), measured paired throughput (#2041 basis stays "ungemessen").

1. **Evidence binding, JAR mismatch** (#1528 controls ran on JAR `ec5321...`, the A1 plan names `33eead...`). Recommend: `table_hash`, `pilot_fingerprint`, `engine_pin`, base deck hash must match, else `UNKNOWN`; a JAR mismatch blocks with the #1926-style explicit confirmation and a permanent note. Reason: a control on another bridge does not certify this one.
2. **Campaign wrapper vs `controls` inside `ExperimentPlan`.** Recommend the wrapper: the plan model stays one-variant, `plan_sha` of existing plans cannot move, controls are shared by the Holm family.
3. **Negative-control copy deck** (section 0, item 2). Recommend a copy deck with its own `deck_id`, hash equality enforced, `resolve_plan` relaxed for control members only; the alternative (engine-level identical arms) touches series internals.
4. **Positive-control PASS:** sign-only as in #1528 vs a tolerance. Recommend sign-only; `contrast_pp` for planning and the detection-limit reason only.
5. **Negative-control strictness.** Recommend the #1528 rule (CI contains 0) with discordant count reported; a strict `discordant == 0` option and an `|delta|` bound only on your number.
6. **Analytic `alpha`:** 0.01 from the A1 plan for every arm, no multiplicity correction, bins as #1528, a note when an expected bin count is below 5. Please confirm or give another value.
7. **Gate advance:** manual pull (`start-main`) in phase 2, auto-chaining later if wanted; CLI `run` may wait in process.
8. **Below-limit start:** warn plus explicit acknowledgement, not a block (the planning band is conservative; blocking would stop A1 itself).
