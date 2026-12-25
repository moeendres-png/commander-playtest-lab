# R5-build-ui findings (commit 19b4f191c; paths relative to src/commander_lab/studio/static/)

### R5-build-ui-01 P2 BUG  tierliste.js:2383-2523 (init / endTierInitBusy)
Owner start finding (b): CONFIRMED. With an empty Studio store (fresh install) /api/evidence, /api/strength,
/api/roles/audit answer 404 ("commander not in the collection"); setView rejects, init().catch only toasts,
endTierInitBusy stops the timer but leaves the busy card with spinner in #pool-body for ever
("Loading the card pool … Running for 0 s"); no retry, only a transient toast "The commander, preset,
profile or universe is unknown." (misleading). Same for any failed /api/evidence.
VERIFIED: headless Chromium against create_app(empty dir), 8 s after load: busy=1, spinner=true
(scratchpad/find/tmp-R5-build-ui/srv.py + tl.js). decks/daten/bewertungen/index pages do not hang.
Fix: in init().catch, if (!state.data) replace #pool-body with tierError(error) + Retry button and name the
missing collection import. ~4 lines added. MATERIAL no.

### R5-build-ui-02 P2 BUG  app.js:1574-1589 loadSimilarDecks, app.js:1823-1836 loadLandAdvisor
Responses are applied without a key check and the busy key is never cleared on success. Request A, deck
edit, request B; B answers first, then A overwrites: cache key = A, busy = B → every later render returns
early, "calculating …" / "Comparing lands …" never ends (until another edit).
VERIFIED: node tmp-R5-build-ui/sim.js (extracts the three functions): 2 requests, cached key stale,
third call sends nothing. Fix: `if (key !== <current key>) return;` in both .then, or clear busy. MATERIAL no.

### R5-build-ui-03 P1 BUG  app.js:2183-2208 runEngineCheck/renderEngineCheck
state.engineCheck = {result, seq} is never reset on deck/variant switch (grep: only lines 2188-2193 write
it); changeSeq is bumped only by edits (882, 1438), loadBranchNow only copies it. After checking deck A and
switching to deck/variant B the "passed" result of A is shown for B with no stale note — a false PASS.
TRACED (loadBranch → loadBranchNow → renderEngineCheck). Fix: store deckId|branch with the result (or set
state.engineCheck = null in loadBranchNow) and ignore a late answer for another target. ~2 lines. MATERIAL no.

### R5-build-ui-04 P2 BUG  app.js:1570-1573, 1824, 1841; overview.js:360
Cache keys deck|branch|changeSeq|cohort assume every list change bumps changeSeq. loadBranch of the same
branch (afterExperimentDecision → adoption/undo, app.js:5611-5619) and adoptForeignDraft replace the list
without bumping it, so overview (land, castability, deck facts, deck doctor), similar decks and land
advisor keep the OLD list's figures. TRACED. Fix: bump a list-generation counter wherever state.list is
replaced and use it in these keys. MATERIAL no.

### R5-build-ui-05 P2 BUG  overview.js:398-436 with 138/151/171
renderDeckOverview swallows errors (.catch(() => null) for land-advisor, castability, deck-doctor; facts
toasts) and _buildOverviewNodes renders null as "Loading …": "Checking for differences …", "Loading bracket
facts …", "Loading data gaps …" stay for ever after a failed request. "Expand view" also freezes the
snapshot taken at click time. TRACED. Fix: store an error marker per slot and print "not available" +
retry. MATERIAL no.

### R5-build-ui-06 P2 BUG  app.js:2736-2765 pollPaired
The catch only console.warns and never re-arms the timer (pollBatch beside it shows an error + retry).
One failed GET leaves the paired-series monitor on "running" with frozen progress; only a user action in
paired.js restarts polling. TRACED (callers: paired.js:1081,1098,1406,1606). Fix: re-arm in catch (with a
visible "connection lost" note). ~3 lines. MATERIAL no.

### R5-build-ui-07 P2 BUG  app.js:4166-4216 openCard (note/labels)
Unsaved text is lost: saveMark/saveLabels, "☆ Favorite", "Exclude", "Add/Remove from deck" all re-run
openCard, which rebuilds the textarea from card.note and the label input from card.labels. Type a note,
click ☆ → note gone (PUT sends the old note). Saving labels drops a typed note and vice versa. TRACED.
Fix: carry note.value/labelInput.value over when re-rendering the same card. ~4 lines. MATERIAL no.

### R5-build-ui-08 P3 BUG  app.js:4171-4175 saveMark
Card object mutated before the PUT; not restored on failure, so later renders show (and the next save
sends) an unsaved favorite/exclusion/note. TRACED. Fix: assign after success.

### R5-build-ui-09 P3 BUG  app.js:4243-4247 + 4498-4516 loadCardTrend
onSettingsChange nulls cardTrend/cardTrendReq while the old request is in flight; the older answer can
arrive last and overwrite the newer one, and its finally nulls the newer promise. TRACED.
Fix: ticket/settings key check before assigning. ~3 lines.

