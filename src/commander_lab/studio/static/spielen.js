"use strict";
// Commander Studio: Play. Put a table together, start the game, take a running or finished one up again.
// Played and simulated games stay on two shelves and are never counted together.

const StudioPlayLobby = (() => {
  // ---------- pure helpers (tested in node) ----------
  // A game of a series carries the id the series gave it (simulations.py, paired_comparison.py): with its
  // seed, and in a comparison with its arm and seat. A deck name alone never makes a game part of one.
  function isSeries(gameId) { return /^batch-.+-s-?\d+$/.test(gameId) || /-(?:base|variant)-s-?\d+-t\d+$/.test(gameId); }
  // One line of truth per game: running, won by someone, a real draw, or not finished at all.
  function outcome(game) {
    if (game.running) return { kind: "running", winners: [] };
    const result = game.result || {};
    const winners = Array.isArray(result.winner_seats) ? result.winner_seats.filter(Number.isInteger) : [];
    if (winners.length) return { kind: "won", winners };
    if (result.status === "finished") return { kind: "draw", winners: [] };
    return { kind: "open", winners: [] };
  }
  function shelves(games) {
    const single = games.filter((game) => !isSeries(game.game_id));
    return { played: single.filter((game) => game.cohort === "PLAYED_GAME"), watched: single.filter((game) => game.cohort === "SIMULATED_RESULT"), other: single.filter((game) => game.cohort !== "PLAYED_GAME" && game.cohort !== "SIMULATED_RESULT") };
  }
  function startBody({ round, human, free, range, pace, seed }) {
    const body = {
      revision_id: round.own, opponent_ids: round.opponents.map((entry) => entry.id), seed,
      style: round.ownStyle, seat_styles: [round.ownStyle, ...round.opponents.map((entry) => entry.playStyle)],
    };
    // nobody has a time limit in a game a person plays (Owner decision 2026-11-17)
    if (human) Object.assign(body, { human_seats: [0], decision_timeout_seconds: 0, ai_delay_ms: pace });
    if (free !== null) body.free_mulligans = free;
    if (range !== "ALL") body.range_of_influence = range;
    return body;
  }
  // The released table sizes; the server holds both locks, a guard test keeps these two numbers equal to
  // them: with a person at the table the PLAY lock counts, without one the SIMULATE lock (at most six here).
  const SEATS_PLAY = 6, SEATS_AI = 6;
  const pure = { isSeries, outcome, shelves, startBody, SEATS_PLAY, SEATS_AI };
  if (typeof document === "undefined" || typeof StudioUI === "undefined" || !document.getElementById("played")) return pure;

  // ---------- page ----------
  const $ = (id) => document.getElementById(id);
  const { el, num, api, workspaceText: t } = StudioUI;
  const MIN = 2, max = () => (human ? SEATS_PLAY : SEATS_AI);
  const LAST_TABLE = "studio.play.lastTable", PACE = "studio.play.pace";
  const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch (error) { return null; } };
  const write = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (error) { /* private mode: no memory */ } };
  const saved = read(LAST_TABLE);
  let human = !(saved && saved.human === false), seatsApi = null, engine = null, busy = false;

  const startButton = el("button", { type: "button", class: "round-start", onclick: () => { void start(); } });
  const startNote = el("p", { class: "round-start-note", role: "status" });

  function setMode(value) {
    human = value;
    for (const button of $("mode").children) button.setAttribute("aria-pressed", String((button.dataset.mode === "human") === human));
    $("pace-label").hidden = !human; $("no-limit").hidden = !human;
    if (seatsApi) seatsApi.draw();
  }
  function drawStart(round = seatsApi && seatsApi.round) {
    if (round) $("size-note").hidden = round.opponents.length + 1 < 6;
    const problem = !engine || !engine.ready ? t("The engine is not ready.", "Die Engine ist nicht bereit.") : seatsApi ? seatsApi.problem() : "";
    startButton.disabled = busy || Boolean(problem);
    startButton.textContent = busy ? t("Shuffling …", "Es wird gemischt …") : human ? t("Play", "Los geht’s") : t("Watch", "Zuschauen");
    if (!busy) startNote.textContent = problem;
  }
  async function start() {
    if (busy) return;
    busy = true; $("notice").replaceChildren(...StudioUI.kids(StudioRound.engineNotice(engine)));
    drawStart();
    startNote.textContent = t("The engine starts, usually within 10 seconds.", "Die Engine startet, meist in unter 10 Sekunden.");
    const { round } = seatsApi, free = $("free-mulligans").value === "" ? null : Number($("free-mulligans").value), range = $("range").value, pace = Number($("pace").value);
    try {
      const made = await api("/api/games", "POST", startBody({ round, human, free, range, pace, seed: Math.max(0, Math.floor(Number($("seed").value) || 0)) }));
      write(PACE, pace);
      write(LAST_TABLE, {
        revision_id: round.own, human, count: round.opponents.length, opponents: round.opponents.map((entry) => entry.id),
        ownStyle: round.ownStyle, oppStyles: round.opponents.map((entry) => entry.playStyle), freeMulligans: free, rangeOfInfluence: range,
      });
      location.href = `partie.html?partie=${encodeURIComponent(made.game_id)}`;
    } catch (error) {
      busy = false; drawStart();
      $("notice").replaceChildren(StudioUI.renderErrorCard(StudioUI.classifyError(error, { context: "start" }), { retry: () => { void start(); } }));
      $("notice").scrollIntoView({ block: "center" });
    }
  }

  // ---------- the shelves ----------
  const seatsOf = (game) => (game.header && Array.isArray(game.header.seats) ? game.header.seats : []);
  const nameOf = (seat) => StudioRound.shortName((seat.commanders || [])[0]) || seat.deck_id || "?";
  function when(game) {
    const date = new Date(game.header && game.header.started_at);
    return Number.isNaN(date.getTime()) ? t("Time unknown", "Zeit unbekannt") : date.toLocaleString(StudioUI.workspaceEnglish() ? "en-GB" : "de-DE", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
  }
  function resultText(game) {
    const { kind, winners } = outcome(game), seats = seatsOf(game);
    if (kind === "running") return t("still running", "läuft noch");
    if (kind === "draw") return t("Draw, no winner", "Unentschieden, kein Sieger");
    if (kind === "open") return t("Not finished", "Nicht zu Ende gespielt");
    const names = winners.map((seat) => { const entry = seats.find((item) => item.seat === seat); return entry ? nameOf(entry) : `${t("seat", "Platz")} ${seat + 1}`; }).join(" + ");
    return t(`${names} won`, `${names} hat gewonnen`);
  }
  function gameCard(game) {
    const { kind, winners } = outcome(game);
    return el("a", { class: `game-card ${kind}`, href: `partie.html?partie=${encodeURIComponent(game.game_id)}`, "aria-label": `${resultText(game)}, ${seatsOf(game).map(nameOf).join(t(" against ", " gegen "))}, ${when(game)}` },
      el("span", { class: "game-strip" }, seatsOf(game).map((seat) => {
        const part = StudioRound.art((seat.commanders || [])[0]);
        if (winners.length && !winners.includes(seat.seat)) part.classList.add("beaten");
        return part;
      })),
      el("b", {}, resultText(game)),
      el("span", { class: "muted" }, `${num(seatsOf(game).length)} ${t("players", "Spieler")} · ${when(game)}`));
  }
  function shelf(id, games, emptyText) {
    const box = $(id), first = 8;
    if (!games.length) { box.replaceChildren(el("p", { class: "muted" }, emptyText)); return; }
    const draw = (all) => box.replaceChildren(
      el("div", { class: "game-grid" }, games.slice(0, all ? games.length : first).map(gameCard)),
      ...(!all && games.length > first ? [el("button", { type: "button", class: "ghost", onclick: () => draw(true) }, t(`Show all ${num(games.length)}`, `Alle ${num(games.length)} zeigen`))] : []));
    draw(false);
  }
  async function loadGames() {
    let games;
    try { games = await api("/api/games"); } catch (error) {
      for (const id of ["played", "watched"]) $(id).replaceChildren(el("p", { class: "muted" }, t("The games could not be loaded.", "Die Partien konnten nicht geladen werden.")));
      return;
    }
    const { played, watched, other } = shelves(games), live = played.find((game) => game.running);
    if (live) {
      const seats = seatsOf(live), own = seats.find((seat) => (live.played_seats || []).includes(seat.seat)) || seats[0] || {};
      $("resume").replaceChildren(el("a", { class: "resume", href: `partie.html?partie=${encodeURIComponent(live.game_id)}` },
        StudioRound.art((own.commanders || [])[0], { lazy: false }),
        el("span", {}, el("b", {}, t("Your table is waiting", "Dein Tisch wartet")), el("span", {}, seats.map(nameOf).join(" · "))),
        el("span", { class: "resume-go" }, t("Continue", "Weiterspielen"))));
    }
    shelf("played", played, t("No game yet. The first one starts at the table above.", "Noch keine Partie. Die erste startet oben am Tisch."));
    shelf("watched", watched, t("No single AI game yet.", "Noch keine einzelne KI-Partie."));
    $("other-shelf").hidden = !other.length;
    shelf("other", other, "");
  }

  async function load() {
    const options = (id, list, value) => $(id).replaceChildren(...list.map(([key, label]) => el("option", { value: key, selected: key === value }, label)));
    const free = saved && ["0", "1", "2"].includes(String(saved.freeMulligans)) ? String(saved.freeMulligans) : "";
    options("free-mulligans", [["", t("Commander default (none for 2 players, one for 3 to 6)", "Commander-Standard (keiner bei 2 Spielern, einer bei 3 bis 6)")], ["0", "0"], ["1", "1"], ["2", "2"]], free);
    options("range", [["ALL", t("whole table", "ganzer Tisch")], ["ONE", t("1 seat to each side", "1 Platz zu jeder Seite")], ["TWO", t("2 seats to each side", "2 Plätze zu jeder Seite")]], saved && ["ONE", "TWO"].includes(saved.rangeOfInfluence) ? saved.rangeOfInfluence : "ALL");
    const pace = String(read(PACE) ?? 250);
    options("pace", [["0", t("none", "keine")], ["250", "250 ms"], ["1000", "1 s"]], ["0", "250", "1000"].includes(pace) ? pace : "250");
    $("seed").value = String(Math.floor(Math.random() * 1000000)); // a visible number the engine gets, so the game can be repeated
    for (const button of $("mode").children) button.addEventListener("click", () => setMode(button.dataset.mode === "human"));
    setMode(human);
    void loadGames();
    let table;
    try { table = await api("/api/table"); } catch (error) {
      $("round").replaceChildren(StudioUI.renderErrorCard(StudioUI.classifyError(error, { context: "network" }), { retry: () => location.reload() }));
      return;
    }
    engine = table.engine;
    const known = new Set([...(table.opponents || []).map((deck) => deck.deck_id), ...StudioRound.ownDecks(table).map((deck) => deck.id)]);
    const own = StudioRound.startDeck(table, ((query) => query.get("revision") ?? query.get("deck"))(new URLSearchParams(location.search)), saved, StudioCommander.current);
    let opponents = StudioRound.fromSaved(saved, known, { min: MIN, max: max() }).filter((entry) => entry.id !== own.id);
    if (!opponents.length) opponents = StudioRound.fillUp([], 3, StudioRound.shuffled((table.opponents || []).map((deck) => deck.deck_id)));
    seatsApi = StudioRound.mount($("round"), {
      table, min: MIN, max, own: own.id, ownStyle: saved && saved.ownStyle, opponents, styles: true, variants: true, human: () => human,
      center: [startButton, startNote], change: drawStart,
    });
    drawStart();
    $("notice").replaceChildren(...StudioUI.kids(StudioRound.engineNotice(engine), own.missing ? el("p", { class: "pill warn round-notice", role: "status" }, t("The requested revision is no longer saved. Please choose a deck.", "Der gewünschte Stand ist nicht mehr gespeichert. Bitte wähle ein Deck.")) : null));
  }
  void load();
  return pure;
})();
if (typeof module !== "undefined") module.exports = StudioPlayLobby;
