"use strict";
// The tier list: one S-F board per commander and table size, read from /api/ratings.
// The server decides value and tier; this page only filters, groups and shows them.

const TierBoard = (() => {
  const TIERS = ["S", "A", "B", "C", "D", "F"];
  const KINDS = ["Creature", "Planeswalker", "Instant", "Sorcery", "Artifact", "Enchantment", "Battle"];
  const front = (card) => card.type_line.split("//", 1)[0];

  function isKind(card, kind) {
    if (!kind) return true;
    if (kind === "Land") return card.land;
    return !card.land && front(card).includes(kind);
  }
  function isOwner(card, owner) {
    if (owner === "mine") return card.owned;
    if (owner === "free") return card.owned && card.free > 0;
    if (owner === "missing") return !card.owned;
    return true;
  }
  function filter(cards, { query = "", owner = "", kind = "", role = "" } = {}) {
    const term = query.trim().toLocaleLowerCase();
    return cards.filter((card) => isOwner(card, owner) && isKind(card, kind) &&
      (!role || card.role === role || card.second_role === role) &&
      (!term || [card.name, card.type_line, card.reason].some((text) => text.toLocaleLowerCase().includes(term))));
  }
  // Best first; at the same value the name decides, so the order never hides a second ranking.
  function group(cards) {
    const tiers = Object.fromEntries(TIERS.map((tier) => [tier, []]));
    for (const card of cards) if (card.tier) tiers[card.tier].push(card);
    for (const row of Object.values(tiers)) row.sort((a, b) => b.h - a.h || a.name.localeCompare(b.name, "en"));
    return tiers;
  }
  const unrated = (cards, status) => cards.filter((card) => card.status === status);
  // Without imported card data no card has a type, and the type filter would only hide cards.
  const hasTypes = (cards) => cards.some((card) => card.type_line);
  // Start with the own cards, but never with an empty board: a new studio has no collection yet.
  const firstOwner = (data) => (data.counts.owned_rated ? "mine" : "");
  return { TIERS, KINDS, filter, firstOwner, group, hasTypes, unrated };
})();
if (typeof module !== "undefined" && module.exports) module.exports = TierBoard;

