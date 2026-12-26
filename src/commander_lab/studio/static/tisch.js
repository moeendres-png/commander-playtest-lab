"use strict";
// Commander Studio: the table. The deck lies there as real cards, one stack per mana value, so the
// stacks ARE the curve; the same cards can be sorted by type, role or colour. A card is taken off by
// dragging it aside and joins from the collection drawer. Every change goes into the variant's draft on
// the server (the builder's own routes and limits); nothing here decides a rule or rates a card.

const StudioTable = (() => {
  const CARD_RATIO = 680 / 488;
  const TITLE_SHARE = 0.158; // the share of the card width a covered card must show: its name line
  const CURVE_TOP = 7;

  // ---------- pure helpers (tested in node) ----------
  const TYPE_ORDER = ["Creature", "Planeswalker", "Instant", "Sorcery", "Artifact", "Enchantment", "Battle", "Other", "Land"];
  // One card lies in one stack: the first line that names one of its roles wins.
  const ROLE_STACKS = [
    ["wipe", ["board_wipe"]],
    ["tutor", ["tutor"]],
    ["ramp", ["ramp", "land_ramp", "mana_dork", "mana_rock", "cost_reduction"]],
    ["draw", ["card_draw", "card_advantage", "cantrip", "card_selection"]],
    ["interaction", ["removal", "counterspell", "hate", "tax", "graveyard_hate", "tapper"]],
    ["blink", ["flicker", "bounce", "copy", "recursion"]],
    ["protection", ["protection"]],
  ];
  const ROLE_ORDER = ["ramp", "draw", "interaction", "wipe", "tutor", "blink", "protection", "other", "none"];

  function stackKey(card, mode) {
    if (card.type === "Land" && mode !== "type") return "land";
    if (mode === "curve") return card.mana_value === null || card.mana_value === undefined ? "unknown" : String(Math.min(Math.floor(card.mana_value), CURVE_TOP));
    if (mode === "type") return card.type;
    if (mode === "color") return card.colors.length > 1 ? "multi" : card.colors || "none";
    if (!card.roles.length) return "none";
    const found = ROLE_STACKS.find(([, roles]) => roles.some((role) => card.roles.includes(role)));
    return found ? found[0] : "other";
  }
  function stackOrder(mode) {
    if (mode === "curve") return ["0", "1", "2", "3", "4", "5", "6", "7", "unknown", "land"];
    if (mode === "type") return TYPE_ORDER;
    if (mode === "color") return ["W", "U", "B", "R", "G", "multi", "none", "land"];
    return [...ROLE_ORDER, "land"];
  }
  // Stacks in their fixed order; the curve keeps an empty step between two filled ones, because a gap
  // in the curve is information. count is copies, cards.length is different cards.
  function stacks(cards, mode) {
    const byKey = new Map();
    for (const card of cards) {
      if (card.zone === "commander") continue;
      const key = stackKey(card, mode);
      if (!byKey.has(key)) byKey.set(key, []);
      byKey.get(key).push(card);
    }
    const order = stackOrder(mode);
    let keys = order.filter((key) => byKey.has(key));
    if (mode === "curve") {
      const steps = keys.filter((key) => /^\d$/.test(key)).map(Number);
      const first = Math.min(...steps, 1), last = Math.max(...steps, 1);
      keys = order.filter((key) => byKey.has(key) || (/^\d$/.test(key) && Number(key) >= first && Number(key) <= last));
    }
    const value = (card) => (card.mana_value === null || card.mana_value === undefined ? 99 : card.mana_value);
    return keys.map((key) => {
      const members = byKey.get(key) || [];
      members.sort((a, b) => Number(a.basic) - Number(b.basic) || value(a) - value(b) || a.name.localeCompare(b.name));
      return { key, cards: members, count: members.reduce((sum, card) => sum + card.quantity, 0) };
    });
  }

  // Standing stacks: the largest card size at which every name line stays readable; null when the mat is
  // too narrow for them (the caller then lays rows). All stacks share
  // one step, so their heights compare truthfully; a very tall stack continues in a second one.
  function layoutStanding(groups, width, height, { maxCard = 214, minCard = 88 } = {}) {
    let room = height, card = maxCard, plan = null;
    // a narrow mat may go below the usual smallest card so that every stack still stands side by side
    const slim = Math.floor((width - (groups.length - 1) * 12) / Math.max(1, groups.length));
    const least = Math.min(minCard, slim);
    if (least < 60) return null;
    const attempt = () => {
      const high = card * CARD_RATIO;
      const most = Math.max(1, Math.floor((room - high) / (card * TITLE_SHARE)) + 1);
      const columns = groups.map((group) => Math.max(1, Math.ceil(group.cards.length / most)));
      const inner = 6, outer = Math.max(10, card * 0.13);
      const total = columns.reduce((sum, n) => sum + n * card + (n - 1) * inner, 0) + (groups.length - 1) * outer;
      return total <= width && room >= high ? { columns, inner, outer, total, high } : null;
    };
    while (!(plan = attempt())) {
      if (card > least) card = Math.max(least, card - 2);
      else if (room < 20000) room += 40;
      else return null;
    }
    const tallest = Math.max(1, ...groups.map((group, i) => Math.ceil(group.cards.length / plan.columns[i])));
    const step = Math.min(card * 0.27, tallest > 1 ? (room - plan.high) / (tallest - 1) : card);
    const spare = groups.length > 1 ? Math.min((width - plan.total) / (groups.length - 1), card * 0.3) : 0;
    const places = new Map(), labels = [];
    let x = 0;
    groups.forEach((group, index) => {
      const columns = plan.columns[index], each = Math.ceil(group.cards.length / columns);
      group.cards.forEach((item, i) => {
        const column = Math.floor(i / each), inColumn = Math.min(each, group.cards.length - column * each);
        const row = i - column * each;
        places.set(item.card_id, { x: x + column * (card + plan.inner), y: room - plan.high - (inColumn - 1 - row) * step, column: `${index}:${column}`, row });
      });
      const wide = columns * card + (columns - 1) * plan.inner;
      labels.push({ key: group.key, count: group.count, x, y: room, width: wide });
      x += wide + plan.outer + spare;
    });
    return { card, height: room, places, labels };
  }
  // Lying rows for narrow windows: the same picture turned by 90 degrees, the bars grow to the right.
  function layoutLying(groups, width, { card = 82, label = 30 } = {}) {
    const high = card * CARD_RATIO, places = new Map(), labels = [];
    const most = Math.max(1, Math.floor((width - card) / (card * 0.2)) + 1);
    const longest = Math.max(1, ...groups.map((group) => Math.min(most, Math.ceil(group.cards.length / Math.ceil(group.cards.length / most || 1)))));
    const step = Math.min(card * 0.5, longest > 1 ? (width - card) / (longest - 1) : card);
    let y = 0;
    groups.forEach((group, index) => {
      const rows = Math.max(1, Math.ceil(group.cards.length / most)), each = Math.ceil(group.cards.length / rows) || 1;
      labels.push({ key: group.key, count: group.count, x: 0, y, width });
      y += label;
      group.cards.forEach((item, i) => {
        const row = Math.floor(i / each);
        places.set(item.card_id, { x: (i - row * each) * step, y: y + row * (high * 0.62), column: `${index}:${row}`, row: i - row * each });
      });
      y += (group.cards.length ? high + (rows - 1) * high * 0.62 : 6) + 14;
    });
    return { card, height: y, places, labels };
  }
  // What the draft changes against the saved revision, in copies per card.
  function changes(working, saved) {
    const count = (list) => {
      const map = new Map();
      for (const entry of list) map.set(entry.card_id, (map.get(entry.card_id) || 0) + entry.quantity);
      return map;
    };
    const now = count(working), before = count(saved), added = new Map(), removed = new Map();
    for (const [id, n] of now) if (n > (before.get(id) || 0)) added.set(id, n - (before.get(id) || 0));
    for (const [id, n] of before) if (n > (now.get(id) || 0)) removed.set(id, n - (now.get(id) || 0));
    return { added, removed };
  }
  const sameList = (a, b) => { const { added, removed } = changes(a, b); return !added.size && !removed.size; };
  // A list with one card's copies changed by delta; a card without copies leaves the list.
  function withDelta(cards, id, delta) {
    if (!cards.some((entry) => entry.card_id === id && entry.zone !== "commander")) return delta < 0 ? cards : [...cards, { card_id: id, quantity: delta, zone: "main" }];
    return cards.map((entry) => (entry.card_id === id && entry.zone !== "commander" ? { ...entry, quantity: entry.quantity + delta } : entry)).filter((entry) => entry.quantity > 0);
  }
  const pure = { sameList, withDelta, stackKey, stacks, layoutStanding, layoutLying, changes };
  if (typeof document === "undefined" || !document.getElementById("mat-cards")) return pure;

  // ---------- page ----------
  const $ = (id) => document.getElementById(id);
  const { el, num, toast, fail, recall, remember, workspaceText: t } = StudioUI;
  const errorText = (error) => (StudioUI.workspaceEnglish() ? StudioUI.englishError(error) : StudioUI.germanError(error));
  const COMMANDER = StudioCommander.current;
  const DECK_KEY = `studio.builder.${COMMANDER}.deck`, BRANCH_KEY = `studio.builder.${COMMANDER}.branch`;
  const MODE_KEY = "studio.table.arrange";
  const MODES = [["curve", t("Mana curve", "Manakurve")], ["type", t("Card type", "Kartentyp")], ["role", t("Role", "Rolle")], ["color", t("Color", "Farbe")]];
  const TYPE_NAMES = {
    Creature: t("Creatures", "Kreaturen"), Planeswalker: "Planeswalker", Instant: t("Instants", "Spontanzauber"), Sorcery: t("Sorceries", "Hexereien"),
    Artifact: t("Artifacts", "Artefakte"), Enchantment: t("Enchantments", "Verzauberungen"), Battle: t("Battles", "Schlachten"), Land: t("Lands", "Länder"), Other: t("Other", "Andere"),
  };
  const ROLE_STACK_NAMES = {
    ramp: "Ramp", draw: t("Card draw", "Karten ziehen"), interaction: t("Interaction", "Interaktion"), wipe: t("Mass removal", "Massenentfernung"), tutor: t("Tutors", "Tutoren"),
    blink: t("Blink and return", "Blink und Rückholen"), protection: t("Protection", "Schutz"), other: t("Other roles", "Andere Rollen"), none: t("No role data", "Ohne Rollenangabe"), land: t("Lands", "Länder"),
  };
  const COLOR_NAMES = { W: t("White", "Weiß"), U: t("Blue", "Blau"), B: t("Black", "Schwarz"), R: t("Red", "Rot"), G: t("Green", "Grün"), multi: t("Multicolor", "Mehrfarbig"), none: t("Colorless", "Farblos"), land: t("Lands", "Länder") };
  const state = { decks: [], deck: null, branch: "", spread: null, mode: "curve", picked: null, nodes: new Map(), undo: [], busy: Promise.resolve(), drag: null, search: 0, hand: null, plan: null, loads: 0 };
  const narrow = () => window.matchMedia("(max-width:900px)").matches;
  const route = (tail = "") => `/api/decks/${encodeURIComponent(state.deck.deck_id)}/branches/${encodeURIComponent(state.branch)}/${tail}`;
  const cardById = (id) => state.spread && [...state.spread.cards, ...state.spread.taken_off].find((card) => card.card_id === id);
  const germanPage = () => document.documentElement.lang === "de";
  const shownName = (card) => (germanPage() && card.german_name ? card.german_name : card.name);

  // ---------- one card as a picture, with its printed facts underneath while the picture loads ----------
  function face(card, { eager = false } = {}) {
    const box = el("span", { class: `face ci-${card.colors.length > 1 ? "M" : card.colors || "C"}` },
      el("span", { class: "face-name" }, shownName(card)), el("span", { class: "face-type" }, card.type_line || ""));
    if (card.image) {
      const image = el("img", { alt: "", referrerpolicy: "no-referrer", decoding: "async", loading: eager ? "eager" : "lazy", src: card.image });
      image.addEventListener("error", () => image.remove());
      box.append(image);
    }
    return box;
  }
  function describe(card) {
    const value = card.type === "Land" || card.mana_value === null ? "" : t(`, mana value ${num(card.mana_value)}`, `, Manawert ${num(card.mana_value)}`);
    return `${shownName(card)}, ${card.type_line || ""}${value}${card.quantity > 1 ? `, ${card.quantity}×` : ""}`;
  }

  // ---------- the mat ----------
  function labelFor(key) {
    if (state.mode === "curve") {
      if (key === "land") return { big: "", text: t("Lands", "Länder") };
      if (key === "unknown") return { big: "?", text: t("unknown", "unbekannt") };
      return { big: key === "7" ? "7+" : key, text: "Mana" };
    }
    return { big: "", text: (state.mode === "type" ? TYPE_NAMES : state.mode === "color" ? COLOR_NAMES : ROLE_STACK_NAMES)[key] || key };
  }
  function place(node, x, y) { node.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px)`; }
  function matHeight() {
    const mat = $("mat"), below = 62;
    return Math.max(330, $("table-main").getBoundingClientRect().bottom - mat.getBoundingClientRect().top - below - 14);
  }
  function lay({ from = null, stagger = false } = {}) {
    if (!state.spread) return;
    const mat = $("mat"), groups = stacks(state.spread.cards, state.mode), standing = narrow() ? null : layoutStanding(groups, mat.clientWidth, matHeight()), lying = !standing;
    mat.classList.toggle("lying", lying);
    const plan = standing || layoutLying(groups, mat.clientWidth);
    state.plan = plan; state.lying = lying;
    mat.style.setProperty("--card", `${plan.card}px`);
    mat.style.height = `${Math.ceil(plan.height + (lying ? 0 : 62))}px`;
    const { added } = changes(state.spread.working, state.spread.saved);
    const keep = new Set(), order = groups.flatMap((group) => group.cards), holder = $("mat-cards"), fresh = [];
    order.forEach((card, index) => {
      keep.add(card.card_id);
      let node = state.nodes.get(card.card_id);
      if (!node) {
        node = el("button", { type: "button", class: "mcard", tabindex: "-1" }, face(card, { eager: true }), el("span", { class: "copies", hidden: true }));
        node.dataset.id = card.card_id;
        state.nodes.set(card.card_id, node);
        const start = from || { x: mat.clientWidth - plan.card, y: -220 };
        node.classList.add("landing");
        place(node, start.x, start.y);
        fresh.push(node);
      }
      node.setAttribute("aria-label", describe(card) + (added.has(card.card_id) ? t(", new in the draft", ", neu im Entwurf") : ""));
      node.classList.toggle("added", added.has(card.card_id));
      node.classList.remove("leaving");
      const copies = node.querySelector(".copies");
      copies.hidden = card.quantity < 2; copies.textContent = `${card.quantity}×`;
      node.style.zIndex = String(index + 1);
      node.style.transitionDelay = stagger ? `${Math.min(index * 7, 480)}ms` : "0ms";
    });
    for (const [id, node] of state.nodes) if (!keep.has(id)) { node.remove(); state.nodes.delete(id); }
    // the document order follows the stacks, so reading order and arrow keys agree
    let previous = null;
    for (const card of order) {
      const node = state.nodes.get(card.card_id);
      if (previous ? previous.nextSibling !== node : holder.firstChild !== node) holder.insertBefore(node, previous ? previous.nextSibling : holder.firstChild);
      previous = node;
    }
    if (fresh.length) holder.getBoundingClientRect(); // start positions are painted before the cards move
    for (const card of order) {
      const node = state.nodes.get(card.card_id), spot = plan.places.get(card.card_id);
      if (spot) place(node, spot.x, spot.y);
      node.classList.remove("landing");
    }
    const current = state.nodes.get(state.picked) || holder.firstElementChild;
    for (const node of state.nodes.values()) node.tabIndex = node === current ? 0 : -1;
    drawLabels(plan);
  }
  function drawLabels(plan) {
    $("mat-labels").replaceChildren(...plan.labels.map((label) => {
      const { big, text } = labelFor(label.key), cardsWord = label.count === 1 ? t("card", "Karte") : t("cards", "Karten");
      const canAdd = state.mode === "curve" && label.key !== "unknown" || state.mode === "type";
      const node = el("div", { class: "stack-label" },
        el("span", { class: "stack-name" }, big ? el("b", {}, big) : null, big ? (plan.card < 96 ? null : ` ${text}`) : el("b", { class: "word" }, text)),
        el("span", { class: "stack-count" }, `${num(label.count)} ${cardsWord}`),
        canAdd ? el("button", { type: "button", class: "stack-add", title: t("Add a matching card", "Passende Karte dazulegen"), "aria-label": t(`Add a card: ${big || text} ${big ? text : ""}`, `Karte dazulegen: ${big || text} ${big ? text : ""}`), onclick: () => openDrawer(label.key) }, "+") : null);
      place(node, label.x, label.y);
      node.style.width = `${Math.round(label.width)}px`;
      return node;
    }));
  }

  // ---------- the lens: one card large, with what can be done with it ----------
  function look(card, { pinned = false } = {}) {
    const box = $("lens-card");
    // the buttons are rebuilt below: the focus goes on at the same action of the same card, never at another one
    const held = box.contains(document.activeElement) ? document.activeElement.dataset : null;
    if (!card) { box.replaceChildren(); return; }
    const entry = state.spread.cards.find((item) => item.card_id === card.card_id);
    const commander = entry && entry.zone === "commander";
    const inDeck = entry ? entry.quantity : 0;
    const other = germanPage() && card.german_name ? card.name : card.german_name;
    const many = entry && !commander && (card.basic || inDeck > 1);
    box.replaceChildren(
      el("div", { class: "lens-face" }, face(card, { eager: true })),
      el("h3", {}, shownName(card)),
      ...(other ? [el("p", { class: "lens-other", lang: germanPage() ? "en" : "de" }, other)] : []),
      el("p", { class: "lens-type" }, card.type_line || t("Type unknown", "Typ unbekannt")),
      el("div", { class: "lens-actions" },
        commander ? el("span", { class: "muted" }, t("Your commander", "Dein Commander")) : null,
        entry && !commander ? el("button", { type: "button", "data-act": "off", "data-card": card.card_id, onclick: () => take(card.card_id) }, many ? t(`Take one off (${inDeck})`, `Eine wegnehmen (${inDeck})`) : t("Take off the table", "Vom Tisch nehmen")) : null,
        many && card.basic ? el("button", { type: "button", "data-act": "add", "data-card": card.card_id, onclick: () => add(card) }, t("Add one", "Eine dazulegen")) : null,
        !entry ? el("button", { type: "button", class: "primary", "data-act": "back", "data-card": card.card_id, onclick: () => putBack(card.card_id) }, t("Put back", "Zurücklegen")) : null),
    );
    if (held) ([...box.querySelectorAll("button")].find((button) => button.dataset.card === held.card && button.dataset.act === held.act) || state.nodes.get(state.picked) || $("mat")).focus({ preventScroll: true });
    if (pinned) $("lens").classList.add("open");
  }
  function lookDefault() {
    if (!state.spread) return;
    look(cardById(state.picked) || state.spread.cards.find((card) => card.zone === "commander") || state.spread.cards[0]);
  }
  function pick(id, { open = false } = {}) {
    const before = state.nodes.get(state.picked);
    if (before) { before.classList.remove("picked"); before.tabIndex = -1; before.removeAttribute("aria-current"); }
    for (const node of $("mat-cards").querySelectorAll('[tabindex="0"]')) node.tabIndex = -1;
    state.picked = id;
    const node = state.nodes.get(id);
    if (node) { node.classList.add("picked"); node.tabIndex = 0; node.setAttribute("aria-current", "true"); }
    look(cardById(id), { pinned: open });
  }
  function drawBeside() {
    const gone = changes(state.spread.working, state.spread.saved).removed;
    const cards = [...gone.keys()].map(cardById).filter(Boolean);
    $("beside").hidden = !cards.length;
    $("beside-title").textContent = t(`Taken off (${num([...gone.values()].reduce((a, b) => a + b, 0))})`, `Vom Tisch genommen (${num([...gone.values()].reduce((a, b) => a + b, 0))})`);
    $("beside-cards").replaceChildren(...cards.map((card) => el("button", { type: "button", class: "mini", title: t(`Put ${shownName(card)} back`, `${shownName(card)} zurücklegen`), "aria-label": t(`Put ${shownName(card)} back`, `${shownName(card)} zurücklegen`), onclick: () => putBack(card.card_id), onmouseenter: () => look(card), onmouseleave: lookDefault }, face(card, { eager: true }))));
  }

  // ---------- header ----------
  function drawHead() {
    const { spread } = state, shape = spread.shape, dirty = spread.draft_updated_at !== null;
    const commander = spread.cards.find((card) => card.zone === "commander");
    const [name, ...rest] = (commander ? commander.name : COMMANDER).split(", ");
    $("commander-title").textContent = name;
    $("commander-epithet").textContent = rest.join(", ");
    const art = $("backdrop-art"), source = commander && commander.art;
    if (source && art.getAttribute("src") !== source) { art.onload = () => { art.hidden = false; }; art.onerror = () => { art.hidden = true; }; art.src = source; }
    const mean = shape.mana_value === null ? t("average mana value unknown", "Ø Manawert unbekannt") : t(`average mana value ${StudioUI.numFlex(shape.mana_value, 2)}`, `Ø Manawert ${StudioUI.numFlex(shape.mana_value, 2)}`);
    const open = spread.issues.length;
    $("deck-line").replaceChildren(
      el("b", { class: shape.cards === 100 ? "" : "off" }, `${num(shape.cards)} / 100`), ` ${t("cards", "Karten")} · ${num(shape.lands)} ${t("lands", "Länder")} · ${num(shape.creatures)} ${t("creatures", "Kreaturen")} · ${mean}`,
      ...(spread.unresolved ? [` · ${t(`${num(spread.unresolved)} cards of the list are unknown here and not shown`, `${num(spread.unresolved)} Karten der Liste sind hier unbekannt und liegen nicht aus`)}`] : []),
      ...(open ? [" · ", el("a", { href: "index.html" }, open === 1 ? t("1 check open", "1 Prüfhinweis offen") : t(`${open} checks open`, `${open} Prüfhinweise offen`))] : []));
    const { added, removed } = changes(spread.working, spread.saved), total = (map) => [...map.values()].reduce((a, b) => a + b, 0);
    $("save-state").textContent = !dirty ? t("Saved", "Gespeichert") : t(`Draft: ${total(added)} added, ${total(removed)} taken off`, `Entwurf: ${total(added)} dazu, ${total(removed)} weg`);
    $("save-state").classList.toggle("dirty", dirty);
    $("save").hidden = $("discard").hidden = !dirty;
    $("undo").hidden = !state.undo.length;
    $("to-play").href = `spielen.html?revision=${encodeURIComponent(spread.revision_id)}`;
    $("to-play").textContent = dirty ? t("Play the saved revision", "Gespeicherten Stand spielen") : t("Play a game", "Partie spielen");
  }
  function draw(options) {
    drawHead(); lay(options); drawBeside(); lookDefault();
  }

  // ---------- changes: one after the other, each through the builder's own routes ----------
  function snapshot() { return { working: state.spread.working, base: state.spread.draft_base_revision_id || state.spread.revision_id, draft: state.spread.draft_updated_at !== null }; }
  const sameState = (a, b) => a.draft_updated_at === b.draft_updated_at && a.revision_id === b.revision_id;
  // Undo writes a whole earlier list back. It is only safe while every change since then came from this
  // page: as soon as another window changed the variant, the remembered lists are dropped.
  async function reload(options = {}) {
    const turn = ++state.loads, spread = await StudioUI.api(route("spread"));
    if (turn !== state.loads) return;
    if (state.spread && !options.own && !sameState(spread, state.spread)) state.undo = [];
    state.spread = spread;
    draw(options);
    if (!$("drawer").hidden) search();
  }
  // strict: undo, save and discard act on the whole list, so they only run on what this window shows.
  // expect(before): the list the change should lead to; anything else in it came from another window.
  function change(work, options = {}) {
    state.busy = state.busy.then(async () => {
      if (!state.spread) return;
      try {
        const fresh = await StudioUI.api(route("spread"));
        if (!sameState(fresh, state.spread)) {
          state.undo = [];
          state.spread = fresh;
          if (options.strict) {
            draw();
            toast(t("This deck was changed in another window. This is the current list; nothing was overwritten.", "Dieses Deck wurde in einem anderen Fenster geändert. Hier liegt jetzt der aktuelle Stand, nichts wurde überschrieben."));
            return;
          }
        }
        const before = snapshot(), expected = options.expect && options.expect(before);
        const done = await work(before);
        if (options.undoable !== false && done !== false) { state.undo.push(before); if (state.undo.length > 40) state.undo.shift(); }
        await reload({ ...options, own: true });
        if (expected && !sameList(state.spread.working, expected)) { state.undo = []; drawHead(); }
        if (done) toast(done);
      } catch (error) {
        fail(errorText(error));
        await reload().catch(() => {});
      }
    });
    return state.busy;
  }
  const putList = (cards, base) => StudioUI.api(route("draft"), "PUT", { cards, base_revision_id: base, expected_updated_at: state.spread.draft_updated_at, expected_base_revision_id: state.spread.draft_updated_at === null ? state.spread.revision_id : null, check_conflict: true });
  function take(id) {
    const card = cardById(id), node = state.nodes.get(id);
    if (!card || card.zone === "commander" || (node && node.classList.contains("leaving"))) return Promise.resolve();
    if (node && card.quantity === 1) {
      const next = node.nextElementSibling || node.previousElementSibling;
      node.classList.add("leaving");
      // the card or its button had the focus and disappears: go on at the neighbour
      if ((document.activeElement === node || $("lens-card").contains(document.activeElement)) && next) next.focus({ preventScroll: true });
      if (state.picked === id) state.picked = null;
    }
    if (narrow()) $("lens").classList.remove("open");
    return change(async (before) => {
      // a planned card outside the collection is unknown to the one-card route
      if (id.startsWith("scryfall:")) await putList(withDelta(before.working, id, -1), before.base);
      else await StudioUI.api(route("draft/card"), "POST", { card_id: id, delta: -1 });
    }, { expect: (before) => withDelta(before.working, id, -1) });
  }
  function add(card, from = null) {
    return change(async () => { await StudioUI.api(route("draft/card"), "POST", { card_id: card.card_id, delta: 1 }); state.picked = card.card_id; return t(`${shownName(card)} is on the table`, `${shownName(card)} liegt auf dem Tisch`); }, { from, expect: (before) => withDelta(before.working, card.card_id, 1) });
  }
  // A card of the saved revision goes back exactly as it was, also when no free copy is counted for it.
  function putBack(id) {
    if (narrow()) $("lens").classList.remove("open");
    const list = (before) => {
      const saved = state.spread.saved.find((entry) => entry.card_id === id);
      return saved && [...before.working.filter((entry) => !(entry.card_id === id && entry.zone === saved.zone)), saved];
    };
    // false: another window saved a revision without this card, so there is nothing to put back
    return change(async (before) => { const cards = list(before); if (!cards) return false; await putList(cards, before.base); }, { expect: list });
  }
  function undo() {
    if (!state.undo.length) return;
    change(async () => {
      const last = state.undo[state.undo.length - 1];
      if (!last) return;
      if (last.draft) await putList(last.working, last.base);
      else if (state.spread.draft_updated_at !== null) await StudioUI.api(`${route("draft")}?expected_updated_at=${encodeURIComponent(state.spread.draft_updated_at)}`, "DELETE");
      state.undo.pop();
    }, { undoable: false, strict: true, expect: (before) => (state.undo.length ? state.undo[state.undo.length - 1].working : before.working) });
  }
  function discard() {
    change(async () => {
      await StudioUI.api(`${route("draft")}?expected_updated_at=${encodeURIComponent(state.spread.draft_updated_at)}`, "DELETE");
      return t("Draft discarded. Undo brings it back.", "Entwurf verworfen. „Rückgängig“ holt ihn zurück.");
    }, { strict: true, expect: () => state.spread.saved });
  }
  function save() {
    change(async (before) => {
      const { added, removed } = changes(before.working, state.spread.saved), total = (map) => [...map.values()].reduce((a, b) => a + b, 0);
      await StudioUI.api(`/api/decks/${encodeURIComponent(state.deck.deck_id)}/revisions`, "POST", {
        cards: before.working, branch: state.branch, note: t(`Table: +${total(added)} / −${total(removed)}`, `Tisch: +${total(added)} / −${total(removed)}`),
        parent_revision_id: state.spread.revision_id, expected_parent: before.base, expected_draft_updated_at: state.spread.draft_updated_at,
      });
      state.undo = [];
      return t("Saved as a new revision.", "Als neuer Stand gespeichert.");
    }, { undoable: false, strict: true });
  }

  // ---------- the collection drawer ----------
  function openDrawer(key = null) {
    if (key !== null) {
      $("drawer-q").value = "";
      $("drawer-type").value = state.mode === "type" ? key : key === "land" ? "Land" : "";
      $("drawer-mv").value = state.mode === "curve" && key !== "land" ? key : "";
    }
    if (narrow()) $("lens").classList.remove("open");
    $("drawer").hidden = false;
    $("add-open").setAttribute("aria-expanded", "true");
    $("drawer-q").focus();
    search();
  }
  function closeDrawer() {
    if ($("drawer").hidden) return;
    $("drawer").hidden = true;
    $("add-open").setAttribute("aria-expanded", "false");
    $("add-open").focus();
  }
  async function search() {
    if (!state.spread) return;
    const turn = ++state.search, query = new URLSearchParams({ q: $("drawer-q").value.trim(), limit: "60" });
    if ($("drawer-type").value) query.set("group", $("drawer-type").value);
    if ($("drawer-mv").value) query.set("mana_value", $("drawer-mv").value);
    let answer;
    try { answer = await StudioUI.api(route(`spread/candidates?${query}`)); } catch (error) { if (turn === state.search) $("drawer-count").textContent = errorText(error); return; }
    if (turn !== state.search) return;
    const shown = answer.cards.length;
    $("drawer-count").textContent = answer.matches === 0
      ? t(`No free card matches. ${num(answer.pool)} are available without the filter.`, `Keine freie Karte passt. Ohne Filter sind ${num(answer.pool)} verfügbar.`)
      : t(`${num(answer.matches)} of ${num(answer.pool)} free cards${shown < answer.matches ? `, first ${shown} by name` : ", by name"}`, `${num(answer.matches)} von ${num(answer.pool)} freien Karten${shown < answer.matches ? `, die ersten ${shown} nach Name` : ", nach Name"}`);
    $("drawer-cards").replaceChildren(...answer.cards.map((card) => {
      const node = el("button", { type: "button", class: "found", "aria-label": t(`Add ${describe(card)}`, `${describe(card)} dazulegen`), title: `${shownName(card)} · ${card.type_line || ""}` }, face(card), el("span", { class: "found-name" }, shownName(card)));
      node.addEventListener("click", () => {
        if (state.drag && state.drag.moved) return;
        const spot = node.getBoundingClientRect(), mat = $("mat").getBoundingClientRect();
        node.disabled = true;
        add(card, { x: spot.left - mat.left, y: spot.top - mat.top });
      });
      node.addEventListener("pointerdown", (event) => startDrag(event, card, "drawer"));
      return node;
    }));
  }

  // ---------- dragging with mouse or pen; touch uses the buttons of the card sheet ----------
  function startDrag(event, card, origin) {
    if (event.button !== 0 || event.pointerType === "touch") return;
    state.drag = { card, origin, x: event.clientX, y: event.clientY, moved: false, ghost: null, over: false };
  }
  const inside = (id, event) => { const box = $(id).getBoundingClientRect(); return event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom; };
  function moveDrag(event) {
    const drag = state.drag;
    if (!drag || drag.done) return;
    if (!drag.moved) {
      if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 7) return;
      drag.moved = true;
      drag.ghost = el("div", { id: "ghost", "aria-hidden": "true" }, face(drag.card, { eager: true }));
      document.body.append(drag.ghost);
      document.body.classList.add(drag.origin === "mat" ? "dragging-off" : "dragging-on");
    }
    event.preventDefault();
    drag.over = drag.origin === "mat" ? !inside("mat", event) : inside("mat", event) && !inside("drawer", event);
    drag.ghost.classList.toggle("over", drag.over);
    drag.ghost.style.transform = `translate(${event.clientX - 60}px,${event.clientY - 40}px)`;
  }
  function endDrag(event, dropped = true) {
    const drag = state.drag;
    if (!drag) return;
    document.body.classList.remove("dragging-off", "dragging-on");
    if (drag.ghost) drag.ghost.remove();
    drag.done = true;
    if (dropped && drag.moved && drag.over) {
      const mat = $("mat").getBoundingClientRect();
      if (drag.origin === "mat") take(drag.card.card_id);
      else add(drag.card, { x: event.clientX - mat.left - 60, y: event.clientY - mat.top - 40 });
    }
    setTimeout(() => { if (state.drag === drag) state.drag = null; }, 0); // after the click that ends the drag
  }

  // ---------- opening hand ----------
  function newSeed() { return crypto.getRandomValues(new Uint32Array(1))[0] % 2000000000; }
  async function dealHand(next) {
    const hand = { seed: newSeed(), mulligans: 0, draws: 0, bottom: [], ...next };
    state.hand = hand;
    let answer;
    try { answer = await StudioUI.api("/api/sample-hand", "POST", { cards: state.spread.working, seed: hand.seed, mulligans: hand.mulligans, draw_steps: hand.draws, bottom_indices: hand.bottom }); } catch (error) { fail(errorText(error)); return; }
    if (state.hand !== hand) return;
    const need = answer.bottom_required - answer.bottom_indices.length, lands = answer.summary.lands_in_kept, kept = answer.summary.kept_cards;
    $("hand-line").textContent = need > 0
      ? t(`Mulligan ${hand.mulligans}: choose ${need} more ${need === 1 ? "card" : "cards"} for the bottom.`, `Mulligan ${hand.mulligans}: Wähle noch ${need} ${need === 1 ? "Karte" : "Karten"} für unten.`)
      : t(`${lands} of ${kept} cards are lands. ${answer.summary.castable_nonlands_in_kept} of ${answer.summary.nonlands_in_kept} spells can be paid with these lands alone.${answer.summary.unknown_nonlands_in_kept ? ` Unknown: ${answer.summary.unknown_nonlands_in_kept}.` : ""}`, `${lands} von ${kept} Karten sind Länder. ${answer.summary.castable_nonlands_in_kept} von ${answer.summary.nonlands_in_kept} Zaubern sind allein mit diesen Ländern bezahlbar.${answer.summary.unknown_nonlands_in_kept ? ` Unbekannt: ${answer.summary.unknown_nonlands_in_kept}.` : ""}`);
    const all = [...answer.hand, ...answer.extra_draws], middle = (all.length - 1) / 2, animate = !next || !next.keep;
    $("hand-cards").replaceChildren(...all.map((item, index) => {
      const card = cardById(item.card_id) || { ...item, colors: "", image: null };
      const drawn = item.index === undefined, choose = !drawn && answer.bottom_required > 0;
      const node = el(choose ? "button" : "div", { class: `hcard${item.bottomed ? " bottomed" : ""}${drawn ? " drawn" : ""}${animate || (drawn && index === all.length - 1) ? " dealt" : ""}` }, face(card, { eager: true }), item.bottomed ? el("span", { class: "hand-tag" }, t("bottom", "nach unten")) : null);
      node.style.setProperty("--off", String(index - middle));
      node.style.setProperty("--i", String(animate ? index : 0));
      if (choose) {
        node.type = "button";
        node.setAttribute("aria-pressed", String(Boolean(item.bottomed)));
        node.setAttribute("aria-label", t(`${shownName(card)}: put on the bottom`, `${shownName(card)}: nach unten legen`));
        node.disabled = !item.bottomed && need <= 0;
        node.addEventListener("click", () => dealHand({ ...hand, keep: true, bottom: item.bottomed ? hand.bottom.filter((i) => i !== item.index) : [...hand.bottom, item.index] }));
      } else { node.setAttribute("role", "img"); node.setAttribute("aria-label", shownName(card)); }
      return node;
    }));
    $("hand-cards").style.setProperty("--n", String(all.length));
    $("hand-mulligan").disabled = hand.mulligans >= 7;
    $("hand-draw").disabled = hand.draws >= 10 || need > 0;
    $("hand-note").textContent = t(`Random sample from your list, not a simulated game. Seed ${hand.seed}. The first mulligan is free.`, `Zufällige Beispielhand aus deiner Liste, keine simulierte Partie. Seed ${hand.seed}. Der erste Mulligan ist frei.`);
    if (!$("hand").open) $("hand").showModal();
  }

  // ---------- keyboard on the mat ----------
  function step(event) {
    const node = event.target.closest(".mcard");
    if (!node || !state.plan) return;
    const id = node.dataset.id, here = state.plan.places.get(id);
    if (event.key === "Delete" || event.key === "Backspace") { event.preventDefault(); take(id); return; }
    const along = state.lying ? { ArrowLeft: -1, ArrowRight: 1 } : { ArrowUp: -1, ArrowDown: 1 };
    const across = state.lying ? { ArrowUp: -1, ArrowDown: 1 } : { ArrowLeft: -1, ArrowRight: 1 };
    if (!(event.key in along) && !(event.key in across) || !here) return;
    event.preventDefault();
    const columns = new Map();
    for (const [key, spot] of state.plan.places) { if (!columns.has(spot.column)) columns.set(spot.column, []); columns.get(spot.column).push([key, spot]); }
    let target = null;
    if (event.key in along) target = columns.get(here.column)[here.row + along[event.key]];
    else {
      const keys = [...columns.keys()], column = columns.get(keys[keys.indexOf(here.column) + across[event.key]]);
      const near = (spot) => Math.abs(state.lying ? spot.x - here.x : spot.y - here.y);
      if (column) target = column.reduce((best, item) => (near(item[1]) < near(best[1]) ? item : best));
    }
    if (target) { pick(target[0]); state.nodes.get(target[0]).focus({ preventScroll: false }); }
  }

  // ---------- deck choice and start ----------
  function showState(...parts) { $("mat-state").replaceChildren(...parts); $("table-main").classList.toggle("no-deck", parts.length > 0 && !state.spread); }
  function fillBranches() {
    $("branch-select").replaceChildren(...state.deck.branches.map((branch) => el("option", { value: branch.branch }, branch.branch)));
    $("branch-select").value = state.branch;
    $("branch-select").closest("label").hidden = state.deck.branches.length < 2;
  }
  async function openDeck(deckId, branch) {
    await state.busy;
    state.deck = state.decks.find((deck) => deck.deck_id === deckId) || state.decks[0];
    state.branch = (state.deck.branches.find((item) => item.branch === branch) || state.deck.branches.find((item) => item.branch === "main") || state.deck.branches[0]).branch;
    remember(DECK_KEY, state.deck.deck_id); remember(BRANCH_KEY, state.branch);
    $("deck-select").value = state.deck.deck_id;
    fillBranches();
    state.undo = []; state.picked = null; state.spread = null; state.nodes.clear();
    $("mat-cards").replaceChildren();
    showState(StudioUI.loading(t("Laying out your deck …", "Dein Deck wird ausgelegt …")));
    try { await reload({ stagger: true }); showState(); } catch (error) {
      showState(el("div", { class: "empty" }, el("b", {}, t("The deck could not be loaded", "Das Deck konnte nicht geladen werden")), el("p", {}, errorText(error)), el("button", { type: "button", onclick: () => openDeck(deckId, branch) }, t("Try again", "Erneut versuchen"))));
    }
  }
  function chooseMode(mode) {
    state.mode = MODES.some(([key]) => key === mode) ? mode : "curve";
    remember(MODE_KEY, state.mode);
    for (const button of $("arrange").children) { const on = button.dataset.mode === state.mode; button.classList.toggle("on", on); button.setAttribute("aria-pressed", String(on)); }
    lay({ stagger: true });
  }
  function wire() {
    $("arrange").replaceChildren(...MODES.map(([key, label]) => { const button = el("button", { type: "button", onclick: () => chooseMode(key) }, label); button.dataset.mode = key; return button; }));
    $("drawer-type").replaceChildren(el("option", { value: "" }, t("All card types", "Alle Kartentypen")), ...TYPE_ORDER.map((key) => el("option", { value: key }, TYPE_NAMES[key])));
    $("drawer-mv").replaceChildren(el("option", { value: "" }, t("Any mana value", "Jeder Manawert")), ...[0, 1, 2, 3, 4, 5, 6, 7].map((value) => el("option", { value: String(value) }, t(`Mana value ${value}${value === 7 ? "+" : ""}`, `Manawert ${value}${value === 7 ? "+" : ""}`))));
    const cards = $("mat-cards");
    cards.addEventListener("pointerover", (event) => { const node = event.target.closest(".mcard"); if (node && event.pointerType !== "touch" && !(state.drag && state.drag.moved)) look(cardById(node.dataset.id)); });
    cards.addEventListener("pointerleave", (event) => { if (event.pointerType !== "touch") lookDefault(); });
    cards.addEventListener("focusin", (event) => { const node = event.target.closest(".mcard"); if (node && node.matches(":focus-visible")) look(cardById(node.dataset.id)); });
    cards.addEventListener("click", (event) => { const node = event.target.closest(".mcard"); if (node && !(state.drag && state.drag.moved)) pick(node.dataset.id, { open: true }); });
    cards.addEventListener("pointerdown", (event) => { const node = event.target.closest(".mcard"); if (node) startDrag(event, cardById(node.dataset.id), "mat"); });
    cards.addEventListener("keydown", step);
    document.addEventListener("dragstart", (event) => event.preventDefault()); // the browser would drag the bare picture
    window.addEventListener("pointermove", moveDrag);
    window.addEventListener("pointerup", (event) => endDrag(event));
    window.addEventListener("pointercancel", (event) => endDrag(event, false));
    $("lens-close").addEventListener("click", () => $("lens").classList.remove("open"));
    $("add-open").addEventListener("click", () => ($("drawer").hidden ? openDrawer() : closeDrawer()));
    $("drawer-close").addEventListener("click", closeDrawer);
    let typing = 0;
    $("drawer-q").addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(search, 160); });
    for (const id of ["drawer-type", "drawer-mv"]) $(id).addEventListener("change", search);
    $("save").addEventListener("click", save); $("discard").addEventListener("click", discard); $("undo").addEventListener("click", undo);
    $("deal").addEventListener("click", () => { if (state.spread) dealHand(); });
    $("hand-new").addEventListener("click", () => dealHand());
    $("hand-mulligan").addEventListener("click", () => dealHand({ seed: state.hand.seed, mulligans: state.hand.mulligans + 1 }));
    $("hand-draw").addEventListener("click", () => dealHand({ ...state.hand, draws: state.hand.draws + 1, keep: true }));
    $("hand-close").addEventListener("click", () => $("hand").close());
    $("deck-select").addEventListener("change", () => openDeck($("deck-select").value, ""));
    $("branch-select").addEventListener("change", () => openDeck(state.deck.deck_id, $("branch-select").value));
    document.addEventListener("keydown", (event) => {
      if ($("hand").open) return;
      const typingNow = /^(INPUT|SELECT|TEXTAREA)$/.test(event.target.tagName);
      if (event.key === "Escape") { if (state.drag) endDrag(event, false); else if ($("lens").classList.contains("open") && narrow()) $("lens").classList.remove("open"); else closeDrawer(); }
      else if (event.key === "/" && !typingNow && state.spread) { event.preventDefault(); openDrawer(); }
      else if ((event.ctrlKey || event.metaKey) && !event.shiftKey && event.key.toLowerCase() === "z" && !typingNow) { event.preventDefault(); undo(); }
    });
    let frame = 0;
    new ResizeObserver(() => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => lay()); }).observe($("table-main"));
    // a change made in the builder or the tier list shows as soon as this window is looked at again
    document.addEventListener("visibilitychange", () => { if (!document.hidden && state.spread) state.busy = state.busy.then(() => reload()).catch(() => {}); });
  }
  async function start() {
    wire();
    chooseMode(recall(MODE_KEY, "curve"));
    StudioCommander.fill($("commander-select")).catch(() => {});
    $("commander-title").textContent = StudioCommander.shortName(COMMANDER);
    $("commander-epithet").textContent = COMMANDER.split(", ").slice(1).join(", ");
    showState(StudioUI.loading(t("Laying out your deck …", "Dein Deck wird ausgelegt …")));
    let decks;
    try { decks = await StudioUI.api("/api/decks"); } catch (error) {
      showState(el("div", { class: "empty" }, el("b", {}, t("The Studio did not answer", "Das Studio hat nicht geantwortet")), el("p", {}, errorText(error)), el("button", { type: "button", onclick: () => location.reload() }, t("Try again", "Erneut versuchen"))));
      return;
    }
    state.decks = decks.filter((deck) => deck.commanders.includes(COMMANDER) && deck.branches.length);
    if (!state.decks.length) {
      showState(el("div", { class: "empty" }, el("b", {}, t(`No deck for ${StudioCommander.shortName(COMMANDER)} yet`, `Noch kein Deck für ${StudioCommander.shortName(COMMANDER)}`)), el("p", {}, t("Create one or paste a deck list in the builder. It will lie here afterwards.", "Lege im Deckbau eines an oder füge eine Deckliste ein. Danach liegt es hier auf dem Tisch.")), el("a", { class: "button", href: "index.html" }, t("Open the builder", "Deckbau öffnen"))));
      return;
    }
    $("deck-select").replaceChildren(...state.decks.map((deck) => el("option", { value: deck.deck_id }, deck.name)));
    const asked = new URLSearchParams(location.search);
    await openDeck(asked.get("deck") || recall(DECK_KEY, ""), asked.get("branch") || recall(BRANCH_KEY, ""));
  }
  start();
  return pure;
})();
if (typeof module !== "undefined") module.exports = StudioTable;
