"use strict";
// The table with friends: one page for the host (served by the Studio) and for every guest (served by
// the guest server in the home network). What a visitor may do is decided by the server; the page only
// shows the actions that fit the role in its answer. No HTML strings: names and chat are text nodes.

const FriendsPaste = (() => {
  function prependCommander(text, commanderName) {
    const cleanName = String(commanderName || "").trim();
    if (!cleanName) return String(text || "");
    const raw = String(text || "");
    const lines = raw.split(/\r?\n/);
    const wanted = cleanName.toLocaleLowerCase();
    let removed = false;
    const kept = [];
    for (const line of lines) {
      if (!removed) {
        const stripped = line
          .trim()
          .replace(/^1\s*[xX×]?\s+/, "")
          .replace(/(?:\s+(?:\([A-Za-z0-9]{2,6}\)(?:\s+[A-Za-z0-9-]+)?|\*[^*]+\*|\[[^\]]+\]|\(Commander\)))+$/i, "")
          .trim()
          .toLocaleLowerCase();
        if (stripped === wanted) {
          removed = true;
          continue;
        }
      }
      kept.push(line);
    }
    const rest = kept.join("\n").trim();
    return rest ? `Commander\n1 ${cleanName}\n\nDeck\n${rest}\n` : `Commander\n1 ${cleanName}\n`;
  }

  function summarizeCheck(check, isGerman) {
    if (!check || typeof check !== "object") return null;
    const pick = (en, de) => (isGerman ? de : en);
    const count = Number(check.count || 0);
    const commanders = Array.isArray(check.commanders) ? check.commanders : [];
    const problems = Array.isArray(check.problems) ? check.problems : [];
    const ignored = Number(check.ignored || 0);
    const unsupported = problems.filter((p) => p && p.kind === "unsupported" && p.card).map((p) => String(p.card));
    const missingCmd = problems.find((p) => p && p.kind === "commander" && Array.isArray(p.candidates) && p.candidates.length);
    const candidates = missingCmd ? missingCmd.candidates.slice(0, 6) : [];
    const headline = check.ok
      ? pick(
          `Ready to play · ${count} / 100 cards · ${commanders.join(" + ")}`,
          `Spielbereit · ${count} / 100 Karten · ${commanders.join(" + ")}`
        )
      : pick(
          `${count} / 100 cards recognized${commanders.length ? ` · ${commanders.join(" + ")}` : ""}`,
          `${count} / 100 Karten erkannt${commanders.length ? ` · ${commanders.join(" + ")}` : ""}`
        );
    const ignoredNote = ignored > 0
      ? pick(
          `${ignored} sideboard/maybeboard line(s) ignored.`,
          `${ignored} Sideboard-/Maybeboard-Zeile(n) ignoriert.`
        )
      : "";
    const messages = problems.map((p) => pick(String(p.message_en || p.message || ""), String(p.message || p.message_en || ""))).filter(Boolean);
    return { ok: Boolean(check.ok), count, commanders, suggestedName: String(check.name || ""), headline, ignoredNote, unsupported, candidates, messages };
  }

  return { prependCommander, summarizeCheck };
})();
if (typeof module !== "undefined") module.exports = FriendsPaste;

