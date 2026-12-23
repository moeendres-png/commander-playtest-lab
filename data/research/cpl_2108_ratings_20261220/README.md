# CPL #2108 provisional rating judgments (2026-12-20)

**Incomplete on its own.** `../cpl_2108_ratings_20261223/README.md` holds the missing 6,514 judgments,
the complete scaling and the commands that import both folders together. The importer replaces the row
file of a deck, so importing this folder alone drops judgments.

- `arbeitsurteile_vorlaeufig_20261220_part00..09.jsonl` (split only because of the 3 MiB file
  limit for `data/research/`; join with `cat arbeitsurteile_vorlaeufig_20261220_part*.jsonl`): 37,428 provisional working judgments (cards for the
  commanders Chulane and Tam, keyed by `oracle_id`, with `h_base`, role, reason, limit and
  player scaling). Consolidated from first readings, second readings and adjudicated conflicts.
- `skalierung_vorlaeufig_20261220.jsonl`: provisional player-count scaling readings for older
  judgments.
- Status: provisional working state, **not** a qualification. L3 non-land and TAM-land
  qualification are `NOT_RUN` (run `BLOCKED_EXPOSED_FAMILY_A`). The Studio shows them on the
  separate provisional track; they never enter the tier list as a weight.
- Import: `scripts/analysis/provisional_ratings_import_2108.py` (`--input`, `--scaling-input`).
- Stored here by Owner decision of 2026-12-21 (`AGENTS.md` section 12). No credentials, no
  private paths. Source copies: project folder `cpl-2108-arbeitsurteile/`.
