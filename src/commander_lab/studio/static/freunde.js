"use strict";
// The table with friends: one page for the host (served by the Studio) and for every guest (served by
// the guest server in the home network). What a visitor may do is decided by the server; the page only
// shows the actions that fit the role in its answer. No HTML strings: names and chat are text nodes.

const FriendsPage = (() => {
  const h = StudioUI.el;
  const $ = (id) => document.getElementById(id);
  const t = (english, german) => StudioLocale.text(english, german);
  const tell = (error) => t(StudioUI.englishError(error), StudioUI.germanError(error));
  const guest = document.documentElement.dataset.guest === "1";
  const NAME_KEY = "studio.friends.name";
  const POLL_MS = 1500;
  const page = { table: null, links: [], qr: null, busy: false, failures: 0, decks: null, sent: false, stay: false, dialog: null, chatSeen: 0 };

  async function call(path, body) {
    const options = body === undefined ? {} : {
      method: "POST", headers: { "content-type": "application/json", "x-studio": "1" }, body: JSON.stringify(body),
    };
    const response = await fetch(path, { cache: "no-store", ...options });
    let data = null;
    try { data = await response.json(); } catch (error) { /* no JSON: the status says enough */ }
    if (!response.ok) {
      const detail = data && typeof data.detail === "string" ? data.detail : t("That did not work.", "Das hat nicht geklappt.");
      throw Object.assign(new Error(detail), { status: response.status, code: data && data.code });
    }
    return data;
  }

  function notice(text) {
    $("friends-notice").textContent = text || "";
    $("friends-notice").hidden = !text;
  }
  function remember(name) { try { localStorage.setItem(NAME_KEY, name); } catch (error) { /* storage off */ } }
  function remembered() { try { return localStorage.getItem(NAME_KEY) || ""; } catch (error) { return ""; } }

  // Every action goes through here: one at a time, the answer is the new state of the table.
  async function act(path, body, { quiet = false } = {}) {
    if (page.busy) return false;
    page.busy = true;
    document.body.classList.add("busy");
    try {
      const answer = await call(path, body === undefined ? {} : body);
      if (!quiet) notice("");
      take(answer);
      return true;
    } catch (error) {
      notice(tell(error));
      return false;
    } finally {
      page.busy = false;
      document.body.classList.remove("busy");
    }
  }

  function take(answer) {
    if (!answer) return;
    if (answer.unchanged) {
      if (!page.table) return;
      const before = JSON.stringify(page.table.seats.map((seat) => seat.online));
      page.table.seats.forEach((seat, at) => { seat.online = answer.online[at] !== false; });
      if (before !== JSON.stringify(page.table.seats.map((seat) => seat.online))) renderSeats();
      return;
    }
    if (Array.isArray(answer.links)) { page.links = answer.links; page.qr = answer.qr; }
    page.table = answer;
    if (answer.state !== "running") page.stay = false;
    if (answer.state === "running" && !page.stay && answer.game_id && (answer.you !== null || answer.role === "host")) { enterGame(answer.game_id); return; }
    render();
  }

  function enterGame(gameId) {
    if (page.sent) return;
    page.sent = true;
    location.assign(`partie.html?game=${encodeURIComponent(gameId)}`);
  }

  // ---- entry: open a table (host) or sit down (guest) ----
  function nameField(id) {
    return h("label", { class: "field", for: id }, h("span", {}, t("Your name", "Dein Name")),
      h("input", { id, type: "text", maxlength: "24", autocomplete: "nickname", value: remembered(), required: true }));
  }
  function renderEntry() {
    const box = $("friends-entry");
    if (box.dataset.shown === (guest ? "join" : "open")) return; // never wipe what someone is typing
    box.dataset.shown = guest ? "join" : "open";
    if (guest) {
      const code = new URLSearchParams(location.search).get("c") || "";
      box.replaceChildren(h("form", { class: "entry", onsubmit: (event) => {
        event.preventDefault();
        const name = $("join-name").value.trim();
        remember(name);
        void act("/api/friends/join", { code: $("join-code").value, name });
      } },
      h("h1", {}, t("Sit down at the table", "Setz dich an den Tisch")),
      h("p", { class: "muted" }, t("Commander with friends, played by the full rules. Everyone uses the own device and sees only the own hand.", "Commander mit Freunden, nach den vollen Regeln. Jeder spielt am eigenen Gerät und sieht nur die eigene Hand.")),
      nameField("join-name"),
      h("label", { class: "field", for: "join-code" }, h("span", {}, t("Table code", "Tisch-Code")),
        h("input", { id: "join-code", class: "code-input", type: "text", maxlength: "8", autocomplete: "off", autocapitalize: "characters", spellcheck: "false", value: code.toUpperCase(), required: true })),
      h("button", { type: "submit", class: "primary big" }, t("Sit down", "Hinsetzen"))));
      (code ? $("join-name") : $("join-code")).focus();
      return;
    }
    const seats = h("select", { id: "open-seats" }, ...[2, 3, 4, 5, 6].map((n) => h("option", { value: String(n), ...(n === 4 ? { selected: true } : {}) }, String(n))));
    box.replaceChildren(h("form", { class: "entry", onsubmit: (event) => {
      event.preventDefault();
      const name = $("open-name").value.trim();
      remember(name);
      const wanted = new URLSearchParams(location.search).get("deck");
      void act("/api/friends/open", { name, seats: Number(seats.value), host_plays: true }).then((opened) => {
        if (!opened || !wanted) return;
        history.replaceState(null, "", "freunde.html");
        void act("/api/friends/deck", { ref: `play:${wanted}` });
      });
    } },
    h("h1", {}, t("Play with friends", "Mit Freunden spielen")),
    h("p", { class: "muted" }, t("Open a table. Friends in the same Wi-Fi scan the code with their phone or open the link on their computer. Free seats can be played by the AI.", "Öffne einen Tisch. Freunde im selben WLAN scannen den Code mit dem Handy oder öffnen den Link am Computer. Freie Plätze kann die KI spielen.")),
    nameField("open-name"),
    h("label", { class: "field", for: "open-seats" }, h("span", {}, t("Seats", "Plätze")), seats),
    h("button", { type: "submit", class: "primary big" }, t("Open the table", "Tisch öffnen")),
    h("p", { class: "fine muted" }, t("While the table is open, devices in your home network can reach the table and your play decks, nothing else of the Studio.", "Solange der Tisch offen ist, erreichen Geräte in deinem Heimnetz den Tisch und die Spiel-Decks, sonst nichts vom Studio."))));
  }

  // ---- lobby ----
  function art(commanders) {
    if (!commanders || !commanders.length) return null;
    const image = h("img", { class: "seat-art", alt: "", loading: "lazy", referrerpolicy: "no-referrer", src: `/img-name?optional=true&name=${encodeURIComponent(commanders[0])}` });
    image.addEventListener("error", () => { image.remove(); });
    return image;
  }
  function seatStatus(seat) {
    if (seat.kind === "open") return ["open", t("free", "frei")];
    if (!seat.online) return ["away", t("connection lost", "Verbindung weg")];
    if (page.table.state === "running") return ["ready", t("playing", "spielt")];
    if (seat.ready) return ["ready", t("ready", "bereit")];
    return ["waiting", seat.deck_name ? t("not ready yet", "noch nicht bereit") : t("choosing a deck", "wählt ein Deck")];
  }
  function seatCard(seat) {
    const host = page.table.role === "host";
    const [tone, label] = seatStatus(seat);
    const actions = [];
    if (page.table.state === "running") {
      // decks and seats are fixed until the game is over
    } else if (seat.you) {
      actions.push(h("button", { type: "button", onclick: () => openDecks(seat) }, seat.deck_name ? t("Change deck", "Deck wechseln") : t("Choose a deck", "Deck wählen")));
    } else if (host) {
      if (seat.kind === "open") actions.push(h("button", { type: "button", onclick: async () => { if (await act(`/api/friends/seat/${seat.seat}`, { kind: "ai" })) openDecks(page.table.seats[seat.seat]); } }, t("Seat the AI", "KI hinsetzen")));
      if (seat.kind === "ai") actions.push(h("button", { type: "button", onclick: () => openDecks(seat) }, seat.deck_name ? t("Change deck", "Deck wechseln") : t("Choose a deck", "Deck wählen")));
      if (seat.kind !== "open") actions.push(h("button", { type: "button", class: "quiet", onclick: () => { if (seat.kind === "ai" || confirm(t(`Free the seat of ${seat.name}?`, `Platz von ${seat.name} frei machen?`))) void act(`/api/friends/seat/${seat.seat}`, { kind: "open" }); } }, t("Free the seat", "Platz frei machen")));
    }
    const name = seat.kind === "open" ? t("Free seat", "Freier Platz") : seat.kind === "ai" ? t("AI", "KI") : seat.name;
    return h("li", { class: `seat-card tone-${tone}${seat.you ? " you" : ""}`, "data-seat": String(seat.seat) },
      art(seat.commanders),
      h("div", { class: "seat-text" },
        h("div", { class: "seat-name" }, h("strong", {}, name), seat.you ? h("span", { class: "tag" }, t("you", "du")) : null, seat.host ? h("span", { class: "tag" }, t("host", "Gastgeber")) : null),
        h("div", { class: "seat-deck" }, seat.deck_name ? seat.commanders.join(" + ") || seat.deck_name : t("no deck yet", "noch kein Deck")),
        seat.deck_name && seat.commanders.length ? h("div", { class: "seat-list-name muted" }, seat.deck_name) : null,
        h("div", { class: "seat-state" }, label)),
      actions.length ? h("div", { class: "seat-actions" }, ...actions) : null);
  }
  function renderSeats() { $("seat-list").replaceChildren(...page.table.seats.map(seatCard)); }

  function renderActions() {
    const table = page.table;
    const me = table.seats.find((seat) => seat.you);
    const host = table.role === "host";
    const parts = [];
    if (me && table.state !== "running") parts.push(h("button", { type: "button", id: "ready-button", class: me.ready ? "big" : "primary big", ...(me.deck_name ? {} : { disabled: true }), onclick: () => void act("/api/friends/ready", { ready: !me.ready }) }, me.ready ? t("Not ready after all", "Doch nicht bereit") : t("I am ready", "Ich bin bereit")));
    const open = table.seats.filter((seat) => seat.kind === "open").length;
    const waiting = table.seats.filter((seat) => seat.kind !== "open" && !seat.ready);
    if (host) {
      parts.push(h("button", { type: "button", id: "start-button", class: !open && !waiting.length ? "primary big" : "big", ...(open || waiting.length || table.state !== "lobby" ? { disabled: true } : {}), onclick: startGame }, table.state === "starting" ? t("Starting …", "Startet …") : t("Start the game", "Partie starten")));
      const rules = h("details", { class: "rules" }, h("summary", {}, t("Table rules and seats", "Tischregeln und Plätze")),
        h("div", { class: "rules-grid" },
          select("seat-count", t("Seats", "Plätze"), [2, 3, 4, 5, 6].map((n) => [String(n), String(n)]), String(table.seats.length), (value) => void act("/api/friends/seats", { seats: Number(value) })),
          select("free-mulligans", t("Free mulligans", "Freie Mulligans"), [["", t("Standard", "Standard")], ["0", "0"], ["1", "1"], ["2", "2"]], page.free || "", (value) => { page.free = value; }),
          select("ai-pace", t("Pause after AI actions", "Pause nach KI-Aktionen"), [["0", t("none", "keine")], ["250", "0,25 s"], ["1000", "1 s"], ["2000", "2 s"]], page.pace || "1000", (value) => { page.pace = value; })),
        h("button", { type: "button", class: "quiet danger", onclick: () => { if (confirm(t("Close the table for everybody?", "Tisch für alle schließen?"))) void act("/api/friends/close"); } }, t("Close the table", "Tisch schließen")));
      const old = document.querySelector("#lobby-actions details.rules");
      if (old && old.open) rules.open = true;
      parts.push(rules);
    } else if (me) {
      parts.push(h("button", { type: "button", class: "quiet", onclick: () => { if (confirm(t("Leave the table?", "Tisch verlassen?"))) void act("/api/friends/leave"); } }, t("Leave the table", "Tisch verlassen")));
    }
    if (table.game_id && table.state === "running" && (me || host)) parts.unshift(h("a", { class: "button-link primary", href: `partie.html?game=${encodeURIComponent(table.game_id)}` }, t("Back to the game", "Zurück zur Partie")));
    if (table.game_id && table.state === "lobby" && (me || host)) parts.push(h("a", { class: "button-link quiet", href: `partie.html?game=${encodeURIComponent(table.game_id)}` }, t("Look at the last game", "Letzte Partie ansehen")));
    $("lobby-actions").replaceChildren(...parts);
    $("lobby-state").textContent = table.state === "running" ? t("The game is running.", "Die Partie läuft.") : table.state === "starting" ? t("The game is being set up …", "Die Partie wird vorbereitet …")
      : open ? t(`${open} seat(s) still free`, open === 1 ? "Noch 1 Platz frei" : `Noch ${open} Plätze frei`)
        : waiting.length ? t(`Waiting for ${waiting.map((seat) => seat.kind === "ai" ? "AI deck" : seat.name).join(", ")}`, `Es fehlt noch: ${waiting.map((seat) => seat.kind === "ai" ? "Deck der KI" : seat.name).join(", ")}`)
          : host ? t("Everybody is ready.", "Alle sind bereit.") : t("Everybody is ready. The host starts the game.", "Alle sind bereit. Der Gastgeber startet die Partie.");
  }
  function select(id, label, options, value, onchange) {
    const box = h("select", { id, onchange: (event) => onchange(event.target.value) }, ...options.map(([key, text]) => h("option", { value: key, ...(key === value ? { selected: true } : {}) }, text)));
    return h("label", { class: "field", for: id }, h("span", {}, label), box);
  }
  function startGame() {
    const free = page.free || "";
    void act("/api/friends/start", { ai_delay_ms: Number(page.pace || "1000"), ...(free === "" ? {} : { free_mulligans: Number(free) }) });
  }

  function renderInvite() {
    const box = $("lobby-invite");
    const table = page.table;
    box.hidden = table.role !== "host" || !table.code;
    if (box.hidden) return;
    const link = page.links[0] || "";
    const key = `${table.code}|${link}`;
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    box.replaceChildren(...StudioUI.kids(
      h("h2", { id: "invite-title" }, t("Invite friends", "Freunde einladen")),
      page.qr ? h("img", { class: "qr", alt: t("QR code with the link to this table", "QR-Code mit dem Link zu diesem Tisch"), src: page.qr }) : null,
      h("p", { class: "code", "aria-label": t("Table code", "Tisch-Code") }, table.code),
      link ? h("div", { class: "link-row" }, h("code", {}, link), h("button", { type: "button", onclick: () => copy(link) }, t("Copy", "Kopieren"))) : h("p", { class: "warn" }, t("This computer has no address in a home network. Connect it to the Wi-Fi or the router.", "Dieser Computer hat keine Adresse im Heimnetz. Verbinde ihn mit dem WLAN oder dem Router.")),
      page.links.length > 1 ? h("details", {}, h("summary", {}, t("Link does not open?", "Link geht nicht auf?")), ...page.links.slice(1).map((other) => h("div", { class: "link-row" }, h("code", {}, other), h("button", { type: "button", onclick: () => copy(other) }, t("Copy", "Kopieren"))))) : null,
      h("p", { class: "fine muted" }, t("Same Wi-Fi needed (no guest network). If Windows asks, allow access for private networks.", "Alle brauchen dasselbe WLAN (kein Gastnetz). Fragt Windows nach, erlaube den Zugriff für private Netzwerke."))));
  }
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); toast(t("Link copied", "Link kopiert")); }
    catch (error) { prompt(t("Copy this link", "Diesen Link kopieren"), text); }
  }
  let toastTimer = 0;
  function toast(text) {
    $("toast").textContent = text;
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $("toast").hidden = true; }, 2500);
  }

  function renderChat() {
    const box = $("chat-lines");
    const lines = page.table.chat || [];
    const last = lines.length ? lines[lines.length - 1].n : 0;
    if (page.chatSeen === last && box.childElementCount) return;
    page.chatSeen = last;
    box.replaceChildren(...(lines.length ? lines.map((line) => h("p", {}, h("strong", {}, line.name), " ", h("span", {}, line.text))) : [h("p", { class: "muted" }, t("Nobody has written yet.", "Noch keine Nachricht."))]));
    box.scrollTop = box.scrollHeight;
  }

  function render() {
    const table = page.table;
    const seated = table.open && (table.role === "host" || table.you !== null);
    $("friends-entry").hidden = seated;
    $("friends-lobby").hidden = !seated;
    if (!seated) {
      if (guest && !table.open) notice(t("The table is closed. Ask your host to open it.", "Der Tisch ist geschlossen. Bitte deinen Gastgeber, ihn zu öffnen."));
      renderEntry();
      return;
    }
    delete $("friends-entry").dataset.shown;
    renderSeats();
    renderActions();
    renderInvite();
    renderChat();
  }

  // ---- choosing a deck ----
  async function openDecks(seat) {
    const dialog = $("deck-dialog");
    page.dialog = seat;
    dialog.replaceChildren(h("p", { class: "muted" }, t("Loading decks …", "Decks werden geladen …")));
    if (!dialog.open) dialog.showModal();
    try {
      const [own, precons, studio] = await Promise.all([
        call("/api/play-decks"), call("/api/friends/precons"), guest || document.documentElement.dataset.playOnly === "1" ? null : call("/api/table").catch(() => null),
      ]);
      const rows = [
        ...own.decks.map((deck) => ({ ref: `play:${deck.id}`, id: deck.id, group: "play", name: deck.name, commanders: deck.commanders, ok: deck.ok, problems: deck.problems })),
        ...(studio ? studio.decks.flatMap((deck) => deck.branches.map((branch) => ({ ref: `revision:${branch.revision_id}`, group: "studio", name: deck.name, commanders: deck.commanders || [], ok: true }))) : []),
        ...precons.decks.map((deck) => ({ ref: `precon:${deck.deck_id}`, group: "precon", name: deck.name, commanders: deck.commanders, year: deck.year, ok: true })),
      ];
      renderDecks(seat, rows);
    } catch (error) {
      dialog.replaceChildren(h("p", { class: "warn" }, tell(error)), h("button", { type: "button", onclick: () => dialog.close() }, t("Close", "Schließen")));
    }
  }
  function renderDecks(seat, rows) {
    const dialog = $("deck-dialog");
    const path = seat.you ? "/api/friends/deck" : `/api/friends/seat/${seat.seat}/deck`;
    const list = h("div", { class: "deck-rows" });
    const groups = { play: t("Play decks", "Spiel-Decks"), studio: t("Studio decks", "Studio-Decks"), precon: t("Ready-made decks", "Fertige Decks") };
    const fill = (query) => {
      const wanted = query.trim().toLocaleLowerCase();
      const parts = [];
      for (const [group, title] of Object.entries(groups)) {
        const found = rows.filter((row) => row.group === group && (!wanted || `${row.name} ${row.commanders.join(" ")}`.toLocaleLowerCase().includes(wanted)));
        if (!found.length) continue;
        parts.push(h("h3", {}, title));
        for (const row of found) {
          parts.push(h("button", { type: "button", class: "deck-row", ...(row.ok ? {} : { "data-broken": "1" }), onclick: async () => {
            if (!row.ok) { location.assign(`spieldeck.html?deck=${encodeURIComponent(row.id)}&return=freunde.html`); return; }
            if (await act(path, { ref: row.ref })) dialog.close(); else problem.textContent = $("friends-notice").textContent;
          } },
          h("span", { class: "deck-commander" }, row.commanders.join(" + ") || t("no commander yet", "noch kein Commander")),
          h("span", { class: "deck-name muted" }, row.year ? `${row.name} · ${row.year}` : row.name),
          row.ok ? null : h("span", { class: "deck-broken" }, t("needs fixing", "noch nicht spielbar"))));
        }
      }
      list.replaceChildren(...(parts.length ? parts : [h("p", { class: "muted" }, t("No deck found.", "Kein Deck gefunden."))]));
    };
    const problem = h("p", { class: "warn", role: "alert" });
    dialog.replaceChildren(
      h("div", { class: "dialog-head" }, h("h2", { id: "deck-dialog-title" }, seat.you ? t("Choose your deck", "Wähle dein Deck") : t("Deck for the AI", "Deck für die KI")),
        h("button", { type: "button", class: "quiet", "aria-label": t("Close", "Schließen"), onclick: () => dialog.close() }, "✕")),
      h("div", { class: "dialog-tools" },
        h("input", { type: "search", placeholder: t("Search deck or commander", "Deck oder Commander suchen"), "aria-label": t("Search deck or commander", "Deck oder Commander suchen"), oninput: (event) => fill(event.target.value) }),
        h("a", { class: "button-link primary", href: "spieldeck.html?return=freunde.html" }, t("Build or paste a deck", "Deck bauen oder einfügen"))),
      problem, list);
    fill("");
  }

  // ---- following the table ----
  async function poll() {
    if (!page.busy && !document.hidden) {
      try {
        const since = page.table ? `?since=${page.table.revision}` : "";
        const answer = await call(guest || page.table ? `/api/friends/table${since}` : "/api/friends/host");
        if (page.failures) notice("");
        page.failures = 0;
        if (!page.busy) take(answer);
      } catch (error) {
        page.failures += 1;
        if (page.failures >= 3) notice(t("No connection to the host's computer. The page keeps trying.", "Keine Verbindung zum Computer des Gastgebers. Die Seite versucht es weiter."));
      }
    }
    setTimeout(poll, POLL_MS);
  }

  async function start() {
    $("chat-form").addEventListener("submit", (event) => {
      event.preventDefault();
      const text = $("chat-text").value.trim();
      if (!text) return;
      $("chat-text").value = "";
      void act("/api/friends/chat", { text }, { quiet: true });
    });
    document.addEventListener("visibilitychange", () => { if (!document.hidden && page.table) page.table.revision = -1; });
    try {
      const answer = await call(guest ? "/api/friends/table" : "/api/friends/host");
      const query = new URLSearchParams(location.search);
      const deck = query.get("deck");
      if (deck && answer.you !== null && answer.state === "lobby") {
        history.replaceState(null, "", "freunde.html");
        page.table = answer;
        if (Array.isArray(answer.links)) { page.links = answer.links; page.qr = answer.qr; }
        if (!(await act("/api/friends/deck", { ref: `play:${deck}` }))) take(answer);
      } else if (query.get("stay") === "1" && answer.state === "running") {
        page.stay = true;
        take(answer);
      } else take(answer);
    } catch (error) { notice(tell(error)); }
    setTimeout(poll, POLL_MS);
  }
  return { start };
})();
void FriendsPage.start();