### R5-build-ui-10 P3 BUG  app.js:5540/5621/5987 showHistory, openSeriesFromHistory
Click handler and series opener have no catch and there is no unhandledrejection handler: a failed
history/series request is silent (button does nothing). TRACED. Fix: .catch(fail).

### R5-build-ui-11 P3 DEAD  app.js:141-145 freqText; app.js:41,44,2333 diffData/diffDefault; app.js:3411 owned_only: state.ownedOnly
freqText has no caller (4040 is a local const); diffData is only assigned null, diffDefault never used;
state.ownedOnly does not exist (field is sent undefined; tokens route ignores it). TRACED (grep over
static + tests). ~6 lines.

### R5-build-ui-12 P3 DEAD  attach_ux.js (whole file, 229 lines)
No HTML loads it and no script references StudioAttachUX; only tests require() it
(tests/js/attach_ux.test.mjs, tests/unit/test_play_attachment_tuck_1939.py, one case in
test_play_ux_full_1935_1955.py). Its own test says the bridge publishes no attachments[] today. VERIFIED:
`grep -rn "attach_ux\|StudioAttachUX"` + loop over *.html/*.js (only file no page or script names).
Fix: delete file + its tests + docs/REPO_MAP.md entry. MATERIAL yes (>300 lines with tests).

### R5-build-ui-13 P3 DEAD/TEST  permanent_state.js:28-68, drag_target_ux.js:200-222, keywords.js:144-147, rating_import.js:37, tierliste_v4.js:65-78+316-331
Exported, no production caller, tests only (or nothing): exactStateKey (partie.js:1263-1265 has its own,
different copy of the key, so the test guards code the page does not run), extractZoneCastables,
bundleAttackerArrows, ARROW_LANGUAGES, reminderFor, round5, FILTER_OPTIONS and matchesFilter (the v4
filter slot was removed). TRACED (export scan + grep). ~100 lines plus their tests
(test_play_ux_full_1935_1955, test_play_ux_followups_1896_1898_1902, test_play_keyword_reminders_2030,
test_studio_tierliste_v4, test_studio_english_tierlist_2124).

### R5-build-ui-14 P3 DEAD  tierliste.js:59-67, 129-160, 417-427, 603-606, 1234-1253, 1484
SIGNAL_LABELS/signalLabel, COMPONENT_STATUS/componentStatus, simCell, spreadKindOf, componentNote,
listText: no caller in the page; only tests (test_studio_english_tierlist_2124, test_studio_evidence
::simCell, test_studio_static_guards::spreadKindOf) or nothing. VERIFIED: scan + grep over static+tests.
~80 lines.

### R5-build-ui-15 P3 DEAD  CSS selectors with no element
tierliste.css: .strength-form (33-35,84), .deviation-line/#deviations/.sgroup (36-39), .u-split,
.dist-wrap (60-61), .ucell (66,187), .reason-code, .conf/-high/-low (67-70), .unsharp (71),
.rankcell/.rank-line (129-130), .rank-band (194-195), .v4-filter-slot (225-226). base.css: .tnum (pinned
by test_studio_foundation_ui.py:162), .delta-pos, .badge-micro, .error-state. app.css: .ml-2,
.sim-failure-list. build.css: .tam-local-compare/-grid/-card (958-984). tam_decision.css:48
.tam-dc-oracle. VERIFIED: tmp-R5-build-ui/css2.py (class names absent from every JS/HTML/py string) +
grep. ~40 lines.

### R5-build-ui-16 P3 BUG  tierliste.js:1397-1416 + catch at ~1466 openCard
If /api/cards/{id}/evidence fails, the side panel keeps "Loading …", appends the error below, and has no
Close button (only the Escape key closes; no backdrop, #modal is pointer-events:none). TRACED.
Fix: in the catch replaceChildren(title, error, close button). ~3 lines.

### R5-build-ui-17 P3 SIMPLIFY  tierliste.js:1316-1327 whyBox + 1219-1233 usageBox + usageDetail
The card panel prints the same counted n/N of the same source three times (whyBox sentence, usageBox
sentence, usageDetail table). TRACED. Fix: keep usageBox, drop whyBox (~12 lines; a string-presence
assertion in test_studio_static_guards.py:856 pins it).

### R5-build-ui-18 P3 BUG  tierliste.js loadRoleAudit (~1540-1555)
No ticket: switching view global/commander quickly can leave the older role audit on screen. TRACED.

### R5-build-ui-19 P2 BUG  search.js:parseTermToken (field branch, "Unknown search field")
Typing a card name that contains a colon gives zero results and an "unknown search field" error:
"Summon: Bahamut" (and every Final Fantasy "Summon: …" card), "Circle of Protection: Red". Only the
quoted form works. VERIFIED: node, StudioSearch.rank(card,"Summon: Bahamut") → null + error.
Fix: an unknown field with no value (token ends in ':') is a plain word (~3 lines; keeps the error for
"foo:bar"). MATERIAL no.

### R5-build-ui-20 P3 BUG/DEAD  wishlist.js:765-781 chulanePurchaseRows
tamPurchaseRows already never uses a stale Scryfall value (basis null), so the `basis==="naeherung" &&
snapStale` branch is unreachable: staleApprox is always false and a row whose only price is stale reads
"unknown" instead of "unknown (stale)". withinBudget has no reader. VERIFIED: node (stale snapshot →
cents null, staleApprox false, approxStale true). Fix: use row.approx && row.approxStale; delete the
branch, staleApprox, withinBudget (~12 lines).

### R5-build-ui-21 P3 DUP  tam_abilities.js:40-46 and 625-631
contextKey is defined twice, byte-identical, in the same file (StudioTamDecision and StudioTamProvisional).
TRACED (grep -A6). Fix: one file-level function (~8 lines; also check tam_compare/others for reuse).

### R5-build-ui-22 P3 DEAD/DUP  ../tam_payability.py (808 lines, outside my list; twin of static/tam_payability.js)
The Python solver has no production caller: the only importer is tests/unit/test_tam_payability_2278.py;
the page runs the JS copy (index.html:190). Every rule change must be made twice and only the JS one is
what the user sees. VERIFIED: grep "tam_payability" over src, scripts, tests, config, .github,
qualification. Fix: delete the .py and its test (keep tests/js/tam_payability.test.mjs; move any case
only Python covers). ~808 lines + test. MATERIAL yes (size).

### R5-build-ui-23 P3 BUG  castability.js:~226-233 loadSampleHand
No request ticket: quick clicks on "New hand"/"Mulligan"/seed can render an older answer after a newer
one (the seed box then shows the new seed with the old hand). TRACED (deps.isCurrent only checks the deck
token). Fix: let t = ++seq; if (t !== seq) return. ~2 lines.

### R5-build-ui-24 P3 DEAD  castability.js:410-419 goldfishKeepableShare
Exported, never used by the page (renderGoldfish shows the server's p_keepable); only
test_studio_goldfish_b3.py:182,268. TRACED (grep). ~10 lines.

### R5-build-ui-25 P3 DUP  daten.js:loadAll (progressive .then renders + second full render after Promise.all)
Every section is rendered twice; the second pass closes any <details> the user already opened and repeats
work. The progressive handlers already cover all six sections. TRACED. Fix: drop the second render block,
keep the summary line (~7 lines).

### R5-build-ui-26 P2 BUG  decks.js:loadBrowser (also openDeckDetail)
No request ticket: filter changes each start a /api/deck-browser request (origin/cohort/unowned fire on
change). An older, slower answer overwrites the newer one, while the summary line lists the CURRENT
filters over the OLD counts (renderBrowser reads state.* for labels, state.data for numbers). Same for
openDeckDetail: close, open another deck → the first answer can replace the second. TRACED.
Fix: let seq; if (mine !== seq) return (~4 lines). MATERIAL no.

### R5-build-ui-27 P3 DEAD/TEST  curated_view/view.js:15-17 isAllowedDigest
No production use: the page verifies with verify()/verifiedText(); only tests/js/curated_view.test.mjs
tests this parallel check (tests code the page does not run). VERIFIED grep. ~3 lines + 3 asserts.

### R5-build-ui-28 P3 SIMPLIFY  rating_import.js (318) + tam_abilities.js:1368-1383
The Tam Finder tab "Model judgments (local import)" reads a RATING_SNAPSHOT_V2 manifest+JSONL that no
script, tool or dataset in this repo produces (grep guide_digest/oracle_fact_digest/RATING_SNAPSHOT:
only this file and tests/js/rating_import.test.mjs, 287 lines); the header says no real ratings ship.
An option nobody uses. TRACED (grep). Removal ~318 js + ~287 test + ~3 glue. Owner/lead decision
(Refs #2272), MATERIAL yes (>300 lines).

### R5-build-ui-29 P3 BUG  buildlist.js:showBuildList (~line 100)
After the await it writes into the shared #modal-box without checking that the dialog still shows the
build list: close it while /api/build-list runs, open a card → the late list replaces the card window
(on error too). TRACED. Fix: keep a marker node, return if !marker.isConnected (~3 lines). MATERIAL no.

### R5-build-ui-30 P3 BUG  allocation.js:9-15,23-26 + app.js:398
/api/allocation failure is swallowed (data = null): pool tiles then show "available" = card.available,
i.e. copies bound in saved decks count as free, under the title "Not reserved and not in a saved deck";
the card window drops the allocation block without a word. TRACED. Fix: show "unknown" / a note when
StudioAllocation.data is null after a failed load (~4 lines). MATERIAL no.

### R5-build-ui-31 P3 BUG  simulieren.js:show() (~line 190)
If loading a clicked series fails while another one is drawn (state.drawn set), the error is silent and
retried every 6 s for ever (also a 404/500), the old series stays on screen: the click looks dead.
TRACED. Fix: retry only when id equals the drawn id and the error is transient, else fail(error).
MATERIAL no.

## NOT_READ
- CSS files were not read line by line, only scanned by script for unused selectors and overridden declarations.
- `attach_ux.js` was read only in part (the whole file is unused).
- Long lines, mostly UI strings, were cut at 200 to 300 characters in several JS and HTML files.
