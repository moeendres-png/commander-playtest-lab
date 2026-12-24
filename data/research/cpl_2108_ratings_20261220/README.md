# CPL #2108 provisional rating judgments (2026-12-20)

**Incomplete on its own.** `../cpl_2108_ratings_20261223/README.md` holds the missing 6,514 judgments
and the complete scaling.

- `arbeitsurteile_vorlaeufig_20261220_part00..09.jsonl` (split only because of the 3 MiB file
  limit for `data/research/`; join with `cat arbeitsurteile_vorlaeufig_20261220_part*.jsonl`): 37,428 provisional working judgments (cards for the
  commanders Chulane and Tam, keyed by `oracle_id`, with `h_base`, role, reason, limit and
  player scaling). Consolidated from first readings, second readings and adjudicated conflicts.
- `skalierung_vorlaeufig_20261220.jsonl`: provisional player-count scaling readings for older
  judgments.
- Status: history, **not** a qualification. L3 non-land and TAM-land qualification stayed
  `NOT_RUN` (run `BLOCKED_EXPOSED_FAMILY_A`). The Studio no longer reads or imports these files;
  its ratings live in `data/ratings/`. The importer was removed (Refs #2532).
- Stored here by Owner decision of 2026-12-21 (`AGENTS.md` section 12). No credentials, no
  private paths. Source copies: project folder `cpl-2108-arbeitsurteile/`.
