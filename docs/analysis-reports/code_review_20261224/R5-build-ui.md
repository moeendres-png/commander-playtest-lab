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
