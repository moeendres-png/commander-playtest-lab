"use strict";
// Commander Studio: Compare. The paired series of two revisions, the running series, the experiments and
// series of a deck and its card figures. Every figure comes from the server with its denominator and is
// SIMULATED_RESULT; this page only loads the boxes and hands them the deck that is chosen.

(() => {
  const $ = (id) => document.getElementById(id);
  const { el, num, api, fail, toast, recall, remember, workspaceText: t } = StudioUI;
  const LAST = "studio.compare.deck";
  const state = { decks: [], deckId: "", history: [], preset: null, active: null, list: [], audit: null, timer: null, token: 0 };
  const deck = () => state.decks.find((item) => item.deck_id === state.deckId) || null;
  // the revision main points to, else the first variant
  const head = (item) => { const branches = (item && item.branches) || []; return (branches.find((branch) => branch.branch === "main") || branches[0] || {}).revision_id || ""; };
  const commanders = () => (deck() && deck().commanders.length ? deck().commanders : [StudioCommander.current]);

  function openEntry() { $("deck-entry").open = true; $("deck-entry").scrollIntoView({ block: "start" }); $("deck-entry-target").focus({ preventScroll: true }); }
  const pairedDeps = () => ({
    h: el, api, fail: (error, quiet) => (quiet ? (StudioUI.workspaceEnglish() ? StudioUI.englishError(error) : StudioUI.germanError(error)) : fail(error)), toast,
    goBuild: openEntry,
    commanderQuery: commanders().map((name) => `commander=${encodeURIComponent(name)}`).join("&"),
    decks: () => state.decks,
    currentDeckId: () => state.deckId,
    currentRevision: () => head(deck()),
    pairedPreset: () => state.preset, clearPairedPreset: () => { state.preset = null; },
    activePaired: () => state.active, setActivePaired: (job) => { state.active = job; },
    pairedHistory: () => state.list,
    readinessAudit: () => state.audit, setReadinessAudit: (audit) => { state.audit = audit; },
    pollPaired, rerender: drawPaired,
    token: () => state.token, isCurrent: (token) => token === state.token,
  });
  function drawPaired() { state.token += 1; $("compare-body").replaceChildren(); renderPairedComparisonSection($("compare-body"), pairedDeps()); }
  function pollPaired(id) {
    clearTimeout(state.timer);
    const timer = state.timer = setTimeout(async () => {
      try {
        const job = await api(`/api/simulations/paired/${encodeURIComponent(id)}`);
        if (state.timer !== timer) return;
        state.active = job;
        if (["completed", "cancelled", "failed"].includes(job.status)) state.list = await api("/api/simulations/paired").catch(() => state.list);
        else pollPaired(id);
      } catch (error) {
        // ask again, unless a newer request is armed or the series is gone
        if (state.timer !== timer || (error && error.status === 404) || !state.active || state.active.series_id !== id) return;
        state.active.pollError = true;
        pollPaired(id);
      }
      refreshPairedSlots(pairedDeps());
    }, 1200);
  }
  function preset(baseRef, variantRef) {
    if (!baseRef || !variantRef || baseRef === variantRef) return;
    state.preset = { baseRef, variantRef };
    drawPaired();
    $("compare-body").scrollIntoView({ block: "start" });
  }
  async function openSeries(id) {
    try { state.active = await api(`/api/simulations/paired/${encodeURIComponent(id)}`); } catch (error) { fail(error); return; }
    drawPaired();
    if (["running", "pending"].includes(state.active.status)) pollPaired(id);
    $("compare-body").scrollIntoView({ block: "start" });
  }

  // ---------- one deck ----------
  function drawHistory() {
    const base = head(deck()), rows = state.history;
    $("revision-list").replaceChildren(el("div", { class: "table-wrap" }, el("table", { class: "revision-table" },
      el("thead", {}, el("tr", {}, [t("Saved", "Gespeichert"), t("Variant", "Variante"), t("Cards", "Karten"), t("Note", "Notiz"), ""].map((label) => el("th", {}, label)))),
      el("tbody", {}, rows.map((row) => el("tr", {},
        el("td", {}, String(row.created_at).replace("T", " ").replace("Z", "")),
        el("td", {}, row.branch || "–"),
        el("td", { class: "num" }, num(row.cards)),
        el("td", {}, StudioUI.displayDeckNote(row.note) || "–"),
        el("td", {}, el("div", { class: "actions" },
          row.revision_id === base ? el("span", { class: "pill" }, t("current", "aktuell")) : el("button", { type: "button", class: "small", onclick: () => preset(row.revision_id, base) }, t("Compare with the current one", "Mit dem aktuellen vergleichen")),
          el("a", { href: `/api/revisions/${encodeURIComponent(row.revision_id)}/export?format=moxfield`, download: `${row.revision_id}.txt` }, t("Text list", "Textliste"))))))))));
  }
  // What you wrote on the postgame sheets of this deck; never mixed with a simulated figure.
  function drawNotes(notes) {
    $("play-notes-slot").replaceChildren(!notes ? el("p", { class: "muted" }, t("The notes from played games could not be read.", "Die Notizen aus gespielten Partien konnten nicht gelesen werden."))
      : !notes.length ? "" : el("section", {}, el("h4", {}, t("Notes from played games", "Notizen aus gespielten Partien")),
        el("ul", { class: "play-notes" }, notes.map((note) => el("li", {}, el("b", {}, note.card_name || t("General", "Allgemein")), ` ${note.note_text} `,
          el("span", { class: "muted" }, String(note.created_at).slice(0, 16).replace("T", " ")))))));
  }
  async function loadDeck() {
    const id = state.deckId;
    state.audit = null;
    $("revisions").hidden = $("card-outcomes-slot").hidden = !id;
    drawPaired();
    if (!id) return;
    try { state.history = await api(`/api/decks/${encodeURIComponent(id)}/history`); } catch (error) { fail(error); return; }
    if (id !== state.deckId) return; // another deck was chosen meanwhile
    drawHistory();
    void api(`/api/decks/${encodeURIComponent(id)}/play-notes`).then((answer) => answer.notes, () => null).then((notes) => { if (id === state.deckId) drawNotes(notes); });
    void renderDeckSeries($("deck-series-slot"), state.history, { h: el, api, deckId: id, open: openSeries });
    void renderExperiments($("experiment-slot"), state.history, { h: el, api, deckId: id, openPaired: preset, onDecided: async (decision) => {
      const done = { adopted: t("Variant adopted: main shows this revision now.", "Variante übernommen: main zeigt jetzt diesen Stand."), "adoption-undone": t("Adoption undone: main shows the previous revision again.", "Übernahme zurückgenommen: main zeigt wieder den vorherigen Stand.") }[decision];
      await loadDecks(id);
      if (done) toast(done);
    } });
    void renderCardOutcomes($("card-outcomes-slot"), { h: el, api, deckId: id, baseRevision: head(deck()), dirty: false });
  }
  async function loadDecks(wanted) {
    state.decks = await api("/api/decks");
    const known = (id) => state.decks.some((item) => item.deck_id === id);
    const mine = state.decks.find((item) => item.commanders.includes(StudioCommander.current));
    state.deckId = [wanted, recall(LAST), mine && mine.deck_id, state.decks.length ? state.decks[0].deck_id : ""].find((id) => id && known(id)) || "";
    $("compare-deck").replaceChildren(...state.decks.map((item) => el("option", { value: item.deck_id }, item.name)));
    $("compare-deck").value = state.deckId;
    $("compare-deck").disabled = !state.decks.length;
    $("compare-notice").replaceChildren(state.decks.length ? "" : el("p", { class: "note" }, t("No deck is stored yet. Paste a deck list to start.", "Es ist noch kein Deck gespeichert. Füge zum Start eine Deckliste ein.")));
    StudioDeckList.mount($("deck-entry-form"), { decks: state.decks, stored: async (made) => { remember(LAST, made.deck_id); await loadDecks(made.deck_id); } });
    await loadDeck();
  }
  $("compare-deck").addEventListener("change", (event) => { state.deckId = event.target.value; remember(LAST, state.deckId); void loadDeck(); });

  async function load() {
    const query = new URLSearchParams(location.search);
    state.list = await api("/api/simulations/paired").catch(() => []);
    const running = state.list.find((job) => ["running", "pending"].includes(job.status));
    if (running) state.active = running;
    try { await loadDecks(query.get("deck")); } catch (error) {
      $("compare-notice").replaceChildren(StudioUI.renderErrorCard(StudioUI.classifyError(error, { context: "network" }), { retry: () => location.reload() }));
      return;
    }
    if (running) pollPaired(running.series_id);
    renderMissionControl($("mission-control-slot"), { h: el, api, fail, toast });
    if (query.get("series")) void openSeries(query.get("series"));
    else if (!state.decks.length || location.hash === "#deck-entry") openEntry();
  }
  void load();
})();
