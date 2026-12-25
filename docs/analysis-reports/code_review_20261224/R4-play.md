# R4-play — review at 19b4f191c

Scripts: `find/tmp-R4-play/` (t.js, t2.js, t3.py, t4.js, t.py, qual.py, dead2.py). S = `src/commander_lab/studio/static`.

### R4-play-01 P1 BUG  S/hand_ux.js:464 (consumers partie.js:3404-3426, drag_target_ux.js:9-37, zoom button partie.js:3345/3397)
A hand card with more than one engine option sends the first one without asking. The bridge orders the
options of one object by rule text (`XmageFullGamePlayer.abilitySortKey` 4292-4297). `CyclingAbility.getRule()`
starts "Cycling …" and channel starts "Channel …", `PlayLandAbility.getRule()` is "Play <name>", so for a Triome,
Spara's Headquarters or Boseiju the first option is the discard ability. With enough mana, a click or a drag
on the land activates cycling/channel and discards it instead of playing it; the mana payment that follows is
the only chance to cancel, and none when auto-pay runs. The other option cannot be reached from the card at all
(MDFC and split faces, cast + cycling), only from the text list. The badge says "Ability"; the page itself picks
between two engine options (AGENTS.md §2: no first-option choice). Board zones already open a menu for this case.
VERIFIED: `node t.js` → `Ketria Triome activated_ability cyc [cyc, land]`. Sort order TRACED in the bridge and the
fork (PlayLandAbility.java:82, CyclingAbility.java:48). Not run in a real engine game.
Fix: when `optionIds.length > 1`, `onHandCardActivate` opens the existing board menu (`openBoardMenu`, action
"menu") with these options; send directly only for exactly one. Test with land + cycling in both orders.
Same defect, smaller reach: castable tray (hand_ux.js:663, partie.js:3476). MATERIAL no.

### R4-play-02 P1 SEC  src/commander_lab/studio/games.py:838-866 (field games.py:385, shown partie.js:4751)
Live leak. `redact_frame_for_human_seats` keeps `options`, the number of legal options of an AI seat. On an AI
priority decision this is 1 + everything it could do now, including cards in its hidden hand; the "now" box prints
"N options". An opponent with untapped lands and "2 options" on your turn is holding a castable instant (or the
count of its known board abilities plus one).
VERIFIED: `python t.py` → redacted frame of an AI seat holding one castable card: `options: 2` (with nothing castable it is 1, the pass option; by code).
It is a count, not a card name. No test covers the field.
Fix: set `options` to None for non-human seats in the redactor (2 lines), print it only when it is a number, add
a §5 test. MATERIAL yes (hidden information).

### R4-play-03 P2 BUG  games.py:937-953, play.py:1533-1546
After a Studio restart or crash an unfinished human game is reported `running: true` for at least 600 s after its last log
entry (longer with a decision timeout), although human games live only in the Studio process and cannot continue.
The page polls "waiting", offers Concede, and Concede answers 404. VERIFIED: `t.py` → `running True result None pending None`.
Fix: in `InteractivePlayManager.snapshot`, a log with human seats and no session is ended at once (header rule in `read_game`:
human seats and not in `live_game_ids` → aborted without the stale wait). `snapshot` must also pass `live_ids()`.
Other `read_game` callers must pass live ids too, otherwise a live game would look aborted. MATERIAL no.

### R4-play-04 P2 BUG  S/partie.js:4283-4286
"Export game record (JSON)" links `?start=0&count=1000`, and 1000 is the route maximum. Longer games are cut without a word.
VERIFIED: `t3.py` with 1300 frames → `frames 1000, total 1300`. Real four-player games in the repo have 1824-2467 frames
(`docs/analysis-reports/shimmer-dragon-2205/real4p12_*.json`), so most exports are incomplete.
Fix: fetch in pages and save one Blob, or serve the log file itself. MATERIAL no.

### R4-play-05 P2 BUG  S/partie.js:1052 (`openCardZoom`)
`actions.querySelector("button")` is meant to be Close, but with `meta.onPlay` the first button is "Play land / To mana preview".
Enter or Space right after opening the zoom of a playable card plays it; a land drop cannot be undone. TRACED 1039-1053, callers 3345, 3397.
Fix: keep a reference to the Close button and focus that. MATERIAL no.

### R4-play-06 P2 BUG  S/partie.js:6338, 5665-5679
The game selector calls `openGame()` without a catch. openGame first clears the table and changes `state.gameId`, then awaits
`loadMore()`. A 404, an unreadable log or a lost connection leaves an empty table that says "The table is being set up …"
(partie_tisch.css, `#table:empty::after`) forever: no message, no polling. TRACED; no `unhandledrejection` handler exists in static/.
Fix: `.catch` that shows the existing error card. MATERIAL no.