const FriendsPage = typeof document === "undefined" ? { start() {} } : (() => {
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
      h("p", { class: "muted" }, t("Commander with friends, played by the full rules. Everyone uses their own device and sees only their own hand.", "Commander mit Freunden, nach den vollen Regeln. Jeder spielt am eigenen Gerät und sieht nur die eigene Hand.")),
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
    h("p", { class: "muted" }, t("Open a table. Friends on the same Wi-Fi scan the code with their phone or open the link on their computer. Open seats can be filled by the AI.", "Öffne einen Tisch. Freunde im selben WLAN scannen den Code mit dem Handy oder öffnen den Link am Computer. Freie Plätze kann die KI spielen.")),
    nameField("open-name"),
    h("label", { class: "field", for: "open-seats" }, h("span", {}, t("Seats", "Plätze")), seats),
    h("button", { type: "submit", class: "primary big" }, t("Open table", "Tisch öffnen")),
    h("p", { class: "fine muted" }, t("While the table is open, devices on your home network can reach the table and your play decks, nothing else in Studio.", "Solange der Tisch offen ist, erreichen Geräte in deinem Heimnetz den Tisch und die Spiel-Decks, sonst nichts vom Studio."))));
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
      actions.push(h("button", { type: "button", onclick: () => openDecks(seat, "list") }, seat.deck_name ? t("Change deck", "Deck wechseln") : t("Choose deck", "Deck wählen")));
      if (!seat.deck_name) actions.push(h("button", { type: "button", class: "primary", onclick: () => openDecks(seat, "paste") }, t("Paste deck", "Deck einfügen")));
    } else if (host) {
      if (seat.kind === "open") actions.push(h("button", { type: "button", onclick: async () => { if (await act(`/api/friends/seat/${seat.seat}`, { kind: "ai" })) openDecks(page.table.seats[seat.seat], "list"); } }, t("Add AI", "KI hinsetzen")));
      if (seat.kind === "ai") actions.push(h("button", { type: "button", onclick: () => openDecks(seat, "list") }, seat.deck_name ? t("Change deck", "Deck wechseln") : t("Choose deck", "Deck wählen")));
      if (seat.kind !== "open") actions.push(h("button", { type: "button", class: "quiet", onclick: () => { if (seat.kind === "ai" || confirm(t(`Remove ${seat.name} from this seat?`, `Platz von ${seat.name} frei machen?`))) void act(`/api/friends/seat/${seat.seat}`, { kind: "open" }); } }, t("Clear seat", "Platz frei machen")));
    }
    const name = seat.kind === "open" ? t("Open seat", "Freier Platz") : seat.kind === "ai" ? t("AI", "KI") : seat.name;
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
    if (me && table.state !== "running") parts.push(h("button", { type: "button", id: "ready-button", class: me.ready ? "big" : "primary big", ...(me.deck_name ? {} : { disabled: true }), onclick: () => void act("/api/friends/ready", { ready: !me.ready }) }, me.ready ? t("Not ready", "Doch nicht bereit") : t("Ready", "Ich bin bereit")));
    const open = table.seats.filter((seat) => seat.kind === "open").length;
    const waiting = table.seats.filter((seat) => seat.kind !== "open" && !seat.ready);
    if (host) {
      parts.push(h("button", { type: "button", id: "start-button", class: !open && !waiting.length ? "primary big" : "big", ...(open || waiting.length || table.state !== "lobby" ? { disabled: true } : {}), onclick: startGame }, table.state === "starting" ? t("Starting …", "Startet …") : t("Start game", "Partie starten")));
      const rules = h("details", { class: "rules" }, h("summary", {}, t("Table rules and seats", "Tischregeln und Plätze")),
        h("div", { class: "rules-grid" },
          select("seat-count", t("Seats", "Plätze"), [2, 3, 4, 5, 6].map((n) => [String(n), String(n)]), String(table.seats.length), (value) => void act("/api/friends/seats", { seats: Number(value) })),
          select("free-mulligans", t("Free mulligans", "Freie Mulligans"), [["", t("Standard", "Standard")], ["0", "0"], ["1", "1"], ["2", "2"]], page.free || "", (value) => { page.free = value; }),
          select("ai-pace", t("Pause after AI actions", "Pause nach KI-Aktionen"), [["0", t("none", "keine")], ["250", "0,25 s"], ["1000", "1 s"], ["2000", "2 s"]], page.pace || "1000", (value) => { page.pace = value; })),
        h("button", { type: "button", class: "quiet danger", onclick: () => { if (confirm(t("Close the table for everyone?", "Tisch für alle schließen?"))) void act("/api/friends/close"); } }, t("Close table", "Tisch schließen")));
      const old = document.querySelector("#lobby-actions details.rules");
      if (old && old.open) rules.open = true;
      parts.push(rules);
    } else if (me) {
      parts.push(h("button", { type: "button", class: "quiet", onclick: () => { if (confirm(t("Leave table?", "Tisch verlassen?"))) void act("/api/friends/leave"); } }, t("Leave table", "Tisch verlassen")));
    }
    if (table.game_id && table.state === "running" && (me || host)) parts.unshift(h("a", { class: "button-link primary", href: `partie.html?game=${encodeURIComponent(table.game_id)}` }, t("Back to game", "Zurück zur Partie")));
    if (table.game_id && table.state === "lobby" && (me || host)) parts.push(h("a", { class: "button-link quiet", href: `partie.html?game=${encodeURIComponent(table.game_id)}` }, t("View last game", "Letzte Partie ansehen")));
    $("lobby-actions").replaceChildren(...parts);
    $("lobby-state").textContent = table.state === "running" ? t("Game in progress.", "Die Partie läuft.") : table.state === "starting" ? t("Setting up game …", "Die Partie wird vorbereitet …")
      : open ? t(open === 1 ? "1 seat still open" : `${open} seats still open`, open === 1 ? "Noch 1 Platz frei" : `Noch ${open} Plätze frei`)
        : waiting.length ? t(`Waiting for ${waiting.map((seat) => seat.kind === "ai" ? "AI deck" : seat.name).join(", ")}`, `Es fehlt noch: ${waiting.map((seat) => seat.kind === "ai" ? "Deck der KI" : seat.name).join(", ")}`)
          : host ? t("Everyone is ready.", "Alle sind bereit.") : t("Everyone is ready. The host starts the game.", "Alle sind bereit. Der Gastgeber startet die Partie.");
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
      link ? h("div", { class: "link-row" }, h("code", {}, link), h("button", { type: "button", onclick: () => copy(link) }, t("Copy", "Kopieren"))) : h("p", { class: "warn" }, t("This computer has no home-network address. Connect it to Wi-Fi or your router.", "Dieser Computer hat keine Adresse im Heimnetz. Verbinde ihn mit dem WLAN oder dem Router.")),
      page.links.length > 1 ? h("details", {}, h("summary", {}, t("Link not opening?", "Link geht nicht auf?")), ...page.links.slice(1).map((other) => h("div", { class: "link-row" }, h("code", {}, other), h("button", { type: "button", onclick: () => copy(other) }, t("Copy", "Kopieren"))))) : null,
      h("p", { class: "fine muted" }, t("Same Wi-Fi required (no guest network). If Windows asks, allow access for the kind of network your Wi-Fi is set to (private or public).", "Alle brauchen dasselbe WLAN (kein Gastnetz). Fragt Windows nach, erlaube den Zugriff für die Art, auf die dein WLAN eingestellt ist (privat oder öffentlich)."))));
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
    box.replaceChildren(...(lines.length ? lines.map((line) => h("p", {}, h("strong", {}, line.name), " ", h("span", {}, line.text))) : [h("p", { class: "muted" }, t("No messages yet.", "Noch keine Nachricht."))]));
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

  // ---- choosing or pasting a deck ----
  async function openDecks(seat, initialMode = "list") {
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
      renderDecks(seat, rows, initialMode);
    } catch (error) {
      dialog.replaceChildren(h("p", { class: "warn" }, tell(error)), h("button", { type: "button", onclick: () => dialog.close() }, t("Close", "Schließen")));
    }
  }
  function renderDecks(seat, rows, initialMode = "list") {
    const dialog = $("deck-dialog");
    const path = seat.you ? "/api/friends/deck" : `/api/friends/seat/${seat.seat}/deck`;
    const isGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
    let mode = initialMode === "paste" ? "paste" : "list";
    const problem = h("p", { class: "warn", role: "alert" });
    const body = h("div", { class: "dialog-body" });
    const listTab = h("button", { type: "button", class: "dialog-tab", onclick: () => { mode = "list"; showTab(); } }, t("Saved & ready decks", "Gespeicherte & fertige Decks"));
    const pasteTab = h("button", { type: "button", class: "dialog-tab", onclick: () => { mode = "paste"; showTab(); } }, t("Paste deck list", "Deckliste einfügen"));

    function buildListView() {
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
      fill("");
      return [
        h("div", { class: "dialog-tools" },
          h("input", { type: "search", placeholder: t("Search deck or commander", "Deck oder Commander suchen"), "aria-label": t("Search deck or commander", "Deck oder Commander suchen"), oninput: (event) => fill(event.target.value) }),
          h("a", { class: "button-link", href: "spieldeck.html?return=freunde.html" }, t("Open deck builder", "Deck-Editor öffnen"))),
        list,
      ];
    }

    function buildPasteView() {
      let lastCheck = null;
      let timer = 0;
      let seq = 0;
      let saving = false;

      const nameInput = h("input", {
        id: "paste-deck-name",
        type: "text",
        maxlength: "80",
        autocomplete: "off",
        placeholder: t("Deck name (optional — uses commander)", "Deckname (optional — sonst Commander-Name)"),
        "aria-label": t("Deck name (optional)", "Deckname (optional)"),
      });
      const textArea = h("textarea", {
        id: "paste-deck-text",
        class: "paste-textarea",
        rows: "8",
        spellcheck: "false",
        placeholder: t(
          "Paste your deck list here (e.g. Deckbuild Studio text export, Moxfield, Archidekt, Arena)…",
          "Deckliste hier einfügen (z. B. Text-Export aus Deckbuild Studio, Moxfield, Archidekt, Arena) …"
        ),
        "aria-label": t("Deck list", "Deckliste"),
      });
      const statusBox = h("div", { id: "paste-deck-status", class: "paste-status", role: "status", "aria-live": "polite" });
      const useBtn = h("button", { type: "button", class: "primary", disabled: true, onclick: () => void saveAndPick(false) }, t("Use this deck", "Deck übernehmen"));
      const useReadyBtn = seat.you
        ? h("button", { type: "button", class: "primary", disabled: true, onclick: () => void saveAndPick(true) }, t("Use & I am ready", "Übernehmen & Bereit"))
        : null;
      const fixBtn = h("button", { type: "button", class: "quiet", hidden: true, onclick: () => void saveAndOpenEditor() }, t("Fix in deck builder", "Im Deck-Editor anpassen"));

      function updateButtons() {
        const ready = Boolean(lastCheck && lastCheck.ok && !saving);
        useBtn.disabled = !ready;
        if (useReadyBtn) useReadyBtn.disabled = !ready;
        fixBtn.hidden = !(lastCheck && !lastCheck.ok && Number(lastCheck.count || 0) > 0 && !saving);
      }

      function renderCheck() {
        const summary = FriendsPaste.summarizeCheck(lastCheck, isGerman);
        if (!summary) {
          statusBox.replaceChildren();
          updateButtons();
          return;
        }
        if (summary.suggestedName && !nameInput.value.trim()) {
          nameInput.placeholder = t(
            `Auto name: ${summary.suggestedName}`,
            `Automatischer Name: ${summary.suggestedName}`
          );
        }
        const parts = [
          h("p", { class: summary.ok ? "paste-headline ok" : "paste-headline bad" }, summary.headline),
        ];
        if (summary.ignoredNote) parts.push(h("p", { class: "fine muted" }, summary.ignoredNote));
        if (summary.unsupported.length) {
          parts.push(h("p", { class: "fine paste-issue-tag" }, t(
            `Not supported by engine (${summary.unsupported.length}): ${summary.unsupported.slice(0, 6).join(", ")}`,
            `Von der Engine noch nicht unterstützt (${summary.unsupported.length}): ${summary.unsupported.slice(0, 6).join(", ")}`
          )));
        }
        if (summary.candidates.length) {
          parts.push(h("div", { class: "paste-candidates" },
            h("span", { class: "fine muted" }, t("Set commander:", "Als Commander setzen:")),
            ...summary.candidates.map((cand) => h("button", {
              type: "button",
              class: "paste-cand-btn",
              onclick: () => {
                textArea.value = FriendsPaste.prependCommander(textArea.value, cand);
                void runCheck();
              },
            }, cand))));
        }
        if (!summary.ok && summary.messages.length) {
          const shown = summary.messages.slice(0, 6);
          const listEl = h("ul", { class: "paste-problems" }, ...shown.map((msg) => h("li", {}, msg)));
          if (summary.messages.length > shown.length) {
            listEl.append(h("li", { class: "muted" }, t(
              `+${summary.messages.length - shown.length} more issue(s)`,
              `+${summary.messages.length - shown.length} weitere Hinweise`
            )));
          }
          parts.push(listEl);
        }
        statusBox.replaceChildren(...parts);
        updateButtons();
      }

      async function runCheck() {
        clearTimeout(timer);
        const raw = textArea.value.trim();
        problem.textContent = "";
        if (!raw) {
          lastCheck = null;
          renderCheck();
          return;
        }
        const mySeq = ++seq;
        statusBox.replaceChildren(h("p", { class: "fine muted" }, t("Checking deck list …", "Prüfe Deckliste …")));
        try {
          const checked = await call("/api/play-decks/check", { text: textArea.value, name: nameInput.value.trim() || null });
          if (mySeq !== seq) return;
          lastCheck = checked;
          renderCheck();
        } catch (error) {
          if (mySeq !== seq) return;
          lastCheck = null;
          statusBox.replaceChildren(h("p", { class: "warn" }, tell(error)));
          updateButtons();
        }
      }

      async function saveAndPick(andReady) {
        if (saving || !lastCheck || !lastCheck.ok) return;
        saving = true;
        problem.textContent = "";
        updateButtons();
        try {
          const saved = await call("/api/play-decks", { name: nameInput.value.trim(), text: textArea.value });
          const picked = await act(path, { ref: `play:${saved.id}` });
          if (!picked) {
            problem.textContent = $("friends-notice").textContent;
            return;
          }
          if (andReady && seat.you) {
            await act("/api/friends/ready", { ready: true });
          }
          dialog.close();
        } catch (error) {
          problem.textContent = tell(error);
        } finally {
          saving = false;
          updateButtons();
        }
      }

      async function saveAndOpenEditor() {
        if (saving || !textArea.value.trim()) return;
        saving = true;
        updateButtons();
        try {
          const saved = await call("/api/play-decks", { name: nameInput.value.trim(), text: textArea.value });
          location.assign(`spieldeck.html?deck=${encodeURIComponent(saved.id)}&return=freunde.html`);
        } catch (error) {
          problem.textContent = tell(error);
          saving = false;
          updateButtons();
        }
      }

      async function pasteClipboard() {
        problem.textContent = "";
        if (!navigator.clipboard || typeof navigator.clipboard.readText !== "function") {
          textArea.focus();
          statusBox.replaceChildren(h("p", { class: "fine muted" }, t(
            "Clipboard button is blocked by the browser here — tap inside the box and paste directly.",
            "Der Browser erlaubt hier keinen direkten Zugriff auf die Zwischenablage — einfach im Feld unten einfügen."
          )));
          return;
        }
        try {
          const clip = await navigator.clipboard.readText();
          if (!clip || !clip.trim()) {
            statusBox.replaceChildren(h("p", { class: "fine muted" }, t("Clipboard is empty.", "Die Zwischenablage ist leer.")));
            return;
          }
          textArea.value = clip;
          await runCheck();
        } catch (error) {
          textArea.focus();
          statusBox.replaceChildren(h("p", { class: "fine muted" }, t(
            "Tap inside the text box below and paste directly.",
            "Tippe in das Textfeld unten und füge die Liste direkt ein."
          )));
        }
      }

      textArea.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(() => void runCheck(), 260);
      });
      textArea.addEventListener("paste", () => {
        clearTimeout(timer);
        timer = setTimeout(() => void runCheck(), 20);
      });

      const clipBtn = h("button", { type: "button", onclick: () => void pasteClipboard() }, t("Paste from clipboard", "Aus Zwischenablage einfügen"));
      const clearBtn = h("button", { type: "button", class: "quiet", onclick: () => { textArea.value = ""; nameInput.value = ""; lastCheck = null; renderCheck(); textArea.focus(); } }, t("Clear", "Leeren"));

      return [
        h("p", { class: "fine muted" }, t(
          "Export your deck as text in Deckbuild Studio (or Moxfield, Archidekt, Arena) and paste it here. All XMage-supported cards work, even outside the host's collection.",
          "Exportiere dein Deck in Deckbuild Studio (oder Moxfield, Archidekt, Arena) als Text und füge es hier ein. Alle XMage-Karten funktionieren, auch außerhalb der Gastgeber-Sammlung."
        )),
        h("div", { class: "paste-bar" }, clipBtn, clearBtn),
        textArea,
        nameInput,
        statusBox,
        h("div", { class: "paste-actions" }, ...StudioUI.kids(useReadyBtn, useBtn, fixBtn)),
      ];
    }

    function showTab() {
      problem.textContent = "";
      listTab.setAttribute("aria-pressed", mode === "list" ? "true" : "false");
      pasteTab.setAttribute("aria-pressed", mode === "paste" ? "true" : "false");
      body.replaceChildren(...(mode === "paste" ? buildPasteView() : buildListView()));
      if (mode === "paste") {
        const box = $("paste-deck-text");
        if (box) box.focus();
      }
    }

    dialog.replaceChildren(
      h("div", { class: "dialog-head" }, h("h2", { id: "deck-dialog-title" }, seat.you ? t("Choose your deck", "Wähle dein Deck") : t("Deck for the AI", "Deck für die KI")),
        h("button", { type: "button", class: "quiet", "aria-label": t("Close", "Schließen"), onclick: () => dialog.close() }, "✕")),
      h("div", { class: "dialog-tabs", role: "group", "aria-label": t("Deck source", "Deck-Quelle") }, listTab, pasteTab),
      problem,
      body);
    showTab();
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
if (typeof document !== "undefined") void FriendsPage.start();
