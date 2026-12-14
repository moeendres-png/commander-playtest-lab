// TAM protection & recovery V1 (#2279): three documented rows over the
// scoped draft. Descriptive only; unknown coverage is never zero and
// presence in the deck is not availability. No score, no write, no network
// beyond the one scoped read on expand.
const StudioTamProtection = (() => {
  const ROWS = [
    ["attacks", "Attacks on planeswalkers", "Angriffe auf Planeswalker"],
    ["removal", "Removal & board wipes", "Removal & Boardwipes"],
    ["recovery", "Recovery", "Wiederaufbau"],
  ];

  function mount({h, api, copy, scope, live}) {
    const tray = h("details", {class: "tam-protection"});
    const toggle = h("summary", {}, copy("Protection & recovery", "Schutz & Wiederaufbau"));
    const body = h("div", {class: "tam-protection-body"});
    tray.append(toggle, body);
    let stamp = null;
    let sequence = 0;

    const keyOf = value =>
      value ? JSON.stringify([value.deck_id, value.branch, value.revision_id,
        value.draft_stamp, value.epoch]) : null;
    const key = () => keyOf(scope());

    function rowNode(row) {
      const labels = ROWS.find(([id]) => id === row.row);
      if (!labels) throw new Error("Unknown protection row");
      const [, en, de] = labels;
      const detail = h("details", {class: "tam-protection-row"});
      const summary = h("summary", {}, `${copy(en, de)} · ` +
        (row.positive_copies === 1
          ? copy("1 documented option", "1 belegte Möglichkeit")
          : copy(`${row.positive_copies} documented options`, `${row.positive_copies} belegte Möglichkeiten`)) +
        ` · ${copy(`${row.assessed_copies}/${row.total_copies} assessed card copies`,
          `${row.assessed_copies}/${row.total_copies} geprüfte Kartenkopien`)}` +
        (row.unassessed_copies ? ` · ${copy(`${row.unassessed_copies} unassessed`,
          `${row.unassessed_copies} nicht geprüft`)}` : ""));
      detail.append(summary);
      const positives = row.cards.filter(card => card.status === "positive");
      if (!positives.length) {
        detail.append(h("p", {class: "note"}, row.complete
          ? copy("No matching card in assessed draft", "Keine passende Karte im geprüften Entwurf")
          : copy("No documented answer; coverage incomplete",
              "Keine belegte Antwort; Abdeckung unvollständig")));
      }
      if (row.unassessed_copies) {
        detail.append(h("p", {class: "note"}, copy(
          "Unassessed cards are not listed as answers. Their role here is unknown.",
          "Nicht geprüfte Karten sind keine belegten Antworten. Ihre Rolle hier ist unbekannt.")));
      }
      for (const card of row.cards) {
        // Other rows can have a profile for this card without documenting this role.
        if (card.status !== "positive" && card.status !== "assessed_negative") continue;
        const lines = [h("b", {}, `${card.name}${card.quantity > 1 ? ` ×${card.quantity}` : ""}`)];
        for (const fact of card.facts) {
          lines.push(h("p", {}, copy(fact.mechanism_en, fact.mechanism_de)));
          lines.push(h("p", {class: "note"},
            copy("Conditional – availability not checked", "Bedingt – Verfügbarkeit nicht geprüft") +
            `: ${copy(fact.condition_en, fact.condition_de)} · ${copy(fact.timing_en, fact.timing_de)}`));
          lines.push(h("p", {class: "note"},
            copy("Does not protect against / limitation: ", "Schützt nicht vor / Einschränkung: ") +
            copy(fact.limitation_en, fact.limitation_de)));
        }
        if (card.status === "assessed_negative") {
          lines.push(h("p", {class: "note"}, copy(
            "Not an answer for this role", "Keine Antwort für diese Rolle")));
        }
        const negative = copy(card.negative_en, card.negative_de);
        if (negative) lines.push(h("p", {class: "note"}, negative));
        detail.append(h("div", {class: "tam-protection-card"}, ...lines));
      }
      return detail;
    }

    async function load() {
      // One scope read: the request params and the stamp they are
      // checked against always belong to the same scope (Refs #2279).
      const value = scope();
      const current = keyOf(value);
      if (!current || !live()) return;
      stamp = current;
      const request = ++sequence;
      const currentRead = () => request === sequence && tray.open && live() && key() === current;
      body.replaceChildren(h("p", {role: "status"},
        copy("Loading documented protection…", "Belegter Schutz wird geladen…")));
      const {epoch, ...branch} = value;
      try {
        const answer = await api("/api/tam/protection?" + new URLSearchParams(branch));
        if (!currentRead()) return;
        if (answer.status === "empty_draft") {
          body.replaceChildren(h("p", {class: "note"},
            copy("The draft has no noncommander cards yet.",
              "Der Entwurf hat noch keine Karten ausser dem Commander.")));
          return;
        }
        body.replaceChildren(
          h("p", {class: "note"}, copy(
            "6–8 players: mechanical examples, not measured. Documented options are "
            + "cards in this draft, not answers in hand or on the battlefield.",
            "6–8 Spieler: mechanische Beispiele, nicht empirisch gemessen. Belegte "
            + "Möglichkeiten sind Karten in diesem Entwurf, keine Antworten auf der "
            + "Hand oder auf dem Spielfeld.")),
          ...answer.rows.map(rowNode),
          h("p", {class: "note"}, copy(answer.commander_note_en, answer.commander_note_de)));
      } catch (_error) {
        if (!currentRead()) return;
        body.replaceChildren(h("p", {class: "note"}, copy(
          "Protection coverage is unknown for the current variant.",
          "Die Schutzabdeckung ist für die aktuelle Variante unbekannt.")));
      }
    }

    function clear() {
      stamp = null;
      sequence++;
      body.replaceChildren();
    }
    tray.addEventListener("toggle", () => { if (tray.open) load(); else clear(); });
    return {tray, recheck() {
      if (stamp !== null && key() !== stamp) {
        clear();
        tray.open = false;
      }
    }};
  }
  return {mount};
})();
