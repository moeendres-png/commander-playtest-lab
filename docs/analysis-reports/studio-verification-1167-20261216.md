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
reports 26,956 unassessed entries outside targeted views in the 31,552-entry TAM union
(4,576 numeric and 20 protected controls). The private tree was unavailable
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

## #2226 and #1528 — paired evidence

Local pytest passed 305/305 across batch and paired identity, paired comparison,
paired readiness, control statistics and 7–8 seat simulation suites. Both requested
native campaigns remain NOT_RUN.

1. For TAM, confirm the saved baseline and variant, seven ordered opponent revisions,
   cohort readiness and budget. Run two seeds without rotation, one worker and one
   game per JVM. Read back 4/4 linked terminal games and 2/2 uncensored pairs with
   their artifacts, wall time and memory before scaling.
2. For Chulane, lock the exact 38/39 swap, 100-card revisions, pods, margins, budget,
   common seeds and plan digest. Keep identical negative, P27 positive and first-hand
   hypergeometric controls separate. In `studio/web.py` the direct paired route passes
   `record_pilot_audit` explicitly, unlike the indexed experiment starter.
   Do not assume equivalent audit coverage or infer a land change.

## #1662 and #1656 — PLAY acceptance

Of #1657 through #1668, 11/12 were closed. #1662 still needs the Owner-PC path from
a saved revision to first decision in at most two clicks and ten seconds, followed by
Chulane against three AI opponents without hanging. Record three games for formal
acceptance per `docs/STUDIO_ABNAHME_PROTOKOLL.md`, block B. Focused Python checks
passed 28/28 (209 deselected) and the vorspulen JavaScript suite passed 7/7.
These checks do not substitute for the Owner's timing and play feedback.

## #1533 — package and qualification

[Release run](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/49523877195)
listed artifact 16869919068 for 1.25.0, expiring 2027-01-14. The download failed
(HTTP 403 on storage redirect). Its contents were not verified locally.
A separate local wheel installed on Linux and passed
`scripts/verify_studio_from_zero_1533.py` outside the checkout. Bridge status there
was UNKNOWN. In the source checkout the status was BRIDGE_AHEAD_OF_QUALIFICATION,
with 8/8 bridge label tests passing. E21 selects epoch `27a179f09691-2c53af626816`
and a draft release. The later bridge has no coverage from that epoch.
The Owner still needs to install the final package from scratch on Windows and
complete the acceptance protocol. No publication or reseal.

## #2123 — runtime checkpoint

Linux, two CPU quota, 8 GiB limit, bridge JAR SHA-256
`207ce023f0b052b4b6790d3f8643d9bb94ae2e4c35250e3a76801a9a007672c4`.
This checks Main. The [V18 BUILD report](https://github.com/moeendres-png/commander-playtest-lab/issues/2123#issuecomment-7759350307)
describes a different private tree. Its 32/32 browser flows were not rerun here.

- Broad PLAY tests passed 350/360 including the 28 focused cases. Ten native tests
  skipped without a configured bridge in that invocation. Separate native PLAY via
  `test_human_seat_play_1169.py` reached the end without concession for two seats,
  seed 11, 592 frames, transcript
  `5f445f7a74e7a9b77afaa4a44222f1685cf09f9e362a54d623d2030229745942`.
- Synthetic PLAY page checks (`test_play_scale_theatre_1952.py`,
  `test_play_animation_pipeline_1937.py`) needed Chromium launch access. With that
  access 41/43 passed under load. Five clicks took 1,450 ms against a strict
  <1,000 ms bound and the shockwave negative control missed the mutant.
  The two isolated retries passed 2/2 unchanged. No visual acceptance inferred.
- SIMULATE used `scripts/check_studio_series_identity.py --seeds 1 --workers 1 --games-per-jvm 1`
  with separate fresh work directories. This compares one standalone game with
  one series game, with no throughput claim. The first socket-enabled attempt
  timed out before the first frame in both arms. On the next attempt the standalone
  arm timed out and the series finished. Each attempt scored 0/1 identical.
  A completed arm alone cannot establish identity.

### Controlled follow-up on the same source

With no other test suite running, the fresh-directory single game still timed out
at zero frames and the series finished (0/1 identical). The trade-off in reusing H2
is that initialization cost falls outside the measured start. For the next probe,
`ENGINE_RUNTIME_DIRECTORY` pointed at an isolated copy of that completed run's
card database (file SHA-256 `3fd162f74840297d5a5c28c2c009509a3151210cb151dc8e1c580836b0209815`).
The work directory was new, seed and limits unchanged. Both games finished with
2,872 decisions, winner seat 1 and semantic transcript
`2f833902bdb2eb7528c2c5a2d44d9eef23d8287b8458cb096852e2c0ed38cc5c`.
This establishes 1/1 warm identity for the four-seat Chulane/precon smoke only.
Cold-start reliability remains open. This does not cover TAM or paired experiments.

In the nine additional native PLAY cases on Main, five passed (nested mana cancellation
with seed 2123004, first and last human seats at both five and six seats).
The five- and six-seat fixtures allow a scripted concession at the turn limit.
Four decision-class cases failed before startup. A second definition of
`_play_scripted_game` shadowed the native test helper. See #2443 for the isolated repair.