### R4-play-07 P2 BUG  S/partie.js:2415-2421, play.py:1382-1384
A lost connection or the 35 s server timeout is shown as "Decision rejected: …", and the page does not reload the state. The command stays
queued and may still be accepted (`_enqueue_command` is not undone on TimeoutError), so the message is wrong. Only 409/422
are real refusals. TRACED. A resend is safe (decision_id is checked). Fix: for other errors say "No answer yet, reloading" and run the
same `loadMore()` as the stale branch. MATERIAL no.

### R4-play-08 P2 BUG  S/deckhud.js:68-71 and 155-157
A card with unknown mana value counts as mana value 0 in the deck HUD and the "Deck health" strip (`Number(null) === 0`), so it stands
in the 0 column and lowers the average. `builder.deck_shape` (builder.py, #2310) keeps it apart, and the module comment claims to be
a port of that function; the Numbers tab and the HUD therefore disagree. AGENTS.md §4: unknown is never 0.
VERIFIED: `node t4.js` → one 3-mana card plus one unknown: average 1.5 (server 3.0), curve[0] = 1. renderStacks (790) has the same expression.
Fix: skip null/"" in curve and average and count it as unknown, as the server does. MATERIAL no.

### R4-play-09 P3 SEC  S/partie.js:1995, 2075; play.py:392-407, 1313
In a running human game the header sends each AI deck's derived `deck_plan` (combos, win axes, tutor priorities) and a "Plan" button shows it.
The human usually picked those decks, so this may be wanted; I found no Owner decision for it. It is deck knowledge, not hand or library state. TRACED.
Fix, if unwanted: drop `deck_plan` of non-human seats until the result exists. MATERIAL yes.

### R4-play-10 P3 PERF  play.py:1435-1505
`InteractivePlayManager._sessions` never drops a finished game, and each session keeps `_frames` and `_raw_frames`. A synthetic four-player
frame costs about 22 KB for both (t.py); with about 2000 frames that is roughly 45 MB per game until the Studio stops. MODELED from the synthetic frame.
Fix: on session end drop it from the map; `snapshot` already falls back to the log. MATERIAL no.

### R4-play-11 P3 PERF  S/partie.js:2414, 2428
Every answer draws the whole table twice: `go()` renders while `submitting` is still true, the `finally` renders again. TRACED.
Fix: set the index without a render on success. Check that no control stays disabled. MATERIAL no.

### R4-play-12 P3 BUG  S/partie.js:5467-5472
One failed `/api/public-cards` request writes `null` for all requested names; `ensureCardFacts` then never asks again, so types, curves and combat
previews stay wrong until reload. TRACED. Fix: `return` in the catch. MATERIAL no.

### R4-play-13 P3 BUG  S/partie.js:2994-3003
Emptying a single number field (X, amount) and confirming sends 0 (`Number("") === 0`); joint fields accept "" as 0 too when the minimum is 0. TRACED.
Fix: treat "" and non-integers as invalid and disable the button, as `isJointValid` does for ranges. MATERIAL no.

### R4-play-14 P3 BUG  S/partie.js:1291-1306
The attacking/blocking/targeted marks always match by card name (`a.attacker === card.name`), so same-named permanents of all seats light up. TRACED.
Fix: match by object id where the frame carries it. MATERIAL no.

### R4-play-15 P3 DOC  German text in the English UI
turn_bar.js:213 "Spielbeginn" (VERIFIED t2.js), combat_preview_ux.js:1112 "Verteidiger" (dead code, see 17), partie.js:3888 "oben", deckhud.js:909
aria-label "Suchergebnisse" in both languages, and the data marker "(verdeckt)" shown as a card title at partie.js:1123 and 3360. Fix: English words. MATERIAL no.

### R4-play-16 P3 BUG  S/partie.js:5694
Opening a running human game in a second tab, or reloading, posts that tab's default speed and overrides the speed chosen before. TRACED.
Fix: take the speed from the snapshot, post only on a change. MATERIAL no.

### R4-play-17 P3 DEAD  modules with no caller but tests (about 890 JS lines)
Method: `qual.py` searches `Studio<Module>.<name>` and destructuring in all static JS/HTML; `dead2.py` and grep over src, tests, scripts, docs, config, .github, .claude.
Internal use inside a live function was excluded. No dynamic access (`Studio…[name]`) was found.
| File | What | Lines | Only caller |
|---|---|---|---|
| combat_preview_ux.js | `buildDefenderPicker` and its helpers 1010-1269, `MUST_BE_BLOCKED_RE` | 262 | test_play_defender_picker_1903.py |
| turn_bar.js | response profiles, halt config, step stops 63-175, `evaluateResponseProfile` 297-370 | 190 | test_play_phase_bar_decision_bar_1822_1823.py, test_play_step_stops_1900.py |
| board_ux.js | `detectConflictRecap`, `renderConflictRecap` 1101-1126, `createTriggerAutoOrder` to `formatPostGameSummary` 2030-2180 | 185 | test_play_ux_wave2_1945_1968.py, test_table_options_and_loss_1905_1925.py |
| seat_plate.js | mana summary, exposure radar 191-253, `lifeTier`, `commanderDamageTooltip` 274-293 | 85 | test_play_ux_full_1935_1955.py, test_play_ux_followups_1896_1898_1902.py |
| replay.js | `buildEliminationRecaps`, `renderEventIndex` 285-341 (also broken: reads `f.id`, the filters have `kind`; VERIFIED t2.js) | 59 | tests (partie.js has its own `renderEventIndex`) |
| prompts.js | command-zone presets 168-212 | 50 | test_cmd_zone_tax_1899.py |
| hand_ux.js | `playabilityCue`, `commanderCostBreakdown` 1128-1152 (works out the commander tax in the browser, against its own rule) | 25 | test_play_ux_followups_1896_1898_1902.py |
| audio_ux.js | `colorIdentityTimbre` 445-458 | 14 | test_play_ux_wave2_1945_1968.py |
| table_layout.js | `columnsFor` 14-19 | 7 | test_play_table_v2_1933.py |
| partie.js | `buildCommanderMatrix` branch 5859-5866: the function was removed, the line is always "unknown" (VERIFIED) | 7 | none |
Delete each with the test cases that have only this subject. The step stops and presets look like planned features that never reached the page. MATERIAL yes by size (over 300 lines).

### R4-play-18 P3 DEAD  partie.css:29, 30, 49, 71 (part), 72, 74, 75, 79, 81, 82, 286
Rules for `.seat-head`, `.seat-picks`, `.badge.hurt`, `.style-pick`, `.table-option-pick`, `.opp-deck`, `.inline-warn`, `.hand-hover-tip`: no HTML, JS or Python in the Studio
creates these classes (literal search). About 10 lines. partie.css also restates the same selectors three or four times (`#table`, `#controls`,
`.phase-bar`, `.decision-bar`); merging them is not proven safe here and not counted.

### R4-play-19 P3 DUP  two branches for optional arguments
play.py:1194-1216, play.py:671-680, web.py `new_game` (two pairs): each repeats the full call with and without `free_mulligans`/`range_of_influence`.
`create_game` has None defaults (full_game.py:2521). Fix: one call. About 35 lines. NOT CHECKED: whether test doubles with the short signature need a change. MATERIAL no.

### R4-play-20 P3 DUP  small duplicates
`UNCLEAN_SHUTDOWN_DISPOSITIONS` in play.py:80 and games.py:39; `formatSeatName` in board_ux.js:247 and 860; `summarize` and `healthSummary` in deckhud.js count
the same list twice with different pip rules (VERIFIED t4.js: a second face counts in one, not in the other, so two figures for the same thing stand on one screen).
Fix: one definition each; the HUD reads the health summary. About 40 lines. MATERIAL no.

### R4-play-21 P3 SIMPLIFY  play_batch.py:266-286
`runner_factory` exists for tests only (test_studio_series_fast.py). The default `_real_runner` is compared by identity and not called, so its body does nothing in this path.
Fix: default None, or let `_real_runner` build the runner. About 10 lines. MATERIAL no.

## Checked, no finding
Answers for an outdated decision (decision_id checked in play.py and the bridge, `state.click.decisionId` in the page); long poll, reload and late packets;
the parked human seat with bridge-death check; concede; HTML (text nodes only, no innerHTML on the page); game-id validation; CSRF marker and host check;
raw frames only after the result; the exposure of hands. The combat preview and the lethal ticker compute damage in the browser; they are labelled as projections,
never offer or send an option, and turn uncertain on text they do not model.

## Tests run
`pytest tests/unit/test_human_seat_play_1169.py`: 103 passed, 11 skipped (real engine: NOT_RUN).
`pytest tests/unit/test_play_step_stops_1900.py tests/unit/test_play_defender_picker_1903.py`: 12 passed (they test dead code).

## UNKNOWN
Not proven: whether prompts or choices of AI seats outside `target`/`choose_object` (class `choice`, `choose_use`) can name a hidden card, and whether a card exiled face
down reaches the browser by name. `objectLabel` has no face-down test for exiled cards, and `_is_private_selection` treats "exiled" as public
(synthetic frame, t.py: `chosen: ['Secret Card']`). Needs one bridge test with a face-down exile effect.

## NOT_READ
None of the listed files. Only the ends of some very long lines in tisch.css (lines 1-74) were cut in the output.

Total removable: about 980 lines (17: 884, 18: 10, 19: 35, 20: 40, 21: 10), without the matching tests.
