"use strict";
// Commander Studio: Simulate. One table, many games: set it up, watch the field of games fill, read what
// the series says. Every figure comes from the series record of the server and carries its denominator;
// a series is SIMULATED_RESULT, stands alone and never counts for the tier list.

const StudioSeries = (() => {
  // ---------- pure helpers (tested in node) ----------
  const known = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
  const running = (batch) => Boolean(batch) && (batch.status === "running" || batch.status === "pending");
  // The class of one finished record. A draw is no loss, a failed or stopped game is no result.
  function gameClass(game) {
    if (!game || typeof game !== "object") return null;
    if (game.status !== "finished") return game.failure_class === "Cancelled" ? "cancelled" : "failed";
    if (game.candidate_won) return "won";
    return Array.isArray(game.winner_seats) && game.winner_seats.length ? "lost" : "draw";
  }
  // One cell per planned game: the recorded games in seed order, then those the engine has played but not
  // handed over yet (it reports results per block), then the open ones. Nothing is guessed about either.
  function field(batch) {
    const bySeed = new Map();
    for (const game of batch.games || []) bySeed.set(known(game.seed) ? Number(game.seed) : game.game_id, game); // a repeated game replaces its failed try
    const cells = [...bySeed.values()].sort((a, b) => Number(a.seed) - Number(b.seed)).map((game) => ({ kind: gameClass(game), game }));
    const planned = known(batch.games_planned) ? Number(batch.games_planned) : cells.length;
    const reported = cells.filter((cell) => cell.kind !== "failed" && cell.kind !== "cancelled").length;
    const unread = running(batch) && known(batch.games_played) ? Math.max(0, Number(batch.games_played) - reported) : 0;
    for (let i = 0; cells.length < planned; i += 1) cells.push({ kind: i < unread ? "played" : "waiting", game: null });
    return cells;
  }
  // The figures of a series: the final summary, else what is known so far. The rate counts games with a
  // winner; without one there is no rate, not a zero.
  function figures(batch) {
    const part = batch.summary || batch.interim_summary || {}, ci = part.confidence_interval_95 || {};
    const decided = known(part.games_decided) ? Number(part.games_decided) : known(part.games_completed) ? Number(part.games_completed) : 0;
    const exact = known(part.games_decided); // an older record names only the completed games, draws included
    const has = decided > 0 && known(part.win_rate_percent);
    // a finished record names the winners per game, not per seat: the same count, shared wins shared
    const won = (batch.games || []).filter((game) => ["won", "lost"].includes(gameClass(game)));
    const table = Number(batch.table_size) || (batch.opponent_ids || []).length + 1;
    const counted = won.length && won.length === decided ? Array.from({ length: table }, (_, seat) => ({ seat: seat + 1, games: decided, wins: won.reduce((sum, game) => sum + (game.winner_seats.includes(seat) ? 1 / game.winner_seats.length : 0), 0) })) : [];
    return {
      decided, exact, planned: known(batch.games_planned) ? Number(batch.games_planned) : null,
      wins: known(part.wins_fractional) ? Number(part.wins_fractional) : null,
      rate: has ? Number(part.win_rate_percent) : null,
      low: has && known(ci.lower_percent) ? Number(ci.lower_percent) : null, high: has && known(ci.upper_percent) ? Number(ci.upper_percent) : null,
      drawn: known(batch.games_drawn) ? Number(batch.games_drawn) : null, failed: Number(batch.games_failed) || 0, cancelled: Number(batch.games_cancelled) || 0,
      rounds: known(part.mean_rounds) ? Number(part.mean_rounds) : null,
      seats: (Array.isArray(part.by_seat) && part.by_seat.length ? part.by_seat : counted).map((seat) => ({ seat: seat.seat, wins: known(seat.wins) ? Number(seat.wins) : null, games: known(seat.games) ? Number(seat.games) : 0 })),
      placements: part.placements_modeled && Array.isArray(part.placements_modeled.by_seat) ? new Map(part.placements_modeled.by_seat.map((seat) => [seat.seat, known(seat.mean_placement) ? { mean: Number(seat.mean_placement), of: Number(seat.games) - (Number(seat.unknown) || 0), games: Number(seat.games) } : null])) : new Map(),
    };
  }
  // The preset's name when the table matches the prefix of a preset (2..8 seats), else a table of one's own.
  function podName(opponents, pods) {
    if (!Array.isArray(opponents) || !opponents.length) return "custom";
    const found = Object.entries(pods || {}).find(
      ([, ids]) => Array.isArray(ids) && ids.length >= opponents.length && opponents.every((id, index) => id === ids[index]),
    );
    return found ? found[0] : "custom";
  }
  const SEATS = 8; // the released table size of a series; the server holds the lock (guard test)
  // A series that was cut off, by the user or by the end of the Studio, or that failed/lacks failed games can go on.
  const resumable = (batch) => !running(batch) && (["cancelled", "interrupted", "failed"].includes(batch.status) || Number(batch.games_failed) > 0);
  function unverifiedNote(batch, english) {
    const raw = batch && Array.isArray(batch.resume_unverified) ? batch.resume_unverified : [];
    const labels = {
      bridge_jar_sha256: english ? "Bridge JAR" : "Bridge-JAR",
      engine_pin: english ? "engine pin" : "Engine-Pin",
      pilot_fingerprint: english ? "pilot fingerprint" : "Pilot-Fingerabdruck",
    };
    const fields = raw.filter((item) => typeof item === "string" && item.trim()).map((item) => labels[item] || item);
    if (!fields.length) return "";
    const list = fields.join(", ");
    return english
      ? `Resumed without verifying against the first part: ${list}.`
      : `Fortgesetzt ohne Prüfung gegen den ersten Teil: ${list}.`;
  }
  const pure = { resumable, unverifiedNote, gameClass, field, figures, podName, running, SEATS };
  if (typeof document === "undefined" || typeof StudioUI === "undefined" || !document.getElementById("series-list")) return pure;

  // ---------- page ----------
  const $ = (id) => document.getElementById(id);
  const { el, num, numFlex, api, fail, workspaceText: t } = StudioUI;
  const MIN = 2, MAX = SEATS;
  const COUNTS = [5, 10, 20, 50, 100], LAST = "studio.simulate.lastTable";
  const read = () => { try { return JSON.parse(localStorage.getItem(LAST)); } catch (error) { return null; } };
  const saved = read();
  const state = { table: null, round: null, count: saved && COUNTS.includes(saved.games) ? saved.games : 10, busy: false, shown: null, list: [], timer: 0, drawn: "" };
  const percent = (value) => `${num(value, 1)} %`;

  const startButton = el("button", { type: "button", class: "round-start", onclick: () => { void start(); } });
  const startNote = el("p", { class: "round-start-note", role: "status" });
  const countBox = el("div", { class: "games-choice", role: "group", "aria-label": t("Number of games", "Zahl der Partien") },
    COUNTS.map((count) => el("button", { type: "button", "data-count": String(count), onclick: () => { state.count = count; drawStart(); } }, String(count))));

  function drawStart() {
    const engine = state.table && state.table.engine;
    const problem = !engine || !engine.ready ? t("The engine is not ready.", "Die Engine ist nicht bereit.") : state.round ? state.round.problem() : "";
    for (const button of countBox.children) button.setAttribute("aria-pressed", String(Number(button.dataset.count) === state.count));
    startButton.disabled = state.busy || Boolean(problem);
    startButton.textContent = state.busy ? t("Starting …", "Startet …") : t(`Play ${num(state.count)} games`, `${num(state.count)} Partien spielen`);
    startNote.textContent = problem;
  }
  async function start() {
    if (state.busy) return;
    state.busy = true; drawStart();
    const { round } = state.round, opponents = round.opponents.map((entry) => entry.id);
    try {
      const made = await api("/api/simulations/batch", "POST", {
        revision_id: round.own, pod: podName(opponents, state.table.pods), opponent_ids: opponents, table_size: opponents.length + 1,
        games_count: state.count, base_seed: Math.max(0, Math.floor(Number($("seed").value) || 0)),
      });
      try { localStorage.setItem(LAST, JSON.stringify({ revision_id: round.own, opponents, games: state.count })); } catch (error) { /* private mode: no memory */ }
      notice();
      await show(made.batch_id, { focus: true });
      void loadList();
    } catch (error) {
      notice(StudioUI.renderErrorCard(StudioUI.classifyError(error, { context: "batch" }), { retry: () => { void start(); } }));
      $("notice").scrollIntoView({ block: "center" });
    } finally { state.busy = false; drawStart(); }
  }
  function notice(...extra) { $("notice").replaceChildren(...StudioUI.kids(StudioRound.engineNotice(state.table && state.table.engine), ...extra)); }

  // ---------- one series ----------
  const deckOf = (id) => (state.round ? state.round.deck(id) : null);
  function commanderOf(batch, seat) {
    if (seat === 0) {
      const own = (state.table && state.table.decks || []).find((deck) => deck.deck_id === batch.deck_id);
      return own ? (own.commanders || [])[0] : null;
    }
    const deck = deckOf((batch.opponent_ids || [])[seat - 1]);
    return deck ? (deck.commanders || [])[0] : null;
  }
  const nameOf = (batch, seat) => StudioRound.shortName(commanderOf(batch, seat)) || (seat === 0 ? batch.deck_id : (batch.opponent_ids || [])[seat - 1]) || `${t("seat", "Platz")} ${seat + 1}`;
  function cellNode(batch, cell) {
    const { kind, game } = cell;
    if (kind === "waiting" || kind === "played") return el("span", { class: `cell ${kind}`, title: kind === "played" ? t("Played, result follows with its block", "Gespielt, das Ergebnis folgt mit seinem Block") : t("Not played yet", "Noch nicht gespielt") });
    const winner = Array.isArray(game.winner_seats) ? game.winner_seats[0] : null;
    const words = { won: t("Your deck won", "Dein Deck gewann"), lost: t(`${nameOf(batch, winner)} won`, `${nameOf(batch, winner)} gewann`), draw: t("Draw", "Unentschieden"), cancelled: t("Stopped", "Abgebrochen"), failed: t("Failed", "Fehlgeschlagen") }[kind];
    const rounds = known(game.rounds) ? `, ${num(game.rounds)} ${t("rounds", "Runden")}` : "";
    const label = `${words}, Seed ${game.seed}${rounds}. ${t("Watch the replay", "Aufzeichnung ansehen")}`;
    return el("a", { class: `cell ${kind}`, href: `partie.html?partie=${encodeURIComponent(game.game_id)}`, title: label, "aria-label": label },
      kind === "won" ? StudioRound.art(commanderOf(batch, 0), { lazy: false }) : kind === "lost" ? StudioRound.art(commanderOf(batch, winner), { lazy: false }) : null,
      kind === "lost" ? null : el("span", { class: "cell-tag" }, { won: t("Win", "Sieg"), draw: t("Draw", "Remis"), cancelled: t("Stopped", "Abbruch"), failed: t("Failed", "Fehler") }[kind]));
  }
  const at = (node, values) => { for (const [key, value] of Object.entries(values)) node.style.setProperty(key, value); return node; };
  function intervalNode(figure, seats) {
    if (figure.low === null || figure.high === null) return null;
    const even = 100 / seats;
    return el("div", { class: "interval", role: "img", "aria-label": t(`95% Wilson interval ${percent(figure.low)} to ${percent(figure.high)}, rate ${percent(figure.rate)}, equal chance ${percent(even)}`, `95-%-Wilson-Intervall ${percent(figure.low)} bis ${percent(figure.high)}, Siegrate ${percent(figure.rate)}, gleiche Chance ${percent(even)}`) },
      el("span", { class: "interval-scale" }, "0 %"), el("span", { class: "interval-scale end" }, "100 %"),
      at(el("span", { class: "interval-band" }), { "--from": `${figure.low}%`, "--wide": `${figure.high - figure.low}%` }),
      at(el("span", { class: "interval-even" }), { "--at": `${even}%` }),
      at(el("span", { class: "interval-dot" }), { "--at": `${figure.rate}%` }));
  }
  function seriesNode(batch) {
    const figure = figures(batch), cells = field(batch), live = running(batch), seats = Number(batch.table_size) || (batch.opponent_ids || []).length + 1;
    const statusText = live ? t("running", "läuft") : { completed: t("finished", "fertig"), cancelled: t("stopped, partial result", "gestoppt, Teilergebnis"), interrupted: t("interrupted, partial result", "unterbrochen, Teilergebnis"), failed: t("failed", "fehlgeschlagen") }[batch.status] || batch.status;
    const act = async (tail) => { try { await api(`/api/simulations/batch/${encodeURIComponent(batch.batch_id)}/${tail}`, "POST"); await show(batch.batch_id); } catch (error) { fail(error); } };
    const winsText = figure.wins === null ? "–" : numFlex(figure.wins, 2);
    const qualification = batch.bridge_qualification || {};
    const outsideSeats = batch.outside_qualified_seat_range === true || qualification.outside_qualified_seat_range === true || (Number.isInteger(seats) && seats >= 2 && seats !== 4);
    const qualPill = batch.covered_by_sealed_epoch && !outsideSeats
      ? null
      : outsideSeats
        ? el("span", { class: "pill warn", title: qualification.reason || "" }, t(`${num(seats)}-seat table · outside 4-seat sealed qualification`, `${num(seats)}-Sitz-Tisch · außerhalb der 4-Sitz-Qualifikation`))
        : el("span", { class: "pill warn", title: qualification.reason || "" }, qualification.status || t("coverage by the sealed epoch unknown", "Abdeckung durch die versiegelte Epoche unbekannt"));
    const even = 100 / seats;
    const without = [figure.drawn ? `${num(figure.drawn)} ${t("drawn", "unentschieden")}` : "", figure.failed ? `${num(figure.failed)} ${t("failed", "fehlgeschlagen")}` : "", figure.cancelled ? `${num(figure.cancelled)} ${t("stopped", "abgebrochen")}` : ""].filter(Boolean).join(", ");
    const unverified = unverifiedNote(batch, StudioUI.workspaceEnglish());
    return el("div", { class: "series" },
      el("div", { class: "series-head" },
        el("h2", {}, `${nameOf(batch, 0)} ${t("against", "gegen")} ${(batch.opponent_ids || []).map((_, index) => nameOf(batch, index + 1)).join(", ")}`),
        el("span", { class: `pill ${live ? "warn" : batch.status === "completed" ? "good" : "bad"}` }, statusText),
        el("span", { class: "pill" }, "SIMULATED_RESULT"),
        qualPill,
        outsideSeats && qualification.status === "BRIDGE_AHEAD_OF_QUALIFICATION"
          ? el("span", { class: "pill warn", title: qualification.reason || "" }, qualification.status)
          : null,
        el("span", { class: "spacer" }),
        live ? el("button", { type: "button", class: "danger", onclick: () => { void act("cancel"); } }, t("Stop the series", "Serie stoppen")) : null,
        resumable(batch) ? el("button", { type: "button", onclick: () => { void act("resume"); } }, t("Play the missing games", "Fehlende Partien spielen")) : null),
      el("div", {},
        el("div", { class: `field${cells.length > 40 ? " many" : ""}` }, cells.map((cell) => cellNode(batch, cell))),
        el("p", { class: "field-legend" }, t("One picture per game: the commander that won it. A click opens the replay.", "Ein Bild je Partie: der Commander, der sie gewann. Ein Klick öffnet die Aufzeichnung."),
          live ? ` ${t("Results arrive in blocks, when an engine process has played its games.", "Ergebnisse kommen blockweise, sobald ein Engine-Prozess seine Partien gespielt hat.")}` : "")),
      el("div", {},
        el("p", { class: "rate-big" }, figure.rate === null ? "–" : percent(figure.rate)),
        el("p", { class: "rate-line" }, figure.rate === null
          ? t(`No game decided yet (0 of ${num(figure.planned)} planned)`, `Noch keine Partie entschieden (0 von ${num(figure.planned)} geplant)`)
          : figure.exact
            ? t(`${winsText} wins in ${num(figure.decided)} decided games, ${num(figure.planned)} planned`, `${winsText} Siege in ${num(figure.decided)} entschiedenen Partien, ${num(figure.planned)} geplant`)
            : t(`${winsText} wins in ${num(figure.decided)} completed games, ${num(figure.planned)} planned`, `${winsText} Siege in ${num(figure.decided)} abgeschlossenen Partien, ${num(figure.planned)} geplant`)),
        intervalNode(figure, seats),
        figure.low === null ? null : el("p", { class: "muted" }, t(
          `With this many games the true rate can plausibly lie between ${percent(figure.low)} and ${percent(figure.high)} (95% Wilson interval). The upright line is an equal chance at ${num(seats)} seats: ${percent(even)}.`,
          `Bei so vielen Partien kann die wahre Siegrate plausibel zwischen ${percent(figure.low)} und ${percent(figure.high)} liegen (95-%-Wilson-Intervall). Der senkrechte Strich ist die gleiche Chance bei ${num(seats)} Plätzen: ${percent(even)}.`)),
        el("ol", { class: "seat-rows", "aria-label": t("Wins per seat", "Siege je Platz") }, figure.seats.map((seat) => {
          const place = figure.placements.get(seat.seat), share = seat.games > 0 && seat.wins !== null ? (100 * seat.wins) / seat.games : null;
          return el("li", { class: `seat-row${seat.seat === 1 ? " mine" : ""}` },
            StudioRound.art(commanderOf(batch, seat.seat - 1), { lazy: false }),
            el("div", {}, el("b", {}, nameOf(batch, seat.seat - 1)), el("div", { class: "bar" }, at(el("i"), { "--wide": `${share === null ? 0 : share}%` }))),
            el("span", { class: "num" }, share === null ? t("unknown", "unbekannt") : `${numFlex(seat.wins, 2)} / ${num(seat.games)}`,
              !place ? null : el("span", { class: "muted", title: t("Derived from the game log, not reported by the engine", "Aus dem Spielverlauf abgeleitet, nicht von der Engine gemeldet") }, ` · Ø ${t("place", "Rang")} ${num(place.mean, 1)}${place.of < place.games ? ` (${num(place.of)} ${t("of", "von")} ${num(place.games)})` : ""} (MODELED)`)));
        }))),
      el("div", { class: "series-notes" },
        without ? el("p", {}, t(`Without a winner: ${without}.${figure.exact ? " They are not in the win rate." : ""}`, `Ohne Sieger: ${without}.${figure.exact ? " Sie zählen nicht in die Siegrate." : ""}`)) : null,
        unverified ? el("p", {}, unverified) : null,
        figure.rounds === null ? null : el("p", {}, t(`On average ${num(figure.rounds, 1)} rounds.`, `Im Schnitt ${num(figure.rounds, 1)} Runden.`)),
        live ? el("p", {}, t("Interim state, descriptive only: stopping because of it is not a planned stop.", "Zwischenstand, nur beschreibend: Wer deswegen anhält, hat keine Stoppregel vorab festgelegt.")) : null,
        el("p", {}, t("It holds for these AI pilots, this table and this engine version. It says nothing about games between people and never counts for the tier list.", "Gilt für diese KI-Piloten, diesen Tisch und diesen Engine-Stand. Es sagt nichts über Partien zwischen Menschen und zählt nie für die Tierliste.")),
        el("p", {}, `${t("Revision", "Stand")} ${batch.revision_id || "?"} · ${t("seeds", "Seeds")} ${(batch.seeds || [])[0] ?? "?"}–${(batch.seeds || []).at(-1) ?? "?"} · Bridge ${String(batch.bridge_jar_sha256 || "?").slice(0, 12)} · ${batch.batch_id}`)));
  }
  async function show(id, { focus = false } = {}) {
    clearTimeout(state.timer);
    state.shown = id;
    let batch;
    try { batch = await api(`/api/simulations/batch/${encodeURIComponent(id)}`); } catch (error) {
      if (state.shown !== id) return;
      // a series goes on without this page: ask again, but only for the one on screen and only for a passing fault
      if (state.drawn && state.batch.batch_id === id && !(error?.status < 500)) { state.timer = setTimeout(() => { void show(id); }, 6000); return; }
      fail(error);
      if (state.drawn && state.batch.batch_id !== id && running(state.batch)) {
        const shown = state.shown = state.batch.batch_id;
        state.timer = setTimeout(() => { void show(shown); }, 6000);
      }
      return;
    }
    if (state.shown !== id) return;
    const key = JSON.stringify([id, batch.status, batch.games_played, (batch.games || []).length, batch.games_failed, Boolean(batch.summary), batch.resume_unverified || []]);
    if (key !== state.drawn) { // redraw only when something changed, so a focused cell keeps the focus
      const wasRunning = state.drawn && running(state.batch) && !running(batch);
      state.drawn = key; state.batch = batch;
      // a redraw keeps the focus on the same link or button; it never moves it to another action
      const held = document.activeElement, inside = held !== $("series") && $("series").contains(held);
      const same = (node) => node.textContent === held.textContent && node.getAttribute("href") === held.getAttribute("href");
      $("series").replaceChildren(seriesNode(batch));
      if (inside) ([...$("series").querySelectorAll("a, button")].find(same) || $("series")).focus({ preventScroll: true });
      if (wasRunning) void loadList();
    }
    if (focus) { $("series").scrollIntoView({ block: "start", behavior: "smooth" }); $("series").focus({ preventScroll: true }); }
    const address = new URL(location.href); address.searchParams.set("serie", id); history.replaceState(null, "", address);
    for (const item of $("series-list").children) item.setAttribute("aria-current", String(item.dataset.id === id));
    if (running(batch)) state.timer = setTimeout(() => { void show(id); }, 2500);
  }

  // ---------- all series ----------
  function itemNode(batch) {
    const figure = figures(batch), date = new Date(batch.started_at), seats = 1 + (batch.opponent_ids || []).length;
    const day = Number.isNaN(date.getTime()) ? "" : date.toLocaleString(StudioUI.workspaceEnglish() ? "en-GB" : "de-DE", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
    const done = running(batch) ? t("running", "läuft") : batch.status === "completed" ? "" : batch.status === "cancelled" ? t("stopped", "gestoppt") : batch.status === "interrupted" ? t("interrupted", "unterbrochen") : t("failed", "fehlgeschlagen");
    const node = el("button", { type: "button", class: "series-item", onclick: () => { void show(batch.batch_id, { focus: true }); } },
      el("span", { class: "game-strip" }, Array.from({ length: seats }, (_, seat) => StudioRound.art(commanderOf(batch, seat)))),
      el("span", {}, el("b", {}, `${nameOf(batch, 0)} ${t("against", "gegen")} ${(batch.opponent_ids || []).map((_, index) => nameOf(batch, index + 1)).join(", ")}`), el("br"), el("span", { class: "muted" }, [day, done].filter(Boolean).join(" · "))),
      el("span", { class: "rate" }, figure.rate === null ? "–" : percent(figure.rate), el("small", {}, figure.rate === null ? t(`0 of ${num(figure.planned)} decided`, `0 von ${num(figure.planned)} entschieden`) : t(`${numFlex(figure.wins, 2)} of ${num(figure.decided)} won`, `${numFlex(figure.wins, 2)} von ${num(figure.decided)} gewonnen`))));
    node.dataset.id = batch.batch_id;
    node.setAttribute("aria-current", String(batch.batch_id === state.shown));
    return node;
  }
  async function loadList() {
    try { state.list = await api("/api/simulations/batches"); } catch (error) {
      $("series-list").replaceChildren(el("p", { class: "muted" }, t("The series could not be loaded.", "Die Serien konnten nicht geladen werden.")));
      return;
    }
    $("series-list").replaceChildren(...(state.list.length ? state.list.map(itemNode) : [el("p", { class: "muted" }, t("No series yet. The first one starts at the table above.", "Noch keine Serie. Die erste startet oben am Tisch."))]));
  }

  async function load() {
    try { state.table = await api("/api/table"); } catch (error) {
      $("round").replaceChildren(StudioUI.renderErrorCard(StudioUI.classifyError(error, { context: "network" }), { retry: () => location.reload() }));
      return;
    }
    const table = state.table, query = new URLSearchParams(location.search), ids = (table.opponents || []).map((deck) => deck.deck_id);
    const own = StudioRound.startDeck(table, query.get("revision") ?? query.get("deck"), saved, StudioCommander.current);
    let opponents = StudioRound.fromSaved(saved, new Set(ids), { min: MIN, max: MAX });
    if (!opponents.length) opponents = StudioRound.fillUp([], 3, [...((table.pods || {}).precon || []).filter((id) => ids.includes(id)), ...ids]);
    state.round = StudioRound.mount($("round"), { table, min: MIN, max: MAX, own: own.id, opponents, center: [startButton, countBox, startNote], change: drawStart });
    drawStart();
    notice(own.missing ? el("p", { class: "pill warn round-notice", role: "status" }, t("The requested revision is no longer saved. Please choose a deck.", "Der gewünschte Stand ist nicht mehr gespeichert. Bitte wähle ein Deck.")) : null);
    StudioDeckList.mount($("deck-entry-form"), { decks: table.decks, stored: (made) => {
      const address = new URL(location.href); address.hash = ""; address.searchParams.set("revision", made.revision_id); location.href = address.toString();
    } });
    if (location.hash === "#deck-entry" || !(table.decks || []).length) $("deck-entry").open = true;
    await loadList();
    // the series asked for, else one that is running right now; an old result is not pushed on anyone
    const live = state.list.find(running), wanted = query.get("serie") || (live && live.batch_id);
    if (wanted) void show(wanted);
  }
  void load();
  return pure;
})();
if (typeof module !== "undefined") module.exports = StudioSeries;
