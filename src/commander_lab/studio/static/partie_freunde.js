"use strict";
// The people around a shared table, inside the running game: who sits where, whose decision the table
// waits for, the chat and the way back to the lobby. Active only in a game with friends
// (`private_seats` in the header). It sends no game decision and reads no hidden card.
const StudioTableFriends = (() => {
  const guest = document.documentElement.dataset.guest === "1";
  const POLL_MS = 2000;
  const QUICK = ["👍", "😂", "😱", "GG!", "Wait!", "One moment …"];
  const view = { table: null, seen: null, failures: 0, offline: "", decision: null, open: false, busy: false, own: null };
  let button = null, badge = null, panel = null, people = null, lines = null, field = null, strip = null;

  const active = () => Boolean(state.header && state.header.private_seats);
  const title = document.title;

  async function send(path, body) {
    if (view.busy) return false;
    view.busy = true;
    try { take(await api(path, "POST", body || {})); return true; }
    catch (error) { toast(formatPlayError(error)); return false; }
    finally { view.busy = false; }
  }
  const mine = () => (view.table && view.table.you !== null ? view.table.seats[view.table.you] : null);
  const thisGame = () => Boolean(view.table && view.table.game_id === state.gameId);
  const control = (seat, ai) => (ai || !guest ? send(`/api/friends/seat/${seat}/control`, { ai }) : send("/api/friends/back"));

  function build() {
    badge = h("span", { class: "friends-badge", hidden: true });
    button = h("button", { type: "button", id: "friends-btn", "aria-expanded": "false", "aria-controls": "friends-panel", onclick: () => show(!view.open) }, "💬", h("span", { class: "friends-btn-word" }, " Table"), badge);
    $("game-corner").insertBefore(button, $("game-menu-btn"));
    people = h("ul", { class: "friends-people" });
    lines = h("div", { class: "friends-lines", role: "log", "aria-live": "polite" });
    field = h("input", { type: "text", maxlength: "200", autocomplete: "off", enterkeyhint: "send", placeholder: "Message to the table", "aria-label": "Message to the table" });
    const form = h("form", { class: "friends-form", onsubmit: (event) => {
      event.preventDefault();
      const text = field.value.trim();
      if (!text) return;
      field.value = "";
      void send("/api/friends/chat", { text });
    } }, field, h("button", { type: "submit" }, "Send"));
    panel = h("section", { id: "friends-panel", class: "friends-panel", role: "region", "aria-label": "People and chat", hidden: true },
      h("div", { class: "friends-head" }, h("h3", null, "At the table"), h("button", { type: "button", class: "small", "aria-label": "Close", onclick: () => show(false) }, "✕")),
      people, lines,
      h("div", { class: "friends-quick", role: "group", "aria-label": "Quick messages" }, QUICK.map((text) => h("button", { type: "button", class: "small", onclick: () => void send("/api/friends/chat", { text }) }, text))),
      form,
      h("a", { class: "friends-lobby", href: "freunde.html?stay=1" }, "Back to the lobby"));
    // typing a message must never pass priority: the table listens for Space and Enter
    panel.addEventListener("keydown", (event) => { if (event.key === "Escape") show(false); event.stopPropagation(); });
    strip = h("div", { id: "friends-strip", class: "friends-strip", role: "status", hidden: true });
    document.body.append(panel, strip);
  }
  function show(open) {
    view.open = open;
    panel.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    if (open) { draw(); lines.scrollTop = lines.scrollHeight; }
  }

  function take(answer) {
    if (answer.unchanged && view.table) {
      view.table.seats.forEach((seat, at) => { seat.online = answer.online[at] !== false; });
      draw();
      return;
    }
    if (answer.unchanged) return;
    view.table = answer;
    const chat = answer.chat || [];
    const newest = chat.length ? chat[chat.length - 1].n : 0;
    if (view.seen !== null && newest > view.seen && !view.open) {
      const own = mine();
      const fresh = chat.filter((line) => line.n > view.seen && !(own && line.name === own.name));
      if (fresh.length) {
        badge.textContent = String(Number(badge.textContent || 0) + fresh.length);
        badge.hidden = false;
        const last = fresh[fresh.length - 1];
        toast(`${last.name}: ${last.text}`, 5000);
      }
    }
    view.seen = newest;
    // the next round has begun: everybody goes to the new table together
    if (answer.state === "running" && answer.game_id && answer.game_id !== state.gameId && !state.running && answer.you !== null) {
      location.assign(`partie.html?game=${encodeURIComponent(answer.game_id)}`);
      return;
    }
    draw();
  }

  function draw() {
    if (!view.table || !panel) return;
    const table = view.table;
    const host = table.role === "host";
    if (view.open) {
      badge.textContent = "";
      badge.hidden = true;
      people.replaceChildren(...table.seats.map((seat) => {
        const waiting = thisGame() && state.running && state.waitingForSeat === seat.seat;
        const note = seat.kind === "open" ? "free" : seat.kind === "ai" ? "AI" : seat.ai_plays_on ? "AI plays on" : !seat.online ? "connection lost" : waiting ? "is deciding" : "online";
        const action = seat.kind !== "person" || !thisGame() || !state.running ? null
          : seat.ai_plays_on && (host || seat.you) ? h("button", { type: "button", class: "small", onclick: () => void control(seat.seat, false) }, seat.you ? "Play again myself" : "Give the seat back")
            : host && !seat.you ? h("button", { type: "button", class: "small", onclick: () => void control(seat.seat, true) }, "Let the AI play on") : null;
        return h("li", { class: seat.online ? "" : "away" }, h("span", { class: "friends-who" }, h("strong", null, seat.kind === "ai" ? "AI" : seat.name || "Free seat"), seat.you ? " (you)" : ""), h("span", { class: "muted" }, note), action);
      }));
      const atEnd = lines.scrollTop + lines.clientHeight >= lines.scrollHeight - 24;
      lines.replaceChildren(...(table.chat.length ? table.chat.map((line) => h("p", null, h("strong", null, line.name), " ", line.text)) : [h("p", { class: "muted" }, "Nobody has written yet.")]));
      if (atEnd) lines.scrollTop = lines.scrollHeight;
    }
    drawStrip(host);
  }
  // One line over the table, only when somebody has to act on it.
  function drawStrip(host) {
    const table = view.table;
    const own = mine();
    let parts = null;
    if (view.failures >= 3) parts = [h("span", null, "No connection to the host's computer. Trying again …")];
    else if (thisGame() && state.running && own && own.ai_plays_on) parts = [h("span", null, "The AI plays for you."), h("button", { type: "button", class: "primary small", onclick: () => void control(own.seat, false) }, "Play again myself")];
    else if (thisGame() && state.running) {
      const gone = table.seats.find((seat) => seat.kind === "person" && !seat.online && !seat.ai_plays_on && seat.seat === state.waitingForSeat);
      if (gone) parts = [h("span", null, `${gone.name} has lost the connection.`), host ? h("button", { type: "button", class: "small", onclick: () => void control(gone.seat, true) }, "Let the AI play on") : null];
    }
    strip.replaceChildren(...StudioUI.kids(...(parts || [])));
    strip.hidden = !parts;
  }

  // The tab says whose turn it is, a phone buzzes once when a new decision arrives.
  function signal() {
    const pending = active() && state.running ? state.pendingDecision : null;
    const id = pending ? pending.decision_id : null;
    const text = pending ? "● Your decision" : active() && state.running && state.waitingForSeat !== null && state.waitingForSeat !== undefined ? `… ${seatName(state.waitingForSeat)}` : title;
    if (document.title !== text) document.title = text;
    if (id && view.decision === null && document.hidden && typeof navigator.vibrate === "function") navigator.vibrate(120);
    view.decision = id;
  }

  async function poll() {
    if (active() && !document.hidden) {
      if (!button) { build(); document.body.classList.add("friends-game"); }
      try {
        const answer = await api(`/api/friends/table${view.table ? `?since=${view.table.revision}` : ""}`);
        view.failures = 0;
        if (!view.busy) take(answer);
      } catch (error) {
        view.failures += 1;
        if (view.table) draw();
        if (guest && error.status === 403) { location.assign("freunde.html"); return; }
      }
    }
    if (button) signal();
    setTimeout(poll, POLL_MS);
  }
  setTimeout(poll, 600);
  return { active, signal };
})();
