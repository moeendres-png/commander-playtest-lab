# R1-studio-core review @19b4f191c

## Start finding (a): "database ready" = file exists

### R1-studio-core-01 P1 BUG  src/commander_lab/engine/rules/full_game.py:1120
Scenario (VERIFIED): runtime/db/cards.h2.mv.db exists but holds no complete card set (0 bytes; or left by a killed scan).
`ensure_shared_card_repository` returns False at once (engine never started) = the owner's "warm-up OK in 0.0 s"
(that text itself is not in this checkout). Each private slot copies the empty file, the first game scans in the
slot under the 120 s request timeout -> BRIDGE_TIMEOUT -> forced kill -> slot db deleted -> next game copies the
empty file again. A slot build that DOES succeed is never promoted because `shared/db/cards.h2.mv.db` exists.
So it never heals until a person deletes the file.
Cmd: find/tmp-R1-studio-core/db.py -> "warm-up on empty file -> built: False"; "after graceful: shared size 0";
"after forced kill: slot db present False"; "next game slot copy size: 0".
Places that decide "ready" (all TRACED):
 1. full_game.py:1120 warm-up entry `shared_db.is_file()`
 2. full_game.py:1135 while waiting for the warm-up lock
 3. full_game.py:1141 after taking the lock
 4. full_game.py:1162 `return shared_db.is_file()` (reports "built")
 5. full_game.py:849 `source_file.is_file()` (slot copies the shared db)
 6. full_game.py:857-861 slot "current" = file + size:mtime marker of the source (inherits a bad source)
 7. full_game.py:899-903 promotion: refused when the shared FILE exists; accepts any built file on graceful shutdown
 8. studio/simulations.py:2226-2234 + 2301-2337 only caller of the warm-up (workers>1 and >1 chunk); docstring :2304 "fast stat check"
 9. qualification/current_boundary/row_pool.py:43 `(shared/db).is_dir()` (qualification only, directory existence)
10. scripts/prepare_studio_card_repository.py:54 is_file and st_size>0 (measurement helper only)
Not deciding: Java XmageDeckImporter.ensureRepositoryReady (XmageDeckImporter.java:376-450) runs CardScanner.scan per
JVM and adds missing cards, so it is correct, only slow. doctor/oneclick/launch never look at the db at all.
Smallest right check: ONE predicate `ready(db_dir) = cards.h2.mv.db is file AND db_dir/"cards.ready" is file`, where
"cards.ready" is written only after `import_deck` answered OK (scan finished) and the JVM shut down gracefully; use it
at 1-5 and 7, and let a successful build replace a not-ready shared db (remove, then rename). `st_size > 0` alone
catches only the 0-byte case, not a schema-only / half-scanned file (CardScanner saves cards at the very end).
Existing installs: one extra warm-up (scan of a complete db adds nothing). Tests writing b"h2" as a db
(tests/unit/test_sim_cold_start_warmup_2100.py, test_full_game_private_card_repository.py) need the marker.
MATERIAL yes (engine lane).

## catalog.py

### R1-studio-core-02 P2 BUG  src/commander_lab/studio/catalog.py:545-560
A full Oracle import that yields no card rows still runs `DELETE FROM scryfall_card*` and reports success.
VERIFIED (find/tmp-R1-studio-core/cat.py): a valid one-line JSON array -> "second import reports 0 stored 0"
(catalog wiped; `_objects` reads one object per line and skips lists silently; same for any non-card file).
Smallest fix: `if not rows: raise ValueError(...)` before the delete transaction. Lines removable 0. MATERIAL no.

## sources.py

### R1-studio-core-03 P3 DUP  src/commander_lab/studio/sources.py:826-920
`load_spellbook_combo_partners` re-implements the parsing of `_combo_cards_of` (same commander match, cards + any_of).
TRACED (both read). Fix: one `_combo_names(data, commander) -> list[set[str]]`; lines removable ~20. MATERIAL no.

### R1-studio-core-04 P3 SIMPLIFY  src/commander_lab/studio/sources.py:1050-1200 + __main__.py:1833-1880
"Pool gap matrix" + example report + writer are a second, CLI-only gap matrix beside gap_matrix.py
(`studio sources --gap-report/--example-report`; only callers: that CLI and test_studio_sources.py; documented in
docs/research/SOURCE_INVENTORY_AND_GAP_MATRIX.md:351). Not dead; no BUILD/PLAY/SIMULATE route uses it.
`calculate_card_coverage_record` IS used by evidence.py:607 and stays. Removable ~200 lines + tests. Owner-scope call.
Also: spellbook path default is CWD-relative (:837,:892) while all other modules use the repo-absolute path, so the
CLI silently sees no combos from another directory; the matrix ignores commander_names for combos (:1085).
MATERIAL no.

## oneclick.py / importers.py (verified)

### R1-studio-core-05 P2 BUG  src/commander_lab/studio/oneclick.py:1170-1178 (+1153)
A first import that fails AFTER the inventory step is never retried and is shown green on the next start.
`import-all` commits "Sammlung" first and skips later steps after a failure (import_all.py:506-520,672); next start
`store_zustand` = "voll" (card count>0) -> "Sammlung und Kartendaten sind importiert." GRUEN. The message
promises "beim nächsten Start versucht der Starter es erneut"; IMPORT_MARKER is written but never decides anything.
VERIFIED (find/tmp-R1-studio-core/test_erst.py): first rot, second grün, import-all not run again.
Fix: decide by the marker (voll but no marker and no successful scryfall rows -> run again / report yellow);
smallest: `if zustand == "voll" and marker.is_file()` -> green, `voll` without marker but scryfall_card>0 -> green
(manual import), else re-run. MATERIAL no.