if (typeof document !== "undefined") (() => {
  const { h, num } = StudioUI, text = StudioLocale.text;
  const $ = (id) => document.getElementById(id);
  const DECKS = { chulane: "Chulane, Teller of Tales", tam: "Tam, the Possibility" };
  const deck = Object.keys(DECKS).find((key) => DECKS[key] === StudioCommander.current) || "chulane";
  const PAGE = 48;
  const CONFIDENCE = { s: text("certain", "sicher"), m: text("medium", "mittel"), u: text("uncertain", "unsicher") };
  const ROLES_EN = {
    ramp: "Ramp", fixing: "Fixing", land: "Land", kartenvorteil: "Card advantage", suche: "Tutor", entfernung: "Removal",
    massenentfernung: "Board wipe", konter: "Counterspell", schutz: "Protection", bounce: "Return to hand", landfall: "Landfall",
    planeswalker: "Planeswalker", motor: "Engine", token: "Tokens", abschluss: "Finisher", rueckholung: "Recursion",
    stoerung: "Disruption", koerper: "Body without a job", sonstiges: "Other",
  };
  const KIND_DE = {
    Creature: "Kreaturen", Planeswalker: "Planeswalker", Instant: "Spontanzauber", Sorcery: "Hexereien",
    Artifact: "Artefakte", Enchantment: "Verzauberungen", Battle: "Schlachten",
  };
  let players = Number(StudioUI.recall("studio.tierlist.players", "6"));
  if (![4, 5, 6, 7, 8].includes(players)) players = 6;
  let data = null, chosen = null, ticket = 0;
  // D and F stay folded: they hold most cards and hardly any decision.
  const shown = { S: PAGE, A: PAGE, B: PAGE, C: PAGE, D: 0, F: 0 };
  const role = (key) => (key ? text((data && data.roles_en && data.roles_en[key]) || ROLES_EN[key] || key, (data && data.roles && data.roles[key]) || key) : "");
  const signed = (value) => (value > 0 ? `+${value}` : value < 0 ? `−${-value}` : "±0");
  const button = (label, onclick, props = {}) => h("button", { type: "button", onclick, ...props }, label);
  const rememberCommander = (name) => {
    try { localStorage.setItem("studio-commander", name); } catch (error) { /* private mode */ }
  };

  function options(select, entries) {
    const before = select.value;
    select.replaceChildren(...entries.map(([value, label]) => h("option", { value }, label)));
    if (entries.some(([value]) => value === before)) select.value = before;
  }
  function controls() {
    $("decks").replaceChildren(...Object.entries(DECKS).map(([key, name]) => h("a", {
      class: "chip",
      href: "bewertungen.html?commander=" + encodeURIComponent(name),
      "aria-current": key === deck ? "page" : null,
      onclick: () => rememberCommander(name),
    }, name.split(",")[0])));
    $("usage").href = "tierliste.html?commander=" + encodeURIComponent(DECKS[deck]);
    $("seats").replaceChildren(...[4, 5, 6, 7, 8].map((count) => button(
      `${count} ${text("players", "Spieler")}`,
      () => { players = count; StudioUI.remember("studio.tierlist.players", String(count)); void load(); },
      { "aria-pressed": String(count === players), "data-players": String(count) })));
  }
  function filterOptions() {
    options($("owner"), [
      ["mine", text("My collection", "Meine Sammlung")],
      ["free", text("My collection, available", "Meine Sammlung, frei")],
      ["missing", text("Not owned", "Nicht in der Sammlung")],
      ["", text("All cards", "Alle Karten")],
    ]);
    options($("kind"), [["", text("All types", "Alle Typen")], ["Land", text("Lands", "Länder")],
      ...TierBoard.KINDS.map((kind) => [kind, text(kind === "Sorcery" ? "Sorceries" : kind + "s", KIND_DE[kind])])]);
    $("kind").disabled = !TierBoard.hasTypes(data.cards);
    $("kind").title = $("kind").disabled ? text("Card types need imported card data", "Kartentypen brauchen importierte Kartendaten") : "";
    options($("role"), [["", text("All roles", "Alle Aufgaben")], ...Object.keys(data.roles).map((key) => [key, role(key)])]);
  }

  function picture(card, side = "image_front") {
    if (!card[side]) return h("span", { class: "noimage" }, card.name);
    const image = h("img", { src: card[side], alt: card.name, loading: "lazy", referrerPolicy: "no-referrer" });
    image.addEventListener("error", () => image.replaceWith(h("span", { class: "noimage" }, card.name)), { once: true });
    return image;
  }
  function tile(card) {
    const label = `${card.name}, ${card.tier} ${card.h}, ${role(card.role)}` + (card.owned ? text(", owned", ", in der Sammlung") : "");
    return button([
      picture(card),
      h("span", { class: "meta" }, h("b", {}, card.h), h("span", { class: "role" }, role(card.role)),
        card.confidence === "u" ? h("span", { class: "unsure", title: CONFIDENCE.u }, "?") : null,
        card.owned ? h("span", { class: "mine", title: text("In your collection", "In deiner Sammlung") }, "✓") : null),
    ], () => choose(card), { class: "tile", "data-id": card.oracle_id, "aria-label": label, "aria-pressed": String(chosen === card.oracle_id) });
  }
  function tierRow(tier, cards) {
    const visible = cards.slice(0, shown[tier]);
    const more = cards.length - visible.length;
    return h("section", { class: "tier", "data-tier": tier, "aria-label": `Tier ${tier}` },
      h("h2", {}, tier, h("small", {}, num(cards.length, 0))),
      h("div", { class: "tiles" }, visible.map(tile),
        more ? button(visible.length ? text(`${num(more, 0)} more`, `${num(more, 0)} weitere`) : text(`Show ${num(cards.length, 0)} cards`, `${num(cards.length, 0)} Karten zeigen`),
          () => { shown[tier] += PAGE; render(); }, { class: "more" }) : null,
        !cards.length ? h("span", { class: "muted" }, text("No card with these filters", "Keine Karte mit diesen Filtern")) : null));
  }
  function withoutValue(cards) {
    const sorted = data.by_task
      ? [
        text("Sorted out during task screening", "Bei der Sichtung nach Aufgaben aussortiert"),
        text("No role in this commander's plan found during screening; single good cards may still be among them. They have no value.", "Bei der Sichtung nach Aufgaben wurde keine passende Aufgabe im Plan dieses Commanders erkannt. Einzelne gute Karten können darunter sein. Sie haben keinen Wert."),
      ]
      : [
        text("Sorted out without a new reading", "Ohne neues Lesen aussortiert"),
        text("An older working value was at most 55, so these cards were not read again. Single good cards may be among them. They have no value.", "Ein älteres Arbeitsurteil lag bei höchstens 55 Punkten, deshalb wurden sie nicht neu gelesen. Einzelne gute Karten können darunter sein. Sie haben keinen Wert."),
      ];
    const rows = [
      ["sorted_out", sorted[0], sorted[1]],
      ["open", text("Not rated yet", "Noch nicht bewertet"),
        text("No reading by the current guide. That says nothing about how good a card is.", "Noch nicht nach dem heutigen Leitfaden gelesen. Das sagt nichts darüber, wie gut eine Karte ist.")],
    ];
    return rows.map(([status, title, why]) => {
      const found = TierBoard.unrated(cards, status);
      return found.length ? h("details", { class: "unrated", "data-status": status },
        h("summary", {}, `${title}: ${num(found.length, 0)}`), h("p", {}, why),
        h("p", { class: "muted" }, found.slice(0, 60).map((card) => card.name).join(" · ") + (found.length > 60 ? " …" : ""))) : null;
    });
  }
  function render() {
    const cards = TierBoard.filter(data.cards, { query: $("find").value, owner: $("owner").value, kind: $("kind").value, role: $("role").value });
    const tiers = TierBoard.group(cards);
    const rated = TierBoard.TIERS.reduce((sum, tier) => sum + tiers[tier].length, 0);
    $("count").textContent = text(`${num(rated, 0)} rated cards`, `${num(rated, 0)} bewertete Karten`);
    $("tiers").replaceChildren(...StudioUI.kids(...TierBoard.TIERS.map((tier) => tierRow(tier, tiers[tier])), ...withoutValue(cards)));
  }

  function usage(card) {
    const counts = Object.entries(card.usage).sort(([a], [b]) => a.localeCompare(b));
    if (!counts.length) return null;
    return h("p", { class: "muted" }, text("Usage in public decks (does not count): ", "Nutzung in öffentlichen Decks (zählt nicht mit): "),
      counts.map(([bracket, use]) => `${bracket} ${num(use.n, 0)}/${num(use.total, 0)}`).join(" · "));
  }
  function partsBox(card) {
    if (!Array.isArray(card.parts) || card.parts.length !== 5) return null;
    const labels = data.part_labels && data.part_labels[card.role];
    return h("div", { class: "parts" },
      h("h3", {}, text("Sub-marks (0–4)", "Teilnoten (0 bis 4)")),
      ...card.parts.map((mark, index) => {
        const label = labels && labels[index] ? text(labels[index].en, labels[index].de) : `T${index + 1}`;
        const formatted = num(mark, mark % 1 ? 1 : 0);
        return h("div", { class: "part-row" },
          h("span", { class: "part-label" }, label),
          h("meter", { class: "part-meter", min: "0", max: "4", value: String(mark), "aria-label": `${label}: ${formatted} / 4` }),
          h("span", { class: "part-val" }, `${formatted}/4`));
      }));
  }
  function choose(card) {
    chosen = card.oracle_id;
    for (const item of document.querySelectorAll(".tile")) item.setAttribute("aria-pressed", String(item.dataset.id === chosen));
    const owned = card.owned
      ? text(`In your collection, ${num(card.free, 0)} available`, `In deiner Sammlung, ${num(card.free, 0)} frei`)
      : text("Not in your collection", "Nicht in deiner Sammlung");
    const roleLine = role(card.role) + (card.second_role ? ` · ${text("Second role", "Zweitaufgabe")}: ${role(card.second_role)}` : "");
    const rankRow = card.role_rank && card.role_total
      ? [h("dt", {}, text("Rank in role", "Platz in Aufgabe")),
        h("dd", {}, text(`#${num(card.role_rank, 0)} of ${num(card.role_total, 0)} (${role(card.role)})`, `Platz ${num(card.role_rank, 0)} von ${num(card.role_total, 0)} (${role(card.role)})`))]
      : [];
    const targetCardId = card.card_id || (card.oracle_id ? `scryfall:${card.oracle_id}` : "");
    const addHref = card.owned && card.card_id
      ? `${$("usage").href}#inspect=${encodeURIComponent(card.card_id)}&oracle=${encodeURIComponent(card.oracle_id)}`
      : (targetCardId
        ? `index.html?commander=${encodeURIComponent(DECKS[deck])}&unowned=1&open=${encodeURIComponent(targetCardId)}${card.name ? `&open_name=${encodeURIComponent(card.name)}` : ""}`
        : null);
    const inspect = addHref
      ? h("a", {
        class: "button",
        href: addHref,
        onclick: () => rememberCommander(DECKS[deck]),
      }, text("Add to deck →", "Ins Deck →"))
      : null;
    $("detail").hidden = false;
    $("detail").replaceChildren(...StudioUI.kids(
      button("×", () => { $("detail").hidden = true; chosen = null; render(); }, { class: "ghost close", "aria-label": text("Close", "Schließen") }),
      h("div", { class: "faces" }, picture(card), card.image_back ? picture(card, "image_back") : null),
      h("h2", {}, card.name),
      h("p", { class: "muted" }, [card.mana_cost, card.type_line].filter(Boolean).join(" · ")),
      h("p", { class: "value" }, h("b", {}, `${card.tier} · ${card.h}`), ` ${text("at", "bei")} ${players} ${text("players", "Spielern")}`),
      h("p", { class: "muted" }, text("Model judgement, not a measured win rate.", "Modellurteil, keine gemessene Siegrate.")),
      h("p", {}, card.reason),
      h("dl", {},
        h("dt", {}, text("Role", "Aufgabe")), h("dd", {}, roleLine),
        ...rankRow,
        h("dt", {}, text("Certainty", "Sicherheit")), h("dd", {}, CONFIDENCE[card.confidence]),
        h("dt", {}, text("Table size", "Spielerzahl")), h("dd", {}, `4: ${signed(card.d4)} · 6: ${card.h6} · 8: ${signed(card.d8)}`),
        h("dt", {}, text("Collection", "Sammlung")), h("dd", {}, owned),
        h("dt", {}, text("Read on", "Gelesen am")), h("dd", {}, card.date)),
      partsBox(card),
      usage(card), inspect ? h("div", { class: "actions" }, inspect) : null));
    $("detail").focus({ preventScroll: true });
  }

  async function load() {
    const mine = ++ticket;
    controls();
    $("loading").textContent = text("Loading the tier list …", "Tierliste wird geladen …");
    try {
      const answer = await StudioUI.request(`/api/ratings/${deck}?players=${players}`);
      if (mine !== ticket) return;
      const first = data === null;
      data = answer;
      filterOptions();
      if (first) $("owner").value = TierBoard.firstOwner(data);
      $("loading").textContent = "";
      if ($("how-guide")) {
        $("how-guide").textContent = data.by_task && data.deck === "tam"
          ? text(
            "Every card with a value was read for Tam by the same task-based guide (five sub-marks from 0 to 4) and mapped to 0–100 at a six-player table. Cards from 35 points and all 319 Planeswalkers were read at least twice; the mean counts. S from 90, A from 75, B from 60, C from 45, D from 25, otherwise F.",
            "Jede Karte mit Wert wurde für Tam nach demselben aufgabenbasierten Leitfaden (fünf Teilnoten von 0 bis 4) gelesen und auf 0 bis 100 an einem Tisch mit sechs Spielern abgebildet. Karten ab 35 Punkten sowie alle 319 Planeswalker wurden mindestens zweimal gelesen, gezählt wird das Mittel. S ab 90, A ab 75, B ab 60, C ab 45, D ab 25, sonst F."
          )
          : data.by_task
            ? text(
              "Every card with a value was read for this commander by the same task-based guide (five sub-marks from 0 to 4) and mapped to 0–100 at a six-player table. Higher-scoring cards were read at least twice; the mean counts. S from 90, A from 75, B from 60, C from 45, D from 25, otherwise F.",
              "Jede Karte mit Wert wurde für diesen Commander nach demselben aufgabenbasierten Leitfaden (fünf Teilnoten von 0 bis 4) gelesen und auf 0 bis 100 an einem Tisch mit sechs Spielern abgebildet. Höher bewertete Karten wurden mindestens zweimal gelesen, gezählt wird das Mittel. S ab 90, A ab 75, B ab 60, C ab 45, D ab 25, sonst F."
            )
            : text(
              "Every card with a value was read for this commander by the same guide and got a value from 0 to 100 at a six-player table. Cards from 50 points were read twice; the mean counts. S from 90, A from 75, B from 60, C from 45, D from 25, otherwise F.",
              "Jede Karte mit Wert wurde für diesen Commander nach demselben Leitfaden gelesen und bekam einen Wert von 0 bis 100 an einem Tisch mit sechs Spielern. Karten ab 50 Punkten wurden zweimal gelesen, gezählt wird das Mittel. S ab 90, A ab 75, B ab 60, C ab 45, D ab 25, sonst F."
            );
      }
      const c = data.counts;
      const mode = data.by_task ? text(" (rated by task)", " (nach Aufgaben bewertet)") : "";
      $("coverage").textContent = text(
        `Data as of ${data.updated}${mode}: ${num(c.rated, 0)} cards read, ${num(c.sorted_out, 0)} sorted out, ${num(c.open, 0)} not rated yet. Of your ${num(c.owned, 0)} cards in this pool, ${num(c.owned_rated, 0)} are rated.`,
        `Stand ${data.updated}${mode}: ${num(c.rated, 0)} Karten gelesen, ${num(c.sorted_out, 0)} aussortiert, ${num(c.open, 0)} noch nicht bewertet. Von deinen ${num(c.owned, 0)} Karten in diesem Kartenpool sind ${num(c.owned_rated, 0)} bewertet.`);
      render();
      const wanted = first ? new URLSearchParams(location.hash.slice(1)).get("focus") : chosen;
      const card = wanted && data.cards.find((item) => item.oracle_id === wanted && item.tier);
      if (card) choose(card);
    } catch (error) {
      if (mine !== ticket) return;
      $("tiers").replaceChildren();
      $("loading").replaceChildren(h("p", {}, text("The tier list could not be loaded.", "Die Tierliste konnte nicht geladen werden.")),
        button(text("Try again", "Erneut versuchen"), load));
    }
  }

  for (const id of ["owner", "kind", "role"]) $(id).addEventListener("change", render);
  $("find").addEventListener("input", render);
  $("reset").addEventListener("click", () => { for (const id of ["find", "kind", "role"]) $(id).value = ""; render(); });
  void load();
})();
