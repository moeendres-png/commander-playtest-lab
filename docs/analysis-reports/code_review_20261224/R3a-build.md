# R3a-build review report (commit 19b4f191c)

## Findings

### R3a-build-01 P2 BUG  src/commander_lab/studio/decks.py:1322
Deck dossier export always prints "Ø Manawert ohne Länder: unbekannt": it reads `shape["average_mana_value"]`, but `builder.deck_shape` returns `mana_value` / `mana_value_known`.
VERIFIED: find/tmp-R3a-build/dossier.py prints "Ø Manawert ohne Länder: unbekannt" while deck_shape returns {'mana_value': 3.0, 'mana_value_known': 3.0}.
Fix: read `shape["mana_value"]` (decide what to show with unknown values: known average plus count of unknown). ~1 line. MATERIAL no.

### R3a-build-02 P2 BUG  src/commander_lab/studio/decks.py:1375-1380
Dossier role lines print "<role>: cnt / <nonland> Nichtländer", but `builder.deck_roles` counts every main-zone card including lands, so numerator and denominator are different populations (result like "ramp: 29 / 1 Nichtländer").
VERIFIED: same script.
Fix: denominator = all main-zone cards (label "Karten"), or count nonlands only. ~2 lines. MATERIAL no.

### R3a-build-03 P2 BUG  src/commander_lab/studio/castability.py `draw_sample_hand._can_cast` (~l.1180-1192)
The sample hand counts a dual land once per colour and ignores hybrid/Phyrexian symbols, so it reports unpayable spells as payable ("N von M Zaubern sind allein mit diesen Ländern bezahlbar", tisch.js). Tundra + Forest "can pay" {W}{U} (Tundra pays only one); {B/R}{B/R} is "payable" with W/U/G lands. This is the exact error deck_castability fixed in #1751 (module text, point 3).
VERIFIED: find/tmp-R3a-build/hand.py (same base: `_joint` returns with_both=0, sample hand says True). `_joint` itself matched brute force on 1500 random cases.
Fix: reuse `_joint(groups_of_kept_lands, nonland=0, draws=n_lands, min_lands=mv, need)` >0 for the colour test; report hybrid cards as unknown (None) or include them as one group requirement. ~10 lines, replaces ~8. MATERIAL no.

### R3a-build-04 P3 DEAD  src/commander_lab/studio/signals.py (SignalFileReport, import_signal_file, import_signals_directory, Mapping branch of evaluate_core_signal_rate_alarms)
Only callers: tests/unit/test_signal_rate_alarm_1416.py. SignalFileReport mirrors the FileReport TypedDict field by field (to_dict/from_dict) and import_signal_file is a second import path beside import_signals (would misread combos/decklist/topdeck files as bracket files).
TRACED: grep over src/scripts/tests. Fix: delete; port the test to import_signals. ~150 lines. MATERIAL no.

### R3a-build-05 P2 BUG  src/commander_lab/studio/packages.py build_plan step status (~l.690)
A role step shows the green badge "in mittlerer Hälfte" (static/packages.js:68) when only `known_spans // 2` of its roles lie in p25–p75: 3 of 7 for interaction. Rare roles with p25 = 0 count as "in span" at 0 cards, so a deck with no removal/board wipe/counterspell/protection can be badged "in middle half".
TRACED: status = "IN_SPAN" if in_span_count >= max(1, known_spans // 2). Fix: require all known roles in span, or show "x von y Rollen in der Hälfte". ~3 lines. MATERIAL no.

### R3a-build-06 P3 BUG  src/commander_lab/studio/packages.py upgrade_path (~l.815,830)
`float(dcard.mana_value or 0.0)` / `pcard.mana_value or 0.0`: an unknown mana value is used as 0 and shown as a numeric "Δ MW" (packages.js:231) — violates "unknown is never 0". TRACED. Fix: send mv_delta None and print "unbekannt". ~4 lines. MATERIAL no.