### R1-studio-core-06 P2 BUG  src/commander_lab/studio/importers.py import_hub_corpus
`DELETE FROM corpus_deck_card` removes the cards of EVERY deck, but only hub decks are written back; other decks of
the same commander keep their corpus_deck / corpus_deck_part rows with 0 cards (__main__ only refuses the import
when another commander has rows). VERIFIED (find/tmp-R1-studio-core/p1.py: rows by deck [('d1',0),('h1',1)]).
Fix: delete by the deck_ids being imported (or delete those decks completely). MATERIAL no.

### R1-studio-core-07 P2 BUG  src/commander_lab/studio/importers.py import_card_marks
A marks file with only `card_name,favorite` wipes existing `excluded` and `note` of those cards.
VERIFIED (p1.py: (excluded,note) (1,'my note') -> (0,'')). Also an unknown card_id aborts the whole file with a raw
`IntegrityError: FOREIGN KEY constraint failed` (P3). Fix: update only columns present in the row. MATERIAL no.

### R1-studio-core-08 P3 BUG  src/commander_lab/studio/importers.py _flag
"UNKNOWN"/"unbekannt" become 0 (= "no"), not NULL; unknown must stay unknown. VERIFIED (p1.py `_flag unknown 0`).
Fix: return None for unknown words. MATERIAL no.

### R1-studio-core-09 P2 BUG  src/commander_lab/studio/__main__.py:143 + importers.py:1342
`import-simulation` stamps every report with the hard-coded default pin "d73c1016a0"; the report itself carries no
engine commit (scripts/deckbau_eval.py writes none), so an older report is recorded as run on the current pin, and
the literal must be hand-edited at every repin (last: 3107f14ae). TRACED.
Fix: default None -> store "UNKNOWN" (or require --engine-pin). MATERIAL yes (evidence provenance).

### R1-studio-core-10 P3 BUG  src/commander_lab/studio/importers.py:1240-1243
Missing games_planned/completed/failed/wins_fractional are stored as 0 (unknown written as 0). TRACED.
Fix: reject a summary without games_completed/wins_fractional. MATERIAL yes (evidence).

### R1-studio-core-11 P3 BUG  src/commander_lab/studio/importers.py:1864-1905 (playgroup atlas)
Rows without a resolvable identity are skipped with no count; a broken `top_commanders`/`final_zones` JSON string
becomes [] after the old rows were already deleted. TRACED. Fix: count skips; `continue` before DELETE on bad JSON.

## dead / duplicate (none of these files is named under qualification/ or WS17_SHA256SUMS)

### R1-studio-core-12 P3 DEAD  src/commander_lab/studio/images.py:35, 247-277 + __main__.py:30,305,1357
`cached_image` (test-only: test_studio_builder.py:266,274, test_studio_printing_images.py:250),
`cached_image_by_name` (test-only: test_studio_games.py:237, printing_images:251), `image_folder` (test-only:
printing_images:248,320), `fetch_images` + CLI `fetch-images` (no-op stub; requires --commander and ignores it;
docs/STUDIO_DECKBUILDER.md:58,1377 still describe a local image cache). TRACED (grep src, scripts, tests, config,
docs, .claude, .cmd). Fix: delete stubs, CLI branch, doc lines, stub asserts. ~45 lines. MATERIAL no.

### R1-studio-core-13 P3 DEAD  src/commander_lab/studio/research_import.py:10,25,31-44
`capture_date`, `_DATE` and the docstring bullet: zero references anywhere. TRACED. ~18 lines. MATERIAL no.

### R1-studio-core-14 P3 DEAD  src/commander_lab/studio/tam_import.py:38
`TAM_IDENTITY` unused (the used one is spellbook_shells.py:33). TRACED. 1 line.

### R1-studio-core-15 P3 DUP  src/commander_lab/studio/web.py:3999-4050
`new_game` calls play_manager.start_game and launch.start_game twice each; the branches differ only by passing
free_mulligans/range_of_influence, whose defaults are None (play.py:1456, launch.py:1068). TRACED.
Fix: one call each. ~28 lines. MATERIAL no.

### R1-studio-core-16 P3 DUP  src/commander_lab/studio/images.py:180-218
The same SELECT three times and a redundant `elif not name.endswith(" Token")`. TRACED. Loop over two names, ~25 lines.

### R1-studio-core-17 P3 BUG  src/commander_lab/studio/decklist_import.py:42,163,212,310
Decks imported for another commander (`import-decklists --commander X`, `import-all --decklists`) still get cohort
"chulane" / "commander:chulane"; commander_binding itself is correct (corpus_audit.py:218 describes the cohort as
"exactly this commander"). TRACED. Fix: derive the cohort from the commander. MATERIAL no.

### R1-studio-core-18 P3 BUG  src/commander_lab/studio/__main__.py:1081-1086
A `--seat-style` item without ':' is dropped silently and the game runs with the default style. TRACED. Fix: error.

### R1-studio-core-19 P3 BUG  src/commander_lab/studio/catalog.py import_cohort
A CSV without a `deck_id` column empties the cohort and reports decks 0 / unknown 0.
TRACED. Fix: refuse when no deck_id was read. MATERIAL no.

## Checked and refuted
Web routes with unknown commander/deck/revision answer 200/404, no 500 (find/tmp-R1-studio-core/probe.py);
StudioStore.open under a concurrent writer does not block (~3 ms); re-register of a corpus deck keeps its cards;
series/campaign files are under games/ and are backed up; web-created deck ids are slugs, so backup's ':' rule is safe;
inline x-studio checks in web.py are on GET routes (needed: the middleware skips GET).

## NOT_READ
None of the 18 listed files. (Outside the list, only the ranges named above were read: full_game.py, simulations.py,
XmageDeckImporter.java, mage CardScanner/CardRepository.)
