"use strict";
// Commander Studio: the round. A table seen from above with a commander at every seat, shared by the
// pages "Play" and "Simulate". A seat opens the deck picker; the middle of the table belongs to the page
// (its start button). It only puts a table together: which tables are allowed the server decides again.

const StudioRound = (() => {
  const STYLES = [0, 0.25, 0.5, 0.75, 1];

  // ---------- pure helpers (tested in node) ----------
  // Places on the unit circle, seat 1 in front of the viewer and the others clockwise: the turn order.
  function places(count) {
    return Array.from({ length: count }, (_, seat) => {
      const angle = Math.PI / 2 + (2 * Math.PI * seat) / count;
      return { x: Math.round(Math.cos(angle) * 1000) / 1000, y: Math.round(Math.sin(angle) * 1000) / 1000 };
    });
  }
  const styleOf = (value) => (value !== null && value !== undefined && value !== "" && STYLES.includes(Number(value)) ? Number(value) : 0.5);
  // The first decks of the pool that do not sit yet; never a deck twice and nothing made up when it runs dry.
  function fillUp(opponents, wanted, pool) {
    const seated = opponents.slice(0, wanted), used = new Set(seated.map((entry) => entry.id));
    for (const id of pool) {
      if (seated.length >= wanted) break;
      if (!used.has(id)) { used.add(id); seated.push({ id, playStyle: 0.5 }); }
    }
    return seated;
  }
  // One seat more or fewer, never outside the released sizes.
  function resized(opponents, step, { min, max }, pool) { return fillUp(opponents, Math.max(min, Math.min(max, opponents.length + 1 + step)) - 1, pool); }
  // A preset seats what exists up to the chosen seat count (or max if unspecified), in the order of the preset.
  function presetSeats(ids, known, max, wanted = null) {
    const limit = Number.isInteger(wanted) && wanted >= 2 ? Math.min(wanted, max) : max;
    return ids.filter((id) => known.has(id)).slice(0, limit - 1).map((id) => ({ id, playStyle: 0.5 }));
  }
  // What was played last, as far as it is still possible: unknown and doubled decks leave their seat.
  function fromSaved(saved, known, { min, max }) {
    if (!saved || !Array.isArray(saved.opponents)) return [];
    const seen = new Set(), list = [];
    saved.opponents.forEach((raw, index) => {
      const id = String(raw);
      if (!known.has(id) || seen.has(id)) return;
      seen.add(id);
      list.push({ id, playStyle: styleOf(Array.isArray(saved.oppStyles) ? saved.oppStyles[index] : null) });
    });
    return list.length + 1 >= min ? list.slice(0, max - 1) : [];
  }
  function matches(deck, query) {
    const text = [deck.name, ...(deck.commanders || []), deck.year || ""].join(" ").toLowerCase();
    return query.toLowerCase().split(/\s+/).every((word) => text.includes(word));
  }
  function shuffled(list, random = Math.random) {
    const copy = [...list];
    for (let i = copy.length - 1; i > 0; i -= 1) { const j = Math.floor(random() * (i + 1)); [copy[i], copy[j]] = [copy[j], copy[i]]; }
    return copy;
  }
  // Every saved variant as one deck of its own; the newest state of each variant is what can be played.
  function ownDecks(table) {
    return (table.decks || []).flatMap((deck) => (deck.branches || []).map((branch) => ({
      id: branch.revision_id, deck_id: deck.deck_id, name: `${deck.name} · ${branch.branch}`, commanders: deck.commanders || [], cards: branch.cards, own: true,
    })));
  }
  // The variant a page starts with: the one asked for in the address, the last one played, else a full
  // deck of the current commander. A deck asked for that is gone, or an empty request, is never replaced silently.
  function startDeck(table, asked, saved, current) {
    const owns = ownDecks(table);
    if (asked !== null) { const found = owns.find((deck) => deck.id === asked || deck.deck_id === asked); return found ? { id: found.id, missing: false } : { id: "", missing: true }; }
    const mine = owns.filter((deck) => current.split(" + ").some((name) => deck.commanders.includes(name)));
    const full = (list) => list.find((deck) => deck.cards === 100);
    const last = saved && owns.find((deck) => deck.id === saved.revision_id);
    const pick = (last && mine.includes(last) ? last : null) || full(mine) || last || mine[0] || full(owns) || owns[0];
    return { id: pick ? pick.id : "", missing: false };
  }
  // The ready-made decks that are not among the own ones yet; the server keeps one id for each.
  const readyId = (id) => `ready-${id.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}`;
  function readyDecks(table) {
    const have = new Set((table.decks || []).map((deck) => deck.deck_id));
    return (table.opponents || []).filter((deck) => !have.has(readyId(deck.deck_id)));
  }
  const pure = { readyDecks, places, styleOf, fillUp, resized, presetSeats, fromSaved, matches, shuffled, ownDecks, startDeck, STYLES };
  if (typeof document === "undefined" || typeof StudioUI === "undefined") return pure;

  // ---------- a commander as a picture ----------
  const { el, num, workspaceText: t } = StudioUI;
  const artUrl = (name) => `/img-name?optional=true&name=${encodeURIComponent(name)}`;
  const shortName = (name) => String(name || "").split(/,| \/\/ /)[0];
  function art(name, { lazy = true } = {}) {
    const box = el("span", { class: "art", "aria-hidden": "true" });
    if (!name) return box;
    const image = el("img", { alt: "", referrerpolicy: "no-referrer", decoding: "async", loading: lazy ? "lazy" : "eager", src: artUrl(name) });
    image.addEventListener("error", () => image.remove());
    box.append(image);
    return box;
  }
  const STYLE_NAMES = { 0: t("aggressive", "aggressiv"), 0.25: t("pressing", "drängend"), 0.5: t("balanced", "ausgeglichen"), 0.75: t("defensive", "defensiv"), 1: t("controlling", "kontrollierend") };

  // The table itself. options: table (the answer of /api/table), min, max (a number, or a function when it
  // depends on the kind of game), own (revision id), opponents,
  // ownStyle, human() (seat 1 is a person), styles (each seat has a play style), variants (own variants
  // may sit as opponents), center (node in the middle of the table), change(round).
  function mount(root, options) {
    const top = () => (typeof options.max === "function" ? options.max() : options.max);
    const owns = ownDecks(options.table), precons = options.table.opponents || [];
    const seatable = options.variants ? [...precons, ...owns] : precons;
    const byId = new Map([...owns, ...precons].map((deck) => [deck.deck_id && !deck.own ? deck.deck_id : deck.id, deck]));
    const idOf = (deck) => (deck.own ? deck.id : deck.deck_id);
    const round = { own: options.own || "", ownStyle: styleOf(options.ownStyle), opponents: options.opponents };
    const disc = el("div", { class: "round-disc", "aria-hidden": "true" });
    const seats = el("ol", { class: "round-seats", "aria-label": t("Seats in turn order", "Plätze in Zugreihenfolge") });
    const middle = el("div", { class: "round-middle" }, options.center);
    const stage = el("div", { class: "round" }, disc, seats, middle);
    const less = el("button", { type: "button", "aria-label": t("One player fewer", "Ein Spieler weniger"), onclick: () => resize(-1) }, "−");
    const more = el("button", { type: "button", "aria-label": t("One player more", "Ein Spieler mehr"), onclick: () => resize(1) }, "+");
    const size = el("output", { class: "round-size", "aria-live": "polite" });
    const presets = Object.entries(options.table.pods || {}).map(([name, ids]) => el("button", {
      type: "button", class: "ghost", onclick: () => {
        const currentSeats = round.opponents.length + 1;
        const seated = presetSeats(ids, byId, top(), currentSeats);
        if (seated.length + 1 >= options.min) { round.opponents = seated; draw(); }
      },
    }, { precon: t("Precon table", "Precon-Tisch"), mixed: t("Mixed table", "Gemischter Tisch"), optimized: t("Strong table", "Starker Tisch") }[name] || name));
    const tools = el("div", { class: "round-tools" },
      el("div", { class: "stepper", role: "group", "aria-label": t("Players at the table", "Spieler am Tisch") }, less, size, more),
      el("button", { type: "button", onclick: () => { round.opponents = fillUp([], round.opponents.length, shuffled(precons.map(idOf))); draw(); } }, t("Shuffle opponents", "Gegner mischen")),
      ...presets);
    root.replaceChildren(stage, tools);

    function resize(step) {
      round.opponents = resized(round.opponents, step, { min: options.min, max: top() }, shuffled(precons.map(idOf)));
      draw();
    }
    function seatNode(seat, place) {
      const mine = seat === 0, entry = mine ? null : round.opponents[seat - 1];
      const deck = byId.get(mine ? round.own : entry.id), name = deck ? (deck.commanders || [])[0] : null;
      const person = mine && options.human && options.human();
      const who = person ? t("You", "Du") : mine ? t("Your deck, AI plays", "Dein Deck, KI spielt") : options.styles ? `${t("AI", "KI")}, ${STYLE_NAMES[entry.playStyle]}` : t("AI", "KI");
      const title = deck ? shortName(name) || deck.name : t("Choose your deck", "Deck wählen");
      const button = el("button", { type: "button", class: "seat-tile", "aria-label": `${t("Seat", "Platz")} ${seat + 1}: ${title}, ${who}. ${t("Change", "Ändern")}`, title: deck ? deck.name : "", onclick: () => pick(seat) },
        art(name, { lazy: false }),
        el("span", { class: "seat-no" }, String(seat + 1)),
        el("span", { class: "seat-name" }, title),
        el("span", { class: "seat-who" }, who));
      const item = el("li", { class: `round-seat${mine ? " mine" : ""}${person ? " person" : ""}` }, button);
      item.style.setProperty("--x", place.x); item.style.setProperty("--y", place.y);
      return item;
    }
    function draw(focusSeat = null) {
      round.opponents.splice(top() - 1); // a game of another kind may have fewer seats
      const count = round.opponents.length + 1;
      stage.dataset.seats = String(count);
      seats.replaceChildren(...places(count).map((place, seat) => seatNode(seat, place)));
      size.textContent = `${num(count)} ${t("players", "Spieler")}`;
      less.disabled = count <= options.min; more.disabled = count >= top() || count > precons.length;
      if (focusSeat !== null) (seats.children[focusSeat] || seats.lastElementChild).querySelector("button").focus();
      if (options.change) options.change(round);
    }

    // ---------- the picker: every deck as a commander, searchable ----------
    function pick(seat) {
      const mine = seat === 0, entry = mine ? null : round.opponents[seat - 1];
      const builder = `spieldeck.html?return=${location.pathname.split("/").pop() || "spielen.html"}`;
      const dialog = el("dialog", { class: "deck-picker", "aria-labelledby": "deck-picker-title" });
      const list = el("div", { class: "deck-grid" }), count = el("p", { class: "muted", role: "status" });
      const search = el("input", { type: "search", autocomplete: "off", placeholder: t("Commander or deck", "Commander oder Deck"), "aria-label": t("Search decks", "Decks durchsuchen"), oninput: () => show() });
      const taken = new Set([round.own, ...round.opponents.map((item) => item.id)]);
      const pool = mine ? [...owns, ...readyDecks(options.table)] : seatable;
      const close = () => dialog.close();
      const choose = (id) => { if (mine) round.own = id; else entry.id = id; close(); };
      // A ready-made deck becomes an own deck first: games and series need a saved revision.
      async function take(ready) {
        if (list.inert) return;
        list.inert = true;
        count.textContent = t("Taking the deck over …", "Deck wird übernommen …");
        try {
          const made = await StudioUI.api("/api/decks/from-ready", "POST", { deck_id: ready.deck_id });
          options.table.decks = [...(options.table.decks || []), { ...made, branches: [{ branch: "main", revision_id: made.revision_id, cards: made.count }] }];
          const deck = ownDecks(options.table).find((item) => item.id === made.revision_id);
          owns.push(deck); byId.set(deck.id, deck);
          if (options.variants) seatable.push(deck);
          if (dialog.open) choose(deck.id);
        } catch (error) {
          count.textContent = `${t("Not taken over:", "Nicht übernommen:")} ${StudioDeckList.problems(error && error.detail, StudioUI.workspaceEnglish())[0] || (StudioUI.workspaceEnglish() ? StudioUI.englishError(error) : StudioUI.germanError(error))}`;
        } finally { list.inert = false; }
      }
      const show = () => {
        const found = pool.filter((deck) => matches(deck, search.value.trim()));
        count.textContent = mine && !owns.length && !search.value.trim() ? t("You have no deck yet. Take a ready-made one, build one or paste a list.", "Du hast noch kein Deck. Nimm ein fertiges, baue eines oder füge eine Liste ein.") : `${num(found.length)} ${t("of", "von")} ${num(pool.length)} Decks`;
        list.replaceChildren(...found.map((deck) => {
          const id = idOf(deck), here = id === (mine ? round.own : entry.id), ready = mine && !deck.own, short = mine && deck.own && deck.cards !== 100;
          const note = here ? t("sits here", "sitzt hier") : taken.has(id) ? t("already at the table", "sitzt schon am Tisch") : short ? t(`${deck.cards} of 100 cards`, `${deck.cards} von 100 Karten`) : "";
          return el("button", { type: "button", class: `deck-tile${here ? " here" : ""}`, disabled: Boolean(note) && !here, onclick: () => (ready ? void take(deck) : choose(id)) },
            art((deck.commanders || [])[0]), el("b", {}, (deck.commanders || []).map(shortName).join(" + ") || deck.name), el("span", {}, ready ? `${deck.name} · ${t("ready-made", "fertiges Deck")}` : deck.name), note ? el("em", {}, note) : null);
        }));
      };
      const chosen = mine ? round.ownStyle : entry.playStyle;
      const styleBox = options.styles && !(mine && options.human && options.human())
        ? el("label", {}, `${t("Play style", "Spielstil")} `, el("select", { onchange: (event) => { const value = styleOf(event.target.value); if (mine) round.ownStyle = value; else entry.playStyle = value; } },
            STYLES.map((value) => el("option", { value: String(value), selected: value === chosen }, STYLE_NAMES[value])))) : null;
      dialog.append(
        el("div", { class: "picker-head" },
          el("h2", { id: "deck-picker-title" }, mine ? t("Your deck", "Dein Deck") : t(`Who sits at seat ${seat + 1}?`, `Wer sitzt auf Platz ${seat + 1}?`)),
          el("button", { type: "button", class: "ghost", onclick: close }, t("Close", "Schließen"))),
        el("div", { class: "picker-tools" }, search, styleBox,
          mine ? el("a", { class: `button${owns.length ? "" : " primary"}`, href: builder }, t("Build or paste a deck", "Deck bauen oder einfügen")) : null,
          !mine && round.opponents.length + 1 > options.min ? el("button", { type: "button", onclick: () => { round.opponents.splice(seat - 1, 1); close(); } }, t("Remove this seat", "Platz wegnehmen")) : null,
          count),
        list);
      dialog.addEventListener("close", () => { dialog.remove(); draw(seat); });
      dialog.addEventListener("click", (event) => { if (event.target === dialog) close(); });
      document.body.append(dialog);
      show();
      dialog.showModal();
      search.focus();
    }
    draw();
    return {
      round, draw,
      deck: (id) => byId.get(id),
      ownDeck: () => byId.get(round.own),
      problem() {
        const deck = byId.get(round.own);
        if (!deck) return t("Choose your deck first.", "Wähle zuerst dein Deck.");
        if (deck.cards !== 100) return t(`Your deck has ${deck.cards} of 100 cards. Paste the full list first.`, `Dein Deck hat ${deck.cards} von 100 Karten. Füge zuerst die vollständige Liste ein.`);
        return "";
      },
    };
  }
  // The engine state both pages must show: not ready, another engine than the pinned one, or ahead of
  // the sealed qualification.
  const server = (text) => (text ? t(StudioUI.englishError(text), text) : ""); // the server writes German
  function engineNotice(engine) {
    if (!engine || !engine.ready) return el("p", { class: "pill bad round-notice", role: "status" }, `${t("The rules engine is not set up on this computer yet.", "Die Regel-Engine ist auf diesem Rechner noch nicht eingerichtet.")} ${server(engine && engine.reason)}`);
    const state = engine.bridge_qualification, notes = [];
    if (engine.warning) notes.push(el("p", { class: "pill warn round-notice", role: "status" }, server(engine.warning)));
    if (state && state.status && !state.covered_by_sealed_epoch) notes.push(el("p", { class: "pill warn round-notice", title: state.reason || "" }, `${state.status} · ${t("not covered by the sealed epoch", "nicht durch die versiegelte Epoche abgedeckt")}`));
    return notes.length ? el("div", {}, notes) : null;
  }
  return { ...pure, mount, art, shortName, engineNotice };
})();
if (typeof module !== "undefined") module.exports = StudioRound;
